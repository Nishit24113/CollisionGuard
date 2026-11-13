"""Description-only inference. This module never opens baseline outcome files."""
from __future__ import annotations

import json
from pathlib import Path

from . import VERSION
from .client import atomic_json
from .data import digest
from .protocol import (PROMPT_VERSION,PLAN_SYSTEM,JUDGE_SYSTEM,FORECAST_SYSTEM,
                       plan_messages,blinded_batch,validate_plan,validate_assessments,
                       score_assessments,validate_forecast)


def protocol_hash(config):
    implementation={p.name:digest(p.read_text(encoding="utf-8"))
                    for p in sorted(Path(__file__).parent.glob("*.py"))}
    return digest({"version":VERSION,"prompt_version":PROMPT_VERSION,"config":config,
                   "implementation":implementation,
                   "prompts":[PLAN_SYSTEM,JUDGE_SYSTEM,FORECAST_SYSTEM]})


def plan_run(pairs,config,methods):
    k=int(config.get("k",2))
    if k not in {1,2}:
        raise ValueError("CPP v1 supports K=1 or K=2 only")
    per={"cpp":4*k+1,"direct":1,"matched":4*k+1}
    if not methods or set(methods)-set(per) or len(set(methods))!=len(methods):
        raise ValueError("Methods are cpp, direct, matched")
    return {"kind":"inference_plan","protocol_hash":protocol_hash(config),
            "worker_model":pairs[0].worker_model,"assessor_model":config["assessor_model"],
            "pairs":len(pairs),"methods":methods,"k":k,
            "successful_calls_without_cache_or_retries":sum(per[m] for m in methods)*len(pairs),
            "calls_per_pair":{m:per[m] for m in methods},
            "includes_baseline_outcomes":False,
            "budget_definition":"note exposure, not a limit on note generation or selector inference"}


def run_pair(pair,config,client,methods=("cpp",),order_seed=0):
    if pair.worker_model in config.get("excluded_worker_models",[]):
        raise ValueError("Worker is excluded because its baseline reflects harness incompatibility")
    k=int(config.get("k",2))
    meta=plan_run([pair],config,list(methods))
    identity={"pair_id":pair.pair_id,"repo":pair.repo,"input_hash":pair.input_hash,
              "note_hash":pair.note_hash,"worker_model":pair.worker_model,
              "baseline_protocol":pair.baseline_protocol,"protocol_hash":meta["protocol_hash"],
              "order_seed":order_seed,"k":k}
    results={};receipts={}

    def call(model,messages,logical,settings,validator):
        return client.complete(model,messages,[pair.input_hash,meta["protocol_hash"],*logical],settings,validator)

    if "cpp" in methods:
        plans={};rr=[]
        for arm in ("no_note","note"):
            for agent in ("A","B"):
                task=pair.task_a if agent=="A" else pair.task_b
                for index in range(k):
                    value,receipt=call(pair.worker_model,plan_messages(pair,agent,arm),
                        ["plan",arm,agent,index],config["probe_settings"],
                        lambda text,task=task:validate_plan(text,task,config.get("quote_grounding","exact")))
                    plans[arm,agent,index]=value;rr.append(receipt)
        graded=config.get("grading","binary")=="graded"
        messages,mapping=blinded_batch(pair,plans,k,order_seed,graded)
        judged,receipt=call(config["assessor_model"],messages,["assess",order_seed],
            config["assessor_settings"],lambda text:validate_assessments(text,mapping,graded))
        rr.append(receipt)
        results["cpp"]=score_assessments(judged,mapping,graded)
        receipts["cpp"]=rr
        atomic_json(client.out/"assessments"/(digest([identity,"cpp"])+".json"),
                    {"identity":identity,"anonymous_id_mapping":mapping,"assessments":judged})

    def forecast_messages(extra=None):
        data={"task_a":pair.task_a,"task_b":pair.task_b,"shared_note":pair.note}
        if extra is not None:
            data["independent_forecasts"]=extra
        return [{"role":"system","content":FORECAST_SYSTEM},
                {"role":"user","content":json.dumps(data,ensure_ascii=False)}]

    if "direct" in methods:
        value,receipt=call(pair.worker_model,forecast_messages(),["direct",0],
                           config["probe_settings"],validate_forecast)
        results["direct"]=value["predicted_gain"];receipts["direct"]=[receipt]
    if "matched" in methods:
        forecasts=[];rr=[]
        for index in range(4*k):
            value,receipt=call(pair.worker_model,forecast_messages(),["matched_worker",index],
                               config["probe_settings"],validate_forecast)
            forecasts.append(value);rr.append(receipt)
        value,receipt=call(config["assessor_model"],forecast_messages(forecasts),["matched_aggregate"],
                           config["assessor_settings"],validate_forecast)
        rr.append(receipt)
        results["matched"]=value["predicted_gain"];receipts["matched"]=rr
    artifact={**identity,"status":"ok","scores":results,"receipts":receipts,
              "transport":"fixture" if client.transport else "live",
              "unknown_is_a_coding_failure":False,
              "k1_reuse_is_a_quality_ablation_not_a_measured_compute_saving":True}
    atomic_json(client.out/"scores"/(digest([pair.input_hash,meta["protocol_hash"],order_seed,sorted(methods)])+".json"),artifact)
    return artifact
