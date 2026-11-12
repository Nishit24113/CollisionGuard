"""strip_reasoning_history: earlier assistant reasoning is removed before the request,
and the proxy summary counts what is left."""
import json

from cooperbench.agents.mini_swe_agent_v2.models.litellm_model import LitellmModel

from cg import cooper_run
from cg.record_proxy import summarize_request

MSGS = [
    {"role": "system", "content": "s"},
    {"role": "user", "content": "u"},
    {"role": "assistant", "content": "", "reasoning_content": "We cannot apply patches.",
     "provider_specific_fields": {"reasoning": "x"},
     "tool_calls": [{"id": "1", "type": "function", "function": {"name": "bash", "arguments": "{}"}}],
     "extra": {"actions": []}},
    {"role": "tool", "tool_call_id": "1", "content": "ok"},
]


def test_strip_reasoning_history():
    model = LitellmModel(model_name="openai/x")
    before = model._prepare_messages_for_api(MSGS)
    assert summarize_request(json.dumps({"messages": before}).encode())["n_reasoning_history"] == 1
    orig = LitellmModel._prepare_messages_for_api
    try:
        cooper_run._strip_reasoning_history()
        after = model._prepare_messages_for_api(MSGS)
    finally:
        LitellmModel._prepare_messages_for_api = orig
    assert summarize_request(json.dumps({"messages": after}).encode())["n_reasoning_history"] == 0
    assert after[2]["tool_calls"] == MSGS[2]["tool_calls"] and "extra" not in after[2]
    assert after[3] == MSGS[3] and after[:2] == MSGS[:2]


if __name__ == "__main__":
    test_strip_reasoning_history(); print("ok")
