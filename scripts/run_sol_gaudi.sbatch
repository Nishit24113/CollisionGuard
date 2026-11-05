#!/bin/bash
#SBATCH --job-name=cg-gaudi
#SBATCH --partition=gaudi
#SBATCH --qos=class_gaudi
#SBATCH -A <your_gaudi_account>             # TODO: a Gaudi-enabled Slurm account (from `myaccounts`)
#SBATCH --nodes=1
#SBATCH -G 4                                 # 4 Gaudi (hl225) cards on one node -> tensor-parallel for 32B
#SBATCH --cpus-per-task=48
#SBATCH --mem=256G
#SBATCH --time=23:59:00                      # class_gaudi: MaxWall=24h, NO GPU-min cap, NO job cap (sacctmgr) -> use the max; resume still covers restarts
#SBATCH --array=0-0%2
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
#SBATCH --open-mode=append
#SBATCH --output=/scratch/%u/collisionguard/logs/cggaudi_%A_%a.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cggaudi_%A_%a.err
#SBATCH --mail-type=BEGIN,END,FAIL,REQUEUE,TIME_LIMIT
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email
#
# CollisionGuard — Gaudi (HPU) open-model runner.
#
# Serves a DENSE coding model (default Qwen2.5-Coder-32B-Instruct) inside ASU's
# prebuilt Habana vLLM container and runs the CollisionGuard pipeline against it.
# Output format matches the A100/API runners, so shards merge together.
#
# Teammates: (1) set `-A` and `--mail-user` above to your own Gaudi-enabled account
#   and ASU email; (2) submit with CG_* env overrides, e.g.
#     CG_TAG=g1 CG_SUBSET=flash CG_PAIRS_PER_TASK=10 sbatch --array=0-4%5 scripts/run_sol_gaudi.sbatch
#   Each array task serves the model once and runs its shard of pairs; CG_TAG keeps
#   parallel jobs' outputs separate. Resume-safe: one JSONL row per trial + rsync
#   backup to $HOME, so a preempt/restart continues from the last completed trial.
#
# This Habana fork needs VLLM_SKIP_WARMUP=true (HPU graph warmup is unstable) and the
# `hermes` tool parser (Qwen2.5 chat template). MoE models (e.g. Qwen3-Coder-30B-A3B)
# are NOT viable here (slow + no qwen3_coder parser) — use a dense model, or the API
# runner (scripts/run_sol_api.sbatch) for other models.
set -uo pipefail

WORK="/scratch/$USER/collisionguard"
# TAG isolates this run's outputs so multiple Gaudi jobs (e.g. 7B + 32B, or
# different card counts) run in PARALLEL without clobbering each other's files.
TAG="${CG_TAG:-gaudi}"
RESULTS="$WORK/runs"; LOGS="$WORK/logs"
NOTES="$WORK/notes_${TAG}"
DURABLE="$WORK/durable"                     # keep backups on /scratch, NOT /home (small quota); copy /scratch -> laptop for the real archive
CONTAINER="${CG_GAUDI_SIF:-/data/sse/gaudi/containers/vllm-gaudi.sif}"
MODEL="${CG_MODEL:-Qwen/Qwen2.5-Coder-32B-Instruct}"; export CG_MODEL="$MODEL"; export CG_ENGINE=vllm_gaudi  # dense model; serve + run_experiment use the SAME one
SUBSET="${CG_SUBSET:-flash}"; PER_TASK="${CG_PAIRS_PER_TASK:-10}"
CONDITIONS="${CG_CONDITIONS:-no_note note}"; REPS="${CG_REPS:-3}"
ARRAY_ID="${SLURM_ARRAY_TASK_ID:-0}"
OUT="$RESULTS/${TAG}_shard_${ARRAY_ID}.jsonl"
export CG_COOPER_LOGS="$WORK/cglogs_${TAG}"   # run_experiment reads these (isolated per TAG)
export CG_NOTES_DIR="$NOTES"
mkdir -p "$RESULTS" "$NOTES" "$LOGS" "$DURABLE" "$WORK/sif" "$CG_COOPER_LOGS"

