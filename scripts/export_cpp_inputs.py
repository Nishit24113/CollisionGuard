#!/usr/bin/env python3
"""Export a baselines-first cell to the CPP normalized trial format + note cache.

    python scripts/export_cpp_inputs.py <experiment_dir> <worker_model> <out_dir>

Writes <out_dir>/trials.jsonl (one final row per (pair, condition, rep)) and
<out_dir>/notes/<pair_id with / -> __>.txt (the frozen cached notes, from
results/flash50_notes/). strict_success comes from cg.aggregate's validated strict
label (`success`, raw merge, both suites on the merged tree); infra rows become
evaluation_status "missing". note_hash is sha256 of the exact note text each note
trial received, so prepare's treatment-identity check sees any trial whose note
differs from the frozen note (the 2026-11-09 cache race) instead of hiding it.
"""
import glob, hashlib, json, sys
from pathlib import Path

exp, model, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
repo_root = Path(__file__).resolve().parent.parent
ident = json.load(open(exp / "identity.json"))
protocol = f"{exp.name}"
rows = [json.loads(l) for l in open(exp / "dataset.jsonl") if l.strip()]
(out / "notes").mkdir(parents=True, exist_ok=True)

canon = {}
for f in glob.glob(str(repo_root / "results/flash50_notes/*.json")):
    d = json.load(open(f))
    canon[d["meta"]["pair_id"]] = d["note"]
for pid, note in canon.items():
    (out / "notes" / (pid.replace("/", "__") + ".txt")).write_text(note, encoding="utf-8")

sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
seen, normalized, off_cache = set(), [], []
for r in rows:
    if r.get("model") != model:
        raise SystemExit(f"row model {r.get('model')!r} != {model!r}")
    k = (r["pair_id"], r["condition"], r["rep"])
    if k in seen:
        raise SystemExit(f"duplicate final row {k}")
    seen.add(k)
    valid = r["status"] == "ok"
    n = {"pair_id": r["pair_id"], "repo": r["repo"], "worker_model": model,
         "baseline_protocol": protocol, "condition": r["condition"], "rep": r["rep"],
         "evaluation_status": "valid" if valid else "missing"}
    if valid:
        n["strict_success"] = bool(r["success"])
    else:
        n["error"] = r.get("error") or "infra_error"
    if r["condition"] == "note" and valid:
        n["note_hash"] = sha(r["note"])
        if r["pair_id"] in canon and r["note"] != canon[r["pair_id"]]:
            # Decision 2026-11-10 (user): a trial that did not receive the frozen note
            # is not an observation of this treatment -> missing, never relabelled.
            off_cache.append(k)
            n = {k2: v for k2, v in n.items() if k2 not in ("strict_success", "note_hash")}
            n["evaluation_status"] = "missing"
            n["error"] = "treatment_mismatch: received a non-frozen note (2026-11-09 cache race)"
    normalized.append(n)

with open(out / "trials.jsonl", "w") as f:
    for n in sorted(normalized, key=lambda x: (x["pair_id"], x["condition"], x["rep"])):
        f.write(json.dumps(n) + "\n")
print(json.dumps({"cell": exp.name, "config_hash": ident.get("config_hash"), "rows": len(normalized),
                  "notes_exported": len(canon), "note_trials_off_frozen_note_marked_missing": off_cache}, indent=1))
