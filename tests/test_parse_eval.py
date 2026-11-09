"""P0.3 + P0.4: evaluator outcome fixtures, model-free.

Each fixture is an eval.json in the exact shape cooperbench 0.0.29's test_merged
emits (with our patch-V2 naive_conflict field where noted)."""
import json

import pytest

from cg.parse_eval import classify, eval_json_to_trial


def ev(apply=("applied", "applied"), status="clean", strategy="naive", p1=True, p2=True,
       error=None, naive_conflict=None, both_passed=None):
    merge = {"status": status, "strategy": strategy, "diff": ""}
    if naive_conflict is not None:
        merge["naive_conflict"] = naive_conflict
    return {"apply_status": {"agent1": apply[0], "agent2": apply[1]}, "merge": merge,
            "feature1": {"feature_id": 1, "passed": p1, "exit_code": 0 if p1 else 1,
                         "tests_passed": 5, "tests_failed": 0 if p1 else 2, "test_output": "..."},
            "feature2": {"feature_id": 2, "passed": p2, "exit_code": 0 if p2 else 1,
                         "tests_passed": 3, "tests_failed": 0 if p2 else 1, "test_output": "..."},
            "both_passed": (p1 and p2) if both_passed is None else both_passed, "error": error}


def test_clean_correct_integration():
    c = classify(ev(naive_conflict=False))
    assert c["status"] == "ok" and c["success"] is True
    assert c["merged_clean"] is True and c["textual_conflict"] is False


def test_clean_but_incorrect_integration():
    c = classify(ev(p2=False, naive_conflict=False))
    assert c["success"] is False and c["merged_clean"] is True
    assert c["tests_f1"] is True and c["tests_f2"] is False


def test_textual_conflict_raw():
    # naive conflicted, union disabled -> status conflicts, merged-tree tests not run
    c = classify(ev(status="conflicts", p1=False, p2=False, naive_conflict=True))
    assert c["success"] is False and c["textual_conflict"] is True
    assert c["merged_clean"] is False and c["tests_f1"] is None


def test_union_only_resolution_counts_only_in_union_mode():
    d = ev(status="clean", strategy="union", naive_conflict=True)
    u = classify(d, merge_mode="union")
    assert u["success"] is True and u["textual_conflict"] is True   # raw conflict retained
    r = classify(d, merge_mode="raw")                                # union ran in a raw trial
    assert r["status"] == "infra_error" and "merge_mode_mismatch" in r["error"]


def test_union_inferred_conflict_without_v2_field():
    c = classify(ev(status="clean", strategy="union"), merge_mode="union")
    assert c["textual_conflict"] is True


def test_invalid_patch():
    c = classify(ev(apply=("failed", "applied"), status="missing_input", p1=False, p2=False))
    assert c["success"] is False and c["status"] == "ok"
    assert c["both_applied"] is False and c["merged_clean"] is None and c["textual_conflict"] is None


def test_missing_patch_is_not_success_even_if_upstream_passes():
    # one empty side merges "clean" and the other's patch can pass both suites upstream
    c = classify(ev(apply=("applied", "skipped"), status="clean", both_passed=True))
    assert c["success"] is False and c["both_applied"] is False


def test_evaluator_failure_is_infra_not_outcome():
    c = classify({"apply_status": {"agent1": "unknown", "agent2": "unknown"},
                  "merge": {"status": "error", "strategy": None}, "feature1": {}, "feature2": {},
                  "both_passed": False, "error": "apptainer instance start failed"})
    assert c["status"] == "infra_error" and c["success"] is None


def test_solo_agent1_fallback_is_not_integration_success():
    d = ev(status="conflicts", strategy="solo-agent1", both_passed=True)
    assert classify(d)["success"] is False
    assert classify(d)["textual_conflict"] is True


def test_identical_patches_are_clean():
    c = classify(ev(status="identical", strategy="skip-merge-identical"))
    assert c["success"] is True and c["textual_conflict"] is False


def test_unknown_merge_mode_rejected():
    with pytest.raises(ValueError):
        classify(ev(), merge_mode="llm")


def test_trial_maps_roles_and_reads_usage(tmp_path):
    d = tmp_path / "f1_f2"
    d.mkdir()
    (d / "eval.json").write_text(json.dumps(ev(p1=True, p2=False, naive_conflict=False)))
    (d / "result.json").write_text(json.dumps({"agents": {
        "agent1": {"feature_id": 2, "steps": 10, "input_tokens": 100, "output_tokens": 20},
        "agent2": {"feature_id": 1, "steps": 5, "input_tokens": 50, "output_tokens": 10}}}))
    (d / "agent1.patch").write_text("x" * 7)
    # pair's A is feature 2 (non-sorted order): A's tests = feature2 result
    t = eval_json_to_trial(d / "eval.json", condition="note", rep=0, seed=0,
                           pair_id="demo_task/task7/f2-f1", feat_a=2, feat_b=1)
    assert t.tests_a_pass is False and t.tests_b_pass is True
    assert t.prompt_tokens == 150 and t.completion_tokens == 30
    assert t.extra["upstream_both_passed"] is False and t.extra["patch_bytes"]["1"] == 7
    assert t.individual_a_complete is None          # not measured here -> unknown


def test_unreported_usage_is_unknown_not_zero(tmp_path):
    d = tmp_path / "x"
    d.mkdir()
    (d / "eval.json").write_text(json.dumps(ev()))
    (d / "result.json").write_text(json.dumps({"agents": {
        "a": {"steps": 9, "input_tokens": 0, "output_tokens": 0}}}))
    t = eval_json_to_trial(d / "eval.json", condition="no_note", rep=0, seed=0, pair_id="p/task1/f1-f2")
    assert t.prompt_tokens is None and t.extra["usage"]["usage_unreported"]


def test_oom_killed_test_run_is_infra_not_failure():
    d = ev(p2=False, naive_conflict=False)
    d["feature2"]["test_output"] = "error: could not compile `typst` (lib) ... (signal: 9, SIGKILL: kill)"
    c = classify(d)
    assert c["status"] == "infra_error" and "eval_oom" in c["error"] and c["success"] is None


def test_word_killed_in_normal_test_name_does_not_trigger_falsely():
    d = ev(p1=True, p2=False, naive_conflict=False)
    d["feature2"]["test_output"] = "FAILED tests/test_x.py::test_process_not_killed_early - assert 1 == 2"
    assert classify(d)["status"] == "ok"


def test_blocked_key_is_infra_not_coding_failure(tmp_path):
    d = tmp_path / "x"; d.mkdir()
    (d / "eval.json").write_text(json.dumps(ev(apply=("skipped", "skipped"), status="clean")))
    (d / "result.json").write_text(json.dumps({"agents": {
        "agent1": {"status": "Error", "steps": 0, "error": "litellm.AuthenticationError: Key is blocked"},
        "agent2": {"status": "Submitted", "steps": 5}}}))
    t = eval_json_to_trial(d / "eval.json", condition="note", rep=0, seed=0, pair_id="p/task1/f1-f2")
    assert t.status == "infra_error" and "provider_error" in t.error and t.success is None
