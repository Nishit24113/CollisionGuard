#!/usr/bin/env bash
# Overnight model queue: ONE full-flash cell at a time, 8 shards each.
#   nohup bash scripts/run_queue.sh > logs/queue.log 2>&1 &
# For each model in QUEUE:
#   1. wait until no other flash cell is running (DeepSeek first);
#   2. SMOKE: 4 typical pairs x {no_note, note} x 1 rep in a separate cell
#      (air-<slug>-smoke). Gate: >= 6/8 trials valid AND >= 12/16 agent patches non-empty
#      (catches harness-incompatible models like gpt-oss, and laguna-style time-outs);
#   3. FULL: 8 shards of scripts/run_flash50.sh (typst skipped). Watchdog: stop the model
#      if it has < 30 valid trials after 3 h, or after MAX_H hours in total (partial cell,
#      reported with its missing rate);
#   4. aggregate + paired tables -> results/<slug>_flash_final_tables.md; next model.
# Every decision is appended to logs/queue.log. Keys: VOYAGER_API_KEY_N01..N08.
set -uo pipefail
cd "$(dirname "$0")/.."
QUEUE=(${CG_QUEUE:-mimo-v2-6-flash qwen36-35b-a3b glm-5-3 gemma4-31b-it qwen38-27b granite41-30b})
MAX_H=${CG_QUEUE_MAX_H:-10}
KEYS=(${CG_QUEUE_KEYS:-VOYAGER_API_KEY_N01 VOYAGER_API_KEY_N02 VOYAGER_API_KEY_N03 VOYAGER_API_KEY_N04 VOYAGER_API_KEY_N05 VOYAGER_API_KEY_N06 VOYAGER_API_KEY_N07 VOYAGER_API_KEY_N08})
NSH=${#KEYS[@]}                       # one shard per key
NOWAIT=${CG_QUEUE_NOWAIT_FIRST:-0}    # 1 = start the first model without waiting for idle
SMOKE_PAIRS='[pallets_jinja_task/task1559/f1-f8, pallets_click_task/task2068/f1-f6, pillow_task/task25/f1-f5, openai_tiktoken_task/task0/f2-f9]'
export CG_SKIP_REPOS=typst_task
log() { echo ">> [queue] $* $(date)"; }

slug() { echo "$1" | tr -d '.' | sed 's/-//g'; }
effort() { case "$1" in glm-5-3) echo low;; *) echo null;; esac; }

write_cfg() {  # model slug
  local m=$1 s=$2
  [ -f config/air_${s}_flash.yaml ] || cat > config/air_${s}_flash.yaml <<EOF
# FULL FLASH, overnight queue cell: $m workers (both roles), mini-SWE-agent, raw merge,
# all 50 flash pairs, 3 reps. Identical to air_glm_flash.yaml except the worker model
# (same fixed GLM planner, so the same notes: results/flash50_notes/).
# Passed cg.preflight 2026-11-09 (results/preflight_candidates/$m.json).
base: air_glm_flash.yaml
model:
  name: $m
  reasoning_effort: $(effort $m)
experiment:
  id: air-${s}-flash
EOF
  [ -f config/air_${s}_smoke.yaml ] || cat > config/air_${s}_smoke.yaml <<EOF
# SMOKE for the overnight queue (not analysed): 4 typical pairs x 2 conditions x 1 rep.
base: air_${s}_flash.yaml
experiment:
  id: air-${s}-smoke
  pairs: $SMOKE_PAIRS
  reps: 1
EOF
}

wait_idle() {
  while pgrep -f "cg.run_experiment --config config/air_.*_(flash|smoke).yaml" >/dev/null; do sleep 120; done
}

launch() {  # cfg nsh logprefix [smoke] -> PIDS
  PIDS=()
  for ((i=0; i<$2; i++)); do
    k=${KEYS[$i]}
    if [ "${4:-}" = smoke ]; then   # one pass, 1 rep (run_flash50 would add reps 1-2)
      CG_CONFIG=$1 CG_SHARD=$i CG_NUM_SHARDS=$2 CG_KEY_LABEL=$k CG_REPS=1 PYTHONUNBUFFERED=1 \
        bash scripts/run_local.sh > logs/$3_s$i.log 2>&1 < /dev/null &
    else
      CELL=$1 SHARD=$i NSH=$2 KEY=$k bash scripts/run_flash50.sh > logs/$3_s$i.log 2>&1 < /dev/null &
    fi
    PIDS+=($!); sleep 3
  done
}

