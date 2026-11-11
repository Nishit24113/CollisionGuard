#!/usr/bin/env python3
"""Mechanism analysis from existing trajectories (no API calls).

    python scripts/adherence.py experiments/<cell>__<hash> [more cells...]

For every valid trial, parse both agents' patches and the note (note arm) and compute:
  files_a, files_b          files each agent touched (from `diff --git` headers)
  shared_files              files both touched
  hunk_overlap              both agents edited overlapping base-line ranges (+/-3 lines)
  forbid_a / forbid_b       agent touched a file the note assigns EXCLUSIVELY to the other agent
  adhere_both               note arm only: neither agent violated the file partition
Then per cell: conflict rate by overlap, overlap by condition, adherence rate, success given
adherence. Writes results/adherence_<cell>.md and results/adherence_<cell>.jsonl.

Scope: file-level partition only. A note that partitions by function inside one shared
file (common for click/pillow) is scored as "shared file allowed", so adherence here is a
lower bound on violations, not a full measure. Hunk overlap captures the inside-file case.
"""
import json, re, sys, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE_RE = re.compile(r"`([^`\s]+?)`")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def looks_like_path(tok):
    tok = tok.strip().rstrip(":,.")
    if " " in tok or tok.endswith("()") or tok.startswith("-"):
        return None
    if "/" in tok or re.search(r"\.(py|go|rs|js|ts|md|toml|txt|cfg|ini|yaml|yml|json)$", tok):
        return tok.lstrip("./")
    return None


def note_sections(note):
    """Split a note into agent-A, agent-B and shared text (lowercased markers)."""
    text = note.replace("**", "")
    idx = [(m.start(), m.group(1).upper()) for m in re.finditer(r"Agent\s+([AB])\b[^:]*:", text)]
    secs = {"A": "", "B": "", "S": ""}
    if not idx:
        secs["S"] = text
        return secs
    secs["S"] += text[: idx[0][0]]
    bounds = idx + [(len(text), None)]
    for (s, who), (e, _) in zip(bounds, bounds[1:]):
        chunk = text[s:e]
        # a "Rules"/"Shared" heading inside the chunk ends the agent-specific part
        m = re.search(r"\n\s*(Rules|Shared|Both agents|General)\b", chunk)
        if m:
            secs[who] += chunk[: m.start()]
            secs["S"] += chunk[m.start():]
        else:
            secs[who] += chunk
    return secs


def assigned_files(note):
    secs = note_sections(note)
    f = {k: {p for p in (looks_like_path(t) for t in FILE_RE.findall(v)) if p} for k, v in secs.items()}
    excl_a = f["A"] - f["B"] - f["S"]
    excl_b = f["B"] - f["A"] - f["S"]
    return excl_a, excl_b, f


def parse_patch(path):
    files, hunks = set(), collections.defaultdict(list)
    cur = None
    if not path.exists():
        return files, hunks
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("diff --git"):
            parts = line.split()
            cur = parts[-1][2:] if parts[-1].startswith("b/") else parts[-1]
            files.add(cur)
        elif line.startswith("@@") and cur:
            m = HUNK_RE.match(line)
            if m:
                a, n = int(m.group(1)), int(m.group(2) or 1)
                hunks[cur].append((a, a + max(n, 1)))
    return files, hunks


def hunks_overlap(ha, hb, slack=3):
    for f in set(ha) & set(hb):
        for s1, e1 in ha[f]:
            for s2, e2 in hb[f]:
                if s1 - slack <= e2 and s2 - slack <= e1:
                    return True
    return False


def analyse(cell):
    rows = [json.loads(l) for l in open(cell / "dataset.jsonl") if l.strip()]
    out = []
    for r in rows:
        if r["status"] != "ok" or r["repo"].startswith("typst"):
            continue
        ep = Path((r.get("extra") or {}).get("eval_path", ""))
        d = ep.parent
        fa, fb = (r.get("extra") or {}).get("feature_ids") or [None, None]
        if fa is None:
            m = re.search(r"f(\d+)-f(\d+)$", r["pair_id"]); fa, fb = int(m.group(1)), int(m.group(2))
        files_a, hunks_a = parse_patch(d / f"agent{fa}.patch")
        files_b, hunks_b = parse_patch(d / f"agent{fb}.patch")
        rec = {"pair_id": r["pair_id"], "repo": r["repo"], "condition": r["condition"], "rep": r["rep"],
               "success": bool(r["success"]), "conflict": bool(r.get("textual_conflict")),
               "merged_clean": bool(r.get("merged_clean")),
               "n_files_a": len(files_a), "n_files_b": len(files_b),
               "shared_files": sorted(files_a & files_b),
               "hunk_overlap": hunks_overlap(hunks_a, hunks_b),
               "forbid_a": None, "forbid_b": None, "adhere_both": None, "note_partitions_files": None}
        if r["condition"] == "note" and r.get("note"):
            excl_a, excl_b, _ = assigned_files(r["note"])
            rec["note_partitions_files"] = bool(excl_a or excl_b)
            va = sorted(files_a & excl_b)   # A touched B-only files
            vb = sorted(files_b & excl_a)
            rec["forbid_a"], rec["forbid_b"] = va, vb
            rec["adhere_both"] = not va and not vb
        out.append(rec)
    return out


