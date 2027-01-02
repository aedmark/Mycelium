"""Showing tampering (P14-01b): a log changed behind Mycelium's back says where, and an honest one never cries wolf."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import time
from unittest.mock import Mock

import pytest

from mycelium.memory_zones import MemoryZoneStore
from mycelium.paper_trail import EMPTY, PaperTrail, Seal, _sum, _text, told
from mycelium.store import HalcyonStore
from tests.test_paper_trail import FACT, entries, said
from tests.test_reset import call, live  # noqa: F401  (live is a fixture)


@pytest.fixture
def store(tmp_path):
    return HalcyonStore(str(tmp_path / "one.db"))


@pytest.fixture
def trail(store):
    """Eight lines: /a to /d, each with its outcome, and a fact saved by /c on line 6."""
    log = PaperTrail(lambda: store)
    for name in "abcd":
        with log.step(f"/{name}", asked=name) as step:
            if name == "c":
                step.fact("saved", "f1", {"fact": FACT})
    assert log.check() == {"lines": 8, "problems": []}
    return log


def key(number):
    return f"log:{number:012d}"


def change(store, *statements):
    with sqlite3.connect(store.path) as db:
        for sql, *values in statements:
            db.execute(sql, values)


def raw(store):
    with sqlite3.connect(store.path) as db:
        return dict(db.execute("SELECT key, value FROM records"))


def value(store, number):
    return dict(entries(store.path))[key(number)]


def rebuild(store, lines):
    """What a careful person with the source would do: write these entries as a new chain in which every link fits."""
    previous = ""
    with sqlite3.connect(store.path) as db:
        db.execute("DELETE FROM records WHERE key LIKE 'log:%'")
        for number, entry in enumerate(lines, 1):
            entry = {**{k: v for k, v in entry.items() if k not in ("prev", "sum")}, "prev": previous}
            previous = _sum(str(number), _text(entry))
            db.execute("INSERT INTO records VALUES (?, ?, 0)", (key(number), _text({**entry, "sum": previous})))


def edited(entry, **changes):
    return {**entry, **changes}


def resummed(store, number, **changes):
    entry = {k: v for k, v in edited(value(store, number), **changes).items() if k != "sum"}
    return _text({**entry, "sum": _sum(str(number), _text(entry))})


PUT = "UPDATE records SET value = ? WHERE key = ?"
CUT = "DELETE FROM records WHERE key = ?"
TAMPERING = {
    "edited": (lambda s: change(s, (PUT, _text(edited(value(s, 3), command="/x")), key(3))), ["changed 3"]),
    "edited, with its own checksum put right": (lambda s: change(s, (PUT, resummed(s, 3, command="/x"), key(3))), ["unlinked 4"]),
    "newest edited, with its checksum put right": (lambda s: change(s, (PUT, resummed(s, 8, result="failed"), key(8))), ["rebuilt 8"]),
    "a name written twice": (lambda s: change(s, (PUT, '{"by": "engine", ' + _text(value(s, 3))[1:], key(3))), ["changed 3"]),
    "not an entry at all": (lambda s: change(s, (PUT, "nonsense", key(3))), ["changed 3"]),
    "a number and no entry": (lambda s: change(s, (PUT, "7", key(3))), ["changed 3"]),
    "removed": (lambda s: change(s, (CUT, key(3))), ["missing 3"]),
    "removed, and the rest moved up": (lambda s: change(s, (CUT, key(3)), *(("UPDATE records SET key = ? WHERE key = ?", key(n - 1), key(n)) for n in range(4, 9))), ["changed 3", "cut 7"]),
    "first one removed": (lambda s: change(s, (CUT, key(1))), ["missing 1"]),
    "inserted at the end": (lambda s: change(s, ("INSERT INTO records VALUES (?, ?, 0)", key(9), _text(value(s, 8)))), ["changed 9", "extra 9"]),
    "inserted at the end, fitting the chain": (lambda s: rebuild(s, [e for _, e in entries(s.path)] * 2), ["words_gone 14", "extra 16"]),
    "two swapped": (lambda s: change(s, (CUT, key(3)), (CUT, key(5)), ("INSERT INTO records VALUES (?, ?, 0)", key(3), _text(value(s, 5))), ("INSERT INTO records VALUES (?, ?, 0)", key(5), _text(value(s, 3)))), ["changed 3"]),
    "newest cut off": (lambda s: change(s, (CUT, key(7)), (CUT, key(8))), ["cut 6"]),
    "only the newest outcome cut off": (lambda s: change(s, (CUT, key(8))), ["cut 7"]),
    "emptied": (lambda s: change(s, ("DELETE FROM records",)), ["emptied 0"]),
    "rebuilt, one line different": (lambda s: rebuild(s, [edited(e, command="/x") if k == key(3) else e for k, e in entries(s.path)]), ["rebuilt 8"]),
    "rebuilt without a line": (lambda s: rebuild(s, [e for k, e in entries(s.path) if k != key(1)]), ["words_gone 5", "stranger 0", "cut 7"]),
    "rebuilt with a line no check expects": (lambda s: rebuild(s, [{"what": "?"}]), ["changed 1", "cut 1"]),
    "a fact's words edited": (lambda s: change(s, ("UPDATE records SET value = replace(value, 'bees', 'cats') WHERE key LIKE 'log_words:%'",)), ["words 6"]),
    "a fact's words removed": (lambda s: change(s, ("DELETE FROM records WHERE key LIKE 'log_words:%'",)), ["words_gone 6"]),
    "words added for no entry": (lambda s: change(s, ("INSERT INTO records VALUES ('log_words:f9:000000000002', '{}', 0)",)), ["stranger 0"]),
    "a key that is no line": (lambda s: change(s, ("INSERT INTO records VALUES ('log:zzz', '{}', 0)",)), ["stranger 0"]),
    "the outside checksum removed": (lambda s: Seal(s.path).clear(), ["no_seal 8"]),
    "the outside checksum spoiled": (lambda s: Seal(s.path).path.write_text("{"), ["no_seal 8"]),
}


@pytest.mark.parametrize("how", TAMPERING)
def test_tampering_is_caught_at_the_first_line_that_does_not_fit(how, store, trail):
    tamper, expected = TAMPERING[how]
    # Beside unrelated records, which are none of the log's business.
    store.put_record("lichen.session.v1", {"kept": True})
    tamper(store)
    seal, before = Seal(store.path).read(), raw(store)
    found = trail.check()
    assert [f"{p['what']} {p['n']}" for p in found["problems"]] == expected, found
    assert FACT not in " ".join(told(found))
    # Looking repairs nothing, on either side.
    assert trail.check() == found and (Seal(store.path).read(), raw(store)) == (seal, before)
    # Whatever was done, the log can still be read and written, and what was wrong does not go quiet.
    with trail.step("/after"):
        pass
    assert trail.read()["entries"][0]["command"] == "/after"
    assert trail.check()["problems"]
    assert before.items() <= raw(store).items()


def test_a_log_that_went_on_after_tampering_says_so_for_good(store, trail):
    change(store, (CUT, key(7)), (CUT, key(8)))
    for name in ("/e", "/f"):
        with trail.step(name):
            pass
    shown = trail.read()["entries"]
    assert [e.get("command", e["kind"]) for e in shown] == ["/f", "/e", "mismatch", "/c", "/b", "/a"]
    assert (shown[2]["expected"], shown[2]["found"]) == (8, 6)
    assert [p["what"] for p in trail.check()["problems"]] == ["noted"]
    Seal(store.path).clear()
    with trail.step("/g"):
        pass
    assert trail.read()["entries"][1]["expected"] is None


def test_a_database_taken_away_or_swapped_for_an_older_copy_shows(tmp_path):
    memory = MemoryZoneStore(tmp_path / "chat.db")
    assert memory.trail.check() == {"lines": 0, "problems": []}  # Never used.
    with memory.trail.step("/a"):
        pass
    older = (tmp_path / "chat.db").read_bytes()
    with memory.trail.step("/b"):
        pass
    (tmp_path / "chat.db").write_bytes(older)
    assert [p["what"] for p in MemoryZoneStore(tmp_path / "chat.db").trail.check()["problems"]] == ["cut"]
    (tmp_path / "chat.db").unlink()
    fresh = MemoryZoneStore(tmp_path / "chat.db").trail
    assert [p["what"] for p in fresh.check()["problems"]] == ["emptied"] and not (tmp_path / "chat.db").exists()


def test_a_log_that_cannot_be_read_is_never_called_sound(store, trail):
    store.path.write_bytes(b"not a database at all" * 200)
    assert [p["what"] for p in trail.check()["problems"]] == ["unread"]


# ---------- What must not look like tampering ----------

def test_forgetting_is_not_tampering_and_leaves_nothing_to_guess_from(store):
    memory = MemoryZoneStore(store)
    for text in (f"/remember {FACT}", "/remember I live in Oslo."):
        memory.handle_command(text, chat_scope="chat:x", exchanges=[], llm=None)
    mark = entries(store.path)[1][1]["facts"][0]["seal"]
    assert mark not in (_sum(FACT), _sum(_text({"fact": FACT})))  # Salted, so a guess cannot be tried against it.
    memory.handle_command("/forget all", chat_scope="chat:x", exchanges=[], llm=None)
    assert memory.trail.check() == {"lines": 6, "problems": []}
    memory.handle_command(f"/remember {FACT}", chat_scope="chat:x", exchanges=[], llm=None)
    assert memory.trail.check()["problems"] == []
    with sqlite3.connect(store.path) as db:
        assert db.execute("SELECT count(*) FROM records WHERE key LIKE 'log_words:%'").fetchone() == (1,)


def test_one_command_that_touches_a_fact_twice_is_not_tampering(store):
    log = PaperTrail(lambda: store)
    with log.step("/consolidate") as step:
        for _ in range(2):
            step.fact("noted", "f1", {"fact": FACT})
    assert log.check()["problems"] == []


CRASH = """
import os, sys
from mycelium import paper_trail
from mycelium.memory_zones import MemoryZoneStore
from mycelium.paper_trail import PaperTrail, Seal
from mycelium.store import HalcyonStore
store = HalcyonStore(sys.argv[1]); memory = MemoryZoneStore(store); where = sys.argv[2]
memory.handle_command("/remember I keep bees.", chat_scope="chat:x", exchanges=[], llm=None)
if where == "in a command":
    with memory.trail.step("/a"): os._exit(9)
