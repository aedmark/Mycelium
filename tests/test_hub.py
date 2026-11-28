import asyncio
import json
from io import BytesIO
from urllib.error import URLError

import hub
from mycelium.config import load_config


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
    assert data["onboarded"] is False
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
            "models": {
                "core": {"model": "gemma4:12b", "think": False},
                "lichen": {"model": "gemma4:12b", "think": False},
                "muscaria": {"model": "mistral-nemo:latest", "think": None},
                "spore": {"model": "gemma4:12b", "think": False},
            },
        },
    )
    assert status == 200
    data = json.loads(raw)
    assert data["onboarded"] is True
    assert data["apps"]["lichen"]["model"] == "gemma4:12b"
    assert data["apps"]["lichen"]["think"] is False
    assert load_config()["models"]["lichen"]["model"] == "gemma4:12b"

    for mount_prefix, expected_model in [
        ("/chat", "gemma4:12b"),
        ("/lichen", "gemma4:12b"),
        ("/muscaria", "mistral-nemo:latest"),
        ("/spore", "gemma4:12b"),
    ]:
        sub_status, sub_raw, _ = _asgi_call(hub_app, "GET", f"{mount_prefix}/api/models")
        assert sub_status == 200
        assert json.loads(sub_raw)["current"] == expected_model
