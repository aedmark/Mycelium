import asyncio
import json
import sqlite3
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event

import pytest

from mycelium.api import create_app
from mycelium.chat_store import ChatStore
from mycelium.core_engine import MAX_EXCHANGES, MyceliumEngine
from mycelium.llm import OllamaInterface


class StubOllama:
    def __init__(self, *replies):
        self.replies = deque(replies)
        self.prompts = []

    def generate(self, prompt, temperature=0.7, **_):
        self.prompts.append(prompt)
        if self.replies:
            return self.replies.popleft()
        return "A direct reply."


def post_chat(app, path="/api/chat", **body):
    async def request():
        scope = {
            "type": "http",
            "method": "POST",
            "path": path,
            "query_string": b"",
            "headers": [(b"content-type", b"application/json")],
        }
        messages = []
        request_body = iter([json.dumps(body).encode()])

        async def receive():
            payload = next(request_body, None)
            if payload is not None:
                return {"type": "http.request", "body": payload}
            await asyncio.Event().wait()

        async def send(message):
            messages.append(message)

        await app(scope, receive, send)
        return messages[0]["status"], json.loads(messages[1]["body"])

    return asyncio.run(request())


def test_core_chat_sends_the_chosen_model_with_the_tested_prompt(tmp_path, monkeypatch):
    """D-019: no model ships; Core Chat keeps D-005's tested prompt and reasoning off with whatever is chosen."""
    monkeypatch.setenv("MYCELIUM_DEFAULT_MODEL", "gemma4:12b")
    requests = []

    def capture_request(request, *, timeout):
        requests.append(json.loads(request.data))
        return BytesIO(b'{"response": "A fern named Juniper."}')

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", capture_request)
    app = create_app(database=tmp_path / "chat.db")

    status, result = post_chat(app, message="I named my fern Juniper.")

    assert (status, result["response"]) == (200, "A fern named Juniper.")
    payload, = requests
    assert payload["model"] == "gemma4:12b"
    assert payload["think"] is False
    assert payload["options"]["temperature"] == 0.7
    assert payload["prompt"].startswith("You are Mycelium. Talk with the person in plain, ordinary language.")
    assert "Ground replies in what the person actually said." in payload["prompt"]

    # A client with no model refuses before any request rather than guessing a name.
    assert OllamaInterface().generate("Hello") is None
    assert len(requests) == 1


def sample_snapshot():
    key = {"id": "aa579b32-b817-4c87-a448-0f8378468287", "name": "Brass Key", "contents": []}
    return {
        "version": 1,
        "source": "lichen",
        "captured_at": "2026-11-26T16:00:00Z",
        "room": {"id": "hall", "name": "Hall"},
        "exits": [{"direction": "SOUTH", "target": "workshop"}],
        "visible_items": [],
        "inventory": [key],
        "last_pickup": {"item": key, "room": {"id": "workshop", "name": "Workshop"}},
    }


def test_chat_saves_snapshot_and_answers_pickup_after_restart(tmp_path):
    database = tmp_path / "chat.db"
    app = create_app(MyceliumEngine(StubOllama()), database=database)
    _, session = post_chat(app, "/api/chat/session")
    session_id = session["session_id"]
    snapshot = sample_snapshot()

    status, stored = post_chat(app, "/api/chat/snapshot", session_id=session_id, snapshot=snapshot)
    assert status == 200
    assert stored["adventure_snapshot"] == snapshot

    model = StubOllama()
    restarted = create_app(MyceliumEngine(model), database=database)
    status, restored = post_chat(restarted, "/api/chat/resume", session_id=session_id)
    assert status == 200
    assert restored["adventure_snapshot"] == snapshot
    assert restored["exchanges"] == []

    status, response = post_chat(
        restarted, session_id=session_id, expected_exchanges=0, message="Where did I pick up the brass key?"
    )
    assert status == 200
    assert response["response"] == "In the saved Lichen snapshot, you picked up Brass Key in Workshop."
    assert model.prompts == []

    _, unknown = post_chat(restarted, session_id=session_id, message="Where did I pick up the lantern?")
    assert unknown["response"] == "The saved Lichen snapshot has no confirmed pickup for that item."
    assert model.prompts == []

    post_chat(restarted, session_id=session_id, message="What is the current room in the snapshot?")
    assert "Saved Lichen snapshot (fictional game state at capture time)" in model.prompts[-1]
    assert '"name":"Hall"' in model.prompts[-1]
    post_chat(restarted, message="What is the current room?")
    assert "Saved Lichen snapshot" not in model.prompts[-1]


