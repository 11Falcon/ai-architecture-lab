"""Checks for 0x01. Run: python checker.py 0x01 [task]

Each check sends YOUR wire request to a simulated provider that is as strict as the real API,
then reads its answer back with YOUR from_wire.
"""
import json

import llm_kit as K
import platform_kit as P
from keel.types import (END_TURN, MAX_TOKENS, TOOL_USE, AuthError, InvalidRequest, LLMRequest, Message,
                        ModelNotFound, Overloaded, RateLimited, ToolSpec)

ORDER_TOOL = ToolSpec("get_order_status", "Order status by id.", P.TOOL_SCHEMAS["get_order_status"])
MODEL = {"anthropic": "claude-sim-large", "openai": "gpt-sim-mini", "ollama": "llama-sim-8b"}


def _send(kind, req):
    from keel import adapters as A
    adapter = A.ADAPTERS[kind]()
    payload = adapter.to_wire(req)
    reply = K.standard_providers()[kind].handle(adapter.path, json.loads(json.dumps(payload)),
                                                adapter.headers(K.PROVIDER_KEYS[kind]))
    assert reply.status == 200, f"the provider refused your to_wire() ({reply.status}): {reply.body.decode()[:300]}"
    return adapter.from_wire(json.loads(reply.body)), payload


def _check(kind):
    # 1. plain text, with a system prompt
    resp, payload = _send(kind, LLMRequest(MODEL[kind], [Message("user", "Hello there")], system="Be brief."))
    assert resp.stop_reason == END_TURN and resp.text == "Sim answer to: Hello there", resp
    assert resp.input_tokens > 0 and resp.output_tokens > 0, "read the token counts from usage"
    assert resp.model == MODEL[kind] and resp.provider == kind, (resp.model, resp.provider)
    # 2. the model asks for a tool
    req = LLMRequest(MODEL[kind], [Message("user", "What is the status of order AC-1001?")], tools=[ORDER_TOOL])
    first, _ = _send(kind, req)
    assert first.stop_reason == TOOL_USE, f"expected a tool call, got {first.stop_reason!r}"
    assert len(first.tool_calls) == 1, first.tool_calls
    call = first.tool_calls[0]
    assert call.name == "get_order_status" and call.args == {"order_id": "AC-1001"}, call
    assert isinstance(call.args, dict) and call.id, "args must be a dict and every call needs an id"
    # 3. we send the tool result back; the model answers with it
    req.messages += [Message("assistant", first.text, [call]),
                     Message("tool", "shipped on 2026-09-30", tool_call_id=call.id, name=call.name)]
    second, _ = _send(kind, req)
    assert second.stop_reason == END_TURN and "shipped on 2026-09-30" in second.text, second
    # 4. cut at max_tokens
    cut, _ = _send(kind, LLMRequest(MODEL[kind], [Message("user", "Give me a long answer")], max_tokens=5))
    assert cut.stop_reason == MAX_TOKENS, f"an answer cut at max_tokens must say MAX_TOKENS, got {cut.stop_reason!r}"
    return payload


def test_task_1_openai():
    payload = _check("openai")
    assert payload["messages"][0] == {"role": "system", "content": "Be brief."}, "the system prompt is the first message"


def test_task_2_anthropic():
    payload = _check("anthropic")
    assert payload.get("system") == "Be brief." and all(m["role"] != "system" for m in payload["messages"])
    # two tool results in a row must be merged into ONE user message
    from keel.adapters import AnthropicAdapter
    from keel.types import ToolCall
    calls = [ToolCall("a", "x", {}), ToolCall("b", "y", {})]
    wire = AnthropicAdapter().to_wire(LLMRequest("m", [Message("user", "hi"), Message("assistant", "", calls),
                                                       Message("tool", "1", tool_call_id="a", name="x"),
                                                       Message("tool", "2", tool_call_id="b", name="y")]))
    assert [m["role"] for m in wire["messages"]] == ["user", "assistant", "user"], \
        f"roles must alternate: merge the two tool results (got {[m['role'] for m in wire['messages']]})"
    assert len(wire["messages"][2]["content"]) == 2


def test_task_3_ollama():
    payload = _check("ollama")
    assert payload.get("stream") is False, '"stream": False is required'
    assert "max_tokens" not in payload and payload["options"]["num_predict"] == 256, "max_tokens goes in options.num_predict"


def test_task_4_error_for():
    from keel.adapters import error_for
    want = {401: AuthError, 403: AuthError, 404: ModelNotFound, 429: RateLimited, 500: Overloaded, 503: Overloaded,
            529: Overloaded, 400: InvalidRequest, 422: InvalidRequest}
    for status, cls in want.items():
        e = error_for(status)
        assert type(e) is cls, f"error_for({status}) -> {type(e).__name__}, want {cls.__name__}"
        assert str(status) in str(e), "put the status in the message"
    assert error_for(429).retryable and error_for(503).retryable and not error_for(401).retryable
