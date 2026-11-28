"""Phase 5.4: 3-tier Memory Zones & Sūtra Consolidation (P5-04).

Lifecycle:
- Zone 1 (Working): last 6 exchanges (owned by the engine's history window).
- Zone 2 (Episodic): older turns in the same transcript (recalled via mycelium/recall.py).
- Zone 3 (Sūtra): distilled one-sentence durable facts persisted in Halcyon's `memory_zones`
  table, strictly scoped to `chat:<session_id>` (or app scope) by default, with explicit opt-in
  promotion to `user:global` via `/remember --global` or the Pin action.

Privacy & safety invariants:
- Never writes credentials (`has_credential` rejects; `scrub_all` defends).
- Never persists `/checkin` turns unless explicitly kept first.
- Lazy SQLite open for path-backed stores so empty/rejected chats never create a DB file.
- Deleting a chat or resetting a session purges its scope atomically with `secure_delete = ON`.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Sequence
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .chat_intake import has_credential, scrub_all
from .composer import clean_invisible_and_homoglyphs
from .store import HalcyonStore
from .vector_index import OllamaEmbedder, semantic_rank_texts

GLOBAL_SCOPE = "user:global"
MAX_SUTRA_CHARS = 200
MAX_PROMPT_SUTRAS = 8
MAX_BATCH_SUTRAS = 3
AUTO_CONSOLIDATE_ENV = "MYCELIUM_AUTO_CONSOLIDATE"
AUTO_CONSOLIDATE_EVERY = 12
DEDUP_COSINE_THRESHOLD = 0.85

_REMEMBER_CMD = re.compile(r"^/remember(?:\s+(.*))?$", re.I | re.S)
_MEMORIES_CMD = re.compile(r"^/memories(?:\s+.*)?$", re.I)
_FORGET_CMD = re.compile(r"^/forget(?:\s+(.*))?$", re.I)
_CONSOLIDATE_CMD = re.compile(r"^/consolidate(?:\s+.*)?$", re.I)
_WORD_RE = re.compile(r"[a-z0-9]{3,}")


class SutraBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sutras: list[str] = Field(default_factory=list, max_length=MAX_BATCH_SUTRAS)


CONSOLIDATION_SCHEMA = SutraBatch.model_json_schema()


@dataclass(frozen=True)
class MemoryEntry:
    id: str
    scope: str
    zone: str
    content: str
    source_turn: int | None = None
    pinned: bool = False
    salience: float = 1.0
    created_at: float = 0.0
    last_recalled_at: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MemoryCommandResult:
    handled: bool
    reply: str = ""
    changed: bool = False
    entries: list[MemoryEntry] = field(default_factory=list)


def _normalize_text(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _stem_overlap(query: str, candidate: str) -> float:
    q_stems = {w[:4] for w in _WORD_RE.findall(query.casefold())}
    if not q_stems:
        return 0.0
    c_stems = {w[:4] for w in _WORD_RE.findall(candidate.casefold())}
    if not c_stems:
        return 0.0
    return len(q_stems & c_stems) / len(q_stems)


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def format_sutras(entries: Sequence[MemoryEntry]) -> str:
    """Format recalled sūtras into a compact, plain-language prompt block."""
    if not entries:
        return ""
    lines = ["Remembered facts (confirmed — use when relevant, do not repeat unprompted):"]
    for entry in entries:
        if entry.scope == GLOBAL_SCOPE:
            tag = "global"
        elif entry.source_turn is not None:
            tag = f"turn {entry.source_turn}"
        else:
            tag = "pinned" if entry.pinned else "note"
        lines.append(f"- [{tag}] {entry.content}")
    return "\n".join(lines)


class MemoryZoneStore:
    """Scoped 3-tier memory store backed lazily by HalcyonStore."""

    def __init__(self, store_or_path: HalcyonStore | Path | str):
        if isinstance(store_or_path, HalcyonStore):
            self._store: HalcyonStore | None = store_or_path
            self._path: Path | None = store_or_path.path
        else:
            self._store = None
            self._path = Path(store_or_path)

    def _has_backing(self) -> bool:
        if self._store is not None:
            return True
        return self._path is not None and (str(self._path) == ":memory:" or self._path.exists())

    def _get_store(self) -> HalcyonStore:
        if self._store is None:
            assert self._path is not None
            self._store = HalcyonStore(str(self._path))
        return self._store

    def list_entries(
        self,
        scopes: Sequence[str],
        *,
        zone: str | None = "sutra",
        limit: int = 50,
    ) -> list[MemoryEntry]:
        if not self._has_backing():
            return []
        rows = self._get_store().list_memory_zones(scopes, zone=zone, limit=limit)
        return [MemoryEntry(**row) for row in rows]

    def remember(
        self,
        scope: str,
        content: str,
        *,
        zone: str = "sutra",
        source_turn: int | None = None,
        pinned: bool = False,
        embedder: OllamaEmbedder | None = None,
    ) -> MemoryEntry:
        """Screen, deduplicate, and store a single sūtra in ``scope``."""
        cleaned = " ".join(clean_invisible_and_homoglyphs(content).split()).strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty.")
        if has_credential(cleaned):
            raise ValueError("Memory appears to contain a credential and was not saved.")
        cleaned = str(scrub_all(cleaned))[:MAX_SUTRA_CHARS].strip()
        if not cleaned or "[withheld:" in cleaned:
            raise ValueError("Memory appears to contain a credential and was not saved.")

        existing = self.list_entries([scope], zone=zone, limit=100)
        norm_new = _normalize_text(cleaned)

        # 1. Exact/substring 0ms deduplication.
        for item in existing:
            norm_old = _normalize_text(item.content)
            if norm_new == norm_old or (len(norm_new) >= 16 and (norm_new in norm_old or norm_old in norm_new)):
                store = self._get_store()
                merged_content = cleaned if len(cleaned) >= len(item.content) else item.content
                store.put_memory_zone(
                    item.id,
                    scope,
                    zone,
                    merged_content,
                    source_turn=source_turn if source_turn is not None else item.source_turn,
                    pinned=pinned or item.pinned,
                    salience=min(5.0, item.salience + 0.25),
                    created_at=item.created_at,
                )
                return MemoryEntry(
                    id=item.id,
                    scope=scope,
                    zone=zone,
                    content=merged_content,
                    source_turn=source_turn if source_turn is not None else item.source_turn,
                    pinned=pinned or item.pinned,
                    salience=min(5.0, item.salience + 0.25),
                    created_at=item.created_at,
                    last_recalled_at=item.last_recalled_at,
                )

        # 2. Optional semantic deduplication when local embeddings are online.
        if existing and embedder is not None and hasattr(embedder, "embed_batch"):
            vecs = embedder.embed_batch([cleaned, *[item.content for item in existing]])
            if vecs and len(vecs) == len(existing) + 1:
                new_vec = vecs[0]
                for item, old_vec in zip(existing, vecs[1:]):
                    if _cosine(new_vec, old_vec) >= DEDUP_COSINE_THRESHOLD:
                        store = self._get_store()
                        store.put_memory_zone(
                            item.id,
                            scope,
                            zone,
                            cleaned,
                            source_turn=source_turn if source_turn is not None else item.source_turn,
                            pinned=pinned or item.pinned,
                            salience=min(5.0, item.salience + 0.25),
                            created_at=item.created_at,
                        )
                        return MemoryEntry(
                            id=item.id,
                            scope=scope,
                            zone=zone,
                            content=cleaned,
                            source_turn=source_turn if source_turn is not None else item.source_turn,
                            pinned=pinned or item.pinned,
                            salience=min(5.0, item.salience + 0.25),
                            created_at=item.created_at,
                            last_recalled_at=item.last_recalled_at,
                        )

        memory_id = str(uuid4())
        now = time.time()
        self._get_store().put_memory_zone(
            memory_id,
            scope,
            zone,
            cleaned,
            source_turn=source_turn,
            pinned=pinned,
            salience=1.5 if pinned else 1.0,
            created_at=now,
        )
        return MemoryEntry(
            id=memory_id,
            scope=scope,
            zone=zone,
            content=cleaned,
            source_turn=source_turn,
            pinned=pinned,
            salience=1.5 if pinned else 1.0,
            created_at=now,
        )

    def recall(
        self,
        scopes: Sequence[str],
        query: str,
        *,
        limit: int = MAX_PROMPT_SUTRAS,
        embedder: OllamaEmbedder | None = None,
    ) -> list[MemoryEntry]:
        """Return up to ``limit`` top sūtras ranked by pinned status, overlap, semantics, and salience."""
        candidates = self.list_entries(scopes, zone="sutra", limit=64)
        if not candidates:
            return []

        sem_scores: dict[str, float] = {}
        if query.strip() and embedder is not None and len(candidates) > limit:
            sem_scores = semantic_rank_texts(
                query,
                [(c.id, c.content) for c in candidates],
                embedder=embedder,
                k=len(candidates),
                min_score=0.25,
            )

        scored: list[tuple[float, int, MemoryEntry]] = []
        for idx, entry in enumerate(candidates):
            score = (
                (2.0 if entry.pinned else 0.0)
                + (_stem_overlap(query, entry.content) * 2.5)
                + (max(0.0, sem_scores.get(entry.id, 0.0)) * 2.0)
                + min(1.5, entry.salience * 0.25)
            )
            scored.append((score, -idx, entry))

        scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
        chosen = [row[2] for row in scored[: max(1, limit)]]
        self._get_store().touch_memory_zones([e.id for e in chosen])
        return chosen

    def pin_global(
        self,
        memory_id: str,
        *,
        allowed_scopes: Sequence[str],
        to_global: bool = True,
        fallback_scope: str | None = None,
    ) -> bool:
        if not self._has_backing():
            return False
        target_scope = GLOBAL_SCOPE if to_global else fallback_scope
        return self._get_store().pin_memory_zone(
            memory_id,
            pinned=True,
            new_scope=target_scope,
            allowed_scopes=allowed_scopes,
        )

    def forget(self, id_or_prefix: str, *, allowed_scopes: Sequence[str]) -> bool:
        if not self._has_backing():
            return False
        prefix = id_or_prefix.strip().casefold()
        if not prefix:
            return False
        entries = self.list_entries(allowed_scopes, zone=None, limit=200)
        matches = [e for e in entries if e.id.casefold().startswith(prefix)]
        if len(matches) != 1:
            return False
        return self._get_store().delete_memory_zone(matches[0].id, allowed_scopes=allowed_scopes)

    def purge_scope(self, scope: str) -> int:
        if not self._has_backing():
            return 0
        return self._get_store().delete_memory_scope(scope)

    def consolidate_exchanges(
        self,
        scope: str,
        exchanges: Sequence[tuple[str, str]],
        llm: Any,
        *,
        since_turn: int = 0,
        end_turn: int | None = None,
        embedder: OllamaEmbedder | None = None,
    ) -> list[MemoryEntry]:
        """Distill a slice of exchanges into up to 3 concise one-sentence sūtras."""
        stop = len(exchanges) if end_turn is None else min(len(exchanges), end_turn)
        start = max(0, since_turn)
        if stop <= start or llm is None:
            return []

        slice_items = [
            {"turn": idx + 1, "user": user[:400], "assistant": reply[:400]}
            for idx, (user, reply) in enumerate(exchanges[start:stop], start=start)
        ]
        prompt = (
            "Distill at most 3 durable, concrete facts, decisions, or preferences from these exchanges. "
            "Each item must be one plain sentence under 180 characters. Never include passwords, tokens, "
            "keys, or speculative inferences. Return JSON matching the schema.\n\n"
            f"Exchanges:\n{json.dumps(slice_items, ensure_ascii=False)}\n"
        )
        try:
            raw = llm.generate(prompt, temperature=0.0, response_schema=CONSOLIDATION_SCHEMA)
        except TypeError:
            try:
                raw = llm.generate(prompt)
            except Exception:
                return []
        except Exception:
            return []
        if not raw:
            return []

        try:
            batch = SutraBatch.model_validate_json(raw)
        except ValidationError:
            # Tolerate JSON wrapped in prose or fences if a model ignores strict schema mode.
            match = re.search(r"\{.*\}", str(raw), re.S)
            if not match:
                return []
            try:
                batch = SutraBatch.model_validate_json(match.group(0))
            except ValidationError:
                return []

        saved: list[MemoryEntry] = []
        for sutra in batch.sutras[:MAX_BATCH_SUTRAS]:
            try:
                entry = self.remember(
                    scope,
                    sutra,
                    zone="sutra",
                    source_turn=stop,
                    pinned=False,
                    embedder=embedder,
                )
                saved.append(entry)
            except ValueError:
                continue
        return saved

    def handle_command(
        self,
        text: str,
        *,
        chat_scope: str,
        exchanges: Sequence[tuple[str, str]],
        llm: Any,
        embedder: OllamaEmbedder | None = None,
        checkin_active: bool = False,
    ) -> MemoryCommandResult:
        """Handle `/remember`, `/memories`, `/forget`, and `/consolidate` commands."""
        stripped = text.strip()
        allowed_scopes = [chat_scope, GLOBAL_SCOPE]

        if m := _REMEMBER_CMD.match(stripped):
            if checkin_active:
                return MemoryCommandResult(
                    handled=True,
                    reply="Memory commands are paused during a private check-in. Close it first with /checkin end.",
                )
            arg = (m.group(1) or "").strip()
            if not arg:
                return MemoryCommandResult(
                    handled=True,
                    reply="Usage: /remember <fact> or /remember --global <fact>",
                )
            target_scope = chat_scope
            if arg.lower().startswith("--global "):
                target_scope = GLOBAL_SCOPE
                arg = arg[len("--global "):].strip()
            elif arg.lower().startswith("-g "):
                target_scope = GLOBAL_SCOPE
                arg = arg[len("-g "):].strip()
            try:
                entry = self.remember(
                    target_scope,
                    arg,
                    zone="sutra",
                    source_turn=len(exchanges) or None,
                    pinned=True,
                    embedder=embedder,
                )
            except ValueError as exc:
                return MemoryCommandResult(handled=True, reply=f"[Memory] {exc}")
            label = "global memory" if target_scope == GLOBAL_SCOPE else "this chat's memory"
            return MemoryCommandResult(
                handled=True,
                changed=True,
                entries=[entry],
                reply=f"Remembered in {label} ({entry.id[:8]}): {entry.content}",
            )

        if _MEMORIES_CMD.match(stripped):
            if checkin_active:
                return MemoryCommandResult(
                    handled=True,
                    reply="Memory inspection is paused during a private check-in.",
                )
            entries = self.list_entries(allowed_scopes, zone="sutra", limit=30)
            if not entries:
                return MemoryCommandResult(
                    handled=True,
                    reply="No saved memories yet. Use /remember <fact> or /consolidate to add one.",
                )
            lines = ["Saved memories:"]
            for e in entries:
                tag = "global" if e.scope == GLOBAL_SCOPE else ("pinned" if e.pinned else f"turn {e.source_turn or '?'}")
                lines.append(f"- [{e.id[:8]}] ({tag}) {e.content}")
            return MemoryCommandResult(handled=True, entries=entries, reply="\n".join(lines))

        if m := _FORGET_CMD.match(stripped):
            if checkin_active:
                return MemoryCommandResult(
                    handled=True,
                    reply="Memory commands are paused during a private check-in.",
                )
            arg = (m.group(1) or "").strip()
            if not arg:
                return MemoryCommandResult(
                    handled=True,
                    reply="Usage: /forget <id-prefix> or /forget all",
                )
            if arg.casefold() == "all":
                removed = self.purge_scope(chat_scope)
                return MemoryCommandResult(
                    handled=True,
                    changed=removed > 0,
                    reply=f"Cleared {removed} memory item(s) from this chat. Global memories stay intact unless forgotten by ID.",
                )
            if self.forget(arg, allowed_scopes=allowed_scopes):
                return MemoryCommandResult(handled=True, changed=True, reply=f"Forgot memory {arg}.")
            return MemoryCommandResult(
                handled=True,
                reply=f"Could not find a unique memory matching '{arg}'. Run /memories to list IDs.",
            )

        if _CONSOLIDATE_CMD.match(stripped):
            if checkin_active:
                return MemoryCommandResult(
                    handled=True,
                    reply="Consolidation is disabled during a private check-in. Use /checkin keep after closing if you want to save it.",
                )
            if not exchanges:
                return MemoryCommandResult(
                    handled=True,
                    reply="Nothing to consolidate yet—have a few exchanges first.",
                )
            saved = self.consolidate_exchanges(
                chat_scope,
                exchanges,
                llm,
                since_turn=0,
                embedder=embedder,
            )
            if not saved:
                return MemoryCommandResult(
                    handled=True,
                    reply="No new durable memories were distilled from this conversation.",
                )
            lines = [f"Consolidated {len(saved)} memory item(s) into this chat:"]
            for e in saved:
                lines.append(f"- [{e.id[:8]}] {e.content}")
            return MemoryCommandResult(handled=True, changed=True, entries=saved, reply="\n".join(lines))

        return MemoryCommandResult(handled=False)


def auto_consolidate_enabled(explicit: bool | None = None) -> bool:
    if explicit is not None:
        return bool(explicit)
    return os.environ.get(AUTO_CONSOLIDATE_ENV) == "1"
