#!/usr/bin/env bash
# Cleanly stop one cell's runs before a restart:
#   bash scripts/stop_cell.sh <config_hash>
# 1. (caller stops the driver task first) kill leftover trial processes of THIS hash only
# 2. remove ONLY its containers (label cg.trial contains the first 6 hash chars)
# 3. move cooperbench log dirs of IN-FLIGHT attempts (no row in attempts_shard*.jsonl)
#    to cglogs_aborted/, so a restarted attempt can never reuse a half-written dir
set -uo pipefail
H="$1"; cd "$(dirname "$0")/.."
D=$(ls -d experiments/*__"$H"/ 2>/dev/null | head -1); [ -n "$D" ] || { echo "no experiment dir for $H"; exit 1; }
CFG=$(env/bin/python -c "import json;print(json.load(open('$D/identity.json'))['config']['experiment']['id'])")
# Stop the cell's DRIVER task first (that ends run_local/run_experiment/proxy). This only
# kills leftover trial processes, matched EXACTLY by this cell's hash in the run name.
for pg in $(ps -ax -o pgid,command | grep -F "cooper_run run -n ${H}_" | grep -v grep | awk '{print $1}' | sort -u); do
  kill -TERM -- -"$pg" 2>/dev/null && echo "TERM leftover trial pgid $pg"
done
sleep 3
docker ps -a --format '{{.ID}} {{.Label "cg.trial"}}' | awk -v h="${H:0:6}" 'index($2,h) {print $1}' | xargs -r docker rm -f >/dev/null && echo "containers for ${H:0:6} removed"
mkdir -p "$D/cglogs_aborted"
done_runs=$(cat "$D"/attempts_shard*.jsonl 2>/dev/null | env/bin/python -c "
import sys,json
for l in sys.stdin:
    a=json.loads(l); print(f\"{a['config_hash']}_{a['pair_id'].replace('/','_')}_{a['condition']}_r{a['rep']}_a{a['attempt']}\")")
for r in $(ls "$D/cglogs" 2>/dev/null); do
  grep -qxF "$r" <<<"$done_runs" || { mv "$D/cglogs/$r" "$D/cglogs_aborted/$r" && echo "moved in-flight $r"; }
done
echo "stopped $CFG ($H)"
