#!/usr/bin/env bash
# Shared body for CollisionGuard Sol jobs. SOURCED by run_sol_a100.sbatch /
# run_sol_gaudi.sbatch AFTER their #SBATCH headers. Self-contained & robust:
#   - serves the coding model locally, runs this array-task's shard of pairs
#   - appends one JSONL row per trial (cg.run_experiment resumes on restart)
#   - continuously backs up results to a DURABLE dir (survives /scratch purge)
#   - on preemption (SIGUSR1) or exit: flush a final backup; SLURM --requeue
#     restarts the job and it RESUMES, so a Gaudi preempt after 8-10h loses nothing.
#
# Tunables (env, with defaults):
#   CG_ENGINE          vllm_cuda (default) | vllm_gaudi | sglang
#   CG_SUBSET          flash (default) | lite | all
#   CG_PAIRS_PER_TASK  pairs handled by each array task (default 16)
#   CG_CONDITIONS      "no_note note" (default)
#   CG_REPS            3 (default)
set -uo pipefail   # NOT -e: we want traps + explicit error handling to run

ENGINE="${CG_ENGINE:-vllm_cuda}"
SUBSET="${CG_SUBSET:-flash}"
PER_TASK="${CG_PAIRS_PER_TASK:-16}"
CONDITIONS="${CG_CONDITIONS:-no_note note}"
REPS="${CG_REPS:-3}"
MODEL="${CG_MODEL:-Qwen/Qwen2.5-Coder-7B-Instruct}"
TOOL_PARSER="${CG_TOOL_PARSER:-hermes}"   # hermes = Qwen2.5-Coder; qwen3_coder = Qwen3-Coder family
# Pick our OWN free port (shared :8000 can already be taken by another job on the
# node -> our health check would hit THAT server, which serves a different model,
# giving litellm "model does not exist"). Start from a job-derived base and scan up.
_portbase="${CG_PORT:-$(( 8000 + (${SLURM_JOB_ID:-0} % 1500) ))}"
_is_inuse() { (exec 3<>/dev/tcp/127.0.0.1/"$1") 2>/dev/null && { exec 3>&- 3<&-; return 0; } || return 1; }
PORT="$_portbase"
while _is_inuse "$PORT"; do PORT=$((PORT + 1)); done
echo ">> using free port $PORT (base $_portbase) on $(hostname)"
ARRAY_ID="${SLURM_ARRAY_TASK_ID:-0}"

WORK="/scratch/$USER/collisionguard"
RESULTS="$WORK/runs"
NOTES="$WORK/notes"
LOGS="$WORK/logs"
DURABLE="$WORK/durable"                         # on /scratch, NOT /home (tiny quota); copy /scratch -> laptop for the real archive
OUT="$RESULTS/shard_${ARRAY_ID}.jsonl"
mkdir -p "$RESULTS" "$NOTES" "$LOGS" "$DURABLE"

export HF_HOME="$WORK/hf_cache"
export APPTAINER_CACHEDIR="$WORK/.apptainer/cache"
export APPTAINER_TMPDIR="$WORK/.apptainer/tmp"
mkdir -p "$HF_HOME" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR"
export CG_API_BASE="http://127.0.0.1:${PORT}/v1"
export CG_MODEL="$MODEL"
# vLLM on Sol: FlashInfer JIT-compiles kernels at runtime and needs nvcc (absent on
# compute nodes) -> engine warmup crashes. Use the native sampler + FlashAttention.
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_ATTENTION_BACKEND=FLASH_ATTN
# --- Apptainer wiring for CooperBench (no Docker on Sol) ---
module load apptainer 2>/dev/null || true
export PATH="$PATH:/usr/sbin:/sbin"                       # mksquashfs, if building .sif
export CG_SIF_DIR="$WORK/sif"                             # where build_apptainer.sh put images
export MSWEA_DOCKER_EXECUTABLE="$WORK/scripts/docker2apptainer"   # agent-side docker->apptainer shim
chmod +x "$WORK/scripts/docker2apptainer" 2>/dev/null || true
mkdir -p "$CG_SIF_DIR"

echo "==== CollisionGuard job ===="
echo "job=$SLURM_JOB_ID array_task=$ARRAY_ID node=$(hostname) engine=$ENGINE  $(date)"
echo "subset=$SUBSET per_task=$PER_TASK conditions='$CONDITIONS' reps=$REPS"
echo "out=$OUT  durable=$DURABLE"

# ---------- durable backup (tiny text; safe to run often) ----------
backup() {
  rsync -a "$RESULTS/" "$DURABLE/runs/" 2>/dev/null || true
  rsync -a "$NOTES/"   "$DURABLE/notes/" 2>/dev/null || true
}
# continuous backup every 120s so a hard kill still leaves recent results in $HOME
( while true; do sleep 120; backup; done ) &
BACKUP_PID=$!

