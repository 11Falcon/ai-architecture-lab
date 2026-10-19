"""Checks for 0x07. Run: python checker.py 0x07 [task]

Task 4 starts the simulated providers as REAL HTTP servers: the URL the user types is where calls really go.
"""
import contextlib
import ipaddress
import json
import tempfile
from pathlib import Path

import llm_kit as K
from course_kit import RealClock

AKEY, OKEY = K.PROVIDER_KEYS["anthropic"], K.PROVIDER_KEYS["openai"]
DNS = {"api.openai.com": ["162.159.140.245"], "metadata.evil.com": ["169.254.169.254"],
       "mixed.example.com": ["93.184.216.34", "10.0.0.5"], "localhost": ["127.0.0.1"], "lan.example.com": ["192.168.1.20"]}


def fake_resolve(host):
    with contextlib.suppress(ValueError):
        return [str(ipaddress.ip_address(host))]
    if host not in DNS:
        raise OSError(f"unknown host {host}")
    return DNS[host]


def no_dns(host):
    raise AssertionError(f"hosted=False must not look anything up (resolved {host!r})")


def _master():
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise NotImplementedError("install cryptography: python -m pip install -r requirements.txt") from None
    return Fernet.generate_key()


def test_task_1_split_thinking():
    from keel.byom import split_thinking
    cases = {
        "<think>I should greet.</think>\n\nHello!": ("Hello!", "I should greet."),
        "plain answer ": ("plain answer", ""),
        "<think>a</think>X <think>b</think>Y": ("X Y", "a\nb"),
        "Hi <think>cut by max_tokens": ("Hi", "cut by max_tokens"),
        "<think>\n</think>Hi": ("Hi", ""),
        "": ("", ""),
    }
    for text, want in cases.items():
        assert tuple(split_thinking(text)) == want, f"split_thinking({text!r}) = {split_thinking(text)!r}, want {want!r}"


def test_task_2_key_vault():
    from keel.byom import KeyVault
    master, other = _master(), _master()
    with tempfile.TemporaryDirectory() as d:
        path = str(Path(d) / "vault.json")
        v = KeyVault(master, path)
        v.put("alice", "anthropic", AKEY)
        v.put("bob", "openai", OKEY)
        assert v.get("alice", "anthropic") == AKEY and v.get("bob", "openai") == OKEY
        assert v.get("alice", "openai") is None and v.get("carol", "anthropic") is None
        assert v.masked("alice", "anthropic") == "****" + AKEY[-4:] and v.masked("carol", "openai") is None
        text = Path(path).read_text(encoding="utf-8")
        json.loads(text)
        assert AKEY not in text and OKEY not in text, "the file must hold encrypted keys only"
        assert KeyVault(master, path).get("bob", "openai") == OKEY, "a restarted app reads the keys back"
        try:
            KeyVault(other, path).get("bob", "openai")
            raise AssertionError("a different master key must not decrypt the keys")
        except AssertionError:
            raise
        except Exception:  # noqa: BLE001 - cryptography raises InvalidToken
            pass


def test_task_3_validate_endpoint():
    from keel.byom import validate_endpoint
    assert validate_endpoint("https://API.openai.com/", True, fake_resolve) == "https://api.openai.com"
    assert validate_endpoint("https://api.openai.com:8443", True, fake_resolve) == "https://api.openai.com:8443"
    refused = {
        "http://api.openai.com": "hosted: https only",
        "https://metadata.evil.com": "resolves to 169.254.169.254 (cloud metadata)",
        "https://169.254.169.254": "the metadata IP itself",
        "https://mixed.example.com": "one of its addresses is private",
        "https://localhost:11434": "your server's own localhost",
        "https://lan.example.com": "a private network address",
        "https://nowhere.example.com": "doesn't resolve",
        "ftp://api.openai.com": "not http(s)",
        "https://user:pw@api.openai.com": "a password in the URL",
        "https://api.openai.com/v1/chat": "a path",
        "https://api.openai.com/?x=1": "a query",
        "not a url": "not a URL",
    }
    for url, why in refused.items():
        try:
            validate_endpoint(url, True, fake_resolve)
        except ValueError:
            continue
        raise AssertionError(f"validate_endpoint({url!r}, hosted=True) must raise ValueError: {why}")
    assert validate_endpoint("http://localhost:11434", False, no_dns) == "http://localhost:11434"
    assert validate_endpoint("http://ollama:11434/", False, no_dns) == "http://ollama:11434"
    for url in ("ftp://localhost", "http://u:p@localhost:11434", "http://localhost:11434/api/chat"):
        try:
            validate_endpoint(url, False, no_dns)
            raise AssertionError(f"{url!r}: the URL-shape rules apply when hosted=False too")
        except ValueError:
            pass


