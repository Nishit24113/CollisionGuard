"""Aggregate CollisionGuard trial rows into the headline table.

Usage:
    python -m cg.report                       # reads runs/*.jsonl
    python -m cg.report runs/flash32_shard_*.jsonl

Reports, per condition (no_note vs note):
  - n trials, both_passed count (CooperBench's headline metric)
  - among trials where BOTH agents applied a patch (the only valid merge
    measurements), the merge-outcome breakdown:
      naiveClean  = both patches merged with no conflict          (low collision)
      unionResc   = naive conflicted, union fallback rescued it    (medium collision)
      hardConf    = naive AND union both failed                    (high collision)
The note's coordination value shows up as a shift toward naiveClean (fewer raw
conflicts), per CooperBench's finding that coordination cuts raw conflicts even
when it does not move final success.
"""
from __future__ import annotations

import glob
import json
import sys
from collections import Counter


def _rows(patterns: list[str]) -> list[dict]:
    files: list[str] = []
    for pat in patterns:
        files.extend(glob.glob(pat))
    rows = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if ln:
                    rows.append(json.loads(ln))
    return rows


def _apply(r: dict) -> tuple[str | None, str | None]:
    d = (r.get("extra") or {}).get("apply_status") or {}
    return d.get("agent1"), d.get("agent2")


def _both_applied(r: dict) -> bool:
    a, b = _apply(r)
    return a == "applied" and b == "applied"


def _strategy(r: dict) -> str | None:
    return (r.get("extra") or {}).get("merge_strategy")


def main(argv: list[str]) -> None:
    patterns = argv[1:] or ["runs/*.jsonl"]
    rows = _rows(patterns)
    if not rows:
        print("no rows found for", patterns)
        return
    models = sorted({r.get("model", "") for r in rows})
    print(f"TRIALS {len(rows)} | pairs {len(set(r['pair_id'] for r in rows))} "
          f"| both_passed {sum(bool(r['success']) for r in rows)} | models {models}")
    # Engagement (both/one/none applied) is measured over COMPLETED trials only
    # (error is None) — a failure row has no apply_status and would otherwise be
    # miscounted as "noneApplied". Merge-outcome columns are over bothApplied.
    print(f"{'cond':8}{'n':>4}{'comp':>5}{'pass':>5}{'both':>5}{'one':>5}{'none':>5}"
          f"{'naiveCln':>9}{'unionRsc':>9}{'hardCnf':>8}")
    for cond in ("no_note", "note"):
        sub = [r for r in rows if r["condition"] == cond]
        if not sub:
            continue
        comp = [r for r in sub if r.get("error") is None]
        both = one = none = 0
        for r in comp:
            a, b = _apply(r)
            aa, bb = (a == "applied"), (b == "applied")
            if aa and bb:
                both += 1
            elif aa or bb:
                one += 1
            else:
                none += 1
        ba = [r for r in comp if _both_applied(r)]
        nc = sum(1 for r in ba if _strategy(r) == "naive" and r.get("merged_clean"))
        ur = sum(1 for r in ba if _strategy(r) == "union")
        hc = sum(1 for r in ba if r.get("textual_conflict")
                 or (_strategy(r) == "naive" and not r.get("merged_clean")))
        npass = sum(bool(r["success"]) for r in sub)
        print(f"{cond:8}{len(sub):>4}{len(comp):>5}{npass:>5}{both:>5}{one:>5}{none:>5}"
              f"{nc:>9}{ur:>9}{hc:>8}")
    print("merge strategy:", dict(Counter(_strategy(r) for r in rows)))
    print("both_passed by strategy:",
          {s: f"{sum(bool(r['success']) for r in rows if _strategy(r) == s)}/"
              f"{sum(1 for r in rows if _strategy(r) == s)}"
           for s in sorted(set(_strategy(r) for r in rows), key=lambda x: str(x))})


if __name__ == "__main__":
    main(sys.argv)
