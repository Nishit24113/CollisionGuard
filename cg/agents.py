"""Coding agent: drives Qwen2.5-Coder-7B (or any OpenAI-compatible endpoint)
to implement one feature inside its own git worktree.

Design choice: rather than ask a 7B model to emit a correct unified diff (fragile),
we ask it to return the FULL content of each file it changes in fenced blocks:

    ### FILE: path/to/file.py
    ```
    <entire new file content>
    ```

We write those files into the worktree, then `WorktreeManager.diff()` turns the
edits into a proper patch via git. Robust and model-agnostic.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Optional

from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from .schema import AgentPatch

_FILE_BLOCK = re.compile(
    r"###\s*FILE:\s*(?P<path>[^\n`]+)\n```[^\n]*\n(?P<body>.*?)```",
    re.DOTALL,
)

_SYS = (
    "You are an expert software engineer working inside an existing repository. "
    "Implement ONLY the requested feature. Make the smallest coherent change. "
    "Do not add unrelated files, tests, or commentary.\n"
    "Return every file you create or modify as a block in EXACTLY this format:\n"
    "### FILE: <relative/path>\n```\n<complete file content>\n```\n"
    "Return the FULL content of each changed file, not a diff. "
    "If you change nothing, return no blocks."
)


class CodingAgent:
    def __init__(self, model: str, api_base: str,
                 api_key_env: str = "CG_API_KEY",
                 temperature: float = 0.2, max_tokens: int = 4096,
                 request_timeout: float = 600.0):
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.client = OpenAI(
            base_url=api_base,
            api_key=os.environ.get(api_key_env, "EMPTY"),  # vLLM/SGLang ignore the value
            timeout=request_timeout,
        )

    @retry(stop=stop_after_attempt(3),
           wait=wait_exponential(multiplier=2, min=2, max=30))
    def _chat(self, user: str, seed: int) -> tuple[str, int, int]:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": _SYS},
                      {"role": "user", "content": user}],
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            seed=seed,
        )
        msg = resp.choices[0].message.content or ""
        u = resp.usage
        return msg, (u.prompt_tokens if u else 0), (u.completion_tokens if u else 0)

    def implement(self, agent_id: str, prompt: str, worktree: Path,
                  seed: int) -> AgentPatch:
        """Generate an implementation and write the changed files into `worktree`.

        The caller turns the written edits into a diff via WorktreeManager.diff().
        """
        t0 = time.time()
        try:
            text, p_tok, c_tok = self._chat(prompt, seed)
        except Exception as e:  # terminal after retries
            return AgentPatch(agent_id=agent_id, diff="", error=f"generation: {e}",
                              wall_time_s=time.time() - t0)

        written = self._write_blocks(text, worktree)
        return AgentPatch(
            agent_id=agent_id,
            diff="",                     # filled by WorktreeManager.diff() after this
            files_changed=written,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            wall_time_s=time.time() - t0,
            error=None if written else "no_file_blocks",
        )

    @staticmethod
    def _write_blocks(text: str, worktree: Path) -> list[str]:
        written: list[str] = []
        for m in _FILE_BLOCK.finditer(text):
            rel = m.group("path").strip().strip("`").strip()
            # refuse path escapes outside the worktree
            dest = (worktree / rel).resolve()
            if not str(dest).startswith(str(worktree.resolve())):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(m.group("body"), encoding="utf-8")
            written.append(rel)
        return written

    def complete(self, prompt: str, seed: int, max_tokens: Optional[int] = None) -> str:
        """Plain text completion (used to generate the coordination note)."""
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=self.temperature,
            max_tokens=max_tokens or 512,
            seed=seed,
        )
        return (resp.choices[0].message.content or "").strip()
