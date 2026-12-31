"""Factory reset: back everything up, prove the backup, and only then erase (D-026).

A reset is the one act the colony cannot regrow from, so each step refuses unless the step before it held:
look (what is there, and a one-use token for exactly that), confirm (a typed word), back up and verify, erase,
and put it all back if any erase fails. It touches saved data only. Settings, models and Spore's workspace files
are not its business. The fruiting bodies are handed in by the Hub, so this module never imports them (INV-001).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import sqlite3
import time
from contextlib import ExitStack, closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, ContextManager, Sequence

from .paper_trail import PaperTrail, Seal
from .store import LOG_KEY, LOG_WORDS_KEY, HalcyonStore

RESET_WORD = "RESET"
DELETE_WORD = "DELETE"
TOKEN_SECONDS = 600
_BACKUP_ID = re.compile(r"\d{8}-\d{6}-[0-9a-f]{6}")


class ResetRefused(Exception):
    """A safeguard stopped the action. The message is for the person, and says what became of their data."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class ResetTarget:
    title: str
    path: Path
    # Holds the app still: no turn may start, and none may be running.
    exclusive: Callable[[], ContextManager[None]]
    # Makes the live app forget what it holds in memory and read its database again.
    reload: Callable[[], None]


def _read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)


def _tables(db: sqlite3.Connection, schema: str = "main") -> list[str]:
    rows = db.execute(f"SELECT name FROM {schema}.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")
    return sorted(name for (name,) in rows)


def _row_counts(path: Path) -> dict[str, int]:
    with closing(_read_only(path)) as db:
        return {name: db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0] for name in _tables(db)}