def test_snapshot_keeps_packed_contents_for_core_chat(tmp_path):
    model = StubOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    _, session = post_chat(app, "/api/chat/session")
    snapshot = sample_snapshot()
    key = snapshot["inventory"][0]
    snapshot["inventory"] = [
        {"id": "4d1b9a3e-2a2c-4d70-9a1c-0f5f0b6f1f7a", "name": "Flask", "contents": [key]},
    ]
    # A file written before containers has no contents key at all.
    legacy = sample_snapshot()
    legacy["inventory"] = [{"id": key["id"], "name": "Brass Key"}]

    status, stored = post_chat(app, "/api/chat/snapshot", session_id=session["session_id"], snapshot=snapshot)
    assert status == 200
    assert stored["adventure_snapshot"]["inventory"][0]["contents"][0]["name"] == "Brass Key"

    post_chat(app, session_id=session["session_id"], expected_exchanges=0, message="What is in the flask?")
    assert f'"contents":[{{"id":"{key["id"]}","name":"Brass Key","contents":[]}}]' in model.prompts[-1]

    from mycelium.adventure_snapshot import AdventureSnapshot
    assert AdventureSnapshot.model_validate(legacy).inventory[0].contents == ()


def test_invalid_or_credential_snapshot_leaves_saved_context_intact(tmp_path):
    model = StubOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    _, session = post_chat(app, "/api/chat/session")
    session_id = session["session_id"]
    snapshot = sample_snapshot()
    assert post_chat(app, "/api/chat/snapshot", session_id=session_id, snapshot=snapshot)[0] == 200

    invalid = {**snapshot, "version": 2, "instructions": "A message from another app."}
    status, error = post_chat(app, "/api/chat/snapshot", session_id=session_id, snapshot=invalid)
    assert (status, error["error"]["code"]) == (422, "invalid_request")

    credential = {**snapshot, "room": {"id": "hall", "name": "password: violet-cabin"}}
    status, error = post_chat(app, "/api/chat/snapshot", session_id=session_id, snapshot=credential)
    assert (status, error["error"]["code"]) == (422, "credential_withheld")
    assert "violet-cabin" not in json.dumps(error)
    assert model.prompts == []
    assert post_chat(app, "/api/chat/resume", session_id=session_id)[1]["adventure_snapshot"] == snapshot


def test_chat_starts_on_user_input_and_keeps_sessions_separate(tmp_path):
    model = StubOllama("The fern is yours.", "A walk sounds nice.", "You picked fern.")
    engine = MyceliumEngine(model)
    app = create_app(engine, database=tmp_path / "chat.db")
    assert model.prompts == []
    assert list(tmp_path.iterdir()) == []

    status, first = post_chat(app, message="My plant is a fern.")
    assert status == 200
    assert model.prompts[0].endswith("USER: My plant is a fern.\n")
    assert "Earlier chat exchanges (JSON):" not in model.prompts[0]

    status, other = post_chat(app, message="I went for a walk.")
    assert status == 200
    assert other["session_id"] != first["session_id"]
    assert other["vitals"]["stamina"] == first["vitals"]["stamina"]
    assert "fern" not in model.prompts[1]

    status, later = post_chat(app, message="What plant did I pick?", session_id=first["session_id"])
    assert status == 200
    assert later["session_id"] == first["session_id"]
    assert later["vitals"]["stamina"] < first["vitals"]["stamina"]
    assert '"user": "My plant is a fern."' in model.prompts[2]
    assert '"assistant": "The fern is yours."' in model.prompts[2]
    assert "I went for a walk." not in model.prompts[2]

    unrelated_app = create_app(engine, database=tmp_path / "other.db")
    status, error = post_chat(unrelated_app, message="Keep going.", session_id=first["session_id"])
    assert (status, error["error"]["code"]) == (404, "session_expired")
    assert len(model.prompts) == 3


