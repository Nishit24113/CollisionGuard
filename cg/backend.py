"""Pick the container backend: CG_BACKEND=apptainer (Sol, default) | docker (workstation)."""
from __future__ import annotations

import os
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent


def name() -> str:
    b = os.environ.get("CG_BACKEND", "apptainer")
    if b not in ("apptainer", "docker"):
        raise SystemExit(f"!! CG_BACKEND={b!r}; use apptainer or docker")
    return b


def install() -> None:
    """Route cooperbench's eval backend + the agent's container executable."""
    if name() == "docker":
        from . import docker_backend
        docker_backend.install()
        os.environ.setdefault("MSWEA_DOCKER_EXECUTABLE", str(_REPO / "scripts" / "docker_labeled"))
    else:
        from . import apptainer_backend
        apptainer_backend.install()
        os.environ.setdefault("MSWEA_DOCKER_EXECUTABLE", str(_REPO / "scripts" / "docker2apptainer"))
        os.environ.setdefault("CG_SIF_DIR", apptainer_backend.SIF_DIR)


def cleanup_trial(prefix: str) -> list[str]:
    """Remove only the containers/instances of one trial."""
    if name() == "docker":
        from .docker_backend import remove_containers
        return remove_containers("cg.trial", prefix)
    from .apptainer_backend import stop_instances
    return stop_instances(prefix)
