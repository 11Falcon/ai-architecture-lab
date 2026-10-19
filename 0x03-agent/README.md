# 0x03 — Agent: the loop that calls tools

## 1. Introduction

An **agent** is a loop: the model either answers, or asks your code to run a tool and send back the result.

```
messages = [user: "status of order AC-1001?"]
loop:
    resp = gateway.complete(messages + tool specs)
    TOOL_USE ->  run get_order_status(order_id="AC-1001")  ->  append the result  ->  loop again
    END_TURN ->  return resp.text
```

The model decides **which** tool and **which arguments**. Your code decides whether to trust them (never blindly).

All your code for this module: **`keel/agent.py`**.

## 2. Lesson

### A tool = a description + a schema + a function

```python
Tool("get_order_status", "Look up an order by its number.",
     {"type": "object", "properties": {"order_id": {"type": "string"}}, "required": ["order_id"],
      "additionalProperties": False},
     lambda order_id: backends.order_status("acme", order_id))
```

The model only sees the name, description and schema (`tool.spec()`). The function stays on your side.

### The model's arguments are untrusted input

A model can send a number instead of a string, forget an argument, or add one (`"drop_table": true`). Prompt
injection can even make it call a tool with an attacker's arguments. So: **validate** against the schema before
calling anything. Note that in Python `True` is an `int`: an "integer" check must reject booleans explicitly.

### Errors go back to the model, not up to the user

A tool raises (`KeyError: no order GX-2001`) -> send `"error: ..."` back as the tool result. The model can then
apologise or fix its arguments. If you let the exception escape, one bad call crashes the whole request.

### Always bound the loop

A confused model can call tools forever (and you pay for every step). `max_steps` stops it.

## 3. Check your understanding

1. The model calls `get_order_status` with `{"order_id": 42}`. What does your code send back, and does the tool run?
2. Why is `isinstance(True, int)` a trap when validating `"integer"`?
3. Why return a tool's exception as text to the model instead of raising it?
4. Why must `run_agent` copy the `messages` list?
5. Without `max_steps`, what happens with a model that always answers `TOOL_USE`?

<details><summary>Answers</summary>

1. A tool message `"error: order_id: expected string"`. The tool does **not** run.
2. `bool` is a subclass of `int`, so `True` passes a naive check. `{"count": True}` would be accepted as `count=1`.
3. The model can recover (explain, retry with other arguments), and your server keeps running.
4. The caller may reuse its list (e.g. the chat history): mutating it behind their back adds messages they never sent.
5. An infinite loop: the request never ends and every step costs tokens.

</details>

## 4. Tasks

File: **`keel/agent.py`**.

| # | Write | Check |
|---|---|---|
| 1 | `validate_args` | `.venv\Scripts\python checker.py 0x03 1` |
| 2 | `execute` | `.venv\Scripts\python checker.py 0x03 2` |
| 3 | `run_agent` | `.venv\Scripts\python checker.py 0x03 3` |

Task 3 runs your agent on all three providers: if it fails on one only, look at that adapter (0x01).

Commit after each task: `git add -A` then `git commit -m "0x03 task N: ..."`.
