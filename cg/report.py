"""Summarize CollisionGuard trial rows.

    python -m cg.report runs/<experiment_dir>            # new-format experiment dir
    python -m cg.report 'results/flash_v3/*.jsonl'        # legacy rows (flash_v3)

New-format rows are grouped by config_hash: different configurations are NEVER
pooled. `None` fields are counted as UNKNOWN, never as 0/False.

Columns (per condition):
  sched     trials the design calls for (pairs x reps; note arm minus blocked notes)
  ok        trials with a usable evaluator outcome
  infra     trials that exhausted their attempts without one (MISSING, not failures)
  bothApp   both patches applied
  rawConf   raw (naive) merge conflicted, among bothApp
  mergedF   merged clean but a suite failed on the merged tree
  SUCCESS   primary label: both applied + clean merge (merge_mode) + both suites pass
  upBP      upstream both_passed (NOT the label; includes solo-agent1 fallback)
  indA/indB individual completion from cg.standalone (k/n measured)
  tokens    summed prompt+completion over trials that reported usage (n unknown)
"""
from __future__ import annotations

import glob
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def _read(path: str) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            ln = ln.strip()
            if ln:
                try:
                    rows.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    return rows


def _apply(r: dict) -> tuple:
    d = (r.get("extra") or {}).get("apply_status") or {}
    return d.get("agent1"), d.get("agent2")


def _strategy(r: dict):
    return (r.get("extra") or {}).get("merge_strategy")


def legacy_report(rows: list[dict]) -> None:
    print("LEGACY rows (pre-baselines-first schema). Tokens / individual completion / "
          "textual_conflict in these rows are DEFAULTS, not measurements.")
    print(f"TRIALS {len(rows)} | pairs {len(set(r['pair_id'] for r in rows))} "
          f"| upstream both_passed {sum(bool(r.get('success')) for r in rows)} "
          f"| models {sorted({r.get('model', '') for r in rows})}")
    print(f"{'cond':8}{'n':>4}{'comp':>5}{'both':>5}{'one':>5}{'none':>5}{'naiveCln':>9}{'unionRsc':>9}")
    for cond in ("no_note", "note"):
        sub = [r for r in rows if r["condition"] == cond]
        comp = [r for r in sub if r.get("error") is None]
        c = Counter()
        for r in comp:
            a, b = _apply(r)
            c[(a == "applied") + (b == "applied")] += 1
        ba = [r for r in comp if _apply(r) == ("applied", "applied")]
        nc = sum(1 for r in ba if _strategy(r) == "naive" and r.get("merged_clean"))
        ur = sum(1 for r in ba if _strategy(r) == "union")
        print(f"{cond:8}{len(sub):>4}{len(comp):>5}{c[2]:>5}{c[1]:>5}{c[0]:>5}{nc:>9}{ur:>9}")
    print("errors:", dict(Counter(r.get("error") for r in rows)))


def _frac(rows, fn) -> str:
    vals = [fn(r) for r in rows]
    known = [v for v in vals if v is not None]
    return f"{sum(bool(v) for v in known)}/{len(known)}" + (f"(?{len(vals) - len(known)})"
                                                            if len(known) < len(vals) else "")


