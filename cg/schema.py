"""Data records for CollisionGuard agent execution + outcome checks.

A *trial* = one (pair, condition, repetition). Every trial produces exactly one
TrialResult row, appended to a JSONL file. These rows are the raw experimental
measurements the predictors (Krish) and analysis (Jash) consume downstream.
"""
from __future__ import annotations

import json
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

@dataclass
class TrialResult:
    """One (pair, condition, rep) outcome. Appended as one JSONL line."""
    pair_id: str
    repo: str
    condition: str            # "no_note" | "note"
    rep: int
    seed: int
    note: Optional[str] = None       # the coordination note used (note condition)
    model: str = ""                  # served model id, e.g. Qwen/Qwen2.5-Coder-32B-Instruct
    engine: str = ""                 # inference engine: vllm_cuda | vllm_gaudi

    # --- primary outcome (the label S the proposal defines) ---
    success: bool = False            # merged cleanly AND both test suites pass
    merged_clean: bool = False       # patches combined under the fixed Git procedure
    textual_conflict: bool = False   # raw git merge reported a conflict

    # --- component outcomes (recorded separately per the proposal) ---
    tests_a_pass: bool = False
    tests_b_pass: bool = False
    individual_a_complete: bool = False   # A's feature passes in A's own worktree
    individual_b_complete: bool = False

    # --- cost (for the token/time columns in Evaluation) ---
    prompt_tokens: int = 0
    completion_tokens: int = 0
    wall_time_s: float = 0.0

    timestamp: str = ""              # stamped by the runner (ISO 8601)
    error: Optional[str] = None
    extra: dict = field(default_factory=dict)


def append_jsonl(path: str | Path, row: TrialResult) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(row), ensure_ascii=False) + "\n")


def read_jsonl(path: str | Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]
