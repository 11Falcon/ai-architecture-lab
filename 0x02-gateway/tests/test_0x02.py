"""Checks for 0x02. Run: python checker.py 0x02 [task]

Simulated providers + a FakeClock: retries and timeouts happen instantly and the same way every time.
"""
import llm_kit as K
from course_kit import FakeClock
from keel.types import AuthError, LLMRequest, Message, ModelNotFound, Overloaded, RateLimited, Timeout

ROUTES = {"smart": [("anthropic", "claude-sim-large"), ("openai", "gpt-sim-large")],
          "local": [("ollama", "llama-sim-8b")]}


def _setup(faults=None):
    from keel.adapters import ADAPTERS
    from keel.gateway import Provider
    clock = FakeClock()
    provs = K.standard_providers(faults=faults)
    transport = K.InProcessTransport(provs, clock)
    providers = {n: Provider(n, ADAPTERS[n](), K.PROVIDER_KEYS[n]) for n in provs}
    return clock, provs, transport, providers


def _req(model="smart"):
    return LLMRequest(model, [Message("user", "Hello")])


def test_task_1_call_once():
    from keel.gateway import Provider, call_once
    clock, provs, transport, providers = _setup({"openai": ["rate_limit"], "anthropic": ["hang"]})
    r = call_once(transport, providers["ollama"], "llama-sim-8b", _req("local"))
    assert r.text == "Sim answer to: Hello" and r.model == "llama-sim-8b", r
    assert provs["ollama"].calls[-1]["payload"]["model"] == "llama-sim-8b", "send the REAL model name, not the alias"
    try:
        call_once(transport, providers["openai"], "gpt-sim-mini", _req())
        raise AssertionError("a 429 must raise RateLimited")
    except RateLimited:
        pass
    try:
        call_once(transport, providers["anthropic"], "claude-sim-large", _req(), timeout_s=2.0)
        raise AssertionError("no answer in time must raise Timeout")
    except Timeout:
        pass
    provs["ollama"].down = True
    try:
        call_once(transport, providers["ollama"], "llama-sim-8b", _req())
        raise AssertionError("a server that refuses the connection must raise Overloaded")
    except Overloaded:
        pass
    bad = Provider("openai", providers["openai"].adapter, "sk-wrong")
    try:
        call_once(transport, bad, "gpt-sim-mini", _req())
        raise AssertionError("a wrong key must raise AuthError")
    except AuthError:
        pass


def test_task_2_with_retries():
    from keel.gateway import with_retries
    clock = FakeClock()
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise Overloaded("busy")
        return "ok"
    assert with_retries(flaky, clock) == "ok" and len(calls) == 3
    assert clock.slept == [0.5, 1.0], f"backoff 0.5 then 1.0 (got {clock.slept})"
    clock, calls = FakeClock(), []

    def always():
        calls.append(1)
        raise RateLimited("slow down")
    try:
        with_retries(always, clock, max_attempts=4, base_delay_s=1.0)
        raise AssertionError("out of attempts: re-raise the last error")
    except RateLimited:
        pass
    assert len(calls) == 4 and clock.slept == [1.0, 2.0, 4.0], f"no sleep after the last attempt (slept {clock.slept})"
    clock, calls = FakeClock(), []

    def wrong_key():
        calls.append(1)
        raise AuthError("bad key")
    try:
        with_retries(wrong_key, clock)
        raise AssertionError("AuthError must be raised")
    except AuthError:
        pass
    assert len(calls) == 1 and clock.slept == [], "never retry a wrong key: waiting won't fix it"


def test_task_3_gateway_fallback():
    from keel.gateway import Gateway
    clock, provs, transport, providers = _setup()
    gw = Gateway(providers, ROUTES, transport, clock)
    r = gw.complete(_req())
    assert r.provider == "anthropic" and r.model == "claude-sim-large", (r.provider, r.model)
    try:
        gw.complete(_req("huge"))
        raise AssertionError("an unknown alias must raise ModelNotFound")
    except ModelNotFound:
        pass
    clock, provs, transport, providers = _setup({"anthropic": ["overloaded"] * 3})
    r = Gateway(providers, ROUTES, transport, clock).complete(_req())
    assert r.provider == "openai" and r.model == "gpt-sim-large", "after 3 failed attempts, try the next target"
    assert len(provs["anthropic"].calls) == 3 and len(provs["openai"].calls) == 1
    clock, provs, transport, providers = _setup({"anthropic": ["overloaded"]})
    assert Gateway(providers, ROUTES, transport, clock).complete(_req()).provider == "anthropic", \
        "one failure then success: the retry is enough, no fallback"
    clock, provs, transport, providers = _setup()
    provs["anthropic"].down = provs["openai"].down = True
    try:
        Gateway(providers, ROUTES, transport, clock).complete(_req())
        raise AssertionError("every target failed: raise the last error")
    except Overloaded:
        pass


def test_task_4_cost():
    from keel.gateway import cost_usd
    from keel.types import LLMResponse
    r = LLMResponse("x", [], "end_turn", 1_000_000, 500_000, "claude-sim-large")
    assert abs(cost_usd(r, K.PRICES) - (3.0 + 7.5)) < 1e-9, cost_usd(r, K.PRICES)
    r = LLMResponse("x", [], "end_turn", 1200, 300, "gpt-sim-mini")
    assert abs(cost_usd(r, K.PRICES) - (1200 * 0.15 + 300 * 0.60) / 1e6) < 1e-12
    assert cost_usd(LLMResponse("x", [], "end_turn", 10, 10, "qwen3:8b"), K.PRICES) == 0.0, "unknown model -> 0.0"
