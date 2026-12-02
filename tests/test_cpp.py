from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from cg.cpp.client import CachedClient,CallBudgetExceeded
from cg.cpp.data import PairInput,digest,normalize_trial,write_jsonl
from cg.cpp.protocol import (plan_messages,validate_plan,blinded_batch,
    validate_assessments,score_assessments,validate_forecast)
from cg.cpp.runner import run_pair,plan_run,protocol_hash
from cg.cpp.data import prepare,load_pairs,read_jsonl
from cg.cpp.policies import (cohort_rows,quotas,select,learned_scores,evaluate,
                            selector_accounting,bootstrap_difference)


def config():
    return {"api_base":"https://example.invalid/v1","api_key_env":"CPP_TEST_NO_SECRET",
            "assessor_model":"fixture-assessor","k":2,"attempts_per_request":3,
            "probe_settings":{"max_tokens":4096},"assessor_settings":{"max_tokens":4096}}


def pair(i=0,repo=None):
    return PairInput(f"repo{i//2}/task{i}/f1-f2",repo or f"repo{i//2}",
                     f"Export bytes for feature alpha {i}.",f"Consume bytes for feature beta {i}.",
                     "Use the same bytes interface while retaining both requested features.",
                     "fixture-worker","fixture-protocol","fixture-dataset-revision")


def plan(task,representation="bytes"):
    return {"requirements":[{"quote":task,"approach":"implement the complete feature"}],
            "components":[representation],"write_scope":[],"dependencies":[],"unknowns":[]}


class FakeAPI:
    def __init__(self):self.calls=[]
    def __call__(self,payload):
        self.calls.append(payload)
        data=json.loads(payload["messages"][1]["content"])
        if "your_task" in data:
            typ="bytes" if "shared_note" in data or data["assigned_agent"]=="A" else "string"
            value=plan(data["your_task"],typ)
        elif "comparisons" in data:
            rows=[]
            for item in data["comparisons"]:
                compatible=item["plan_a"]["components"]==item["plan_b"]["components"]
                verdict=lambda status:{"status":status,"evidence":"The supplied plans preserve the task and declare their interface."}
                rows.append({"id":item["id"],"requirements_a":verdict("pass"),
                             "requirements_b":verdict("pass"),"compatibility":verdict("pass" if compatible else "fail")})
            value={"assessments":rows}
        else:value={"predicted_gain":.2,"reason":"Synthetic forecast for protocol testing only."}
        return {"choices":[{"message":{"content":json.dumps(value)},"finish_reason":"stop"}],
                "usage":{"prompt_tokens":100,"completion_tokens":25}},{}


def observations(p,none=(False,False,False),note=(True,True,True)):
    return [{"pair_id":p.pair_id,"repo":p.repo,"worker_model":p.worker_model,
             "baseline_protocol":p.baseline_protocol,"input_hash":p.input_hash,
             "condition":arm,"rep":r,"evaluation_status":"valid","strict_success":bool(y),
             "note_hash":p.note_hash if arm=="note" else None}
            for arm,ys in (("no_note",none),("note",note)) for r,y in enumerate(ys)]


