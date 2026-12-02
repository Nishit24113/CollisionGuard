"""Per-trial, read-only dataset views.

THE BUG THIS FIXES
  The old orchestrator wrote the note into the SHARED dataset's feature.md for the
  duration of a trial, then restored it. Array shards share one dataset, and flash
  pairs share features, so a concurrent no_note trial could read another shard's
  note-augmented feature.md (contaminated control), and two overlapping restores
  could leave a note permanently in the dataset.

WHAT WE DO INSTEAD
  Every trial gets its own tree, <view_root>/<repo>/task<id>/, where everything is a
  symlink into the pristine dataset EXCEPT the two trial features' feature.md files.
  Those are real files written for this trial: the original text (no_note) or the
  note-augmented text (note). cooperbench is pointed at the view with
  --dataset-dir. It reads feature.md for the agent prompt, and tests.patch /
  feature.patch for eval, all through the view. The source dataset is never written.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import Optional

from .pairs import PairRef


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_view(source_root: Path, view_root: Path, ref: PairRef,
               feature_md: dict[int, str]) -> Path:
    """Create the view for one trial and return its dataset root (pass this as
    --dataset-dir). `feature_md` maps feature id -> text to place in that feature's
    feature.md. Features not in the map are linked unchanged."""
    source_root = Path(source_root).resolve()
    view_root = Path(view_root)
    if view_root.exists():
        shutil.rmtree(view_root)
    src_task = source_root / ref.repo / f"task{ref.task_id}"
    if not src_task.is_dir():
        raise FileNotFoundError(f"task dir not found: {src_task}")
    dst_task = view_root / ref.repo / f"task{ref.task_id}"
    dst_task.mkdir(parents=True)
    for entry in sorted(src_task.iterdir()):
        dst = dst_task / entry.name
        fid = _feature_id(entry.name) if entry.is_dir() else None
        if fid is not None and fid in feature_md:
            dst.mkdir()
            for f in sorted(entry.iterdir()):
                if f.name == "feature.md":
                    (dst / "feature.md").write_text(feature_md[fid], encoding="utf-8")
                else:
                    os.symlink(f, dst / f.name)
        else:
            os.symlink(entry, dst)
    return view_root


def _feature_id(name: str) -> Optional[int]:
    if name.startswith("feature") and name[7:].isdigit():
        return int(name[7:])
    return None


def verify_view(view_root: Path, ref: PairRef, expected: dict[int, str]) -> list[str]:
    """Check the view really contains the expected feature.md texts (used right
    before launching a trial, and by the isolation test). Returns problems."""
    problems = []
    for fid, text in expected.items():
        p = Path(view_root) / ref.repo / f"task{ref.task_id}" / f"feature{fid}" / "feature.md"
        if p.is_symlink():
            problems.append(f"feature{fid}/feature.md is a symlink (expected a real file)")
        elif not p.exists():
            problems.append(f"feature{fid}/feature.md missing")
        elif p.read_text(encoding="utf-8") != text:
            problems.append(f"feature{fid}/feature.md content differs from expected")
    return problems


def fingerprint_task_files(source_root: Path, ref: PairRef) -> dict[str, str]:
    """sha256 of the files a pair's trial and eval read (for the manifest)."""
    out = {}
    for fid in (ref.feat_a, ref.feat_b):
        d = Path(source_root) / ref.repo / f"task{ref.task_id}" / f"feature{fid}"
        for name in ("feature.md", "tests.patch", "feature.patch"):
            p = d / name
            out[f"feature{fid}/{name}"] = _sha(p) if p.exists() else "MISSING"
    return out
