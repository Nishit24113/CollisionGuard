import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cg.pairs import PairRef  # noqa: E402


def make_dataset(root: Path, repo="demo_task", task=7, feats=(1, 2, 3), pairs=((1, 2), (1, 3))):
    """A miniature dataset tree with the same layout as cooperbench's."""
    t = root / repo / f"task{task}"
    for f in feats:
        d = t / f"feature{f}"
        d.mkdir(parents=True)
        (d / "feature.md").write_text(f"# Feature {f}\nImplement thing {f}.\n")
        (d / "tests.patch").write_text(f"tests for {f}\n")
        (d / "feature.patch").write_text(f"gold for {f}\n")
    (t / "Dockerfile").write_text("FROM x\n")
    (root / "subsets").mkdir(exist_ok=True)
    (root / "subsets" / "flash.json").write_text(json.dumps(
        [{"repo": repo, "task_id": task, "pairs": [list(p) for p in pairs]}]))
    return root


@pytest.fixture
def dataset(tmp_path):
    return make_dataset(tmp_path / "dataset")


@pytest.fixture
def ref():
    return PairRef("demo_task", 7, 1, 2)
