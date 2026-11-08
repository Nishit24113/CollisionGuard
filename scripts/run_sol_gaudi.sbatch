#!/bin/bash
#SBATCH --job-name=cg-gaudi
#SBATCH --partition=gaudi
#SBATCH --qos=class_gaudi
#SBATCH -A <your_gaudi_account>             # TODO: a Gaudi-enabled Slurm account (from `myaccounts`)
#SBATCH --nodes=1
#SBATCH -G 4                                 # Gaudi cards = tensor-parallel size (override: sbatch -G 2)
#SBATCH --cpus-per-task=48
#SBATCH --mem=256G
#SBATCH --time=23:59:00
#SBATCH --array=0-0
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
#SBATCH --open-mode=append
#SBATCH --output=/scratch/%u/collisionguard/logs/cggaudi_%A_%a.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cggaudi_%A_%a.out
#SBATCH --mail-type=BEGIN,END,FAIL,REQUEUE,TIME_LIMIT
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email
#
# OPTIONAL local reference profile: serve Qwen2.5-Coder-32B in ASU's Habana vLLM
# container, then run the SAME pipeline as the Air launcher against it.
#   CG_CONFIG=config/gaudi_qwen32b.yaml CG_LIMIT=2 sbatch scripts/run_sol_gaudi.sbatch
#   CG_CONFIG=config/gaudi_qwen32b.yaml CG_LIMIT=2 sbatch -G 2 scripts/run_sol_gaudi.sbatch   # TP=2
# Records the ACTUAL TP, vLLM version, served model revision, and container identity in
# $EXP_DIR/env/gaudi_job<id>.json. These are self-hosted measurements; never pool them
# with Air results (they get a different config hash anyway).
set -uo pipefail
WORK="/scratch/$USER/collisionguard"
source "$WORK/scripts/lib_cg.sh"
cg_env
CG_CONFIG="${CG_CONFIG:-config/gaudi_qwen32b.yaml}"
export CG_ENGINE=vllm_gaudi
CONTAINER="${CG_GAUDI_SIF:-/data/sse/gaudi/containers/vllm-gaudi.sif}"
SHARD="${SLURM_ARRAY_TASK_ID:-0}"; NSH="${SLURM_ARRAY_TASK_COUNT:-1}"
python -m cg.provenance --check || exit 3

read -r MODEL EXP_DIR <<<"$(python - <<PY
from cg.run_experiment import load_config
from cg.provenance import config_identity
c = load_config("$CG_CONFIG"); h, _ = config_identity(c)
print(c["model"]["name"], f"{c['paths']['runs_root']}/{c['experiment']['id']}__{h}")
PY
)"
mkdir -p "$EXP_DIR/env" "$EXP_DIR/preflight"
TP="${SLURM_GPUS_ON_NODE:-4}"; export CG_TP="$TP"
PORT=$(cg_free_port 8000)
export CG_API_BASE="http://127.0.0.1:${PORT}/v1" CG_PLANNER_API_BASE="http://127.0.0.1:${PORT}/v1"
export HLOG="$WORK/tmp/habana_logs_${SLURM_JOB_ID}"; mkdir -p "$HLOG"
echo ">> gaudi job=$SLURM_JOB_ID host=$(hostname) TP=$TP port=$PORT model=$MODEL exp=$EXP_DIR $(date)"
hl-smi || true

SRV=""; BK=""
cleanup(){ echo ">> cleanup $(date)"; cg_backup "$EXP_DIR"; [ -n "$BK" ] && kill "$BK" 2>/dev/null
           [ -n "$SRV" ] && kill "$SRV" 2>/dev/null; cg_stop_job_instances; }
on_usr1(){ echo ">> SIGUSR1: flush + explicit requeue"; cleanup; cg_requeue; exit 0; }
trap on_usr1 USR1; trap cleanup EXIT TERM
( while true; do sleep 300; cg_backup "$EXP_DIR"; done ) & BK=$!

SLOG="$WORK/logs/serve_gaudi_${SLURM_JOB_ID}_${SHARD}.log"
nohup apptainer exec --bind "$WORK":"$WORK" --bind "$HLOG":/var/log/habana_logs "$CONTAINER" bash -lc "
  export HF_HOME='$HF_HOME' HUGGINGFACE_HUB_CACHE='$HF_HOME/hub' HABANA_LOGS_DIR=/var/log/habana_logs PYTHONNOUSERSITE=1
  export VLLM_SKIP_WARMUP=true PT_HPU_LAZY_MODE=1
  vllm serve '$MODEL' --dtype bfloat16 --max-model-len 32768 --tensor-parallel-size $TP \
    --enable-auto-tool-choice --tool-call-parser hermes --host 127.0.0.1 --port $PORT
" > "$SLOG" 2>&1 &
SRV=$!

# Readiness = the exact model id is served AND a multi-turn tool loop works.
# On timeout this FAILS the job (the old loop fell through and ran trials anyway).
python -m cg.preflight --from-config "$CG_CONFIG" --role worker --wait "${CG_READY_WAIT:-4200}" \
    --out "$EXP_DIR/preflight/worker_job${SLURM_JOB_ID}.json" \
  || { echo "!! endpoint not ready / tool loop failed; see $SLOG"; tail -n 40 "$SLOG"; exit 4; }

# Provenance of the self-hosted stack
VLLM_VER=$(apptainer exec "$CONTAINER" python -c "import vllm;print(vllm.__version__)" 2>/dev/null || echo unknown)
REF="$HF_HOME/hub/models--${MODEL//\//--}/refs/main"
REV=$( [ -f "$REF" ] && cat "$REF" || echo unknown)
python - <<PY
import json, os
json.dump({"tp": $TP, "vllm_version": "$VLLM_VER", "model": "$MODEL", "hf_revision": "$REV",
           "container": "$CONTAINER", "container_size": os.path.getsize("$CONTAINER") if os.path.exists("$CONTAINER") else None,
           "container_mtime": os.path.getmtime("$CONTAINER") if os.path.exists("$CONTAINER") else None,
           "node": os.uname().nodename, "job": "${SLURM_JOB_ID}"},
          open("$EXP_DIR/env/gaudi_job${SLURM_JOB_ID}.json", "w"), indent=2)
PY
export CG_VLLM_VERSION="$VLLM_VER" CG_MODEL_REVISION="$REV" CG_GAUDI_SIF="$CONTAINER"

python -m cg.run_experiment --config "$CG_CONFIG" --shard "$SHARD" --num-shards "$NSH" \
    ${CG_LIMIT:+--limit $CG_LIMIT} ${CG_REPS:+--reps $CG_REPS}
RC=$?
cg_backup "$EXP_DIR"; cg_verify_backup "$EXP_DIR" || echo "!! durable backup not verified"
python -m cg.report "$EXP_DIR" || true
echo "==== gaudi done rc=$RC $(date) exp=$EXP_DIR ===="
exit $RC
