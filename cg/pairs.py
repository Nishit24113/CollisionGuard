"""Enumerate CooperBench pairs.

A pair = two features of the same task. Prefer the committed `subsets/*.json`
(predefined, seed-42 sampled); otherwise enumerate C(N,2) from the dataset dirs.
"""
from __future__ import annotations

import itertools
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PairRef:
    repo: str          # e.g. "pallets_jinja_task"
    task_id: int       # e.g. 1621
    feat_a: int        # feature index (1-based, as in feature{N}/)
    feat_b: int

    @property
    def pair_id(self) -> str:
        return f"{self.repo}/task{self.task_id}/f{self.feat_a}-f{self.feat_b}"

    def feature_dir(self, dataset_root: Path, feat: int) -> Path:
        return dataset_root / self.repo / f"task{self.task_id}" / f"feature{feat}"


def from_subset(dataset_root: str | Path, subset: str = "lite") -> list[PairRef]:
    """Read subsets/<subset>.json → list of PairRef.

    Subset entry shape (per brief): {"repo","task_id","pairs":[[i,j],...]}.
    """
    root = Path(dataset_root)
    sub = root / "subsets" / f"{subset}.json"
    entries = json.loads(sub.read_text(encoding="utf-8"))
    if isinstance(entries, dict):           # tolerate {"tasks":[...]} wrapping
        entries = entries.get("tasks") or entries.get("data") or []
    out: list[PairRef] = []
    for e in entries:
        for i, j in e["pairs"]:
            out.append(PairRef(e["repo"], int(e["task_id"]), int(i), int(j)))
    return out


def enumerate_all(dataset_root: str | Path) -> list[PairRef]:
    """Fallback: C(N,2) over every task dir's feature{N} folders."""
    root = Path(dataset_root)
    out: list[PairRef] = []
    for repo_dir in sorted(root.glob("*_task")):
        for task_dir in sorted(repo_dir.glob("task*")):
            feats = sorted(int(p.name.removeprefix("feature"))
                           for p in task_dir.glob("feature*") if p.name[7:].isdigit())
            tid = int(task_dir.name.removeprefix("task"))
            for i, j in itertools.combinations(feats, 2):
                out.append(PairRef(repo_dir.name, tid, i, j))
    return out


def load_feature_md(dataset_root: str | Path, ref: PairRef, feat: int) -> str:
    md = ref.feature_dir(Path(dataset_root), feat) / "feature.md"
    return md.read_text(encoding="utf-8") if md.exists() else ""
