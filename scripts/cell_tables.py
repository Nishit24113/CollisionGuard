import json,sys,glob,random,collections,statistics as st
from pathlib import Path
E=Path(sys.argv[1]); _ID=json.load(open(E/'identity.json')); H=_ID.get('config_hash',''); TO=(_ID.get('identity') or {}).get('trial_timeout_s')
rows=[json.loads(l) for l in open(E/'dataset.jsonl') if l.strip()]
allrows=[r for r in rows if not r["repo"].startswith("typst")]
rows=[r for r in allrows if r["status"]=="ok"]
pt=collections.defaultdict(lambda:{"p":0,"c":0,"n":0,"cost":0.0})
for pf in glob.glob(str(E/'proxy/*.jsonl')):
    for l in open(pf):
        try:q=json.loads(l)
        except:continue
        t=q.get("trial"); u=(q.get("response") or {}).get("usage") or {}
        if not t or not u: continue
        x=pt[t]; x["p"]+=u.get("prompt_tokens") or 0; x["c"]+=u.get("completion_tokens") or 0; x["n"]+=1
        try:x["cost"]+=float((q.get("response_headers") or {}).get("x-litellm-response-cost") or 0)
        except:pass
tag=lambda r:f"{H}_{r['pair_id'].replace('/','_')}_{r['condition']}_r{r['rep']}_a{r.get('attempt',0)}"
def lab(r):
    x=r.get("extra") or {}
    if not x.get("both_applied"): return "patch_fail"
    if r["success"]: return "success"
    if r.get("textual_conflict"): return "conflict"
    return "merged_fail"
C=("no_note","note"); pct=lambda a,b:f"{100*a/b:.1f}% ({a}/{b})" if b else "-"
print("## T1 Outcomes (eligible 46 pairs x 3 reps)")
print("| Outcome | No note | Note |\n|---|---|---|")
S={c:[r for r in rows if r["condition"]==c] for c in C}
for k,name in [("success","Strict success"),("conflict","Raw merge conflict"),("merged_fail","Clean merge, tests fail"),("patch_fail","Patch did not apply / empty")]:
    print(f"| {name} | "+" | ".join(pct(sum(lab(r)==k for r in S[c]),len(S[c])) for c in C)+" |")
for name,f in [("Clean raw merge (any test result)",lambda r:r.get("merged_clean")),("Upstream both_passed (incl. solo fallback, descriptive)",lambda r:(r.get("extra") or {}).get("upstream_both_passed"))]:
    print(f"| {name} | "+" | ".join(pct(sum(bool(f(r)) for r in S[c]),len(S[c])) for c in C)+" |")
# feature-level on clean merges
print("\n## T2 Conditional rates")
print("| Rate | No note | Note |\n|---|---|---|")
for name,den,num in [("P(success given clean merge)",lambda r:r.get("merged_clean"),lambda r:r["success"]),
                     ("P(conflict given both applied)",lambda r:(r.get("extra") or {}).get("both_applied"),lambda r:r.get("textual_conflict"))]:
    print(f"| {name} | "+" | ".join(pct(sum(bool(num(r)) for r in S[c] if den(r)),sum(bool(den(r)) for r in S[c])) for c in C)+" |")
def fl(r):
    ef=(r.get("extra") or {}).get("eval_features") or {}; return [bool(v.get("passed")) for v in ef.values()]
for name,k in [("Clean merges: both suites pass",2),("Clean merges: exactly one suite passes",1),("Clean merges: neither passes",0)]:
    print(f"| {name} | "+" | ".join(pct(sum(sum(fl(r))==k for r in S[c] if r.get("merged_clean")),sum(1 for r in S[c] if r.get("merged_clean"))) for c in C)+" |")
