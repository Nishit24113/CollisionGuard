"""Immutable pair selection for an experiment.

The first run of an experiment writes <exp_dir>/manifest.json: the ordered pair list
plus a sha256 for every dataset file those pairs read. Every later run (resume,
another array shard) loads that manifest instead of re-selecting. It refuses to run
if any fingerprinted file has changed since. Shard slicing (--offset/--limit) is
applied to the frozen list, so all shards agree on what pair i is.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path

from .dataset_view import fingerprint_task_files
from .pairs import PairRef, enumerate_all, from_subset


def select_pairs(dataset_root: Path, subset: str, repos: list[str] | None = None,
                 pairs: list[str] | None = None) -> list[PairRef]:
    refs = enumerate_all(dataset_root) if subset == "all" else from_subset(dataset_root, subset)
    if repos:
        refs = [r for r in refs if r.repo in set(repos)]
    if pairs:                                          # explicit pair_ids, in given order
        by_id = {r.pair_id: r for r in refs}
        missing = [p for p in pairs if p not in by_id]
        if missing:
            raise SystemExit(f"!! pairs not in subset {subset}: {missing}")
        refs = [by_id[p] for p in pairs]
    return refs


def _write_atomic(p: Path, data: dict) -> None:
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, p)


def load_or_create(exp_dir: Path, dataset_root: Path, *, subset: str,
                   repos: list[str] | None, pairs: list[str] | None) -> list[PairRef]:
    exp_dir.mkdir(parents=True, exist_ok=True)
    mp = exp_dir / "manifest.json"
    if mp.exists():
        m = json.loads(mp.read_text(encoding="utf-8"))
        refs = [PairRef(p["repo"], p["task_id"], p["feat_a"], p["feat_b"]) for p in m["pairs"]]
        changed = []
        for ref, p in zip(refs, m["pairs"]):
            now = fingerprint_task_files(dataset_root, ref)
            if now != p["files"]:
                changed.append(ref.pair_id)
        if changed:
            raise SystemExit(f"!! dataset files changed since the manifest was frozen: "
                             f"{changed[:5]}{'...' if len(changed) > 5 else ''}")
        req = {"subset": subset, "repos": repos or None, "pairs": pairs or None}
        if req != m["selection"]:
            print(f"   note: manifest selection {m['selection']} differs from this "
                  f"invocation's {req}; using the FROZEN manifest")
        return refs
    refs = select_pairs(dataset_root, subset, repos, pairs)
    if not refs:
        raise SystemExit("!! selection matched no pairs")
    _write_atomic(mp, {
        "created_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "selection": {"subset": subset, "repos": repos or None, "pairs": pairs or None},
        "pairs": [{"pair_id": r.pair_id, "repo": r.repo, "task_id": r.task_id,
                   "feat_a": r.feat_a, "feat_b": r.feat_b,
                   "files": fingerprint_task_files(dataset_root, r)} for r in refs],
    })
    print(f"   froze manifest: {len(refs)} pairs -> {mp}")
    return refs


def main() -> None:
    """List the pairs a selection would freeze (to choose pilot pairs):
        python -m cg.manifest --subset flash --repos pallets_jinja_task pallets_click_task
    """
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=os.path.expandvars("/scratch/$USER/collisionguard/dataset"))
    ap.add_argument("--subset", default="flash")
    ap.add_argument("--repos", nargs="*", default=None)
    a = ap.parse_args()
    for i, r in enumerate(select_pairs(Path(a.dataset), a.subset, a.repos)):
        print(f"{i:4d}  {r.pair_id}")


if __name__ == "__main__":
    main()
