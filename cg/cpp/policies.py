"""Leakage-aware policy replay on observed note/no-note coding outcomes."""
from __future__ import annotations

from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import re
import time

import numpy as np

from .data import digest,read_jsonl,write_json


def cohort_rows(pairs,rows,cohort="complete"):
    if cohort not in {"complete","available"}:
        raise ValueError("Cohort must be complete or available")
    indexed={p.pair_id:p for p in pairs};by=defaultdict(lambda:defaultdict(list));seen=set()
    counts=defaultdict(int)
    for row in rows:
        if row["pair_id"] not in indexed:
            raise ValueError("Trial outside the frozen manifest")
        p=indexed[row["pair_id"]]
        if row["worker_model"]!=p.worker_model or row["baseline_protocol"]!=p.baseline_protocol or row.get("input_hash")!=p.input_hash:
            raise ValueError("Trial model/protocol/input identity mismatch")
        key=row["pair_id"],row["condition"],row["rep"]
        if key in seen:
            raise ValueError("Duplicate normalized trial")
        seen.add(key)
        if row["condition"] not in {"no_note","note"} or row["rep"] not in {0,1,2}:
            raise ValueError("Trial outside the fixed two-arm, three-repetition panel")
        counts[row["evaluation_status"]]+=1
        if row["evaluation_status"]!="valid":
            continue
        if not isinstance(row["strict_success"],bool):
            raise ValueError("Valid trial requires a strict boolean outcome")
        if row["condition"]=="note" and row["note_hash"]!=p.note_hash:
            raise ValueError("Note treatment mismatch: rerun coding if the note changed")
        by[p.pair_id][row["condition"]].append(row)
    complete=[]
    for p in pairs:
        arms=by[p.pair_id]
        if not all(arms.get(a) for a in ("no_note","note")):
            continue
        if cohort=="complete" and not all({r["rep"] for r in arms[a]}=={0,1,2} for a in ("no_note","note")):
            continue
        complete.append({"pair":p,"arms":arms,
                         "p0":float(np.mean([r["strict_success"] for r in arms["no_note"]])),
                         "p1":float(np.mean([r["strict_success"] for r in arms["note"]]))})
    if not complete:
        raise ValueError("No matched evaluable pairs in the requested cohort")
    return complete,{"planned_pairs":len(pairs),"evaluable_pairs":len(complete),
                     "planned_trials":6*len(pairs),"recorded_trial_status_counts":dict(counts),
                     "unreported_trials":6*len(pairs)-len(seen),"cohort":cohort,
                     "available_case_estimate":cohort=="available"}


