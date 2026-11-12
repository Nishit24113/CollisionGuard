"""Audit recording-proxy logs: did the configured worker/planner settings reach Air?

    python -m cg.proxy_audit runs/<experiment_dir>     # reads <exp>/proxy/*.jsonl

For the experiment's configured reasoning_effort / seed / extra headers, reports the
fraction of chat requests that actually carried each one. Also reports the distinct
response model ids (drift), HTTP status counts, latency quantiles, and token totals
(including reasoning tokens where reported). Exits 1 if any configured setting is
missing from ANY worker request, or if more than one response model id appears.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from .schema import read_jsonl


def audit(exp: Path) -> tuple[dict, list[str]]:
    ident = json.loads((exp / "identity.json").read_text())["identity"]
    ws = ident.get("worker_sampling") or {}
    recs = [r for f in sorted((exp / "proxy").glob("*.jsonl")) for r in read_jsonl(f)
            if (r.get("path") or "").endswith("/chat/completions")]
    worker = [r for r in recs if r.get("trial") not in (None, "planner")
              and not str(r.get("trial")).startswith("preflight")]
    planner = [r for r in recs if r.get("trial") == "planner"]
    problems: list[str] = []
    out: dict = {"chat_requests": len(recs), "worker_requests": len(worker),
                 "planner_requests": len(planner)}

    def frac(rows, pred):
        return f"{sum(1 for r in rows if pred(r))}/{len(rows)}"

    checks = {}
    if ws.get("reasoning_effort"):
        want = ws["reasoning_effort"]
        p = lambda r: (r.get("request") or {}).get("reasoning_effort") == want
        checks["worker reasoning_effort=" + want] = (frac(worker, p), all(map(p, worker)))
    if ws.get("seed_control", True):
        p = lambda r: "seed" in (r.get("request") or {})
        checks["worker seed sent"] = (frac(worker, p), all(map(p, worker)))
    for h, v in (ws.get("extra_headers") or {}).items():
        p = lambda r, h=h, v=v: {k.lower(): x for k, x in (r.get("sent_obleth_headers") or {}).items()}.get(h.lower()) == str(v)
        checks[f"worker header {h}={v}"] = (frac(worker, p), all(map(p, worker)))
    if ident.get("worker_strip_reasoning_history"):
        p = lambda r: (r.get("request") or {}).get("n_reasoning_history") == 0
        checks["worker reasoning history stripped"] = (frac(worker, p), all(map(p, worker)))
    pl = ident.get("planner") or {}
    if pl.get("reasoning_effort") and planner:
        p = lambda r: (r.get("request") or {}).get("reasoning_effort") == pl["reasoning_effort"]
        checks["planner reasoning_effort"] = (frac(planner, p), all(map(p, planner)))
    out["checks"] = {k: v[0] for k, v in checks.items()}
    for k, (f, ok) in checks.items():
        if worker and not ok:
            problems.append(f"{k}: only {f} requests")

    models = Counter((r.get("response") or {}).get("model") for r in worker if r.get("status") == 200)
    out["response_models"] = dict(models)
    if len([m for m in models if m]) > 1:
        problems.append(f"multiple response model ids (drift?): {dict(models)}")
    out["status"] = dict(Counter(r.get("status") for r in recs))
    lats = sorted(r.get("latency_s") or 0 for r in worker)
    if lats:
        q = lambda x: lats[min(len(lats) - 1, int(x * len(lats)))]
        out["worker_latency_s"] = {"p50": q(.5), "p90": q(.9), "max": lats[-1]}
    tok = Counter()
    for r in worker:
        u = (r.get("response") or {}).get("usage") or {}
        tok["prompt"] += u.get("prompt_tokens") or 0
        tok["completion"] += u.get("completion_tokens") or 0
        tok["reasoning"] += ((u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0)
    out["worker_tokens"] = dict(tok)
    out["observed_request_keys"] = sorted({k for r in worker for k in ((r.get("request") or {}).get("other_keys") or [])})
    return out, problems


def main() -> None:
    exp = Path(sys.argv[1])
    out, problems = audit(exp)
    print(json.dumps(out, indent=2))
    for p in problems:
        print("!!", p)
    print("PROXY AUDIT", "OK" if not problems else "FAILED")
    sys.exit(0 if not problems else 1)


if __name__ == "__main__":
    main()
