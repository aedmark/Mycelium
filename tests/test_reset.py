"""Factory reset and Clear chat: what goes, what stays, and every way the safeguards should say no."""

from __future__ import annotations

import asyncio
import importlib
import json
import sqlite3
import stat
from contextlib import nullcontext
from unittest.mock import Mock

import pytest

import hub
import mycelium.reset as reset_module
from mycelium.memory_zones import MemoryZoneStore
from mycelium.reset import FactoryReset, ResetRefused, ResetTarget, contents
from mycelium.store import HalcyonStore
from mycelium_hub.app import _reset_targets
from tests.test_hub import _asgi_call

APPS = ["core", "lichen", "muscaria", "spore"]


def rows(path):
    with sqlite3.connect(path) as db:
        names = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {n: db.execute(f"SELECT * FROM {n} ORDER BY 1").fetchall() for n in names}


@pytest.fixture
def shelf(tmp_path):
    """Two stand-in apps with something to lose."""
    reloads = []
    targets = {}
    for key in ("one", "two"):
        path = tmp_path / f"{key}.db"
        store = HalcyonStore(str(path))
        store.put_record(f"{key}.session.v1", {"exchanges": [["hi", f"SECRET-{key}"]] * 3})
        MemoryZoneStore(store).remember(key, f"{key} likes rain.", pinned=True)
        targets[key] = ResetTarget(key.title(), path, nullcontext, lambda key=key: reloads.append(key))
    factory = FactoryReset(targets, tmp_path / "backups")
    factory.reloads = reloads
    return factory


def confirm(factory, keys, word="RESET"):
    return factory.reset(keys, factory.look(keys)["token"], word)


def test_a_reset_backs_up_erases_only_what_was_chosen_and_can_be_undone(shelf):
    one, two = (shelf.targets[k].path for k in ("one", "two"))
    before, other = rows(one), rows(two)
    assert shelf.look(["one"])["apps"]["one"]["contents"] == {"saved facts and notes": 1, "messages": 3}
    done = confirm(shelf, ["one"])
    assert contents(one) == {} and rows(two) == other and shelf.reloads == ["one"]
    assert b"SECRET-one" not in one.read_bytes()
    assert [b["id"] for b in shelf.backups()] == [done["backup"]["id"]]

    HalcyonStore(str(one)).put_record("one.session.v1", {"exchanges": [["new", "chat"]]})
    after = shelf.restore(done["backup"]["id"])
    # The log says that a restore put this here. Everything else is as it was.
    back = rows(one)
    assert [json.loads(r[1])["kind"] for r in back["records"] if r[0].startswith("log:")] == ["restore"]
    back["records"] = [r for r in back["records"] if not r[0].startswith("log:")]
    assert back == before and rows(two) == other
    # What was there before the restore is kept too, so a restore can itself be undone.
    shelf.restore(after["backup"]["id"])
    assert contents(one) == {"messages": 1}


def test_backups_are_private_and_never_overwrite_each_other(shelf):
    ids = {confirm(shelf, ["one"])["backup"]["id"] for _ in range(3)}
    assert len(ids) == 3
    for file in shelf.root.rglob("*.db"):
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert stat.S_IMODE(shelf.root.stat().st_mode) == 0o700


@pytest.mark.parametrize("word", ["", "reset", "RESET ", "yes"])
def test_the_word_must_be_typed(shelf, word):
    before = rows(shelf.targets["one"].path)
    with pytest.raises(ResetRefused, match="Nothing was erased"):
        confirm(shelf, ["one"], word)
    assert rows(shelf.targets["one"].path) == before and shelf.backups() == []


def test_a_confirmation_works_once_for_the_apps_that_were_shown(shelf, monkeypatch):
    before = rows(shelf.targets["two"].path)
    for keys, token in ((["two"], "made-up"), (["one", "two"], shelf.look(["one"])["token"])):
        with pytest.raises(ResetRefused, match="expired"):
            shelf.reset(keys, token, "RESET")
    token = shelf.look(["one"])["token"]
    shelf.reset(["one"], token, "RESET")
    with pytest.raises(ResetRefused, match="expired"):
        shelf.reset(["one"], token, "RESET")
    token = shelf.look(["two"])["token"]
    later = reset_module.time.monotonic() + reset_module.TOKEN_SECONDS + 1
    monkeypatch.setattr(reset_module.time, "monotonic", lambda: later)
    with pytest.raises(ResetRefused, match="expired"):
        shelf.reset(["two"], token, "RESET")
    assert rows(shelf.targets["two"].path) == before


def test_anything_saved_since_the_list_was_shown_stops_the_reset(shelf):
    token = shelf.look(["one"])["token"]
    HalcyonStore(str(shelf.targets["one"].path)).put_record("one.extra", "x" * 9000)
    with pytest.raises(ResetRefused, match="saved since you looked"):
        shelf.reset(["one"], token, "RESET")
    assert contents(shelf.targets["one"].path)["messages"] == 3


