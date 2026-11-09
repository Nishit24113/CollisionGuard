import hashlib

import pytest

from cg.agents import Completion
from cg.conditions import NOTE_PROMPTS
from cg.notes import NoteGenError, get_or_make_note, pregenerate_notes
from cg.pairs import PairRef
from cg.schema import read_jsonl

GOOD = "Agent A: edit only parser.py near the end. Agent B: edit only lexer.py. " \
       "Use unique names prefixed by your feature. Do not reorder imports."


class FakePlanner:
    def __init__(self, script, model="m1"):
        self.script, self.calls = list(script), 0
        self.model, self.temperature, self.reasoning_effort = model, 0.2, "low"

    def complete(self, prompt, seed, max_tokens=None):
        self.calls += 1
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        text, fr = item if isinstance(item, tuple) else (item, "stop")
        return Completion(text, 10, 20, self.model, fr)


def test_flash_v3_prompt_is_preserved_byte_for_byte():
    # sha256 of _NOTE_TMPL at commit 225ac37 (the flash_v3 run)
    assert hashlib.sha256(NOTE_PROMPTS["v2"].encode()).hexdigest() == \
        "9a7b8d9069107ae435ce37cda1ca57cc0c2663a708767f9f6717c7bf3b13557f"


def test_retries_then_caches(dataset, tmp_path, ref):
    pl = FakePlanner([ConnectionError("drop"), ("", "length"), GOOD])
    rec = get_or_make_note(ref, dataset, tmp_path / "notes", pl, prompt_version="v3",
                           sleep=lambda s: None)
    assert rec.note == GOOD and rec.meta["attempts"] == 3 and len(rec.meta["errors"]) == 2
    assert "finish_reason=length" in rec.meta["errors"][1]
    again = get_or_make_note(ref, dataset, tmp_path / "notes", FakePlanner([]), prompt_version="v3")
    assert again.note == GOOD                       # served from cache, no call
    assert not list((tmp_path / "notes").glob("*.tmp*"))


def test_key_changes_with_prompt_and_model(dataset, tmp_path, ref):
    a = get_or_make_note(ref, dataset, tmp_path, FakePlanner([GOOD]), prompt_version="v3")
    b = get_or_make_note(ref, dataset, tmp_path, FakePlanner([GOOD]), prompt_version="v2")
    c = get_or_make_note(ref, dataset, tmp_path, FakePlanner([GOOD], model="m2"), prompt_version="v3")
    assert len({a.key, b.key, c.key}) == 3


def test_blocked_pair_is_logged_not_a_trial(dataset, tmp_path):
    refs = [PairRef("demo_task", 7, 1, 2), PairRef("demo_task", 7, 1, 3)]
    pl = FakePlanner([GOOD] + [ConnectionError("x")] * 3)
    import cg.notes as n
    orig = n.time.sleep
    n.time.sleep = lambda s: None
    try:
        have = pregenerate_notes(refs, dataset, tmp_path / "notes", pl, prompt_version="v3",
                                 seed=0, cap=150, status_log=tmp_path / "status.jsonl", retries=2)
    finally:
        n.time.sleep = orig
    assert set(have) == {"demo_task/task7/f1-f2"}
    st = read_jsonl(tmp_path / "status.jsonl")
    assert [r["status"] for r in st] == ["ok", "blocked"]


def test_unknown_prompt_version(dataset, tmp_path, ref):
    with pytest.raises(ValueError):
        get_or_make_note(ref, dataset, tmp_path, FakePlanner([GOOD]), prompt_version="v9")


def test_too_short_note_fails(dataset, tmp_path, ref):
    with pytest.raises(NoteGenError):
        get_or_make_note(ref, dataset, tmp_path, FakePlanner(["ok"] * 3), prompt_version="v3",
                         retries=2, sleep=lambda s: None)


def test_concurrent_generation_first_writer_wins(dataset, tmp_path, ref):
    # two jobs both miss the cache and generate different notes for the same key
    import json
    from cg import notes as N
    other = GOOD + " Agent B appends only."
    class Racer(FakePlanner):
        def complete(self, prompt, seed, max_tokens=None):
            c = super().complete(prompt, seed, max_tokens)
            # simulate the other job finishing first, while we were waiting on the API
            key = getattr(self, "_key_path", None)
            if key:
                key.write_text(json.dumps({"note": other, "meta": {"winner": True}}))
            return c
    pl = Racer([GOOD])
    first = get_or_make_note(ref, dataset, tmp_path / "probe", FakePlanner([GOOD]), prompt_version="v3")
    pl._key_path = N.note_path(tmp_path / "notes", ref, first.key)
    pl._key_path.parent.mkdir(parents=True, exist_ok=True)
    rec = get_or_make_note(ref, dataset, tmp_path / "notes", pl, prompt_version="v3")
    assert rec.note == other                        # used the cached winner, not its own text
    assert json.loads(pl._key_path.read_text())["note"] == other
    assert not list((tmp_path / "notes").glob("*.tmp*"))
