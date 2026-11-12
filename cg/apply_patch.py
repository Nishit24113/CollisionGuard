"""model.provide_apply_patch: give the worker the `apply_patch` command gpt-oss is trained on.

gpt-oss-120b edits files with OpenAI's apply_patch format (*** Begin Patch / *** Update File /
@@ / -old / +new / *** End Patch). The task images have no such command, so in
air-gptoss-noreason-flash 52% of its commands failed with "command not found" and it never
pushed a patch. cg.cooper_run installs this when CG_PROVIDE_APPLY_PATCH=1: a bash command
that starts with `apply_patch` (or `git apply` fed this format) is applied here, on the host,
by reading and writing the files through the agent's own container exec. Every other
command runs unchanged. Files are moved as base64, so any image with `base64` works.
"""
from __future__ import annotations

import base64
import re
import shlex
import uuid

BEGIN, END = "*** Begin Patch", "*** End Patch"
CHUNK = 60_000            # base64 chars per exec call, well under the 128 KiB argv limit


class PatchError(Exception):
    pass


def is_apply_patch(cmd: str) -> bool:
    c = cmd.lstrip()
    return c.startswith("apply_patch") or (c.startswith("git apply") and BEGIN in c)


def parse(text: str) -> list[dict]:
    """Patch text -> [{op: add|delete|update, path, move_to, lines, chunks}]."""
    if BEGIN not in text or END not in text:
        raise PatchError(f"patch must start with '{BEGIN}' and end with '{END}'")
    body = text.split(BEGIN, 1)[1].split(END, 1)[0].strip("\n").split("\n")
    ops: list[dict] = []
    for line in body:
        if line.startswith("*** Add File: "):
            ops.append({"op": "add", "path": line[14:].strip(), "lines": []})
        elif line.startswith("*** Delete File: "):
            ops.append({"op": "delete", "path": line[17:].strip()})
        elif line.startswith("*** Update File: "):
            ops.append({"op": "update", "path": line[17:].strip(), "move_to": None, "chunks": []})
        elif not ops:
            if line.strip():
                raise PatchError(f"expected '*** Add/Update/Delete File: <path>', got: {line!r}")
        elif ops[-1]["op"] == "add":
            if not line.startswith("+"):
                raise PatchError(f"Add File lines must start with '+': {line!r}")
            ops[-1]["lines"].append(line[1:])
        elif ops[-1]["op"] == "update":
            op = ops[-1]
            if line.startswith("*** Move to: "):
                op["move_to"] = line[13:].strip()
            elif line.startswith("@@"):
                op["chunks"].append({"anchor": line[2:].strip(), "lines": [], "eof": False})
            elif line.strip() == "*** End of File":
                if op["chunks"]:
                    op["chunks"][-1]["eof"] = True
            else:
                if not op["chunks"]:
                    op["chunks"].append({"anchor": "", "lines": [], "eof": False})
                if line == "" or line[0] not in " +-":
                    # a context line that lost its leading space (blank, or tab-indented Go);
                    # if it is not really in the file, the hunk simply fails to match
                    line = " " + line
                op["chunks"][-1]["lines"].append(line)
    if not ops:
        raise PatchError("patch has no file operations")
    return ops


def _find(lines: list[str], seq: list[str], start: int, eof: bool) -> int:
    """Index of seq in lines at or after start; exact, then ignoring trailing, then all whitespace."""
    for norm in (lambda s: s, str.rstrip, str.strip):
        want = [norm(s) for s in seq]
        hits = [i for i in range(start, len(lines) - len(seq) + 1)
                if [norm(s) for s in lines[i:i + len(seq)]] == want]
        if hits:
            return hits[-1] if eof else hits[0]
    return -1


