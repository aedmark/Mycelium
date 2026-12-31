"""The paper trail: a lasting log of every command, kept in Halcyon's own records (P14-01, D-030).

Receipts (receipts.py) are what the body feels in passing, and they end with a restart. This is the tree ring.

- A command leaves two entries: one before it runs and one for how it ended. A crash between them leaves the first
  alone, and that is how an interrupted command shows.
- An entry never changes. The words of a fact are kept beside the entries, filed under the fact, so forgetting it
  removes the words and leaves the entry saying that something was saved and then forgotten.
- A command that nobody typed or clicked does not run when its first entry cannot be written.

Tree rings also show a graft (P14-01b, D-031). Each entry carries a checksum over itself and the checksum before it,
so a change anywhere breaks every ring after it. The newest checksum is kept outside the database too, because cutting
off the newest entries, or growing the whole log again, leaves a chain that fits. This shows tampering and does not
prevent it: someone who can change every file here can change both.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .chat_intake import redact
from .config import get_config_path
from .store import LOG_KEY, LOG_WORDS_KEY, HalcyonStore
from .turn_guard import TurnTimeout

# Who set a command going: the person, by typing or clicking; the person, by agreeing to a suggestion; a setting the
# person switched on; or the engine by itself.
PERSON, APPROVED, ALLOWED, ENGINE = "person", "approved", "allowed", "engine"
DONE, REFUSED, FAILED = "done", "refused", "failed"
PAGE = 100
MAX_ASKED = 160
WITHHELD_NOTE = "It looked like it held a password or a key, so it was not run and its words are not kept."


# The commands that forget facts. One that was cut off or failed may have taken words out without getting to say so.
FORGETTING = {"/forget", "New session", "Delete chat"}

# A place in the log: how many entries there are, and the newest one's checksum.
Tip = tuple[int, str]
EMPTY: Tip = (0, "")


def _text(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _sum(*parts: str) -> str:
    # The length goes first, so that moving a character from one part to the next is a change.
    return hashlib.sha256("".join(f"{len(part)}:{part}" for part in parts).encode("utf-8", "surrogatepass")).hexdigest()


def _line(key: str) -> int:
    """The number in an entry's or a fact's key. Zero, which no line has, when something else wrote the key."""
    number = str(key).rsplit(":", 1)[-1]
    return int(number) if len(number) == 12 and number.isascii() and number.isdigit() else 0


def _tip(db: sqlite3.Connection) -> Tip:
    # Only keys that can be ours. A stranger's would otherwise stop every command after it from being logged.
    row = db.execute("SELECT key, value FROM records WHERE key GLOB ? ORDER BY key DESC LIMIT 1", (LOG_KEY + "[0-9]" * 12,)).fetchone()
    if row is None:
        return EMPTY
    try:
        return _line(row[0]), str(json.loads(row[1])["sum"])
    except (ValueError, KeyError, TypeError, RecursionError):
        return _line(row[0]), ""


class Seal:
    """The newest checksum and the number of entries, kept beside the config instead of in the database.

    It is written before an entry is committed, naming the place before it as well, and again after. So a power cut
    between the two leaves a seal that fits the log either way, and at no other time is an older place accepted.
    """

    def __init__(self, database: Path):
        database = database.resolve()
        self.database = str(database)
        name = f"{database.stem}-{hashlib.sha256(self.database.encode()).hexdigest()[:10]}.json"
        self.path = get_config_path().with_name("log-seals") / name

    def read(self) -> tuple[Tip, ...] | None:
        """The places the log may be at, newest first, or None when there is no seal to go by."""
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            return tuple((int(number), str(checksum)) for number, checksum in saved["at"]) or None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def write(self, *at: Tip) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        partial = self.path.with_suffix(f".{secrets.token_hex(4)}.partial")
        try:
            with open(os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
                file.write(_text({"database": self.database, "at": at}))
            partial.replace(self.path)
        finally:
            partial.unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)


class TrailUnwritable(Exception):
    """The log could not take a first entry, so a command that nobody typed must not run."""


class Step:
    """What one command did, filled in while it runs. It counts as done until something says otherwise."""

    def __init__(self) -> None:
        self.result, self.note = DONE, ""
        self.facts: list[dict[str, Any]] = []
        self.words: dict[str, dict[str, Any]] = {}

    def refuse(self, note: str) -> None:
        self.result, self.note = REFUSED, note

    def fail(self, note: str) -> None:
        self.result, self.note = FAILED, note

    def fact(self, did: str, fact_id: str, words: dict[str, Any] | None = None, **about: Any) -> None:
        """``words`` are the fact's own, and go when it is forgotten. Nothing in ``about`` may repeat them."""
        self.facts.append({"did": did, "id": fact_id, **about})
        if words:
            self.words[fact_id] = words