class ContractTests(unittest.TestCase):
    def test_no_peer_task_in_local_probe(self):
        p=pair();baseline=plan_messages(p,"A","no_note");noted=plan_messages(p,"A","note")
        self.assertNotIn(p.task_b,json.dumps(baseline));self.assertNotIn(p.task_b,json.dumps(noted))
        self.assertNotIn(p.note,json.dumps(baseline));self.assertIn(p.note,json.dumps(noted))

    def test_grounding_is_checked(self):
        p=pair();bad=plan(p.task_b)
        with self.assertRaisesRegex(ValueError,"grounded"):validate_plan(json.dumps(bad),p.task_a)

    def test_note_cannot_be_silently_truncated(self):
        with self.assertRaisesRegex(ValueError,"150"):replace(pair(),note="word "*151)

    def test_assessor_is_blinded(self):
        p=pair();plans={(a,j,k):plan(p.task_a if j=="A" else p.task_b) for a in ("no_note","note") for j in ("A","B") for k in range(2)}
        messages,mapping=blinded_batch(p,plans,2)
        data=json.loads(messages[1]["content"])
        self.assertEqual(set(data),{"task_a","task_b","comparisons"})
        self.assertNotIn(p.note,json.dumps(data));self.assertEqual(len(mapping),8)
        self.assertTrue(all(set(x)=={"id","plan_a","plan_b"} for x in data["comparisons"]))

    def test_missing_assessment_is_not_zero_score(self):
        with self.assertRaisesRegex(ValueError,"omitted"):validate_assessments('{"assessments":[]}',{"expected":("note",0,0)})

    def test_requirement_gate_and_unknown_are_distinct(self):
        mapping={"x":("no_note",0,0),"y":("note",0,0)}
        verdict=lambda s:{"status":s,"evidence":"grounding"}
        rows=[{"id":key,"requirements_a":verdict("unknown" if key=="y" else "pass"),
               "requirements_b":verdict("pass"),"compatibility":verdict("pass")} for key in mapping]
        value=score_assessments({"assessments":rows},mapping)
        self.assertEqual(value["cpp"],-1);self.assertEqual(value["without_requirement_gate"],0)
        self.assertEqual(value["unknown_note"],1);self.assertFalse(value["comparison_samples_are_independent"])

    def test_invalid_forecasts_rejected(self):
        for gain in [True,2,float("nan")]:
            with self.assertRaises(ValueError):validate_forecast(json.dumps({"predicted_gain":gain,"reason":"why"}))