def apply_update(content: str, chunks: list[dict], path: str) -> str:
    trailing_nl = content.endswith("\n")
    lines = content.split("\n")
    if trailing_nl:
        lines.pop()
    cur = 0
    for ch in chunks:
        a = ch["anchor"]
        if a and not re.match(r"-\d+(,\d+)? \+\d+", a):     # ignore unified-diff "@@ -1,2 +1,3 @@"
            # the anchor only moves the search start; the -/space lines must still match
            idx = next((i for i in range(cur, len(lines)) if lines[i].strip() == a), -1)
            if idx < 0:
                idx = next((i for i in range(cur, len(lines)) if a in lines[i]), -1)
            if idx >= 0:
                cur = idx + 1
        old = [l[1:] for l in ch["lines"] if l[0] in " -"]
        new = [l[1:] for l in ch["lines"] if l[0] in " +"]
        if not old:
            at = len(lines) if (ch["eof"] or cur == 0) else cur
            lines[at:at] = new
            cur = at + len(new)
            continue
        i = _find(lines, old, cur, ch["eof"])
        if i < 0:
            i = _find(lines, old, 0, ch["eof"])       # hunks given out of order
        if i < 0:
            raise PatchError(f"{path}: could not find these lines to replace:\n" + "\n".join(old))
        lines[i:i + len(old)] = new
        cur = i + len(new)
    return "\n".join(lines) + ("\n" if trailing_nl or lines else "")


def _patch_text(cmd: str) -> tuple[str, str]:
    """(patch text, shell remainder to run after it, e.g. `&& git diff` after a heredoc)."""
    m = re.match(r"\s*(?:apply_patch|git apply)[^\n<]*<<-?\s*(['\"]?)(\w+)\1[^\n]*\n", cmd)
    if m:
        rest = cmd[m.end():]
        term = re.search(rf"^\s*{re.escape(m.group(2))}\s*$", rest, re.M)
        if term:
            return rest[:term.start()], rest[term.end():].strip()
    return cmd, ""


def run(cmd: str, sh) -> dict:
    """Apply the apply_patch command `cmd`; sh(command) runs a shell command in the container."""
    def fail(msg: str) -> dict:
        return {"output": f"apply_patch: {msg}\n", "returncode": 1, "exception_info": ""}

    text, rest = _patch_text(cmd)
    try:
        ops = parse(text)
        writes: list[tuple[str, str | None]] = []          # (path, new content | None = delete)
        summary = []
        for op in ops:
            p = op["path"]
            if op["op"] == "add":
                writes.append((p, "\n".join(op["lines"]) + "\n")); summary.append(f"A {p}")
            elif op["op"] == "delete":
                writes.append((p, None)); summary.append(f"D {p}")
            else:
                r = sh(f"base64 < {shlex.quote(p)}")
                if r.get("returncode"):
                    raise PatchError(f"cannot read {p}: {r.get('output', '').strip()}")
                old = base64.b64decode("".join(r["output"].split())).decode("utf-8", "replace")
                new = apply_update(old, op["chunks"], p)
                if op["move_to"]:
                    writes += [(op["move_to"], new), (p, None)]; summary.append(f"M {op['move_to']}")
                else:
                    writes.append((p, new)); summary.append(f"M {p}")
    except PatchError as e:
        return fail(str(e))
    for path, content in writes:            # all hunks matched: only now touch the files
        q = shlex.quote(path)
        if content is None:
            r = sh(f"rm -f -- {q}")
        else:
            b64, tmp = base64.b64encode(content.encode()).decode(), f"/tmp/.cg_ap_{uuid.uuid4().hex}"
            r = sh(f": > {tmp}")
            for i in range(0, len(b64), CHUNK):
                r = r if r.get("returncode") else sh(f"printf %s {b64[i:i + CHUNK]} >> {tmp}")
            if not r.get("returncode"):
                r = sh(f"mkdir -p -- \"$(dirname -- {q})\" && base64 -d < {tmp} > {q}; s=$?; rm -f {tmp}; exit $s")
        if r.get("returncode"):
            return fail(f"writing {path} failed: {r.get('output', '').strip()}")
    out = {"output": "Success. Updated the following files:\n" + "\n".join(summary) + "\n",
           "returncode": 0, "exception_info": ""}
    if rest:
        r = sh(rest)
        out = {**r, "output": out["output"] + r.get("output", "")}
    return out


def install() -> None:
    """Route apply_patch commands through run(); all other commands are untouched."""
    from cooperbench.agents.mini_swe_agent_v2.environments.docker import DockerEnvironment
    orig = DockerEnvironment.execute

    def execute(self, action: dict, cwd: str = "", *, timeout: int | None = None) -> dict:
        cmd = action.get("command", "")
        if not is_apply_patch(cmd):
            return orig(self, action, cwd, timeout=timeout)
        return run(cmd, lambda c: orig(self, {"command": c}, cwd, timeout=timeout))
    DockerEnvironment.execute = execute