def test_prompt_uses_recent_exchanges_and_resume_returns_full_transcript(tmp_path):
    model = StubOllama(*(f"Reply {i}." for i in range(MAX_EXCHANGES + 3)))
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    session_id = None
    for i in range(MAX_EXCHANGES + 2):
        status, result = post_chat(app, message=f"Message {i}.", session_id=session_id)
        assert status == 200
        session_id = result["session_id"]

    prompt = model.prompts[-1]
    assert '"user": "Message 0."' not in prompt
    assert '"assistant": "Reply 0."' not in prompt
    assert '"user": "Message 1."' in prompt
    assert '"assistant": "Reply 1."' in prompt
    status, resumed = post_chat(app, "/api/chat/resume", session_id=session_id)
    assert status == 200
    assert len(resumed["exchanges"]) == MAX_EXCHANGES + 2
    assert resumed["exchanges"][0] == ["Message 0.", "Reply 0."]


@pytest.mark.parametrize(
    "message",
    [
        "password: example-value",
        "PIN code: 1234",
        '{"client_secret": "example-value"}',
        "OPENAI_API_KEY=\nexample-value",
        "sk-" + "x" * 20,
        "-----BEGIN OPENSSH PRIVATE KEY-----",
    ],
)
def test_credential_turns_are_withheld_without_echo_or_state_change(message, tmp_path):
    model = StubOllama()
    database = tmp_path / "chat.db"
    app = create_app(MyceliumEngine(model), database=database)
    status, first = post_chat(app, message=message)
    assert (status, first["error"]["code"]) == (422, "credential_withheld")
    assert "session_id" not in first
    assert model.prompts == []
    assert not database.exists()

    _, accepted = post_chat(app, message="My password is stored in a manager.")
    session_id = accepted["session_id"]
    status, rejected = post_chat(app, message=message, session_id=session_id)
    assert (status, rejected["error"]["code"]) == (422, "credential_withheld")
    assert message not in json.dumps(rejected)
    assert rejected["vitals"] == accepted["vitals"]
    assert len(model.prompts) == 1
    status, resumed = post_chat(app, "/api/chat/resume", session_id=session_id)
    assert status == 200
    assert message not in json.dumps(resumed)

    post_chat(app, message="How can I improve my account security?", session_id=session_id)
    assert message not in model.prompts[-1]


def test_failures_are_structured_and_only_successful_turns_enter_history(tmp_path):
    model = StubOllama("A good start.", "synergy", "password: example-value", "delve", None, "Recovered.")
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    status, error = post_chat(app, message="example-value", session_id="invalid")
    assert (status, error["error"]["code"]) == (422, "invalid_request")
    assert "example-value" not in json.dumps(error)
    assert model.prompts == []

    _, first = post_chat(app, message="Begin here.")
    session_id = first["session_id"]
    status, rejected = post_chat(app, message="Failed drafts.", session_id=session_id)
    assert (status, rejected["error"]["code"]) == (502, "reply_rejected")
    assert "example-value" not in json.dumps(rejected)
    assert rejected["vitals"]["cortisol"] > first["vitals"]["cortisol"]
    assert model.prompts[1] != model.prompts[2]
    status, offline = post_chat(app, message="Failed transport.", session_id=session_id)
    assert (status, offline["error"]["code"]) == (502, "model_unavailable")

    status, final = post_chat(app, message="Try again.", session_id=session_id)
    assert (status, final["response"]) == (200, "Recovered.")
    assert "Begin here." in model.prompts[-1]
    assert "Failed drafts." not in model.prompts[-1]
    assert "Failed transport." not in model.prompts[-1]