def quotas(repos,k,seed=0):
    """Outcome-blind largest-remainder quotas; total notes remains exactly k."""
    sizes={r:repos.count(r) for r in sorted(set(repos))};n=len(repos)
    if not 0<=k<=n:
        raise ValueError("Invalid note quota")
    q={r:(k*size)//n for r,size in sizes.items()}
    order=sorted(sizes,key=lambda r:(-(k*sizes[r]%n),digest([seed,r])))
    for r in order[:k-sum(q.values())]:q[r]+=1
    return q


def select(scores,pair_ids,repos,k,scope="loro",seed=0):
    if not np.all(np.isfinite(scores)):
        raise ValueError("Selection scores must be finite")
    chosen=np.zeros(len(pair_ids),dtype=bool)
    groups={"all":list(range(len(pair_ids)))} if scope=="global" else {
        r:[i for i,value in enumerate(repos) if value==r] for r in sorted(set(repos))}
    counts={"all":k} if scope=="global" else quotas(repos,k,seed)
    for group,indices in groups.items():
        order=sorted(indices,key=lambda i:(-float(scores[i]),digest([seed,pair_ids[i]])))
        chosen[order[:counts[group]]]=True
    assert int(chosen.sum())==k
    return chosen


def similarity(pair):
    a=set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*",pair.task_a.lower()))
    b=set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*",pair.task_b.lower()))
    return len(a&b)/len(a|b) if a|b else 0.0


def learned_scores(data,cpp_features):
    """Leave one repository out; vocabulary, scalers and labels stay in training."""
    from scipy.sparse import csr_matrix,hstack
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression,Ridge
    from sklearn.preprocessing import StandardScaler
    n=len(data);repos=[r["pair"].repo for r in data]
    names=("risk","s_learner","t_learner","calibrated_cpp","text_delta_ridge")
    predictions={name:np.empty(n) for name in names}
    if len(set(repos))<2:
        raise ValueError("Held-out learned policies require at least two repositories")

    def fit_predict(x,y,weights,test):
        y=np.asarray(y)
        if len(set(y))==1:return np.full(test.shape[0],float(y[0]))
        model=LogisticRegression(C=1.0,solver="liblinear",max_iter=1000,random_state=0)
        model.fit(x,y,sample_weight=weights)
        return model.predict_proba(test)[:,list(model.classes_).index(1)]

    texts=[r["pair"].task_a+"\n"+r["pair"].task_b for r in data]
    for repo in sorted(set(repos)):
        train=[i for i,r in enumerate(repos) if r!=repo];test=[i for i,r in enumerate(repos) if r==repo]
        vectorizer=TfidfVectorizer(max_features=512,ngram_range=(1,2),sublinear_tf=True,token_pattern=r"(?u)\b\w+\b")
        xt=vectorizer.fit_transform([texts[i] for i in train]);xv=vectorizer.transform([texts[i] for i in test])
        p={}
        all_x=[];all_y=[];all_w=[]
        for arm,a in (("no_note",0),("note",1)):
            indices=[];y=[];w=[]
            for j,i in enumerate(train):
                observations=data[i]["arms"][arm]
                for observation in observations:
                    indices.append(j);y.append(int(observation["strict_success"]));w.append(1/len(observations))
            xx=xt[indices]
            p[a]=fit_predict(xx,y,w,xv)
            all_x.append(hstack([xx,csr_matrix(np.full((len(y),1),a)),xx*a],format="csr"))
            all_y.extend(y);all_w.extend(w)
        from scipy.sparse import vstack
        sx=vstack(all_x,format="csr")
        s0=fit_predict(sx,all_y,all_w,hstack([xv,csr_matrix((len(test),1)),xv*0],format="csr"))
        s1=fit_predict(sx,all_y,all_w,hstack([xv,csr_matrix(np.ones((len(test),1))),xv],format="csr"))
        predictions["risk"][test]=1-p[0]
        predictions["s_learner"][test]=s1-s0
        predictions["t_learner"][test]=p[1]-p[0]
        target=np.array([data[i]["p1"]-data[i]["p0"] for i in train])
        scaler=StandardScaler().fit(cpp_features[train])
        calibrator=Ridge(alpha=1.0).fit(scaler.transform(cpp_features[train]),target)
        predictions["calibrated_cpp"][test]=calibrator.predict(scaler.transform(cpp_features[test]))
        ridge=Ridge(alpha=1.0,solver="lsqr").fit(xt,target)
        predictions["text_delta_ridge"][test]=ridge.predict(xv)
    return predictions


def load_scores(pairs,path,required=("cpp",),allow_fixtures=False):
    indexed={p.pair_id:p for p in pairs};scores={p.pair_id:{} for p in pairs};protocols=set();receipts={}
    files=sorted((Path(path)/"scores").glob("*.json"))
    for file in files:
        row=json.loads(file.read_text(encoding="utf-8"))
        if row.get("status")!="ok":continue
        if row["pair_id"] not in indexed:raise ValueError("Score outside manifest")
        p=indexed[row["pair_id"]]
        if any(row.get(k)!=v for k,v in {"worker_model":p.worker_model,"baseline_protocol":p.baseline_protocol,
                                        "input_hash":p.input_hash,"note_hash":p.note_hash}.items()):
            raise ValueError("Score identity mismatch")
        if row["transport"]!="live" and not allow_fixtures:
            raise ValueError("Fixture scores cannot be reported as research results")
        protocols.add((row["protocol_hash"],row["order_seed"],row["k"]))
        for method,value in row["scores"].items():
            if method in scores[p.pair_id] and scores[p.pair_id][method]!=value:
                raise ValueError("Conflicting scored variants; use separate output directories")
            scores[p.pair_id][method]=value
        for rr in row["receipts"].values():
            for receipt in rr:receipts[receipt["request_key"]]=receipt
    if len(protocols)!=1:raise ValueError("Scores must come from exactly one frozen inference protocol/order/K")
    for p in pairs:
        for method in required:
            if method not in scores[p.pair_id]:
                raise ValueError(f"Missing {method} score for {p.pair_id}; do not drop probe failures from evaluation")
    return scores,next(iter(protocols))[0],receipts


def selector_accounting(path,protocol_hash):
    path=Path(path)/"requests.jsonl"
    if not path.exists():return {"status":"request ledger not supplied"}
    starts={};events=[]
    for row in read_jsonl(path):
        if row["event"]=="start":starts[row.get("attempt_id") or (row["request_key"],row["attempt"])]=row
        elif row["event"]=="end":events.append(row)
    totals={}
    for name,tags in {"cpp":{"plan","assess"},"direct":{"direct"},"matched":{"matched_worker","matched_aggregate"}}.items():
        chosen=[(key,start) for key,start in starts.items() if start["logical_id"][1]==protocol_hash and start["logical_id"][2] in tags]
        keys={key for key,_ in chosen};ends=[r for r in events if (r.get("attempt_id") or (r["request_key"],r["attempt"])) in keys]
        n=len(keys)
        def metric(getter):
            vals=[getter(row) for row in ends]
            known=[v for v in vals if isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)]
            return {"total":sum(known) if len(known)==n and n else None,
                    "known_subtotal":sum(known),"known_requests":len(known),"attempted_requests":n}
        totals[name]={"actual_request_attempts":n,"completed_requests":len(ends),
                      "prompt_tokens":metric(lambda r:r["usage"].get("prompt_tokens")),
                      "completion_tokens":metric(lambda r:r["usage"].get("completion_tokens")),
                      "recorded_cost_usd":metric(lambda r:r.get("cost_usd"))}
    return {"by_method":totals,"includes_retries":True,"includes_all_scored_pairs_not_only_selected":True,
            "dollar_fields_are_recorded_accounting_not_researcher_charges":True,
            "end_to_end_total":"unavailable until worker and note-generation ledgers are supplied"}


