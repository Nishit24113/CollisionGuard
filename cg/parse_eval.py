"""Map CooperBench's eval.json (+ result.json) for one pair into a TrialResult.

eval.json shape (cooperbench 0.0.29, eval/sandbox.py::test_merged):
  apply_status{agent1, agent2}         agent1 = patch of the LOWER feature id
  merge{status, strategy, diff[, naive_conflict]}
        status   in {clean, conflicts, missing_input, identical, error}
        strategy in {naive, union, skip-merge-identical, solo-agent1, None}
        naive_conflict is added by our patch V2 (scripts/patch_cooperbench.sh)
  feature1{feature_id, passed, exit_code, tests_passed, tests_failed, test_output}
  feature2{...}
  both_passed, error

WHY NOT USE upstream both_passed AS THE LABEL
  When the naive merge conflicts, upstream re-tests agent1's patch ALONE against
  both suites and reports both_passed=True with strategy "solo-agent1". That is not
  an integration of two agents' work. Upstream both_passed is also computed even
  when one patch failed to apply (merge.status == "missing_input").

PRIMARY SUCCESS (this module)
  success = no evaluator error
            AND both patches applied
            AND the merge is clean under the trial's merge_mode
                 raw   : the naive git merge was clean (or patches identical)
                 union : naive clean, or naive conflicted and union was clean
            AND both hidden suites passed ON THE MERGED TREE
  The upstream value is kept as extra["upstream_both_passed"].
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from .schema import TRIAL_STATUS_INFRA, TRIAL_STATUS_OK, TrialResult

MERGED_TREE_STATUSES = ("clean", "identical")
# Test output showing the ENVIRONMENT killed the run (out of memory) is not a coding
# outcome. Seen in local Docker: rustc SIGKILLed while compiling typst.
OOM_SIGNATURES = re.compile(
    r"signal: 9, SIGKILL|\bKilled\b|exit code 137|Cannot allocate memory|"
    r"std::bad_alloc|\bMemoryError\b|fatal error: out of memory", re.I)
CLEAN_STRATEGIES = {
    "raw": ("naive", "skip-merge-identical"),
    "union": ("naive", "union", "skip-merge-identical"),
}


def _naive_conflict(merge: dict, both_applied: bool) -> Optional[bool]:
    """Did the RAW (naive) merge conflict? None = not meaningful / unknown."""
    if not both_applied:
        return None                    # merging an empty side is trivially clean: uninformative
    if "naive_conflict" in merge:      # patch V2 records it explicitly
        return bool(merge["naive_conflict"])
    status = (merge.get("status") or "").lower()
    strategy = merge.get("strategy") or ""
    if strategy == "union" or strategy.startswith("solo-"):
        return True                    # both only happen after a naive conflict
    if status in ("conflict", "conflicts"):
        return True
    if status in MERGED_TREE_STATUSES:
        return False
    return None


def classify(data: dict, merge_mode: str = "raw") -> dict:
    """Pure function: eval.json dict -> outcome fields. Unit-tested model-free."""
    if merge_mode not in CLEAN_STRATEGIES:
        raise ValueError(f"unknown merge_mode {merge_mode!r}")
    merge = data.get("merge") or {}
    apply = data.get("apply_status") or {}
    f1 = data.get("feature1") or {}
    f2 = data.get("feature2") or {}
    status = (merge.get("status") or "").lower()
    strategy = merge.get("strategy") or ""
    eval_error = data.get("error")

    both_applied = apply.get("agent1") == "applied" and apply.get("agent2") == "applied"
    naive_conflict = _naive_conflict(merge, both_applied)

    problems: list[str] = []
    if eval_error:
        problems.append(f"eval_error: {eval_error}")
    for k in ("feature1", "feature2"):
        out = (data.get(k) or {}).get("test_output") or ""
        m = OOM_SIGNATURES.search(out)
        if m:
            problems.append(f"eval_oom: {k} test run killed by the environment ({m.group(0)})")
    if merge_mode == "raw" and strategy == "union":
        # The installed package ran union although this trial is raw-mode.
        problems.append("merge_mode_mismatch: union result in a raw-mode trial")

    merged_tree = status in MERGED_TREE_STATUSES and not strategy.startswith("solo-")
    clean = merged_tree and strategy in CLEAN_STRATEGIES[merge_mode]

    if problems:
        return {"status": TRIAL_STATUS_INFRA, "error": "; ".join(problems),
                "success": None, "merged_clean": None, "textual_conflict": naive_conflict,
                "tests_f1": None, "tests_f2": None, "both_applied": both_applied}

    tests_f1 = bool(f1.get("passed")) if merged_tree else None
    tests_f2 = bool(f2.get("passed")) if merged_tree else None
    success = bool(both_applied and clean and tests_f1 and tests_f2)
    return {"status": TRIAL_STATUS_OK, "error": None, "success": success,
            "merged_clean": (clean if both_applied else None),
            "textual_conflict": naive_conflict,
            "tests_f1": tests_f1, "tests_f2": tests_f2, "both_applied": both_applied}


PROVIDER_ERROR = re.compile(r"litellm\.|AuthenticationError|RateLimitError|APIConnectionError|"
                            r"ServiceUnavailable|InternalServerError|Key is blocked", re.I)


def provider_failure(result_path: Path) -> Optional[str]:
    """If any agent ENDED on a model-provider error (auth/blocked key, rate limit,
    connection), the trial has no valid coding outcome: the agent never got to work.
    Returns a reason string (-> infra_error, retryable), else None."""
    if not result_path.exists():
        return None
    try:
        agents = (json.loads(result_path.read_text(encoding="utf-8")).get("agents") or {})
    except (OSError, json.JSONDecodeError):
        return None
    for aid, a in agents.items():
        err = str(a.get("error") or "")
        if a.get("status") == "Error" and PROVIDER_ERROR.search(err):
            return f"provider_error: {aid}: {err[:160]}"
    return None


def _usage(result_path: Path) -> tuple[Optional[int], Optional[int], dict]:
    """Sum per-agent tokens from cooperbench's result.json. None = not reported."""
    if not result_path.exists():
        return None, None, {"result_json": False}
    try:
        res = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, None, {"result_json": "unreadable"}
    agents = res.get("agents") or {}
    summary = {
        aid: {k: a.get(k) for k in ("feature_id", "status", "steps", "input_tokens",
                                    "output_tokens", "patch_lines", "error")}
        for aid, a in agents.items()
    }
    pin = sum(int(a.get("input_tokens") or 0) for a in agents.values())
    pout = sum(int(a.get("output_tokens") or 0) for a in agents.values())
    steps = sum(int(a.get("steps") or 0) for a in agents.values())
    # upstream defaults missing usage to 0; 0 tokens after >0 steps means "unreported"
    if steps > 0 and pin == 0 and pout == 0:
        return None, None, {"result_json": True, "usage_unreported": True,
                            "agents": summary, "duration_s": res.get("duration_seconds")}
    return pin, pout, {"result_json": True, "agents": summary,
                       "duration_s": res.get("duration_seconds")}


