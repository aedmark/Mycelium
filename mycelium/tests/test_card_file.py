"""Core Chat's Card File, its record of which cards went with a reply, and the check-in notepad (P13-06)."""

import json
import sqlite3

import pytest

from mycelium.api import create_app
from mycelium.core_engine import MyceliumEngine
from mycelium.tests.test_chat_api import StubOllama, post_chat, sample_snapshot

SECRET = "my password is hunter2xyz"


def make(tmp_path, *replies):
    model = StubOllama(*replies)
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    return app, model, post_chat(app, "/api/chat/session")[1]["session_id"]


def state_of(tmp_path, sid):
    with sqlite3.connect(tmp_path / "chat.db") as db:
        return json.loads(db.execute("SELECT state FROM chat_sessions WHERE id = ?", (sid,)).fetchone()[0])


def add(app, sid, content, **more):
    return post_chat(app, "/api/memories/add", session_id=sid, content=content, **more)


def test_a_reply_names_exactly_the_cards_in_its_prompt(tmp_path):
    app, model, sid = make(tmp_path)
    facts = [f"My plant number {n} is a fern called Fern{n}x." for n in range(12)]
    cards = {card["id"]: card for card in (add(app, sid, fact, global_scope=n % 2 == 0)[1]["memory"] for n, fact in enumerate(facts))}
    _, said = post_chat(app, message="Which fern should I water?", session_id=sid, expected_exchanges=0)
    assert said["saved"] is True
    sent = {cards[card]["content"] for card, _ in said["cards"]}
    assert sent == {fact for fact in facts if fact in model.prompts[-1]} and 0 < len(sent) < len(facts)
    assert all(at == cards[card]["created_at"] for card, at in said["cards"])

    # A command has no reply of its own, so it must not borrow the last one's cards.
    _, listed = post_chat(app, message="/memories", session_id=sid, expected_exchanges=1)
    assert (listed["saved"], listed["cards"]) == (False, [])

    # The record survives a restart, and holds no words from any card.
    again = create_app(MyceliumEngine(StubOllama()), database=tmp_path / "chat.db")
    _, resumed = post_chat(again, "/api/chat/resume", session_id=sid)
    assert resumed["cards"] == {"0": said["cards"]}
    assert "Fern" not in json.dumps(state_of(tmp_path, sid)["cards"])


def test_no_cards_are_named_when_none_were_sent(tmp_path):
    app, _, sid = make(tmp_path)
    _, said = post_chat(app, message="Hello there.", session_id=sid, expected_exchanges=0)
    assert said["cards"] == [] and "cards" not in state_of(tmp_path, sid)


def test_clearing_takes_the_card_record_and_undo_returns_it(tmp_path):
    app, _, sid = make(tmp_path)
    add(app, sid, "I keep bees.")
    _, said = post_chat(app, message="What do I keep?", session_id=sid, expected_exchanges=0)
    post_chat(app, "/api/chat/clear", session_id=sid)
    _, cleared = post_chat(app, "/api/chat/resume", session_id=sid)
    assert (cleared["exchanges"], cleared["cards"], cleared["can_undo"]) == ([], {}, True)
    assert "cards" not in state_of(tmp_path, sid)
    post_chat(app, "/api/chat/unclear", session_id=sid)
    _, back = post_chat(app, "/api/chat/resume", session_id=sid)
    assert back["cards"] == {"0": said["cards"]} and back["can_undo"] is False


def test_adding_a_card_points_at_the_one_it_may_replace(tmp_path):
    app, _, sid = make(tmp_path)
    _, first = add(app, sid, "I live in Leeds with two cats.")
    assert first["near"] is None and first["memory"]["pinned"] is True
    status, second = add(app, sid, "I live in Bristol with two cats.")
    assert status == 200 and second["near"]["id"] == first["memory"]["id"]