# paired
by=collections.defaultdict(lambda:{c:[] for c in C}); repo={}
for r in rows: by[r["pair_id"]][r["condition"]].append(r["success"]); repo[r["pair_id"]]=r["repo"]
d={p:sum(v["note"])/len(v["note"])-sum(v["no_note"])/len(v["no_note"]) for p,v in by.items() if v["note"] and v["no_note"]}
est=lambda ps:sum(d[p] for p in ps)/len(ps) if ps else float("nan")
reps=collections.defaultdict(list)
for p in d: reps[repo[p]].append(p)
R=sorted(reps); random.seed(0)
bs=sorted(est([p for rr in random.choices(R,k=len(R)) for p in reps[rr]]) for _ in range(10000))
loo={rr:est([p for p in d if repo[p]!=rr]) for rr in R}
print("\n## T3 Paired effect of the note (strict success)")
print("| Quantity | Value |\n|---|---|")
print(f"| Pairs / repositories | {len(d)} / {len(R)} |")
print(f"| Δ (mean per-pair rep-averaged note − no note) | {100*est(list(d)):+.1f} pp |")
print(f"| 95% repo-cluster bootstrap CI (10k, seed 0) | [{100*bs[250]:+.1f}, {100*bs[9750]:+.1f}] pp |")
print(f"| Leave-one-repo-out range | [{100*min(loo.values()):+.1f}, {100*max(loo.values()):+.1f}] pp |")
print(f"| Pairs improved / worse / tied | {sum(v>0 for v in d.values())} / {sum(v<0 for v in d.values())} / {sum(v==0 for v in d.values())} |")
ever=lambda c:sum(any(by[p][c]) for p in d)
print(f"| Pairs solved in ≥1 rep: no note → note | {ever('no_note')} → {ever('note')} |")
print("\n## T4 Per repository")
print("| Repository | Pairs | Success no note | Success note | Conflict no note | Conflict note | Δ (pp) | LOO Δ without it |\n|---|---|---|---|---|---|---|---|")
for rr in R:
    s={c:[r for r in S[c] if r["repo"]==rr] for c in C}
    print(f"| {rr.replace('_task','')} | {len(reps[rr])} | "+" | ".join(pct(sum(r['success'] for r in s[c]),len(s[c])) for c in C)+" | "+" | ".join(pct(sum(lab(r)=='conflict' for r in s[c]),len(s[c])) for c in C)+f" | {100*est(reps[rr]):+.1f} | {100*loo[rr]:+.1f} |")
print("\n## T5 Cost and effort per trial (both agents; mean, median in brackets)")
print("| Measure | No note | Note |\n|---|---|---|")
def m(vals):
    vals=[v for v in vals if v is not None]; return f"{st.mean(vals):,.0f} [{st.median(vals):,.0f}]" if vals else "-"
def steps(r):
    a=((r.get("extra") or {}).get("usage") or {}).get("agents") or {}; return sum(v.get("steps") or 0 for v in a.values()) or None
def pl(r):
    pb=(r.get("extra") or {}).get("patch_bytes") or {}; return sum(pb.values()) if pb else None
for name,f in [("Prompt tokens",lambda r:pt[tag(r)]["p"] if tag(r) in pt else None),("Completion tokens",lambda r:pt[tag(r)]["c"] if tag(r) in pt else None),
               ("LLM calls",lambda r:pt[tag(r)]["n"] if tag(r) in pt else None),("Agent steps (A+B)",steps),("Wall time (s)",lambda r:r.get("wall_time_s")),("Patch bytes (A+B)",pl)]:
    print(f"| {name} | "+" | ".join(m([f(r) for r in S[c]]) for c in C)+" |")
cost={c:sum(pt[tag(r)]["cost"] for r in S[c] if tag(r) in pt) for c in C}
print(f"| Worker API cost, total (USD, gateway header) | "+" | ".join(f"${cost[c]:.2f} (${cost[c]/len(S[c]):.3f}/trial)" for c in C)+" |")
cov={c:sum(tag(r) in pt for r in S[c]) for c in C}
print(f"| Trials with proxy usage | {cov['no_note']}/{len(S['no_note'])} | {cov['note']}/{len(S['note'])} |")
succ={c:sum(r['success'] for r in S[c]) for c in C}
tok={c:sum(pt[tag(r)]['p']+pt[tag(r)]['c'] for r in S[c] if tag(r) in pt) for c in C}
print(f"| Tokens per strict success | "+" | ".join(f"{tok[c]/succ[c]:,.0f}" if succ[c] else "no successes" for c in C)+" |")
print(f"| Reasoning tokens | not reported by gateway | not reported by gateway |")
notes=[r["note"] for r in S["note"] if r.get("note")]
if notes: print(f"\nNotes: {len(set(notes))} unique notes, mean {st.mean(len(n.split()) for n in set(notes)):.0f} words (median {st.median(len(n.split()) for n in set(notes)):.0f}).")

okk={(r["pair_id"],r["condition"],r["rep"]) for r in rows}
miss={}
for r in allrows:
    k=(r["pair_id"],r["condition"],r["rep"])
    if r["status"]!="ok" and k not in okk: miss[k]=r.get("error") or "infra"
print("\n## T0 Coverage and missing trials (kept as recorded, not counted as failures)")
print(f"Valid {len(rows)} / missing {len(miss)} (missing = all 3 attempts hit an infrastructure limit; "
      + (f"trial wall-time limit {TO} s per attempt)." if TO else "no per-trial wall-time limit)."))
if miss:
    print("\n| Pair | Condition | Rep | Reason |\n|---|---|---|---|")
    for (p,c,rp),e in sorted(miss.items()): print(f"| {p} | {c} | {rp} | {e} |")
    print("\n| Reason | Count |\n|---|---|")
    for e,n in collections.Counter(miss.values()).most_common(): print(f"| {e} | {n} |")
