#!/bin/bash
#SBATCH --job-name=cg-air
#SBATCH --partition=general
#SBATCH --qos=class
#SBATCH -A <your_slurm_account>             # TODO: your course Slurm account (from `myaccounts`)
#SBATCH --nodes=1
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=12:00:00
#SBATCH --array=0-0
#SBATCH --requeue
#SBATCH --signal=B:USR1@120
#SBATCH --open-mode=append
#SBATCH --output=/scratch/%u/collisionguard/logs/cgair_%A_%a.out
#SBATCH --error=/scratch/%u/collisionguard/logs/cgair_%A_%a.out
#SBATCH --mail-type=END,FAIL,REQUEUE,TIME_LIMIT
#SBATCH --mail-user=<asurite>@asu.edu       # TODO: your ASU email
#
# PRIMARY launcher: CollisionGuard on ASU Air (remote inference). CPU + Apptainer task
# containers only. No GPU/HPU, no model download.
#
#   export OPENAI_API_KEY=...        # your Air key, in YOUR shell only; never in a file
#   CG_CONFIG=config/air_glm_mswe.yaml CG_LIMIT=2 sbatch --array=0-1%2 scripts/run_sol_api.sbatch
#
# Array task k runs shard k of N (= array size) over the experiment's FROZEN manifest.
# Each shard runs one pair-trial at a time (2 worker sessions) -> with %2, at most ~4
# concurrent model requests per model (the plan's starting cap; raise from measured
# queue behaviour). Pipeline per array task:
#   1. pin check  2. recording proxy  3. preflight worker + planner (tool loop)
#   4. notes for this shard, then coding trials  5. proxy audit  6. verified backup
set -uo pipefail
WORK="/scratch/$USER/collisionguard"
source "$WORK/scripts/lib_cg.sh"
cg_env
: "${CG_CONFIG:?set CG_CONFIG, e.g. config/air_glm_mswe.yaml}"
# Key: EITHER export OPENAI_API_KEY, OR point at a chmod-600 env file and pick ONE key by
# label (the key itself never appears in the job script, the log, or any output):
#   CG_KEYS_FILE=~/.config/collisionguard/air_keys CG_KEY_LABEL=VOYAGER_API_KEY_02 sbatch ...
if [ -n "${CG_KEYS_FILE:-}" ]; then
  LBL="${CG_KEY_LABEL:-VOYAGER_API_KEY}"
  # one key per array task: CG_KEY_LABELS="LBL_A LBL_B ..." (task k uses word k+1)
  [ -n "${CG_KEY_LABELS:-}" ] && LBL=$(echo $CG_KEY_LABELS | cut -d" " -f$(( ${SLURM_ARRAY_TASK_ID:-0} + 1 )))
  OPENAI_API_KEY=$(awk -F= -v k="$LBL" '$1==k {sub(/^[^=]*=/,""); print; exit}' "$CG_KEYS_FILE")
  BASE_FROM_FILE=$(awk -F= '$1=="VOYAGER_BASE_URL" {sub(/^[^=]*=/,""); print; exit}' "$CG_KEYS_FILE")
  [ -n "$BASE_FROM_FILE" ] && CG_AIR_BASE="${CG_AIR_BASE:-$BASE_FROM_FILE}"
  export OPENAI_API_KEY
  export CG_KEY_LABEL="$LBL" CG_KEY_FP=$(printf %s "$OPENAI_API_KEY" | sha256sum | cut -c1-8)
  echo ">> using key $LBL (fp $CG_KEY_FP) from $CG_KEYS_FILE"
fi
[ -n "${OPENAI_API_KEY:-${CG_API_KEY:-}}" ] || { echo "!! no Air key: export OPENAI_API_KEY or set CG_KEYS_FILE + CG_KEY_LABEL"; exit 2; }
export CG_ENGINE="${CG_ENGINE:-air}"
SHARD="${SLURM_ARRAY_TASK_ID:-0}"; NSH="${SLURM_ARRAY_TASK_COUNT:-1}"
UPSTREAM="${CG_AIR_BASE:-https://openai.rc.asu.edu/v1}"

python -m cg.provenance --check || exit 3
EXP_DIR=$(python - <<PY
from cg.run_experiment import load_config
from cg.provenance import config_identity
c = load_config("$CG_CONFIG"); h, _ = config_identity(c)
print(f"{c['paths']['runs_root']}/{c['experiment']['id']}__{h}")
PY
) || exit 3
mkdir -p "$EXP_DIR/proxy" "$EXP_DIR/preflight"
echo ">> cg-air job=$SLURM_JOB_ID shard=$SHARD/$NSH host=$(hostname) config=$CG_CONFIG exp=$EXP_DIR $(date)"

# --- recording proxy: workers + planner go through it, so the outbound requests are checked
PORT=$(cg_free_port 18000)
python -m cg.record_proxy --upstream "$UPSTREAM" --port "$PORT" \
    --log "$EXP_DIR/proxy/job${SLURM_JOB_ID:-local}_shard${SHARD}.jsonl" > "$WORK/logs/proxy_${SLURM_JOB_ID:-local}.log" 2>&1 &
PROXY=$!
export CG_API_BASE="http://127.0.0.1:${PORT}/v1" CG_PLANNER_API_BASE="http://127.0.0.1:${PORT}/v1"
for i in $(seq 1 30); do (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null && break; sleep 1; done

BK=""
cleanup(){ echo ">> cleanup $(date)"; cg_backup "$EXP_DIR"; [ -n "$BK" ] && kill "$BK" 2>/dev/null
           kill "$PROXY" 2>/dev/null; cg_stop_job_instances; }
on_usr1(){ echo ">> SIGUSR1 (time limit near): flush + explicit requeue"; cleanup; cg_requeue; exit 0; }
trap on_usr1 USR1; trap cleanup EXIT TERM
( while true; do sleep 300; cg_backup "$EXP_DIR"; done ) & BK=$!

# --- preflight: exact model id + real multi-turn tool loop, for worker AND planner,
#     using the profile's own model id / reasoning effort / headers / tool_choice
for ROLE in worker planner; do
  python -m cg.preflight --from-config "$CG_CONFIG" --role "$ROLE" \
      --out "$EXP_DIR/preflight/${ROLE}_job${SLURM_JOB_ID:-local}.json" \
    || { echo "!! $ROLE preflight FAILED (see $EXP_DIR/preflight/)"; exit 4; }
done

# --- the experiment shard (notes first, then trials; resumable)
# run in the background + wait, so the USR1 trap fires on time (bash defers traps until a foreground child exits)
python -m cg.run_experiment --config "$CG_CONFIG" --shard "$SHARD" --num-shards "$NSH" \
    ${CG_LIMIT:+--limit $CG_LIMIT} ${CG_REPS:+--reps $CG_REPS} &
wait $!
RC=$?

python -m cg.proxy_audit "$EXP_DIR" > "$EXP_DIR/proxy/audit_job${SLURM_JOB_ID:-local}.txt" 2>&1
AUD=$?; tail -n 25 "$EXP_DIR/proxy/audit_job${SLURM_JOB_ID:-local}.txt"
[ $AUD -ne 0 ] && echo "!! PROXY AUDIT FAILED: a configured setting did not reach Air on every request"
cg_backup "$EXP_DIR"; cg_verify_backup "$EXP_DIR" || echo "!! durable backup not verified; copy $EXP_DIR manually"
python -m cg.report "$EXP_DIR" || true
echo "==== cg-air done rc=$RC audit=$AUD $(date) exp=$EXP_DIR ===="
exit $RC