@pytest.mark.parametrize("keys", [[], ["nope"], ["one", "nope"]])
def test_unknown_or_empty_choices_are_refused(shelf, keys):
    with pytest.raises(ResetRefused):
        shelf.look(keys)


@pytest.mark.parametrize("broken", ["_copy_database", "_verify"])
def test_no_backup_means_no_reset(shelf, monkeypatch, broken):
    before = rows(shelf.targets["one"].path)
    monkeypatch.setattr(reset_module, broken, Mock(side_effect=sqlite3.OperationalError("disk full")))
    with pytest.raises(ResetRefused, match="nothing was erased"):
        confirm(shelf, ["one"])
    assert rows(shelf.targets["one"].path) == before
    assert list(shelf.root.iterdir()) == []


def test_a_backup_missing_rows_is_not_trusted(shelf, monkeypatch):
    real = reset_module._copy_database

    def lossy(source, target):
        real(source, target)
        with sqlite3.connect(target) as db:
            db.execute("DELETE FROM memory_zones")

    monkeypatch.setattr(reset_module, "_copy_database", lossy)
    with pytest.raises(ResetRefused, match="nothing was erased"):
        confirm(shelf, ["one"])
    assert contents(shelf.targets["one"].path)["saved facts and notes"] == 1


def test_a_reset_that_fails_half_way_puts_everything_back(shelf, monkeypatch):
    before = [rows(t.path) for t in shelf.targets.values()]
    real, calls = reset_module._erase, []

    def second_fails(path):
        calls.append(path)
        if len(calls) == 2:
            raise sqlite3.OperationalError("locked")
        real(path)

    monkeypatch.setattr(reset_module, "_erase", second_fails)
    with pytest.raises(ResetRefused, match="put back"):
        confirm(shelf, ["one", "two"])
    assert len(calls) == 2
    assert [rows(t.path) for t in shelf.targets.values()] == before


@pytest.mark.parametrize("bad", ["../one", "..", "", "20261229-120000-abcdef", ".partial-20261229-120000-abcdef"])
def test_only_real_backups_can_be_named(shelf, bad):
    for act in (lambda: shelf.restore(bad), lambda: shelf.delete_backup(bad, "DELETE")):
        with pytest.raises(ResetRefused, match="not found"):
            act()
    assert all(t.path.exists() for t in shelf.targets.values())


def test_a_damaged_backup_changes_nothing(shelf):
    backup = confirm(shelf, ["one"])["backup"]["id"]
    HalcyonStore(str(shelf.targets["one"].path)).put_record("one.session.v1", {"exchanges": [["new", "chat"]]})
    before = rows(shelf.targets["one"].path)
    file = shelf.root / backup / "one.db"
    file.write_bytes(file.read_bytes()[:5000])
    with pytest.raises(ResetRefused, match="damaged"):
        shelf.restore(backup)
    assert rows(shelf.targets["one"].path) == before


def test_deleting_a_backup_needs_its_own_word(shelf):
    backup = confirm(shelf, ["one"])["backup"]["id"]
    with pytest.raises(ResetRefused, match="kept"):
        shelf.delete_backup(backup, "RESET")
    assert shelf.backups()
    shelf.delete_backup(backup, "DELETE")
    assert shelf.backups() == [] and not (shelf.root / backup).exists()


# --- The real apps, through the Hub ---


def call(method, path, body=None):
    status, raw, _ = _asgi_call(HUB, method, path, body)
    return status, json.loads(raw)


HUB = hub.create_hub_app()


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setenv("MUSCARIA_MOTIFS", "off")
    targets = _reset_targets()
    # conftest points every app at a throwaway folder. Never run a reset against anything else.
    for target in targets.values():
        assert "mycelium-tests-" in str(target.path), target.path
    from mycelium_hub.app import core_app, lichen_engine, muscaria_engine, spore_engine

    for engine in (core_app.state.engine, lichen_engine, muscaria_engine, spore_engine):
        llm = Mock(model="stub", think=None, last_error=None)
        llm.generate.return_value = "A plain answer."
        llm.generate_result = None
        monkeypatch.setattr(engine, "llm", llm)
    # Core Chat's readers keep the client they were built with, so each needs the stand-in too.
    core = core_app.state.engine
    for reader in (core.distress_reader, core.risk_reader, core.weight_reader):
        monkeypatch.setattr(reader, "llm", core.llm)
    yield targets
    for target in targets.values():
        if target.path.exists():
            reset_module._erase(target.path)
        target.reload()


