"""Orchestrator: run CollisionGuard's two conditions over CooperBench pairs and
record one TrialResult per (pair, condition, rep).

This drives CooperBench via its CLI (reuse decision, 2026-10-25). The exact
`cooperbench run`/`eval` invocations are centralized in `_run_cmd` / `_eval_cmd`
and are marked VERIFY — confirm them against the installed package (see
INTEGRATION.md). Use --dry-run to print every command without executing.

Note condition = the shared note is prepended to each feature's feature.md for
the duration of the run (backed up + restored), then CooperBench runs unchanged.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt   # only for stamping AFTER runs; fine outside workflow sandbox
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import yaml

from .agents import CodingAgent
from .notes import get_or_make_note, augmented_feature_md
from .pairs import PairRef, from_subset, enumerate_all, load_feature_md
from .parse_eval import eval_json_to_trial
from .schema import TrialResult, append_jsonl, read_jsonl


def _done_keys(out: str) -> set[tuple[str, str, int]]:
    """(pair_id, condition, rep) already present in the output JSONL.

    Lets a requeued/preempted job RESUME instead of re-running finished trials.
    """
    done = set()
    for row in read_jsonl(out):
        done.add((row.get("pair_id"), row.get("condition"), row.get("rep")))
    return done


# ---- CooperBench command construction (VERIFY against installed package) -----

def _run_cmd(ref: PairRef, cfg: dict, run_name: str, log_root: Path,
             dataset_root: Path, backend: str) -> list[str]:
    """`cooperbench run` for one pair: two agents (one per feature), no messaging,
    naive-merge + both-suite eval (auto-eval produces eval.json). Flags confirmed
    against cooperbench 0.0.29 source."""
    m = cfg["model"]
    litellm_name = m.get("litellm_name") or ("openai/" + m["name"])
    # cg.cooper_run == cooperbench CLI + Apptainer monkeypatch + docker->apptainer shim.
    # openai/ route reads OPENAI_API_BASE/OPENAI_API_KEY (set in cooper_run) — no --base-url needed.
    return [sys.executable, "-m", "cg.cooper_run", "run", "-n", run_name,
            "-r", ref.repo, "-t", str(ref.task_id),
            "-f", f"{ref.feat_a},{ref.feat_b}",
            "-m", litellm_name, "-a", "mini_swe_agent_v2",
            "--setting", "coop", "--no-messaging",
            "--backend", backend,
            "--dataset-dir", str(dataset_root),
            "--log-dir", str(log_root)] + (
            ["--agent-config", os.path.expandvars(m["agent_config"])]
            if m.get("agent_config") else [])


def _eval_json_path(log_root: Path, run_name: str, ref: PairRef) -> Path:
    # cooperbench layout: LOGDIR/NAME/coop/REPO/TASK/f{min}_f{max}/eval.json (features sorted)
    feat = f"f{min(ref.feat_a, ref.feat_b)}_f{max(ref.feat_a, ref.feat_b)}"
    return Path(log_root) / run_name / "coop" / ref.repo / str(ref.task_id) / feat / "eval.json"


# ---- note injection (prepend note to feature.md, then restore) ---------------

@contextlib.contextmanager
def note_injected(ref: PairRef, dataset_root: Path, note: str):
    targets = [ref.feature_dir(dataset_root, ref.feat_a) / "feature.md",
               ref.feature_dir(dataset_root, ref.feat_b) / "feature.md"]
    backups: list[tuple[Path, str]] = []
    try:
        for md in targets:
            original = md.read_text(encoding="utf-8")
            backups.append((md, original))
            md.write_text(augmented_feature_md(original, note), encoding="utf-8")
        yield
    finally:
        for md, original in backups:            # always restore
            md.write_text(original, encoding="utf-8")


def _sh(cmd: list[str], dry: bool, timeout: int = 0) -> tuple[int, bool]:
    """Run a trial command. Returns (returncode, timed_out). A per-trial timeout
    stops one wedged trial (e.g. a hung /tmp/team.git push) from eating the whole
    job — the overnight A100 run burned ~4h on a single stuck note trial."""
    print("  $", " ".join(cmd))
    if dry:
        return 0, False
    try:
        return subprocess.run(cmd, timeout=(timeout or None)).returncode, False
    except subprocess.TimeoutExpired:
        print(f"    !! trial exceeded {timeout}s — killing it and moving on")
        return -99, True


def _failure_row(ref: PairRef, condition: str, rep: int, seed: int,
                 note: str | None, wall_s: float, reason: str,
                 model: str = "", engine: str = "") -> TrialResult:
    """A definitive row for a trial that produced no eval.json (timeout / crash /
    team-repo push failure). Recorded so the dataset has NO silent gaps — every
    (pair, condition, rep) gets exactly one row, which is what makes the two
    conditions comparable across A100 and Gaudi."""
    return TrialResult(
        pair_id=ref.pair_id, repo=ref.repo, condition=condition, rep=rep, seed=seed,
        note=note, model=model, engine=engine, success=False, wall_time_s=wall_s,
        timestamp=_dt.datetime.now().isoformat(timespec="seconds"), error=reason,
        extra={"feature_ids": [ref.feat_a, ref.feat_b], "task_id": ref.task_id,
               "setting": "coop", "failure": reason},
    )


def run_pair_condition(ref: PairRef, condition: str, reps: int, seeds: list[int],
                       cfg: dict, agent: CodingAgent, out: str, dry: bool,
                       done: set[tuple[str, str, int]] | None = None,
                       trial_timeout: int = 0, trial_retries: int = 1) -> None:
    dataset_root = Path(cfg["paths"]["cooperbench_root"]) / "dataset"
    cooper_root = Path(cfg["paths"]["cooperbench_root"])
    log_root = Path(cfg["paths"].get("cooper_logs") or (str(cooper_root) + "/cglogs"))
    backend = cfg.get("backend", "docker")
    done = done or set()
    model_name = cfg["model"]["name"]
    engine = os.environ.get("CG_ENGINE", "")

    # all reps already done for this (pair, condition)? skip note generation too.
    if all((ref.pair_id, condition, r) in done for r in range(reps)):
        print(f"[{condition}] {ref.pair_id} — all {reps} reps already done, skipping")
        return

    note = None
    if condition == "note" and not dry:   # note gen hits the model endpoint; skip in dry-run
        try:
            note = get_or_make_note(ref, dataset_root, cfg["paths"].get("notes_dir", "notes"),
                                    agent, seed=seeds[0], cap=cfg["experiment"]["note_word_cap"])
        except Exception as e:             # don't let note-gen crash the whole job
            print(f"    !! note generation failed ({e!r}); recording failure rows")
            for rep in range(reps):
                if (ref.pair_id, condition, rep) not in done:
                    append_jsonl(out, _failure_row(ref, condition, rep,
                                 seeds[rep % len(seeds)], None, 0.0, "note_gen_failed",
                                 model_name, engine))
            return

    for rep in range(reps):
        if (ref.pair_id, condition, rep) in done:
            print(f"[{condition}] {ref.pair_id} rep{rep} — already done, skipping")
            continue
        seed = seeds[rep % len(seeds)]
        run_name = f"cg_{ref.pair_id.replace('/', '_')}_{condition}_r{rep}"
        t0 = time.time()
        print(f"[{condition}] {ref.pair_id} rep{rep} seed{seed}")

        ctx = note_injected(ref, dataset_root, note) if (condition == "note" and not dry) \
            else contextlib.nullcontext()
        ej = _eval_json_path(log_root, run_name, ref)
        timed_out = False
        with ctx:
            # `run` auto-evals (writes eval.json). Retry a trial that produced none
            # (transient team-repo/push race) after clearing any stale containers.
            for attempt in range(1 + max(0, trial_retries)):
                if attempt:
                    print(f"    retry {attempt}/{trial_retries} (no eval.json yet)")
                    subprocess.run(["apptainer", "instance", "stop", "-a"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    shutil.rmtree(Path(log_root) / run_name, ignore_errors=True)  # fresh retry
                _rc, timed_out = _sh(
                    _run_cmd(ref, cfg, run_name, log_root, dataset_root, backend),
                    dry, trial_timeout)
                if dry or ej.exists() or timed_out:
                    break

        if dry:
            continue
        if ej.exists():
            trial = eval_json_to_trial(
                ej, condition=condition, rep=rep, seed=seed, pair_id=ref.pair_id,
                note=note, wall_time_s=time.time() - t0,
                timestamp=_dt.datetime.now().isoformat(timespec="seconds"),
                model=model_name, engine=engine,
            )
            append_jsonl(out, trial)
            print(f"    -> success={trial.success} merge={trial.extra.get('merge_strategy')}")
        else:
            reason = "trial_timeout" if timed_out else "no_eval_json"
            append_jsonl(out, _failure_row(ref, condition, rep, seed, note,
                                           time.time() - t0, reason, model_name, engine))
            print(f"    -> NO eval.json ({reason}); recorded failure row (no silent gap)")


def main() -> None:
    ap = argparse.ArgumentParser(description="Run CollisionGuard conditions over CooperBench pairs")
    ap.add_argument("--config", default="config/default.yaml")
    ap.add_argument("--subset", default="flash", help="CooperBench subset (flash|lite) or 'all'")
    ap.add_argument("--offset", type=int, default=0, help="skip the first N pairs (for SLURM array sharding)")
    ap.add_argument("--limit", type=int, default=0, help="max pairs (0 = no limit)")
    ap.add_argument("--conditions", nargs="+", default=["no_note", "note"])
    ap.add_argument("--reps", type=int, default=None)
    ap.add_argument("--out", default="runs/trials.jsonl")
    ap.add_argument("--no-resume", action="store_true", help="re-run trials even if already in --out")
    ap.add_argument("--trial-timeout", type=int, default=0,
                    help="kill + record a trial after N seconds (0 = no limit)")
    ap.add_argument("--trial-retries", type=int, default=1,
                    help="retry a trial that produced no eval.json this many times")
    ap.add_argument("--dry-run", action="store_true", help="print commands, do not execute")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    cfg["paths"] = {k: os.path.expandvars(v) if isinstance(v, str) else v
                    for k, v in cfg["paths"].items()}
    # Single source of truth for the model: CG_MODEL (set by the sbatch that also
    # serves it) overrides the config so the served model, cooperbench's -m, and
    # our note-gen client can never drift apart (mismatch => litellm 404).
    _env_model = os.environ.get("CG_MODEL")
    if _env_model:
        cfg["model"]["name"] = _env_model
        cfg["model"]["litellm_name"] = "openai/" + _env_model
    # Per-run isolation: a tagged job (e.g. the 32B run) points its logs/notes at
    # its own dirs so it can run in PARALLEL with another job (e.g. the 7B run)
    # without clobbering the shared cglogs_gaudi/ + notes_gaudi/.
    if os.environ.get("CG_COOPER_LOGS"):
        cfg["paths"]["cooper_logs"] = os.environ["CG_COOPER_LOGS"]
    if os.environ.get("CG_NOTES_DIR"):
        cfg["paths"]["notes_dir"] = os.environ["CG_NOTES_DIR"]
    reps = args.reps or cfg["experiment"]["reps"]
    seeds = cfg["experiment"]["seeds"]

    agent = CodingAgent(
        model=cfg["model"]["name"],
        api_base=os.environ.get("CG_API_BASE", cfg["model"]["api_base"]),
        api_key_env=cfg["model"].get("api_key_env", "CG_API_KEY"),
        temperature=cfg["model"]["temperature"],
        max_tokens=cfg["model"]["max_tokens"],
        request_timeout=cfg["model"]["request_timeout_s"],
    )

    dataset_root = Path(cfg["paths"]["cooperbench_root"]) / "dataset"
    refs = (enumerate_all(dataset_root) if args.subset == "all"
            else from_subset(dataset_root, args.subset))
    if args.offset:
        refs = refs[args.offset:]
    if args.limit:
        refs = refs[:args.limit]
    done = set() if args.no_resume else _done_keys(args.out)
    print(f"{len(refs)} pair(s); conditions={args.conditions}; reps={reps}; "
          f"dry_run={args.dry_run}; resuming past {len(done)} completed trial(s)")

    for ref in refs:
        for cond in args.conditions:
            run_pair_condition(ref, cond, reps, seeds, cfg, agent, args.out,
                               args.dry_run, done,
                               trial_timeout=args.trial_timeout,
                               trial_retries=args.trial_retries)


if __name__ == "__main__":
    main()
