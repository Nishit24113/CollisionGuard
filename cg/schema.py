"""Data records for CollisionGuard agent execution + outcome checks.

A *trial* = one (pair, condition, repetition). Every trial produces exactly one
TrialResult row, appended to a JSONL file. These rows are the raw experimental
measurements the predictors (Krish) and analysis (Jash) consume downstream.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Optional


# ---- inputs -----------------------------------------------------------------

@dataclass
class PairSpec:
    """One CooperBench collaborative task pair.

    Field names mirror what we need to RUN a pair; `cooperbench.py` fills this
    from the benchmark's real on-disk format (finalized once that format is
    confirmed).
    """
    pair_id: str
    repo: str                 # repository name/id within CooperBench
    language: str             # e.g. "python", "javascript"
    base_commit: str          # commit/state both agents start from
    repo_path: str            # local path to the (clean) base repository clone
    task_a: str               # natural-language description, feature A
    task_b: str               # natural-language description, feature B
    # How to verify each feature. Command is run from the repo root; exit 0 == pass.
    test_cmd_a: str           # e.g. "python -m pytest tests/test_feature_a.py -q"
    test_cmd_b: str
    reference_patch_a: Optional[str] = None   # gold diff (for sanity/oracle only)
    reference_patch_b: Optional[str] = None
    extra: dict = field(default_factory=dict)  # any benchmark-specific metadata


@dataclass
class AgentPatch:
    """What one coding agent produced for its assigned feature."""
    agent_id: str             # "A" or "B"
    diff: str                 # unified diff against base_commit ("" if none)
    files_changed: list[str] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    wall_time_s: float = 0.0
    error: Optional[str] = None     # non-None if generation/apply failed


# ---- outputs ----------------------------------------------------------------

TRIAL_STATUS_OK = "ok"                    # evaluator produced a usable outcome
TRIAL_STATUS_INFRA = "infra_error"        # no usable outcome (timeout / no eval.json / eval error)


@dataclass
class TrialResult:
    """One (pair, condition, rep) outcome. Appended as one JSONL line.

    Convention: ``None`` means NOT MEASURED. Never read a None as 0/False. (Legacy
    flash_v3 rows predate this and carry 0/False defaults for unmeasured fields.)
    """
    pair_id: str
    repo: str
    condition: str            # "no_note" | "note"
    rep: int
    seed: int
    note: Optional[str] = None       # the coordination note used (note condition)
    model: str = ""                  # served model id, e.g. Qwen/Qwen2.5-Coder-32B-Instruct
    engine: str = ""                 # inference engine: vllm_cuda | vllm_gaudi | api

    # --- identity / provenance (resume + aggregate key on these) ---
    experiment_id: str = ""          # human name from config (experiment.id)
    config_hash: str = ""            # hash of everything that defines the intervention + eval
    attempt: int = 0                 # which attempt produced this row (0-based)
    status: str = TRIAL_STATUS_OK    # ok | infra_error
    merge_mode: str = ""             # raw | union  (evaluation variant)

    # --- primary outcome ---
    # success = both patches applied AND clean merge under merge_mode AND both
    # hidden suites pass on the merged tree AND no evaluator error.
    # (Under merge_mode=raw that means a clean NAIVE merge — see parse_eval.)
    success: Optional[bool] = None
    merged_clean: Optional[bool] = None       # clean under merge_mode
    textual_conflict: Optional[bool] = None   # the RAW (naive) merge conflicted

    # --- component outcomes (recorded separately per the proposal) ---
    tests_a_pass: Optional[bool] = None       # on the merged tree
    tests_b_pass: Optional[bool] = None
    individual_a_complete: Optional[bool] = None   # A's own patch passes A's suite alone (cg.standalone)
    individual_b_complete: Optional[bool] = None

    # --- cost ---
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    wall_time_s: float = 0.0

    timestamp: str = ""              # stamped by the runner (ISO 8601)
    error: Optional[str] = None
    extra: dict = field(default_factory=dict)


def append_jsonl(path: str | Path, row: "TrialResult | dict") -> None:
    """Append one row. A single write() of one line + flush + fsync, so a kill
    mid-run leaves at most a truncated LAST line (read_jsonl skips it)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = row if isinstance(row, dict) else asdict(row)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def read_jsonl(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:      # truncated last line from a killed job
                continue
    return rows
