"""Merge all per-shard trial JSONLs into one dataset + print a summary.

    python -m cg.aggregate [runs_dir]

Produces runs_dir/all_trials.jsonl (deduped by pair_id,condition,rep — last wins)
and prints per-condition success/merge stats plus how many pairs have BOTH
conditions (needed for the treatment-effect / benefit estimate downstream).
"""
from __future__ import annotations

import glob
import json
import sys
from collections import defaultdict
from pathlib import Path


def main() -> None:
    runs_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "runs")
    rows = []
    for f in sorted(glob.glob(str(runs_dir / "*.jsonl"))):
        if Path(f).name == "all_trials.jsonl":
            continue
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))

    seen: dict[tuple, dict] = {}
    for r in rows:
        seen[(r.get("pair_id"), r.get("condition"), r.get("rep"))] = r
    rows = list(seen.values())

    out = runs_dir / "all_trials.jsonl"
    with open(out, "w", encoding="utf-8") as g:
        for r in rows:
            g.write(json.dumps(r, ensure_ascii=False) + "\n")

    by = defaultdict(lambda: defaultdict(int))
    for r in rows:
        c = r.get("condition", "?")
        by[c]["n"] += 1
        by[c]["success"] += int(bool(r.get("success")))
        by[c]["merged_clean"] += int(bool(r.get("merged_clean")))
        by[c]["conflict"] += int(bool(r.get("textual_conflict")))
        by[c]["error"] += int(bool(r.get("error")))

    print(f"{len(rows)} unique trials -> {out}")
    for c, d in sorted(by.items()):
        n = d["n"] or 1
        print(f"  [{c}] n={d['n']}  success={d['success']} ({100*d['success']/n:.1f}%)  "
              f"merged_clean={d['merged_clean']}  conflict={d['conflict']}  errored={d['error']}")

    pairs = defaultdict(set)
    for r in rows:
        pairs[r.get("pair_id")].add(r.get("condition"))
    both = sum(1 for cs in pairs.values() if {"no_note", "note"} <= cs)
    print(f"  pairs with BOTH conditions present: {both}/{len(pairs)}  "
          f"(these are usable for the coordination-benefit estimate)")


if __name__ == "__main__":
    main()
