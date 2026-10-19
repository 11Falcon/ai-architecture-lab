"""Checks for 0x08. Run: python checker.py 0x08 [task]

These read your deploy files. Docker isn't needed for the checks (but try the commands in the README for real).
"""
import re

from course_kit import ROOT


def _yaml(rel):
    try:
        import yaml
    except ImportError:
        raise NotImplementedError("install pyyaml: python -m pip install -r requirements.txt") from None
    path = ROOT / rel
    if not path.exists():
        raise NotImplementedError(f"create {rel} (see the README)")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _pinned(image):
    tag = image.rsplit("/", 1)[-1]
    return ":" in tag and re.search(r":v?\d", tag) and not tag.endswith(":latest")


def test_task_1_dockerfile():
    path = ROOT / "deploy" / "Dockerfile"
    if not path.exists():
        raise NotImplementedError("create deploy/Dockerfile (see the README)")
    df = path.read_text(encoding="utf-8")
    froms = re.findall(r"^FROM\s+(\S+)", df, re.M | re.I)
    assert froms and all(_pinned(f) for f in froms), f"pin the base image version, never :latest ({froms})"
    assert re.search(r"requirements\.txt", df) and re.search(r"pip install", df), "install requirements.txt"
    copies = " ".join(re.findall(r"^COPY\s+(.+)$", df, re.M))
    for f in ("keel", "llm_kit.py", "platform_kit.py", "course_kit.py"):
        assert f in copies, f"COPY {f} into the image"
    assert re.search(r"^USER\s+(?!root\b|0\b)\S+", df, re.M), "run as a non-root USER"
    assert re.search(r"^EXPOSE\s+8080", df, re.M), "EXPOSE 8080"
    cmd = re.findall(r"^CMD\s+(.+)$", df, re.M)
    assert cmd and cmd[-1].strip().startswith("[") and "keel" in cmd[-1], \
        'exec form: CMD ["python", "-m", "keel"] (so the app is PID 1 and gets the stop signal)'
    assert not re.search(r"^(ENV|ARG)\s+.*(MASTER_KEY|USERS|API_KEY)", df, re.M), "no secrets baked into the image"


def test_task_2_compose():
    c = _yaml("deploy/compose.yaml")
    svc = c.get("services", {})
    assert {"app", "ollama"} <= set(svc), f"two services: app and ollama (got {sorted(svc)})"
    app, oll = svc["app"], svc["ollama"]
    assert str((app.get("build") or {}).get("dockerfile", "")).endswith("Dockerfile"), "app builds deploy/Dockerfile"
    env = app.get("environment") or {}
    assert isinstance(env, dict), "write environment as a mapping (KEY: value)"
    for k in ("KEEL_MASTER_KEY", "KEEL_USERS"):
        assert str(env.get(k, "")).startswith("${"), f"{k}: take it from your shell (${{{k}}}), never write the value here"
    named = c.get("volumes") or {}
    mounts = [str(v).split(":") for v in app.get("volumes") or []]
    vault = str(env.get("KEEL_VAULT", ""))
    assert any(m[0] in named and vault.startswith(m[1].rstrip("/") + "/") for m in mounts if len(m) > 1), \
        "KEEL_VAULT must be inside a NAMED volume, or every user's keys are lost at the next deploy"
    assert "ollama" in oll.get("image", "") and _pinned(oll.get("image", "")), "a pinned ollama/ollama image"
    assert any(str(v).split(":")[0] in named and ":/root/.ollama" in str(v) for v in oll.get("volumes") or []), \
        "the models in a named volume at /root/.ollama (or every restart downloads gigabytes again)"
    dep = app.get("depends_on") or []
    assert "ollama" in dep, "app depends_on ollama"
    for name, s in svc.items():
        for p in s.get("ports") or []:
            assert str(p).startswith("127.0.0.1:"), f"{name}: publish ports on 127.0.0.1 only ({p})"


def test_task_3_ci():
    wf = _yaml(".github/workflows/ci.yml")
    on = wf.get("on", wf.get(True))   # YAML reads a bare `on:` as the boolean True
    assert on, "add triggers (on: push / pull_request)"
    jobs = wf.get("jobs") or {}
    assert len(jobs) >= 2, "two jobs: one runs the checks, one builds the Docker image"
    steps = lambda j: " ".join(str(s.get("run", "")) + " " + str(s.get("uses", "")) for s in j.get("steps") or [])
    test_jobs = [n for n, j in jobs.items() if "checker.py ci" in steps(j)]
    build_jobs = [n for n, j in jobs.items() if "docker build" in steps(j)]
    assert test_jobs, "a job runs: python checker.py ci"
    assert build_jobs, "a job runs: docker build -f deploy/Dockerfile ."
    for n in test_jobs:
        assert "actions/checkout" in steps(jobs[n]) and "setup-python" in steps(jobs[n]), f"{n}: checkout + setup-python"
        assert "requirements.txt" in steps(jobs[n]), f"{n}: install requirements.txt"
    for n in build_jobs:
        needs = jobs[n].get("needs") or []
        needs = [needs] if isinstance(needs, str) else needs
        assert any(t in needs for t in test_jobs), f"{n}: needs the test job (don't build what doesn't pass)"
    for n, j in jobs.items():
        assert j.get("timeout-minutes"), f"{n}: set timeout-minutes (a stuck job burns your free minutes)"
