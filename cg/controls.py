"""Evaluator-only controls on the REAL Apptainer task images (Priority 0 gate). No model.

    python -m cg.controls --subset flash --out runs/controls/flash
    python -m cg.controls --subset flash --repos pallets_jinja_task --out runs/controls/jinja

Per FEATURE (every feature used by the selected pairs):
  base       untouched base + that feature's hidden tests      expect: NOT passed
  gold_self  feature.patch + its own hidden tests             expect: passed
Per TASK (if the dataset ships one):
  combined   <task>/combined.patch vs EACH feature's tests     expect: passed
Per TASK, merge mechanics through upstream test_merged (first selected pair):
  one_empty      patch1=gold A, patch2=""        expect apply agent2=skipped
  identical      patch1=patch2=gold A            expect merge.status=identical
  invalid_patch  patch1=garbage, patch2=gold B   expect apply agent1=failed, status=missing_input
  gold_pair      gold A + gold B                 INFORMATIONAL only (gold patches may
                                                 overlap by design; no expectation)
  large_patch    gold A + a >200 KiB extra file  expect passed (exercises the argv fix)

Writes <out>/controls.jsonl (one row per control), <out>/outputs/*.txt (FULL
evaluator output), and <out>/summary.json. Exit 1 if any expectation is violated.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from . import backend
from .manifest import select_pairs
from .provenance import check_cooperbench, environment_record
from .schema import append_jsonl

GARBAGE_PATCH = "diff --git a/cg_nonexistent.py b/cg_nonexistent.py\n--- a/cg_nonexistent.py\n" \
                "+++ b/cg_nonexistent.py\n@@ -1,3 +1,3 @@\n-this line does not exist\n+nor this\n"


def large_file_patch(kib: int = 220) -> str:
    lines = [f"+cg large control line {i:06d} " + "x" * 40 for i in range(kib * 1024 // 64)]
    return ("diff --git a/cg_large_control.txt b/cg_large_control.txt\nnew file mode 100644\n"
            "--- /dev/null\n+++ b/cg_large_control.txt\n"
            f"@@ -0,0 +1,{len(lines)} @@\n" + "\n".join(lines) + "\n")


def run_feature_tests(repo: str, task_id: int, feature_id: int, patch: str | None,
                      dataset_dir: Path, timeout: int) -> dict:
    """Like upstream run_patch_test, but an EMPTY patch means 'test the untouched
    base' (upstream refuses empty patches) and the full output is returned."""
    from cooperbench.eval.backends import get_backend
    from cooperbench.eval.sandbox import _filter_test_files, _parse_results, _write_patch
    from cooperbench.utils import get_image_name
    tests = (dataset_dir / repo / f"task{task_id}" / f"feature{feature_id}" / "tests.patch").read_text()
    content = _filter_test_files(patch) if patch else ""
    sb = get_backend("docker").create_sandbox(get_image_name(repo, task_id), timeout)
    try:
        _write_patch(sb, "tests.patch", tests)
        if content:
            _write_patch(sb, "agent.patch", content)
            r = sb.exec("bash", "/usr/local/bin/runner.sh", "tests.patch", "agent.patch")
        else:
            r = sb.exec("bash", "/usr/local/bin/runner.sh", "tests.patch")
        out = r.stdout_read() + r.stderr_read()
        parsed = _parse_results(out)
        return {"passed": r.returncode == 0 and parsed["passed"] > 0, "exit_code": r.returncode,
                "tests_passed": parsed["passed"], "tests_failed": parsed["failed"],
                "patch_bytes": len(content.encode()), "output": out, "error": None}
    except Exception as e:
        return {"passed": None, "exit_code": None, "output": "", "error": f"{type(e).__name__}: {e}"}
    finally:
        sb.terminate()


