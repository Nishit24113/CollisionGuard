#!/bin/bash
#SBATCH --job-name=cg-api
#SBATCH --partition=general
#SBATCH --qos=class
#SBATCH -A <your_slurm_account>             # TODO: your course Slurm account (from `myaccounts`)
#SBATCH --nodes=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=64G
#SBATCH --time=12:00:00
#SBATCH --array=0-0
#SBATCH --requeue
#SBATCH --open-mode=append
#SBATCH --output=/scratch/%u/collisionguard/logs/cgapi_%A_%a.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cgapi_%A_%a.err
#SBATCH --mail-type=END,FAIL,REQUEUE,TIME_LIMIT
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email
#
# Run CollisionGuard against an EXTERNAL OpenAI-compatible API (e.g. ASU RC's free
# LLM gateway). NO local model serving, NO GPU — just CPU + Apptainer (task repos) +
# internet. Pass these in the SUBMIT env (the key is NEVER written to this file):
#   OPENAI_API_KEY=<token> CG_MODEL=glm-5-3 CG_API_BASE=https://openai.rc.asu.edu/v1 \
#     CG_TAG=glm CG_SUBSET=flash CG_PAIRS_PER_TASK=10 sbatch --array=0-4%5 scripts/run_sol_api.sbatch
set -uo pipefail

WORK="/scratch/$USER/collisionguard"
TAG="${CG_TAG:-api}"
RESULTS="$WORK/runs"; LOGS="$WORK/logs"; NOTES="$WORK/notes_${TAG}"
DURABLE="$WORK/durable"                     # on /scratch, NOT /home (small quota); copy /scratch -> laptop for the archive
SUBSET="${CG_SUBSET:-flash}"; PER_TASK="${CG_PAIRS_PER_TASK:-10}"
CONDITIONS="${CG_CONDITIONS:-no_note note}"; REPS="${CG_REPS:-3}"
ARRAY_ID="${SLURM_ARRAY_TASK_ID:-0}"
OUT="$RESULTS/${TAG}_shard_${ARRAY_ID}.jsonl"
export CG_COOPER_LOGS="$WORK/cglogs_${TAG}"; export CG_NOTES_DIR="$NOTES"
export CG_API_BASE="${CG_API_BASE:-https://openai.rc.asu.edu/v1}"   # -> OPENAI_API_BASE (cooper_run)
export CG_MODEL="${CG_MODEL:?set CG_MODEL, e.g. glm-5-3}"           # served by the gateway
export CG_ENGINE="api"
# OPENAI_API_KEY is inherited from the submit env; cooper_run keeps it (its 'dummy'
# default only applies if unset). Do NOT echo it anywhere.
mkdir -p "$RESULTS" "$NOTES" "$LOGS" "$DURABLE" "$CG_COOPER_LOGS" "$WORK/sif"

export HF_HOME="$WORK/hf_cache"
module load mamba/latest; eval "$(conda shell.bash hook)"; source activate "$WORK/env"
export PATH="$WORK/env/bin:$PATH"
module load apptainer 2>/dev/null || true
export CG_SIF_DIR="$WORK/sif"
export APPTAINER_CACHEDIR="$WORK/.apptainer/cache"; export APPTAINER_TMPDIR="$WORK/.apptainer/tmp"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR"   # keep Apptainer off /home
export MSWEA_DOCKER_EXECUTABLE="$WORK/scripts/docker2apptainer"
chmod +x "$MSWEA_DOCKER_EXECUTABLE" 2>/dev/null || true

backup(){ rsync -a "$RESULTS/" "$DURABLE/runs/" 2>/dev/null || true; }
( while true; do sleep 120; backup; done ) & BK=$!
trap 'backup; kill "$BK" 2>/dev/null || true; apptainer instance stop -a 2>/dev/null || true' EXIT TERM

echo ">> cg-api $SLURM_JOB_ID on $(hostname): model=$CG_MODEL base=$CG_API_BASE subset=$SUBSET offset=$((ARRAY_ID*PER_TASK)) ($(date))"
cd "$WORK"
OFFSET=$((ARRAY_ID * PER_TASK))
python -m cg.run_experiment --config config/default.yaml --subset "$SUBSET" \
    --offset "$OFFSET" --limit "$PER_TASK" --conditions $CONDITIONS --reps "$REPS" \
    --trial-timeout "${CG_TRIAL_TIMEOUT:-1800}" --trial-retries "${CG_TRIAL_RETRIES:-1}" --out "$OUT"
RC=$?; backup
echo "==== cg-api done (rc=$RC) $(date) -> $OUT ===="
exit $RC