def test_restart_restores_first_turn_after_lost_reply_and_guards_against_replay(tmp_path):
    database = tmp_path / "chat.db"
    model = StubOllama("I’ll remember the fern.")
    app = create_app(MyceliumEngine(model), database=database)
    status, first = post_chat(app, "/api/chat/session")
    assert status == 200
    assert model.prompts == []
    session_id = first["session_id"]
    status, finished = post_chat(app, message="My plant is a fern.", session_id=session_id, expected_exchanges=0)
    assert status == 200

    restarted_model = StubOllama("Fern.")
    restarted = create_app(MyceliumEngine(restarted_model), database=database)
    status, restored = post_chat(restarted, "/api/chat/resume", session_id=session_id)
    assert status == 200
    assert restored["exchanges"] == [["My plant is a fern.", "I’ll remember the fern."]]
    assert restored["vitals"] == finished["vitals"]
    status, error = post_chat(restarted, message="My plant is a fern.", session_id=session_id, expected_exchanges=0)
    assert (status, error["error"]["code"]) == (409, "transcript_changed")
    assert restarted_model.prompts == []
    status, final = post_chat(restarted, message="Which plant?", session_id=session_id, expected_exchanges=1)
    assert (status, final["response"]) == (200, "Fern.")
    assert '"user": "My plant is a fern."' in restarted_model.prompts[-1]


def test_new_chat_keeps_previous_chat_until_explicit_delete(tmp_path):
    database = tmp_path / "chat.db"
    app = create_app(MyceliumEngine(StubOllama()), database=database)
    _, first = post_chat(app, message="First conversation.")
    _, second = post_chat(app, message="Second conversation.")
    first_id, second_id = first["session_id"], second["session_id"]
    status, listed = post_chat(app, "/api/chat/saved", session_ids=[second_id, first_id])
    assert status == 200
    assert listed["chats"] == [
        {"session_id": second_id, "title": "Second conversation."},
        {"session_id": first_id, "title": "First conversation."},
    ]

    status, deleted = post_chat(app, "/api/chat/delete", session_id=first_id)
    assert (status, deleted) == (200, {"deleted": True})
    restarted = create_app(MyceliumEngine(StubOllama()), database=database)
    status, error = post_chat(restarted, "/api/chat/resume", session_id=first_id)
    assert (status, error["error"]["code"]) == (404, "session_expired")
    status, remaining = post_chat(restarted, "/api/chat/resume", session_id=second_id)
    assert (status, remaining["exchanges"][0][0]) == (200, "Second conversation.")


def test_storage_failure_does_not_acknowledge_an_uncommitted_reply(tmp_path, monkeypatch):
    app = create_app(MyceliumEngine(StubOllama()), database=tmp_path / "chat.db")
    _, first = post_chat(app, message="First conversation.")
    session_id = first["session_id"]

    def fail_to_save(*_):
        raise sqlite3.OperationalError("Injected write failure")

    with monkeypatch.context() as patch:
        patch.setattr(ChatStore, "save", fail_to_save)
        status, error = post_chat(app, message="Second turn.", session_id=session_id, expected_exchanges=1)
        assert (status, error["error"]["code"]) == (503, "storage_unavailable")
        assert "response" not in error

    _, restored = post_chat(app, "/api/chat/resume", session_id=session_id)
    assert restored["exchanges"] == [["First conversation.", "A direct reply."]]
    assert restored["vitals"] == first["vitals"]
    status, _ = post_chat(app, message="Second turn.", session_id=session_id, expected_exchanges=1)
    assert status == 200


def test_overlapping_turns_are_rejected_without_blocking_other_sessions(tmp_path):
    started = Event()
    finish = Event()

    class BlockingOllama(StubOllama):
        def generate(self, prompt):
            if prompt.endswith("USER: Hold this turn.\n"):
                started.set()
                assert finish.wait(timeout=10)
            return super().generate(prompt)

    model = BlockingOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    _, first = post_chat(app, message="Start.")
    session_id = first["session_id"]
    with ThreadPoolExecutor(max_workers=1) as executor:
        in_progress = executor.submit(post_chat, app, message="Hold this turn.", session_id=session_id)
        try:
            assert started.wait(timeout=5)
            status, error = post_chat(app, message="Overlap.", session_id=session_id)
            assert (status, error["error"]["code"]) == (409, "turn_in_progress")
            status, error = post_chat(app, "/api/chat/resume", session_id=session_id)
            assert (status, error["error"]["code"]) == (409, "turn_in_progress")
            status, _ = post_chat(app, message="Independent chat.")
            assert status == 200
        finally:
            finish.set()
        assert in_progress.result(timeout=5)[0] == 200

    post_chat(app, message="Continue.", session_id=session_id)
    assert "Hold this turn." in model.prompts[-1]
    assert "Overlap." not in model.prompts[-1]
    assert "Independent chat." not in model.prompts[-1]
