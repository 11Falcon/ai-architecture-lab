# 0x07 — Bring your own model

## 1. Introduction

The interview question: *"Your agent runs on your Qwen3. How does a user use **their** model, their local Ollama or
their OpenAI key, if they can't code?"*

Answer: a **settings page** where they choose provider, URL, model and paste a key. Behind it:

```
settings --> UserModels.save(user, {"provider": "ollama", "model": "qwen3:8b", "base_url": "http://ollama:11434"})
               key   -> KeyVault (encrypted)
               choice -> remembered for this user
chat     --> UserModels.gateway_for(user) -> a Gateway (0x02) with ONE target: this user's choice
```

It's "just a dropdown" **because** of 0x01: every provider speaks our types, so switching model changes a dict,
not the agent. This module adds what the dropdown brings with it.

All your code for this module: **`keel/byom.py`**.

## 2. Lesson

### Reasoning models think out loud

Qwen3 and DeepSeek-R1 answer `<think>let me check...</think>The answer is 42.`. The user wants the answer only.
If the output is cut by `max_tokens` while thinking, the `<think>` is never closed: everything after it is reasoning.

### The users' keys: encrypted at rest

The vault file holds **ciphertext**. The **master key** that decrypts it comes from an environment variable (or a
secret manager), never from the same disk, or stealing the disk steals the keys. Fernet (from `cryptography`)
encrypts **and** detects tampering, in 3 lines:

```python
f = Fernet(master_key)
token = f.encrypt(b"sk-...")        # store this
f.decrypt(token) == b"sk-..."       # a wrong master key raises InvalidToken
```

The page shows `****4c5d`, never the key: if the browser or a proxy caches the page, nothing leaks.

### SSRF: the URL field is dangerous

With a URL field, **your server** makes a request to an address the **user** chose, from inside your network:

- `http://localhost:6379`: your Redis.
- `http://10.0.0.5`: your internal services.
- `http://169.254.169.254`: the cloud **metadata service**, which hands out your server's credentials.

That's **SSRF** (server-side request forgery). When the app is **hosted** (shared by many users), resolve the host
and refuse any address that isn't public (`ipaddress.ip_address(ip).is_global`), and require https.

When the app runs **on the user's own machine** (self-hosted, next to their Ollama: 0x08's docker compose), the
user owns the network: `http://ollama:11434` is exactly what they want. Same code, `hosted=False`.

### "Use my local model" in a hosted app?

Your server can't see the user's `localhost`. They'd expose their Ollama with an https tunnel. Or, simpler, they
run your app themselves with docker compose. Being able to say this clearly is half of the interview answer.

## 3. Check your understanding

1. Why does the model dropdown depend on the adapters of 0x01?
2. Where must the vault's master key live, and why not in the vault file?
3. A user of your hosted app types `http://169.254.169.254` as their model URL. What could happen without a check?
4. A host resolves to two addresses: one public, one `10.0.0.5`. Accept or refuse? Why?
5. A user switches from OpenAI to Ollama, then back to OpenAI. Should they paste their key again?
6. Why show `****4c5d` and not the key, even to its owner?

<details><summary>Answers</summary>

1. Each choice maps to an adapter (`ADAPTERS[provider]`). Without one standard interface, each model would need its own agent code.
2. In the environment (or a secret manager). Someone who copies the disk gets the encrypted file, not the key that opens it.
3. Your server fetches the cloud metadata, which can include its credentials, and may show them back in an error or an answer.
4. Refuse: the DNS answer can change between your check and the call, or the client may pick the private one.
5. No: keys are stored per (user, provider). Switching back uses the one in the vault.
6. Pages get cached, screenshotted, shared. Showing the full key again adds risk for no benefit: they already have it.

</details>

## 4. Tasks

File: **`keel/byom.py`**. Needs `cryptography` (in `requirements.txt`).

| # | Write | Check |
|---|---|---|
| 1 | `split_thinking` | `.venv\Scripts\python checker.py 0x07 1` |
| 2 | `KeyVault` (`__init__`, `put`, `get`, `masked`) | `.venv\Scripts\python checker.py 0x07 2` |
| 3 | `validate_endpoint` | `.venv\Scripts\python checker.py 0x07 3` |
| 4 | `UserModels.save`, `view`, `gateway_for` | `.venv\Scripts\python checker.py 0x07 4` |

Task 4 switches a user between providers running as real HTTP servers and checks that the next call follows.

Commit after each task: `git add -A` then `git commit -m "0x07 task N: ..."`.
