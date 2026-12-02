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

# Upstream _write_patch inlines a base64 patch into `bash -c "<script>"`. Passed as
# one argv element to `apptainer exec`, a large patch hits the kernel's per-argument
# limit (MAX_ARG_STRLEN = 128 KiB on Linux) -> "[Errno 7] Argument list too long".
# Above this size we ship the script over stdin instead. Kept well under the limit.
ARGV_SCRIPT_LIMIT = 32 * 1024


def instance_prefix() -> str:
    """Prefix for every Apptainer instance we start, so cleanup can be scoped to
    THIS job/trial instead of `apptainer instance stop -a` (which kills other jobs
    of the same user on a shared node). Set per trial by cg.run_experiment."""
    p = os.environ.get("CG_INSTANCE_PREFIX")
    if p:
        return p
    return f"cg{os.environ.get('SLURM_JOB_ID', 'local')}"


def list_instances(prefix: str) -> list[str]:
    r = subprocess.run(["apptainer", "instance", "list"], capture_output=True, text=True)
    names = []
    for line in (r.stdout or "").splitlines()[1:]:          # skip header
        parts = line.split()
        if parts and parts[0].startswith(prefix):
            names.append(parts[0])
    return names


def stop_instances(prefix: str) -> list[str]:
    """Stop only instances whose name starts with `prefix`. Returns names stopped."""
    names = list_instances(prefix)
    for n in names:
        subprocess.run(["apptainer", "instance", "stop", n],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return names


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

    def _base(self) -> list[str]:
        return ["apptainer", "exec", "--pwd", self._workdir,
                "--env", "GIT_CONFIG_GLOBAL=/tmp/cg_gitconfig",
                f"instance://{self._instance}"]

    def _run(self, argv: list[str], stdin: bytes | None = None) -> ApptainerExecResult:
        try:
            r = subprocess.run(self._base() + argv, input=stdin, capture_output=True,
                               timeout=self._timeout)
        except subprocess.TimeoutExpired:
            return ApptainerExecResult(-1, f"Command timed out after {self._timeout} seconds")
        out = (r.stdout or b"") + (r.stderr or b"")
        return ApptainerExecResult(r.returncode, out.decode("utf-8", errors="replace"))

    def exec(self, *args: str) -> ApptainerExecResult:
        if len(args) == 3 and args[0] == "bash" and args[1] == "-c" \
                and len(args[2].encode()) > ARGV_SCRIPT_LIMIT:
            # Large script: stage it inside the container via stdin, then run the file.
            # Two steps (not `bash -s`) so commands in the script can't read their
            # own remaining source from stdin.
            path = f"/tmp/cg_script_{uuid.uuid4().hex[:8]}.sh"
            staged = self._run(["bash", "-c", f"cat > {path}"], stdin=args[2].encode())
            if staged.returncode != 0:
                return staged
            res = self._run(["bash", path])
            self._run(["rm", "-f", path])
            return res
        return self._run(list(args))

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
        name = f"{instance_prefix()}-eval-{uuid.uuid4().hex[:8]}"
        _ensure_gitconfig()
        r = subprocess.run(
            ["apptainer", "instance", "start", "--fakeroot", "--ignore-fakeroot-command", "--writable-tmpfs", "--no-home",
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
