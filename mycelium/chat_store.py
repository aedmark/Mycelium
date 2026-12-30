import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

from .adventure_snapshot import AdventureSnapshot
from .core_engine import ChatSession
from .physics import EnergyState, PhysicsPacket, SpatialState


class ChatStore:
    """Persistent Core Chat state, keyed by the session's opaque ID."""

    def __init__(self, path: Path):
        self.path = path

    def connect(self) -> sqlite3.Connection:
        try:
            descriptor = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        except OSError as error:
            raise sqlite3.OperationalError("Could not open chat storage.") from error
        else:
            os.close(descriptor)
        connection = sqlite3.connect(self.path)
        try:
            connection.execute("PRAGMA secure_delete = ON")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    revision INTEGER NOT NULL DEFAULT 0
                )
            """)
        except sqlite3.Error:
            connection.close()
            raise
        return connection

    @staticmethod
    def encode(session: ChatSession) -> str:
        state = {
            "physics": session.physics.to_dict(),
            "exchanges": session.exchanges,
        }
        if session.adventure_snapshot is not None:
            state["adventure_snapshot"] = session.adventure_snapshot.model_dump(mode="json")
        if session.cards:
            state["cards"] = session.cards
        return json.dumps(state, ensure_ascii=False)

    def create(self, session_id: UUID, session: ChatSession) -> None:
        with closing(self.connect()) as connection, connection:
            connection.execute(
                "INSERT INTO chat_sessions (id, state) VALUES (?, ?)",
                (str(session_id), self.encode(session)),
            )

    def load(self, session_id: UUID) -> tuple[ChatSession, int] | None:
        with closing(self.connect()) as connection:
            row = connection.execute(
                "SELECT state, revision FROM chat_sessions WHERE id = ?", (str(session_id),)
            ).fetchone()
        if row is None:
            return None

        data = json.loads(row[0])
        physics = data["physics"]
        snapshot = data.get("adventure_snapshot")
        return ChatSession(
            physics=PhysicsPacket(EnergyState(**physics["energy"]), SpatialState(**physics["space"])),
            exchanges=[tuple(exchange) for exchange in data["exchanges"]],
            adventure_snapshot=AdventureSnapshot.model_validate(snapshot) if snapshot else None,
            cards={int(turn): [(card, at) for card, at in sent] for turn, sent in data.get("cards", {}).items()},
        ), row[1]

    def save(self, session_id: UUID, session: ChatSession, revision: int) -> bool:
        with closing(self.connect()) as connection, connection:
            result = connection.execute(
                "UPDATE chat_sessions SET state = ?, revision = revision + 1 WHERE id = ? AND revision = ?",
                (self.encode(session), str(session_id), revision),
            )
            return result.rowcount == 1

    def titles(self, session_ids: list[UUID]) -> list[dict[str, str]]:
        results = []
        with closing(self.connect()) as connection:
            for session_id in session_ids:
                row = connection.execute(
                    "SELECT json_extract(state, '$.exchanges[0][0]') FROM chat_sessions WHERE id = ?",
                    (str(session_id),),
                ).fetchone()
                if row is not None:
                    title = " ".join(row[0].split()) if row[0] else "Untitled chat"
                    results.append({"session_id": str(session_id), "title": title[:72]})
        return results

    def delete(self, session_id: UUID, revision: int) -> bool:
        with closing(self.connect()) as connection, connection:
            result = connection.execute(
                "DELETE FROM chat_sessions WHERE id = ? AND revision = ?", (str(session_id), revision)
            )
            return result.rowcount == 1
