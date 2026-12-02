#!/usr/bin/env python3
"""Replay evaluation of note-allocation policies on frozen coding outcomes.

    python scripts/selector_eval.py --trials <cpp trials.jsonl> --pairs <cpp pairs.jsonl> \
        --cpp-scores <cpp artifacts dir> --struct-scores <struct scores.jsonl> \
        --budgets 0.10 0.25 0.50 --out results/selector_glm.md

Cohort = available: per pair and arm, mean strict success over valid reps; pairs need >=1
valid rep in both arms. Policy value V(pi) = mean over pairs of (note rate if selected else
no-note rate). Quota = floor(budget * n_pairs), global ranking. Random = exact expectation
(budget-weighted mix). Uplift intervals: 10k repository-cluster bootstrap draws (seed 0) of
policy - random. Ties in a score are broken by pair_id (deterministic, outcome-blind).
Policies: random, note_all, similarity (token Jaccard of feature texts), risk (1-q0),
direct, matched, cpp, note_only, no_gate, k1, struct, struct_symbol, struct_risk, oracle.
"""
import argparse, json, random, re, collections, glob
from pathlib import Path


def tok(s):
    return set(re.findall(r"[a-z_][a-z0-9_]{2,}", s.lower()))


def load(args):
    trials = [json.loads(l) for l in open(args.trials) if l.strip()]
    pairs = {json.loads(l)["pair_id"]: json.loads(l) for l in open(args.pairs) if l.strip()}
    by = collections.defaultdict(lambda: {"no_note": [], "note": []})
    for t in trials:
        if t["evaluation_status"] == "valid":
            by[t["pair_id"]][t["condition"]].append(1.0 if t["strict_success"] else 0.0)
    rates = {p: {a: sum(v) / len(v) for a, v in d.items()} for p, d in by.items() if d["no_note"] and d["note"]}
    scores = collections.defaultdict(dict)
    if args.cpp_scores:
        for f in glob.glob(str(Path(args.cpp_scores) / "scores" / "*.json")):
            d = json.load(open(f))
            if d.get("status") != "ok":
                continue
            s = d["scores"]; p = d["pair_id"]
            if "cpp" in s:
                c = s["cpp"]
                scores[p].update(cpp=c["cpp"], note_only=c["note_only"], no_gate=c["without_requirement_gate"],
                                 k1=c["k1_reuse"], risk=c["probe_risk"])
            if "direct" in s:
                scores[p]["direct"] = s["direct"]
            if "matched" in s:
                scores[p]["matched"] = s["matched"]
    if args.struct_scores:
        for l in open(args.struct_scores):
            d = json.loads(l); s = d["scores"]
            scores[d["pair_id"]].update(struct=s["struct"], struct_symbol=s["struct_symbol"], struct_risk=s["risk"])
    for p, q in pairs.items():
        scores[p]["similarity"] = len(tok(q["task_a"]) & tok(q["task_b"])) / max(1, len(tok(q["task_a"]) | tok(q["task_b"])))
        scores[p]["note_all"] = 1.0
    for p in rates:
        scores[p]["oracle"] = rates[p]["note"] - rates[p]["no_note"]
    return rates, scores, pairs


def value(rates, selected):
    return sum(rates[p]["note"] if p in selected else rates[p]["no_note"] for p in rates) / len(rates)


def select(rates, scores, policy, quota):
    cands = [p for p in rates if policy in scores.get(p, {})]
    if len(cands) < len(rates):
        return None
    order = sorted(cands, key=lambda p: (-scores[p][policy], p))
    return set(order[:quota])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", required=True); ap.add_argument("--pairs", required=True)
    ap.add_argument("--cpp-scores"); ap.add_argument("--struct-scores")
    ap.add_argument("--budgets", nargs="+", type=float, default=[0.10, 0.25, 0.50])
    ap.add_argument("--policies", nargs="+", default=["similarity", "risk", "direct", "matched", "cpp", "note_only", "no_gate", "k1", "struct", "struct_symbol", "struct_risk", "oracle"])
    ap.add_argument("--boot", type=int, default=10000); ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--fill-missing", nargs="*", default=[], help="policies whose unscored pairs get a neutral score 0 (disclosed in output)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rates, scores, pairs = load(a)
    filled = {}
    for pol in a.fill_missing:
        miss = [p for p in rates if pol not in scores.get(p, {})]
        for p in miss:
            scores[p][pol] = 0.0
        filled[pol] = miss
    n = len(rates); repos = collections.defaultdict(list)
    for p in rates:
        repos[p.split("/")[0]].append(p)
    R = sorted(repos)
    v0, v1 = value(rates, set()), value(rates, set(rates))
    L = [f"# Selector replay: {Path(a.trials).parent.name}", "",
         f"Cohort available: {n} pairs, {len(R)} repositories. V(no note) = {100*v0:.1f}%, V(note all) = {100*v1:.1f}%.",
         "Value = mean over pairs of the observed note-arm rate if selected else the no-note rate. Uplift vs expected random, 95% CI from 10k repository-cluster bootstrap draws (seed 0).", ""]
    for b in a.budgets:
        q = int(b * n)
        rnd = v0 + (q / n) * (v1 - v0)
        L += [f"## Budget {int(b*100)}% (quota {q} of {n} pairs)", "",
              "| Policy | Value (%) | Uplift vs random (pp) | 95% CI | Gap to oracle (pp) | Harmed pairs selected |", "|---|---|---|---|---|---|",
              f"| random (expected) | {100*rnd:.1f} | 0.0 | — | — | — |"]
        osel = select(rates, scores, "oracle", q); ov = value(rates, osel)
        for pol in a.policies:
            sel = select(rates, scores, pol, q)
            if sel is None:
                L.append(f"| {pol} | — | — | — | — | not scored for every pair |"); continue
            v = value(rates, sel)
            rng = random.Random(a.seed); diffs = []
            for _ in range(a.boot):
                ps = [p for rr in rng.choices(R, k=len(R)) for p in repos[rr]]
                vb = sum(rates[p]["note"] if p in sel else rates[p]["no_note"] for p in ps) / len(ps)
                rb = sum(rates[p]["no_note"] for p in ps) / len(ps) + (q / n) * (sum(rates[p]["note"] - rates[p]["no_note"] for p in ps) / len(ps))
                diffs.append(vb - rb)
            diffs.sort()
            harmed = sum(1 for p in sel if rates[p]["note"] < rates[p]["no_note"])
            L.append(f"| {pol} | {100*v:.1f} | {100*(v-rnd):+.1f} | [{100*diffs[int(0.025*a.boot)]:+.1f}, {100*diffs[int(0.975*a.boot)-1]:+.1f}] | {100*(v-ov):+.1f} | {harmed} |")
        L.append("")
    for pol, miss in filled.items():
        L.append(f"NOTE: {pol}: {len(miss)} unscored pair(s) given neutral score 0: {', '.join(miss) or 'none'}")
    L.append("")
    cov = {pol: sum(pol in scores.get(p, {}) for p in rates) for pol in a.policies}
    L += ["## Score coverage (pairs with a score)", "", "| Policy | Pairs |", "|---|---|"] + [f"| {k} | {v}/{n} |" for k, v in cov.items()]
    Path(a.out).write_text("\n".join(L) + "\n"); print("\n".join(L))


if __name__ == "__main__":
    main()