def pct(n, d):
    return f"{100*n/d:.1f}% ({n}/{d})" if d else "-"


def report(cell, recs):
    L = [f"# Mechanism analysis: {cell.name}", "",
         f"{len(recs)} valid eligible trials. File-level partition adherence is a lower bound on violations (see script docstring).", ""]
    L += ["## 1. Does the note reduce edit overlap?", "", "| Condition | Trials | Both touch a shared file | Overlapping hunks | Raw conflict | Strict success |", "|---|---|---|---|---|---|"]
    for c in ("no_note", "note"):
        s = [x for x in recs if x["condition"] == c]
        L.append(f"| {c} | {len(s)} | {pct(sum(bool(x['shared_files']) for x in s), len(s))} | {pct(sum(x['hunk_overlap'] for x in s), len(s))} | {pct(sum(x['conflict'] for x in s), len(s))} | {pct(sum(x['success'] for x in s), len(s))} |")
    L += ["", "## 2. Overlap -> conflict (both conditions pooled)", "", "| Edit overlap | Trials | Raw conflict | Strict success |", "|---|---|---|---|"]
    for name, pred in [("no shared file", lambda x: not x["shared_files"]), ("shared file, no overlapping hunks", lambda x: x["shared_files"] and not x["hunk_overlap"]), ("overlapping hunks", lambda x: x["hunk_overlap"])]:
        s = [x for x in recs if pred(x)]
        L.append(f"| {name} | {len(s)} | {pct(sum(x['conflict'] for x in s), len(s))} | {pct(sum(x['success'] for x in s), len(s))} |")
    notes = [x for x in recs if x["condition"] == "note"]
    part = [x for x in notes if x["note_partitions_files"]]
    L += ["", "## 3. Do agents obey the note's file partition? (note arm)", "",
          f"Notes that assign at least one file exclusively to one agent: {pct(len(part), len(notes))} of note trials.", "",
          "| | Trials | Both adhere | A violated | B violated |", "|---|---|---|---|---|",
          f"| trials with a file partition | {len(part)} | {pct(sum(x['adhere_both'] for x in part), len(part))} | {pct(sum(bool(x['forbid_a']) for x in part), len(part))} | {pct(sum(bool(x['forbid_b']) for x in part), len(part))} |",
          "", "| Adherence | Trials | Raw conflict | Clean merge | Strict success |", "|---|---|---|---|---|"]
    for name, pred in [("both adhere", lambda x: x["adhere_both"]), ("at least one violation", lambda x: not x["adhere_both"])]:
        s = [x for x in part if pred(x)]
        L.append(f"| {name} | {len(s)} | {pct(sum(x['conflict'] for x in s), len(s))} | {pct(sum(x['merged_clean'] for x in s), len(s))} | {pct(sum(x['success'] for x in s), len(s))} |")
    L += ["", "## 4. Per repository (note arm): adherence and success", "", "| Repository | Note trials w/ partition | Both adhere | Success |", "|---|---|---|---|"]
    for repo in sorted({x["repo"] for x in recs}):
        s = [x for x in part if x["repo"] == repo]
        if s:
            L.append(f"| {repo} | {len(s)} | {pct(sum(x['adhere_both'] for x in s), len(s))} | {pct(sum(x['success'] for x in s), len(s))} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        cell = Path(arg)
        recs = analyse(cell)
        (ROOT / "results").mkdir(exist_ok=True)
        with open(ROOT / "results" / f"adherence_{cell.name}.jsonl", "w") as f:
            for x in recs:
                f.write(json.dumps(x) + "\n")
        md = report(cell, recs)
        (ROOT / "results" / f"adherence_{cell.name}.md").write_text(md)
        print(md)
