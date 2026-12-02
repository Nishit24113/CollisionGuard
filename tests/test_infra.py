"""Apptainer argv fix, scoped cleanup, per-trial agent config, recording proxy."""
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cg.apptainer_backend as ab
from cg.record_proxy import serve
from cg.run_experiment import load_config, trial_agent_config

REPO = Path(__file__).resolve().parent.parent


class Rec:
    def __init__(self, out="", rc=0):
        self.calls, self.out, self.rc = [], out, rc

    def __call__(self, cmd, input=None, capture_output=None, timeout=None, text=None, **k):
        self.calls.append((cmd, input))

        class R:
            returncode = self.rc
            stdout = self.out if text else self.out.encode()
            stderr = "" if text else b""
        return R()


def test_large_script_goes_over_stdin_not_argv(monkeypatch):
    rec = Rec()
    monkeypatch.setattr(ab.subprocess, "run", rec)
    sb = ab.ApptainerSandbox("inst", "/workspace")
    big = "echo '" + "A" * (200 * 1024) + "' | base64 -d > /patches/x"
    sb.exec("bash", "-c", big)
    assert all(len(" ".join(c)) < 4096 for c, _ in rec.calls)       # nothing big on argv
    assert rec.calls[0][1] == big.encode()                            # script came via stdin
    small = Rec()
    monkeypatch.setattr(ab.subprocess, "run", small)
    sb.exec("bash", "-c", "echo hi")
    assert small.calls[0][0][-1] == "echo hi" and small.calls[0][1] is None


def test_stop_instances_only_touches_prefix(monkeypatch):
    listing = ("INSTANCE NAME   PID   IP  IMAGE\ncg42-abc-1  11  x.sif\n"
               "cg42-abc-2  12  x.sif\nsomeone-else  13  y.sif\ncg43-other  14  z.sif\n")
    rec = Rec(out=listing)
    monkeypatch.setattr(ab.subprocess, "run", rec)
    stopped = ab.stop_instances("cg42-abc")
    assert stopped == ["cg42-abc-1", "cg42-abc-2"]
    stop_calls = [c for c, _ in rec.calls if c[:3] == ["apptainer", "instance", "stop"]]
    assert all("-a" not in c for c in stop_calls) and len(stop_calls) == 2


def test_trial_agent_config_carries_seed_effort_headers_limits():
    cfg = load_config(REPO / "config" / "air_glm_mswe.yaml")
    ac = trial_agent_config(cfg, seed=2, trial_tag="T1")["config"]
    kw = ac["model"]["model_kwargs"]
    assert kw["seed"] == 2 and kw["reasoning_effort"] == "low" and kw["drop_params"] is True
    assert kw["extra_headers"] == {"x-obleth-boons": "off", "x-cg-trial": "T1"}
    assert ac["agent"]["step_limit"] == 100


def test_profile_inheritance_and_identity_excludes_transport(monkeypatch):
    from cg.provenance import config_identity
    a = load_config(REPO / "config" / "air_deepseek_mswe.yaml")
    assert a["model"]["name"] == "deepseek-v4-1-flash" and a["planner"]["name"] == "glm-5-3-flash"
    h1, _ = config_identity(a)
    monkeypatch.setenv("CG_API_BASE", "http://127.0.0.1:19999/v1")      # per-job proxy port
    monkeypatch.setenv("CG_PLANNER_API_BASE", "http://127.0.0.1:19999/v1")
    h2, _ = config_identity(load_config(REPO / "config" / "air_deepseek_mswe.yaml"))
    assert h1 == h2
    monkeypatch.setenv("CG_REASONING_EFFORT", "none")                   # a real intervention change
    h3, _ = config_identity(load_config(REPO / "config" / "air_deepseek_mswe.yaml"))
    assert h3 != h1


def test_record_proxy_forwards_strips_tag_and_never_logs_key(tmp_path):
    seen = {}

    class Up(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            seen["path"] = self.path
            seen["headers"] = {k.lower(): v for k, v in self.headers.items()}
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            data = json.dumps({"model": "glm-5-3-flash-2026-10", "choices": [{"finish_reason": "stop",
                               "message": {"content": "hi"}}], "usage": {"prompt_tokens": 3,
                               "completion_tokens": 2, "completion_tokens_details": {"reasoning_tokens": 1}}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("x-obleth-trace", "abc")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    up = ThreadingHTTPServer(("127.0.0.1", 0), Up)
    threading.Thread(target=up.serve_forever, daemon=True).start()
    log = tmp_path / "proxy.jsonl"
    px = serve(f"http://127.0.0.1:{up.server_port}/v1", 0, str(log))
    threading.Thread(target=px.serve_forever, daemon=True).start()
    body = json.dumps({"model": "glm-5-3-flash", "messages": [{"role": "user", "content": "x"}],
                       "reasoning_effort": "low", "seed": 1, "tools": [{"type": "function",
                       "function": {"name": "bash"}}]}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{px.server_port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer SECRET",
                                          "x-obleth-boons": "off", "x-cg-trial": "T9"})
    resp = json.loads(urllib.request.urlopen(req, timeout=10).read())
    px.shutdown()
    up.shutdown()
    assert resp["model"] == "glm-5-3-flash-2026-10"
    assert seen["path"] == "/v1/chat/completions" and seen["body"]["reasoning_effort"] == "low"
    assert "x-cg-trial" not in seen["headers"] and seen["headers"]["authorization"] == "Bearer SECRET"
    rec = json.loads(log.read_text().splitlines()[0])
    assert rec["trial"] == "T9" and rec["request"]["reasoning_effort"] == "low" and rec["request"]["tools"] == ["bash"]
    assert rec["sent_obleth_headers"] == {"x-obleth-boons": "off"} or \
        {k.lower(): v for k, v in rec["sent_obleth_headers"].items()} == {"x-obleth-boons": "off"}
    assert rec["response"]["model"] == "glm-5-3-flash-2026-10"
    assert rec["response_headers"].get("x-obleth-trace") == "abc"
    assert "SECRET" not in log.read_text()


def test_legacy_report_runs(capsys):
    from cg.report import main
    main(["x", str(REPO / "results/flash_v3/*.jsonl")])
    out = capsys.readouterr().out
    assert "LEGACY" in out and "no_note  150  136   22   46   68" in out
