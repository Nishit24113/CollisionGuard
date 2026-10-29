"""Apptainer EvalBackend for CooperBench on Sol (no Docker daemon).

CooperBench's eval uses the docker Python SDK (eval/backends/docker.py). We can't
shim that at the CLI level, so we provide an Apptainer backend that satisfies the
duck-typed Protocol (eval/backends/base.py: ExecResult/Sandbox/EvalBackend) and
`install()` it by monkeypatching `cooperbench.eval.sandbox.get_backend`.

Mirrors DockerBackend semantics exactly:
  - container started once, long-lived; `exec(*args)` runs argv in it (stdout+stderr
    COMBINED into stdout_read(), stderr_read()=="", matching docker demux=False);
  - create_sandbox runs `mkdir -p /patches`;
  - terminate() stops it.
Image ref -> local .sif/.sandbox uses the same mapping as scripts/docker2apptainer.
"""
from __future__ import annotations

import os
import subprocess
import uuid

SIF_DIR = os.environ.get("CG_SIF_DIR", os.path.expandvars("/scratch/$USER/collisionguard/sif"))
GITCONFIG = os.path.join(SIF_DIR, "cg_gitconfig")        # safe.directory=* for in-container git


def _ensure_gitconfig() -> None:
    try:
        if not os.path.exists(GITCONFIG):
            os.makedirs(SIF_DIR, exist_ok=True)
            with open(GITCONFIG, "w") as f:
                f.write("[safe]\n\tdirectory = *\n")
    except OSError:
        pass


def artifact_for(image: str) -> str:
    base = image.split("/")[-1].replace(":", "-")
    sif = os.path.join(SIF_DIR, base + ".sif")
    sbx = os.path.join(SIF_DIR, base + ".sandbox")
    return sif if os.path.exists(sif) else sbx


class ApptainerExecResult:
    def __init__(self, returncode: int, output: str):
        self._rc = returncode
        self._out = output

    @property
    def returncode(self) -> int:
        return self._rc

    def stdout_read(self) -> str:
        return self._out

    def stderr_read(self) -> str:
        return ""                         # combined into stdout (matches DockerExecResult)


class ApptainerSandbox:
    def __init__(self, instance: str, workdir: str, timeout: int = 600):
        self._instance = instance
        self._workdir = workdir
        self._timeout = timeout

    def exec(self, *args: str) -> ApptainerExecResult:
        cmd = ["apptainer", "exec", "--pwd", self._workdir,
               "--env", "GIT_CONFIG_GLOBAL=/tmp/cg_gitconfig",
               f"instance://{self._instance}", *args]
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=self._timeout)
        except subprocess.TimeoutExpired:
            return ApptainerExecResult(-1, f"Command timed out after {self._timeout} seconds")
        out = (r.stdout or b"") + (r.stderr or b"")
        return ApptainerExecResult(r.returncode, out.decode("utf-8", errors="replace"))

    def terminate(self) -> None:
        subprocess.run(["apptainer", "instance", "stop", self._instance],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class ApptainerBackend:
    def create_sandbox(self, image: str, timeout: int = 600,
                       workdir: str = "/workspace") -> ApptainerSandbox:
        art = artifact_for(image)
        if not os.path.exists(art):
            raise FileNotFoundError(
                f"No Apptainer artifact for image {image} at {art}. "
                f"Build it: bash scripts/build_apptainer.sh <repo_task> <taskN>")
        name = "cgeval-" + uuid.uuid4().hex[:8]
        _ensure_gitconfig()
        r = subprocess.run(
            ["apptainer", "instance", "start", "--fakeroot", "--writable-tmpfs", "--no-home",
             "--bind", f"{GITCONFIG}:/tmp/cg_gitconfig", art, name],
            capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"apptainer instance start failed for {art}: {r.stderr}")
        sb = ApptainerSandbox(name, workdir, timeout)
        sb.exec("mkdir", "-p", "/patches")
        return sb


def install() -> None:
    """Monkeypatch CooperBench so backend 'docker'/'apptainer' -> ApptainerBackend.

    sandbox.py does `from cooperbench.eval.backends import get_backend` at import
    time, so we patch the name in BOTH the backends module and the already-bound
    reference in sandbox. modal/gcp still fall through to the original.
    """
    import cooperbench.eval.backends as backends
    import cooperbench.eval.sandbox as sandbox

    orig = backends.get_backend

    def patched(name: str = "docker"):
        if name in ("apptainer", "docker"):
            return ApptainerBackend()
        return orig(name)

    backends.get_backend = patched
    sandbox.get_backend = patched
