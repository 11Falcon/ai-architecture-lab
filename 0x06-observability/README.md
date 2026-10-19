# 0x06 — Observability: logs and metrics

## 1. Introduction

In production you can't add a `print` and re-run. When a user says "it was slow yesterday at 15:00", you need:

- **logs**: one JSON line per event (who, what, status), searchable, and **without secrets**;
- **metrics**: counters and histograms that Prometheus reads from `GET /metrics` to draw graphs and fire alerts;
- **percentiles**: p95 = what 95% of users get. The average hides the slow ones.

All your code for this module: **`keel/observability.py`**.

## 2. Lesson

### Structured logs

`{"event": "request", "path": "/api/chat", "status": 502, "user": "alice"}` can be filtered by any field; a sentence
can't. One line per event, keys sorted: easy to read and to diff.

### Secrets end up in logs by accident

Nobody logs a key on purpose. It happens with `log(..., headers=headers)`, or with an error message that echoes the
request ("invalid key sk-..."). Two layers: hide fields whose **name** looks secret, and mask key-looking **values**
anywhere. A key in a log file is a leaked key: anyone with log access can use it.

### Prometheus text format

```
requests_total{path="/api/chat",status="200"} 42
latency_seconds_bucket{le="0.5"} 30
latency_seconds_bucket{le="+Inf"} 42
latency_seconds_count 42
latency_seconds_sum 18.3
```

A **counter** only goes up. A **histogram** counts values below each bucket bound (cumulative): from those counts,
Prometheus estimates p95 over any time window.

Labels create one series per value: `path="/wp-admin"`, `path="/.env"`... from a scanner create **unbounded** series
and can take Prometheus down. Only label with values you control.

### Percentiles

Latencies `[0.2 s] x 94 + [9 s] x 6`: the average is about 0.73 s ("fine"), p95 is 9 s (6% of users wait 9 seconds).
Nearest-rank method: sort, take the value at position `ceil(p/100 x n)`.

## 3. Check your understanding

1. Why JSON lines rather than `print(f"user {u} got {status}")`?
2. A provider answers `401: invalid key sk-ant-abc123...` and you log the error. What protects you?
3. Why is a histogram bucket "cumulative"?
4. Why not use the request path as a label for any path?
5. Average 0.7 s, p95 9 s. Which one do you put in your SLO, and why?

<details><summary>Answers</summary>

1. Each field can be filtered and aggregated by log tools ("all 502s of alice"). Free text needs fragile regexes.
2. The value masking: `sk-...` patterns are replaced with `sk-***` in every string value.
3. Each bucket counts all values <= its bound. That's the format Prometheus expects to compute quantiles.
4. Every distinct path = a new time series. Scanners send thousands of random paths: memory explodes. Use "other".
5. p95: it describes what real users experience, including the slow ones the average hides.

</details>

## 4. Tasks

File: **`keel/observability.py`**.

| # | Write | Check |
|---|---|---|
| 1 | `log_line` | `.venv\Scripts\python checker.py 0x06 1` |
| 2 | `Metrics` (`__init__`, `inc`, `observe`, `render`) | `.venv\Scripts\python checker.py 0x06 2` |
| 3 | `percentile` | `.venv\Scripts\python checker.py 0x06 3` |

Commit after each task: `git add -A` then `git commit -m "0x06 task N: ..."`.
