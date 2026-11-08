#!/usr/bin/env bash
# Drive one shard of a full-flash cell: rep 0 for every pair first, then reps 1-2.
# Resumable: rerun the same command and finished trials are skipped.
#   CELL=config/air_glm_flash.yaml SHARD=0 NSH=2 KEY=VOYAGER_API_KEY_02 bash scripts/run_flash50.sh
set -uo pipefail
cd "$(dirname "$0")/.."
export PYTHONUNBUFFERED=1 CG_CONFIG="$CELL" CG_SHARD="$SHARD" CG_NUM_SHARDS="$NSH" CG_KEY_LABEL="$KEY"
echo ">> flash50 $CELL shard $SHARD/$NSH key $KEY start $(date)"
CG_REPS=1 bash scripts/run_local.sh; RC0=$?; echo ">> rep-0 pass rc=$RC0 $(date)"
# a failed rep-0 pass (e.g. preflight, exit 4) must not fall through into reps 1-2: that
# would break the predeclared order (rep 0 for every pair first)
[ $RC0 -eq 0 ] || { echo "!! rep-0 pass failed; NOT starting reps 1-2. Fix, then rerun this command"; exit $RC0; }
CG_REPS=3 bash scripts/run_local.sh; echo ">> reps-1..2 pass rc=$? $(date)"
echo ">> flash50 $CELL shard $SHARD/$NSH DONE $(date)"
