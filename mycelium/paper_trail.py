"""The paper trail: a lasting log of every command, kept in Halcyon's own records (P14-01, D-030).

Receipts (receipts.py) are what the body feels in passing, and they end with a restart. This is the tree ring.

- A command leaves two entries: one before it runs and one for how it ended. A crash between them leaves the first
  alone, and that is how an interrupted command shows.
- An entry never changes. The words of a fact are kept beside the entries, filed under the fact, so forgetting it
  removes the words and leaves the entry saying that something was saved and then forgotten.
- A command that nobody typed or clicked does not run when its first entry cannot be written.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterable, Iterator

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from .chat_intake import redact
from .store import LOG_KEY, LOG_WORDS_KEY, HalcyonStore
from .turn_guard import TurnTimeout

# Who set a command going: the person, by typing or clicking; the person, by agreeing to a suggestion; a setting the
# person switched on; or the engine by itself.
PERSON, APPROVED, ALLOWED, ENGINE = "person", "approved", "allowed", "engine"
DONE, REFUSED, FAILED = "done", "refused", "failed"
PAGE = 100
MAX_ASKED = 160
WITHHELD_NOTE = "It looked like it held a password or a key, so it was not run and its words are not kept."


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

    def __init__(self, get_store: Callable[[], HalcyonStore] | None, *, exists: Callable[[], bool] = lambda: True):
        self._get_store, self._exists = get_store, exists
        self._running: set[int] = set()
        self._lock = threading.Lock()

    def _append(self, entry: dict[str, Any], words: dict[str, dict[str, Any]] | None = None) -> int:
        assert self._get_store is not None
        with self._get_store().connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                last = db.execute(
                    "SELECT max(key) FROM records WHERE key >= ? AND key < ?", (LOG_KEY, LOG_KEY + "~")).fetchone()[0]
                number = int(last[len(LOG_KEY):]) + 1 if last else 1
                now = time.time()
                rows = [(f"{LOG_KEY}{number:012d}", {"at": now, **entry})]
                rows += [(f"{LOG_WORDS_KEY}{fact}:{number:012d}", said) for fact, said in (words or {}).items()]
                # A plain INSERT: a number already taken is an error here, never an entry written over.
                db.executemany("INSERT INTO records (key, value, updated_at) VALUES (?, ?, ?)",
                               [(key, json.dumps(value, ensure_ascii=False), now) for key, value in rows])
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        return number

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
        with self._lock:
            running = set(self._running)
        shown: list[dict[str, Any]] = []
        with self._get_store().connect() as db:
            found = db.execute(
                "SELECT key, value FROM records WHERE key >= ? AND key < ? AND json_extract(value, '$.kind') != 'end' "
                "ORDER BY key DESC LIMIT ?", (LOG_KEY, top, limit + 1)).fetchall()
            for key, value in found[:limit]:
                entry = {"n": int(key[len(LOG_KEY):]), **json.loads(value)}
                if entry["kind"] == "start":
                    # Nearly always the very next entry, so this stops at once.
                    end = db.execute(
                        "SELECT key, value FROM records WHERE key > ? AND key < ? AND json_extract(value, '$.of') = ? "
                        "ORDER BY key LIMIT 1", (key, LOG_KEY + "~", entry["n"])).fetchone()
                    ended = json.loads(end[1]) if end else {
                        "result": "running" if entry["n"] in running else "unfinished", "note": "", "facts": []}
                    for fact in ended["facts"]:
                        words = db.execute("SELECT value FROM records WHERE key = ?",
                                           (f"{LOG_WORDS_KEY}{fact['id']}:{end[0][len(LOG_KEY):]}",)).fetchone()
                        fact["words"] = json.loads(words[0]) if words else None
                    entry.update({name: ended[name] for name in ("result", "note", "facts")})
                shown.append(entry)
        return {"entries": shown, "more": len(found) > limit}


def attach_log_route(app: FastAPI, trail: PaperTrail) -> None:
    """``GET /api/log``, for an app whose database belongs to one person's one session. Reading is all it can do."""

    @app.get("/api/log")
    def paper_trail(before: int | None = None):
        return JSONResponse(trail.read(before), headers={"Cache-Control": "no-store"})
