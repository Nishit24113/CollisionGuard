"""Generate and persist one coordination note per pair (the `note` condition).

The note is generated ONCE per pair from the two feature.md texts and reused
across all repetitions (per the proposal: fixed across reps, no access to tests
or solutions). We persist it so runs are reproducible and auditable.
"""
from __future__ import annotations

from pathlib import Path

from .agents import CodingAgent
from .conditions import generate_note_from_texts, NOTE_WORD_CAP
from .pairs import PairRef, load_feature_md


def note_path(notes_dir: str | Path, ref: PairRef) -> Path:
    safe = ref.pair_id.replace("/", "__")
    return Path(notes_dir) / f"{safe}.txt"


def get_or_make_note(ref: PairRef, dataset_root: str | Path,
                     notes_dir: str | Path, agent: CodingAgent,
                     seed: int = 0, cap: int = NOTE_WORD_CAP,
                     overwrite: bool = False) -> str:
    """Return the pair's coordination note, generating + caching it if needed."""
    p = note_path(notes_dir, ref)
    if p.exists() and not overwrite:
        return p.read_text(encoding="utf-8")
    task_a = load_feature_md(dataset_root, ref, ref.feat_a)
    task_b = load_feature_md(dataset_root, ref, ref.feat_b)
    note = generate_note_from_texts(task_a, task_b, agent, seed=seed, cap=cap)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(note, encoding="utf-8")
    return note


def augmented_feature_md(original: str, note: str) -> str:
    """feature.md content for the note condition: note prepended to the task."""
    return (
        "## Shared coordination note (read this first)\n"
        f"{note}\n\n"
        "## Your assigned feature\n"
        f"{original}\n"
    )
