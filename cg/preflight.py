"""Endpoint preflight: is this model really usable as a tool-calling worker?

    python -m cg.preflight --api-base https://openai.rc.asu.edu/v1 \
        --model glm-5-3-flash --reasoning-effort low \
        --header x-obleth-boons=off --out runs/preflight/glm.json
    python -m cg.preflight --api-base http://127.0.0.1:8123/v1 --model Qwen/... --wait 4200

Checks (exit 1 on the first failure, after writing the report):
  1. /v1/models lists the EXACT model id (snapshot saved, plus its metadata if any).
     --wait N polls for up to N seconds (local vLLM that is still loading). On
     timeout it FAILS; it does not fall through.
  2. Turn 1 with a `bash` tool: the model must return a tool call whose arguments
     parse as JSON and contain a command.
  3. Turn 2: we feed back a tool result containing a random token. The model must
     either call the tool again or answer, and its answer must contain the token.
     That shows it CONSUMED the tool result (multi-turn), not just that HTTP works.
  4. Records the response model id (drift detection), usage (including reasoning
     tokens when reported), finish reasons, latency, and all response headers.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import urllib.request
from pathlib import Path

from .agents import resolve_api_key

MAX_TURNS = 8
BASH_TOOL = {"type": "function", "function": {
    "name": "bash", "description": "Run a shell command in the repository and return its output.",
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                   "required": ["command"]}}}


def list_models(api_base: str, key: str, timeout: float = 30) -> dict:
    req = urllib.request.Request(api_base.rstrip("/") + "/models",
                                 headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_for_model(api_base: str, key: str, model: str, wait_s: int) -> tuple[bool, dict | None, str]:
    deadline = time.time() + max(0, wait_s)
    last_err = ""
    while True:
        try:
            data = list_models(api_base, key)
            ids = [m.get("id") for m in data.get("data", [])]
            if model in ids:
                return True, data, ""
            last_err = f"model {model!r} not in /models (have {ids[:20]})"
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
        if time.time() >= deadline:
            return False, None, last_err
        time.sleep(10)


def run(a) -> dict:
    from openai import OpenAI
    key = resolve_api_key(a.api_key_env)
    headers = dict(h.split("=", 1) for h in (a.header or []))
    rep: dict = {"api_base": a.api_base, "model": a.model, "reasoning_effort": a.reasoning_effort,
                 "sent_headers": headers, "checks": {}, "ok": False}

    ok, models, err = wait_for_model(a.api_base, key, a.model, a.wait)
    rep["checks"]["models"] = {"ok": ok, "error": err or None}
    if not ok:
        return rep
    rep["model_metadata"] = next((m for m in models.get("data", []) if m.get("id") == a.model), None)
    rep["models_snapshot_ids"] = [m.get("id") for m in models.get("data", [])]

    client = OpenAI(base_url=a.api_base, api_key=key, timeout=a.timeout, max_retries=2)
    extra_body = {"reasoning_effort": a.reasoning_effort} if a.reasoning_effort else None
    token = "CG-" + secrets.token_hex(4)
    msgs = [{"role": "system", "content": "You are a coding agent. Use the bash tool to inspect files."},
            {"role": "user", "content": "Read the file VERSION.txt in the current directory using the "
                                        "bash tool, then tell me exactly what it contains."}]

    def call(messages, turn):
        t0 = time.time()
        raw = client.chat.completions.with_raw_response.create(
            model=a.model, messages=messages, tools=[BASH_TOOL],
            tool_choice=a.tool_choice, temperature=0.0, max_tokens=a.max_tokens,
            extra_headers={**headers, "x-cg-trial": f"preflight-{turn}"}, extra_body=extra_body)
        resp = raw.parse()
        u = resp.usage
        det = getattr(u, "completion_tokens_details", None) if u else None
        rec = {"latency_s": round(time.time() - t0, 2), "response_model": resp.model,
               "finish_reason": resp.choices[0].finish_reason,
               "usage": {"prompt": getattr(u, "prompt_tokens", None),
                         "completion": getattr(u, "completion_tokens", None),
                         "reasoning": getattr(det, "reasoning_tokens", None) if det else None},
               "response_headers": {k: v for k, v in raw.headers.items() if k.lower() != "set-cookie"}}
        return resp, rec

    try:
        r1, rec1 = call(msgs, 1)
    except Exception as e:
        rep["checks"]["tool_call"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        return rep
    tcs = r1.choices[0].message.tool_calls or []
    args_ok, cmd = False, None
    if tcs:
        try:
            cmd = json.loads(tcs[0].function.arguments or "{}").get("command")
            args_ok = bool(cmd)
        except json.JSONDecodeError:
            pass
    rep["checks"]["tool_call"] = {"ok": bool(tcs) and args_ok, "n_tool_calls": len(tcs),
                                  "command": cmd, **rec1}
    if not rep["checks"]["tool_call"]["ok"]:
        rep["checks"]["tool_call"]["content"] = (r1.choices[0].message.content or "")[:500]
        return rep

    msgs.append({"role": "assistant", "content": r1.choices[0].message.content or "",
                 "tool_calls": [{"id": tcs[0].id, "type": "function",
                                 "function": {"name": "bash", "arguments": tcs[0].function.arguments}}]})
    msgs.append({"role": "tool", "tool_call_id": tcs[0].id, "content": f"{token}\n"})
    answer, rec2, extra_calls, extra_cmds = "", None, 0, []
    # Agents legitimately re-check before answering (DeepSeek re-reads files), so allow
    # up to MAX_TURNS. The pass condition is unchanged: the final answer must contain
    # the token that only the tool result supplied.
    for turn in range(2, 2 + MAX_TURNS):
        try:
            r2, rec2 = call(msgs, turn)
        except Exception as e:
            rep["checks"]["multi_turn"] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            return rep
        m2 = r2.choices[0].message
        if m2.tool_calls:
            extra_calls += 1
            extra_cmds += [t.function.arguments[:120] for t in m2.tool_calls]
            msgs.append({"role": "assistant", "content": m2.content or "", "tool_calls": [
                {"id": t.id, "type": "function", "function": {"name": "bash", "arguments": t.function.arguments}}
                for t in m2.tool_calls]})
            for t in m2.tool_calls:
                msgs.append({"role": "tool", "tool_call_id": t.id, "content": f"{token}\n"})
            continue
        answer = m2.content or ""
        break
    rep["checks"]["multi_turn"] = {"ok": token in answer, "token": token, "extra_tool_calls": extra_calls,
                                   "extra_commands": extra_cmds,
                                   "answer": answer[:300], **(rec2 or {})}
    drift = {rec1["response_model"], (rec2 or {}).get("response_model")} - {None}
    rep["response_models"] = sorted(drift)
    rep["ok"] = all(c.get("ok") for c in rep["checks"].values())
    return rep


def apply_config(a) -> None:
    """Fill unset args from a profile: the SAME model id, reasoning effort, headers,
    and tool_choice the trials will use, so preflight tests the real configuration."""
    import os
    import yaml
    from .run_experiment import load_config
    c = load_config(a.from_config)
    sect = c["model"] if a.role == "worker" else c["planner"]
    a.model = a.model or sect["name"]
    a.api_base = a.api_base or (os.environ.get("CG_API_BASE") if a.role == "worker"
                                else os.environ.get("CG_PLANNER_API_BASE")) or sect["api_base"]
    a.reasoning_effort = a.reasoning_effort or sect.get("reasoning_effort")
    a.header = (a.header or []) + [f"{k}={v}" for k, v in (sect.get("extra_headers") or {}).items()]
    if a.role == "worker" and c["model"].get("agent_config"):
        p = c["model"]["agent_config"]
        ac = yaml.safe_load(open(os.path.expandvars(p))) or {}
        kw = ((ac.get("config") or ac).get("model") or {}).get("model_kwargs") or {}
        if kw.get("tool_choice"):
            a.tool_choice = kw["tool_choice"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-config", help="take model/effort/headers/tool_choice from a profile")
    ap.add_argument("--role", choices=("worker", "planner"), default="worker")
    ap.add_argument("--api-base")
    ap.add_argument("--model")
    ap.add_argument("--api-key-env", default="CG_API_KEY")
    ap.add_argument("--reasoning-effort", default=None)
    ap.add_argument("--header", action="append", help="K=V header to send (repeatable)")
    ap.add_argument("--tool-choice", default="auto", help="auto | required")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--wait", type=int, default=0, help="poll /models up to N seconds")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.from_config:
        apply_config(a)
    if not (a.api_base and a.model):
        ap.error("--api-base and --model are required (or use --from-config)")
    rep = run(a)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    for name, c in rep["checks"].items():
        print(f"  {'PASS' if c.get('ok') else 'FAIL'}  {name}  "
              f"{c.get('error') or c.get('command') or c.get('answer', '')!s:.120}")
    print(f"preflight {'OK' if rep['ok'] else 'FAILED'} -> {a.out}")
    sys.exit(0 if rep["ok"] else 1)


if __name__ == "__main__":
    main()