any_alive() { local p; for p in "${PIDS[@]}"; do kill -0 "$p" 2>/dev/null && return 0; done; return 1; }

stop_model() {  # cfg
  kill "${PIDS[@]}" 2>/dev/null
  pkill -f "cg.run_experiment --config $1" 2>/dev/null; sleep 5
  local d; d=$(ls -d experiments/$(grep -m1 "^  id:" "$1" | awk '{print $2}')__* 2>/dev/null | head -1)
  [ -n "$d" ] && bash scripts/stop_cell.sh "${d##*__}"
}

valid() {  # expdir -> "<valid trials> <nonempty agent patches> <agents>"
  env/bin/python - "$1" <<'EOF'
import json,glob,sys
ok=ne=ag=0
for f in glob.glob(sys.argv[1]+'/trials_shard*.jsonl'):
    for l in open(f):
        try: r=json.loads(l)
        except Exception: continue
        if r.get("status")!="ok" or str(r.get("repo","")).startswith("typst"): continue
        ok+=1; pb=(r.get("extra") or {}).get("patch_bytes") or {}
        ag+=2; ne+=sum(1 for v in pb.values() if v)
print(ok,ne,ag)
EOF
}

if [ "${1:-}" = --configs-only ]; then
  for m in "${QUEUE[@]}"; do write_cfg "$m" "$(slug "$m")"; echo "config/air_$(slug "$m")_{flash,smoke}.yaml"; done; exit 0
fi

for m in "${QUEUE[@]}"; do
  s=$(slug "$m"); write_cfg "$m" "$s"
  if [ "$NOWAIT" = 1 ]; then NOWAIT=0; log "starting $m without waiting (user request)"; else log "waiting for idle machine before $m"; wait_idle; fi
  # ---- smoke ----
  log "$m SMOKE start"
  launch config/air_${s}_smoke.yaml 4 q_${s}_smoke smoke; wait "${PIDS[@]}"
  sd=$(ls -d experiments/air-${s}-smoke__* | head -1); read ok ne ag < <(valid "$sd")
  log "$m SMOKE result: valid=$ok/8 nonempty_patches=$ne/$ag"
  if [ "$ok" -lt 6 ] || [ "$ne" -lt 12 ]; then log "$m SKIPPED (failed smoke gate)"; continue; fi
  # ---- full ----
  log "$m FULL start ($NSH shards: ${KEYS[*]}; max ${MAX_H}h)"
  launch config/air_${s}_flash.yaml $NSH q_${s}_flash; t0=$(date +%s); why=complete
  while any_alive || pgrep -f "cg.run_experiment --config config/air_${s}_flash.yaml" >/dev/null; do
    sleep 300; el=$(( ($(date +%s)-t0)/3600 ))
    fd=$(ls -d experiments/air-${s}-flash__* 2>/dev/null | head -1)
    [ -n "$fd" ] && read ok ne ag < <(valid "$fd") || ok=0
    if [ $el -ge 3 ] && [ "$ok" -lt 30 ]; then why="too slow (<30 valid after 3h)"; stop_model config/air_${s}_flash.yaml; break; fi
    if [ $el -ge "$MAX_H" ]; then why="time cap ${MAX_H}h"; stop_model config/air_${s}_flash.yaml; break; fi
  done
  fd=$(ls -d experiments/air-${s}-flash__* | head -1)
  env/bin/python -m cg.aggregate "$fd" | tail -1
  env/bin/python scripts/cell_tables.py "$fd" > results/${s}_flash_final_tables.md 2>&1
  read ok ne ag < <(valid "$fd")
  log "$m FULL done: $why; valid=$ok/276; tables -> results/${s}_flash_final_tables.md"
done
log "QUEUE FINISHED"
