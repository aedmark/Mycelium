import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest

from lichen import checkpoint
from lichen.engine import LichenEngine
from mycelium.tests.test_chat_api import post_chat


def get_state(app):
    async def request():
        scope = {"type": "http", "method": "GET", "path": "/api/state", "query_string": b"", "headers": []}
        messages = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            messages.append(message)

        await app(scope, receive, send)
        return messages[0]["status"], json.loads(messages[1]["body"])

    return asyncio.run(request())


def narration(text):
    return json.dumps({"narration": text, "room": None, "handoff": None, "characters": []})


@pytest.fixture
def table(tmp_path, monkeypatch):
    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "active.db"))
    from lichen import api

    engine = LichenEngine()
    monkeypatch.setattr(api, "engine", engine)
    monkeypatch.setattr(api.turns, "timeout", 0.3)
    engine.start_adventure("text", None)
    return api, engine


class GatedModel:
    def __init__(self, late):
        self.late = late
        self.started = Event()
        self.release = Event()
        self.calls = 0

    def generate(self, *args, **kwargs):
        self.calls += 1
        self.started.set()
        assert self.release.wait(timeout=10)
        if self.late == "crash":
            raise RuntimeError("late worker crash")
        return narration("The bench is empty.")


@pytest.mark.parametrize("late", ["success", "crash"])
def test_abandoned_turn_cannot_change_the_saved_world(table, late):
    api, engine = table
    model = GatedModel(late)
    engine.llm = model
    before = checkpoint.capture(engine)
    transcript = list(engine.transcript)

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(post_chat, api.app, message="Wait by the door.")
        try:
            assert model.started.wait(timeout=5)
            # A read while generation is held sees only the committed turn.
            status, state = get_state(api.app)
            assert status == 200
            assert len(state["history"]) == len(transcript)
            assert state["room"]["name"] == engine.cartographer.get_room("lantern_station").name
            assert post_chat(api.app, message="Step outside.")[0] == 409
            assert pending.result(timeout=5)[0] == 504
        finally:
            model.release.set()
        assert api.turns.wait_idle(timeout=5)

    assert checkpoint.capture(engine) == before
    assert model.calls == 1
    assert LichenEngine().physics.energy.stamina == before["physics"]["energy"]["stamina"]

    engine.llm = Mock()
    engine.llm.generate.return_value = narration("The door creaks open.")
    status, state = post_chat(api.app, message="Open the door.")
    assert (status, state["response"]) == (200, "The door creaks open.")
    assert [message for message, _ in engine.transcript] == [message for message, _ in transcript] + [
        "Open the door."
    ]
    assert state["vitals"]["stamina"] == pytest.approx(before["physics"]["energy"]["stamina"] - 1.2)


def test_lost_response_retry_commits_one_action_and_one_charge(table):
    api, engine = table
    engine.llm = Mock()
    engine.llm.generate.return_value = narration("You check the latch.")
    request_id = str(uuid4())
    status, first = post_chat(api.app, message="Check the latch.", request_id=request_id)
    assert status == 200
    committed = checkpoint.capture(engine)
    turns = len(engine.transcript)

    # The reply is lost, so the browser retries the same turn ID.
    status, second = post_chat(api.app, message="Check the latch.", request_id=request_id)
    assert status == 200
    assert second["response"] == first["response"]
    assert second["vitals"] == first["vitals"]
    assert len(engine.transcript) == turns
    assert checkpoint.capture(engine) == committed
    engine.llm.generate.assert_called_once()

    reopened = LichenEngine()
    assert reopened.transcript == engine.transcript
    assert list(reopened.turn_receipts) == [request_id]