def _record(out_dir: Path, name: str, row: dict) -> dict:
    output = row.pop("output", "") or ""
    p = out_dir / "outputs" / f"{name}.txt"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(output, encoding="utf-8")
    row["output_file"] = str(p)
    row["output_tail"] = output[-1500:]
    append_jsonl(out_dir / "controls.jsonl", row)
    flag = {True: "ok  ", False: "FAIL", None: "info"}[row.get("verdict")]
    print(f"  [{flag}] {name}: {row.get('observed')}  (expected {row.get('expected')})")
    return row


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default=None, help="dataset root (default: $CG_ROOT/dataset)")
    ap.add_argument("--subset", default="flash")
    ap.add_argument("--repos", nargs="*", default=None)
    ap.add_argument("--pairs", nargs="*", default=None, help="only the features of these pair_ids")
    ap.add_argument("--from-config", default=None, help="use experiment.pairs from this profile")
    ap.add_argument("--limit-tasks", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--skip-merge-mechanics", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    import os
    check_cooperbench(strict=True)
    backend.install()
    ds = Path(a.dataset or os.path.expandvars("/scratch/$USER/collisionguard/dataset"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "environment.json").write_text(json.dumps(environment_record(), indent=2))

    pairs = a.pairs
    if a.from_config and not pairs:
        from .run_experiment import load_config
        pairs = load_config(a.from_config)["experiment"].get("pairs")
    refs = select_pairs(ds, a.subset, a.repos, pairs)
    tasks: dict[tuple[str, int], dict] = {}
    for r in refs:
        t = tasks.setdefault((r.repo, r.task_id), {"features": set(), "first_pair": r})
        t["features"].update((r.feat_a, r.feat_b))
    keys = sorted(tasks)[: a.limit_tasks or None]
    print(f"controls: {len(keys)} tasks, {sum(len(tasks[k]['features']) for k in keys)} features")

    rows = []
    for repo, tid in keys:
        tdir = ds / repo / f"task{tid}"
        feats = sorted(tasks[(repo, tid)]["features"])
        print(f"== {repo}/task{tid} features {feats}")
        for f in feats:
            gold = (tdir / f"feature{f}" / "feature.patch").read_text()
            for ctl, patch, expect in (("base", None, False), ("gold_self", gold, True)):
                t0 = time.time()
                r = run_feature_tests(repo, tid, f, patch, ds, a.timeout)
                verdict = None if r["passed"] is None else (r["passed"] == expect)
                rows.append(_record(out, f"{repo}_t{tid}_f{f}_{ctl}", {
                    "repo": repo, "task_id": tid, "feature": f, "control": ctl,
                    "expected": "passed" if expect else "not passed",
                    "observed": ("error: " + r["error"]) if r["error"] else
                                ("passed" if r["passed"] else "not passed"),
                    "verdict": False if r["error"] else verdict,
                    "seconds": round(time.time() - t0, 1), **r}))
        comb = tdir / "combined.patch"
        if comb.exists():
            cp = comb.read_text()
            for f in feats:
                r = run_feature_tests(repo, tid, f, cp, ds, a.timeout)
                rows.append(_record(out, f"{repo}_t{tid}_f{f}_combined", {
                    "repo": repo, "task_id": tid, "feature": f, "control": "combined",
                    "expected": "passed", "observed": "error: " + r["error"] if r["error"] else
                    ("passed" if r["passed"] else "not passed"),
                    "verdict": (r["passed"] is True), **r}))
        else:
            rows.append(_record(out, f"{repo}_t{tid}_combined", {
                "repo": repo, "task_id": tid, "control": "combined", "expected": "n/a",
                "observed": "no combined.patch in dataset", "verdict": None}))
        if a.skip_merge_mechanics:
            continue
        pr = tasks[(repo, tid)]["first_pair"]
        lo, hi = sorted((pr.feat_a, pr.feat_b))
        ga = (tdir / f"feature{lo}" / "feature.patch").read_text()
        gb = (tdir / f"feature{hi}" / "feature.patch").read_text()
        from cooperbench.eval.sandbox import test_merged
        mech = (
            ("one_empty", ga, "", lambda d: (d.get("apply_status") or {}).get("agent2") == "skipped",
             "apply agent2=skipped"),
            ("identical", ga, ga, lambda d: (d.get("merge") or {}).get("status") == "identical",
             "merge.status=identical"),
            ("invalid_patch", GARBAGE_PATCH, gb,
             lambda d: (d.get("apply_status") or {}).get("agent1") == "failed"
             and (d.get("merge") or {}).get("status") == "missing_input",
             "agent1=failed, status=missing_input"),
            ("gold_pair", ga, gb, None, "informational"),
        )
        for name, p1, p2, check, expect in mech:
            t0 = time.time()
            d = test_merged(repo, tid, lo, hi, patch1=p1 or None, patch2=p2 or None,
                            timeout=a.timeout, backend="docker", dataset_dir=ds)
            obs = {"apply": d.get("apply_status"), "merge_status": (d.get("merge") or {}).get("status"),
                   "strategy": (d.get("merge") or {}).get("strategy"),
                   "naive_conflict": (d.get("merge") or {}).get("naive_conflict"),
                   "f1": (d.get("feature1") or {}).get("passed"),
                   "f2": (d.get("feature2") or {}).get("passed"), "error": d.get("error")}
            text = "\n\n".join(str((d.get(k) or {}).get("test_output", "")) for k in ("feature1", "feature2"))
            rows.append(_record(out, f"{repo}_t{tid}_merge_{name}", {
                "repo": repo, "task_id": tid, "features": [lo, hi], "control": f"merge_{name}",
                "expected": expect, "observed": obs,
                "verdict": (None if check is None else (not d.get("error") and check(d))),
                "seconds": round(time.time() - t0, 1), "raw_eval": {k: v for k, v in d.items()
                                                                     if k not in ("feature1", "feature2")},
                "output": text}))
        r = run_feature_tests(repo, tid, lo, ga + large_file_patch(), ds, a.timeout)
        rows.append(_record(out, f"{repo}_t{tid}_f{lo}_large_patch", {
            "repo": repo, "task_id": tid, "feature": lo, "control": "large_patch",
            "expected": "passed", "observed": "error: " + r["error"] if r["error"] else
            ("passed" if r["passed"] else "not passed"), "verdict": r["passed"] is True, **r}))

    bad = [r for r in rows if r.get("verdict") is False]
    summary = {"tasks": len(keys), "controls": len(rows), "violations": len(bad),
               "by_control": {}, "violating": [f"{r['repo']}/t{r['task_id']}/{r.get('feature', '')}/"
                                               f"{r['control']}: {r['observed']}" for r in bad]}
    for r in rows:
        c = summary["by_control"].setdefault(r["control"], {"ok": 0, "fail": 0, "info": 0})
        c[{True: "ok", False: "fail", None: "info"}[r.get("verdict")]] += 1
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary["by_control"], indent=2))
    print(f"GATE {'PASSED' if not bad else 'FAILED'}: {len(bad)} violation(s) -> {out / 'summary.json'}")
    raise SystemExit(0 if not bad else 1)


if __name__ == "__main__":
    main()