class RuntimeTests(unittest.TestCase):
    def test_duplicate_methods_rejected(self):
        with self.assertRaises(ValueError):plan_run([pair()],config(),["cpp","cpp"])

    def test_independent_draws_resume_and_nine_call_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            api=FakeAPI();client=CachedClient(config(),tmp,9,api)
            first=run_pair(pair(),config(),client)
            self.assertEqual(len(api.calls),9);self.assertEqual(first["scores"]["cpp"]["cpp"],1)
            again=run_pair(pair(),config(),client)
            self.assertEqual(len(api.calls),9)
            self.assertTrue(all(r["cache_hit"] for r in again["receipts"]["cpp"]))
            self.assertEqual(len(list((Path(tmp)/"cache").glob("*.json"))),9)

    def test_global_budget_stops_before_extra_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            api=FakeAPI();client=CachedClient(config(),tmp,1,api)
            with self.assertRaises(CallBudgetExceeded):run_pair(pair(),config(),client)
            self.assertEqual(len(api.calls),1)

    def test_changed_treatment_invalidates_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            api=FakeAPI();client=CachedClient(config(),tmp,20,api)
            run_pair(pair(),config(),client)
            run_pair(replace(pair(),note="Use bytes and retain all requirements."),config(),client)
            self.assertEqual(len(api.calls),18)

    def test_matched_forecast_uses_same_model_call_mix(self):
        with tempfile.TemporaryDirectory() as tmp:
            api=FakeAPI();client=CachedClient(config(),tmp,30,api)
            row=run_pair(pair(),config(),client,("cpp","direct","matched"))
            self.assertEqual(len(api.calls),19)
            for key in ("cpp","matched"):
                self.assertEqual([r["model"] for r in row["receipts"][key]].count("fixture-worker"),8)
                self.assertEqual([r["model"] for r in row["receipts"][key]].count("fixture-assessor"),1)

    def test_unknown_cost_is_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            client=CachedClient(config(),tmp,10,FakeAPI());result=run_pair(pair(),config(),client)
            accounted=selector_accounting(tmp,result["protocol_hash"])["by_method"]["cpp"]
            self.assertIsNone(accounted["recorded_cost_usd"]["total"])
            self.assertEqual(accounted["recorded_cost_usd"]["known_requests"],0)
            self.assertEqual(accounted["prompt_tokens"]["total"],900)

    def test_retry_usage_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            api=FakeAPI();count=0
            def malformed_once(payload):
                nonlocal count
                response,headers=api(payload);count+=1
                if count==1:response["choices"][0]["message"]["content"]="not JSON"
                return response,headers
            row=run_pair(pair(),config(),CachedClient(config(),tmp,15,malformed_once))
            cost=selector_accounting(tmp,row["protocol_hash"])["by_method"]["cpp"]
            self.assertEqual(cost["actual_request_attempts"],10)
            self.assertEqual(cost["prompt_tokens"]["total"],1000)

    def test_resume_after_failed_request_counts_distinct_attempts(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg={**config(),"attempts_per_request":1};api=FakeAPI();first=True
            def transport(payload):
                nonlocal first
                response,headers=api(payload)
                if first:
                    first=False;response["choices"][0]["message"]["content"]="not JSON"
                return response,headers
            client=CachedClient(cfg,tmp,11,transport)
            with self.assertRaises(RuntimeError):run_pair(pair(),cfg,client)
            row=run_pair(pair(),cfg,client)
            counted=selector_accounting(tmp,row["protocol_hash"])["by_method"]["cpp"]
            self.assertEqual(counted["actual_request_attempts"],10)
            self.assertEqual(counted["prompt_tokens"]["total"],1000)
            self.assertEqual(len(list((Path(tmp)/"failed_responses").glob("*.json"))),1)

    def test_malformed_cost_header_does_not_repeat_successful_inference(self):
        for header in ("NR","NaN","-0.1"):
            with self.subTest(header=header),tempfile.TemporaryDirectory() as tmp:
                cfg={**config(),"cost_headers":["x-cost-usd"]};api=FakeAPI()
                def transport(payload):
                    response,_=api(payload)
                    response.update(id="fixture-response",model="fixture-served-model",system_fingerprint="fixture-revision")
                    return response,{"x-cost-usd":header}
                row=run_pair(pair(),cfg,CachedClient(cfg,tmp,9,transport))
                self.assertEqual(len(api.calls),9)
                self.assertIsNone(row["receipts"]["cpp"][0]["cost_usd"])
                self.assertEqual(row["receipts"]["cpp"][0]["response_metadata"]["system_fingerprint"],"fixture-revision")


class OutcomeTests(unittest.TestCase):
    def test_explicit_strict_label_cannot_override_evidence(self):
        raw={"pair_id":"r/task1/f1-f2","condition":"note","rep":0,"model":"m",
             "strict_success":True,"merged_clean":True,"tests_a_pass":True,"tests_b_pass":True,
             "extra":{"merge_strategy":"raw","apply_status":{"agent1":"applied","agent2":"skipped"}}}
        with self.assertRaisesRegex(ValueError,"contradicts"):normalize_trial(raw,"p")

    def test_upstream_solo_fallback_is_not_strict_success(self):
        raw={"pair_id":"r/task1/f1-f2","repo":"r","condition":"note","rep":0,"model":"m",
             "success":True,"merged_clean":True,"tests_a_pass":True,"tests_b_pass":True,
             "extra":{"merge_strategy":"naive","apply_status":{"agent1":"applied","agent2":"skipped"}}}
        self.assertFalse(normalize_trial(raw,"protocol")["strict_success"])

    def test_infrastructure_is_missing(self):
        raw={"pair_id":"r/task1/f1-f2","repo":"r","condition":"note","rep":0,"model":"m",
             "success":False,"error":"trial_timeout","extra":{}}
        row=normalize_trial(raw,"protocol")
        self.assertEqual(row["evaluation_status"],"missing");self.assertIsNone(row["strict_success"])

    def test_ambiguous_upstream_label_rejected(self):
        with self.assertRaisesRegex(ValueError,"application"):
            normalize_trial({"pair_id":"r/task1/f1-f2","repo":"r","condition":"note","rep":0,"model":"m","success":True},"p")

    def test_changed_note_blocks_replay(self):
        p=pair();rows=observations(p);rows[3]["note_hash"]="changed"
        with self.assertRaisesRegex(ValueError,"treatment"):cohort_rows([p],rows)

    def test_available_is_not_a_complete_panel(self):
        p=pair();rows=observations(p,none=(False,),note=(True,))
        with self.assertRaisesRegex(ValueError,"No matched"):cohort_rows([p],rows,"complete")
        data,coverage=cohort_rows([p],rows,"available")
        self.assertEqual(len(data),1);self.assertEqual(coverage["unreported_trials"],4)

    def test_duplicates_do_not_silently_win(self):
        p=pair();rows=observations(p)
        with self.assertRaisesRegex(ValueError,"Duplicate"):cohort_rows([p],rows+[rows[0]])


class PolicyTests(unittest.TestCase):
    def test_exact_quota_and_stable_ties(self):
        repos=["a"]*12+["b"]*11+["c"]*6+["d"]*4+["e"]*3+["f"]*2+["g"]*2+["h"]*2+["i"]*2+["j"]*2
        ids=[str(i) for i in range(46)]
        for k in (4,11,23):
            self.assertEqual(sum(quotas(repos,k).values()),k)
            selected=select(np.zeros(46),ids,repos,k)
            self.assertEqual(int(selected.sum()),k)
            self.assertTrue(np.array_equal(selected,select(np.zeros(46),ids,repos,k)))

    def test_test_repo_labels_cannot_change_its_learned_predictions(self):
        ps=[pair(i) for i in range(4)]
        rows=sum([observations(p,none=(bool(i%2),)*3,note=(bool((i+1)%2),)*3) for i,p in enumerate(ps)],[])
        original,_=cohort_rows(ps,rows);changed=deepcopy(original)
        for i in (0,1):
            changed[i]["p0"]=1-changed[i]["p0"];changed[i]["p1"]=1-changed[i]["p1"]
            for arm in changed[i]["arms"].values():
                for r in arm:r["strict_success"]=not r["strict_success"]
        x=np.array([[.1,.2,.3,.4],[.2,.4,.1,.3],[.7,.2,.1,.4],[.3,.5,.2,.1]])
        a,b=learned_scores(original,x),learned_scores(changed,x)
        for key in a:np.testing.assert_allclose(a[key][:2],b[key][:2])

    def test_fixture_pipeline_is_not_mislabeled_as_research(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);ps=[pair(i) for i in range(4)]
            client=CachedClient(config(),base/"scores-run",100,FakeAPI())
            for p in ps:run_pair(p,config(),client)
            trial_path=base/"trials.jsonl"
            write_jsonl(trial_path,sum([observations(p) for p in ps],[]))
            with self.assertRaisesRegex(ValueError,"Fixture"):
                evaluate(ps,trial_path,base/"scores-run",base/"blocked",draws=64)
            result=evaluate(ps,trial_path,base/"scores-run",base/"synthetic",budgets=(.5,),draws=64,allow_fixtures=True)
            self.assertTrue(result["synthetic"]);self.assertEqual(result["coverage"]["evaluable_pairs"],4)
            self.assertEqual(result["no_note_value"],0);self.assertEqual(result["note_all_value"],1)
            self.assertTrue((base/"synthetic/policy_results.csv").exists())

    def test_missing_scores_cannot_select_an_easy_subset(self):
        with tempfile.TemporaryDirectory() as tmp:
            ps=[pair(0),pair(1)];client=CachedClient(config(),tmp,10,FakeAPI());run_pair(ps[0],config(),client)
            write_jsonl(Path(tmp)/"trials.jsonl",observations(ps[0])+observations(ps[1]))
            with self.assertRaisesRegex(ValueError,"Missing cpp"):
                evaluate(ps,Path(tmp)/"trials.jsonl",tmp,Path(tmp)/"bad",allow_fixtures=True,draws=64)

    def test_repository_bootstrap_retains_zero_contrast(self):
        self.assertEqual(bootstrap_difference(np.zeros(5),["a","a","a","b","c"],64),[0.,0.])


class PreparationTests(unittest.TestCase):
    def fixture(self,base):
        entries=[];rows=[];notes=base/"notes";notes.mkdir()
        for i in range(46):
            p=pair(i);repo=f"repo{i//2}";task=i
            entries.append({"repo":repo,"task_id":task,"pairs":[[1,2]]})
            for feature,text in ((1,p.task_a),(2,p.task_b)):
                path=base/"dataset"/repo/f"task{task}"/f"feature{feature}"/"feature.md"
                path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
            (notes/(p.pair_id.replace("/","__")+".txt")).write_text(p.note)
            for row in observations(p):
                row.pop("input_hash");rows.append(row)
        subset=base/"subset.json";subset.write_text(json.dumps(entries))
        trials=base/"raw.jsonl";write_jsonl(trials,rows)
        return subset,trials,notes

    def test_full_manifest_note_hashes_and_outcomes_remain_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);subset,trials,notes=self.fixture(base)
            report=prepare(base/"dataset",subset,[trials],"fixture-worker","fixture-protocol",
                           "fixture-dataset-revision",base/"prepared",notes)
            ps=load_pairs(base/"prepared/pairs.jsonl")
            self.assertEqual(report["eligible_pairs"],46)
            self.assertEqual(report["eligible_trial_records"],276)
            self.assertEqual(report["declared_note_identity_trials"],0)
            self.assertEqual(len(ps),46)
            self.assertNotIn("strict_success",json.dumps(ps[0].to_dict()))
            data,coverage=cohort_rows(ps,list(read_jsonl(base/"prepared/trials.jsonl")))
            self.assertEqual(len(data),46);self.assertEqual(coverage["unreported_trials"],0)

    def test_missing_note_identity_requires_explicit_declaration(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);subset,trials,notes=self.fixture(base)
            rows=list(read_jsonl(trials))
            for row in rows:row.pop("note_hash",None)
            write_jsonl(trials,rows)
            with self.assertRaisesRegex(ValueError,"note identity"):
                prepare(base/"dataset",subset,[trials],"fixture-worker","fixture-protocol",
                        "revision",base/"blocked",notes)

    def test_subset_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);subset,trials,notes=self.fixture(base)
            entries=json.loads(subset.read_text());entries[0]["repo"]="../elsewhere"
            subset.write_text(json.dumps(entries))
            with self.assertRaisesRegex(ValueError,"single dataset directory"):
                prepare(base/"dataset",subset,[trials],"fixture-worker","fixture-protocol",
                        "revision",base/"blocked",notes)