@contextlib.contextmanager
def _providers():
    provs = K.standard_providers()
    servers = {n: K.serve_provider(p) for n, p in provs.items()}
    try:
        yield provs, {n: url for n, (_, url) in servers.items()}
    finally:
        for s, _ in servers.values():
            s.shutdown()
            s.server_close()


def test_task_4_user_models():
    from keel.byom import KeyVault, SettingsError, UserModels
    from keel.types import AuthError, LLMRequest, Message
    ask = lambda model: LLMRequest(model, [Message("user", "Hello")])
    with _providers() as (provs, urls):
        m = UserModels(KeyVault(_master()), RealClock())
        assert m.view("alice") is None
        try:
            m.gateway_for("alice")
            raise AssertionError("no model chosen yet -> LookupError")
        except LookupError:
            pass
        view = m.save("alice", {"provider": "anthropic", "model": "claude-sim-large", "base_url": urls["anthropic"],
                                "api_key": AKEY})
        assert view == {"provider": "anthropic", "model": "claude-sim-large", "base_url": urls["anthropic"],
                        "api_key": "****" + AKEY[-4:]}, view
        gw, alias = m.gateway_for("alice")
        r = gw.complete(ask(alias))
        assert r.model == "claude-sim-large" and provs["anthropic"].calls[-1]["headers"]["x-api-key"] == AKEY
        # THE point of the module: one settings change, the next call goes to another model
        m.save("alice", {"provider": "ollama", "model": "llama-sim-8b", "base_url": urls["ollama"]})
        gw, alias = m.gateway_for("alice")
        assert gw.complete(ask(alias)).model == "llama-sim-8b" and len(provs["ollama"].calls) == 1
        # switching back: the anthropic key is still in the vault, no need to paste it again
        m.save("alice", {"provider": "anthropic", "model": "claude-sim-small", "base_url": urls["anthropic"]})
        gw, alias = m.gateway_for("alice")
        assert gw.complete(ask(alias)).model == "claude-sim-small"
        # every error at once, nothing saved
        try:
            m.save("bob", {"provider": "mistral", "model": ""})
            raise AssertionError("invalid settings -> SettingsError")
        except SettingsError as e:
            fields = {err.split(":")[0] for err in e.errors}
            assert {"provider", "model"} <= fields, f"collect EVERY error, each starting with its field (got {e.errors})"
        try:
            m.save("bob", {"provider": "openai", "model": "gpt-sim-mini", "base_url": urls["openai"]})
            raise AssertionError("openai needs a key and bob has none")
        except SettingsError as e:
            assert any(err.startswith("api_key") for err in e.errors), e.errors
        assert m.view("bob") is None, "a refused save stores nothing"
        m.save("bob", {"provider": "openai", "model": "gpt-sim-mini", "base_url": urls["openai"], "api_key": "sk-sim-wrong-0000"})
        gw, alias = m.gateway_for("bob")
        try:
            gw.complete(ask(alias))
            raise AssertionError("a wrong key -> AuthError")
        except AuthError:
            pass
        assert m.view("alice")["model"] == "claude-sim-small", "bob's settings never touch alice's"
    hosted = UserModels(KeyVault(_master()), RealClock(), hosted=True, resolve=fake_resolve)
    for url in ("https://metadata.evil.com", "http://localhost:11434"):
        try:
            hosted.save("zoe", {"provider": "ollama", "model": "qwen3:8b", "base_url": url})
            raise AssertionError(f"hosted: {url} must be refused")
        except SettingsError as e:
            assert any(err.startswith("base_url") for err in e.errors), e.errors
