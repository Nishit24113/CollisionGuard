"""List which ASU Air models each API key can see. Read-only, no completions, no cost.

    python -m cg.air_inventory ~/.config/collisionguard/air_keys --out experiments/air_inventory.json

Keys file: one key per line, optionally labelled; blank lines and # comments ignored.
    key1  sk-xxxxxxxx
    key2  sk-yyyyyyyy
Keys are NEVER printed or written. Each key is identified by its label plus a short
sha256 fingerprint, so a key can be matched to its results without exposing it.
Only GET /v1/models is called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "https://openai.rc.asu.edu/v1"


def read_env(path: Path) -> dict[str, str]:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip().removeprefix("export ").strip()] = v.strip().strip('"').strip("'")
    return env


def read_keys(path: Path) -> list[tuple[str, str]]:
    """Accepts `label key` lines OR an env file (NAME=value). In env form every
    variable whose name contains API_KEY is a key, labelled by its name."""
    env = read_env(path)
    if env:
        return [(k, v) for k, v in env.items() if "API_KEY" in k and v]
    mode = path.stat().st_mode
    if mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(f"!! {path} is readable by group/others; run: chmod 600 {path}", file=sys.stderr)
    out = []
    for i, line in enumerate(path.read_text().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        label, key = (parts[0], parts[1]) if len(parts) >= 2 else (f"key{i}", parts[0])
        out.append((label, key))
    return out


def fp(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:8]


def models_for(key: str, base: str) -> tuple[int | None, list[dict], str | None]:
    req = urllib.request.Request(base.rstrip("/") + "/models",
                                 headers={"Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read()).get("data", []), None
    except urllib.error.HTTPError as e:
        return e.code, [], f"HTTP {e.code}"
    except Exception as e:
        return None, [], f"{type(e).__name__}: {e}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("keys_file")
    ap.add_argument("--base", default=BASE, help="default: VOYAGER_BASE_URL from the file, else Air")
    ap.add_argument("--out", default="experiments/air_inventory.json")
    a = ap.parse_args()
    kp = Path(os.path.expanduser(a.keys_file))
    keys = read_keys(kp)
    base_env = read_env(kp).get("VOYAGER_BASE_URL")
    if base_env and a.base == BASE:
        a.base = base_env
    print(f"base: {a.base}  keys: {len(keys)}")
    report = {"base": a.base, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "keys": []}
    all_ids: dict[str, list[str]] = {}
    for label, key in keys:
        status, data, err = models_for(key, a.base)
        ids = sorted(m.get("id") for m in data if m.get("id"))
        report["keys"].append({"label": label, "fingerprint": fp(key), "status": status,
                               "error": err, "n_models": len(ids), "models": ids,
                               "metadata": data})          # full metadata (no secrets in it)
        for m in ids:
            all_ids.setdefault(m, []).append(label)
        print(f"{label:10} fp={fp(key)}  {err or 'OK'}  {len(ids)} models")
    print(f"\n{'model id':45} keys with access")
    for m in sorted(all_ids):
        print(f"{m:45} {len(all_ids[m])}/{len(keys)}  {','.join(all_ids[m])}")
    report["model_access"] = all_ids
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(report, indent=2))
    print(f"\nwrote {a.out} (no keys in it)")


if __name__ == "__main__":
    main()
