# Production AI Architecture (lite)

Build a **production agentic system**, one small function at a time, then deploy it: an agent that answers from your
documents, calls tools, runs on **the model each user chooses** (their local Qwen3 on Ollama, OpenAI or Anthropic),
behind an API with keys, rate limits, logs and metrics, shipped with Docker and CI.

```
browser (settings page)                                                    0x09 final service
   |  PUT /api/settings  -> the user picks provider + model + key          0x07 bring your own model
   |  POST /api/chat
   v
API: who are you? too fast?                                                0x05 api
   v
Agent loop  --tools-->  get_order_status                                   0x03 agent
   |  + the customer's documents (search, fenced context)                  0x04 rag
   v
Gateway: retries, fallback                                                 0x02 gateway
   v
Adapters: our types <-> OpenAI / Anthropic / Ollama JSON                   0x01 adapters
   v
the model

logs + metrics on every request                                            0x06 observability
Dockerfile, docker compose (app + Ollama), GitHub Actions                  0x08 deploy
```

The providers are simulated (`llm_kit.py`), but they're as strict as the real APIs, so code that passes here speaks
the real wire formats. No API key or GPU needed.

## Setup (once)

Python 3.12 or newer.

```bash
py -m venv .venv
```

```bash
.venv\Scripts\python -m pip install -r requirements.txt --trusted-host pypi.org --trusted-host files.pythonhosted.org
```

(The `--trusted-host` flags are for networks that intercept TLS; harmless elsewhere.) After that, always run
`.venv\Scripts\python checker.py ...`.

## How every module works

Each `0xNN-.../README.md` has four parts, in this order:

1. **Introduction**: the problem, and where it sits in the picture above.
2. **Lesson**: what you need to know to write the code.
3. **Check your understanding**: questions. Answer them in your head (or on paper) **before** opening the answers.
4. **Tasks**: for each one, the file, the function, and the command to check it.

The code you write always goes in **one place**: open the file the task names, find the banner `TASK 0xNN.M`
(it repeats the spec), and replace the two lines

```python
        # YOUR CODE HERE  (task 0x01.1)
        raise NotImplementedError(...)
```

with your code. Everything else in the file is given: read it, don't change it.

```bash
.venv\Scripts\python checker.py 0x01 1
```

`[OK]` = done. `[TODO]` = not written yet. `[FAIL]` = it runs but is wrong: the message under it says why.

**Commit yourself** when a task passes. Nothing is committed for you:

```bash
git add -A
```

```bash
git commit -m "0x01 task 1: OpenAI adapter"
```

`python checker.py` (no argument) shows your progress. Never edit `checker.py`, `*_kit.py`, `keel/types.py` or the
`tests/` folders.

## Modules

| Module | You build | Tasks |
|---|---|---|
| [0x00 Introduction](0x00-introduction/README.md) | your setup; the big picture | 1 |
| [0x01 Adapters](0x01-adapters/README.md) | OpenAI, Anthropic, Ollama translators | 4 |
| [0x02 Gateway](0x02-gateway/README.md) | one call, retries, fallback, cost | 4 |
| [0x03 Agent](0x03-agent/README.md) | argument validation, safe tool calls, the agent loop | 3 |
| [0x04 RAG](0x04-rag/README.md) | tenant-safe search, fenced context, answers with sources | 3 |
| [0x05 API](0x05-api/README.md) | hashed API keys, rate limiting, the HTTP handler | 3 |
| [0x06 Observability](0x06-observability/README.md) | JSON logs without secrets, Prometheus metrics, p95 | 3 |
| [0x07 Bring your own model](0x07-bring_your_own_model/README.md) | `<think>` stripping, encrypted key vault, SSRF guard, per-user models | 4 |
| [0x08 Deploy](0x08-deploy/README.md) | Dockerfile, docker compose with Ollama, GitHub Actions CI | 3 |
| [0x09 Final service](0x09-final_service/README.md) | everything wired into one app with a settings page | 2 |

Do them in order: each module uses the ones before it.
