"""P1 exit criterion: resume separates configurations, preserves attempts, and does not
silently accept infrastructure failures."""
import sys
from pathlib import Path

import pytest
import yaml

import cg.run_experiment as rx
from cg.schema import TrialResult, read_jsonl

REPO = Path(__file__).resolve().parent.parent


def write_cfg(tmp, dataset_parent, **over):
    cfg = {"base": str(REPO / "config" / "default.yaml"),
           "model": {"name": over.get("model", "m1"), "agent_config": None},
           "experiment": {"id": "t", "conditions": ["no_note"], "reps": 2, "max_attempts": 3},
           "paths": {"cooperbench_root": str(dataset_parent), "runs_root": str(tmp / "exps"),
                     "notes_dir": str(tmp / "notes")}}
    p = tmp / f"cfg_{over.get('model', 'm1')}.yaml"
    p.write_text(yaml.safe_dump(cfg))
    return p


@pytest.fixture
def harness(monkeypatch, dataset):
    monkeypatch.setattr(rx, "check_cooperbench", lambda strict=True: {"ok": True})
    script = {}

    def fake_run_trial(ref, cond, rep, attempt, note, cfg, ctx, dataset_root, exp_dir, dry):
        outcome = script.get((ref.pair_id, rep), ["ok"])
        st = outcome[min(attempt, len(outcome) - 1)]
        return TrialResult(pair_id=ref.pair_id, repo=ref.repo, condition=cond, rep=rep, seed=0,
                           config_hash=ctx["config_hash"], attempt=attempt,
                           status="ok" if st == "ok" else "infra_error",
                           success=(st == "ok") or None, error=None if st == "ok" else st)
    monkeypatch.setattr(rx, "run_trial", fake_run_trial)
    return script


def run(cfg, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["x", "--config", str(cfg)])
    rx.main()


def exp_dirs(tmp):
    return sorted((tmp / "exps").iterdir())


def test_retry_then_ok_preserves_attempts(tmp_path, dataset, harness, monkeypatch):
    harness[("demo_task/task7/f1-f2", 0)] = ["no_eval_json", "trial_timeout", "ok"]
    cfg = write_cfg(tmp_path, dataset.parent)
    run(cfg, monkeypatch)
    (d,) = exp_dirs(tmp_path)
    att = read_jsonl(d / "attempts_shard0.jsonl")
    fin = read_jsonl(d / "trials_shard0.jsonl")
    p0 = [a for a in att if a["pair_id"] == "demo_task/task7/f1-f2" and a["rep"] == 0]
    assert [a["status"] for a in p0] == ["infra_error", "infra_error", "ok"]
    assert len(fin) == 4 and all(r["status"] == "ok" for r in fin)   # 2 pairs x 2 reps
    run(cfg, monkeypatch)                                              # resume: nothing to do
    assert len(read_jsonl(d / "attempts_shard0.jsonl")) == len(att)


def test_exhausted_infra_is_final_and_flagged(tmp_path, dataset, harness, monkeypatch):
    harness[("demo_task/task7/f1-f3", 1)] = ["no_eval_json"]
    cfg = write_cfg(tmp_path, dataset.parent)
    run(cfg, monkeypatch)
    (d,) = exp_dirs(tmp_path)
    fin = read_jsonl(d / "trials_shard0.jsonl")
    bad = [r for r in fin if r["status"] != "ok"]
    assert len(bad) == 1 and bad[0]["attempt"] == 2 and bad[0]["success"] is None


def test_interrupted_run_resumes_unfinished_attempts(tmp_path, dataset, harness, monkeypatch):
    cfg = write_cfg(tmp_path, dataset.parent)
    harness[("demo_task/task7/f1-f2", 0)] = ["no_eval_json"]
    monkeypatch.setitem(rx.__dict__, "_boom", True)
    calls = {"n": 0}
    real = rx.run_trial

    def interrupt(*a, **k):                      # die after the first attempt
        calls["n"] += 1
        if calls["n"] == 2:
            raise KeyboardInterrupt
        return real(*a, **k)
    monkeypatch.setattr(rx, "run_trial", interrupt)
    with pytest.raises(KeyboardInterrupt):
        run(cfg, monkeypatch)
    monkeypatch.setattr(rx, "run_trial", real)
    harness[("demo_task/task7/f1-f2", 0)] = ["no_eval_json", "ok"]
    run(cfg, monkeypatch)
    (d,) = exp_dirs(tmp_path)
    p0 = [a for a in read_jsonl(d / "attempts_shard0.jsonl")
          if a["pair_id"] == "demo_task/task7/f1-f2" and a["rep"] == 0]
    assert [a["attempt"] for a in p0] == [0, 1] and p0[-1]["status"] == "ok"


def test_different_config_gets_separate_experiment(tmp_path, dataset, harness, monkeypatch):
    run(write_cfg(tmp_path, dataset.parent, model="m1"), monkeypatch)
    run(write_cfg(tmp_path, dataset.parent, model="m2"), monkeypatch)
    dirs = exp_dirs(tmp_path)
    assert len(dirs) == 2 and dirs[0].name.split("__")[1] != dirs[1].name.split("__")[1]
    for d in dirs:
        assert len(read_jsonl(d / "trials_shard0.jsonl")) == 4


def test_manifest_frozen_across_invocations(tmp_path, dataset, harness, monkeypatch):
    cfg = write_cfg(tmp_path, dataset.parent)
    run(cfg, monkeypatch)
    (dataset / "demo_task/task7/feature2/tests.patch").write_text("tampered\n")
    with pytest.raises(SystemExit, match="changed since the manifest"):
        run(cfg, monkeypatch)