def _short(text: str) -> str:
    return " ".join(redact(text).split())[:MAX_ASKED]


class PaperTrail:
    """Written through ``get_store``, which is asked only when there is something to write or to read."""

    def __init__(self, get_store: Callable[[], HalcyonStore] | None, *, path: Path | None = None):
        # ``path`` is where a database will be that may not have been made yet. Reading does not make it.
        self._get_store, self._path = get_store, path
        # Where the log was left when its seal could not be written. This run knows that place is its own.
        self._unsealed: Tip | None = None
        self._running: set[int] = set()
        self._lock = threading.Lock()
        # Held while an entry and its seal are written, so a check never sees one without the other.
        self._writing = threading.RLock()

    def _exists(self) -> bool:
        return self._get_store is not None and (self._path is None or str(self._path) == ":memory:" or self._path.exists())

    def _seal(self) -> Seal | None:
        assert self._get_store is not None
        path = self._path or self._get_store().path
        return None if str(path) == ":memory:" else Seal(path)

    def _append(self, entry: dict[str, Any], words: dict[str, dict[str, Any]] | None = None) -> int:
        assert self._get_store is not None
        store, seal = self._get_store(), self._seal()
        with self._writing, store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                now, tip = time.time(), _tip(db)
                kept = seal.read() if seal is not None else None
                known, before = kept or (EMPTY,), tip
                if seal is not None and tip not in known and tip != self._unsealed:
                    # Sealing this place would hide that it is the wrong one, so the log says it first, for good.
                    before = known[0]
                    tip = self._insert(db, tip, now, {"kind": "mismatch", "expected": kept[0][0] if kept else None, "found": tip[0]})
                number, checksum = new = self._insert(db, tip, now, entry, words)
                if seal is not None:
                    self._write_seal(seal, new, before)
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
            if seal is not None:
                # Another program may share this database, and may have added an entry and its seal since the commit.
                db.execute("BEGIN IMMEDIATE")
                try:
                    if _tip(db) == new:
                        self._write_seal(seal, new)
                finally:
                    db.execute("ROLLBACK")
        return number

    def _write_seal(self, seal: Seal, *at: Tip) -> None:
        self._unsealed = None
        try:
            seal.write(*at)
        except OSError as error:
            self._unsealed = at[0]
            # The entry matters more than its seal, and the next check says that the two have parted.
            print(f"[Mycelium] The log's checksum could not be kept outside its database: {type(error).__name__}")

    @staticmethod
    def _insert(db: sqlite3.Connection, tip: Tip, now: float, entry: dict[str, Any], words: dict[str, dict[str, Any]] | None = None) -> Tip:
        """Add one entry after ``tip``, and return where that leaves the log."""
        number, rows = tip[0] + 1, []
        # The entry seals each fact's words through a salt kept with them. Once both are gone, the seal gives nothing away.
        seals = {}
        for fact, said in (words or {}).items():
            salt = secrets.token_hex(16)
            seals[fact] = _sum(salt, _text(said))
            rows.append((f"{LOG_WORDS_KEY}{fact}:{number:012d}", _text({"salt": salt, "words": said})))
        entry = {"at": now, **entry, "prev": tip[1]}
        if seals:
            entry["facts"] = [{**fact, "seal": seals[fact["id"]]} if fact["id"] in seals else fact for fact in entry["facts"]]
        checksum = _sum(str(number), _text(entry))
        rows.append((f"{LOG_KEY}{number:012d}", _text({**entry, "sum": checksum})))
        # A plain INSERT: a number already taken is an error here, never an entry written over.
        db.executemany("INSERT INTO records (key, value, updated_at) VALUES (?, ?, ?)", [(key, value, now) for key, value in rows])
        return number, checksum

    @contextmanager
    def step(self, command: str | None, *, asked: str = "", scope: str = "", by: str = PERSON) -> Iterator[Step]:
        """Log a command around the code that runs it. With no ``command`` this is not one, and nothing is written.

        ``asked`` is what came with it. Never pass a fact's words there: an entry cannot be changed to forget them.
        """
        if by not in (PERSON, APPROVED, ALLOWED, ENGINE):
            raise ValueError(f"Nobody called {by!r} can run a command.")
        step, began = Step(), None
        if command is not None and self._get_store is not None:
            try:
                began = self._append({"kind": "start", "command": command, "asked": _short(asked), "scope": scope, "by": by})
            except (sqlite3.Error, OSError) as error:
                if by != PERSON:
                    raise TrailUnwritable(command) from error
                print(f"[Mycelium] {command} could not be logged: {type(error).__name__}")
        if began is None:
            yield step
            return
        with self._lock:
            self._running.add(began)
        try:
            yield step
        except TurnTimeout:
            step.fail("It took too long, so it was undone.")
            raise
        except BaseException:
            if step.result == DONE:
                step.fail("It stopped with an error.")
            raise
        finally:
            try:
                self._append({"kind": "end", "of": began, "result": step.result, "note": _short(step.note),
                              "facts": step.facts}, step.words)
            except (sqlite3.Error, OSError) as error:
                # The command has already run. Its first entry stays, and shows as never finished.
                print(f"[Mycelium] How {command} ended could not be logged: {type(error).__name__}")
            with self._lock:
                self._running.discard(began)

    def withheld(self, command: str | None, *, scope: str = "") -> None:
        """A command turned away for holding a credential: its name, and nothing else that was typed."""
        with self.step(command, scope=scope) as step:
            step.refuse(WITHHELD_NOTE)

    def note(self, kind: str, **about: Any) -> None:
        """A line that is no command: a reset or a restore, which put a different log in this one's place."""
        self._append({"kind": kind, **about})

    def check(self) -> dict[str, Any]:
        """Whether the log is as Mycelium wrote it. Each problem names the first line it touches. Nothing is repaired."""
        if self._get_store is None:
            return {"lines": 0, "problems": []}
        try:
            return self._check()
        except (sqlite3.Error, OSError):
            # Said rather than raised: a log that cannot be checked must never look like one that was.
            return {"lines": 0, "problems": [{"n": 0, "what": "unread"}]}

    def _check(self) -> dict[str, Any]:
        assert self._get_store is not None
        if not self._exists():
            known = Seal(self._path).read()
            return {"lines": 0, "problems": [{"n": 0, "what": "emptied", "sealed": known[0][0]}] if known and EMPTY not in known else []}
        with self._writing:
            seal = self._seal()
            with self._get_store().connect() as db:
                # Nothing may be added between reading the log and reading its seal, by this program or another.
                db.execute("BEGIN IMMEDIATE")
                try:
                    rows = db.execute("SELECT key, value FROM records WHERE key >= ? AND key < ? ORDER BY key", (LOG_KEY, LOG_KEY + "~")).fetchall()
                    words = dict(db.execute("SELECT key, value FROM records WHERE key >= ? AND key < ?", (LOG_WORDS_KEY, LOG_WORDS_KEY + "~")).fetchall())
                    known = seal.read() if seal is not None else None
                finally:
                    db.execute("ROLLBACK")
        problems: list[dict[str, Any]] = []
        tip, broken = EMPTY, False
        sealed: list[tuple[int, str, str]] = []  # line, fact, seal
        forgot: dict[str, int] = {}
        forgetting, noted, strangers = set(), [], 0
        for key, value in rows:
            number, found = tip[0] + 1, _line(key)
            try:
                entry = json.loads(value)
                checksum = entry.pop("sum")
                # Compared as text, so a second copy of a name inside the entry cannot hide behind the first.
                whole = _text({**entry, "sum": checksum}) == value and checksum == _sum(str(found), _text(entry))
                follows = entry["prev"] == tip[1]
                kind, facts = entry["kind"], entry["facts"] if entry["kind"] == "end" else []
                if kind == "start" and entry["command"] in FORGETTING:
                    forgetting.add(found)
                elif kind == "end" and entry["result"] != FAILED:
                    forgetting.discard(entry["of"])
                gone = [fact["id"] for fact in facts if fact["did"] == "forgot"]
                marks = [(found, str(fact["id"]), fact["seal"]) for fact in facts if fact["did"] != "forgot" and "seal" in fact]
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                whole, follows, checksum = False, True, ""
            if not found:
                strangers += 1
                continue
            if not broken and (found != number or not whole or not follows):
                broken = True
                problems.append(
                    {"n": number, "what": "missing"} if found != number else
                    {"n": found, "what": "changed"} if not whole else {"n": found, "what": "unlinked"})
            tip = (found, checksum)
            if not whole:
                continue
            if kind == "mismatch":
                noted.append({"n": found, "what": "noted"})
            forgot.update(dict.fromkeys(gone, found))
            sealed += marks
        cut_off = max(forgetting, default=0)
        for number, fact, mark in sealed:
            kept = words.get(f"{LOG_WORDS_KEY}{fact}:{number:012d}")
            if kept is None:
                # Forgotten later, or a crash came while it was being forgotten.
                fits = max(forgot.get(fact, 0), cut_off) > number
            else:
                try:
                    saved = json.loads(kept)
                    fits = _text(saved) == kept and _sum(saved["salt"], _text(saved["words"])) == mark
                except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                    fits = False
            if not fits:
                problems.append({"n": number, "what": "words" if kept is not None else "words_gone"})
                break
        ours = {f"{LOG_WORDS_KEY}{fact}:{number:012d}" for number, fact, _ in sealed}
        if strangers or (not broken and any(key not in ours for key in words)):
            problems.append({"n": 0, "what": "stranger"})
        if seal is not None and tip not in (known or (EMPTY,)) and tip != self._unsealed:
            last = known[0][0] if known else 0
            what = "no_seal" if not known else "emptied" if not rows else "cut" if tip[0] < last else "extra" if tip[0] > last else "rebuilt"
            problems.append({"n": tip[0], "what": what, "sealed": last})
        return {"lines": len(rows), "problems": problems + noted}

    def erase_words(self, fact_ids: Iterable[str]) -> None:
        """Forgotten facts take their words with them. The entries stay."""
        assert self._get_store is not None
        with self._get_store().connect() as db:
            db.executemany("DELETE FROM records WHERE substr(key, 1, ?) = ?",
                           [(len(LOG_WORDS_KEY) + len(fact) + 1, f"{LOG_WORDS_KEY}{fact}:") for fact in fact_ids])

    def read(self, before: int | None = None, limit: int = PAGE) -> dict[str, Any]:
        """The newest commands first, each with how it ended. ``before`` is the last number already shown."""
        if self._get_store is None or not self._exists():
            return {"entries": [], "more": False}
        top = f"{LOG_KEY}{before:012d}" if before is not None else LOG_KEY + "~"
        # A line that something else wrote over must not keep the rest of the log from being read.
        kind, of = (f"CASE WHEN json_valid(value) THEN json_extract(value, '$.{name}') END" for name in ("kind", "of"))
        with self._lock:
            running = set(self._running)
        shown: list[dict[str, Any]] = []
        with self._get_store().connect() as db:
            found = db.execute(
                f"SELECT key, value FROM records WHERE key GLOB ? AND key < ? AND {kind} IS NOT 'end' "
                "ORDER BY key DESC LIMIT ?", (LOG_KEY + "[0-9]" * 12, top, limit + 1)).fetchall()
            for key, value in found[:limit]:
                number = _line(key)
                try:
                    entry = {**json.loads(value), "n": number}
                    entry["at"] = float(entry["at"])
                    if entry["kind"] == "start":
                        # Nearly always the very next entry, so this stops at once.
                        end = db.execute(f"SELECT key, value FROM records WHERE key > ? AND key < ? AND {of} = ? ORDER BY key LIMIT 1",
                                         (key, LOG_KEY + "~", number)).fetchone()
                        ended = json.loads(end[1]) if end else {
                            "result": "running" if number in running else "unfinished", "note": "", "facts": []}
                        for fact in ended["facts"]:
                            words = db.execute("SELECT value FROM records WHERE key = ?",
                                               (f"{LOG_WORDS_KEY}{fact['id']}:{end[0][len(LOG_KEY):]}",)).fetchone()
                            fact["words"] = json.loads(words[0])["words"] if words else None
                            fact.pop("seal", None)
                        entry.update({name: ended[name] for name in ("result", "note", "facts")})
                    entry.pop("prev", None)
                    entry.pop("sum", None)
                except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
                    entry = {"n": number, "kind": "unreadable"}
                shown.append(entry)
        return {"entries": shown, "more": len(found) > limit}


