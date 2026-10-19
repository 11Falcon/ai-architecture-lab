# 0x00 — Introduction

## 1. Introduction

You built an agent on your laptop with Qwen3. It works. Then someone asks: **"How do you deploy it?"**

"Docker and CI/CD" is a good start, but the next questions come fast:

- What if the model is down or slow? (retries, fallback: **0x02**)
- What if a user wants **their own** model, their local Ollama or their OpenAI key? Do they edit environment
  variables? Most users can't. So you give them a **settings page**, and that only works if every model is hidden
  behind **one standard interface** (**0x01**, **0x07**).
- Where do their keys go? (encrypted, never shown again: **0x07**)
- Who may call your API, and how often? (**0x05**)
- How do you know it's working at 3 a.m.? (**0x06**)

This course builds each of those pieces, small enough to understand completely, then puts them together (**0x09**)
and ships them (**0x08**).

## 2. Lesson

### The one idea everything rests on

Every provider speaks a different JSON:

| | OpenAI | Anthropic | Ollama (your Qwen3) |
|---|---|---|---|
| system prompt | first message, role `system` | a top-level `"system"` field | first message, role `system` |
| tool arguments | a JSON **string** | a dict | a dict |
| tool call ids | yes | yes | **none** |
| "cut off" | `finish_reason: "length"` | `stop_reason: "max_tokens"` | `done_reason: "length"` |

If your agent code reads those directly, switching model means rewriting the agent. Instead, **adapters** translate
each provider's JSON to **our** types (`keel/types.py`: `LLMRequest`, `LLMResponse`, `ToolCall`...). Everything above
the adapters only knows our types. Switching model = picking another adapter + URL. That's what makes a settings
page possible.

### Where things live

```
keel/types.py        given: our standard types. Read it now.
keel/adapters.py     0x01      keel/gateway.py   0x02      keel/agent.py   0x03
keel/rag.py          0x04      keel/api.py       0x05      keel/observability.py   0x06
keel/byom.py         0x07      deploy/ + .github/workflows/   0x08      keel/service.py   0x09
llm_kit.py           given: simulated OpenAI / Anthropic / Ollama servers (strict, like the real ones)
platform_kit.py      given: a company's documents (public + 2 customers: acme, globex) and an order system
checker.py           runs the tests of each task
```

### Simulated, but real

`llm_kit.py` runs fake providers that check your requests like the real APIs (a wrong field = a 400 error, a
wrong key = 401). Their "model" answers deterministically: the same question always gives the same answer, so the
checks are exact. In 0x08 you'll run the real thing with Docker and Ollama.

## 3. Check your understanding

1. Why can't the agent code read OpenAI's JSON directly, if OpenAI is the only provider you use today?
2. Ollama gives no ids for tool calls. Why is that a problem, and where will you fix it?
3. A user without coding skills wants to use their own OpenAI key. What are the 3 things your app must then do with that key?
4. Why do the checks use simulated providers instead of the real ones?

<details><summary>Answers</summary>

1. Because tomorrow a user (or your boss) will want another model. If OpenAI's format is everywhere, every switch
   touches every file. With adapters it touches one adapter, and users can switch from a settings page without
   a deploy.
2. When the agent sends a tool result back, it says which call it answers. With no id there's nothing to point to.
   The Ollama adapter invents ids (0x01 task 3) so the rest of the code never knows.
3. Store it **encrypted**, never **show it back** (only `****abcd`), never **log** it. (0x07 and 0x06.)
4. Real ones cost money, need keys and a network, and answer differently each time: the checks couldn't be exact.
   The simulation is strict on the format, so passing here means your requests are valid.

</details>

## 4. Tasks

| # | What | Check |
|---|---|---|
| 0 | Set up the venv and install `requirements.txt` (see the main README) | `.venv\Scripts\python checker.py 0x00` |

Then read `keel/types.py` from top to bottom: you'll use every type in it.

Commit: `git add -A` then `git commit -m "0x00: setup"`.