if where == "while forgetting":
    whole = PaperTrail.erase_words
    PaperTrail.erase_words = lambda self, ids: (whole(self, ids), os._exit(9))
    memory.handle_command("/forget all", chat_scope="chat:x", exchanges=[], llm=None)
write, times = Seal.write, [0]
def stop(self, *at):
    times[0] += 1
    if where == "before the seal": os._exit(9)
    if where == "before the entry": write(self, *at); os._exit(9)
    if where == "before the last seal" and times[0] == 2: os._exit(9)
    write(self, *at)
Seal.write = stop
with memory.trail.step("/a"): pass
"""


@pytest.mark.parametrize("where", ["in a command", "while forgetting", "before the seal", "before the entry", "before the last seal"])
def test_a_crash_at_any_moment_is_not_tampering(where, store):
    assert subprocess.run([sys.executable, "-c", CRASH, str(store.path), where], check=False).returncode == 9
    log = PaperTrail(lambda: store)
    assert log.check()["problems"] == []
    with log.step("/after"):
        pass
    assert log.check()["problems"] == [] and "mismatch" not in [e["kind"] for e in log.read()["entries"]]


def test_two_programs_on_one_database_keep_one_chain(store):
    code = ("import sys; from mycelium.store import HalcyonStore; from mycelium.paper_trail import PaperTrail\n"
            "log = PaperTrail(lambda s=HalcyonStore(sys.argv[1]): s)\nfor n in range(40):\n"
            "    with log.step('/a'): pass\n    assert log.check()['problems'] == [], log.check()")
    running = [subprocess.Popen([sys.executable, "-c", code, str(store.path)], stderr=subprocess.PIPE, text=True) for _ in range(3)]
    assert [(p.communicate()[1], p.returncode) for p in running] == [("", 0)] * 3
    assert PaperTrail(lambda: store).check() == {"lines": 240, "problems": []}


def test_a_seal_that_cannot_be_written_stops_nothing_and_is_caught_up_later(store, trail, monkeypatch, capsys):
    with monkeypatch.context() as full:
        full.setattr(Seal, "write", lambda *_: (_ for _ in ()).throw(OSError("full")))
        with trail.step("/e"):
            pass
        assert trail.check()["problems"] == []  # This run knows where it left the log.
        assert [p["what"] for p in PaperTrail(lambda: store).check()["problems"]] == ["extra"]  # Another cannot.
    assert "could not be kept outside" in capsys.readouterr().out
    with trail.step("/f"):
        pass
    assert PaperTrail(lambda: store).check() == {"lines": 12, "problems": []}


def test_the_seal_is_private_and_holds_no_words(store, trail):
    path = Seal(store.path).path
    assert path.stat().st_mode & 0o077 == 0 and path.parent.stat().st_mode & 0o077 == 0
    assert set(json.loads(path.read_text())) == {"database", "at"} and len(Seal(store.path).read()) == 1
    assert [p.name for p in path.parent.iterdir()] == [path.name]
    assert Seal(store.path).read() != (EMPTY,)


def test_a_long_log_is_checked_quickly(store):
    lines, previous = [], ""
    for number in range(1, 20_001):
        entry = {"at": 1.0, "kind": "start", "command": "/ls", "asked": "mycelium/", "scope": "spore", "by": "person", "prev": previous}
        previous = _sum(str(number), _text(entry))
        lines.append((key(number), _text({**entry, "sum": previous}), 0))
    with sqlite3.connect(store.path) as db:
        db.executemany("INSERT INTO records VALUES (?, ?, ?)", lines)
    Seal(store.path).write((20_000, previous))
    began = time.perf_counter()
    assert PaperTrail(lambda: store).check() == {"lines": 20_000, "problems": []}
    assert time.perf_counter() - began < 3


# ---------- In the apps ----------

def test_each_app_says_so_on_request_at_startup_and_in_system_monitor(live, capsys, monkeypatch):  # noqa: F811
    from fastapi import FastAPI

    from mycelium.paper_trail import attach_check_route

    monkeypatch.setattr("mycelium.doctor._default_get", Mock(side_effect=OSError("stopped")))  # System Monitor asks Ollama.
    said("muscaria", "/memories")
    said("spore", "/memories")
    path = live["muscaria"].path
    change(HalcyonStore(str(path)), (CUT, key(2)))
    problem = "The log ends at line 1, and it had 2 lines."
    assert call("GET", "/muscaria/api/log/check")[1] == {"lines": 1, "problems": [problem]}
    assert call("GET", "/spore/api/log/check")[1] == {"lines": 2, "problems": []}
    assert call("GET", "/chat/api/log/check")[1] == {"lines": 0, "problems": []}
    checks = {c["name"]: c for c in call("GET", "/api/hub/doctor")[1]["checks"] if c["name"].startswith("Paper trail")}
    assert [(c["status"], c["detail"]) for c in checks.values()] == [
        ("OK", "No commands yet."), ("OK", "No commands yet."), ("WARN", problem), ("OK", "2 lines, as written.")]
    store = HalcyonStore(str(path))
    capsys.readouterr()
    attach_check_route(FastAPI(), PaperTrail(lambda: store), "Muscaria")
    assert capsys.readouterr().out == f"[Muscaria] The paper trail does not add up. {problem}\n"


def test_a_line_that_was_written_over_does_not_hide_the_others(live):  # noqa: F811
    for _ in range(2):
        said("spore", "/memories")
    change(HalcyonStore(str(live["spore"].path)), (PUT, "nonsense", key(3)))
    shown = call("GET", "/spore/api/log")[1]["entries"]
    assert shown[0] == {"n": 3, "kind": "unreadable"} and [(e["n"], e["result"]) for e in shown[1:]] == [(1, "done")]
    said("core", "/memories")
    change(HalcyonStore(str(live["core"].path)), (PUT, "nonsense", key(1)))
    assert call("POST", "/chat/api/chat/log", {})[1]["entries"] == [{"n": 1, "kind": "unreadable"}]


def test_a_reset_and_a_restore_are_not_tampering_but_a_changed_backup_is(live):  # noqa: F811
    said("muscaria", f"/remember {FACT}")
    look = call("POST", "/api/hub/reset/look", {"apps": ["muscaria"]})[1]
    backup = call("POST", "/api/hub/reset", {"apps": ["muscaria"], "token": look["token"], "word": "RESET"})[1]["backup"]["id"]
    assert call("GET", "/muscaria/api/log/check")[1] == {"lines": 1, "problems": []}
    said("muscaria", "/memories")
    again = call("POST", "/api/hub/reset/restore", {"backup_id": backup})[1]["backup"]["id"]
    assert call("GET", "/muscaria/api/log/check")[1] == {"lines": 3, "problems": []}
    assert entries(live["muscaria"].path)[-1][1]["kind"] == "restore"
    # The copy is changed while it sits on the disk, and then brought back.
    (copy,) = live["muscaria"].path.parent.rglob(f"{again}/muscaria.db")
    change(HalcyonStore(str(copy)), (PUT, _text(edited(value(HalcyonStore(str(copy)), 2), command="/x")), key(2)))
    assert call("POST", "/api/hub/reset/restore", {"backup_id": again})[0] == 200
    assert call("GET", "/muscaria/api/log/check")[1]["problems"] == ["Line 2 was changed after it was written."]
