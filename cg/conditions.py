"""The two experimental conditions and the coordination note.

- no_note: each agent sees only its own feature.md.
- note:    each agent additionally sees ONE shared coordination note, generated from
           the two feature.md texts BEFORE implementation (no tests, no solutions,
           no previous outcomes), fixed across repetitions.

Every note prompt is VERSIONED. A changed prompt is a new intervention: it gets a new
version key, a new config hash (cg.provenance), and needs new outcomes. Never edit an
existing version's text in place.
"""
from __future__ import annotations

NOTE_WORD_CAP = 150
DEFAULT_NOTE_PROMPT_VERSION = "v3"

_HEADER = """\
Two coding agents work INDEPENDENTLY and IN PARALLEL on the same repository, from \
the same starting code, with NO communication. Their two patches are then combined \
with a plain `git merge`.

Feature A:
{task_a}

Feature B:
{task_b}

"""

# v2 = the prompt used for results/flash_v3 (byte-identical body). Kept to reproduce it.
_NOTE_V2 = _HEADER + """\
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

# v3: v2's blanket ban on touching imports/signatures can block features that REQUIRE
# an interface change. v3 allows required changes but asks that exactly one agent own
# each shared edit, and that it be additive.
_NOTE_V3 = _HEADER + """\
Write ONE short shared coordination note (<= {cap} words) that BOTH agents read \
first. GOAL: both features fully work AND their separate patches merge with no \
conflicts. Be concrete, with explicit per-agent instructions ("Agent A: ... / Agent B: ..."):
- Where the features can live in separate files or regions, assign each agent its own.
- Where both must touch the same file, give each agent a different specific location.
- If a feature REQUIRES changing a shared import, signature, default, or data structure, \
say so, name the ONE agent who owns that change, and prefer additive changes (new \
optional parameters, new names) over editing existing lines. The other agent must not \
make the same edit.
- Require unique names for new symbols. Call out shared ordering or state assumptions.
Do NOT write code and do NOT solve either task. Output only the note text."""

NOTE_PROMPTS = {"v2": _NOTE_V2, "v3": _NOTE_V3}

# How the note is shown to each agent. Versioned for the same reason as the prompt.
AUGMENT_VERSION = "aug2"


def note_prompt_template(version: str | None) -> str:
    v = version or DEFAULT_NOTE_PROMPT_VERSION
    if v not in NOTE_PROMPTS:
        raise ValueError(f"unknown note prompt version {v!r}; have {sorted(NOTE_PROMPTS)}")
    return NOTE_PROMPTS[v]


def build_note_prompt(task_a: str, task_b: str, version: str | None = None,
                      cap: int = NOTE_WORD_CAP) -> str:
    return note_prompt_template(version).format(task_a=task_a, task_b=task_b, cap=cap)


def truncate_words(text: str, cap: int) -> str:
    words = text.split()
    return text if len(words) <= cap else " ".join(words[:cap])


def augmented_feature_md(original: str, note: str, role: str,
                         own_feature: int, other_feature: int) -> str:
    """feature.md for the note condition: identity line + note + the original task.

    The note addresses "Agent A" / "Agent B". aug1 (flash_v3) never told an agent
    which one it was. aug2 states it explicitly: A = the pair's first feature.
    """
    other = "B" if role == "A" else "A"
    return (
        "## Shared coordination note (read this first)\n"
        f"You are **Agent {role}** (feature {own_feature}). Agent {other} is implementing "
        f"feature {other_feature} in parallel. Follow the instructions addressed to "
        f"Agent {role}.\n\n"
        f"{note}\n\n"
        "## Your assigned feature\n"
        f"{original}\n"
    )