@pytest.mark.parametrize("content,code", [(SECRET, "credential_withheld"), ("x " * 150, "memory_too_long"), ("  ", "memory_refused")])
def test_a_refused_card_is_not_kept_or_echoed(tmp_path, content, code):
    app, model, sid = make(tmp_path)
    status, body = add(app, sid, content)
    assert (status, body["error"]["code"]) == (422, code)
    assert "hunter2xyz" not in json.dumps(body) and model.prompts == []
    assert b"hunter2xyz" not in (tmp_path / "chat.db").read_bytes()


def test_cards_from_a_chat_are_counted_and_a_silent_model_is_not_called_nothing_found(tmp_path):
    notes = json.dumps({"sutras": [{"fact": "The user keeps bees.", "quote": "I keep bees"}, {"fact": "The user is tall.", "quote": "I am tall"}]})
    app, _, sid = make(tmp_path, "Lovely.", notes, notes, "")
    post_chat(app, message="I keep bees in the garden.", session_id=sid, expected_exchanges=0)
    assert post_chat(app, "/api/memories/distill", session_id=sid) == (200, {"added": 1, "found": 1, "left_out": 1})
    assert post_chat(app, "/api/memories/distill", session_id=sid) == (200, {"added": 0, "found": 1, "left_out": 1})
    status, body = post_chat(app, "/api/memories/distill", session_id=sid)
    assert (status, body["error"]["code"]) == (502, "model_unavailable")
    _, typed = post_chat(create_app(MyceliumEngine(StubOllama("")), database=tmp_path / "chat.db"), message="/consolidate", session_id=sid, expected_exchanges=1)
    assert "did not answer" in typed["response"]


def test_the_notepad_can_be_read_back_kept_or_forgotten(tmp_path):
    app, _, sid = make(tmp_path, "I hear you.", "Go on.", "Still here.")
    post_chat(app, message="/checkin 3", session_id=sid, expected_exchanges=0)
    _, said = post_chat(app, message="Rough day, honestly.", session_id=sid, expected_exchanges=0)
    assert (said["saved"], said["checkin"]["log"]) == (False, [["Rough day, honestly.", "I hear you."]])
    assert post_chat(app, "/api/chat/resume", session_id=sid)[1]["checkin"]["log"] == said["checkin"]["log"]
    # Nothing reaches the Card File from inside one.
    assert add(app, sid, "I had a rough day.")[1]["error"]["code"] == "checkin_open"
    assert post_chat(app, "/api/memories/distill", session_id=sid)[1]["error"]["code"] == "checkin_open"

    _, ended = post_chat(app, message="/checkin end", session_id=sid, expected_exchanges=0)
    assert ended["checkin"]["can_keep"] and ended["checkin"]["log"]
    _, gone = post_chat(app, message="/checkin forget", session_id=sid, expected_exchanges=0)
    assert not gone["checkin"]["can_keep"] and gone["checkin"]["log"] == []
    _, kept = post_chat(app, message="/checkin keep", session_id=sid, expected_exchanges=0)
    assert (kept["saved"], kept["exchanges_count"]) == (False, 0)
    assert b"Rough day" not in (tmp_path / "chat.db").read_bytes()

    # Forgetting works from the middle too.
    post_chat(app, message="/checkin 3", session_id=sid, expected_exchanges=0)
    post_chat(app, message="Second try.", session_id=sid, expected_exchanges=0)
    _, dropped = post_chat(app, message="/checkin forget", session_id=sid, expected_exchanges=0)
    assert not dropped["checkin"]["active"] and dropped["checkin"]["log"] == []


def test_a_scene_can_be_taken_off_a_chat(tmp_path):
    app, _, sid = make(tmp_path)
    status, body = post_chat(app, "/api/chat/snapshot", session_id=sid, snapshot=sample_snapshot())
    assert status == 200, body
    assert post_chat(app, "/api/chat/snapshot/remove", session_id=sid) == (200, {"removed": True})
    assert "adventure_snapshot" not in post_chat(app, "/api/chat/resume", session_id=sid)[1]