export HF_HOME="$WORK/hf_cache"
export HLOG="$WORK/tmp/habana_logs_${SLURM_JOB_ID}"; mkdir -p "$HLOG"
module load mamba/latest; eval "$(conda shell.bash hook)"; source activate "$WORK/env"
export PATH="$WORK/env/bin:$PATH"            # ensure env python/cooperbench win
module load apptainer 2>/dev/null || true
export CG_SIF_DIR="$WORK/sif"
export APPTAINER_CACHEDIR="$WORK/.apptainer/cache"; export APPTAINER_TMPDIR="$WORK/.apptainer/tmp"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR"   # keep Apptainer off /home — a full /home breaks `instance start`
export MSWEA_DOCKER_EXECUTABLE="$WORK/scripts/docker2apptainer"; chmod +x "$MSWEA_DOCKER_EXECUTABLE" 2>/dev/null || true

# free port (don't collide with other jobs on the node)
_base=$(( 8000 + (${SLURM_JOB_ID:-0} % 1500) ))
_inuse() { (exec 3<>/dev/tcp/127.0.0.1/"$1") 2>/dev/null && { exec 3>&- 3<&-; return 0; } || return 1; }
PORT="$_base"; while _inuse "$PORT"; do PORT=$((PORT+1)); done
export CG_API_BASE="http://127.0.0.1:${PORT}/v1"
echo ">> gaudi job $SLURM_JOB_ID on $(hostname); port=$PORT; container=$CONTAINER  ($(date))"
hl-smi || true

backup(){ rsync -a "$RESULTS/" "$DURABLE/runs/" 2>/dev/null||true; rsync -a "$NOTES/" "$DURABLE/notes/" 2>/dev/null||true; }
( while true; do sleep 120; backup; done ) & BK=$!
SRV=""
cleanup(){ echo ">> cleanup $(date)"; backup; [ -n "$SRV" ] && kill "$SRV" 2>/dev/null||true; kill "$BK" 2>/dev/null||true; apptainer instance stop -a 2>/dev/null||true; }
on_preempt(){ echo ">> SIGUSR1: flush + requeue"; cleanup; exit 0; }
trap on_preempt USR1; trap cleanup EXIT TERM

# --- serve Qwen2.5-Coder inside the Habana vLLM container (HPU) ---
TP="${SLURM_GPUS_ON_NODE:-4}"            # tensor-parallel size = number of Gaudi cards (follows -G)
echo ">> starting vLLM (Habana container) on :$PORT with tensor-parallel-size=$TP"
nohup apptainer exec --bind "$WORK":"$WORK" --bind "$HLOG":/var/log/habana_logs "$CONTAINER" bash -lc "
  export HF_HOME='$HF_HOME' HUGGINGFACE_HUB_CACHE='$HF_HOME/hub' HABANA_LOGS_DIR=/var/log/habana_logs PYTHONNOUSERSITE=1
  export VLLM_SKIP_WARMUP=true          # required: HPU graph warmup is unstable on this fork
  export PT_HPU_LAZY_MODE=1             # lazy mode expected by the Habana vLLM fork
  vllm serve '$MODEL' --dtype bfloat16 --max-model-len 32768 \
    --tensor-parallel-size $TP \
    --enable-auto-tool-choice --tool-call-parser hermes \
    --host 0.0.0.0 --port $PORT
" > "$LOGS/serve_gaudi_${SLURM_JOB_ID}_${ARRAY_ID}.log" 2>&1 &
SRV=$!

echo ">> waiting for endpoint (first run downloads the model weights once, then loads across cards)..."
for i in $(seq 1 420); do
  curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1 && { echo ">> server healthy ~$((i*10))s"; break; }
  kill -0 "$SRV" 2>/dev/null || { echo "!! server died; see serve_gaudi log"; exit 1; }
  sleep 10
done

cd "$WORK"
OFFSET=$((ARRAY_ID * PER_TASK))
echo ">> running pairs: subset=$SUBSET offset=$OFFSET limit=$PER_TASK"
python -m cg.run_experiment --config config/default.yaml --subset "$SUBSET" \
    --offset "$OFFSET" --limit "$PER_TASK" --conditions $CONDITIONS --reps "$REPS" \
    --trial-timeout "${CG_TRIAL_TIMEOUT:-2400}" --trial-retries "${CG_TRIAL_RETRIES:-1}" --out "$OUT"
RC=$?
backup
echo "==== gaudi done (rc=$RC) $(date); results in $OUT ===="
exit $RC
