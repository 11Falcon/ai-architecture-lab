# 0x08 — Deploy: Docker, compose, CI

## 1. Introduction

"It works on my machine" isn't a deployment. Three files make it run the same everywhere:

```
deploy/Dockerfile             your app as an image: same Python, same packages, everywhere
deploy/compose.yaml           your app + Ollama (your Qwen3) started together, with storage that survives restarts
.github/workflows/ci.yml      on every push, GitHub runs your checks and builds the image
```

This module has no Python: you write those three files. The checks read them; then run them for real.

## 2. Lesson

### Dockerfile essentials

```dockerfile
FROM python:3.12-slim            # pinned version: ":latest" changes under you one day
COPY requirements.txt /tmp/      # deps first: this layer is cached until requirements.txt changes
RUN pip install -r /tmp/requirements.txt
COPY keel ./keel                 # code last: it changes often
USER 10001                       # not root: a bug in your app doesn't own the container
CMD ["python", "-m", "keel"]     # exec form: your app is PID 1 and receives the stop signal
```

Never `ENV MASTER_KEY=...`: anything in the image is readable by anyone who can pull it. Secrets are given at
**run** time.

### docker compose: app + Ollama

- On the compose network, containers reach each other **by service name**: the app calls `http://ollama:11434`.
  Inside a container, `localhost` is the container itself.
- **Named volumes** survive `docker compose down`: the vault (users' encrypted keys) and the models (gigabytes you
  don't want to download again).
- `${KEEL_MASTER_KEY}` reads the value from your shell: the file holds no secret and can go on GitHub.
- Ports published as `127.0.0.1:8080:8080` are reachable from your machine only, not from the whole network.
  Ollama needs no published port at all: only the app talks to it.

### CI with GitHub Actions

On every push: install, run `python checker.py ci` (fails only on a **broken** task: tasks you haven't started yet
are fine), then build the Docker image, only if the checks passed (`needs:`). A green badge on your repo = proof it works.

## 3. Check your understanding

1. Why copy `requirements.txt` and install it before copying the code?
2. Why `"1.2.3"`-pinned images rather than `:latest`?
3. In compose, the app has `base_url: http://localhost:11434`. Why does it fail, and what's the fix?
4. What's lost on `docker compose down && up` if the vault isn't on a named volume?
5. Why does the CI build job have `needs: test`?

<details><summary>Answers</summary>

1. Docker caches layers: if only the code changed, the slow `pip install` layer is reused.
2. `:latest` changes without warning: a build that worked yesterday breaks today, and you can't tell what changed.
3. `localhost` is the app container itself. Use the service name: `http://ollama:11434`.
4. Every user's saved keys: they'd all have to paste them again.
5. Don't spend time building (or ship) an image whose code fails its checks.

</details>

## 4. Tasks

You create the files (the paths matter: the checks look for them there).

| # | Create | Check |
|---|---|---|
| 1 | `deploy/Dockerfile` | `.venv\Scripts\python checker.py 0x08 1` |
| 2 | `deploy/compose.yaml` | `.venv\Scripts\python checker.py 0x08 2` |
| 3 | `.github/workflows/ci.yml` | `.venv\Scripts\python checker.py 0x08 3` |

Each check lists what's missing. Requirements in short:

- **Dockerfile**: pinned `python:3.12-slim`; installs `requirements.txt`; copies `keel/`, `llm_kit.py`,
  `platform_kit.py`, `course_kit.py`; non-root `USER`; `EXPOSE 8080`; `CMD ["python", "-m", "keel"]`; no secret.
- **compose.yaml**: services `app` (build `deploy/Dockerfile`, context `..`) and `ollama` (pinned `ollama/ollama:<version>`,
  named volume at `/root/.ollama`); app environment `KEEL_MASTER_KEY: ${KEEL_MASTER_KEY}`,
  `KEEL_USERS: ${KEEL_USERS}`, `KEEL_VAULT` inside a named volume mounted on app; `depends_on: [ollama]`; ports on
  `127.0.0.1` only.
- **ci.yml**: on push and pull_request; a test job (checkout, setup-python 3.12, `pip install -r requirements.txt`,
  `python checker.py ci`); a docker job that `needs` it and runs `docker build -f deploy/Dockerfile .`;
  `timeout-minutes` on both.

### Run it for real (after 0x09)

```bash
.venv\Scripts\python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set it as `KEEL_MASTER_KEY` and `KEEL_USERS=my-secret-key:me:acme` in your shell, then:

```bash
docker compose -f deploy/compose.yaml up -d --build
```

```bash
docker compose -f deploy/compose.yaml exec ollama ollama pull qwen3:8b
```

Open http://127.0.0.1:8080, paste `my-secret-key`, pick Ollama, URL `http://ollama:11434`, model `qwen3:8b`, Save, ask.

Commit after each task: `git add -A` then `git commit -m "0x08 task N: ..."`. After task 3, push: the Actions tab
of your GitHub repo shows the run.
