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


def _strip_reasoning_history() -> None:
    """model.strip_reasoning_history: don't send the worker's earlier reasoning back.

    gpt-oss-120b on Air gives up mid-task when its earlier reasoning_content is replayed
    (it writes the submit command as plain text, so every later turn is a FormatError).
    The agents run as threads in this process, so patching the class here reaches them.
    The pinned cooperbench file is not edited. Recorded per request by cg.record_proxy
    (n_reasoning_history) and checked by cg.proxy_audit."""
    from cooperbench.agents.mini_swe_agent_v2.models.litellm_model import LitellmModel
    from cg.record_proxy import REASONING_KEYS
    orig = LitellmModel._prepare_messages_for_api

    def prepare(self, messages):
        return [{k: v for k, v in m.items() if k not in REASONING_KEYS}
                if m.get("role") == "assistant" else m for m in orig(self, messages)]
    LitellmModel._prepare_messages_for_api = prepare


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

    if os.environ.get("CG_STRIP_REASONING_HISTORY") == "1":
        _strip_reasoning_history()
    if os.environ.get("CG_PROVIDE_APPLY_PATCH") == "1":
        from cg import apply_patch
        apply_patch.install()
    from cooperbench.cli import main as cooperbench_main
    sys.argv = ["cooperbench", *sys.argv[1:]]
    cooperbench_main()


if __name__ == "__main__":
    main()