def _patch_sizes(log_dir: Path, feats: list[int]) -> dict:
    out = {}
    for f in feats:
        p = log_dir / f"agent{f}.patch"
        out[str(f)] = p.stat().st_size if p.exists() else None
    return out


def eval_json_to_trial(
    eval_path: str | Path,
    *,
    condition: str,
    rep: int,
    seed: int,
    pair_id: str,
    feat_a: Optional[int] = None,
    feat_b: Optional[int] = None,
    merge_mode: str = "raw",
    note: Optional[str] = None,
    wall_time_s: float = 0.0,
    timestamp: str = "",
    model: str = "",
    engine: str = "",
    experiment_id: str = "",
    config_hash: str = "",
    attempt: int = 0,
) -> TrialResult:
    eval_path = Path(eval_path)
    data = json.loads(eval_path.read_text(encoding="utf-8"))
    c = classify(data, merge_mode)

    f1 = data.get("feature1") or {}
    f2 = data.get("feature2") or {}
    fid1, fid2 = f1.get("feature_id"), f2.get("feature_id")
    # Map sorted (feature1, feature2) back to this pair's (A, B) roles.
    if feat_a is not None and fid1 is not None and int(fid1) != int(feat_a):
        tests_a, tests_b = c["tests_f2"], c["tests_f1"]
    else:
        tests_a, tests_b = c["tests_f1"], c["tests_f2"]

    pin, pout, usage_extra = _usage(eval_path.parent / "result.json")
    pf = provider_failure(eval_path.parent / "result.json")
    if pf and c["status"] == "ok":
        c = {**c, "status": TRIAL_STATUS_INFRA, "error": pf, "success": None}
    feats = [x for x in (fid1, fid2) if x is not None]
    merge = data.get("merge") or {}

    return TrialResult(
        pair_id=pair_id, repo=data.get("repo", "") or pair_id.split("/")[0],
        condition=condition, rep=rep, seed=seed, note=note, model=model, engine=engine,
        experiment_id=experiment_id, config_hash=config_hash, attempt=attempt,
        status=c["status"], merge_mode=merge_mode,
        success=c["success"], merged_clean=c["merged_clean"],
        textual_conflict=c["textual_conflict"],
        tests_a_pass=tests_a, tests_b_pass=tests_b,
        individual_a_complete=None, individual_b_complete=None,   # filled by cg.standalone
        prompt_tokens=pin, completion_tokens=pout,
        wall_time_s=wall_time_s, timestamp=timestamp, error=c["error"],
        extra={
            "upstream_both_passed": bool(data.get("both_passed", False)),
            "both_applied": c["both_applied"],
            "apply_status": data.get("apply_status"),
            "merge_status": merge.get("status"),
            "merge_strategy": merge.get("strategy"),
            "feature_ids": [feat_a, feat_b] if feat_a is not None else feats,
            "eval_features": {
                str(f.get("feature_id")): {k: f.get(k) for k in
                                           ("passed", "exit_code", "tests_passed", "tests_failed")}
                for f in (f1, f2) if f.get("feature_id") is not None
            },
            "patch_bytes": _patch_sizes(eval_path.parent, feats),
            "eval_path": str(eval_path),
            "usage": usage_extra,
            "task_id": data.get("task_id"),
            "setting": data.get("setting"),
        },
    )
