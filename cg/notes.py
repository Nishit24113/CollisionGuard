"""Generate, validate, and cache one coordination note per pair.

Notes are generated ONCE per pair, BEFORE any coding trial (pregenerate_notes), and
reused across repetitions. They see only the two feature.md texts.

Cache key = sha256 over: both task-text hashes, the A/B feature ids, note prompt
version + template hash, planner model, sampling config, seed, and word cap. A
changed prompt or model therefore never reuses a stale note. Writes are atomic
(tmp file + os.replace), so a killed job cannot leave a half-written note.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .agents import PlannerClient
from .conditions import NOTE_WORD_CAP, build_note_prompt, note_prompt_template, truncate_words
from .pairs import PairRef, load_feature_md
from .schema import append_jsonl

MIN_NOTE_WORDS = 10


class NoteGenError(RuntimeError):
    pass


@dataclass
class NoteRecord:
    pair_id: str
    note: str
    key: str
    meta: dict


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def note_key(ref: PairRef, task_a: str, task_b: str, *, prompt_version: str,
             planner_model: str, temperature: float, max_tokens: int, seed: int,
             cap: int, reasoning_effort: Optional[str] = None) -> tuple[str, dict]:
    ident = {
        "pair_id": ref.pair_id, "feat_a": ref.feat_a, "feat_b": ref.feat_b,
        "task_a_sha256": _sha(task_a), "task_b_sha256": _sha(task_b),
        "prompt_version": prompt_version,
        "prompt_sha256": _sha(note_prompt_template(prompt_version)),
        "planner_model": planner_model, "temperature": temperature,
        "reasoning_effort": reasoning_effort,
        "max_tokens": max_tokens, "seed": seed, "cap": cap,
    }
    blob = json.dumps(ident, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()[:16], ident


def note_path(notes_dir: str | Path, ref: PairRef, key: str) -> Path:
    safe = ref.pair_id.replace("/", "__")
    return Path(notes_dir) / f"{safe}__{key}.json"


def _atomic_write_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, p)


def _write_if_absent(p: Path, data: dict) -> dict:
    """Atomically create p with data unless it already exists; return the stored content."""
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    try:
        os.link(tmp, p)                     # atomic, fails if p exists
        return data
    except FileExistsError:
        return json.loads(p.read_text(encoding="utf-8"))
    finally:
        tmp.unlink(missing_ok=True)


def validate_note(text: str) -> Optional[str]:
    """Return a problem string, or None if the note is usable."""
    if not text or not text.strip():
        return "empty"
    if len(text.split()) < MIN_NOTE_WORDS:
        return f"too_short ({len(text.split())} words)"
    return None


def get_or_make_note(ref: PairRef, dataset_root: str | Path, notes_dir: str | Path,
                     planner: PlannerClient, *, prompt_version: str, seed: int = 0,
                     cap: int = NOTE_WORD_CAP, max_tokens: int = 4096,
                     retries: int = 4, backoff_s: float = 5.0,
                     sleep=time.sleep) -> NoteRecord:
    task_a = load_feature_md(dataset_root, ref, ref.feat_a)
    task_b = load_feature_md(dataset_root, ref, ref.feat_b)
    if not task_a or not task_b:
        raise NoteGenError(f"missing feature.md for {ref.pair_id}")
    key, ident = note_key(ref, task_a, task_b, prompt_version=prompt_version,
                          planner_model=planner.model, temperature=planner.temperature,
                          max_tokens=max_tokens, seed=seed, cap=cap,
                          reasoning_effort=getattr(planner, "reasoning_effort", None))
    p = note_path(notes_dir, ref, key)
    if p.exists():
        d = json.loads(p.read_text(encoding="utf-8"))
        return NoteRecord(ref.pair_id, d["note"], key, d["meta"])

    prompt = build_note_prompt(task_a, task_b, prompt_version, cap)
    errors: list[str] = []
    for attempt in range(1 + max(0, retries)):
        if attempt:
            # bounded exponential backoff with jitter (transient server drops)
            sleep(min(120.0, backoff_s * (2 ** (attempt - 1))) * (0.5 + random.random()))
        try:
            c = planner.complete(prompt, seed=seed, max_tokens=max_tokens)
        except Exception as e:                      # connection drop, 5xx, timeout
            errors.append(f"attempt{attempt}: {type(e).__name__}: {e}")
            continue
        problem = validate_note(c.text)
        if problem and c.finish_reason == "length":
            problem += " (finish_reason=length: output budget exhausted, likely by reasoning)"
        if problem:
            errors.append(f"attempt{attempt}: invalid note: {problem}")
            continue
        note = truncate_words(c.text, cap)
        meta = {**ident, "server_model": c.model, "finish_reason": c.finish_reason,
                "prompt_tokens": c.prompt_tokens, "completion_tokens": c.completion_tokens,
                "reasoning_tokens": c.reasoning_tokens,
                "attempts": attempt + 1, "errors": errors,
                "created_at": _dt.datetime.now().isoformat(timespec="seconds")}
        # first writer wins: if a concurrent job cached this key while we were generating,
        # use ITS note so every trial of this pair sees the same text
        d = _write_if_absent(p, {"note": note, "meta": meta})
        return NoteRecord(ref.pair_id, d["note"], key, d["meta"])
    raise NoteGenError(f"{ref.pair_id}: {len(errors)} failed attempts: {errors[-3:]}")


def pregenerate_notes(refs: list[PairRef], dataset_root: str | Path, notes_dir: str | Path,
                      planner: PlannerClient, *, prompt_version: str, seed: int, cap: int,
                      status_log: str | Path, retries: int = 4,
                      max_tokens: int = 4096) -> dict[str, NoteRecord]:
    """Generate every pair's note up front. Failures are logged to status_log (one
    row per pair), NOT written as coding-trial rows. Returns pair_id -> NoteRecord
    for the pairs that have a note."""
    have: dict[str, NoteRecord] = {}
    for ref in refs:
        t0 = time.time()
        try:
            rec = get_or_make_note(ref, dataset_root, notes_dir, planner,
                                   prompt_version=prompt_version, seed=seed, cap=cap,
                                   retries=retries, max_tokens=max_tokens)
            have[ref.pair_id] = rec
            append_jsonl(status_log, {"pair_id": ref.pair_id, "status": "ok", "key": rec.key,
                                      "attempts": rec.meta.get("attempts"),
                                      "seconds": round(time.time() - t0, 1)})
        except NoteGenError as e:
            print(f"    !! note blocked: {e}")
            append_jsonl(status_log, {"pair_id": ref.pair_id, "status": "blocked",
                                      "error": str(e)[:2000],
                                      "seconds": round(time.time() - t0, 1),
                                      "at": _dt.datetime.now().isoformat(timespec="seconds")})
    return have


__all__ = ["NoteGenError", "NoteRecord", "get_or_make_note", "pregenerate_notes",
           "note_key", "validate_note"]
