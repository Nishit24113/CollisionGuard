#!/usr/bin/env python3
"""Both-alone decomposition from standalone tests (no API).

    python scripts/bothalone.py experiments/<cell>__<hash>

Joins standalone_shard*.jsonl (each agent's patch applied ALONE on the base image and run
against its own hidden suite) with dataset.jsonl (joint outcome). For each valid trial:
  both_alone = both agents' patches pass their own suite in isolation
Then, per condition:
  both-alone rate; strict success given both-alone; and the decomposition of
  "clean merge but tests fail" into CAPABILITY loss (>=1 feature fails alone) vs
  INTEGRATION loss (both pass alone, merged tree fails).
Writes results/bothalone_<cell>.md.
"""
import json, sys, glob, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
cell = Path(sys.argv[1])
rows = [json.loads(l) for l in open(cell / "dataset.jsonl") if l.strip()]
sa = collections.defaultdict(dict)
for f in glob.glob(str(cell / "standalone_shard*.jsonl")):
    for l in open(f):
        if l.strip():
            s = json.loads(l)
            sa[(s["pair_id"], s["condition"], s["rep"], s["attempt"])][s["role"]] = s
pct = lambda n, d: f"{100*n/d:.1f}% ({n}/{d})" if d else "-"
L = [f"# Both-alone decomposition: {cell.name}", ""]
L += ["| Condition | Valid trials | With standalone results | Both pass alone | Exactly one passes alone | Neither | Strict success given both-alone | Strict success given not both-alone |", "|---|---|---|---|---|---|---|---|"]
per = {}
for c in ("no_note", "note"):
    tr = [r for r in rows if r["status"] == "ok" and r["condition"] == c and not r["repo"].startswith("typst")]
    got = [(r, sa.get((r["pair_id"], c, r["rep"], r.get("attempt", 0)))) for r in tr]
    got = [(r, s) for r, s in got if s and "A" in s and "B" in s]
    both = [(r, s) for r, s in got if s["A"]["passed"] and s["B"]["passed"]]
    one = [(r, s) for r, s in got if (bool(s["A"]["passed"]) != bool(s["B"]["passed"]))]
    none = [(r, s) for r, s in got if not s["A"]["passed"] and not s["B"]["passed"]]
    notboth = [(r, s) for r, s in got if not (s["A"]["passed"] and s["B"]["passed"])]
    per[c] = (tr, got, both, one, none, notboth)
    L.append(f"| {c} | {len(tr)} | {len(got)} | {pct(len(both), len(got))} | {pct(len(one), len(got))} | {pct(len(none), len(got))} | {pct(sum(r['success'] for r, _ in both), len(both))} | {pct(sum(r['success'] for r, _ in notboth), len(notboth))} |")
L += ["", "## Where do clean-merge test failures come from?", "", "| Condition | Clean merge, tests fail | Capability loss (>=1 fails alone) | Integration loss (both pass alone, merged fails) |", "|---|---|---|---|"]
for c in ("no_note", "note"):
    tr, got, both, one, none, notboth = per[c]
    cmf = [(r, s) for r, s in got if r.get("merged_clean") and not r["success"]]
    cap = [x for x in cmf if not (x[1]["A"]["passed"] and x[1]["B"]["passed"])]
    integ = [x for x in cmf if x[1]["A"]["passed"] and x[1]["B"]["passed"]]
    L.append(f"| {c} | {len(cmf)} | {pct(len(cap), len(cmf))} | {pct(len(integ), len(cmf))} |")
L += ["", "## Conflicts: were both features individually correct?", "", "| Condition | Raw conflicts | Both pass alone (coordination was the only problem) |", "|---|---|---|"]
for c in ("no_note", "note"):
    tr, got, *_ = per[c]
    conf = [(r, s) for r, s in got if r.get("textual_conflict")]
    L.append(f"| {c} | {len(conf)} | {pct(sum(1 for r, s in conf if s['A']['passed'] and s['B']['passed']), len(conf))} |")
md = "\n".join(L) + "\n"
(ROOT / "results" / f"bothalone_{cell.name}.md").write_text(md)
print(md)
