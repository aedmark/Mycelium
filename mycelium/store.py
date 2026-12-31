import sqlite3
import json
import os
import time
from pathlib import Path
from typing import Dict, Any, List, Optional, Sequence

# The paper trail's records (paper_trail.py). Entries are only ever added, so the everyday ways to write and to remove
# a record refuse these keys: no app can reach them by mistake.
LOG_KEY = "log:"
LOG_WORDS_KEY = "log_words:"


class HalcyonStore:
    """
    The persistent memory layer. Stores lexicon hive data,
    general state records, semantic memory vectors, and Phase 5.4 memory zones.
    """
    def __init__(self, db_path: str):
        self.path = Path(db_path)
        self._memory_conn: Optional[sqlite3.Connection] = None
        if str(db_path) == ":memory:":
            self._memory_conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
            self._memory_conn.row_factory = sqlite3.Row
            self._memory_conn.execute("PRAGMA secure_delete = ON")
        self._init_db()

    def connect(self) -> sqlite3.Connection:
        if self._memory_conn is not None:
            return self._memory_conn
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        # Ensure deleted sūtras and records overwrite freed SQLite pages (INV-004).
        db.execute("PRAGMA secure_delete = ON")
        return db

    def _init_db(self):
        schema = """
        CREATE TABLE IF NOT EXISTS records (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS lexicon_hive (
            word TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            learned_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY,
            text TEXT NOT NULL,
            vector TEXT NOT NULL,
            recalled_count INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS memory_zones (
            id TEXT PRIMARY KEY,
            scope TEXT NOT NULL,
            zone TEXT NOT NULL,
            content TEXT NOT NULL,
            source_turn INTEGER,
            pinned INTEGER NOT NULL DEFAULT 0,
            salience REAL NOT NULL DEFAULT 1.0,
            created_at REAL NOT NULL,
            last_recalled_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_memory_zones_scope_zone
            ON memory_zones(scope, zone, pinned DESC, salience DESC);
        """
        if self._memory_conn is None:
            try:
                # Private from the first byte: whichever store opens a new database, only its owner can read it.
                os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            except OSError:
                pass  # It is there already, or SQLite will say what is wrong.
        with self.connect() as db:
            db.executescript(schema)

    def put_record(self, key: str, value: Any) -> None:
        if key.startswith((LOG_KEY, LOG_WORDS_KEY)):
            raise ValueError("The log is written only by the paper trail.")
        val_str = json.dumps(value) if not isinstance(value, str) else value
        with self.connect() as db:
            db.execute(
                "INSERT INTO records (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, val_str, time.time())
            )

    def get_record(self, key: str) -> Optional[Any]:
        with self.connect() as db:
            row = db.execute("SELECT value FROM records WHERE key = ?", (key,)).fetchone()
            if row:
                try:
                    return json.loads(row["value"])
                except json.JSONDecodeError:
                    return row["value"]
        return None

    def record_saved_at(self, key: str) -> Optional[float]:
        """When a record was last written, or None if there is none."""
        with self.connect() as db:
            row = db.execute("SELECT updated_at FROM records WHERE key = ?", (key,)).fetchone()
        return float(row["updated_at"]) if row else None

    def delete_records(self, prefix: str) -> None:
        """Remove every record whose key starts with ``prefix``."""
        if not prefix:
            raise ValueError("A prefix is required, so a slip cannot clear every record.")
        if any(prefix.startswith(kept) or kept.startswith(prefix) for kept in (LOG_KEY, LOG_WORDS_KEY)):
            raise ValueError("The log only grows.")
        with self.connect() as conn:
            conn.execute("DELETE FROM records WHERE substr(key, 1, ?) = ?", (len(prefix), prefix))

    def learn_word(self, word: str, category: str) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO lexicon_hive (word, category, learned_at) VALUES (?, ?, ?) "
                "ON CONFLICT(word) DO UPDATE SET category=excluded.category",
                (word, category, int(time.time()))
            )

    def get_learned_vocabulary(self) -> Dict[str, List[str]]:
        vocab = {}
        with self.connect() as db:
            rows = db.execute("SELECT word, category FROM lexicon_hive")
            for r in rows:
                cat = r["category"]
                if cat not in vocab:
                    vocab[cat] = []
                vocab[cat].append(r["word"])
        return vocab

    def save_memory(self, mem_id: str, text: str, vector: List[float]) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO memories (id, text, vector) VALUES (?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET text=excluded.text, vector=excluded.vector",
                (mem_id, text, json.dumps(vector))
            )

    def get_memories(self) -> List[Dict[str, Any]]:
        mems = []
        with self.connect() as db:
            rows = db.execute("SELECT id, text, vector, recalled_count FROM memories")
            for r in rows:
                mems.append({
                    "id": r["id"],
                    "text": r["text"],
                    "vector": json.loads(r["vector"]),
                    "recalled_count": r["recalled_count"]
                })
        return mems

    # --- Phase 5.4: Backward-compatible Memory Zones & Sūtra Consolidation ---

    def put_memory_zone(
        self,
        memory_id: str,
        scope: str,
        zone: str,
        content: str,
        *,
        source_turn: Optional[int] = None,
        pinned: bool = False,
        salience: float = 1.0,
        created_at: Optional[float] = None,
    ) -> None:
        now = time.time() if created_at is None else float(created_at)
        with self.connect() as db:
            db.execute(
                "INSERT INTO memory_zones "
                "(id, scope, zone, content, source_turn, pinned, salience, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "scope=excluded.scope, zone=excluded.zone, content=excluded.content, "
                "source_turn=excluded.source_turn, pinned=excluded.pinned, salience=excluded.salience, "
                "created_at=excluded.created_at",
                (memory_id, scope, zone, content, source_turn, int(bool(pinned)), float(salience), now),
            )

    def list_memory_zones(
        self,
        scopes: Sequence[str],
        *,
        zone: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        clean_scopes = [s for s in scopes if s]
        if not clean_scopes:
            return []
        placeholders = ",".join("?" for _ in clean_scopes)
        params: List[Any] = list(clean_scopes)
        sql = (
            "SELECT id, scope, zone, content, source_turn, pinned, salience, created_at, last_recalled_at "
            f"FROM memory_zones WHERE scope IN ({placeholders})"
        )
        if zone:
            sql += " AND zone = ?"
            params.append(zone)
        sql += " ORDER BY pinned DESC, salience DESC, created_at DESC LIMIT ?"
        params.append(max(1, int(limit)))
        with self.connect() as db:
            rows = db.execute(sql, params).fetchall()
        return [
            {
                "id": r["id"],
                "scope": r["scope"],
                "zone": r["zone"],
                "content": r["content"],
                "source_turn": r["source_turn"],
                "pinned": bool(r["pinned"]),
                "salience": float(r["salience"]),
                "created_at": float(r["created_at"]),
                "last_recalled_at": float(r["last_recalled_at"]) if r["last_recalled_at"] is not None else None,
            }
            for r in rows
        ]

    def touch_memory_zones(self, memory_ids: Sequence[str]) -> None:
        ids = [mid for mid in memory_ids if mid]
        if not ids:
            return
        placeholders = ",".join("?" for _ in ids)
        now = time.time()
        with self.connect() as db:
            db.execute(
                f"UPDATE memory_zones SET last_recalled_at = ?, salience = MIN(5.0, salience + 0.1) "
                f"WHERE id IN ({placeholders})",
                [now, *ids],
            )

    def pin_memory_zone(
        self,
        memory_id: str,
        *,
        pinned: bool = True,
        new_scope: Optional[str] = None,
        allowed_scopes: Optional[Sequence[str]] = None,
    ) -> bool:
        params: List[Any] = [int(bool(pinned))]
        sets = ["pinned = ?"]
        if new_scope is not None:
            sets.append("scope = ?")
            params.append(new_scope)
        where = "id = ?"
        params.append(memory_id)
        if allowed_scopes:
            placeholders = ",".join("?" for _ in allowed_scopes)
            where += f" AND scope IN ({placeholders})"
            params.extend(allowed_scopes)
        with self.connect() as db:
            res = db.execute(f"UPDATE memory_zones SET {', '.join(sets)} WHERE {where}", params)
            return res.rowcount > 0

    def delete_memory_zone(
        self,
        memory_id: str,
        *,
        allowed_scopes: Optional[Sequence[str]] = None,
    ) -> bool:
        params: List[Any] = [memory_id]
        where = "id = ?"
        if allowed_scopes:
            placeholders = ",".join("?" for _ in allowed_scopes)
            where += f" AND scope IN ({placeholders})"
            params.extend(allowed_scopes)
        with self.connect() as db:
            res = db.execute(f"DELETE FROM memory_zones WHERE {where}", params)
            return res.rowcount > 0

    def memory_turns(self, scope: str) -> Dict[str, int]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, source_turn FROM memory_zones WHERE scope = ? AND source_turn IS NOT NULL", (scope,)
            ).fetchall()
        return {row["id"]: row["source_turn"] for row in rows}

    def set_memory_turns(self, turns: Dict[str, Optional[int]]) -> None:
        with self.connect() as db:
            db.executemany("UPDATE memory_zones SET source_turn = ? WHERE id = ?",
                           [(turn, memory_id) for memory_id, turn in turns.items()])

    def delete_memory_scope(self, scope: str) -> int:
        with self.connect() as db:
            res = db.execute("DELETE FROM memory_zones WHERE scope = ?", (scope,))
            return res.rowcount
