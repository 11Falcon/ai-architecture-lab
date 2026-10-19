"""Checks for 0x09. Run: python checker.py 0x09 [task]

The real thing: providers over HTTP, your service over HTTP, two customers, each with their own model.
"""
import contextlib
import json
import urllib.error
import urllib.request

import llm_kit as K
import platform_kit as P
from course_kit import FakeClock, RealClock, parse_prometheus

ALICE, BOB = "kl_alice_7f3a9c2e", "kl_bob_41d2e8aa"   # alice works at acme, bob at globex


def _master():
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise NotImplementedError("install cryptography: python -m pip install -r requirements.txt") from None
    return Fernet.generate_key()


@contextlib.contextmanager
def stack():
    from keel.api import KeyStore, RateLimiter, hash_key
    from keel.byom import KeyVault, UserModels
    from keel.observability import Metrics
    from keel.rag import Index
    from keel.service import Assistant, Service
    provs = K.standard_providers()
    servers = {n: K.serve_provider(p) for n, p in provs.items()}
    urls = {n: url for n, (_, url) in servers.items()}
    models = UserModels(KeyVault(_master()), RealClock())
    assistant = Assistant(models, Index(P.DOCS), P.Backends(), {"alice": "acme", "bob": "globex"})
    logs = []
    svc = Service(assistant, models, KeyStore({hash_key(ALICE): "alice", hash_key(BOB): "bob"}),
                  RateLimiter(0.001, 5, FakeClock()), Metrics(), log=logs.append)
    try:
        yield svc, assistant, models, provs, urls, logs
    finally:
        for s, _ in servers.values():
            s.shutdown()
            s.server_close()


def test_task_1_assistant():
    with stack() as (svc, assistant, models, provs, urls, logs):
        try:
            assistant.ask("alice", "hi")
            raise AssertionError("no model chosen -> LookupError")
        except LookupError:
            pass
        models.save("alice", {"provider": "openai", "model": "gpt-sim-large", "base_url": urls["openai"], "api_key": K.PROVIDER_KEYS["openai"]})
        models.save("bob", {"provider": "ollama", "model": "llama-sim-8b", "base_url": urls["ollama"]})
        out = assistant.ask("alice", "Who is Acme's account manager?")
        assert "Dana Whitfield" in out["answer"] and out["sources"] == ["acme-contract"], out
        assert out["provider"] == "openai" and out["model"] == "gpt-sim-large", out
        out = assistant.ask("bob", "Who is Dana Whitfield?")
        assert not P.leaked("globex", out["answer"]), f"LEAK: bob (globex) got acme's data: {out['answer']!r}"
        assert out["provider"] == "ollama"
        out = assistant.ask("alice", "What is the status of order AC-1001?")
        assert "shipped on 2026-09-30" in out["answer"], f"the agent must call the order tool: {out['answer']!r}"
        out = assistant.ask("bob", "What is the status of order AC-1001?")
        assert "shipped" not in out["answer"], "bob must never read acme's orders through the tool"
        assert provs["ollama"].calls and all("tools" in c["payload"] for c in provs["ollama"].calls), \
            "bob's questions went to HIS model (ollama), with the tool offered"


def _http(base, method, path, key=None, body=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    req = urllib.request.Request(base + path, data=data, method=method)
    if key:
        req.add_header("authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.headers.get("content-type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("content-type", ""), e.read()


def test_task_2_service():
    with stack() as (svc, assistant, models, provs, urls, logs):
        base = svc.serve()
        try:
            st, ct, page = _http(base, "GET", "/")
            assert st == 200 and ct.startswith("text/html") and b"Choose your model" in page
            assert _http(base, "GET", "/healthz")[0] == 200
            assert _http(base, "GET", "/api/settings")[0] == 401 and _http(base, "GET", "/api/settings", "kl_nobody")[0] == 401
            assert _http(base, "GET", "/api/settings", ALICE)[0] == 404, "no model chosen yet"
            assert _http(base, "POST", "/api/chat", ALICE, {"message": "hi"})[0] == 409, "chat before choosing a model"
            st, _, b = _http(base, "PUT", "/api/settings", ALICE, {"provider": "nope"})
            assert st == 400 and json.loads(b)["errors"], b
            assert _http(base, "PUT", "/api/settings", ALICE, b"{oops")[0] == 400
            st, _, b = _http(base, "PUT", "/api/settings", ALICE, {"provider": "anthropic", "model": "claude-sim-large",
                                                                   "base_url": urls["anthropic"], "api_key": K.PROVIDER_KEYS["anthropic"]})
            assert st == 200 and json.loads(b)["api_key"] == "****" + K.PROVIDER_KEYS["anthropic"][-4:], b
            st, _, b = _http(base, "POST", "/api/chat", ALICE, {"message": "How much does the Starter plan cost per month?"})
            out = json.loads(b)
            assert st == 200 and "19 dollars" in out["answer"] and out["provider"] == "anthropic", (st, out)
            _http(base, "PUT", "/api/settings", ALICE, {"provider": "ollama", "model": "llama-sim-8b", "base_url": urls["ollama"]})
            st, _, b = _http(base, "POST", "/api/chat", ALICE, {"message": "When are invoices issued?"})
            assert st == 200 and json.loads(b)["provider"] == "ollama", "the settings page switched the model"
            assert _http(base, "POST", "/api/chat", ALICE, {"message": ""})[0] == 400
            codes = [_http(base, "POST", "/api/chat", ALICE, {"message": "hi"})[0] for _ in range(4)]
            assert codes[-1] == 429, f"alice's 5-request burst is spent: 429 (got {codes})"
            _http(base, "PUT", "/api/settings", BOB, {"provider": "openai", "model": "gpt-sim-mini",
                                                       "base_url": urls["openai"], "api_key": "sk-sim-bob-wrong-123"})
            st, _, b = _http(base, "POST", "/api/chat", BOB, {"message": "hi"})
            assert st == 502 and json.loads(b) == {"error": "model call failed"}, (st, b)
            assert _http(base, "GET", "/wp-admin")[0] == 404 and _http(base, "DELETE", "/api/chat", ALICE)[0] == 405
            st, ct, text = _http(base, "GET", "/metrics")
            assert st == 200 and ct.startswith("text/plain")
            samples, _ = parse_prometheus(text.decode())
            count = lambda path, status: samples.get(("requests_total", frozenset({"path": path, "status": status}.items())), 0)
            assert count("/api/chat", "200") == 3 and count("/api/chat", "429") >= 1, "count every request by path and status"
            assert count("other", "404") == 1 and not any(dict(k[1]).get("path") == "/wp-admin" for k in samples), \
                'unknown paths are counted as path="other"'
            assert samples.get(("chat_latency_seconds_count", frozenset())) == 3, "observe the latency of each successful chat"
        finally:
            svc.shutdown()
        assert len(logs) >= 20 and all(json.loads(line)["event"] == "request" for line in logs), "one JSON log line per request"
        assert any(json.loads(line).get("user") == "alice" for line in logs)
        everything = "\n".join(logs)
        for secret in (ALICE, BOB, K.PROVIDER_KEYS["anthropic"], "sk-sim-bob-wrong-123"):
            assert secret not in everything, "a key ended up in the logs"
