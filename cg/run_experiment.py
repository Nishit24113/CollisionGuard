"""Orchestrator: run CollisionGuard's conditions over CooperBench pairs.

    python -m cg.run_experiment --config config/air_pilot.yaml --shard 0 --num-shards 1
    python -m cg.run_experiment --config ... --dry-run       # build views, print commands

Layout of one experiment (everything keyed by the config hash, see cg.provenance):

    <runs_root>/<experiment_id>__<config_hash>/
        identity.json               what the hash covers (+ environment record)
        manifest.json               frozen pair list + dataset file hashes (cg.manifest)
        notes_status.jsonl          one row per pair: note ok / blocked
        attempts_shard<k>.jsonl     EVERY attempt, including failed ones (never deleted)
        trials_shard<k>.jsonl       FINAL rows: status=ok, or infra_error once exhausted
        views/<run_name>/           per-trial dataset view (cg.dataset_view)
        agent_configs/<run_name>.yaml
        cglogs/<run_name>/...       cooperbench logs: eval.json, result.json, patches, trajectories

Resume rule: a (pair, condition, rep) is DONE only with a status=ok row, or once it has
used max_attempts attempts. Infrastructure failures are retried up to that bound. When
the bound is reached, a final infra_error row is written, which the report counts as
missing (never as a coding failure).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

from . import apptainer_backend, backend
from .agents import PlannerClient
from .conditions import augmented_feature_md
from .dataset_view import build_view, verify_view
from .manifest import load_or_create
from .notes import NoteRecord, pregenerate_notes
from .pairs import PairRef, load_feature_md
from .parse_eval import eval_json_to_trial
from .provenance import check_cooperbench, config_identity, environment_record
from .schema import TRIAL_STATUS_INFRA, TRIAL_STATUS_OK, TrialResult, append_jsonl, read_jsonl

SUPPORTED_HARNESSES = ("mini_swe_agent_v2",)
PLANNED_HARNESSES = ("opencode",)            # see docs/OPENCODE_ADAPTER.md


# ---- config ------------------------------------------------------------------

def _deep_merge(a: dict, b: dict) -> dict:
    out = dict(a)
    for k, v in b.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_config(path: str | Path) -> dict:
    """Load a config, following `base:` (relative path) for profile inheritance,
    then apply CG_* env overrides. Env overrides are part of the identity hash."""
    path = Path(path)
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if cfg.get("base"):
        cfg = _deep_merge(load_config_raw(path.parent / cfg.pop("base")), cfg)
    env = os.environ.get
    m, p, exp = cfg.setdefault("model", {}), cfg.setdefault("planner", {}), cfg.setdefault("experiment", {})
    if env("CG_MODEL"):
        m["name"] = env("CG_MODEL")
    if env("CG_API_BASE"):
        m["api_base"] = env("CG_API_BASE")
    if env("CG_REASONING_EFFORT"):
        m["reasoning_effort"] = env("CG_REASONING_EFFORT")
    if env("CG_HARNESS"):
        m["harness"] = env("CG_HARNESS")
    if env("CG_PLANNER_MODEL"):
        p["name"] = env("CG_PLANNER_MODEL")
    if env("CG_PLANNER_API_BASE"):
        p["api_base"] = env("CG_PLANNER_API_BASE")
    if env("CG_PLANNER_REASONING_EFFORT"):
        p["reasoning_effort"] = env("CG_PLANNER_REASONING_EFFORT")
    if env("CG_EXPERIMENT_ID"):
        exp["id"] = env("CG_EXPERIMENT_ID")
    if env("CG_MERGE_MODE"):
        cfg.setdefault("merge", {})["strategy"] = env("CG_MERGE_MODE")
    p.setdefault("name", m.get("name"))
    p.setdefault("api_base", m.get("api_base"))
    cfg["paths"] = {k: os.path.expandvars(v) if isinstance(v, str) else v
                    for k, v in (cfg.get("paths") or {}).items()}
    if env("CG_ROOT"):                       # workstation: repo root holding ./dataset
        cfg["paths"]["cooperbench_root"] = env("CG_ROOT")
    if env("CG_RUNS_ROOT"):
        cfg["paths"]["runs_root"] = env("CG_RUNS_ROOT")
    if env("CG_NOTES_DIR"):
        cfg["paths"]["notes_dir"] = env("CG_NOTES_DIR")
    return cfg


def load_config_raw(path: Path) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if cfg.get("base"):
        cfg = _deep_merge(load_config_raw(path.parent / cfg.pop("base")), cfg)
    return cfg


# ---- state -------------------------------------------------------------------

def _key(row: dict) -> tuple[str, str, int]:
    return (row.get("pair_id"), row.get("condition"), row.get("rep"))


def load_state(exp_dir: Path) -> tuple[set, Counter]:
    """(final keys, attempts per key) across ALL shards of this experiment."""
    final = set()
    for f in exp_dir.glob("trials_shard*.jsonl"):
        for row in read_jsonl(f):
            final.add(_key(row))
    attempts: Counter = Counter()
    for f in exp_dir.glob("attempts_shard*.jsonl"):
        for row in read_jsonl(f):
            attempts[_key(row)] += 1
    return final, attempts


# ---- per-trial pieces ----------------------------------------------------------

def trial_agent_config(cfg: dict, seed: int, trial_tag: str) -> dict:
    """The --agent-config YAML for ONE trial: base agent config + this trial's seed,
    sampling, reasoning effort, headers, and step limit. This is how seeds and limits
    actually reach the coding agents (litellm model_kwargs)."""
    m = cfg["model"]
    base: dict = {}
    if m.get("agent_config"):
        p = Path(os.path.expandvars(m["agent_config"]))
        if not p.exists():
            p = Path(__file__).resolve().parent.parent / "config" / Path(m["agent_config"]).name
        base = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("config", {})
    kw: dict = {"temperature": m.get("temperature", 0.2)}
    if m.get("max_tokens"):
        kw["max_tokens"] = m["max_tokens"]
    if m.get("seed_control", True):
        kw["seed"] = seed              # sent; whether the server honours it is checked via the proxy
    if m.get("reasoning_effort"):
        kw["reasoning_effort"] = m["reasoning_effort"]
    headers = dict(m.get("extra_headers") or {})
    headers["x-cg-trial"] = trial_tag  # stripped + logged by cg.record_proxy; harmless otherwise
    kw["extra_headers"] = headers
    over = {"model": {"model_kwargs": kw}}
    if m.get("step_limit"):
        over["agent"] = {"step_limit": int(m["step_limit"])}
    return {"config": _deep_merge(base, over)}


def run_cmd(ref: PairRef, cfg: dict, run_name: str, log_root: Path, view_root: Path,
            agent_config_path: Path) -> list[str]:
    harness = cfg["model"].get("harness", "mini_swe_agent_v2")
    if harness in PLANNED_HARNESSES:
        raise SystemExit(f"!! harness {harness!r} is planned but NOT implemented yet "
                         "(see docs/OPENCODE_ADAPTER.md). Use mini_swe_agent_v2.")
    if harness not in SUPPORTED_HARNESSES:
        raise SystemExit(f"!! unknown harness {harness!r}")
    return [sys.executable, "-m", "cg.cooper_run", "run", "-n", run_name,
            "-r", ref.repo, "-t", str(ref.task_id),
            "-f", f"{ref.feat_a},{ref.feat_b}",
            "-m", "openai/" + cfg["model"]["name"], "-a", harness,
            "--setting", "coop", "--no-messaging", "--concurrency", "1",
            "--backend", "docker",            # redirected to Apptainer by cg.cooper_run
            "--dataset-dir", str(view_root),
            "--log-dir", str(log_root),
            "--agent-config", str(agent_config_path)]


def eval_json_path(log_root: Path, run_name: str, ref: PairRef) -> Path:
    feat = f"f{min(ref.feat_a, ref.feat_b)}_f{max(ref.feat_a, ref.feat_b)}"
    return log_root / run_name / "coop" / ref.repo / str(ref.task_id) / feat / "eval.json"


def run_owned(cmd: list[str], env: dict, timeout: int, prefix: str,
              log_path: Path) -> tuple[int, bool]:
    """Run cmd in its OWN process group; on timeout kill the whole group, then stop
    only the Apptainer instances carrying this trial's prefix."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("ab") as log:
        proc = subprocess.Popen(cmd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True)
        timed_out = False
        try:
            rc = proc.wait(timeout=timeout or None)
        except subprocess.TimeoutExpired:
            timed_out = True
            for sig, grace in ((signal.SIGTERM, 30), (signal.SIGKILL, 10)):
                try:
                    os.killpg(proc.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    proc.wait(timeout=grace)
                    break
                except subprocess.TimeoutExpired:
                    continue
            rc = -99
    stopped = backend.cleanup_trial(prefix)
    if stopped:
        print(f"    cleaned {len(stopped)} leftover instance(s) with prefix {prefix}")
    return rc, timed_out


def infra_row(ref: PairRef, cond: str, rep: int, seed: int, note: str | None,
              wall: float, reason: str, ctx: dict, attempt: int) -> TrialResult:
    return TrialResult(
        pair_id=ref.pair_id, repo=ref.repo, condition=cond, rep=rep, seed=seed, note=note,
        model=ctx["model"], engine=ctx["engine"], experiment_id=ctx["experiment_id"],
        config_hash=ctx["config_hash"], attempt=attempt, status=TRIAL_STATUS_INFRA,
        merge_mode=ctx["merge_mode"], wall_time_s=wall,
        timestamp=_dt.datetime.now().isoformat(timespec="seconds"), error=reason,
        extra={"feature_ids": [ref.feat_a, ref.feat_b], "task_id": ref.task_id,
               "setting": "coop", "failure": reason})


def run_trial(ref: PairRef, cond: str, rep: int, attempt: int, note: NoteRecord | None,
              cfg: dict, ctx: dict, dataset_root: Path, exp_dir: Path, dry: bool) -> TrialResult | None:
    seeds = cfg["experiment"]["seeds"]
    seed = seeds[rep % len(seeds)]
    safe = ref.pair_id.replace("/", "_")
    run_name = f"{ctx['config_hash']}_{safe}_{cond}_r{rep}_a{attempt}"
    log_root = exp_dir / "cglogs"

    # 1) per-trial dataset view (the shared dataset is never modified)
    texts = {f: load_feature_md(dataset_root, ref, f) for f in (ref.feat_a, ref.feat_b)}
    if cond == "note":
        text = note.note if note else "<DRY-RUN NOTE>"
        texts = {ref.feat_a: augmented_feature_md(texts[ref.feat_a], text, "A", ref.feat_a, ref.feat_b),
                 ref.feat_b: augmented_feature_md(texts[ref.feat_b], text, "B", ref.feat_b, ref.feat_a)}
    view = build_view(dataset_root, exp_dir / "views" / run_name, ref, texts)
    problems = verify_view(view, ref, texts)
    if problems:
        raise RuntimeError(f"dataset view verification failed: {problems}")

    # 2) per-trial agent config
    acp = exp_dir / "agent_configs" / f"{run_name}.yaml"
    acp.parent.mkdir(parents=True, exist_ok=True)
    acp.write_text(yaml.safe_dump(trial_agent_config(cfg, seed, run_name), sort_keys=True),
                   encoding="utf-8")

    cmd = run_cmd(ref, cfg, run_name, log_root, view, acp)
    print(f"[{cond}] {ref.pair_id} rep{rep} attempt{attempt} seed{seed}")
    print("  $", " ".join(cmd))
    if dry:
        return None

    prefix = (f"{apptainer_backend.instance_prefix()}-{ctx['config_hash'][:6]}-"
              f"{hashlib.sha256(run_name.encode()).hexdigest()[:8]}")
    env = dict(os.environ)
    env["CG_INSTANCE_PREFIX"] = prefix
    env["CG_MERGE_UNION"] = "1" if ctx["merge_mode"] == "union" else "0"
    env["OPENAI_API_BASE"] = cfg["model"]["api_base"]
    env["CG_STRIP_REASONING_HISTORY"] = "1" if cfg["model"].get("strip_reasoning_history") else "0"
    env["CG_PROVIDE_APPLY_PATCH"] = "1" if cfg["model"].get("provide_apply_patch") else "0"
    t0 = time.time()
    _rc, timed_out = run_owned(cmd, env, int(cfg["experiment"].get("trial_timeout_s", 2400)),
                               prefix, exp_dir / "trial_logs" / f"{run_name}.log")
    wall = time.time() - t0
    ej = eval_json_path(log_root, run_name, ref)
    if ej.exists():
        return eval_json_to_trial(
            ej, condition=cond, rep=rep, seed=seed, pair_id=ref.pair_id,
            feat_a=ref.feat_a, feat_b=ref.feat_b, merge_mode=ctx["merge_mode"],
            note=(note.note if note else None), wall_time_s=wall,
            timestamp=_dt.datetime.now().isoformat(timespec="seconds"),
            model=ctx["model"], engine=ctx["engine"], experiment_id=ctx["experiment_id"],
            config_hash=ctx["config_hash"], attempt=attempt)
    return infra_row(ref, cond, rep, seed, note.note if note else None, wall,
                     "trial_timeout" if timed_out else "no_eval_json", ctx, attempt)


# ---- main --------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True)
    ap.add_argument("--subset", default=None, help="override experiment.subset (flash|lite|all)")
    ap.add_argument("--repos", nargs="*", default=None, help="restrict selection to these repos")
    ap.add_argument("--pairs", nargs="*", default=None, help="explicit pair_ids (frozen order)")
    ap.add_argument("--shard", type=int, default=int(os.environ.get("SLURM_ARRAY_TASK_ID", 0)))
    ap.add_argument("--num-shards", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0, help="first N pairs of the frozen manifest")
    ap.add_argument("--conditions", nargs="+", default=None)
    ap.add_argument("--reps", type=int, default=None)
    ap.add_argument("--notes-only", action="store_true", help="pre-generate notes, then exit")
    ap.add_argument("--dry-run", action="store_true", help="build views + print commands only")
    ap.add_argument("--skip-pin-check", action="store_true", help="(dry-run only) skip cooperbench pin check")
    a = ap.parse_args()

    cfg = load_config(a.config)
    exp = cfg["experiment"]
    if a.skip_pin_check and not a.dry_run:
        raise SystemExit("!! --skip-pin-check is only allowed with --dry-run")
    if not a.skip_pin_check:
        check_cooperbench(strict=True)
    chash, ident = config_identity(cfg)
    merge_mode = (cfg.get("merge") or {}).get("strategy", "raw")
    ctx = {"config_hash": chash, "experiment_id": exp.get("id", "exp"),
           "model": cfg["model"]["name"], "engine": os.environ.get("CG_ENGINE", cfg["model"].get("provider", "")),
           "merge_mode": merge_mode}
    dataset_root = Path(cfg["paths"]["cooperbench_root"]) / "dataset"
    exp_dir = Path(cfg["paths"]["runs_root"]) / f"{ctx['experiment_id']}__{chash}"
    exp_dir.mkdir(parents=True, exist_ok=True)
    idp = exp_dir / "identity.json"
    if not idp.exists():
        idp.write_text(json.dumps({"config_hash": chash, "identity": ident, "config": cfg}, indent=2),
                       encoding="utf-8")
    (exp_dir / "env").mkdir(exist_ok=True)
    (exp_dir / "env" / f"shard{a.shard}_{os.environ.get('SLURM_JOB_ID', 'local')}.json").write_text(
        json.dumps(environment_record({"config_hash": chash}), indent=2), encoding="utf-8")

    refs = load_or_create(exp_dir, dataset_root, subset=a.subset or exp.get("subset", "flash"),
                          repos=a.repos if a.repos is not None else exp.get("repos"),
                          pairs=a.pairs if a.pairs is not None else exp.get("pairs"))
    if a.limit:
        refs = refs[:a.limit]
    mine = [r for i, r in enumerate(refs) if i % a.num_shards == a.shard]
    # Pairs excluded from analysis (e.g. typst: evaluator OOM, rule 1) are not run.
    # Shard assignment above is unchanged, so skipping never moves pairs between shards.
    skip = [x for x in os.environ.get("CG_SKIP_REPOS", "").split(",") if x]
    if skip:
        before = len(mine)
        mine = [r for r in mine if r.repo not in skip]
        print(f"   skipping repos {skip}: {before - len(mine)} pair(s) not run")
    conditions = a.conditions or exp["conditions"]
    reps = a.reps or exp["reps"]
    max_attempts = int(exp.get("max_attempts", 3))
    print(f"experiment {exp_dir.name}: {len(refs)} pairs total, shard {a.shard}/{a.num_shards} "
          f"-> {len(mine)} pairs; conditions={conditions} reps={reps} merge={merge_mode} "
          f"harness={cfg['model'].get('harness')} max_attempts={max_attempts} dry={a.dry_run}")

    # 1) notes FIRST, for every pair in this shard, before any coding trial
    notes: dict[str, NoteRecord] = {}
    if "note" in conditions and not a.dry_run:
        pl = cfg["planner"]
        planner = PlannerClient(
            model=pl["name"], api_base=pl["api_base"], api_key_env=pl.get("api_key_env", "CG_API_KEY"),
            temperature=pl.get("temperature", 0.2), max_tokens=pl.get("max_tokens", 4096),
            request_timeout=pl.get("request_timeout_s", 600),
            reasoning_effort=pl.get("reasoning_effort"), extra_headers=pl.get("extra_headers"))
        notes = pregenerate_notes(mine, dataset_root, cfg["paths"]["notes_dir"], planner,
                                  prompt_version=exp["note_prompt_version"], seed=pl.get("seed", 0),
                                  cap=exp["note_word_cap"], max_tokens=pl.get("max_tokens", 4096),
                                  status_log=exp_dir / "notes_status.jsonl",
                                  retries=int(pl.get("retries", 4)))
        print(f"   notes: {len(notes)}/{len(mine)} pairs have a note "
              f"({len(mine) - len(notes)} blocked; see notes_status.jsonl)")
    if a.notes_only:
        return

    # 2) coding trials
    final, attempts = load_state(exp_dir)
    att_log = exp_dir / f"attempts_shard{a.shard}.jsonl"
    out = exp_dir / f"trials_shard{a.shard}.jsonl"
    for ref in mine:
        for cond in conditions:
            if cond == "note" and not a.dry_run and ref.pair_id not in notes:
                print(f"[note] {ref.pair_id}: note blocked -> skipping arm (missingness, not failure)")
                continue
            for rep in range(reps):
                k = (ref.pair_id, cond, rep)
                if k in final:
                    continue
                while attempts[k] < max_attempts:
                    row = run_trial(ref, cond, rep, attempts[k], notes.get(ref.pair_id), cfg, ctx,
                                    dataset_root, exp_dir, a.dry_run)
                    if row is None:            # dry run
                        break
                    attempts[k] += 1
                    append_jsonl(att_log, row)
                    if row.status == TRIAL_STATUS_OK:
                        append_jsonl(out, row)
                        final.add(k)
                        print(f"    -> ok success={row.success} conflict={row.textual_conflict} "
                              f"applied={row.extra.get('apply_status')}")
                        break
                    print(f"    -> infra: {row.error} (attempt {attempts[k]}/{max_attempts})")
                    if row.error and re.search(r"Key is blocked|AuthenticationError|auth_error", row.error, re.I):
                        # A blocked/invalid key: retrying only burns attempts and (before the
                        # provider_failure fix) produced fake coding failures. Stop the shard.
                        print("!! KEY BLOCKED / AUTH FAILURE: stopping this shard. "
                              "Do not retry with other keys until the cause is cleared.")
                        raise SystemExit(5)
                    if attempts[k] >= max_attempts:
                        append_jsonl(out, row)     # final infra_error row; counted as MISSING
                        final.add(k)
                if a.dry_run:
                    continue


if __name__ == "__main__":
    main()