def bootstrap_difference(contribution,repos,draws=10000,seed=0):
    groups=sorted(set(repos));sizes=np.array([repos.count(r) for r in groups])
    sums=np.array([sum(contribution[i] for i,v in enumerate(repos) if v==r) for r in groups])
    samples=np.random.default_rng(seed).integers(0,len(groups),size=(draws,len(groups)))
    values=sums[samples].sum(axis=1)/sizes[samples].sum(axis=1)
    return [float(x) for x in np.quantile(100*values,[.025,.975])]


def evaluate(pairs,trials_path,scores_path,out,budgets=(.1,.25,.5),cohort="complete",scope="loro",
             required=("cpp",),draws=10000,seed=0,allow_fixtures=False):
    if scope not in {"loro","global"}:raise ValueError("Unknown allocation scope")
    if pairs[0].worker_model=="gpt-oss-120b":
        raise ValueError("The frozen gpt-oss baseline is harness-incompatible and excluded from note-effect comparison")
    started=time.monotonic()
    scores,probe_protocol,_=load_scores(pairs,scores_path,required,allow_fixtures)
    data,coverage=cohort_rows(pairs,list(read_jsonl(trials_path)),cohort)
    ids=[r["pair"].pair_id for r in data];repos=[r["pair"].repo for r in data]
    p0=np.array([r["p0"] for r in data]);p1=np.array([r["p1"] for r in data]);delta=p1-p0;n=len(data)
    pp=[scores[i]["cpp"] for i in ids]
    rank={"cpp":np.array([v["cpp"] for v in pp]),"probe_risk":np.array([v["probe_risk"] for v in pp]),
          "similarity":np.array([similarity(r["pair"]) for r in data]),
          "note_only":np.array([v["note_only"] for v in pp]),
          "without_requirement_gate":np.array([v["without_requirement_gate"] for v in pp]),
          "k1_reuse":np.array([v["k1_reuse"] for v in pp]),"observed_effect_oracle":delta.copy()}
    for method in required:
        if method!="cpp":rank[method]=np.array([scores[i][method] for i in ids])
    if scope=="loro":
        features=np.array([[v["cpp"],v["q_no_note"],v["unknown_note"]-v["unknown_no_note"],v["without_requirement_gate"]] for v in pp])
        rank.update(learned_scores(data,features))
    report=[];selections=[]
    for budget in budgets:
        if not 0<=budget<=1:raise ValueError("Budget outside [0,1]")
        k=int(math.floor(budget*n+1e-12))
        quota=quotas(repos,k,seed) if scope=="loro" else {"all":k}
        probability=np.array([quota[r]/repos.count(r) for r in repos]) if scope=="loro" else np.full(n,k/n)
        random_contribution=probability*delta
        random_value=float(np.mean(p0+random_contribution))
        oracle=select(delta,ids,repos,k,scope,seed);oracle_value=float(np.mean(p0+oracle*delta))
        for method,prediction in rank.items():
            chosen=select(prediction,ids,repos,k,scope,seed)
            value=float(np.mean(p0+chosen*delta));gain=chosen*delta-random_contribution
            ci=bootstrap_difference(gain,repos,draws,seed)
            report.append({"policy":method,"budget_target":budget,"notes_selected":k,"pairs":n,
                           "actual_note_fraction":k/n,"strict_policy_value":value,
                           "uplift_vs_no_note_pp":100*(value-float(p0.mean())),
                           "uplift_vs_random_pp":100*(value-random_value),"ci_vs_random_pp":ci,
                           "empirical_regret_pp":100*(oracle_value-value),
                           "observed_negative_effect_pairs_selected":int(np.sum(chosen&(delta<0))),
                           "random_expected_value":random_value,"quotas":quota})
            selections.extend({"policy":method,"budget_target":budget,"pair_id":ids[i],"repo":repos[i],
                               "selected":bool(chosen[i]),"score":float(prediction[i])} for i in range(n))
        report.append({"policy":"random_expected","budget_target":budget,"notes_selected":k,"pairs":n,
                       "actual_note_fraction":k/n,"strict_policy_value":random_value,
                       "uplift_vs_no_note_pp":100*(random_value-float(p0.mean())),"uplift_vs_random_pp":0.0,
                       "ci_vs_random_pp":[0.0,0.0],"empirical_regret_pp":100*(oracle_value-random_value),
                       "observed_negative_effect_pairs_selected":None,"random_expected_value":random_value,"quotas":quota})
    summary={"kind":"policy_replay","worker_model":pairs[0].worker_model,"baseline_protocol":pairs[0].baseline_protocol,
             "probe_protocol_hash":probe_protocol,"coverage":coverage,"allocation_scope":scope,
             "no_note_value":float(p0.mean()),"note_all_value":float(p1.mean()),
             "paired_effect_pp":100*float(delta.mean()),"rows":report,
             "selector_accounting":selector_accounting(scores_path,probe_protocol),
             "ci_interpretation":"Whole repositories resampled; conditions/repetitions retained through pair means. Intervals condition on fitted scores and frozen quota assignments; they do not include training/prompt-selection uncertainty.",
             "oracle_interpretation":"In-sample observed-effect upper bound at identical quotas; not a deployable policy or a true-effect oracle.",
             "k1_reuse_interpretation":"Quality diagnostic using a subset of the full assessor batch; not measured K=1 compute savings.",
             "synthetic":allow_fixtures,"analysis_wall_time_s":time.monotonic()-started}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    write_json(out/"policy_results.json",summary)
    write_json(out/"selected_pairs.json",selections)
    fields=[k for k in report[0] if k not in {"quotas","ci_vs_random_pp"}]+["ci_low_pp","ci_high_pp"]
    with (out/"policy_results.csv").open("w",newline="",encoding="utf-8") as handle:
        writer=csv.DictWriter(handle,fieldnames=fields);writer.writeheader()
        for row in report:
            writer.writerow({**{k:v for k,v in row.items() if k in fields},
                             "ci_low_pp":row["ci_vs_random_pp"][0],"ci_high_pp":row["ci_vs_random_pp"][1]})
    return summary