SERVER_PID=""
cleanup() {
  echo ">> cleanup/backup at $(date) (signal/exit)"
  backup                                  # final flush
  apptainer instance stop -a 2>/dev/null || true      # kill any lingering task containers (-a = all)
  [ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null || true
  kill "$BACKUP_PID" 2>/dev/null || true
}
on_preempt() {
  echo ">> SIGUSR1: preemption/time-limit imminent — flushing results; job will requeue & resume"
  cleanup
  exit 0                                   # let --requeue restart us; resume skips done trials
}
trap on_preempt USR1
trap cleanup EXIT TERM

# ---------- env ----------
module load mamba/latest
eval "$(conda shell.bash hook)"
source activate "$WORK/env"
# Bulletproof: `source activate` can leave base-mamba python first on PATH (then
# `python`/vLLM workers import the wrong interpreter and miss torch). Force the
# env's bin to the front so python/pip/vllm ALL resolve to the env.
export PATH="$WORK/env/bin:$PATH"
echo ">> python=$(which python)  ($(python --version 2>&1))"
cd "$WORK"

# ---------- GPU / CUDA self-report (so serve failures are debuggable from the job log) ----------
module load cuda-12.6.1-gcc-12.1.0 2>/dev/null || module load cuda/12 2>/dev/null || module load cuda 2>/dev/null || true
echo ">> GPU/CUDA check on $(hostname):"
nvidia-smi || echo "   nvidia-smi unavailable"
python - <<'PY' 2>&1 | sed 's/^/   torch: /' || true
import torch
print(torch.__version__, "| bundled cuda", torch.version.cuda,
      "| cuda_available", torch.cuda.is_available(),
      "|", (torch.cuda.get_device_name(0) if torch.cuda.is_available() else "no-gpu-visible"))
PY

# ---------- serve the coding model locally ----------
echo ">> starting inference server ($ENGINE) on :$PORT"
case "$ENGINE" in
  vllm_cuda)
    # --enable-auto-tool-choice + a tool-call parser are REQUIRED: mini_swe_agent_v2
    # drives the model with tool calls (one per turn). For Qwen2.5-Coder the parser
    # is 'hermes' — verified against vLLM tool_calling docs AND Qwen's own v2.5 docs
    # ("Qwen2.5's chat template in tokenizer_config.json already includes Hermes-style
    # tool use", so no --chat-template needed). 'qwen3_coder'/'qwen3_xml' are for the
    # Qwen3 / Qwen3-Coder family only — do NOT use them here. No --reasoning-parser
    # (Qwen2.5-Coder is not a reasoning model).
    # --max-model-len 32768 = Qwen2.5-Coder's native context; MUST stay >= the agent's
    # compaction_token_trigger (28000 in solo.yaml/coop.yaml) or the prompt overflows
    # the window before compaction fires -> litellm ContextWindowExceededError (aborts).
    vllm serve "$MODEL" --dtype bfloat16 --tensor-parallel-size 1 \
        --max-model-len 32768 --gpu-memory-utilization 0.90 \
        --enable-auto-tool-choice --tool-call-parser "$TOOL_PARSER" \
        --host 0.0.0.0 --port "$PORT" > "$LOGS/serve_${SLURM_JOB_ID}_${ARRAY_ID}.log" 2>&1 &
    ;;
  vllm_gaudi)
    # Gaudi (hl225): requires the vllm-gaudi plugin + Habana runtime visible.
    # Proven prerequisite from prior work: habana_frameworks on PYTHONPATH.
    export PYTHONPATH="/usr/lib/habanalabs/python_packages:${PYTHONPATH:-}"
    export PT_HPU_LAZY_MODE=1
    python -m vllm.entrypoints.openai.api_server --model "$MODEL" \
        --dtype bfloat16 --device hpu --host 0.0.0.0 --port "$PORT" \
        > "$LOGS/serve_${SLURM_JOB_ID}_${ARRAY_ID}.log" 2>&1 &
    ;;
  sglang)
    python -m sglang.launch_server --model-path "$MODEL" \
        --host 0.0.0.0 --port "$PORT" --dtype bfloat16 \
        > "$LOGS/serve_${SLURM_JOB_ID}_${ARRAY_ID}.log" 2>&1 &
    ;;
  *) echo "unknown CG_ENGINE=$ENGINE"; exit 2 ;;
esac
SERVER_PID=$!

# ---------- wait until the endpoint is healthy (max ~15 min) ----------
echo ">> waiting for endpoint..."
for i in $(seq 1 180); do   # up to 30 min: first vLLM start does torch.compile + CUDA-graph capture
  if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 \
     || curl -sf "http://127.0.0.1:${PORT}/v1/models" >/dev/null 2>&1; then
    echo ">> server healthy after ~$((i*10))s"; break
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "!! server died during startup; see $LOGS/serve_${SLURM_JOB_ID}_${ARRAY_ID}.log"; exit 1
  fi
  sleep 10
done

# ---------- run this shard's pairs (RESUMES automatically) ----------
OFFSET=$((ARRAY_ID * PER_TASK))
echo ">> running pairs: subset=$SUBSET offset=$OFFSET limit=$PER_TASK"
python -m cg.run_experiment \
    --config config/default.yaml \
    --subset "$SUBSET" \
    --offset "$OFFSET" --limit "$PER_TASK" \
    --conditions $CONDITIONS \
    --reps "$REPS" \
    --trial-timeout "${CG_TRIAL_TIMEOUT:-2400}" \
    --trial-retries "${CG_TRIAL_RETRIES:-1}" \
    --out "$OUT"
RC=$?

backup
echo "==== done (rc=$RC) at $(date); results in $OUT and $DURABLE/runs/ ===="
exit $RC