if __name__=="__main__":unittest.main()


class QuoteGroundingV11(unittest.TestCase):
    def _plan(self, quotes):
        import json as _j
        return _j.dumps({"requirements": [{"quote": q, "approach": "do it"} for q in quotes],
                         "components": ["c"], "write_scope": ["f.py"], "dependencies": [], "unknowns": []})

    def test_exact_mode_unchanged(self):
        from cg.cpp.protocol import validate_plan
        task = "Add a  parameter\nto the class."
        with self.assertRaises(ValueError):
            validate_plan(self._plan(["Add a parameter to the class."]), task)

    def test_whitespace_drop_matches_and_drops(self):
        from cg.cpp.protocol import validate_plan
        task = "Add a  parameter\nto the class. Raise ValueError."
        v = validate_plan(self._plan(["Add a parameter to the class.", "invented requirement"]), task,
                          "whitespace_drop")
        self.assertEqual([r["quote"] for r in v["requirements"]], ["Add a parameter to the class."])

    def test_whitespace_drop_fails_without_grounded_requirement(self):
        from cg.cpp.protocol import validate_plan
        with self.assertRaises(ValueError):
            validate_plan(self._plan(["nothing like the task"]), "Add a parameter.", "whitespace_drop")


class GradedV2(unittest.TestCase):
    def _mk(self, ids, scores):
        import json as _j
        return _j.dumps({"assessments":[{"id":i,
            "requirements_a":{"score":s[0],"evidence":"e"},
            "requirements_b":{"score":s[1],"evidence":"e"},
            "compatibility":{"score":s[2],"evidence":"e"}} for i,s in zip(ids,scores)]})

    def test_graded_validate_and_score(self):
        from cg.cpp.protocol import validate_assessments, score_assessments
        ids=["x","y"]; mapping={"x":("no_note",0,0),"y":("note",0,0)}
        txt=self._mk(ids,[(1.0,1.0,0.5),(0.8,0.9,1.0)])
        validate_assessments(txt,set(ids),graded=True)
        import json; sc=score_assessments(json.loads(txt),mapping,graded=True)
        self.assertAlmostEqual(sc["q_no_note"],0.5)          # 1*1*0.5
        self.assertAlmostEqual(sc["q_note"],0.72)            # .8*.9*1
        self.assertAlmostEqual(sc["cpp"],0.22)

    def test_graded_rejects_out_of_range(self):
        from cg.cpp.protocol import validate_assessments
        with self.assertRaises(ValueError):
            validate_assessments(self._mk(["x"],[(1.2,1.0,1.0)]),{"x"},graded=True)

    def test_binary_still_rejects_score_field(self):
        from cg.cpp.protocol import validate_assessments
        with self.assertRaises(ValueError):
            validate_assessments(self._mk(["x"],[(1.0,1.0,1.0)]),{"x"},graded=False)