def fill(app, facts=True):
    if facts:
        assert "Remembered" in call("POST", f"/{app}/api/chat", {"message": "/remember I live in Oslo."})[1]["response"]
    engine = importlib.import_module(f"{app}.api").engine
    engine.exchanges = [("Hello", "Hi."), ("More", "Sure.")]
    engine._save_session()
    return engine


def test_the_hub_resets_live_apps_and_restores_them_without_a_restart(live, monkeypatch):
    # Hub status asks Ollama for its models. ``mycelium_hub.app`` by name is the FastAPI app, so fetch the module.
    monkeypatch.setattr(importlib.import_module("mycelium_hub.app"), "list_models", lambda host, backend: (False, [], "stopped"))
    engine = fill("muscaria")
    spore = fill("spore")
    config_before = call("GET", "/api/hub/status")[1]["config_path"]
    look = call("POST", "/api/hub/reset/look", {"apps": ["muscaria"]})[1]
    assert look["apps"]["muscaria"]["contents"] == {"saved facts and notes": 1, "messages": 2, "logged commands": 1}
    status, done = call("POST", "/api/hub/reset", {"apps": ["muscaria"], "token": look["token"], "word": "RESET"})
    assert status == 200 and engine.exchanges == []
    assert call("GET", "/muscaria/api/state")[1]["exchanges"] == []
    assert len(spore.exchanges) == 2
    assert call("GET", "/api/hub/status")[1]["config_path"] == config_before
    assert call("POST", "/api/hub/reset/restore", {"backup_id": done["backup"]["id"]})[0] == 200
    assert engine.exchanges == [("Hello", "Hi."), ("More", "Sure.")]
    assert contents(live["muscaria"].path)["saved facts and notes"] == 1


def test_a_running_reply_blocks_a_reset(live):
    fill("spore")
    from spore.api import turns

    look = call("POST", "/api/hub/reset/look", {"apps": APPS})[1]
    with turns.exclusive():
        status, body = call("POST", "/api/hub/reset", {"apps": APPS, "token": look["token"], "word": "RESET"})
    assert status == 409 and "Spore" in body["error"] and "Nothing was changed" in body["error"]
    assert contents(live["spore"].path)["messages"] == 2


def test_core_chats_are_erased_and_come_back(live):
    session = call("POST", "/chat/api/chat/session", {})[1]["session_id"]
    call("POST", "/chat/api/chat", {"message": "/remember I live in Oslo.", "session_id": session})
    look = call("POST", "/api/hub/reset/look", {"apps": ["core"]})[1]
    assert look["apps"]["core"]["contents"] == {"chats": 1, "saved facts and notes": 1, "logged commands": 1}
    done = call("POST", "/api/hub/reset", {"apps": ["core"], "token": look["token"], "word": "RESET"})[1]
    assert call("POST", "/chat/api/chat/resume", {"session_id": session})[0] == 404
    call("POST", "/api/hub/reset/restore", {"backup_id": done["backup"]["id"]})
    assert call("POST", "/chat/api/chat/resume", {"session_id": session})[0] == 200


def test_lichen_loses_past_adventures_too_and_gets_them_back(live):
    assert call("POST", "/lichen/api/adventure/start", {"mode": "text", "opening": "preset"})[0] == 200
    assert call("POST", "/lichen/api/adventure/start", {"mode": "text", "opening": "preset", "replace": True})[0] == 200
    held = call("GET", "/api/hub/reset")[1]["apps"]["lichen"]["contents"]
    assert held == {"current adventure": 1, "past adventures": 1, "logged commands": 2}
    look = call("POST", "/api/hub/reset/look", {"apps": ["lichen"]})[1]
    done = call("POST", "/api/hub/reset", {"apps": ["lichen"], "token": look["token"], "word": "RESET"})[1]
    assert call("GET", "/lichen/api/state")[1]["mode"] is None
    call("POST", "/api/hub/reset/restore", {"backup_id": done["backup"]["id"]})
    assert call("GET", "/lichen/api/state")[1]["mode"] == "text"
    assert call("GET", "/api/hub/reset")[1]["apps"]["lichen"]["contents"] == held


def test_a_reset_drops_spores_staged_work_but_not_the_way_back_from_a_failed_rollback(live, monkeypatch):
    engine = fill("spore")
    sandbox, stager = Mock(), Mock(pending_restore=["kept"])
    monkeypatch.setattr(engine, "sandbox", sandbox)
    monkeypatch.setattr(engine, "stager", stager)
    monkeypatch.setattr(engine, "last_test", "2 failed")
    live["spore"].reload()
    sandbox.clear_context.assert_called_once()
    stager.discard.assert_called_once()
    assert stager.pending_restore == ["kept"] and engine.last_test is None


# --- Requests from other websites ---


