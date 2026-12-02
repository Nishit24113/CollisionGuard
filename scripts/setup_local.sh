#!/usr/bin/env bash
# One-time workstation setup for CollisionGuard (local Docker + ASU Air). Idempotent.
#   bash scripts/setup_local.sh
# Needs: Docker running, Python 3.12, about 120 GB free disk (task images), internet.
# Steps:
#   1. ./env (Python 3.12 venv) with pinned controller deps
#   2. pristine cooperbench==0.0.29 + patch set V2, then the pin check (hard fail on mismatch)
#   3. dataset (cooperbench prepare), checked against results/flash50_manifest.json
#   4. shared note cache (results/flash50_notes -> notes_v2), so every cell uses the SAME notes
#   5. pull the 20 flash task images (linux/amd64)
#   6. model-free test suite
set -euo pipefail
cd "$(dirname "$0")/.."
PY312=$(command -v python3.12 || true)
[ -n "$PY312" ] || { echo "!! python3.12 not found (macOS: brew install python@3.12)"; exit 2; }
docker info >/dev/null 2>&1 || { echo "!! Docker is not running"; exit 2; }

[ -x env/bin/python ] || "$PY312" -m venv env
env/bin/pip install -q --upgrade pip
env/bin/pip install -q -r requirements.txt -r requirements-cpp.txt
env/bin/pip install -q --force-reinstall --no-deps cooperbench==0.0.29
PATH="$PWD/env/bin:$PATH" bash scripts/patch_cooperbench.sh
env/bin/python -m cg.provenance --check

[ -f dataset/subsets/flash.json ] || env/bin/cooperbench prepare
env/bin/python - <<'PY'
# Every machine must evaluate the SAME task files. Compare this dataset with the
# reference manifest recorded on the first machine.
import json
from pathlib import Path
from cg.dataset_view import fingerprint_task_files
from cg.pairs import PairRef
ref = json.load(open("results/flash50_manifest.json"))
bad = [p["pair_id"] for p in ref["pairs"]
       if fingerprint_task_files(Path("dataset"), PairRef(p["repo"], p["task_id"], p["feat_a"], p["feat_b"])) != p["files"]]
if bad:
    raise SystemExit(f"!! dataset differs from the reference manifest for {len(bad)} pairs, e.g. {bad[:3]}. STOP, ask Rhythm.")
print(f"dataset matches reference manifest ({len(ref['pairs'])} pairs)")
PY

mkdir -p notes_v2 && cp -n results/flash50_notes/*.json notes_v2/ 2>/dev/null || true
echo "notes cache: $(ls notes_v2 | wc -l | tr -d ' ') notes"

bash scripts/pull_flash_images.sh
env/bin/python -m pytest -q tests
echo
echo "setup OK. Next: the evaluator gate (see docs/REPRODUCIBILITY.md)."
