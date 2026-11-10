"""Recording pass-through proxy for an OpenAI-compatible endpoint (ASU Air).

    python -m cg.record_proxy --upstream https://openai.rc.asu.edu/v1 --port 18080 \
        --log runs/<exp>/proxy_<job>.jsonl
    # then point workers + planner at http://127.0.0.1:18080/v1

WHY: a harness can accept a setting (reasoning_effort, seed, add-on header) and then
silently drop it (litellm drop_params=true does exactly that). The only reliable check
is what actually goes over the wire. For every request this logs one JSON line with:
  - trial tag (x-cg-trial header; stripped before forwarding)
  - the SENT body's control fields: model, reasoning_effort, temperature, seed,
    max_tokens, tool_choice, tool names, message count, any other top-level keys
  - which x-obleth-* headers were sent
  - upstream status, latency, ALL response headers (minus cookies), the response
    model id, and usage (including reasoning tokens when reported)
The Authorization header is forwarded but NEVER logged.

Streaming responses (text/event-stream) are relayed chunk by chunk. For those, usage
is recorded only if the final chunk carries it.
"""
from __future__ import annotations

import argparse
import http.client
import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CONTROL_FIELDS = ("model", "reasoning_effort", "reasoning", "temperature", "top_p", "seed",
                  "max_tokens", "max_completion_tokens", "tool_choice", "stream", "n")
HOP = {"host", "content-length", "connection", "keep-alive", "transfer-encoding",
       "proxy-connection", "accept-encoding"}
_lock = threading.Lock()


REASONING_KEYS = ("reasoning_content", "reasoning", "thinking_blocks", "provider_specific_fields")


def summarize_request(body: bytes) -> dict:
    try:
        d = json.loads(body or b"{}")
    except json.JSONDecodeError:
        return {"unparsed_bytes": len(body or b"")}
    if not isinstance(d, dict):
        return {"non_object": True}
    out = {k: d.get(k) for k in CONTROL_FIELDS if k in d}
    out["n_messages"] = len(d.get("messages") or [])
    # earlier assistant turns that still carry the model's reasoning (see strip_reasoning_history)
    out["n_reasoning_history"] = sum(1 for m in (d.get("messages") or [])
                                     if isinstance(m, dict) and m.get("role") == "assistant"
                                     and any(m.get(k) for k in REASONING_KEYS))
    out["tools"] = [((t.get("function") or {}).get("name")) for t in (d.get("tools") or [])]
    out["other_keys"] = sorted(k for k in d if k not in CONTROL_FIELDS
                               and k not in ("messages", "tools"))
    return out


def summarize_response(body: bytes) -> dict:
    try:
        d = json.loads(body or b"{}")
    except json.JSONDecodeError:
        return {"unparsed_bytes": len(body or b"")}
    if not isinstance(d, dict):
        return {}
    out = {"model": d.get("model"), "usage": d.get("usage"), "error": d.get("error")}
    ch = (d.get("choices") or [{}])[0] if d.get("choices") else {}
    if ch:
        msg = ch.get("message") or {}
        out["finish_reason"] = ch.get("finish_reason")
        out["n_tool_calls"] = len(msg.get("tool_calls") or [])
        out["content_chars"] = len(msg.get("content") or "")
    return out


def make_handler(upstream: str, log_path: str, timeout: float):
    up = urllib.parse.urlsplit(upstream.rstrip("/"))
    base_path = up.path                     # e.g. /v1

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):          # quiet
            pass

        def _forward(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else b""
            trial = self.headers.get("x-cg-trial")
            # client calls http://proxy/v1/chat/completions -> upstream base + suffix
            path = self.path
            if path.startswith("/v1"):
                path = path[3:]
            target = base_path + path
            fwd = {k: v for k, v in self.headers.items()
                   if k.lower() not in HOP and k.lower() != "x-cg-trial"}
            sent_obleth = {k: v for k, v in fwd.items() if k.lower().startswith("x-obleth")}
            conn_cls = http.client.HTTPSConnection if up.scheme == "https" else http.client.HTTPConnection
            t0 = time.time()
            rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "trial": trial,
                   "method": self.command, "path": target,
                   "request": summarize_request(body) if body else None,
                   "sent_obleth_headers": sent_obleth}
            try:
                conn = conn_cls(up.hostname, up.port, timeout=timeout)
                conn.request(self.command, target, body=body or None, headers=fwd)
                resp = conn.getresponse()
                headers = [(k, v) for k, v in resp.getheaders()
                           if k.lower() not in HOP and k.lower() != "set-cookie"]
                streaming = "text/event-stream" in (resp.getheader("Content-Type") or "")
                self.send_response(resp.status)
                for k, v in headers:
                    self.send_header(k, v)
                if streaming:
                    self.send_header("Transfer-Encoding", "chunked")
                    self.end_headers()
                    last = b""
                    while True:
                        chunk = resp.read1(65536) if hasattr(resp, "read1") else resp.read(65536)
                        if not chunk:
                            break
                        last = (last + chunk)[-8192:]
                        self.wfile.write(f"{len(chunk):X}\r\n".encode() + chunk + b"\r\n")
                    self.wfile.write(b"0\r\n\r\n")
                    rec["response"] = {"streamed": True, "tail_has_usage": b'"usage"' in last}
                else:
                    data = resp.read()
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    rec["response"] = summarize_response(data)
                rec["status"] = resp.status
                rec["response_headers"] = dict(headers)
            except Exception as e:                       # upstream unreachable / timeout
                rec["status"] = 502
                rec["proxy_error"] = f"{type(e).__name__}: {e}"
                msg = json.dumps({"error": {"message": rec["proxy_error"], "type": "proxy_error"}}).encode()
                try:
                    self.send_response(502)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(msg)))
                    self.end_headers()
                    self.wfile.write(msg)
                except Exception:
                    pass
            rec["latency_s"] = round(time.time() - t0, 3)
            with _lock, open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")

        do_GET = do_POST = _forward

    return H


def serve(upstream: str, port: int, log_path: str, timeout: float = 900.0,
          host: str = "127.0.0.1") -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((host, port), make_handler(upstream, log_path, timeout))
    srv.daemon_threads = True
    return srv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--log", required=True)
    ap.add_argument("--timeout", type=float, default=900.0)
    a = ap.parse_args()
    srv = serve(a.upstream, a.port, a.log, a.timeout)
    print(f"record_proxy: 127.0.0.1:{a.port} -> {a.upstream}  log={a.log}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
