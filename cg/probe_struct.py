"""Structural probe: predicted edit overlap from intended-edit declarations (no code run).

For each eligible pair and arm (no_note / note), ask the WORKER model, as agent A and as
agent B separately, which files and symbols it intends to create or modify for its feature.
Inputs are only feature.md (+ the frozen note in the note arm). Output per arm:
  pred_file_overlap   |files_A ∩ files_B| / |files_A ∪ files_B|   (Jaccard)
  pred_symbol_overlap same, over symbols
  pred_new_file_a/b   agent plans a NEW file (a common note instruction)
Selection score  STRUCT = overlap(no_note) - overlap(note)   (predicted overlap reduction)
Risk score       RISK   = overlap(no_note)

This is independent of cg.cpp (frozen protocol); it has its own cache and ledger.
Never reads coding outcomes. Never prints the key (CG_API_KEY env).

    python -m cg.probe_struct --pairs <cpp pairs.jsonl> --model glm-5-3-flash \
        --out artifacts/struct_glm_v1 [--limit N] [--k 2]
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, time, urllib.request
from pathlib import Path

API_BASE = "https://openai.rc.asu.edu/v1"
VERSION = "struct_v1"
SYSTEM = ("You are a senior engineer planning ONE feature in an existing repository. You will not "
          "write code now. Reply with JSON only: {\"files\": [paths you will create or modify], "
          "\"new_files\": [paths you will create], \"symbols\": [functions/classes/methods you will "
          "add or change, as `path::Name`], \"imports_touched\": [paths whose import block you edit]}. "
          "Be concrete and minimal; list only what your feature needs. Use repository-relative paths.")


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def norm_path(p):
    return re.sub(r"^\./", "", p.strip().strip("`'\"")).lower()


def norm_sym(s):
    s = s.strip().strip("`'\"").lower()
    return re.sub(r"\(.*\)$", "", s).split("::")[-1]


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if (a | b) else 0.0


class Client:
    def __init__(self, out: Path, model: str, settings: dict):
        self.out, self.model, self.settings = out, model, settings
        self.key = os.environ.get("CG_API_KEY")
        if not self.key:
            raise SystemExit("CG_API_KEY not set")
        (out / "cache").mkdir(parents=True, exist_ok=True)
        self.ledger = open(out / "requests.jsonl", "a")

    def complete(self, messages, logical, attempts=3):
        key = digest([VERSION, self.model, self.settings, messages, logical])
        cp = self.out / "cache" / f"{key}.json"
        if cp.exists():
            return json.load(open(cp))
        body = {"model": self.model, "messages": messages, **self.settings}
        last = None
        for attempt in range(attempts):
            t0 = time.time()
            rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "logical": logical, "attempt": attempt, "key": key}
            try:
                req = urllib.request.Request(API_BASE + "/chat/completions", data=json.dumps(body).encode(),
                                             headers={"Authorization": "Bearer " + self.key,
                                                      "Content-Type": "application/json", "x-obleth-boons": "off"})
                with urllib.request.urlopen(req, timeout=600) as resp:
                    data = json.load(resp)
                    rec["cost_header"] = resp.headers.get("x-litellm-response-cost")
                content = data["choices"][0]["message"].get("content")
                if not content:
                    raise ValueError("empty content (reasoning consumed the token budget?)")
                m = re.search(r"\{.*\}", content, re.S)
                if not m:
                    raise ValueError("no JSON object in content")
                parsed = json.loads(m.group(0))
                for k in ("files", "new_files", "symbols", "imports_touched"):
                    if not isinstance(parsed.get(k, []), list):
                        raise ValueError(f"{k} not a list")
                result = {"parsed": parsed, "raw": content, "usage": data.get("usage"),
                          "model": data.get("model"), "attempts": attempt + 1}
                rec.update(status="ok", wall_s=round(time.time() - t0, 1), usage=data.get("usage"))
                self.ledger.write(json.dumps(rec) + "\n"); self.ledger.flush()
                json.dump(result, open(cp, "w"))
                return result
            except Exception as e:  # noqa: BLE001
                last = f"{type(e).__name__}: {str(e)[:200]}"
                rec.update(status="error", error=last, wall_s=round(time.time() - t0, 1))
                self.ledger.write(json.dumps(rec) + "\n"); self.ledger.flush()
                time.sleep(5 * (attempt + 1))
        raise RuntimeError(f"failed after {attempts} attempts: {last}")


def probe_pair(pair, client, k):
    res = {"pair_id": pair["pair_id"], "repo": pair["repo"], "model": client.model, "k": k, "arms": {}}
    for arm in ("no_note", "note"):
        decl = {"A": [], "B": []}
        for agent in ("A", "B"):
            task = pair["task_a"] if agent == "A" else pair["task_b"]
            payload = {"assigned_agent": agent, "your_task": task}
            if arm == "note":
                payload["shared_note"] = pair["note"]
            for i in range(k):
                r = client.complete([{"role": "system", "content": SYSTEM},
                                     {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
                                    [pair["pair_id"], arm, agent, i])
                decl[agent].append(r["parsed"])
        fo, so, nf = [], [], {"A": 0, "B": 0}
        for da in decl["A"]:
            for db in decl["B"]:
                fo.append(jaccard(map(norm_path, da.get("files", [])), map(norm_path, db.get("files", []))))
                so.append(jaccard(map(norm_sym, da.get("symbols", [])), map(norm_sym, db.get("symbols", []))))
        for ag in ("A", "B"):
            nf[ag] = sum(bool(d.get("new_files")) for d in decl[ag]) / max(len(decl[ag]), 1)
        res["arms"][arm] = {"pred_file_overlap": sum(fo) / len(fo), "pred_symbol_overlap": sum(so) / len(so),
                            "pred_new_file_a": nf["A"], "pred_new_file_b": nf["B"],
                            "files_a": sorted({norm_path(p) for d in decl["A"] for p in d.get("files", [])}),
                            "files_b": sorted({norm_path(p) for d in decl["B"] for p in d.get("files", [])})}
    n, w = res["arms"]["no_note"], res["arms"]["note"]
    res["scores"] = {"struct": n["pred_file_overlap"] - w["pred_file_overlap"],
                     "struct_symbol": n["pred_symbol_overlap"] - w["pred_symbol_overlap"],
                     "risk": n["pred_file_overlap"], "note_overlap": w["pred_file_overlap"]}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", required=True); ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--k", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=1500)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    pairs = sorted((json.loads(l) for l in open(a.pairs) if l.strip()), key=lambda p: p["pair_id"])
    if a.limit:
        pairs = pairs[: a.limit]
    settings = {"temperature": 0.4, "max_tokens": a.max_tokens, "reasoning_effort": "low"}
    client = Client(out, a.model, settings)
    (out / "protocol.json").write_text(json.dumps({"version": VERSION, "system": SYSTEM, "settings": settings,
                                                   "model": a.model, "k": a.k}, indent=1))
    scored = 0
    with open(out / "scores.jsonl", "a") as f:
        done = {json.loads(l)["pair_id"] for l in open(out / "scores.jsonl")} if (out / "scores.jsonl").exists() else set()
        for p in pairs:
            if p["pair_id"] in done:
                continue
            try:
                r = probe_pair(p, client, a.k)
                f.write(json.dumps(r) + "\n"); f.flush(); scored += 1
                print("scored", p["pair_id"], r["scores"], flush=True)
            except Exception as e:  # noqa: BLE001
                print("unscored", p["pair_id"], e, flush=True)
    print("done", scored, "newly scored")


if __name__ == "__main__":
    main()
