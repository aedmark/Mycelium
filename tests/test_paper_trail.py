"""The paper trail (P14-01): every command leaves one start and one outcome, and nothing can change them."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from collections import Counter
from unittest.mock import Mock

import pytest

from mycelium.api import create_app
from mycelium.chat_store import ChatStore
from mycelium.core_engine import AUTO_CONSOLIDATE_EVERY, MAX_EXCHANGES, ChatSession, MyceliumEngine
from mycelium.memory_zones import MemoryZoneStore
from mycelium.paper_trail import ALLOWED, ENGINE, PaperTrail, TrailUnwritable
from mycelium.store import HalcyonStore
from mycelium.turn_guard import TurnTimeout
from spore.engine import _SANDBOX_CMD_PREFIXES, SporeEngine
from tests.test_reset import HUB, call, live  # noqa: F401  (live is a fixture)

SECRET = "sk-" + "x" * 24


def entries(path) -> list[tuple[str, dict]]:
    with sqlite3.connect(path) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'records'").fetchone():
            return []  # Core Chat makes the table when there is something to put in it.
        found = db.execute("SELECT key, value FROM records WHERE key LIKE 'log:%' ORDER BY key").fetchall()
    return [(key, json.loads(value)) for key, value in found]


def said(app, message, **more):
    return call("POST", f"/{'chat' if app == 'core' else app}/api/chat", {"message": message, **more})


@pytest.fixture
def chat(live):  # noqa: F811
    return call("POST", "/chat/api/chat/session", {})[1]["session_id"]


# ---------- The log itself ----------

@pytest.fixture
def store(tmp_path):
    return HalcyonStore(str(tmp_path / "one.db"))


def test_a_step_is_written_before_it_runs_and_again_when_it_ends(store):
    trail = PaperTrail(lambda: store)
    with trail.step("/test", asked="  tests/  ", scope="spore") as step:
        assert [e["kind"] for _, e in entries(store.path)] == ["start"]
        assert trail.read()["entries"][0]["result"] == "running"
        step.note = "pytest: passed"
    with trail.step(None) as nothing:
        nothing.refuse("not a command")
    # A second reading of the same file, as after a restart.
    (one,) = PaperTrail(lambda: HalcyonStore(str(store.path))).read()["entries"]
    assert (one["command"], one["asked"], one["by"], one["result"], one["note"]) == ("/test", "tests/", "person", "done", "pytest: passed")


@pytest.mark.parametrize("error, note", [(ValueError("words of theirs"), "It stopped with an error."), (TurnTimeout(), "It took too long, so it was undone.")])
def test_a_command_that_breaks_is_logged_as_failed_and_still_breaks(store, error, note):
    trail = PaperTrail(lambda: store)
    with pytest.raises(type(error)):
        with trail.step("/patch"):
            raise error
    (one,) = trail.read()["entries"]
    assert (one["result"], one["note"]) == ("failed", note)


def test_a_command_cut_off_halfway_shows_as_never_finished(store):
    code = ("import os, sys; from mycelium.store import HalcyonStore; from mycelium.paper_trail import PaperTrail\n"
            "s = HalcyonStore(sys.argv[1])\nwith PaperTrail(lambda: s).step('/confirm'): os._exit(9)")
    assert subprocess.run([sys.executable, "-c", code, str(store.path)], check=False).returncode == 9
    trail = PaperTrail(lambda: store)
    with trail.step("/ls"):
        pass
    assert [(e["command"], e["result"]) for e in trail.read()["entries"]] == [("/ls", "done"), ("/confirm", "unfinished")]


def test_what_nobody_typed_does_not_run_without_its_entry(store, capsys):
    trail = PaperTrail(lambda: store)
    with sqlite3.connect(store.path) as db:
        db.execute("CREATE TRIGGER full BEFORE INSERT ON records BEGIN SELECT RAISE(ABORT, 'full'); END")
    ran = []
    for by in (ALLOWED, ENGINE):
        with pytest.raises(TrailUnwritable):
            with trail.step("/remember", by=by):
                ran.append(by)
    with trail.step("/remember"):  # Typed: they are here, and they get their answer.
        ran.append("person")
    assert ran == ["person"] and "could not be logged" in capsys.readouterr().out
    with pytest.raises(ValueError):
        with trail.step("/remember", by="model"):
            pass


def test_the_everyday_ways_to_write_and_remove_records_cannot_reach_the_log(store):
    with PaperTrail(lambda: store).step("/ls"):
        pass
    before = entries(store.path)
    for key in ("log:000000000001", "log_words:x:000000000001"):
        with pytest.raises(ValueError):
            store.put_record(key, {})
    for prefix in ("l", "log", "log:", "log:0000", "log_words:x"):
        with pytest.raises(ValueError):
            store.delete_records(prefix)
    store.delete_records("lichen.")
    assert entries(store.path) == before


def test_long_logs_come_in_pages_without_losing_an_outcome(store):
    trail = PaperTrail(lambda: store)
    with trail.step("/slow"):  # Its outcome lands after everything below, on another page.
        for n in range(7):
            with trail.step(f"/{n}"):
                pass
    seen, before = [], None
    while True:
        page = trail.read(before, limit=3)
        seen += [(e["command"], e["result"]) for e in page["entries"]]
        if not page["more"]:
            break
        before = page["entries"][-1]["n"]
    assert seen == [(f"/{n}", "done") for n in reversed(range(7))] + [("/slow", "done")]


def test_a_new_database_is_private(tmp_path):
    HalcyonStore(str(tmp_path / "new.db"))
    assert (tmp_path / "new.db").stat().st_mode & 0o077 == 0


# ---------- Every path in the four apps ----------

FACT = "I keep bees on the roof."
# What is typed, what the log calls it, how it ends, on a fresh app.
TYPED = {
    "core": [
        (f"/remember {FACT}", "/remember", "done"), ("/remember", "/remember", "refused"), ("/memories", "/memories", "done"),
        ("/forget nothing-like-it", "/forget", "refused"), ("/forget all", "/forget", "done"), ("/forget all", "/forget", "refused"),
        ("/consolidate", "/consolidate", "refused"), ("/checkin keep", "/checkin keep", "refused"), ("/checkin", "/checkin", "done"),
        ("/checkin", "/checkin", "refused"), (f"/remember {FACT}", "/remember", "refused"), ("/checkin end", "/checkin end", "done"),
        ("/checkin keep", "/checkin keep", "refused"), ("/checkin my divorce", "/checkin", "refused"),
        (f"/remember my key is {SECRET}", "/remember", "refused"), (f"/checkin {SECRET}", "/checkin", "refused"),
    ],
    "muscaria": [
        (f"/remember {FACT}", "/remember", "done"), ("/cue", "/cue", "refused"), ("/cue zzz honey", "/cue", "refused"),
        ("/memories", "/memories", "done"), ("/consolidate", "/consolidate", "refused"), ("/forget all", "/forget", "done"),
        ("/wells", "/wells", "done"), ("/wells clear", "/wells clear", "done"), ("/rest", "/rest", "refused"),
        ("/recharge", "/rest", "refused"), (f"/remember {SECRET}", "/remember", "refused"),
    ],
    "spore": [
        (f"/remember {FACT}", "/remember", "done"), ("/memories", "/memories", "done"), ("/consolidate", "/consolidate", "refused"),
        ("/forget all", "/forget", "done"), ("/rest", "/rest", "refused"), ("/cancel", "/cancel", "refused"),
        ("/confirm", "/confirm", "refused"), ("/confirm rm -rf build", "/confirm", "done"), (f"/patch {SECRET}", "/patch", "refused"),
        *((f"{name} x", name, "refused") for name in _SANDBOX_CMD_PREFIXES),  # The tests give Spore no folder.
    ],
    "lichen": [
        ("Pause play", "/pause", "refused"), ("/pause", "/pause", "refused"), ("/review", "/review", "refused"),
        ("/inventory", "/inventory", "done"), ("/look", "/look", "done"), ("/inspect brass key", "/inspect", "done"),
        ("/examine brass key", "/examine", "done"), ("/take brass key", "/take", "done"), ("/go east", "/go", "done"), ("/west", "/west", "done"),
        # Not a thing here, so the narrator is asked, and the tests' model says nothing it can use.
        ("/inspect ceiling", "/inspect", "failed"),
    ],
}


@pytest.mark.parametrize("app", TYPED)
def test_every_typed_command_leaves_one_start_and_one_outcome(app, live, chat):  # noqa: F811
    more = {"session_id": chat} if app == "core" else {}
    if app == "lichen":
        call("POST", "/lichen/api/adventure/start", {"mode": "text", "opening": "preset"})
    path, kept = live[app].path, entries(live[app].path)
    for message, command, result in TYPED[app]:
        said(app, message, **more)
        now = entries(path)
        # Everything written earlier is exactly as it was.
        assert now[: len(kept)] == kept
        (_, start), (_, end) = now[len(kept):]
        assert (start["kind"], start["command"], start["by"]) == ("start", command, "person"), message
        assert (end["kind"], end["of"], end["result"]) == ("end", len(now) - 1, result), (message, end)
        kept = now
    said(app, "A plain sentence.", **more)
    assert entries(path) == kept
    log = json.dumps(kept)
    # What was typed beside these commands is a fact's words, a private matter or a secret.
    assert not any(words in log for words in (FACT, "divorce", SECRET))


def fact_id(path):
    with sqlite3.connect(path) as db:
        return db.execute("SELECT id FROM memory_zones").fetchone()[0]


# Every route that can change something. A new one has to be put on one of these two lists.
QUIET = {
    "core": {"/api/model", "/api/chat/resume", "/api/chat/prompt", "/api/chat/log", "/api/chat/session", "/api/chat/snapshot",
             "/api/chat/snapshot/remove", "/api/chat/saved", "/api/chat/offer", "/api/chat"},
    "lichen": {"/api/model", "/api/chat"},
    "muscaria": {"/api/model", "/api/facts/here", "/api/morrie", "/api/morrie/shown", "/api/chat"},
    "spore": {"/api/model", "/api/chat"},
}


def button(app, chat, path):
    """What each button sends once there is a chat with one fact in it, what the log calls it, and what it did to the fact."""
    here = {"session_id": chat}
    fact = fact_id(path) if app != "lichen" else ""
    return {
        "core": {
            "/api/memories/add": ({**here, "content": "I have a dog."}, "/remember", ["saved"]),
            "/api/memories/pin": ({**here, "memory_id": fact, "global_scope": True}, "Use in every chat", ["moved"]),
            "/api/memories/distill": (here, "/consolidate", None),
            "/api/memories/forget": ({**here, "memory_id": fact}, "/forget", ["forgot"]),
            "/api/chat/clear": (here, "Clear chat", []),
            "/api/chat/unclear": (here, "Undo clear", []),
            "/api/chat/delete": (here, "Delete chat", None),
        },
        "muscaria": {
            "/api/habits": ({"word": "cathedral", "choice": "avoid"}, "Avoid a cliché", []),
            "/api/facts/cues": ({"id": fact, "words": "honey"}, "/cue", ["cued"]),
            "/api/facts/forget": ({"id": fact}, "/forget", ["forgot"]),
            "/api/chat/clear": ({}, "Clear chat", []),
            "/api/chat/unclear": ({}, "Undo clear", []),
            "/api/session/new": ({}, "New session", None),
        },
        "spore": {
            "/api/chat/clear": ({}, "Clear chat", []),
            "/api/chat/unclear": ({}, "Undo clear", []),
            "/api/session/new": ({}, "New session", ["forgot"]),
        },
        "lichen": {
            "/api/adventure/start": ({"mode": "text", "opening": "preset"}, "New adventure", []),
            "/api/adventure/clear": ({"confirmed": True}, "Clear the page", []),
            "/api/adventure/open": (None, "Open adventure file", []),
        },
    }[app]


@pytest.mark.parametrize("app", QUIET)
def test_every_button_is_logged_or_said_not_to_be(app, live, chat):  # noqa: F811
    from mycelium_hub.app import core_app, lichen_app, muscaria_app, spore_app

    mounted = {"core": core_app, "lichen": lichen_app, "muscaria": muscaria_app, "spore": spore_app}[app]
    path, at = live[app].path, "chat" if app == "core" else app
    if app != "lichen":
        said(app, f"/remember {FACT}", **({"session_id": chat} if app == "core" else {}))
    buttons = button(app, chat, path)
    routes = {r.path: r.methods for r in mounted.routes if getattr(r, "methods", None)}
    assert {p for p, m in routes.items() if m - {"GET", "HEAD"}} == QUIET[app] | set(buttons)
    assert routes[("/api/chat/log" if app == "core" else "/api/log")] <= {"GET", "HEAD", "POST"}
    for route, (body, command, facts) in buttons.items():
        kept = entries(path)
        if body is None:
            body = call("GET", "/lichen/api/adventure/save")[1]
        status, answer = call("POST", f"/{at}{route}", body)
        now = entries(path)
        assert now[: len(kept)] == kept
        (_, start), (_, end) = now[len(kept):]
        assert (start["command"], end["of"]) == (command, len(now) - 1), route
        # A clear with nothing to clear answers politely, and is still not something that was done.
        did = status == 200 and not (route == "/api/chat/clear" and not answer["cleared"])
        assert (end["result"] == "done") == did, (route, status, answer, end)
        if facts is not None:
            assert [f["did"] for f in end["facts"]] == facts, route


def test_an_outdated_approval_is_logged_too(live):  # noqa: F811
    assert "no longer the one waiting" in said("spore", "/confirm", patch="gone")[1]["response"]
    (_, start), (_, end) = entries(live["spore"].path)
    assert start["command"] == "/confirm" and end["result"] == "refused"


# ---------- What a fact leaves behind ----------

def test_forgetting_takes_a_facts_words_out_of_the_log_and_the_file(live):  # noqa: F811
    path = live["muscaria"].path
    said("muscaria", f"/remember {FACT}")
    fact = fact_id(path)
    said("muscaria", f"/cue {fact[:8]} honey, smoke")
    shown = call("GET", "/muscaria/api/log")[1]["entries"]
    assert [e["facts"][0]["words"]["fact"] for e in shown] == [FACT, FACT] and shown[0]["facts"][0]["words"]["cues"] == ["honey", "smoke"]
    before = entries(path)
    said("muscaria", f"/forget {fact[:8]}")
    assert entries(path)[: len(before)] == before
    shown = call("GET", "/muscaria/api/log")[1]["entries"]
    assert [(e["facts"][0]["did"], e["facts"][0]["words"]) for e in shown] == [("forgot", None), ("cued", None), ("saved", None)]
    assert b"bees" not in path.read_bytes() and b"honey" not in path.read_bytes()


@pytest.mark.parametrize("way", ["/forget all", "New session"])
def test_forgetting_everything_names_each_fact(way, live):  # noqa: F811
    for fact in (FACT, "I live in Oslo."):
        said("spore", f"/remember {fact}")
    said("spore", way) if way.startswith("/") else call("POST", "/spore/api/session/new", {})
    newest = call("GET", "/spore/api/log")[1]["entries"][0]
    assert Counter(f["did"] for f in newest["facts"]) == {"forgot": 2}
    assert b"bees" not in live["spore"].path.read_bytes()


def test_one_chat_cannot_read_another_through_the_log(live):  # noqa: F811
    first, second = (call("POST", "/chat/api/chat/session", {})[1]["session_id"] for _ in range(2))
    said("core", f"/remember {FACT}", session_id=first)
    said("core", "/remember --global I live in Oslo.", session_id=first)
    raw = json.dumps(shown := call("POST", "/chat/api/chat/log", {"session_id": second})[1]["entries"])
    assert first not in raw and "bees" not in raw and all(e["elsewhere"] for e in shown)
    assert shown[0]["facts"][0]["words"]["fact"] == "I live in Oslo." and shown[1]["facts"][0]["hidden"]
    own = call("POST", "/chat/api/chat/log", {"session_id": first})[1]["entries"]
    assert own[1]["facts"][0]["words"]["fact"] == FACT and "elsewhere" not in own[1]
    assert call("POST", "/chat/api/chat/log", {})[0] == 200


# ---------- Resets, failures and the engine's own notes ----------

def test_a_reset_starts_a_new_log_that_says_so_and_a_restore_says_so_too(live):  # noqa: F811
    said("muscaria", f"/remember {FACT}")
    look = call("POST", "/api/hub/reset/look", {"apps": ["muscaria"]})[1]
    done = call("POST", "/api/hub/reset", {"apps": ["muscaria"], "token": look["token"], "word": "RESET"})[1]
    ((key, first),) = entries(live["muscaria"].path)
    assert key == "log:000000000001" and (first["kind"], first["backup"]) == ("reset", done["backup"]["id"])
    said("muscaria", "/memories")
    call("POST", "/api/hub/reset/restore", {"backup_id": done["backup"]["id"]})
    shown = call("GET", "/muscaria/api/log")[1]["entries"]
    assert [e["kind"] for e in shown] == ["restore", "start"] and shown[0]["backup"] == done["backup"]["id"]
    assert shown[0]["before"] and shown[1]["facts"][0]["words"]["fact"] == FACT


def test_a_check_in_that_could_not_be_kept_is_logged_as_failed_and_can_still_be_kept(live, chat, monkeypatch):  # noqa: F811
    for message in ("/checkin", "A hard week.", "/checkin end"):
        said("core", message, session_id=chat)
    with monkeypatch.context() as broken:
        broken.setattr(ChatStore, "save", lambda *_: False)
        assert said("core", "/checkin keep", session_id=chat)[0] == 409
    assert entries(live["core"].path)[-1][1]["result"] == "failed"
    assert said("core", "/checkin keep", session_id=chat)[1]["saved"]
    assert entries(live["core"].path)[-1][1]["result"] == "done"
    assert call("POST", "/chat/api/chat/resume", {"session_id": chat})[1]["exchanges"][0][0] == "A hard week."
    assert "hard week" not in json.dumps(entries(live["core"].path))


def note_taking(tmp_path):
    memory = MemoryZoneStore(tmp_path / "chat.db")
    engine = MyceliumEngine(Mock(model="stub"), memory_zones=memory, auto_consolidate=True)
    engine.llm.generate.return_value = "A plain answer."
    took = []
    memory.consolidate_exchanges = lambda scope, *_, **__: took.append(1) or [memory.remember(scope, FACT, source_turn=1)]
    session = ChatSession(session_scope="chat:x", exchanges=[("Hello", "Hi.")] * (AUTO_CONSOLIDATE_EVERY + MAX_EXCHANGES))
    return memory, engine, session, took


def test_notes_the_engine_takes_by_itself_are_logged_as_its_own(tmp_path):
    memory, engine, session, took = note_taking(tmp_path)
    engine.process_input("And then?", session)
    (one,) = memory.trail.read()["entries"]
    assert (one["command"], one["by"], one["facts"][0]["did"], took) == ("/consolidate", "engine", "noted", [1])


def test_the_engine_takes_no_notes_it_cannot_log(tmp_path):
    memory, engine, session, took = note_taking(tmp_path)
    memory.trail._append = Mock(side_effect=sqlite3.OperationalError("full"))
    assert engine.process_input("And then?", session)
    assert took == [] and session.consolidated_up_to == 0 and memory.list_entries(["chat:x"]) == []


def test_an_applied_change_and_an_undone_one_say_which_files(tmp_path):
    (tmp_path / "calc.py").write_text("x = 1\n")
    engine = SporeEngine(db_path=str(tmp_path / "s.db"), workspace=tmp_path, verify_fn=lambda _: (ok[0], "no"))
    engine.llm, ok = Mock(model="stub"), [True]
    for good, value in ((True, 2), (False, 3)):
        ok[0] = good
        engine.process_input("/read calc.py")
        engine.llm.generate.return_value = json.dumps({"path": "calc.py", "old_text": f"x = {value - 1}", "new_text": f"x = {value}", "rationale": ""})
        engine.process_input(f"/patch make it {value}")
        engine.process_input("/confirm")
    shown = engine.trail.read()["entries"]
    assert [(e["command"], e["result"]) for e in shown] == [
        ("/confirm", "failed"), ("/patch", "done"), ("/read", "done"), ("/confirm", "done"), ("/patch", "done"), ("/read", "done")]
    assert [e["note"] for e in shown[3:5]] == ["Changed calc.py", "Waiting, not written yet: calc.py"]
    assert (shown[1]["asked"], shown[2]["asked"]) == ("make it 3", "calc.py")


def test_core_chat_by_itself_shows_an_empty_log_before_anything_is_said(tmp_path):
    app = create_app(MyceliumEngine(Mock(model="stub")), database=tmp_path / "chat.db")
    assert app.state.engine.trail.read() == {"entries": [], "more": False} and not (tmp_path / "chat.db").exists()
