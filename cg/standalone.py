"""Individual completion: test each worker's EXISTING patch against its own suite.

    python -m cg.standalone runs/<experiment_dir> [--shard K --num-shards N]

For every status=ok trial row, takes agent{f}.patch from the trial's cooperbench log
dir and runs feature f's hidden tests on base + that patch alone. This measures
"did this agent complete its own feature", which is not the same quantity as a fresh
solo agent run. Results go to <exp>/standalone_shard<k>.jsonl, keyed by
(pair_id, condition, rep, attempt, feature). cg.report joins them in. Resumable.
An empty patch is recorded as complete=False (base controls show base fails).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from . import backend
from .controls import run_feature_tests
from .provenance import check_cooperbench
from .schema import append_jsonl, read_jsonl


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("exp_dir")
    ap.add_argument("--dataset", default=None)
    ap.add_argument("--shard", type=int, default=int(os.environ.get("SLURM_ARRAY_TASK_ID", 0)))
    ap.add_argument("--num-shards", type=int, default=1)
    ap.add_argument("--timeout", type=int, default=1800)
    a = ap.parse_args()
    check_cooperbench(strict=True)
    backend.install()
    exp = Path(a.exp_dir)
    ds = Path(a.dataset or os.path.expandvars("/scratch/$USER/collisionguard/dataset"))
    out = exp / f"standalone_shard{a.shard}.jsonl"
    done = set()
    for f in exp.glob("standalone_shard*.jsonl"):
        for r in read_jsonl(f):
            done.add((r["pair_id"], r["condition"], r["rep"], r["attempt"], r["feature"]))
    rows = [r for f in sorted(exp.glob("trials_shard*.jsonl")) for r in read_jsonl(f)
            if r.get("status") == "ok"]
    rows = [r for i, r in enumerate(rows) if i % a.num_shards == a.shard]
    print(f"standalone: {len(rows)} ok trials in this shard")
    for r in rows:
        ej = Path((r.get("extra") or {}).get("eval_path", ""))
        repo, tid = r["repo"], int(r["extra"]["task_id"] or r["pair_id"].split("/task")[1].split("/")[0])
        for role, f in zip(("A", "B"), r["extra"]["feature_ids"]):
            k = (r["pair_id"], r["condition"], r["rep"], r["attempt"], f)
            if k in done:
                continue
            p = ej.parent / f"agent{f}.patch"
            patch = p.read_text() if p.exists() else ""
            if not patch.strip():
                res = {"passed": False, "exit_code": None, "tests_passed": 0, "tests_failed": 0,
                       "error": None, "note": "empty_patch"}
            else:
                res = run_feature_tests(repo, tid, int(f), patch, ds, a.timeout)
                res.pop("output", None)
            append_jsonl(out, {"pair_id": r["pair_id"], "condition": r["condition"], "rep": r["rep"],
                               "attempt": r["attempt"], "config_hash": r.get("config_hash"),
                               "feature": f, "role": role,
                               "complete": res["passed"] if not res.get("error") else None, **res})
            print(f"  {r['pair_id']} {r['condition']} r{r['rep']} {role}(f{f}): "
                  f"{res.get('error') or res['passed']}")


if __name__ == "__main__":
    main()
