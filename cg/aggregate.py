"""Export one experiment's FINAL rows as a single analysis dataset.

    python -m cg.aggregate runs/<experiment_dir>   # -> <exp>/dataset.jsonl

Keys are (config_hash, pair_id, condition, rep). Rows from a different config hash
are refused, not merged. Standalone individual-completion results (cg.standalone)
are joined into individual_a_complete / individual_b_complete. Rows that were not
measured keep None. infra_error rows are kept but flagged; analyses must treat them
as missing.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .parse_eval import classify, provider_failure
from .schema import read_jsonl


def main() -> None:
    exp = Path(sys.argv[1])
    rows = [r for f in sorted(exp.glob("trials_shard*.jsonl")) for r in read_jsonl(f)]
    hashes = {r.get("config_hash") for r in rows}
    if len(hashes) > 1:
        raise SystemExit(f"!! {exp} mixes config hashes {hashes}; refusing to merge")
    stand = {}
    for f in exp.glob("standalone_shard*.jsonl"):
        for s in read_jsonl(f):
            stand[(s["pair_id"], s["condition"], s["rep"], s["attempt"], s["role"])] = s.get("complete")
    # Re-score every ok row from its raw eval.json with the CURRENT classifier, so a row
    # recorded by an older running process cannot keep a since-detected environment
    # failure (e.g. eval_oom) as a coding outcome. Reclassified rows are flagged.
    reclassified = 0
    for r in rows:
        ep = (r.get("extra") or {}).get("eval_path")
        if r.get("status") == "ok" and ep and Path(ep).exists():
            c = classify(json.loads(Path(ep).read_text()), r.get("merge_mode") or "raw")
            pf = provider_failure(Path(ep).parent / "result.json")
            if c["status"] != "ok" or pf:
                r["status"], r["error"], r["success"] = "infra_error", (pf or c["error"]), None
                r.setdefault("extra", {})["reclassified_by_aggregate"] = True
                reclassified += 1
    seen: dict[tuple, dict] = {}
    for r in rows:
        k = (r.get("config_hash"), r["pair_id"], r["condition"], r["rep"])
        if k in seen and seen[k].get("status") == "ok" and r.get("status") != "ok":
            continue                                    # never let an infra row replace an ok row
        for role, field in (("A", "individual_a_complete"), ("B", "individual_b_complete")):
            v = stand.get((r["pair_id"], r["condition"], r["rep"], r.get("attempt"), role))
            if v is not None:
                r[field] = v
        seen[k] = r
    out = exp / "dataset.jsonl"
    with out.open("w", encoding="utf-8") as g:
        for r in seen.values():
            g.write(json.dumps(r, ensure_ascii=False) + "\n")
    ok = sum(1 for r in seen.values() if r.get("status") == "ok")
    print(f"{len(seen)} trials ({ok} ok, {len(seen) - ok} infra/missing; "
          f"{reclassified} reclassified from raw eval.json) -> {out}")


if __name__ == "__main__":
    main()
