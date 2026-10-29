"""Run the CooperBench CLI with Apptainer wired in (Sol, no Docker).

Usage (drop-in for the `cooperbench` CLI):
    python -m cg.cooper_run run  -n ... -r ... --backend docker ...
    python -m cg.cooper_run eval -n ... --backend docker ...

It (1) installs the Apptainer eval-backend monkeypatch, (2) points the agent's
container executable at scripts/docker2apptainer, then (3) hands argv to
cooperbench's own CLI. We pass `--backend docker` (the only accepted value that
both our monkeypatch and the agent adapter route through); both are redirected to
Apptainer. The orchestrator (cg.run_experiment) calls this instead of `cooperbench`.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from cg import apptainer_backend

_REPO = Path(__file__).resolve().parent.parent          # .../collisionguard
_SHIM = _REPO / "scripts" / "docker2apptainer"


def main() -> None:
    apptainer_backend.install()
    # Agent side: DockerEnvironment runs this shim instead of `docker`.
    os.environ.setdefault("MSWEA_DOCKER_EXECUTABLE", str(_SHIM))
    os.environ.setdefault("CG_SIF_DIR", apptainer_backend.SIF_DIR)
    # Model route = openai/ -> vLLM /v1/chat/completions (litellm reads these).
    _api_base = os.environ.get("CG_API_BASE", "http://127.0.0.1:8000/v1")
    os.environ.setdefault("OPENAI_API_BASE", _api_base)
    os.environ.setdefault("OPENAI_API_KEY", "dummy")
    os.environ.setdefault("MSWEA_COST_TRACKING", "ignore_errors")   # unpriced local model
    # Windows zip strips the exec bit; ensure the shim is runnable.
    try:
        os.chmod(_SHIM, 0o755)
    except OSError:
        pass

    from cooperbench.cli import main as cooperbench_main
    sys.argv = ["cooperbench", *sys.argv[1:]]
    cooperbench_main()


if __name__ == "__main__":
    main()
