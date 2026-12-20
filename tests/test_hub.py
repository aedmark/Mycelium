import asyncio
import json
from io import BytesIO
from urllib.error import URLError

import pytest

import hub
from mycelium.config import load_config
from mycelium_hub.app import APP_REGISTRY


@pytest.fixture(autouse=True)
def unchosen_models():
    """The mounted engines are built at import, before config isolation, and outlive each test.

    Start every test from "no model chosen" so a developer's own config or an earlier test cannot leak in.
    """
    saved = {k: (m["get_llm"]().model, m["get_llm"]().think) for k, m in APP_REGISTRY.items()}
    for meta in APP_REGISTRY.values():
        meta["get_llm"]().model = ""
    yield
    for key, (model, think) in saved.items():
        llm = APP_REGISTRY[key]["get_llm"]()
        llm.model, llm.think = model, think


def _asgi_call(app, method: str, path: str, body: dict | None = None) -> tuple[int, bytes, list]:
    raw_body = json.dumps(body).encode() if body is not None else b""

    async def run():
        messages = []
        sent = False

        async def receive():
            nonlocal sent
            if sent:
                # Park subsequent calls so Starlette's FileResponse disconnect listener
                # doesn't cancel body streaming before the response completes.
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
        body_bytes = b"".join(m.get("body", b"") for m in messages[1:])
        return messages[0]["status"], body_bytes, messages[0].get("headers", [])

    return asyncio.run(run())


def test_hub_serves_ui_and_handles_offline_ollama(monkeypatch):
    def offline(*args, **kwargs):
        raise URLError("connection refused")

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", offline)
    hub_app = hub.create_hub_app()

    status, html, _ = _asgi_call(hub_app, "GET", "/")
    assert status == 200
    assert b"Mycelium Network Hub" in html

    status, raw, _ = _asgi_call(hub_app, "GET", "/api/hub/status")
    assert status == 200
    data = json.loads(raw)
    assert data["onboarded"] is False and data["needs_setup"] is True
    assert data["default_model"] == "" and all(a["model"] == "" for a in data["apps"].values())
    assert data["ollama_ok"] is False
    assert set(data["apps"].keys()) == {"core", "lichen", "muscaria", "spore"}


def test_hub_onboard_updates_all_mounted_engines_and_persists(monkeypatch):
    def fake_tags(request, *, timeout):
        return BytesIO(b'{"models": [{"name": "gemma4:12b"}, {"name": "mistral-nemo:latest"}]}')

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_tags)
    hub_app = hub.create_hub_app()

    status, raw, _ = _asgi_call(
        hub_app,
        "POST",
        "/api/hub/onboard",
        {
            "ollama_host": "http://127.0.0.1:11434",
            "default_model": "gemma4:12b",
            "models": {
                "core": {"model": "", "think": False},
                "lichen": {"model": "", "think": False},
                "muscaria": {"model": "mistral-nemo:latest", "think": None},
                "spore": {"model": "", "think": False},
            },
        },
    )
    assert status == 200
    data = json.loads(raw)
    assert data["onboarded"] is True and data["needs_setup"] is False
    assert data["default_model"] == "gemma4:12b" and load_config()["default_model"] == "gemma4:12b"
    assert data["apps"]["muscaria"]["override"] == "mistral-nemo:latest"
    assert data["apps"]["spore"]["override"] == ""
    assert data["apps"]["lichen"]["model"] == "gemma4:12b"
    assert data["apps"]["lichen"]["think"] is False
    assert load_config()["models"]["lichen"]["model"] == ""  # follows the default rather than copying it

    for mount_prefix, expected_model in [
        ("/chat", "gemma4:12b"),
        ("/lichen", "gemma4:12b"),
        ("/muscaria", "mistral-nemo:latest"),
        ("/spore", "gemma4:12b"),
    ]:
        sub_status, sub_raw, _ = _asgi_call(hub_app, "GET", f"{mount_prefix}/api/models")
        assert sub_status == 200
        assert json.loads(sub_raw)["current"] == expected_model


def test_onboarding_requires_an_installed_default_model(monkeypatch):
    def fake_tags(request, *, timeout):
        return BytesIO(b'{"models": [{"name": "qwen4:latest"}]}')

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_tags)
    hub_app = hub.create_hub_app()

    status, raw, _ = _asgi_call(hub_app, "POST", "/api/hub/onboard", {"default_model": "  "})
    assert status == 422 and "default model" in json.loads(raw)["error"]

    status, raw, _ = _asgi_call(hub_app, "POST", "/api/hub/onboard", {"default_model": "gemma4:12b"})
    assert status == 422 and "Not installed" in json.loads(raw)["error"] and "gemma4:12b" in json.loads(raw)["error"]
    assert load_config()["onboarded"] is False

    status, raw, _ = _asgi_call(hub_app, "POST", "/api/hub/onboard", {"default_model": "qwen4:latest"})
    data = json.loads(raw)
    assert status == 200 and not data["needs_setup"]
    assert all(a["model"] == "qwen4:latest" for a in data["apps"].values())


def test_setup_returns_when_an_app_has_no_model(monkeypatch):
    from mycelium.config import save_config

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", lambda *a, **k: BytesIO(b'{"models": []}'))
    cfg = load_config()
    cfg["onboarded"] = True  # an old config that never chose a model
    save_config(cfg)
    status, raw, _ = _asgi_call(hub.create_hub_app(), "GET", "/api/hub/status")
    assert json.loads(raw)["needs_setup"] is True


def test_onboarding_saves_three_way_reasoning(monkeypatch):
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen",
                        lambda *a, **k: BytesIO(b'{"models": [{"name": "qwen4:latest"}, {"name": "llama3.1:8b"}]}'))
    import sys

    # mycelium_hub exports the FastAPI app under the module's own name, so patch the module object directly.
    monkeypatch.setattr(sys.modules["mycelium_hub.app"], "ollama_reasoning_supported",
                        lambda host, model, timeout=3.0: model == "qwen4:latest")
    hub_app = hub.create_hub_app()
    status, raw, _ = _asgi_call(hub_app, "POST", "/api/hub/onboard", {
        "default_model": "qwen4:latest",
        "models": {"core": {"reasoning": "on"}, "lichen": {"reasoning": "model"},
                   "muscaria": {"think": False}, "spore": {"reasoning": "off"}},
    })
    data = json.loads(raw)
    assert status == 200
    assert {k: a["reasoning"] for k, a in data["apps"].items()} == {
        "core": "on", "lichen": "model", "muscaria": "off", "spore": "off"}
    assert load_config()["models"]["lichen"]["think"] is None and load_config()["models"]["core"]["think"] is True
    assert data["reasoning_models"] == {"qwen4:latest": True, "llama3.1:8b": False}
