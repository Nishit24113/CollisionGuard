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
# Gaudi (HPU) runner. Serves the coding model inside
# the prebuilt Habana vLLM container and runs the SAME CollisionGuard pipeline as
# the A100 job. Same results format -> comparable / mergeable with A100 output.
# Self-contained (does not source cg_job_body.sh) so Gaudi stays isolated.
set -uo pipefail

WORK="/scratch/$USER/collisionguard"
# TAG isolates this run's outputs so multiple Gaudi jobs (e.g. 7B + 32B, or
# different card counts) run in PARALLEL without clobbering each other's files.
TAG="${CG_TAG:-gaudi}"
RESULTS="$WORK/runs"; LOGS="$WORK/logs"
NOTES="$WORK/notes_${TAG}"
DURABLE="$HOME/collisionguard_results"
CONTAINER="${CG_GAUDI_SIF:-/data/sse/gaudi/containers/vllm-gaudi.sif}"
MODEL="${CG_MODEL:-Qwen/Qwen2.5-Coder-7B-Instruct}"; export CG_MODEL="$MODEL"; export CG_ENGINE=vllm_gaudi  # serve + run_experiment use the SAME model
PARSER="${CG_TOOL_PARSER:-hermes}"            # hermes = Qwen2.5-Coder; qwen3_coder = Qwen3-Coder family
SUBSET="${CG_SUBSET:-flash}"; PER_TASK="${CG_PAIRS_PER_TASK:-1}"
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
TP="${SLURM_GPUS_ON_NODE:-2}"            # tensor-parallel size = #Gaudi cards (bump -G above to 4 -> TP=4)
echo ">> starting vLLM (Habana container) on :$PORT with tensor-parallel-size=$TP"
nohup apptainer exec --bind "$WORK":"$WORK" --bind "$HLOG":/var/log/habana_logs "$CONTAINER" bash -lc "
  export HF_HOME='$HF_HOME' HUGGINGFACE_HUB_CACHE='$HF_HOME/hub' HABANA_LOGS_DIR=/var/log/habana_logs PYTHONNOUSERSITE=1
  export VLLM_SKIP_WARMUP=true          # HPU graph warmup is slow/fragile; skip it (first request a bit slower)
  export PT_HPU_LAZY_MODE=1             # lazy mode (matches the Habana-fork's expected mode)
  vllm serve '$MODEL' --dtype bfloat16 --max-model-len 32768 \
    --tensor-parallel-size $TP \
    --enable-auto-tool-choice --tool-call-parser $PARSER \
    --host 0.0.0.0 --port $PORT
" > "$LOGS/serve_gaudi_${SLURM_JOB_ID}_${ARRAY_ID}.log" 2>&1 &
SRV=$!

echo ">> waiting for endpoint (up to ~70 min: first 32B run downloads ~65GB + loads across cards)..."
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
