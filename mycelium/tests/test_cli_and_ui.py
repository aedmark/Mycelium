"""Offline tests for Phase 7 CLI launcher and shared XSS-safe Markdown renderer (P7-01, P7-02)."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

from mycelium.api import create_app
from mycelium.cli import main as cli_main
from mycelium.core_engine import MyceliumEngine
from mycelium.tests.test_chat_api import StubOllama


def _get_raw(app, path: str) -> tuple[int, bytes, list]:
    async def run():
        msgs = []
        sent_request = False

        async def recv():
            nonlocal sent_request
            if not sent_request:
                sent_request = True
                return {"type": "http.request", "body": b"", "more_body": False}
            # Park subsequent calls so Starlette's FileResponse disconnect listener yields
            # until the response finishes and cancels the listener task.
            await asyncio.Event().wait()

        async def send(m):
            msgs.append(m)
        await app(
            {"type": "http", "method": "GET", "path": path, "query_string": b"", "headers": []},
            recv,
            send,
        )
        return msgs[0]["status"], b"".join(m.get("body", b"") for m in msgs[1:]), msgs[0].get("headers", [])
    return asyncio.run(run())


def test_cli_routes_hub_standalone_workspace_and_doctor(tmp_path, monkeypatch):
    monkeypatch.delenv("SPORE_WORKSPACE", raising=False)
    monkeypatch.delenv("SPORE_VERIFY_CMD", raising=False)
    started: list[tuple[str, str, int]] = []

    def fake_server(target: str, host: str, port: int) -> None:
        started.append((target, host, port))

    # Default launches Unified Hub via collision-free mycelium_hub package.
    assert cli_main([], run_server=fake_server) == 0
    assert started[-1] == ("mycelium_hub.app:app", "127.0.0.1", 42069)

    # --workspace and --verify-cmd configure Spore env vars cleanly.
    assert cli_main(
        ["hub", "--host", "0.0.0.0", "--port", "9001", "--workspace", str(tmp_path), "--verify-cmd", "pytest -q"],
        run_server=fake_server,
    ) == 0
    assert started[-1] == ("mycelium_hub.app:app", "0.0.0.0", 9001)
    assert os.environ["SPORE_WORKSPACE"] == str(tmp_path.resolve())
    assert os.environ["SPORE_VERIFY_CMD"] == "pytest -q"

    # Standalone shortcuts map to string targets without importing fruiting bodies.
    for cmd, expected_target in [
        ("core", "mycelium.api:app"),
        ("lichen", "lichen.api:app"),
        ("muscaria", "muscaria.api:app"),
        ("spore", "spore.api:app"),
    ]:
        assert cli_main([cmd], run_server=fake_server) == 0
        assert started[-1][0] == expected_target

    # Invalid workspace directory fails fast with exit code 2.
    assert cli_main(["hub", "--workspace", str(tmp_path / "does-not-exist")], run_server=fake_server) == 2

    # Doctor subcommand passes probe flag properly.
    doctor_calls: list[bool] = []
    assert cli_main(["doctor", "--no-probe"], run_doctor_fn=lambda probe: (doctor_calls.append(probe), 0)[1]) == 0
    assert doctor_calls == [False]
    assert cli_main(["doctor"], run_doctor_fn=lambda probe: (doctor_calls.append(probe), 0)[1]) == 0
    assert doctor_calls == [False, True]


def test_safe_markdown_js_served_and_never_uses_inner_html(tmp_path):
    app = create_app(MyceliumEngine(StubOllama()), database=tmp_path / "chat.db")
    status, body, headers = _get_raw(app, "/api/ui/safe_markdown.js")
    assert status == 200
    text = body.decode("utf-8")
    assert "renderSafeMarkdown" in text
    assert ".innerHTML" not in text
    assert ".outerHTML" not in text
    assert "document.write" not in text

    # Also verify the static file directly exists and matches.
    src = (Path(__file__).resolve().parent.parent / "static" / "safe_markdown.js").read_text(encoding="utf-8")
    assert src == text
