"""Bounded OpenAI-compatible HTTP calls, immutable caches and request accounting."""
from __future__ import annotations

import contextlib
import fcntl
import json
import math
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from .data import digest, read_jsonl


class CallBudgetExceeded(RuntimeError):
    pass


@contextlib.contextmanager
def locked(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+") as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle,fcntl.LOCK_UN)


def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    os.replace(tmp,path)


class CachedClient:
    def __init__(self,config,out,max_api_attempts,transport=None):
        self.config=config
        self.out=Path(out)
        self.out.mkdir(parents=True,exist_ok=True)
        self.ledger=self.out/"requests.jsonl"
        self.limit=int(max_api_attempts)
        if self.limit<=0:
            raise ValueError("Set a positive total request-attempt ceiling")
        self.transport=transport
        self.base=config["api_base"].rstrip("/")
        parsed=urllib.parse.urlparse(self.base)
        if parsed.scheme not in {"http","https"} or not parsed.netloc or parsed.username or parsed.password:
            raise ValueError("Invalid API base URL; credentials belong in an environment variable")
        self.key=os.environ.get(config["api_key_env"])
        if transport is None and not self.key:
            raise ValueError(f"Environment variable {config['api_key_env']} is not configured")

    def _event(self,value,reserve=False):
        with locked(self.out/"ledger.lock"):
            if reserve:
                starts=sum(row.get("event")=="start" for row in read_jsonl(self.ledger)) if self.ledger.exists() else 0
                if starts>=self.limit:
                    raise CallBudgetExceeded(f"Request ceiling {self.limit} reached; cached work is preserved")
            with self.ledger.open("a",encoding="utf-8") as handle:
                handle.write(json.dumps(value,sort_keys=True)+"\n")
                handle.flush()

    def _http(self,payload):
        request=urllib.request.Request(self.base+"/chat/completions",
            data=json.dumps(payload,ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type":"application/json","Authorization":"Bearer "+self.key},method="POST")
        with urllib.request.urlopen(request,timeout=float(self.config.get("request_timeout_s",900))) as response:
            return json.load(response),dict(response.headers.items())

    def complete(self,model,messages,logical_id,settings,validator):
        payload={"model":model,"messages":messages,**settings}
        # logical_id distinguishes independent draws with identical prompts.
        # It is never sent to the model and includes arm labels only internally.
        key=digest({"base":self.base,"payload":payload,"logical_id":logical_id,
                    "transport":"fixture" if self.transport else "live"})
        path=self.out/"cache"/(key+".json")
        with locked(self.out/"locks"/(key+".lock")):
            if path.exists():
                cached=json.loads(path.read_text(encoding="utf-8"))
                if cached["request_key"]!=key:
                    raise ValueError("Corrupted request cache")
                parsed=validator(cached["content"])
                return parsed,{**cached,"cache_hit":True}
            attempts=[]
            last_error=None
            for attempt in range(int(self.config.get("attempts_per_request",3))):
                attempt_id=uuid.uuid4().hex
                self._event({"event":"start","request_key":key,"model":model,"attempt":attempt,
                             "attempt_id":attempt_id,
                             "logical_id":logical_id,"time":time.time()},reserve=True)
                started=time.monotonic()
                usage={};cost=None;content="";retryable=True;response_metadata={}
                try:
                    response,headers=(self.transport(payload) if self.transport else self._http(payload))
                    usage=response.get("usage") or {}
                    if not isinstance(usage,dict):usage={}
                    response_metadata={name:response.get(name) for name in ("id","model","system_fingerprint")}
                    lower={k.lower():v for k,v in headers.items()}
                    for header in self.config.get("cost_headers",[]):
                        if header.lower() in lower:
                            try:
                                candidate=float(lower[header.lower()])
                                cost=candidate if math.isfinite(candidate) and candidate>=0 else None
                            except (ValueError,TypeError):
                                cost=None
                            break
                    choice=response["choices"][0]
                    content=choice["message"].get("content") or ""
                    if not isinstance(content,str) or not content.strip():
                        raise ValueError("Empty final content; reasoning content is not a structured answer")
                    if choice.get("finish_reason") in {"length","content_filter"}:
                        raise ValueError("Truncated or filtered structured answer")
                    parsed=validator(content)
                    status="ok"
                    last_error=None
                except urllib.error.HTTPError as exc:
                    retryable=exc.code in {408,429,500,502,503,504}
                    last_error=f"HTTP {exc.code}"  # never log Authorization or body echoes
                    status="error"
                except (ValueError,KeyError,IndexError,TypeError,OSError,TimeoutError) as exc:
                    last_error=f"{type(exc).__name__}: {str(exc)[:180]}"
                    status="error"
                receipt={"attempt":attempt,"attempt_id":attempt_id,"status":status,"usage":usage,"cost_usd":cost,
                         "response_metadata":response_metadata,
                         "wall_time_s":time.monotonic()-started,"error":last_error}
                attempts.append(receipt)
                self._event({"event":"end","request_key":key,"model":model,**receipt})
                if status=="ok":
                    details=usage.get("completion_tokens_details") or {}
                    cached={"request_key":key,"logical_id":logical_id,"model":model,
                            "settings":settings,"content":content,"usage":usage,
                            "reasoning_tokens":details.get("reasoning_tokens"),
                            "cost_usd":cost,"attempts":attempts,
                            "response_metadata":response_metadata,
                            "transport":"fixture" if self.transport else "live"}
                    atomic_json(path,cached)
                    return parsed,{**cached,"cache_hit":False}
                atomic_json(self.out/"failed_responses"/f"{key}-{attempt_id}.json",
                            {"request_key":key,"content":content,"receipt":receipt})
                if not retryable:
                    break
                if self.transport is None and attempt+1<int(self.config.get("attempts_per_request",3)):
                    time.sleep(min(2**attempt,8))
            raise RuntimeError(f"Structured call failed after {len(attempts)} attempts: {last_error}")
