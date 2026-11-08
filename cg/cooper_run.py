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

from cg import backend

_REPO = Path(__file__).resolve().parent.parent          # .../collisionguard
_SHIM = _REPO / "scripts" / "docker2apptainer"


def main() -> None:
    backend.install()       # CG_BACKEND: apptainer (Sol) | docker (workstation)
    # Model route = openai/ -> vLLM /v1/chat/completions (litellm reads these).
    _api_base = os.environ.get("CG_API_BASE", "http://127.0.0.1:8000/v1")
    os.environ.setdefault("OPENAI_API_BASE", _api_base)
    # One credential for worker (litellm reads OPENAI_API_KEY) and planner (cg.agents):
    os.environ.setdefault("OPENAI_API_KEY", os.environ.get("CG_API_KEY") or "dummy")
    os.environ.setdefault("MSWEA_COST_TRACKING", "ignore_errors")   # unpriced local model
    # Windows zip strips the exec bit; ensure the shim is runnable.
    for shim in (_SHIM, _REPO / "scripts" / "docker_labeled"):
        try:
            os.chmod(shim, 0o755)
        except OSError:
            pass

    from cooperbench.cli import main as cooperbench_main
    sys.argv = ["cooperbench", *sys.argv[1:]]
    cooperbench_main()


if __name__ == "__main__":
    main()