# The checks in plain words. {n} is the line and {sealed} the number of lines there should be.
WHAT = {
    "missing": "Line {n} is missing.",
    "changed": "Line {n} was changed after it was written.",
    "unlinked": "Line {n} does not follow from the line before it, so lines were changed, taken out, put in or moved.",
    "words": "The words of a fact beside line {n} are not the ones that were written.",
    "words_gone": "The words of a fact beside line {n} are gone, and nothing says that it was forgotten.",
    "stranger": "Something other than Mycelium added a record to the log.",
    "unread": "The log could not be read, so it could not be checked.",
    "emptied": "The log is empty, and it had {sealed} lines.",
    "cut": "The log ends at line {n}, and it had {sealed} lines.",
    "extra": "The log has {n} lines, and Mycelium last kept count of {sealed}.",
    "rebuilt": "The newest line, {n}, is not the one Mycelium wrote.",
    "no_seal": "The checksum kept outside the database is missing, so lines cut from the end would not show.",
    "noted": "Line {n} says that the log before it did not match the checksum kept outside the database.",
}


def told(checked: dict[str, Any]) -> list[str]:
    return [WHAT[problem["what"]].format(**{"sealed": "", **problem}) for problem in checked["problems"]]


def attach_check_route(app: FastAPI, trail: PaperTrail, title: str) -> None:
    """``GET /api/log/check``, and the same check now, as the app starts. It gives line numbers and no words."""

    @app.get("/api/log/check")
    def check_trail():
        checked = trail.check()
        return JSONResponse({"lines": checked["lines"], "problems": told(checked)}, headers={"Cache-Control": "no-store"})

    for problem in told(trail.check()):
        print(f"[{title}] The paper trail does not add up. {problem}", flush=True)


def attach_log_route(app: FastAPI, trail: PaperTrail, title: str) -> None:
    """``GET /api/log``, for an app whose database belongs to one person's one session. Reading is all it can do."""

    attach_check_route(app, trail, title)

    @app.get("/api/log")
    def paper_trail(before: int | None = None):
        return JSONResponse(trail.read(before), headers={"Cache-Control": "no-store"})
