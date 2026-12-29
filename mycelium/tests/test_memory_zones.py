"""Comprehensive offline tests for Phase 5.4 Memory Zones & Sūtra Consolidation (P5-04)."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from unittest.mock import Mock

import pytest

from muscaria.engine import MuscariaEngine
from mycelium.api import create_app
from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.memory_zones import AUTO_CONSOLIDATE_EVERY, GLOBAL_SCOPE, MemoryZoneStore
from mycelium.store import HalcyonStore
from mycelium.tests.test_chat_api import StubOllama, post_chat
from spore.engine import SporeEngine


def _get_json(app, path: str, query: str = "") -> tuple[int, dict]:
    async def run():
        msgs = []
        async def recv():
            return {"type": "http.request", "body": b"", "more_body": False}
        async def send(m):
            msgs.append(m)
        await app(
            {
                "type": "http",
                "method": "GET",
                "path": path,
                "query_string": query.encode(),
                "headers": [],
            },
            recv,
            send,
        )
        return msgs[0]["status"], json.loads(msgs[1]["body"])
    return asyncio.run(run())


def test_halcyon_store_backward_compatible_with_pre_5_4_db(tmp_path):
    db_file = tmp_path / "legacy.db"
    with sqlite3.connect(db_file) as conn:
        conn.executescript(
            """
            CREATE TABLE records (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL);
            CREATE TABLE lexicon_hive (word TEXT PRIMARY KEY, category TEXT NOT NULL, learned_at INTEGER NOT NULL);
            CREATE TABLE memories (id TEXT PRIMARY KEY, text TEXT NOT NULL, vector TEXT NOT NULL, recalled_count INTEGER DEFAULT 0);
            INSERT INTO records (key, value, updated_at) VALUES ('legacy_key', '{"ok": true}', 1.0);
            """
        )

    store = HalcyonStore(str(db_file))
    assert store.get_record("legacy_key") == {"ok": True}

    mz = MemoryZoneStore(store)
    entry = mz.remember("chat:legacy", "Prefer concise answers.")
    assert mz.list_entries(["chat:legacy"])[0].id == entry.id


def test_memory_zones_dedup_credential_rejection_and_scope_isolation(tmp_path):
    mz = MemoryZoneStore(tmp_path / "zones.db")

    # Credentials are rejected and never written.
    with pytest.raises(ValueError, match="credential"):
        mz.remember("chat:a", "My token is sk-" + "x" * 24)
    assert mz.list_entries(["chat:a"]) == []

    # Exact & substring dedup updates existing entry instead of duplicating.
    first = mz.remember("chat:a", "Prefers concise Python examples with type hints.")
    second = mz.remember("chat:a", "Prefers concise Python examples with type hints.")
    assert second.id == first.id
    assert len(mz.list_entries(["chat:a"])) == 1

    # Semantic dedup (>= 0.85 cosine) merges near-duplicates when an embedder is online.
    class FakeEmbedder:
        def embed_batch(self, texts):
            return [[1.0, 0.0, 0.0] for _ in texts]

    third = mz.remember("chat:a", "Always use typed Python snippets.", embedder=FakeEmbedder())
    assert third.id == first.id
    assert len(mz.list_entries(["chat:a"])) == 1

    # Strict scope isolation: chat:b cannot see chat:a, but both see user:global.
    assert mz.list_entries(["chat:b"]) == []
    glob = mz.remember(GLOBAL_SCOPE, "Use metric units.", pinned=True)
    assert [e.id for e in mz.list_entries(["chat:b", GLOBAL_SCOPE])] == [glob.id]


def test_core_chat_remember_pin_forget_delete_and_checkin_isolation(tmp_path):
    model = StubOllama("Got it.", "Second reply.", "Other chat reply.")
    db = tmp_path / "chat.db"
    app = create_app(MyceliumEngine(model), database=db)

    # Lazy init: DB does not exist yet on boot.
    assert not db.exists()

    # Turn 1: /remember creates chat-scoped sūtra with zero LLM call.
    s1, r1 = post_chat(app, message="/remember My bike is a teal commuter named Kettle.")
    assert s1 == 200
    assert "Remembered in this chat's memory" in r1["response"]
    assert r1["exchanges_count"] == 0
    assert model.prompts == []
    sid_a = r1["session_id"]

    # Turn 2 in chat A injects the remembered sūtra into the model prompt.
    s2, r2 = post_chat(app, message="What should I ride today?", session_id=sid_a, expected_exchanges=0)
    assert s2 == 200
    assert "Remembered facts (confirmed" in model.prompts[-1]
    assert "teal commuter named Kettle" in model.prompts[-1]

    # Chat B does NOT see chat A's sūtra.
    s3, r3 = post_chat(app, message="What should I ride today?")
    assert s3 == 200
    assert "teal commuter named Kettle" not in model.prompts[-1]
    sid_b = r3["session_id"]

    # Inspect via GET /api/memories and explicitly pin to global memory.
    ms, mdata = _get_json(app, "/api/memories", f"session_id={sid_a}")
    assert ms == 200 and len(mdata["memories"]) == 1
    mem_id = mdata["memories"][0]["id"]

    ps, _ = post_chat(app, "/api/memories/pin", memory_id=mem_id, session_id=sid_a, global_scope=True)
    assert ps == 200

    # Now chat B sees the explicitly pinned global sūtra.
    s4, _ = post_chat(app, message="Any bike note?", session_id=sid_b, expected_exchanges=1)
    assert s4 == 200
    assert "[global] My bike is a teal commuter named Kettle." in model.prompts[-1]

    # Add a chat-A-only sūtra, then delete chat A -> chat-A sūtra purged, global sūtra kept.
    post_chat(app, message="/remember Chat-only note about ferns.", session_id=sid_a, expected_exchanges=1)
    ds, _ = post_chat(app, "/api/chat/delete", session_id=sid_a)
    assert ds == 200
    _, remaining = _get_json(app, "/api/memories", f"session_id={sid_a}")
    assert [m["content"] for m in remaining["memories"]] == ["My bike is a teal commuter named Kettle."]

    # Forget global memory via REST endpoint -> completely gone.
    fs, _ = post_chat(app, "/api/memories/forget", memory_id=mem_id, session_id=sid_b)
    assert fs == 200
    _, after_forget = _get_json(app, "/api/memories", f"session_id={sid_b}")
    assert after_forget["memories"] == []

    # Active /checkin blocks /remember and isolates from memory recall.
    _, opened = post_chat(app, message="/checkin 3", session_id=sid_b, expected_exchanges=2)
    assert opened["checkin"]["active"] is True
    _, blocked_mem = post_chat(app, message="/remember Secret check-in note.", session_id=sid_b, expected_exchanges=2)
    assert "paused during a private check-in" in blocked_mem["response"]


def test_explicit_and_opt_in_auto_consolidation_filters_credentials(tmp_path):
    mz = MemoryZoneStore(tmp_path / "consolidate.db")
    llm = StubOllama(
        '{"sutras": [{"fact": "User prefers dark roast coffee.", "quote": "I love dark roast coffee"}, '
        '{"fact": "API key is sk-abcdefghijklmnopqrstuvwx", "quote": "I love dark roast coffee"}]}'
    )
    engine = MyceliumEngine(llm, memory_zones=mz, auto_consolidate=False)
    session = ChatSession(session_scope="chat:c1")
    session.exchanges = [("I love dark roast coffee.", "Noted.")]

    res = engine.process_input("/consolidate", session)
    assert "Consolidated 1 memory item(s)" in res
    assert "dark roast coffee" in res
    assert "sk-" not in res

    # Opt-in auto-consolidation triggers once exchanges pass AUTO_CONSOLIDATE_EVERY.
    auto_replies = [f"Reply {i}." for i in range(AUTO_CONSOLIDATE_EVERY)]
    auto_replies.append('{"sutras": [{"fact": "Project deadline is Friday.", "quote": "deadline is Friday"}]}')
    auto_llm = StubOllama(*auto_replies)
    auto_engine = MyceliumEngine(auto_llm, memory_zones=mz, auto_consolidate=True)
    auto_session = ChatSession(session_scope="chat:auto")
    for i in range(AUTO_CONSOLIDATE_EVERY):
        auto_engine.process_input(f"Update number {i}: the deadline is Friday.", auto_session)
    assert any("Project deadline is Friday." in e.content for e in mz.list_entries(["chat:auto"]))


def test_muscaria_and_spore_memory_zones_and_reset_purge(tmp_path):
    m_engine = MuscariaEngine(db_path=str(tmp_path / "muscaria.db"))
    m_engine.llm = Mock()
    m_engine.llm.generate.return_value = "Lanterns sway over wet cobbles."

    assert "Remembered" in m_engine.process_input("/remember Setting is a flooded clocktower city.")
    assert "flooded clocktower city" in m_engine.process_input("/memories")
    m_engine.process_input("Describe the bridge.")
    assert "flooded clocktower city" in m_engine.llm.generate.call_args.args[0]

    # Reset purges muscaria scope cleanly.
    m_engine.reset_session()
    assert "No saved memories" in m_engine.process_input("/memories")

    s_engine = SporeEngine(db_path=str(tmp_path / "spore.db"))
    s_engine.llm = Mock()
    s_engine.llm.generate.return_value = "def ok() -> bool:\n    return True"
    assert "Remembered" in s_engine.process_input("/remember Target Python 3.12 strict typing.")
    s_engine.process_input("Write ok().")
    assert "Target Python 3.12 strict typing." in s_engine.llm.generate.call_args.args[0]
    s_engine.reset_session()
    assert "No saved memories" in s_engine.process_input("/memories")