def experiment_report(exp_dir: Path) -> None:
    rows = [r for f in sorted(exp_dir.glob("trials_shard*.jsonl")) for r in _read(str(f))]
    attempts = [r for f in sorted(exp_dir.glob("attempts_shard*.jsonl")) for r in _read(str(f))]
    notes = [r for r in _read(str(exp_dir / "notes_status.jsonl"))] \
        if (exp_dir / "notes_status.jsonl").exists() else []
    stand = [r for f in sorted(exp_dir.glob("standalone_shard*.jsonl")) for r in _read(str(f))]
    ident = json.loads((exp_dir / "identity.json").read_text()) if (exp_dir / "identity.json").exists() else {}
    man = json.loads((exp_dir / "manifest.json").read_text()) if (exp_dir / "manifest.json").exists() else {}
    cfg = ident.get("config", {})
    exp = cfg.get("experiment", {})
    reps = exp.get("reps", 1)
    n_pairs = len(man.get("pairs", []))
    blocked = {r["pair_id"] for r in notes if r.get("status") == "blocked"} - \
              {r["pair_id"] for r in notes if r.get("status") == "ok"}

    print(f"EXPERIMENT {exp_dir.name}")
    idn = ident.get("identity", {})
    print(f"  worker={idn.get('worker_model')} harness={idn.get('worker_harness')} "
          f"reasoning={(idn.get('worker_sampling') or {}).get('reasoning_effort')} "
          f"merge={idn.get('merge_mode')} note_prompt={idn.get('note_prompt_version')} "
          f"planner={(idn.get('planner') or {}).get('name')}")
    print(f"  pairs in manifest={n_pairs} reps={reps} | notes blocked={len(blocked)} | "
          f"attempts logged={len(attempts)} ({Counter(a.get('error') for a in attempts if a.get('status') != 'ok')})")
    hashes = Counter(r.get("config_hash") for r in rows)
    if len(hashes) > 1:
        print(f"  !! multiple config hashes in one dir: {dict(hashes)}")

    # per-trial usage measured at the recording proxy (cooperbench's result.json may report 0)
    ptok: dict = defaultdict(lambda: {"prompt": 0, "completion": 0, "reasoning": None, "n": 0})
    for pf in sorted((exp_dir / "proxy").glob("*.jsonl")) if (exp_dir / "proxy").exists() else []:
        for q in _read(str(pf)):
            u = (q.get("response") or {}).get("usage") or {}
            if q.get("trial") and u:
                t = ptok[q["trial"]]
                t["prompt"] += u.get("prompt_tokens") or 0
                t["completion"] += u.get("completion_tokens") or 0
                rt = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
                if rt is not None:                 # absent = NOT REPORTED, not zero
                    t["reasoning"] = (t["reasoning"] or 0) + rt
                t["n"] += 1
    ptok = dict(ptok)
    chash = ident.get("config_hash", "")

    def _tag(r):
        return f"{r.get('config_hash') or chash}_{r['pair_id'].replace('/', '_')}_{r['condition']}_r{r['rep']}_a{r.get('attempt', 0)}"

    sidx = defaultdict(dict)
    for s in stand:
        sidx[(s["pair_id"], s["condition"], s["rep"], s["attempt"])][s["role"]] = s.get("complete")

    print(f"\n{'cond':8}{'sched':>6}{'ok':>5}{'infra':>6}{'bothApp':>9}{'rawConf':>9}{'mergedF':>9}"
          f"{'SUCCESS':>9}{'upBP':>6}{'indA':>9}{'indB':>9}  tokens")
    for cond in exp.get("conditions", ["no_note", "note"]):
        sub = [r for r in rows if r["condition"] == cond]
        ok = [r for r in sub if r.get("status") == "ok"]
        infra = [r for r in sub if r.get("status") != "ok"]
        tried = {a["pair_id"] for a in attempts if a["condition"] == cond} | {r["pair_id"] for r in sub}
        sched = len(tried) * reps
        ba = [r for r in ok if (r.get("extra") or {}).get("both_applied")]
        raw_conf = _frac(ba, lambda r: r.get("textual_conflict"))
        merged_fail = sum(1 for r in ba if r.get("merged_clean") and not r.get("success"))
        succ = sum(1 for r in ok if r.get("success"))
        upbp = sum(1 for r in ok if (r.get("extra") or {}).get("upstream_both_passed"))
        key = lambda r: (r["pair_id"], r["condition"], r["rep"], r["attempt"])
        ind_a = _frac(ok, lambda r: sidx.get(key(r), {}).get("A"))
        ind_b = _frac(ok, lambda r: sidx.get(key(r), {}).get("B"))
        def _tok(r):
            if r.get("prompt_tokens") is not None:
                return (r["prompt_tokens"] or 0) + (r.get("completion_tokens") or 0)
            u = ptok.get(_tag(r))
            return None if u is None else u["prompt"] + u["completion"]
        tvals = [_tok(r) for r in ok]
        tok = [t for t in tvals if t is not None]
        tsum = sum(tok)
        print(f"{cond:8}{sched:>6}{len(ok):>5}{len(infra):>6}{len(ba):>9}{raw_conf:>9}{merged_fail:>9}"
              f"{succ:>9}{upbp:>6}{ind_a:>9}{ind_b:>9}  {tsum} ({len(ok) - len(tok)} unknown)")
        meas = [ptok[_tag(r)] for r in ok if _tag(r) in ptok]
        if meas:
            rs = [m["reasoning"] for m in meas if m["reasoning"] is not None]
            print(f"{'':8}  proxy-measured: {len(meas)} trials; reasoning tokens: "
                  + (f"{sum(rs)} ({len(meas) - len(rs)} not reported)" if rs else "not reported by gateway"))
    # paired, per-pair view: repetitions are measurements of the same pair
    by_pair = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r.get("status") == "ok":
            by_pair[r["pair_id"]][r["condition"]].append(bool(r.get("success")))
    both = [p for p, d in by_pair.items() if d.get("note") and d.get("no_note")]
    if both:
        diffs = [sum(by_pair[p]["note"]) / len(by_pair[p]["note"])
                 - sum(by_pair[p]["no_note"]) / len(by_pair[p]["no_note"]) for p in both]
        print(f"\npaired pairs={len(both)}: mean per-pair success(note) - success(no_note) = "
              f"{sum(diffs) / len(diffs):+.3f}; pairs improved={sum(d > 0 for d in diffs)} "
              f"worse={sum(d < 0 for d in diffs)} tied={sum(d == 0 for d in diffs)}")
        print("  (descriptive only; inference must be repository-aware and paired; see plan P4)")


def main(argv: list[str]) -> None:
    args = argv[1:] or ["runs/*.jsonl"]
    for a in args:
        p = Path(a)
        if p.is_dir() and (p / "identity.json").exists():
            experiment_report(p)
            continue
        if p.is_dir():                       # a runs root: report each experiment in it
            subs = sorted(d for d in p.iterdir() if (d / "identity.json").exists())
            for d in subs:
                experiment_report(d)
                print()
            if subs:
                continue
        files = sorted(glob.glob(a))
        rows = [r for f in files for r in _read(f)]
        if not rows:
            print("no rows found for", a)
            continue
        if all("config_hash" not in r for r in rows):
            legacy_report(rows)
        else:
            print("!! plain JSONL of new-format rows: pass the experiment DIRECTORY instead")


if __name__ == "__main__":
    main(sys.argv)
