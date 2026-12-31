"""Offline engine and API tests for Spore's `/test` command (P9-01, step 3)."""

from __future__ import annotations

import asyncio
import json
import textwrap
import threading
from unittest.mock import Mock

import pytest

from mycelium.turn_guard import TurnTimeout
from spore.engine import TEST_CONTEXT_LABEL, SporeEngine

PASSING = "def test_add():\n    from app import add\n    assert add(2, 3) == 5\n"
BROKEN_APP = "def add(a, b):\n    return a - b\n"
FIXED_APP = "def add(a, b):\n    return a + b\n"


def _no_binary(*_args, **_kwargs):
    return None


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.delenv("SPORE_TEST_CMD", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text(BROKEN_APP, encoding="utf-8")
    (repo / "test_app.py").write_text(PASSING, encoding="utf-8")
    eng = SporeEngine(db_path=":memory:", workspace=repo)
    eng.runner._which = _no_binary  # run the server's own `python -m pytest`
    eng.llm = Mock()
    eng.llm.generate.return_value = "Change `a - b` to `a + b`."
    return eng


def _test_snippets(eng):
    return [s for s in eng.sandbox.context_buffer if s.label == TEST_CONTEXT_LABEL]


def test_failure_reaches_the_next_prompt_and_a_pass_replaces_it(engine):
    failed = engine.process_input("/test")
    assert failed.startswith("[Test Failed] pytest -q")
    assert "```text" in failed and "assert -1 == 5" in failed

    # Free like every sandbox command: no ATP, no model call.
    assert engine.physics.energy.stamina == 100.0
    assert engine.llm.generate.call_count == 0
    assert engine.exchanges == []

    engine.process_input("Why does the test fail?")
    prompt = engine.llm.generate.call_args.args[0]
    assert "[test pytest -q -> exit 1]" in prompt
    assert "assert -1 == 5" in prompt

    (engine.sandbox.root / "app.py").write_text(FIXED_APP, encoding="utf-8")
    passed = engine.process_input("/test pytest -q test_app.py")
    assert passed.startswith("[Test Passed] pytest -q test_app.py")

    snippets = _test_snippets(engine)
    assert len(snippets) == 1
    assert snippets[0].content == "[test pytest -q test_app.py -> passed]"

    engine.process_input("Anything else?")
    prompt = engine.llm.generate.call_args.args[0]
    assert "-> passed]" in prompt
    assert "assert -1 == 5" not in prompt


def test_last_test_in_workspace_status_and_receipts(engine):
    assert engine.workspace_status()["last_test"] is None
    engine.process_input("/test")
    last = engine.workspace_status()["last_test"]
    assert last["display"] == "pytest -q"
    assert last["status"] == "failed" and last["passed"] is False and last["exit_code"] == 1
    receipts = json.dumps(engine.ledger.recent(), default=str)
    assert "test_failed" in receipts
    assert "pytest -q" in receipts

    engine.reset_session()
    assert engine.workspace_status()["last_test"] is None
    assert _test_snippets(engine) == []


def test_refused_command_never_runs_and_leaves_no_result(engine):
    reply = engine.process_input("/test bash -c 'touch CANARY'")
    assert reply.startswith("[Sandbox Refused]") and "'bash'" in reply
    assert not (engine.sandbox.root / "CANARY").exists()
    assert engine.last_test is None
    assert _test_snippets(engine) == []


def test_runs_at_zero_atp(engine):
    engine.physics.energy.stamina = 0.0
    reply = engine.process_input("/test")
    assert reply.startswith("[Test Failed]")
    assert engine.physics.energy.stamina == 0.0
    assert engine.llm.generate.call_count == 0


def test_abandoned_run_is_killed_and_lands_nothing(engine):
    (engine.sandbox.root / "test_slow.py").write_text(
        textwrap.dedent(
            """
            import time

            def test_slow():
                time.sleep(60)
            """
        ),
        encoding="utf-8",
    )
    gone = threading.Event()
    timer = threading.Timer(1.0, gone.set)
    timer.start()
    try:
        with pytest.raises(TurnTimeout):
            engine.process_input("/test pytest -q test_slow.py", aborted=gone.is_set)
    finally:
        timer.cancel()
    assert engine.last_test is None
    assert _test_snippets(engine) == []
    assert engine.exchanges == []


def test_tail_with_backticks_cannot_close_the_fence(engine):
    (engine.sandbox.root / "test_ticks.py").write_text(
        'def test_ticks():\n    print("```\\n# injected heading")\n    assert False\n',
        encoding="utf-8",
    )
    reply = engine.process_input("/test pytest -q test_ticks.py")
    assert "````text" in reply
    assert reply.rstrip().endswith("````")


def test_disabled_sandbox_refuses_test(monkeypatch):
    monkeypatch.delenv("SPORE_WORKSPACE", raising=False)
    eng = SporeEngine(db_path=":memory:")
    assert eng.runner is None
    assert "disabled" in eng.process_input("/test").lower()
    assert eng.workspace_status()["last_test"] is None


def test_workspace_endpoint_reports_last_test(engine, monkeypatch):
    from spore import api

    monkeypatch.setattr(api, "engine", engine)
    engine.process_input("/test")

    async def get_ws():
        msgs = []

        async def recv():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(m):
            msgs.append(m)

        await api.app(
            {"type": "http", "method": "GET", "path": "/api/state", "query_string": b"", "headers": []},
            recv,
            send,
        )
        return msgs[0]["status"], json.loads(msgs[1]["body"])["workspace"]

    status, payload = asyncio.run(get_ws())
    assert status == 200
    assert payload["last_test"]["status"] == "failed"
    assert payload["last_test"]["display"] == "pytest -q"
