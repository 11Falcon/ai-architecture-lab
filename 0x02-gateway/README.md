# 0x02 — Gateway: one function, any model, failures handled

## 1. Introduction

Models fail all the time in production: rate limits (429), overloads (529/503), timeouts. The **gateway** is the one
function your agent calls, `gateway.complete(req)`. It hides the failures:

```
complete(LLMRequest("smart", ...))
   route "smart" = [anthropic/claude-sim-large, openai/gpt-sim-large]
   try anthropic: call_once -> 529 -> wait 0.5s -> retry -> 529 -> wait 1s -> retry -> 529  (retries exhausted)
   try openai:    call_once -> 200  -> return it            (fallback)
```

All your code for this module: **`keel/gateway.py`**.

## 2. Lesson

### Aliases

The agent asks for `"smart"`, not `"claude-sim-large"`. A **route** maps an alias to an ordered list of
`(provider, model)`. Changing models = editing the routes, never the agent.

### Retry or not?

| Error | Retry the same provider? | Why |
|---|---|---|
| `RateLimited` (429), `Overloaded` (5xx), `Timeout` | yes, after a wait | temporary |
| `AuthError` (401), `ModelNotFound` (404), `InvalidRequest` (400) | **no** | the same request will fail the same way |

### Exponential backoff

Wait 0.5 s, then 1 s, then 2 s... If 1000 clients retry instantly after an outage, they knock the provider down again
(a "retry storm"). Growing waits give it room. (Real systems also add random "jitter"; we keep it exact for the checks.)

### Fallback

Retries didn't work: move to the next target of the route. A different provider is unlikely to be down at the same time.

### Time is injected

`clock.sleep()` instead of `time.sleep()`: the checks pass a `FakeClock`, so 10 seconds of backoff take 0 seconds
and the tests can read exactly how long you waited (`clock.slept`).

## 3. Check your understanding

1. Why does the agent ask for `"smart"` rather than `"claude-sim-large"`?
2. A user's key is wrong (401). How many times should the gateway call the provider? Why?
3. With `max_attempts=3, base_delay_s=0.5`, list the sleeps when all 3 attempts fail. Why no sleep at the end?
4. What's the difference between a retry and a fallback?
5. The provider's server is down (connection refused). Which of our errors fits, and is it retryable?
6. Ollama models have no price in `PRICES`. What should `cost_usd` return, and is that the full truth?

<details><summary>Answers</summary>

1. So the model behind it can change (price, outage, a better model) without touching the agent: only the routes change.
2. Once. 401 isn't retryable: retrying wastes time and, at some providers, locks the account.
3. `0.5, 1.0`. After the last attempt there's nothing left to wait for: sleeping would only delay the error.
4. Retry = the same target again, after a wait. Fallback = the next target in the route.
5. `Overloaded` (the server can't serve us right now): retryable, and worth a fallback.
6. `0.0` per token. Not the full truth: self-hosting costs GPU hours, it's just not billed per token.

</details>

## 4. Tasks

File: **`keel/gateway.py`**.

| # | Write | Check |
|---|---|---|
| 1 | `call_once` | `.venv\Scripts\python checker.py 0x02 1` |
| 2 | `with_retries` | `.venv\Scripts\python checker.py 0x02 2` |
| 3 | `Gateway.complete` | `.venv\Scripts\python checker.py 0x02 3` |
| 4 | `cost_usd` | `.venv\Scripts\python checker.py 0x02 4` |

Commit after each task: `git add -A` then `git commit -m "0x02 task N: ..."`.
