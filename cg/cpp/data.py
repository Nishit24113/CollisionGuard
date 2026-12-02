"""Input preparation and strict outcome import. No model calls live here."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re


def digest(value) -> str:
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if line.strip():
                try:
                    yield json.loads(line)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"{path}:{number}: invalid JSON") from exc


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


@dataclass(frozen=True)
class PairInput:
    pair_id: str
    repo: str
    task_a: str
    task_b: str
    note: str
    worker_model: str
    baseline_protocol: str
    source_revision: str

    def __post_init__(self):
        for key, value in asdict(self).items():
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{self.pair_id}: {key} must be a nonempty string")
        if len(self.note.split()) > 150:
            raise ValueError(f"{self.pair_id}: cached note exceeds 150 words; do not truncate/rewrite the treatment")

    @property
    def input_hash(self):
        return digest(asdict(self))

    @property
    def note_hash(self):
        return digest(self.note)

    def to_dict(self):
        return {**asdict(self), "input_hash": self.input_hash, "note_hash": self.note_hash}


def load_pairs(path):
    result = []
    seen = set()
    fields = set(PairInput.__dataclass_fields__)
    for record in read_jsonl(path):
        if set(record) - fields - {"input_hash", "note_hash"}:
            raise ValueError("Pair manifest contains unsupported fields; keep outcomes out of scoring inputs")
        pair = PairInput(**{k: record[k] for k in fields})
        if pair.pair_id in seen:
            raise ValueError(f"Duplicate pair: {pair.pair_id}")
        if record.get("input_hash", pair.input_hash) != pair.input_hash or record.get("note_hash", pair.note_hash) != pair.note_hash:
            raise ValueError(f"Input/note hash mismatch: {pair.pair_id}")
        seen.add(pair.pair_id)
        result.append(pair)
    if not result:
        raise ValueError("Empty pair manifest")
    if len({(p.worker_model, p.baseline_protocol, p.source_revision) for p in result}) != 1:
        raise ValueError("One manifest must describe one worker/protocol/dataset revision")
    return sorted(result, key=lambda p: p.pair_id)


INFRA_ERRORS = ("trial_timeout", "no_eval_json", "note_gen_failed", "startup_failed", "transport_exhausted", "argument list too long")
APPLIED = {"applied", "success"}


def strict_from_evidence(row, extra):
    applied = extra.get("apply_status", row.get("apply_status"))
    if not isinstance(applied, dict) or set(applied) != {"agent1", "agent2"}:
        raise ValueError("Missing patch-application evidence; cannot trust upstream success")
    merge_strategy = extra.get("merge_strategy", row.get("merge_strategy"))
    if merge_strategy not in {"raw", "naive"}:
        raise ValueError(f"Non-raw or unknown merge procedure: {merge_strategy!r}")
    values = [row.get(k) for k in ("merged_clean", "tests_a_pass", "tests_b_pass")]
    if not all(isinstance(v, bool) for v in values):
        raise ValueError("Incomplete merge/test evidence")
    return all(str(applied[k]).lower() in APPLIED for k in ("agent1", "agent2")) and all(values)


def normalize_trial(row, declared_protocol=None):
    """Recompute strict success; upstream both_passed/success alone is insufficient."""
    model = row.get("worker_model") or row.get("model")
    pair_id = row.get("pair_id")
    arm = row.get("condition")
    if arm == "none":
        arm = "no_note"
    if not model or not pair_id or arm not in {"no_note", "note"}:
        raise ValueError("Trial requires exact model, pair_id and no_note/note condition")
    rep = row.get("rep")
    if not isinstance(rep, int) or isinstance(rep, bool) or rep < 0:
        raise ValueError(f"{pair_id}: invalid repetition")
    extra = row.get("extra") or {}
    protocol = row.get("baseline_protocol") or extra.get("baseline_protocol") or declared_protocol
    if not protocol:
        raise ValueError("Supply an explicit baseline protocol identity; do not mix cells")
    error = str(row.get("error") or extra.get("failure") or "")
    explicit_status = row.get("evaluation_status")
    if explicit_status not in {None, "valid", "missing", "pending"}:
        raise ValueError(f"{pair_id}: unknown evaluation_status")
    infra = any(text in error.lower() for text in INFRA_ERRORS)
    status = explicit_status or ("missing" if infra else "valid")
    if explicit_status == "valid" and infra:
        raise ValueError(f"{pair_id}: infrastructure failure cannot be a valid coding outcome")
    note = row.get("note")
    note_hash = row.get("note_hash") or extra.get("note_hash")
    if isinstance(note, str) and note:
        if note_hash and note_hash != digest(note):
            raise ValueError(f"{pair_id}: embedded note/hash disagree")
        note_hash = digest(note)
    if status != "valid":
        success = None
    elif "strict_success" in row:
        if not isinstance(row["strict_success"], bool):
            raise ValueError("strict_success must be boolean")
        success = row["strict_success"]
        if "apply_status" in row or "apply_status" in extra:
            if success != strict_from_evidence(row, extra):
                raise ValueError(f"{pair_id}: strict_success contradicts patch/merge/test evidence")
    else:
        success = strict_from_evidence(row, extra)
    # Legacy zeros are NOT reliable usage measurements. Import a usage ledger
    # explicitly when available; current probe accounting is collected separately.
    return {"pair_id": pair_id, "repo": row.get("repo") or pair_id.split("/")[0],
            "worker_model": model, "baseline_protocol": protocol, "condition": arm,
            "rep": rep, "evaluation_status": status, "strict_success": success,
            "note_hash": note_hash if arm == "note" else None,
            "error": error or None}


def import_trials(paths, model, protocol):
    rows, embedded_notes, seen = [], defaultdict(set), {}
    for path in paths:
        for raw in read_jsonl(path):
            raw_model = raw.get("worker_model") or raw.get("model")
            if raw_model != model:
                continue
            row = normalize_trial(raw, protocol)
            if row["baseline_protocol"] != protocol:
                raise ValueError("Selected trial has a different protocol identity")
            key = row["pair_id"], row["condition"], row["rep"]
            if key in seen:
                if seen[key] != row:
                    raise ValueError(f"Conflicting duplicate trial: {key}; resolve attempt ledgers explicitly")
                continue
            seen[key] = row
            rows.append(row)
            if row["condition"] == "note" and isinstance(raw.get("note"), str) and raw["note"]:
                embedded_notes[row["pair_id"]].add(raw["note"])
    if not rows:
        raise ValueError(f"No trials found for exact model {model!r}")
    if any(len(notes) > 1 for notes in embedded_notes.values()):
        raise ValueError("Multiple note treatments for the same pair; separate protocols before replay")
    return rows, embedded_notes


def audit_trials(paths, model, protocol):
    rows, notes = import_trials(paths, model, protocol)
    eligible = [r for r in rows if "typst" not in r["repo"].lower()]
    by_arm = {}
    for arm in ("no_note", "note"):
        arm_rows = [r for r in eligible if r["condition"] == arm]
        valid = sum(r["evaluation_status"] == "valid" for r in arm_rows)
        successes = sum(r["strict_success"] is True for r in arm_rows)
        by_arm[arm] = {"valid": valid, "strict_successes": successes,
                       "missing": sum(r["evaluation_status"] == "missing" for r in arm_rows),
                       "pending": sum(r["evaluation_status"] == "pending" for r in arm_rows),
                       "strict_success_rate": successes/valid if valid else None}
    return {"kind": "baseline_data_audit", "worker_model": model, "baseline_protocol": protocol,
            "source_files": [str(x) for x in paths], "rows": len(rows),
            "excluded_typst_trials": len(rows) - len(eligible),
            "eligible_trials": len(eligible),
            "evaluation_status": dict(Counter(r["evaluation_status"] for r in eligible)),
            "strict_successes": sum(r["strict_success"] is True for r in eligible),
            "by_condition": by_arm,
            "pairs": len({r["pair_id"] for r in eligible}), "pairs_with_embedded_notes": len(notes),
            "new_cpp_results": False}


def prepare(dataset_root, subset_file, paths, model, protocol, revision, out, notes_dir=None, trust_cache=False):
    root, out = Path(dataset_root), Path(out)
    entries = json.loads(Path(subset_file).read_text(encoding="utf-8"))
    if isinstance(entries, dict):
        entries = entries.get("tasks") or entries.get("data")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Subset must contain a nonempty list of tasks")
    rows, notes = import_trials(paths, model, protocol)
    pairs = []
    for entry in entries:
        repo = entry["repo"]
        if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo) or repo in {".", ".."}:
            raise ValueError("Repository must be a single dataset directory name")
        task = int(entry["task_id"])
        if task < 0:
            raise ValueError("Task ids must be nonnegative")
        if "typst" in repo.lower():
            continue
        for a, b in entry["pairs"]:
            a, b = int(a), int(b)
            if min(a, b) < 0 or a == b:
                raise ValueError("Feature ids must be distinct and nonnegative")
            pair_id = f"{repo}/task{task}/f{a}-f{b}"
            choices = notes.get(pair_id, set())
            if choices:
                note = next(iter(choices))
            else:
                if not notes_dir:
                    raise ValueError(f"{pair_id}: original cached note unavailable; never generate a replacement for replay")
                note = (Path(notes_dir)/(pair_id.replace("/", "__")+".txt")).read_text(encoding="utf-8")
            pair = PairInput(pair_id, repo,
                (root/repo/f"task{task}"/f"feature{a}"/"feature.md").read_text(encoding="utf-8"),
                (root/repo/f"task{task}"/f"feature{b}"/"feature.md").read_text(encoding="utf-8"),
                note, model, protocol, revision)
            pairs.append(pair)
    if len({p.pair_id for p in pairs}) != 46 or len(pairs) != 46:
        raise ValueError("Primary flash protocol requires exactly 46 unique eligible pairs")
    mapping = {p.pair_id: p for p in pairs}
    normalized, declared = [], 0
    for row in rows:
        if "typst" in row["repo"].lower():
            continue
        if row["pair_id"] not in mapping:
            raise ValueError(f"Unexpected eligible trial: {row['pair_id']}")
        pair = mapping[row["pair_id"]]
        if row["repo"] != pair.repo or row["rep"] not in {0, 1, 2}:
            raise ValueError("Trial repository/repetition does not match the frozen flash protocol")
        if row["condition"] == "note" and row["evaluation_status"] == "valid":
            if row["note_hash"] is None:
                if not trust_cache:
                    raise ValueError("Valid note trial lacks note identity; export hashes or explicitly declare --trust-note-cache")
                row["note_hash"] = pair.note_hash
                declared += 1
            if row["note_hash"] != pair.note_hash:
                raise ValueError(f"Treatment mismatch for {pair.pair_id}")
        normalized.append({**row, "input_hash": pair.input_hash})
    write_jsonl(out/"pairs.jsonl", [p.to_dict() for p in sorted(pairs,key=lambda p:p.pair_id)])
    write_jsonl(out/"trials.jsonl", sorted(normalized,key=lambda r:(r["pair_id"],r["condition"],r["rep"])))
    report = {"worker_model":model,"baseline_protocol":protocol,"source_revision":revision,
              "manifest_hash":digest([p.to_dict() for p in sorted(pairs,key=lambda p:p.pair_id)]),
              "subset_hash":digest(Path(subset_file).read_text()),"eligible_pairs":46,
              "eligible_trial_records":len(normalized),"declared_note_identity_trials":declared,
              "identity_note":"Note hashes checked; baseline protocol and dataset revision are user-declared provenance, not independently verified remote config hashes."}
    write_json(out/"preparation.json", report)
    return report
