"""P1 exit criterion: simultaneous trials show no prompt contamination."""
from concurrent.futures import ThreadPoolExecutor

from cg.conditions import augmented_feature_md
from cg.dataset_view import build_view, fingerprint_task_files, verify_view
from cg.pairs import PairRef


def test_concurrent_note_and_control_views_do_not_contaminate(dataset, tmp_path):
    before = {p: p.read_bytes() for p in dataset.rglob("*") if p.is_file()}
    note_pair = PairRef("demo_task", 7, 1, 2)
    ctrl_pair = PairRef("demo_task", 7, 1, 3)        # shares feature 1 with the note trial
    orig = {f: (dataset / "demo_task/task7" / f"feature{f}/feature.md").read_text() for f in (1, 2, 3)}

    def job(i):
        if i % 2 == 0:
            texts = {1: augmented_feature_md(orig[1], f"NOTE-{i}", "A", 1, 2),
                     2: augmented_feature_md(orig[2], f"NOTE-{i}", "B", 2, 1)}
            ref = note_pair
        else:
            texts, ref = {1: orig[1], 3: orig[3]}, ctrl_pair
        v = build_view(dataset, tmp_path / "views" / f"t{i}", ref, texts)
        return verify_view(v, ref, texts), v, ref, texts

    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(job, range(32)))
    for problems, v, ref, texts in results:
        assert problems == []
        if ref == ctrl_pair:                          # control saw NO note text
            assert "NOTE-" not in (v / "demo_task/task7/feature1/feature.md").read_text()
    after = {p: p.read_bytes() for p in dataset.rglob("*") if p.is_file()}
    assert before == after                            # source dataset untouched


def test_view_links_hidden_files_and_identity_line(dataset, tmp_path, ref):
    texts = {1: augmented_feature_md("orig1", "the note", "A", 1, 2),
             2: augmented_feature_md("orig2", "the note", "B", 2, 1)}
    v = build_view(dataset, tmp_path / "v", ref, texts)
    f1 = v / "demo_task/task7/feature1"
    assert (f1 / "tests.patch").is_symlink() and (f1 / "tests.patch").read_text() == "tests for 1\n"
    assert (v / "demo_task/task7/feature3").is_symlink()
    assert "You are **Agent A** (feature 1)" in (f1 / "feature.md").read_text()
    assert "You are **Agent B** (feature 2)" in (v / "demo_task/task7/feature2/feature.md").read_text()


def test_fingerprint_detects_change(dataset, ref):
    a = fingerprint_task_files(dataset, ref)
    (dataset / "demo_task/task7/feature2/tests.patch").write_text("changed\n")
    assert fingerprint_task_files(dataset, ref) != a
