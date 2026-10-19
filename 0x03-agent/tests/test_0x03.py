"""Checks for 0x03. Run: python checker.py 0x03 [task]"""
import llm_kit as K
import platform_kit as P
from course_kit import FakeClock
from keel.types import LLMResponse, Message, ToolCall

SCHEMA = {"type": "object", "properties": {"order_id": {"type": "string"}, "count": {"type": "integer"},
                                           "price": {"type": "number"}, "urgent": {"type": "boolean"},
                                           "priority": {"type": "string", "enum": ["low", "high"]}},
          "required": ["order_id"], "additionalProperties": False}


def _tools(tenant="acme"):
    from keel.agent import Tool
    b = P.Backends()
    return {"get_order_status": Tool("get_order_status", P.TOOL_DESCRIPTIONS["get_order_status"],
                                     P.TOOL_SCHEMAS["get_order_status"], lambda order_id: b.order_status(tenant, order_id))}


def _gateway(kind="openai", model="gpt-sim-mini"):
    from keel.adapters import ADAPTERS
    from keel.gateway import Gateway, Provider
    clock = FakeClock()
    provs = K.standard_providers()
    gw = Gateway({kind: Provider(kind, ADAPTERS[kind](), K.PROVIDER_KEYS[kind])}, {"default": [(kind, model)]},
                 K.InProcessTransport(provs, clock), clock)
    return gw, provs


def test_task_1_validate_args():
    from keel.agent import validate_args
    assert validate_args(SCHEMA, {"order_id": "AC-1", "count": 2, "price": 1.5, "urgent": True, "priority": "low"}) == []
    assert validate_args(SCHEMA, {"order_id": "AC-1", "price": 3}) == [], "an int is a valid number"
    cases = {
        "missing": ({}, "missing: order_id"),
        "extra": ({"order_id": "x", "drop_table": 1}, "unexpected: drop_table"),
        "type": ({"order_id": 42}, "order_id: expected string"),
        "bool is not int": ({"order_id": "x", "count": True}, "count: expected integer"),
        "enum": ({"order_id": "x", "priority": "urgent"}, "priority: must be one of"),
    }
    for name, (args, want) in cases.items():
        errors = validate_args(SCHEMA, args)
        assert any(e.startswith(want) for e in errors), f"{name}: expected an error starting {want!r}, got {errors}"
    assert validate_args(SCHEMA, '{"order_id": "x"}') == ["arguments must be an object"]


def test_task_2_execute():
    from keel.agent import Tool, execute
    tools = _tools()
    m = execute(tools, ToolCall("c1", "get_order_status", {"order_id": "AC-1001"}))
    assert m.role == "tool" and m.tool_call_id == "c1" and m.name == "get_order_status", m
    assert m.text.startswith("shipped"), m.text
    assert execute(tools, ToolCall("c2", "drop_database", {})).text == "error: unknown tool drop_database"
    m = execute(tools, ToolCall("c3", "get_order_status", {"order_id": 7}))
    assert m.text.startswith("error:") and "order_id" in m.text, m.text
    m = execute(tools, ToolCall("c4", "get_order_status", {"order_id": "GX-2001"}))
    assert m.text.startswith("error:") and "no order" in m.text, "a tool that raises -> an error message, not a crash"
    called = []
    tools["spy"] = Tool("spy", "", {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]},
                        lambda n: called.append(n))
    execute(tools, ToolCall("c5", "spy", {"n": "1"}))
    assert called == [], "invalid arguments: the tool must NOT be called"


def test_task_3_run_agent():
    from keel.agent import run_agent
    for kind, model in (("openai", "gpt-sim-mini"), ("anthropic", "claude-sim-large"), ("ollama", "llama-sim-8b")):
        gw, provs = _gateway(kind, model)
        start = [Message("user", "What is the status of order AC-1001?")]
        answer, msgs = run_agent(gw, "default", start, _tools())
        assert "shipped on 2026-09-30" in answer, f"{kind}: the answer must use the tool result: {answer!r}"
        assert [m.role for m in msgs] == ["user", "assistant", "tool", "assistant"], [m.role for m in msgs]
        assert len(start) == 1, "don't change the caller's list"
        assert len(provs[kind].calls) == 2
    gw, _ = _gateway()
    answer, msgs = run_agent(gw, "default", [Message("user", "Hello")], _tools())
    assert answer == "Sim answer to: Hello" and len(msgs) == 2, "no tool needed: one model call"

    class Stuck:  # a model that never stops calling tools
        n = 0

        def complete(self, req):
            Stuck.n += 1
            return LLMResponse("", [ToolCall(f"c{Stuck.n}", "get_order_status", {"order_id": "AC-1001"})],
                               "tool_use", 1, 1, "m")
    try:
        run_agent(Stuck(), "default", [Message("user", "loop")], _tools(), max_steps=4)
        raise AssertionError("a stuck model must end in RuntimeError, not loop forever")
    except RuntimeError:
        pass
    assert Stuck.n == 4, f"stop after max_steps model calls (made {Stuck.n})"
