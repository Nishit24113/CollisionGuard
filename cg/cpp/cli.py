"""Independent CPP CLI; never changes the baseline coding runner."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys
import urllib.request

import yaml

from .client import CachedClient,CallBudgetExceeded,atomic_json,locked
from .data import audit_trials,digest,load_pairs,prepare,write_json
from .runner import plan_run,protocol_hash,run_pair


def load_config(path):
    config=yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    for field in ("api_base","api_key_env","assessor_model","probe_settings","assessor_settings"):
        if field not in config:raise ValueError(f"Config missing {field}")
    if int(config.get("k",2)) not in {1,2,3}:raise ValueError("K must be 1, 2 or 3")
    if config.get("grading","binary") not in {"binary","graded"}:raise ValueError("grading must be binary or graded")
    return config


def parser():
    ap=argparse.ArgumentParser(description="Counterfactual Plan Probing: prepare, score, and replay fixed coding outcomes")
    sub=ap.add_subparsers(dest="command",required=True)
    audit=sub.add_parser("audit",help="Audit raw trials without model calls")
    audit.add_argument("--trials",nargs="+",required=True);audit.add_argument("--worker-model",required=True)
    audit.add_argument("--baseline-protocol",required=True);audit.add_argument("--out",required=True)
    pre=sub.add_parser("prepare",help="Freeze exact task/note inputs and normalized strict labels")
    pre.add_argument("--dataset-root",required=True);pre.add_argument("--subset-file",required=True)
    pre.add_argument("--trials",nargs="+",required=True);pre.add_argument("--worker-model",required=True)
    pre.add_argument("--baseline-protocol",required=True);pre.add_argument("--source-revision",required=True)
    pre.add_argument("--notes-dir");pre.add_argument("--trust-note-cache",action="store_true")
    pre.add_argument("--out",required=True)
    for name in ("plan","run"):
        run=sub.add_parser(name,help="Print inference plan" if name=="plan" else "Generate cached description-only scores")
        run.add_argument("--manifest",required=True);run.add_argument("--config",default="config/cpp_v1.yaml")
        run.add_argument("--methods",nargs="+",choices=["cpp","direct","matched"],default=["cpp"])
        run.add_argument("--limit",type=int,default=0)
        run.add_argument("--shard-index",type=int,default=0);run.add_argument("--shard-count",type=int,default=1)
        run.add_argument("--order-seed",type=int,default=0);run.add_argument("--out",required=True)
        if name=="run":run.add_argument("--max-api-attempts",type=int,required=True)
    doctor=sub.add_parser("doctor",help="Check environment and optionally endpoint model ids; never prints a key")
    doctor.add_argument("--config",default="config/cpp_v1.yaml")
    doctor.add_argument("--check-endpoint",action="store_true")
    ev=sub.add_parser("evaluate",help="Replay selectors on paired strict outcomes; no inference")
    ev.add_argument("--manifest",required=True);ev.add_argument("--trials",required=True)
    ev.add_argument("--scores",required=True);ev.add_argument("--out",required=True)
    ev.add_argument("--methods",nargs="+",choices=["cpp","direct","matched"],default=["cpp"])
    ev.add_argument("--budgets",nargs="+",type=float,default=[.1,.25,.5])
    ev.add_argument("--cohort",choices=["complete","available"],default="complete")
    ev.add_argument("--scope",choices=["loro","global"],default="loro")
    ev.add_argument("--bootstrap",type=int,default=10000);ev.add_argument("--seed",type=int,default=0)
    return ap


def main(argv=None):
    args=parser().parse_args(argv)
    try:
        if args.command=="audit":
            result=audit_trials(args.trials,args.worker_model,args.baseline_protocol)
            write_json(args.out,result)
        elif args.command=="prepare":
            result=prepare(args.dataset_root,args.subset_file,args.trials,args.worker_model,
                args.baseline_protocol,args.source_revision,args.out,args.notes_dir,args.trust_note_cache)
        elif args.command=="doctor":
            cfg=load_config(args.config);configured=bool(os.environ.get(cfg["api_key_env"]))
            packages={}
            for name in ("numpy","scikit-learn","PyYAML"):
                try:packages[name]=importlib.metadata.version(name)
                except importlib.metadata.PackageNotFoundError:packages[name]=None
            result={"api_base":cfg["api_base"],"key_environment_variable":cfg["api_key_env"],
                    "key_configured":configured,"python":platform.python_version(),"packages":packages,
                    "endpoint_checked":False,"model_calls":0}
            if args.check_endpoint:
                if not configured:raise ValueError(f"Set {cfg['api_key_env']} in your runtime; do not paste keys into chat or source")
                request=urllib.request.Request(cfg["api_base"].rstrip("/")+"/models",
                    headers={"Authorization":"Bearer "+os.environ[cfg["api_key_env"]]})
                with urllib.request.urlopen(request,timeout=30) as response:models=json.load(response)
                available={x["id"] for x in models["data"]}
                required=set(cfg.get("primary_worker_models",[]))|{cfg["assessor_model"]}
                result.update(endpoint_checked=True,missing_model_ids=sorted(required-available))
                if required-available:raise ValueError("One or more frozen model ids are unavailable; record an explicit protocol revision")
            print(json.dumps(result,indent=2))
            return 0 if configured and all(packages.values()) else 2
        elif args.command in {"plan","run"}:
            cfg=load_config(args.config);all_pairs=load_pairs(args.manifest)
            if not 0<=args.shard_index<args.shard_count:raise ValueError("Invalid shard index/count")
            if args.limit<0:raise ValueError("Limit cannot be negative")
            selected=all_pairs[args.shard_index::args.shard_count]
            if args.limit:selected=selected[:args.limit]
            if not selected:raise ValueError("No pairs selected for this shard")
            result=plan_run(selected,cfg,args.methods)
            result.update(manifest_hash=digest([p.to_dict() for p in all_pairs]),
                          shard_index=args.shard_index,shard_count=args.shard_count)
            out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
            frozen={"protocol_hash":protocol_hash(cfg),"config":cfg,
                    "manifest_hash":result["manifest_hash"],"python":platform.python_version(),
                    "order_seed":args.order_seed}
            with locked(out/"protocol.lock"):
                path=out/"frozen_protocol.json"
                if path.exists():
                    previous=json.loads(path.read_text(encoding="utf-8"))
                    if any(previous[k]!=frozen[k] for k in ("protocol_hash","manifest_hash","order_seed")):
                        raise ValueError("Protocol/manifest changed; use a new output directory")
                else:atomic_json(path,frozen)
            atomic_json(out/f"plan-shard-{args.shard_index}.json",result)
            if args.command=="run":
                client=CachedClient(cfg,out,args.max_api_attempts)
                failures=[];ok=0
                for pair in selected:
                    try:
                        run_pair(pair,cfg,client,args.methods,args.order_seed);ok+=1
                        print(f"scored {pair.pair_id}",flush=True)
                    except CallBudgetExceeded:
                        raise
                    except (ValueError,RuntimeError,OSError) as exc:
                        failures.append({"pair_id":pair.pair_id,"error":str(exc)[:300]})
                        print(f"unscored {pair.pair_id}: {type(exc).__name__}",flush=True)
                result.update(successful_pairs=ok,unscored_pairs=failures)
                atomic_json(out/f"run-shard-{args.shard_index}.json",result)
                print(json.dumps(result,indent=2))
                return 0 if not failures else 2
        else:
            if "cpp" not in args.methods:raise ValueError("Evaluation requires CPP; request any completed forecast baselines additionally")
            if args.bootstrap<1:raise ValueError("Bootstrap draws must be positive")
            from .policies import evaluate
            result=evaluate(load_pairs(args.manifest),args.trials,args.scores,args.out,args.budgets,
                            args.cohort,args.scope,args.methods,args.bootstrap,args.seed)
            result={"output":str(Path(args.out)/"policy_results.json"),
                    "worker_model":result["worker_model"],"coverage":result["coverage"],
                    "no_note_value":result["no_note_value"],"note_all_value":result["note_all_value"],
                    "paired_effect_pp":result["paired_effect_pp"],"policy_rows":len(result["rows"])}
        print(json.dumps(result,indent=2))
        return 0
    except (ValueError,RuntimeError,OSError,KeyError) as exc:
        print(f"CPP stopped: {exc}",file=sys.stderr)
        return 2
