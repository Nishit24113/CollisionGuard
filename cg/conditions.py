"""The two experimental conditions and the coordination note.

- no_note: each agent sees only its own task description + repo context.
- note:    each agent additionally sees ONE shared coordination note, generated
           from the two task descriptions BEFORE implementation. Per the proposal
           the note is <= 150 words, fixed across the 3 repetitions, and must not
           access solutions, tests, or previous outcomes.
"""
from __future__ import annotations

from .agents import CodingAgent
from .schema import PairSpec

NOTE_WORD_CAP = 150

_IMPLEMENT_TMPL = """\
Repository: {repo} (language: {language}).
{repo_context}

Your assigned feature to implement:
{task}
{note_block}
Implement the feature now. Return only the changed files in the required format."""

_NOTE_TMPL = """\
Two coding agents work INDEPENDENTLY and IN PARALLEL on the same repository, from \
the same starting code, with NO communication. Their two patches are then combined \
with a plain `git merge`.

Feature A:
{task_a}

Feature B:
{task_b}

Write ONE short shared coordination note (<= {cap} words) that BOTH agents read \
first. GOAL: make their separate patches merge with ZERO conflicts while both \
features' tests still pass. Be concrete and DIRECTIVE, with explicit per-agent \
instructions ("Agent A: ... / Agent B: ..."):
- If the two features can live in SEPARATE files, assign each agent its own file/area \
so they never touch the same lines.
- If they must edit the SAME file, give each agent a DIFFERENT specific location \
(e.g. one appends at the very end, the other inserts in a distinct named section), \
and tell both to NOT change shared imports, existing lines, or function/type signatures.
- Require unique, non-colliding names for every new symbol.
- Call out any shared ordering or state assumptions.
Do NOT write code and do NOT solve either task. Output only the note text."""


def build_implement_prompt(task: str, spec: PairSpec,
                           repo_context: str = "",
                           note: str | None = None) -> str:
    note_block = f"\nShared coordination note (read this first):\n{note}\n" if note else ""
    return _IMPLEMENT_TMPL.format(
        repo=spec.repo, language=spec.language,
        repo_context=repo_context or "(see the repository files in your workspace)",
        task=task, note_block=note_block,
    )


def generate_coordination_note(spec: PairSpec, agent: CodingAgent,
                               seed: int = 0, cap: int = NOTE_WORD_CAP) -> str:
    return generate_note_from_texts(spec.task_a, spec.task_b, agent, seed, cap)


def generate_note_from_texts(task_a: str, task_b: str, agent: CodingAgent,
                             seed: int = 0, cap: int = NOTE_WORD_CAP) -> str:
    """Generate the shared coordination note directly from two feature.md texts."""
    prompt = _NOTE_TMPL.format(task_a=task_a, task_b=task_b, cap=cap)
    note = agent.complete(prompt, seed=seed, max_tokens=320)
    return _truncate_words(note, cap)


def _truncate_words(text: str, cap: int) -> str:
    words = text.split()
    return text if len(words) <= cap else " ".join(words[:cap])
