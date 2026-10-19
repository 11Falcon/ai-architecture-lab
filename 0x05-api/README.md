# 0x05 — API: keys, limits, HTTP

## 1. Introduction

Your gateway works in Python. Now other programs must reach it over HTTP, and you must know **who** calls and stop
anyone from calling **too often** (every call costs you money):

```
POST /v1/chat  {"message": "Hello"}   authorization: Bearer kl_alice_...
  -> KeyStore.user_for(key)   unknown -> 401
  -> RateLimiter.allow(user)  too fast -> 429
  -> Gateway.complete(...)    failed -> 502
  -> 200 {"answer", "model", "provider"}
```

All your code for this module: **`keel/api.py`**.

## 2. Lesson

### Store a hash of the key, not the key

Like passwords: you keep `sha256(key)`. When a request arrives, hash what it presents and compare. If your database
leaks, the attacker gets hashes they can't use. (For random keys, a fast hash like SHA-256 is fine; for human
passwords you'd use a slow one like bcrypt.)

### Compare in constant time

`a == b` stops at the first different character: measuring how long it takes reveals how many characters were right.
`hmac.compare_digest(a, b)` always takes the same time.

### Token bucket

Each user has a bucket of `burst` tokens. A request takes one. It refills at `rate_per_s`. Result: short bursts are
fine, sustained abuse gets 429. Compute the refill from elapsed time (no background thread):
`tokens = min(burst, tokens + (now - last) * rate)`.

Requests arrive in parallel threads: two threads reading "1 token left" at the same moment would both pass. A lock
makes "read, decide, write" one step.

### Status codes are part of your contract

| | |
|---|---|
| 400 | your request is wrong (fix it, don't retry) |
| 401 | who are you? (missing or bad key) |
| 404 / 405 | no such path / wrong method |
| 429 | slow down (retry later) |
| 502 | the model behind us failed (not your fault, not ours exactly) |

## 3. Check your understanding

1. Your database of API keys leaks. Why is storing `sha256:...` better than the keys?
2. Why `hmac.compare_digest` and not `==`?
3. `burst=3, rate=2/s`. A user sends 4 requests at once, then 1 more half a second later. Results?
4. Why does `/healthz` work without a key?
5. Without the lock, what goes wrong with 200 parallel requests and `burst=50`?

<details><summary>Answers</summary>

1. The attacker can't log in with a hash: they'd need the key that produces it, which they can't compute.
2. `==` returns faster when the first characters differ: timing reveals the key character by character.
3. `OK, OK, OK, 429`, then `OK` (0.5 s x 2/s = 1 new token).
4. The load balancer or orchestrator calls it to know if the instance is alive, and it has no key.
5. Several threads read the same token count and all pass: more than 50 get through.

</details>

## 4. Tasks

File: **`keel/api.py`**.

| # | Write | Check |
|---|---|---|
| 1 | `hash_key`, `KeyStore.user_for` | `.venv\Scripts\python checker.py 0x05 1` |
| 2 | `RateLimiter.__init__`, `RateLimiter.allow` | `.venv\Scripts\python checker.py 0x05 2` |
| 3 | `App.handle` | `.venv\Scripts\python checker.py 0x05 3` |

`App.serve()` is given: it runs your `handle` behind a real HTTP server (task 3 checks both).

Commit after each task: `git add -A` then `git commit -m "0x05 task N: ..."`.
