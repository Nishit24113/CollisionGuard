#!/usr/bin/env bash
# Pull the 20 CooperBench flash task images for linux/amd64 (3 in parallel). Idempotent.
#   bash scripts/pull_flash_images.sh
set -uo pipefail
cd "$(dirname "$0")/.."
env/bin/python - <<'PY' > /tmp/cg_flash_images.txt
import json
e = json.load(open("dataset/subsets/flash.json")); e = e if isinstance(e, list) else e.get("tasks", e)
for repo, tid in sorted({(x["repo"], x["task_id"]) for x in e}):
    print(f"akhatua/cooperbench-{repo.removesuffix('_task').replace('_', '-')}:task{tid}")
PY
have=$(docker images --format '{{.Repository}}:{{.Tag}}')
grep -vxF -f <(echo "$have") /tmp/cg_flash_images.txt > /tmp/cg_flash_missing.txt || true
echo "flash images: $(wc -l < /tmp/cg_flash_images.txt | tr -d ' ') total, $(wc -l < /tmp/cg_flash_missing.txt | tr -d ' ') to pull"
xargs -P 3 -I{} sh -c 'docker pull --platform linux/amd64 -q {} >/dev/null 2>&1 && echo "OK {}" || echo "FAIL {}"' < /tmp/cg_flash_missing.txt
