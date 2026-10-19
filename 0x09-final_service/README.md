# 0x09 — Final service: everything together

## 1. Introduction

Time to wire every piece into the app you'd deploy:

```
browser: keel/settings.html (given)
  GET  /                -> the page
  PUT  /api/settings    -> UserModels.save (0x07)              the user picks their model
  POST /api/chat        -> API key (0x05) -> rate limit (0x05) -> Assistant.ask:
                              search the customer's documents (0x04) -> fenced context (0x04)
                              -> agent loop with the order tool (0x03) -> on THE USER'S model (0x07, 0x02, 0x01)
                              -> strip <think> (0x07)
  GET  /metrics         -> Metrics (0x06)
  every request         -> one log line (0x06) + requests_total
```

Two customers: alice works for `acme`, bob for `globex`. Each picks their own model. Neither may ever see the other's
documents or orders.

Your code: **`keel/service.py`**. Then `python -m keel` runs it (`keel/__main__.py` is given).

## 2. Lesson

### Composition is where bugs hide

Each piece passed its own checks. The new risks are in the **wiring**:

- **Tenant at every layer.** The search filter (0x04) protects documents, but the order tool must be bound to the
  user's tenant too: `order_tool(backends, tenant)`. A tool that takes the tenant as an **argument** lets the model
  (or an injected document) choose it.
- **Errors per layer.** No model chosen -> 409 (the user must act). Model failed -> 502 (not their fault). Bad
  input -> 400. Each one tells the client what to do next.
- **Observe everything, including failures.** A metric counted only on success hides the outage.
- **Logs carry the user, never their key.** `log_line` from 0x06 does the masking.

### One request, end to end

Bob (globex) asks "What is the status of order AC-1001?" (an Acme order):

1. key -> `bob`; tenant -> `globex`; limiter ok
2. `gateway_for("bob")` -> his Ollama
3. search over public + globex documents only
4. the model calls `get_order_status("AC-1001")` -> the tool is bound to globex -> `error: no order AC-1001`
5. the model answers with that error: Bob learns nothing about Acme.

## 3. Check your understanding

1. Why build the order tool with the tenant inside it instead of adding a `tenant` argument to its schema?
2. Alice hasn't chosen a model and calls `/api/chat`. Which status, and why not 500?
3. Why count `requests_total` for 401 and 429 responses too?
4. A scanner hits `/wp-admin` 10,000 times. What does your metrics endpoint look like afterwards?
5. Bob switches model on the page. What changes in the code path of his next request?

<details><summary>Answers</summary>

1. The model fills the arguments, so the model (or an injected document) could pick another customer. Bound in code, it can't.
2. 409: the request is valid but the user must do something first (choose a model). 500 means "our bug".
3. A spike of 401s (attack, broken client) or 429s (abuse, too-low limit) is exactly what you need to see.
4. One series `requests_total{path="other",status="404"} 10000`, not 10,000 series.
5. Only what `gateway_for("bob")` returns (adapter, URL, key). The agent, RAG and API code are the same.

</details>

## 4. Tasks

File: **`keel/service.py`**.

| # | Write | Check |
|---|---|---|
| 1 | `Assistant.ask` | `.venv\Scripts\python checker.py 0x09 1` |
| 2 | `Service.handle` | `.venv\Scripts\python checker.py 0x09 2` |

Then run it yourself without Docker (PowerShell):

```powershell
$env:KEEL_MASTER_KEY = (.venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
```

```powershell
$env:KEEL_USERS = "my-secret-key:me:acme"; .venv\Scripts\python -m keel
```

Open http://127.0.0.1:8080. With Ollama installed locally, choose Ollama, URL `http://localhost:11434`, model
`qwen3:8b`. With Docker, see 0x08.

Commit: `git add -A` then `git commit -m "0x09 task N: ..."`. Then `python checker.py`: everything at 100%.
