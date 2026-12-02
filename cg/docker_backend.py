"""Local Docker execution (workstation controller), as an alternative to Sol/Apptainer.

Selected with CG_BACKEND=docker. It is CooperBench's own DockerBackend semantics
(same image, entrypoint="", `sleep infinity`, same exec path). Two additions:
  - every container gets labels cg.trial=<per-trial prefix> and cg.job=<job prefix>,
    so cleanup removes ONLY our containers (scoped, like the Apptainer path);
  - platform is pinned to linux/amd64. The benchmark images are amd64; on an arm64
    host they run under emulation, which is slower but is the same image.
Agent containers get the same labels through scripts/docker_labeled (the
MSWEA_DOCKER_EXECUTABLE shim).
"""
from __future__ import annotations

import os
import subprocess

PLATFORM = os.environ.get("CG_DOCKER_PLATFORM", "linux/amd64")


def labels() -> dict[str, str]:
    from .apptainer_backend import instance_prefix
    return {"cg.trial": instance_prefix(),
            "cg.job": os.environ.get("CG_JOB_PREFIX", "cglocal-")}


def install() -> None:
    import cooperbench.eval.backends as backends
    import cooperbench.eval.sandbox as sandbox
    from cooperbench.eval.backends.docker import DockerBackend, DockerSandbox

    from .apptainer_backend import ARGV_SCRIPT_LIMIT

    class StagedDockerSandbox(DockerSandbox):
        """Upstream inlines base64 patches into `bash -c <script>`; a large script
        exceeds the exec argv limit (the old "Argument list too long" failure). Large
        scripts are copied into the container as a file (put_archive), then run."""
        def exec(self, *args: str):
            if len(args) == 3 and args[0] == "bash" and args[1] == "-c" \
                    and len(args[2].encode()) > ARGV_SCRIPT_LIMIT:
                import io
                import tarfile
                import uuid
                name = f"cg_script_{uuid.uuid4().hex[:8]}.sh"
                data = args[2].encode()
                buf = io.BytesIO()
                with tarfile.open(fileobj=buf, mode="w") as tar:
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
                self._container.put_archive("/tmp", buf.getvalue())
                res = super().exec("bash", f"/tmp/{name}")
                super().exec("rm", "-f", f"/tmp/{name}")
                return res
            return super().exec(*args)

    class LabeledDockerBackend(DockerBackend):
        def create_sandbox(self, image: str, timeout: int = 600, workdir: str = "/workspace"):
            container = self._get_client().containers.run(
                image=image, entrypoint="", command="sleep infinity", detach=True,
                working_dir=workdir, remove=False, stop_signal="SIGTERM",
                platform=PLATFORM, labels=labels())
            sb = StagedDockerSandbox(container, workdir, timeout)
            sb.exec("mkdir", "-p", "/patches")
            return sb

    orig = backends.get_backend

    def patched(name: str = "docker"):
        return LabeledDockerBackend() if name == "docker" else orig(name)

    backends.get_backend = patched
    sandbox.get_backend = patched


def remove_containers(label: str, value: str) -> list[str]:
    r = subprocess.run(["docker", "ps", "-aq", "--filter", f"label={label}={value}"],
                       capture_output=True, text=True)
    ids = (r.stdout or "").split()
    if ids:
        subprocess.run(["docker", "rm", "-f", *ids], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    return ids
