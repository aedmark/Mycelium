import asyncio
import json
from io import BytesIO
from pathlib import Path

from mycelium.api import create_app
from mycelium.config import get_config_path, load_config, resolve_model_settings, save_config
from mycelium.llm import list_ollama_models


def _asgi_request(app, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    raw_body = json.dumps(body).encode() if body is not None else b""

    async def run():
        messages = []
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                await asyncio.Event().wait()
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "method": method,
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "headers": [(b"content-type", b"application/json")] if body is not None else [],
        }
        await app(scope, receive, send)
        return messages[0]["status"], json.loads(messages[1]["body"])

    return asyncio.run(run())


def test_config_resolves_home_dir_and_priority(tmp_path, monkeypatch):
    monkeypatch.delenv("MYCELIUM_CONFIG_PATH", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert get_config_path() == tmp_path / "xdg" / "mycelium" / "config.json"

    cfg = load_config()
    assert cfg["onboarded"] is False
    # Mycelium ships no model: nothing resolves until the person chooses one.
    assert cfg["default_model"] == "" and cfg["models"]["core"]["model"] == ""
    assert resolve_model_settings("core")[:2] == ("", False)
    assert resolve_model_settings("lichen")[0] == ""

    cfg["default_model"] = "qwen4:latest"
    cfg["models"]["lichen"]["model"] = "gemma4:12b"
    cfg["onboarded"] = True
    save_config(cfg)

    model, think, host = resolve_model_settings("lichen")
    assert model == "gemma4:12b"  # the app's own choice beats the default
    assert think is None
    assert host == "http://127.0.0.1:11434"
    assert resolve_model_settings("spore")[0] == "qwen4:latest"  # no override: the default

    monkeypatch.setenv("MYCELIUM_DEFAULT_MODEL", "llama3.1:8b")
    assert resolve_model_settings("spore")[0] == "llama3.1:8b"
    assert resolve_model_settings("lichen")[0] == "gemma4:12b"
    monkeypatch.delenv("MYCELIUM_DEFAULT_MODEL")

    monkeypatch.setenv("LICHEN_MODEL", "qwen3:8b")
    assert resolve_model_settings("lichen")[0] == "qwen3:8b"


def test_list_ollama_models_and_core_model_switch(tmp_path, monkeypatch):
    def fake_tags(request, *, timeout):
        assert request.full_url.endswith("/api/tags")
        return BytesIO(b'{"models": [{"name": "mistral-nemo:latest"}, {"name": "gemma4:12b"}]}')

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_tags)
    ok, models, err = list_ollama_models()
    assert (ok, models, err) == (True, ["gemma4:12b", "mistral-nemo:latest"], None)

    monkeypatch.setenv("MYCELIUM_DEFAULT_MODEL", "gemma4:12b")
    app = create_app(database=tmp_path / "chat.db")
    status, data = _asgi_request(app, "GET", "/api/models")
    assert status == 200
    assert data["current"] == "gemma4:12b"
    assert data["available"] == ["gemma4:12b", "mistral-nemo:latest"]

    status, switched = _asgi_request(app, "POST", "/api/model", {"model": "mistral-nemo:latest"})
    assert status == 200
    assert switched["current"] == "mistral-nemo:latest"
    assert load_config()["models"]["core"]["model"] == "mistral-nemo:latest"


def test_a_model_that_cannot_write_is_not_offered(monkeypatch):
    tags = (b'{"models": [{"name": "gemma4:12b", "capabilities": ["completion", "vision"]},'
            b' {"name": "nomic-embed-text:latest", "capabilities": ["embedding"]}, {"name": "older:latest"}]}')
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", lambda request, *, timeout: BytesIO(tags))
    assert list_ollama_models()[1] == ["gemma4:12b", "older:latest"]
