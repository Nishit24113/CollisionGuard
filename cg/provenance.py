"""Pinned-upstream checks and experiment identity.

    python -m cg.provenance --check              # exit 1 if cooperbench != pins
    python -m cg.provenance --record out.json    # write environment provenance

Experiment identity: `config_identity(cfg)` hashes every setting that changes the
INTERVENTION or the EVALUATION (worker model + sampling + step limit + agent config,
note prompt version + template, merge mode, pinned package hashes). Trial keys,
run names, and artifact paths all include that hash, so runs of different
configurations can never resume into or aggregate with each other by accident.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
PINS = REPO / "config" / "pins.yaml"


def sha256_file(p: str | Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_pins() -> dict:
    return yaml.safe_load(PINS.read_text(encoding="utf-8"))


def cooperbench_dir() -> Path:
    import cooperbench
    return Path(cooperbench.__file__).resolve().parent


def check_cooperbench(strict: bool = True) -> dict:
    """Compare the installed cooperbench against config/pins.yaml.

    Returns {"ok": bool, "problems": [...], "version": ..., "files": {...}}.
    strict=True raises SystemExit on mismatch unless CG_ALLOW_UNPINNED=1.
    """
    pins = load_pins()["cooperbench"]
    out: dict = {"ok": True, "problems": [], "files": {}}
    try:
        import cooperbench
        out["version"] = getattr(cooperbench, "__version__", None)
        if out["version"] is None:
            from cooperbench import __about__
            out["version"] = __about__.__version__
        root = cooperbench_dir()
    except Exception as e:                     # not installed
        out.update(ok=False, problems=[f"cooperbench not importable: {e!r}"])
        root = None
    if root is not None:
        if out["version"] != pins["version"]:
            out["problems"].append(f"version {out['version']} != pinned {pins['version']}")
        for rel, want in pins["files"].items():
            p = root / rel
            got = sha256_file(p) if p.exists() else None
            out["files"][rel] = got
            if got != want["patched_sha256"]:
                hint = ("pristine (run scripts/patch_cooperbench.sh)"
                        if got and got == want.get("pristine_sha256") else "unexpected content")
                out["problems"].append(f"{rel}: sha256 {str(got)[:12]} != pinned patched "
                                       f"{want['patched_sha256'][:12]} ({hint})")
    out["ok"] = not out["problems"]
    out["allow_unpinned"] = os.environ.get("CG_ALLOW_UNPINNED") == "1"
    if strict and not out["ok"] and not out["allow_unpinned"]:
        msg = "\n  ".join(out["problems"])
        raise SystemExit(f"!! cooperbench does not match config/pins.yaml:\n  {msg}\n"
                         "Fix: pip install --force-reinstall --no-deps cooperbench==0.0.29 && "
                         "bash scripts/patch_cooperbench.sh")
    return out


def repo_commit() -> str:
    try:
        sha = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"],
                             capture_output=True, text=True).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain"],
                               capture_output=True, text=True).stdout.strip()
        return sha + ("-dirty" if dirty else "")
    except OSError:
        return "unknown"


def config_identity(cfg: dict) -> tuple[str, dict]:
    """(short hash, the canonical dict hashed). Only intervention/eval-defining keys."""
    from .conditions import AUGMENT_VERSION, note_prompt_template
    m, exp = cfg["model"], cfg["experiment"]
    agent_cfg_text = ""
    ac = m.get("agent_config")
    if ac:
        p = Path(os.path.expandvars(ac))
        if not p.exists():                     # repo-relative fallback
            p = REPO / "config" / Path(ac).name
        agent_cfg_text = p.read_text(encoding="utf-8") if p.exists() else f"MISSING:{ac}"
    pins = load_pins()["cooperbench"]
    # Transport-only keys (endpoint URL, which may be a per-job proxy port; key env;
    # timeouts; retry counts) do NOT define the intervention, so they are excluded.
    transport = {"api_base", "api_key_env", "request_timeout_s", "retries", "provider"}
    pl = {k: v for k, v in (cfg.get("planner") or {}).items() if k not in transport}
    ident = {
        "worker_model": m["name"],
        "worker_harness": m.get("harness", "mini_swe_agent_v2"),
        "worker_sampling": {"temperature": m.get("temperature"),
                            "max_tokens": m.get("max_tokens"),
                            "reasoning_effort": m.get("reasoning_effort"),
                            "seed_control": m.get("seed_control", True),
                            "extra_headers": m.get("extra_headers") or {}},
        "agent_step_limit": m.get("step_limit"),
        "agent_config_sha256": sha256_text(agent_cfg_text),
        "trial_timeout_s": exp.get("trial_timeout_s"),
        "planner": pl,
        "note_prompt_version": exp.get("note_prompt_version"),
        "note_prompt_sha256": sha256_text(note_prompt_template(exp.get("note_prompt_version"))),
        "note_augment_version": AUGMENT_VERSION,
        "note_word_cap": exp.get("note_word_cap"),
        "merge_mode": (cfg.get("merge") or {}).get("strategy"),
        "cooperbench": {"version": pins["version"], "patch_set": pins["patch_set"],
                        "files": {k: v["patched_sha256"] for k, v in pins["files"].items()}},
    }
    # Added only when on, so every existing cell keeps its hash.
    if m.get("strip_reasoning_history"):
        ident["worker_strip_reasoning_history"] = True
    if m.get("provide_apply_patch"):              # the shim's code defines the intervention
        ident["worker_apply_patch_sha256"] = sha256_text(
            (REPO / "cg" / "apply_patch.py").read_text(encoding="utf-8"))
    blob = json.dumps(ident, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:10], ident


def environment_record(extra: dict | None = None) -> dict:
    rec = {
        "repo_commit": repo_commit(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "host": platform.node(),
        "slurm_job_id": os.environ.get("SLURM_JOB_ID"),
        "slurm_array_task_id": os.environ.get("SLURM_ARRAY_TASK_ID"),
        "cooperbench": check_cooperbench(strict=False),
        "env": {k: os.environ.get(k) for k in (
            "CG_MODEL", "CG_ENGINE", "CG_TP", "CG_GAUDI_SIF", "CG_GAUDI_SIF_SHA256",
            "CG_VLLM_VERSION", "CG_MODEL_REVISION", "CG_MERGE_UNION", "CG_API_BASE",
            "CG_KEY_LABEL", "CG_KEY_FP")}   # label + fingerprint only, never the key
    }
    rec.update(extra or {})
    return rec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 unless cooperbench matches pins")
    ap.add_argument("--record", metavar="OUT", help="write environment provenance JSON")
    ap.add_argument("--config", help="also print the experiment identity for this config")
    a = ap.parse_args()
    if a.check:
        r = check_cooperbench(strict=False)
        print(json.dumps({k: r[k] for k in ("ok", "version", "problems")}, indent=2))
        if not r["ok"]:
            sys.exit(1)
    if a.config:
        from .run_experiment import load_config
        h, ident = config_identity(load_config(a.config))
        print(f"config_hash={h}")
        print(json.dumps(ident, indent=2))
    if a.record:
        Path(a.record).parent.mkdir(parents=True, exist_ok=True)
        Path(a.record).write_text(json.dumps(environment_record(), indent=2), encoding="utf-8")
        print(f"wrote {a.record}")


if __name__ == "__main__":
    main()
