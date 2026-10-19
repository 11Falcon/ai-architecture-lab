# 0x01 — Adapters: one standard for every model

## 1. Introduction

Your agent should never know which model it talks to. An **adapter** is a small class that translates in both
directions:

```
LLMRequest  --to_wire()-->  the provider's JSON  --POST-->  provider
LLMResponse <--from_wire()-- the provider's JSON answer  <--
```

Three adapters (OpenAI, Anthropic, Ollama), same four members (`path`, `headers`, `to_wire`, `from_wire`). Later,
the gateway and the settings page pick one by name (`ADAPTERS["ollama"]`) and never look inside.

All your code for this module: **`keel/adapters.py`**.

## 2. Lesson

### A conversation with a tool, in our types

```python
LLMRequest("gpt-sim-mini", [
    Message("user", "What is the status of order AC-1001?"),
    Message("assistant", "", [ToolCall("call_1", "get_order_status", {"order_id": "AC-1001"})]),
    Message("tool", "shipped on 2026-09-30", tool_call_id="call_1", name="get_order_status"),
], system="You are support.", tools=[ToolSpec("get_order_status", "...", {...schema...})])
```

1. the user asks; 2. the model asks for a tool (`stop_reason == TOOL_USE`); 3. your code runs the tool and sends the
result back as a `tool` message; 4. the model answers (`END_TURN`).

### The same conversation on the wire

**OpenAI**: system prompt = first message; tool arguments are a JSON **string** (`json.dumps` going out,
`json.loads` coming back); tool results are `{"role": "tool", "tool_call_id": ...}`.

**Anthropic**: system prompt = a top-level field; every message holds a **list of blocks**; a tool result is a
block inside a **user** message; two messages in a row can't have the same role, so you **merge** them.

**Ollama**: like OpenAI, but arguments are a dict, there are **no ids** (invent them), and you must send
`"stream": False` and put `max_tokens` in `options.num_predict` (otherwise it's silently ignored: Ollama streams and
generates as long as it wants).

### Stop reasons matter

`MAX_TOKENS` means the answer was **cut**. Treating a cut answer as complete is a classic silent bug (half a JSON,
half a sentence). That's why each provider's word ("length", "max_tokens") maps to OUR constant.

### Errors

A failed call returns an HTTP status. `error_for(status)` turns it into one of our errors. Each error knows if it's
`retryable` (429, 5xx: wait and try again) or not (401: a wrong key won't fix itself). The gateway (0x02) uses that.

## 3. Check your understanding

1. In OpenAI's format, why is `"arguments": {"order_id": "AC-1001"}` (a dict) wrong when sending a tool call back?
2. In Anthropic's format, the model called 2 tools. How many wire messages carry the 2 results, and with which role?
3. You forget `"stream": False` for Ollama. What happens?
4. Why invent ids like `call_0_get_order_status` for Ollama instead of leaving them empty?
5. A response has `stop_reason == MAX_TOKENS`. Is it safe to show it to the user as-is? To parse it as JSON?

<details><summary>Answers</summary>

1. OpenAI expects a JSON-encoded **string**: `"arguments": "{\"order_id\": \"AC-1001\"}"`. Sending a dict gets a 400.
2. One message, role `user`, with two `tool_result` blocks (merged: two `user` messages in a row are refused).
3. Ollama streams line by line; the body isn't one JSON object and `json.loads` fails (or you read only the first chunk).
4. The `tool` message must say which call it answers (`tool_call_id`). Unique ids also let two calls of the same tool coexist.
5. Showing it: maybe, with a "truncated" warning. Parsing it as JSON: no, it's probably cut in the middle.

</details>

## 4. Tasks

File: **`keel/adapters.py`**. Each task's banner in the file repeats the exact spec.

| # | Write | Check |
|---|---|---|
| 1 | `OpenAIAdapter.to_wire`, `OpenAIAdapter.from_wire` | `.venv\Scripts\python checker.py 0x01 1` |
| 2 | `AnthropicAdapter.to_wire`, `AnthropicAdapter.from_wire` | `.venv\Scripts\python checker.py 0x01 2` |
| 3 | `OllamaAdapter.to_wire`, `OllamaAdapter.from_wire` | `.venv\Scripts\python checker.py 0x01 3` |
| 4 | `error_for` | `.venv\Scripts\python checker.py 0x01 4` |

The checks send your request to a strict simulated provider: a `[FAIL]` message quoting the provider's error tells
you exactly which field is wrong.

Commit after each task, e.g. `git add -A` then `git commit -m "0x01 task 2: Anthropic adapter"`.