def contents(path: Path) -> dict[str, int]:
    """What a person would miss, by name. Empty when nothing is saved."""
    if not path.exists():
        return {}
    found: dict[str, int] = {}

    def add(label: str, count: int) -> None:
        if count:
            found[label] = found.get(label, 0) + count

    with closing(_read_only(path)) as db:
        tables = _tables(db)
        if "chat_sessions" in tables:
            add("chats", db.execute("SELECT count(*) FROM chat_sessions").fetchone()[0])
        if "memory_zones" in tables:
            add("saved facts and notes", db.execute("SELECT count(*) FROM memory_zones").fetchone()[0])
        for table, label in (("memories", "older memories"), ("lexicon_hive", "learned words")):
            if table in tables:
                add(label, db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
        for key, value in db.execute("SELECT key, value FROM records") if "records" in tables else ():
            try:
                saved = json.loads(value)
            except ValueError:
                saved = None
            if key.startswith(LOG_KEY):
                # The line that opens a new log after a reset is not something to lose.
                add("logged commands", int(isinstance(saved, dict) and saved.get("kind") == "start"))
            elif key.startswith(LOG_WORDS_KEY):
                pass  # The words of facts, which are counted as facts.
            elif ".session." in key:
                add("messages", len(saved.get("exchanges") or ()) if isinstance(saved, dict) else 1)
            elif ".pictures." in key:
                add("pictures", len(saved) if isinstance(saved, list) else 1)
            elif ".gravity_wells." in key:
                pull = saved.get("pull") if isinstance(saved, dict) else None
                add("learned cliché lists", len(pull) if isinstance(pull, dict) else 1)
            elif ".archive." in key:
                add("past adventures", 1)
            elif ".adventure." in key:
                # An empty table is saved between adventures. It is not something to lose.
                if not isinstance(saved, dict) or saved.get("mode") or saved.get("transcript"):
                    add("current adventure", 1)
            else:
                add("other records", 1)
    return found


def _fingerprint(path: Path) -> tuple[int, int] | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size


def _copy_database(source: Path, target: Path) -> None:
    """SQLite's own backup: a consistent copy even if the file is open, applied as one transaction."""
    with closing(_read_only(source)) as src, closing(sqlite3.connect(target, timeout=10)) as dst:
        dst.execute("PRAGMA secure_delete = ON")
        src.backup(dst)


def _verify(path: Path, expected: dict[str, int]) -> None:
    with closing(_read_only(path)) as db:
        healthy = db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    if not healthy or _row_counts(path) != expected:
        raise sqlite3.DatabaseError("The copy does not match the original.")


def _erase(path: Path) -> None:
    with closing(sqlite3.connect(path, timeout=10, isolation_level=None)) as db:
        db.execute("PRAGMA secure_delete = ON")
        db.execute("BEGIN IMMEDIATE")
        try:
            for name in _tables(db):
                db.execute(f'DELETE FROM "{name}"')
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        try:
            db.execute("VACUUM")
        except sqlite3.Error:
            pass  # The rows are gone and overwritten; only the file stays its old size.


def _first_line(path: Path, kind: str, backup: str, before: str = "") -> None:
    """Say in the log that something put it here, and where what it replaced can be found (P14-01)."""
    store = HalcyonStore(str(path))
    PaperTrail(lambda: store).note(kind, backup=backup, before=before)


class FactoryReset:
    def __init__(self, targets: dict[str, ResetTarget], backup_root: Path):
        self.targets = targets
        self.root = backup_root
        self._looks: dict[str, tuple[tuple[str, ...], dict, float]] = {}

    def _chosen(self, keys: Sequence[str]) -> tuple[str, ...]:
        chosen = tuple(key for key in self.targets if key in set(keys))
        if not chosen or len(chosen) != len(set(keys)):
            raise ResetRefused("Choose which apps to reset. Nothing was erased.", 422)
        return chosen

    def _prints(self, keys: Sequence[str]) -> dict:
        return {key: _fingerprint(self.targets[key].path) for key in keys}

    def _hold(self, held: ExitStack, keys: Sequence[str]) -> None:
        for key in keys:
            try:
                held.enter_context(self.targets[key].exclusive())
            except Exception as error:
                raise ResetRefused(
                    f"{self.targets[key].title} is in the middle of a reply. Wait for it to finish, then try again. "
                    "Nothing was changed."
                ) from error

    def overview(self) -> dict:
        return {
            "apps": {
                key: {"title": target.title, "contents": contents(target.path)} for key, target in self.targets.items()
            },
            "backups": self.backups(),
            "backup_dir": str(self.root),
        }

    def look(self, keys: Sequence[str]) -> dict:
        """What a reset would erase, and the token that allows that reset and no other."""
        chosen = self._chosen(keys)
        now = time.monotonic()
        self._looks = {token: look for token, look in self._looks.items() if look[2] > now}
        token = secrets.token_urlsafe(24)
        prints = self._prints(chosen)
        self._looks[token] = (chosen, prints, now + TOKEN_SECONDS)
        return {
            "token": token,
            "apps": {
                key: {"title": self.targets[key].title, "contents": contents(self.targets[key].path)} for key in chosen
            },
        }

    def reset(self, keys: Sequence[str], token: str, word: str) -> dict:
        chosen = self._chosen(keys)
        if word != RESET_WORD:
            raise ResetRefused(f"Type {RESET_WORD} to confirm. Nothing was erased.", 422)
        look = self._looks.pop(token, None)
        if look is None or look[2] <= time.monotonic() or look[0] != chosen:
            raise ResetRefused("That confirmation has expired. Look over what will be erased and confirm again. "
                               "Nothing was erased.")
        with ExitStack() as held:
            self._hold(held, chosen)
            if self._prints(chosen) != look[1]:
                raise ResetRefused("Something was saved since you looked. Check the list and confirm again. "
                                   "Nothing was erased.")
            backup = self._back_up(chosen, "factory reset")
            try:
                for key in chosen:
                    if self.targets[key].path.exists():
                        _erase(self.targets[key].path)
                        Seal(self.targets[key].path).clear()
                        _first_line(self.targets[key].path, "reset", backup["id"])
            except (OSError, sqlite3.Error) as error:
                self._put_back(backup)
                self._reload(chosen)
                raise ResetRefused("The reset failed part way, so everything was put back from the backup.", 500) from error
            self._reload(chosen)
        return {"erased": list(chosen), "backup": backup}

    def _reload(self, keys: Sequence[str]) -> None:
        for key in keys:
            self.targets[key].reload()

    def _back_up(self, keys: Sequence[str], reason: str) -> dict:
        backup_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}"
        partial = self.root / f".partial-{backup_id}"
        try:
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            partial.mkdir(mode=0o700)
            rows, seals = {}, {}
            for key in keys:
                source = self.targets[key].path
                if not source.exists():
                    continue
                copy = partial / f"{key}.db"
                os.close(os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
                _copy_database(source, copy)
                rows[key] = _row_counts(source)
                seals[key] = Seal(source).read()
                _verify(copy, rows[key])
            manifest = {
                "version": 1, "id": backup_id, "created_at": time.time(), "reason": reason, "rows": rows,
                # The log's checksum goes with the log, so a restore can tell whether the copy was changed too (P14-01b).
                "seals": seals,
                "apps": {key: contents(self.targets[key].path) for key in keys},
            }
            (partial / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
            for file in partial.iterdir():
                with open(file, "rb") as handle:
                    os.fsync(handle.fileno())
            # Named only once it is whole, so a half-written copy is never offered as a backup.
            partial.rename(self.root / backup_id)
        except (OSError, sqlite3.Error) as error:
            shutil.rmtree(partial, ignore_errors=True)
            raise ResetRefused("A backup could not be made and checked, so nothing was erased.", 500) from error
        return manifest

    def _load(self, backup_id: str) -> dict:
        if not _BACKUP_ID.fullmatch(backup_id):
            raise ResetRefused("That backup was not found.", 404)
        try:
            manifest = json.loads((self.root / backup_id / "manifest.json").read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise ResetRefused("That backup was not found.", 404) from error
        if (
            not isinstance(manifest, dict) or manifest.get("version") != 1 or manifest.get("id") != backup_id
            or not isinstance(manifest.get("apps"), dict) or not isinstance(manifest.get("rows"), dict)
            or not set(manifest["rows"]) <= set(manifest["apps"]) <= set(self.targets)
        ):
            raise ResetRefused("That backup cannot be read by this version of Mycelium.", 422)
        return manifest

    def backups(self) -> list[dict]:
        """Newest first. A folder that is not a whole backup is left out, not guessed at."""
        found = []
        for folder in self.root.iterdir() if self.root.is_dir() else ():
            try:
                manifest = self._load(folder.name)
            except ResetRefused:
                continue
            found.append({
                "id": manifest["id"], "created_at": manifest["created_at"], "reason": manifest["reason"],
                "bytes": sum(file.stat().st_size for file in folder.iterdir()),
                "apps": {key: {"title": self.targets[key].title, "contents": held}
                         for key, held in manifest["apps"].items()},
            })
        return sorted(found, key=lambda backup: backup["created_at"], reverse=True)

    def _put_back(self, manifest: dict) -> None:
        for key in manifest["apps"]:
            path = self.targets[key].path
            if key in manifest["rows"]:
                _copy_database(self.root / manifest["id"] / f"{key}.db", path)
                _verify(path, manifest["rows"][key])
                HalcyonStore(str(path))  # An older backup may lack a table added since.
                if at := manifest.get("seals", {}).get(key):
                    Seal(path).write(*map(tuple, at))
                else:
                    Seal(path).clear()
            elif path.exists():
                _erase(path)
                Seal(path).clear()

    def restore(self, backup_id: str) -> dict:
        """Return the backed-up apps to that moment, after backing up what they hold now."""
        manifest = self._load(backup_id)
        try:
            for key, rows in manifest["rows"].items():
                _verify(self.root / backup_id / f"{key}.db", rows)
        except (OSError, sqlite3.Error) as error:
            raise ResetRefused("That backup is damaged, so nothing was changed.", 422) from error
        keys = tuple(manifest["apps"])
        with ExitStack() as held:
            self._hold(held, keys)
            current = {key: contents(self.targets[key].path) for key in keys}
            kept = self._back_up(keys, "before a restore") if any(current.values()) else None
            try:
                self._put_back(manifest)
                for key in keys:
                    if self.targets[key].path.exists():
                        _first_line(self.targets[key].path, "restore", backup_id, kept["id"] if kept else "")
            except (OSError, sqlite3.Error) as error:
                if kept is not None:
                    self._put_back(kept)
                self._reload(keys)
                raise ResetRefused("The restore failed, so your current chats were kept. The backup is still there.",
                                   500) from error
            self._reload(keys)
        return {"restored": list(keys), "backup": kept}

    def delete_backup(self, backup_id: str, word: str) -> None:
        if word != DELETE_WORD:
            raise ResetRefused(f"Type {DELETE_WORD} to confirm. The backup was kept.", 422)
        self._load(backup_id)
        try:
            shutil.rmtree(self.root / backup_id)
        except OSError as error:
            raise ResetRefused("The backup could not be fully deleted.", 500) from error
