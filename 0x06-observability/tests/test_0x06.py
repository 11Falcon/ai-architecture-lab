"""Checks for 0x06. Run: python checker.py 0x06 [task]"""
import json
import threading

from course_kit import parse_prometheus


def test_task_1_log_line():
    from keel.observability import log_line
    line = log_line("request", user="alice", status=200, ms=12.5)
    assert "\n" not in line and json.loads(line) == {"event": "request", "user": "alice", "status": 200, "ms": 12.5}
    assert line == json.dumps(json.loads(line), sort_keys=True), "keys sorted"
    out = json.loads(log_line("call", api_key="sk-live-123456789", Authorization_Token="abc", db_password="p",
                              client_secret="s", error="401: key sk-ant-sim-0f3c9a7d1e2b rejected", n=3))
    assert out["api_key"] == out["Authorization_Token"] == out["db_password"] == out["client_secret"] == "***", out
    assert out["error"] == "401: key sk-*** rejected", out["error"]
    assert out["n"] == 3
    assert "sk-ant" not in log_line("x", prompt="my key is sk-ant-sim-0f3c9a7d1e2b4c5d please")


def test_task_2_metrics():
    from keel.observability import Metrics
    m = Metrics()
    for status in ("200", "200", "429"):
        m.inc("requests_total", status=status, path="/v1/chat")
    m.inc("restarts_total")
    for v in (0.05, 0.3, 0.3, 1.5, 9.0):
        m.observe("latency_seconds", v)
    text = m.render()
    samples, _ = parse_prometheus(text)
    get = lambda name, **lab: samples[(name, frozenset(lab.items()))]
    assert get("requests_total", path="/v1/chat", status="200") == 2
    assert get("requests_total", path="/v1/chat", status="429") == 1
    assert get("restarts_total") == 1
    assert 'requests_total{path="/v1/chat",status="200"} 2' in text, "labels sorted by name"
    want = {"0.1": 1, "0.5": 3, "1.0": 3, "2.0": 4, "5.0": 4, "+Inf": 5}
    for le, n in want.items():
        assert get("latency_seconds_bucket", le=le) == n, f'bucket le="{le}": {n} values <= {le} (cumulative)'
    assert get("latency_seconds_count") == 5 and abs(get("latency_seconds_sum") - 11.15) < 1e-9
    m = Metrics()
    threads = [threading.Thread(target=lambda: [m.inc("hits_total") for _ in range(500)]) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert parse_prometheus(m.render())[0][("hits_total", frozenset())] == 4000, "8 threads x 500: use the lock"


def test_task_3_percentile():
    from keel.observability import percentile
    values = list(range(1, 101))
    assert percentile(values, 95) == 95 and percentile(values, 50) == 50 and percentile(values, 100) == 100
    assert percentile([5, 1, 3], 0) == 1 and percentile([5, 1, 3], 50) == 3, "sort first"
    assert percentile([0.2] * 94 + [9.0] * 6, 95) == 9.0, "the slow 6% are what p95 shows and the average hides"
    assert percentile([7], 99) == 7
    try:
        percentile([], 50)
        raise AssertionError("empty list -> ValueError")
    except ValueError:
        pass