@pytest.mark.parametrize("origin, allowed", [
    (None, True), ("http://127.0.0.1:8000", True), ("https://evil.example", False), ("null", False),
    ("http://127.0.0.1:9999", False), ("http://127.0.0.1:8000.evil.example", False),
])
@pytest.mark.parametrize("app", ["hub", "core", "lichen", "muscaria", "spore"])
def test_another_website_cannot_change_anything(live, app, origin, allowed):
    target = HUB if app == "hub" else importlib.import_module(f"{'mycelium' if app == 'core' else app}.api").app
    path = "/muscaria/api/chat/clear" if app == "hub" else "/api/no-such-action"
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    headers = [(b"host", b"127.0.0.1:8000")] + ([(b"origin", origin.encode())] if origin else [])
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": headers,
             "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8000)}
    asyncio.run(target(scope, receive, send))
    assert (sent[0]["status"] != 403) is allowed


# --- Clear chat ---


@pytest.mark.parametrize("app", ["muscaria", "spore"])
def test_clear_chat_keeps_facts_and_vitals_and_can_be_undone_once(live, app):
    engine = fill(app)
    engine.physics.energy.stamina = 61.0
    assert call("POST", f"/{app}/api/chat/clear")[1] == {"cleared": True}
    assert engine.exchanges == [] and engine.physics.energy.stamina == 61.0
    assert contents(live[app].path) == {"saved facts and notes": 1, "logged commands": 2}
    assert call("POST", f"/{app}/api/chat/unclear")[0] == 200
    assert engine.exchanges == [("Hello", "Hi."), ("More", "Sure.")]
    assert call("POST", f"/{app}/api/chat/unclear")[0] == 409


def test_a_cleared_chat_is_not_kept_on_disk_or_undone_over_a_new_one(live):
    engine = fill("muscaria")
    engine.exchanges.append(("A private thing", "Noted."))
    engine._save_session()
    call("POST", "/muscaria/api/chat/clear")
    assert b"A private thing" not in live["muscaria"].path.read_bytes()
    engine.exchanges.append(("New", "Chat."))
    assert call("POST", "/muscaria/api/chat/unclear")[0] == 409
    assert engine.exchanges == [("New", "Chat.")]


def test_a_cleared_picture_goes_and_an_undo_brings_it_back(live):
    engine = fill("muscaria", facts=False)
    engine.exchanges.append(("[image attached] Look", "A hill."))
    engine._save_pictures(["cGlj"])
    call("POST", "/muscaria/api/chat/clear")
    assert "pictures" not in contents(live["muscaria"].path)
    call("POST", "/muscaria/api/chat/unclear")
    assert engine.pictures(2) == ["cGlj"]


def test_a_note_from_a_cleared_chat_is_not_overwritten_by_the_same_turn_number(live):
    engine = fill("spore")
    zones = engine.memory_zones
    zones.remember("spore", "The user is learning Rust slowly.", source_turn=2)
    call("POST", "/spore/api/chat/clear")
    zones.remember("spore", "The user is learning Rust quickly.", source_turn=2)
    notes = [e.content for e in zones.list_entries(["spore"]) if not e.pinned]
    assert sorted(notes) == ["The user is learning Rust quickly.", "The user is learning Rust slowly."]


def test_clearing_spore_drops_a_dangerous_step_waiting_for_confirm(live):
    engine = fill("spore", facts=False)
    engine.pending_confirmation = "rm -rf build"
    call("POST", "/spore/api/chat/clear")
    assert engine.pending_confirmation is None


def test_core_chat_clears_one_chat_and_undoes_it(live):
    from mycelium.chat_store import ChatStore

    ids = [call("POST", "/chat/api/chat/session", {})[1]["session_id"] for _ in range(2)]
    store = ChatStore(live["core"].path)
    for session_id in ids:
        session, revision = store.load(session_id)
        session.exchanges = [("Hello", "Hi.")]
        assert store.save(session_id, session, revision)
    assert call("POST", "/chat/api/chat/clear", {"session_id": ids[0]})[1] == {"cleared": True}
    assert store.load(ids[0])[0].exchanges == [] and store.load(ids[1])[0].exchanges == [("Hello", "Hi.")]
    assert call("POST", "/chat/api/chat/unclear", {"session_id": ids[1]})[0] == 409
    assert call("POST", "/chat/api/chat/unclear", {"session_id": ids[0]})[0] == 200
    assert store.load(ids[0])[0].exchanges == [("Hello", "Hi.")]


@pytest.mark.parametrize("app", ["muscaria", "spore"])
def test_a_running_reply_blocks_a_clear(live, app):
    engine = fill(app)
    with importlib.import_module(f"{app}.api").turns.exclusive():
        assert call("POST", f"/{app}/api/chat/clear")[0] == 409
        assert call("POST", f"/{app}/api/session/new")[0] == 409
    assert len(engine.exchanges) == 2
