"""Checks for 0x05. Run: python checker.py 0x05 [task]"""
import hashlib
import json
import threading
import urllib.error
import urllib.request

import llm_kit as K
from course_kit import FakeClock

ALICE = "kl_alice_9f8e7d6c5b4a"
BOB = "kl_bob_1a2b3c4d5e6f"


def _keys():
    from keel.api import KeyStore, hash_key
    return KeyStore({hash_key(ALICE): "alice", hash_key(BOB): "bob"})


def test_task_1_api_keys():
    from keel.api import hash_key
    h = hash_key(ALICE)
    assert h == "sha256:" + hashlib.sha256(ALICE.encode()).hexdigest(), h
    assert ALICE not in h
    keys = _keys()
    assert keys.user_for(ALICE) == "alice" and keys.user_for(BOB) == "bob"
    for bad in ("", None, ALICE[:-1], ALICE + "x", h):
        assert keys.user_for(bad) is None, f"user_for({bad!r}) must be None"


def test_task_2_rate_limiter():
    from keel.api import RateLimiter
    clock = FakeClock()
    rl = RateLimiter(rate_per_s=2.0, burst=3, clock=clock)
    assert [rl.allow("alice") for _ in range(4)] == [True, True, True, False], "starts full with `burst` tokens"
    assert rl.allow("bob"), "users don't share a bucket"
    clock.advance(0.5)
    assert rl.allow("alice") and not rl.allow("alice"), "0.5 s at 2 tokens/s = 1 new token"
    clock.advance(100)
    assert [rl.allow("alice") for _ in range(4)] == [True, True, True, False], "never more than `burst` tokens"
    rl = RateLimiter(rate_per_s=0.001, burst=50, clock=FakeClock())
    results = []
    threads = [threading.Thread(target=lambda: results.append(rl.allow("carol"))) for _ in range(200)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(results) == 50, f"200 parallel requests, burst 50: exactly 50 allowed (got {sum(results)}). Use the lock."


def _app(burst=100, faults=None):
    from keel.adapters import ADAPTERS
    from keel.api import App, RateLimiter
    from keel.gateway import Gateway, Provider
    clock = FakeClock()
    gw = Gateway({"openai": Provider("openai", ADAPTERS["openai"](), K.PROVIDER_KEYS["openai"])},
                 {"default": [("openai", "gpt-sim-mini")]}, K.InProcessTransport(K.standard_providers(faults=faults), clock),
                 clock, max_attempts=1)
    return App(_keys(), RateLimiter(1.0, burst, clock), gw, "default")


def _post(app, body, key=ALICE):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    status, h, out = app.handle("POST", "/v1/chat", headers, raw)
    return status, json.loads(out)


def test_task_3_http_handler():
    app = _app()
    status, h, out = app.handle("GET", "/healthz", {}, b"")
    assert status == 200 and json.loads(out) == {"status": "ok"} and h["content-type"] == "application/json"
    status, out = _post(app, {"message": "Hello"})
    assert status == 200 and out == {"answer": "Sim answer to: Hello", "model": "gpt-sim-mini", "provider": "openai"}, out
    for key in (None, "kl_nobody", ALICE[:-1]):
        assert _post(app, {"message": "Hello"}, key)[0] == 401, f"key {key!r} -> 401"
    assert app.handle("POST", "/v1/chat", {"authorization": f"Basic {ALICE}"}, b'{"message": "hi"}')[0] == 401
    for bad in (b"not json", b"[1]", {"message": ""}, {"message": 3}, {}):
        assert _post(app, bad)[0] == 400, f"{bad!r} -> 400"
    assert app.handle("GET", "/nope", {}, b"")[0] == 404
    assert app.handle("GET", "/v1/chat", {}, b"")[0] == 405
    app = _app(burst=2)
    assert [_post(app, {"message": "hi"})[0] for _ in range(3)] == [200, 200, 429]
    assert _post(app, {"message": "hi"}, BOB)[0] == 200, "every user has a separate limit"
    status, out = _post(_app(faults={"openai": ["overloaded"]}), {"message": "hi"})
    assert status == 502 and out == {"error": "model call failed"}, (status, out)
    # the same handler over real HTTP
    app = _app()
    base = app.serve()
    try:
        req = urllib.request.Request(base + "/v1/chat", data=b'{"message": "Hello"}', method="POST",
                                     headers={"authorization": f"Bearer {BOB}", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.status == 200 and json.loads(r.read())["answer"] == "Sim answer to: Hello"
    finally:
        app.shutdown()
