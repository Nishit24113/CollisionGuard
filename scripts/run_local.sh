#!/usr/bin/env bash
# Workstation launcher: CooperBench task containers in local Docker, models on ASU Air.
# Same pipeline as scripts/run_sol_api.sbatch: pin check -> recording proxy -> preflight
# (worker + planner) -> notes, then trials (resumable) -> proxy audit -> report.
#
#   CG_KEY_LABEL=VOYAGER_API_KEY_02 CG_CONFIG=config/air_glm_mswe.yaml CG_LIMIT=2 \
#     bash scripts/run_local.sh
#
# Key: ONE key per invocation, read by label from CG_KEYS_FILE (default
# ~/.config/collisionguard/air_keys). It is never printed. Only the label and a sha256
# fingerprint are recorded.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="$ROOT/env/bin/python"
: "${CG_CONFIG:?set CG_CONFIG}"
KEYS="${CG_KEYS_FILE:-$HOME/.config/collisionguard/air_keys}"
LBL="${CG_KEY_LABEL:-VOYAGER_API_KEY}"
OPENAI_API_KEY=$(awk -v k="$LBL" 'index($0, k"=")==1 {sub(/^[^=]*=/,""); print; exit}' "$KEYS")
[ -n "$OPENAI_API_KEY" ] || { echo "!! no key $LBL in $KEYS"; exit 2; }
UPSTREAM=$(awk 'index($0,"VOYAGER_BASE_URL=")==1 {sub(/^[^=]*=/,""); print; exit}' "$KEYS")
UPSTREAM="${UPSTREAM:-https://openai.rc.asu.edu/v1}"
export OPENAI_API_KEY CG_KEY_LABEL="$LBL"
export CG_KEY_FP=$(printf %s "$OPENAI_API_KEY" | shasum -a 256 | cut -c1-8)
export CG_BACKEND=docker CG_ENGINE=air CG_ROOT="$ROOT"
export CG_RUNS_ROOT="${CG_RUNS_ROOT:-$ROOT/experiments}" CG_NOTES_DIR="${CG_NOTES_DIR:-$ROOT/notes_v2}"
export CG_JOB_PREFIX="cglocal$$-"
JOB="local$$_$(date +%Y%m%d_%H%M%S)"

"$PY" -m cg.provenance --check >/dev/null || { "$PY" -m cg.provenance --check; exit 3; }
EXP_DIR=$("$PY" -c "
from cg.run_experiment import load_config
from cg.provenance import config_identity
c=load_config('$CG_CONFIG'); h,_=config_identity(c)
print(f\"{c['paths']['runs_root']}/{c['experiment']['id']}__{h}\")") || exit 3
mkdir -p "$EXP_DIR/proxy" "$EXP_DIR/preflight" "$EXP_DIR/launcher_logs"
LOG="$EXP_DIR/launcher_logs/$JOB.log"
exec > >(tee -a "$LOG") 2>&1
echo ">> $JOB config=$CG_CONFIG key=$LBL(fp $CG_KEY_FP) exp=$EXP_DIR $(date)"

PORT=$("$PY" -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])")
"$PY" -m cg.record_proxy --upstream "$UPSTREAM" --port "$PORT" --timeout "${CG_PROXY_TIMEOUT:-900}" \
    --log "$EXP_DIR/proxy/${JOB}.jsonl" > "$EXP_DIR/launcher_logs/${JOB}_proxy.log" 2>&1 &
PROXY=$!
export CG_API_BASE="http://127.0.0.1:${PORT}/v1" CG_PLANNER_API_BASE="http://127.0.0.1:${PORT}/v1"
for i in $(seq 1 30); do (exec 3<>/dev/tcp/127.0.0.1/$PORT) 2>/dev/null && break; sleep 1; done
cleanup(){ kill "$PROXY" 2>/dev/null
           ids=$(docker ps -aq --filter "label=cg.job=$CG_JOB_PREFIX"); [ -n "$ids" ] && docker rm -f $ids >/dev/null; }
trap cleanup EXIT INT TERM

# Up to 3 preflight tries per role: some models (DeepSeek) sometimes keep re-verifying
# the file past the turn allowance, which is behaviour noise, not a broken endpoint. A
# real failure (bad key, missing model, no tool calls) fails all 3. Every try is kept.
for ROLE in worker planner; do
  ok=""
  for TRY in 1 2 3; do
    if "$PY" -m cg.preflight --from-config "$CG_CONFIG" --role "$ROLE" \
        --out "$EXP_DIR/preflight/${ROLE}_${JOB}_try${TRY}.json"; then ok=1; break; fi
    echo ">> $ROLE preflight try $TRY failed; retrying"; sleep 5
  done
  [ -n "$ok" ] || { echo "!! $ROLE preflight FAILED (3 tries)"; exit 4; }
done

"$PY" -m cg.run_experiment --config "$CG_CONFIG" --shard "${CG_SHARD:-0}" --num-shards "${CG_NUM_SHARDS:-1}" \
    ${CG_LIMIT:+--limit $CG_LIMIT} ${CG_REPS:+--reps $CG_REPS} ${CG_NOTES_ONLY:+--notes-only}
RC=$?
"$PY" -m cg.proxy_audit "$EXP_DIR" > "$EXP_DIR/proxy/audit_${JOB}.txt" 2>&1; AUD=$?
tail -n 30 "$EXP_DIR/proxy/audit_${JOB}.txt"
"$PY" -m cg.report "$EXP_DIR" || true
echo "==== $JOB done rc=$RC audit=$AUD $(date) ===="
exit $RC
