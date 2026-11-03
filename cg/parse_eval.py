"""Map CooperBench's eval.json (per pair) into our TrialResult.

eval.json fields (from the CooperBench engineering brief / eval/sandbox.py):
  repo, task_id, features, setting,
  apply_status{agent1, agent2},
  merge{status, strategy, diff},         # status in {clean, conflicts, ...}
  feature1{feature_id, passed, exit_code, tests_passed, tests_failed, test_output},
  feature2{...},
  both_passed, error, evaluated_at
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .schema import TrialResult


def eval_json_to_trial(
    eval_path: str | Path,
    *,
    condition: str,
    rep: int,
    seed: int,
    pair_id: str,
    note: Optional[str] = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    wall_time_s: float = 0.0,
    timestamp: str = "",
    individual_a_complete: bool = False,
    individual_b_complete: bool = False,
    model: str = "",
    engine: str = "",
) -> TrialResult:
    data = json.loads(Path(eval_path).read_text(encoding="utf-8"))

    merge = data.get("merge") or {}
    f1 = data.get("feature1") or {}
    f2 = data.get("feature2") or {}
    status = (merge.get("status") or "").lower()

    return TrialResult(
        pair_id=pair_id,
        repo=data.get("repo", ""),
        condition=condition,
        rep=rep,
        seed=seed,
        note=note,
        model=model,
        engine=engine,
        success=bool(data.get("both_passed", False)),
        merged_clean=(status == "clean"),
        textual_conflict=(status in ("conflict", "conflicts")),
        tests_a_pass=bool(f1.get("passed", False)),
        tests_b_pass=bool(f2.get("passed", False)),
        individual_a_complete=individual_a_complete,
        individual_b_complete=individual_b_complete,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        wall_time_s=wall_time_s,
        timestamp=timestamp,
        error=data.get("error"),
        extra={
            "merge_strategy": merge.get("strategy"),
            "apply_status": data.get("apply_status"),
            "feature_ids": [f1.get("feature_id"), f2.get("feature_id")],
            "task_id": data.get("task_id"),
            "setting": data.get("setting"),
        },
    )
