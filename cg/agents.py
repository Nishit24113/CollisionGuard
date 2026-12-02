"""OpenAI-compatible client for the NOTE PLANNER.

The coding agents are CooperBench's mini_swe_agent_v2, driven through
`cooperbench run` (see cg.run_experiment). This module only generates the shared
coordination note. (An earlier `implement()` worker path was never the active
worker and has been removed.)

Credentials: CG_API_KEY, falling back to OPENAI_API_KEY. The worker side
(litellm in cooperbench) reads OPENAI_API_KEY, so one exported key serves both.
vLLM ignores the value.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from openai import OpenAI


def resolve_api_key(primary_env: str = "CG_API_KEY") -> str:
    return os.environ.get(primary_env) or os.environ.get("OPENAI_API_KEY") or "EMPTY"


@dataclass
class Completion:
    text: str
    prompt_tokens: Optional[int]
    completion_tokens: Optional[int]
    model: str                      # model id the SERVER reports (may include a revision)
    finish_reason: Optional[str]
    reasoning_tokens: Optional[int] = None


class PlannerClient:
    def __init__(self, model: str, api_base: str, api_key_env: str = "CG_API_KEY",
                 temperature: float = 0.2, max_tokens: int = 4096,
                 request_timeout: float = 600.0, reasoning_effort: Optional[str] = None,
                 extra_headers: Optional[dict] = None):
        # max_tokens default is generous: an always-thinking model can spend a small
        # budget on reasoning and return EMPTY content (finish_reason="length").
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.extra_headers = dict(extra_headers or {})
        self.client = OpenAI(base_url=api_base, api_key=resolve_api_key(api_key_env),
                             timeout=request_timeout, max_retries=0)  # retries live in cg.notes

    def complete(self, prompt: str, seed: int, max_tokens: Optional[int] = None) -> Completion:
        extra_body = {"reasoning_effort": self.reasoning_effort} if self.reasoning_effort else None
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=self.temperature,
            max_tokens=max_tokens or self.max_tokens,
            seed=seed,
            extra_headers={**self.extra_headers, "x-cg-trial": "planner"},
            extra_body=extra_body,
        )
        ch = resp.choices[0]
        u = resp.usage
        details = getattr(u, "completion_tokens_details", None) if u else None
        return Completion(
            text=(ch.message.content or "").strip(),
            prompt_tokens=(u.prompt_tokens if u else None),
            completion_tokens=(u.completion_tokens if u else None),
            model=getattr(resp, "model", self.model),
            finish_reason=getattr(ch, "finish_reason", None),
            reasoning_tokens=getattr(details, "reasoning_tokens", None) if details else None,
        )


CodingAgent = PlannerClient    # backward-compatible name
