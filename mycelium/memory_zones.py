"""Phase 5.4: 3-tier Memory Zones & Sūtra Consolidation (P5-04).

Lifecycle:
- Zone 1 (Working): last 6 exchanges (owned by the engine's history window).
- Zone 2 (Episodic): older turns in the same transcript (recalled via mycelium/recall.py).
- Zone 3 (Sūtra): distilled one-sentence durable facts persisted in Halcyon's `memory_zones`
  table, strictly scoped to `chat:<session_id>` (or app scope) by default, with explicit opt-in
  promotion to `user:global` via `/remember --global` or the Pin action.

Provenance (P12-01, D-025):
- ``pinned`` marks what the person said themselves (``/remember``, or the Pin button). Everything else is a
  model's note from the chat, and is labelled as one in the prompt.
- Nothing is overwritten for looking alike. Embeddings score a fact and its opposite as closer than most
  rewordings, so likeness can point at a possible correction but cannot act on it.
- A note must quote the person's own words, and is dated to the turn that quote came from.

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
from typing import Any, Collection, Sequence
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .chat_intake import has_credential, scrub_all
from .composer import clean_text
from .paper_trail import PERSON, PaperTrail, Step
from .sprinkler import FactTags, parse_cues, tag_fact
from .store import HalcyonStore
from .vector_index import OllamaEmbedder, semantic_rank_texts

GLOBAL_SCOPE = "user:global"
MAX_SUTRA_CHARS = 200
MAX_PROMPT_SUTRAS = 8
MAX_BATCH_SUTRAS = 3
AUTO_CONSOLIDATE_ENV = "MYCELIUM_AUTO_CONSOLIDATE"
AUTO_CONSOLIDATE_EVERY = 12
DEDUP_COSINE_THRESHOLD = 0.85
# Corrections scored 0.72 to 0.96 on nomic-embed-text and separate facts 0.67 to 0.83. A miss hides a possible
# correction and a false alarm costs one line of text, so the notice sits at the low end.
NEAR_COSINE_THRESHOLD = 0.70
NEAR_STEM_OVERLAP = 0.6
MIN_QUOTE_CHARS = 8
# P12-05: what the sprinkler knows about a fact sits in Halcyon's general records, keyed by the fact, so the schema stays put.
TAGS_KEY = "fact_tags:"

_REMEMBER_CMD = re.compile(r"^/remember(?:\s+(.*))?$", re.I | re.S)
_MEMORIES_CMD = re.compile(r"^/memories(?:\s+.*)?$", re.I)
_FORGET_CMD = re.compile(r"^/forget(?:\s+(.*))?$", re.I)
_CUE_CMD = re.compile(r"^/cue(?:\s+(\S+)(?:\s+(.*))?)?$", re.I | re.S)
_CONSOLIDATE_CMD = re.compile(r"^/consolidate(?:\s+.*)?$", re.I)
_WORD_RE = re.compile(r"[a-z0-9]{3,}")


class SutraNote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fact: str
    quote: str


class SutraBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sutras: list[SutraNote] = Field(default_factory=list, max_length=MAX_BATCH_SUTRAS)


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


def _fact_key(text: str) -> str:
    """Same fact, same words: only case, spacing and the closing stop are ignored.

    Dropping other marks made "C++" equal "C#", -5 equal 5, and every non-Latin fact equal every other.
    """
    return " ".join(text.casefold().split()).rstrip(" .!")


def same_fact(one: str, other: str) -> bool:
    return _fact_key(one) == _fact_key(other)


def _quote_key(text: str) -> str:
    straight = text.translate(str.maketrans("\u2018\u2019\u201c\u201d", "''\"\""))
    return " ".join(straight.casefold().split())


def _quoted_turn(quote: str, turns: Sequence[tuple[int, str]]) -> int | None:
    """The newest turn in which the person said ``quote``, or None when they never did."""
    needle = _quote_key(quote).strip(" \"'.,!?\u2026")
    for turn, user in reversed(turns):
        said = _quote_key(user)
        if needle and needle in said and (len(needle) >= MIN_QUOTE_CHARS or needle == said.strip(" \"'.,!?\u2026")):
            return turn
    return None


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


# P12-04: an open request ("plan my afternoon") gave the model so much to choose from that it planned past a saved limit.
# Off by default: in its study, models named the limit more often without keeping to it.
LIMITS_LINE = (
    "If one says what they cannot do, eat or be near, every suggestion you make them must fit it, "
    "even when they do not bring it up."
)


def format_sutras(entries: Sequence[MemoryEntry], *, limits: bool = False) -> str:
    """Format recalled sūtras into a compact prompt block that keeps the person's facts and a model's notes apart.

    ``limits`` adds the line that holds suggestions to what the person can do. Only Core Chat asks for it: in
    Muscaria it could bind the characters of a story to the diet of its author.
    """
    # Oldest first, so that "the lower one" is the correction.
    ordered = sorted(entries, key=lambda entry: entry.created_at)
    saved = [entry for entry in ordered if entry.pinned]
    # A note can be rewritten long after the turn it came from, so notes run in the order things were said.
    notes = sorted((entry for entry in ordered if not entry.pinned), key=lambda entry: entry.source_turn or 0)
    blocks = []
    if saved:
        head = "Remembered facts (confirmed by the person; use when relevant, do not repeat unprompted):"
        if len(saved) > 1:
            head += "\nIf two disagree, go by the lower one: it is newer."
        if limits:
            head += f"\n{LIMITS_LINE}"
        blocks.append("\n".join([head, *(
            f"- [{'global' if entry.scope == GLOBAL_SCOPE else 'saved'}] {entry.content}" for entry in saved
        )]))
    if notes:
        head = (
            "Notes a model took from earlier chat (they may be wrong or out of date; "
            "what the person confirmed, or says now, comes first):"
        )
        blocks.append("\n".join([head, *(
            f"- [{f'turn {entry.source_turn}' if entry.source_turn is not None else 'note'}] {entry.content}"
            for entry in notes
        )]))
    return "\n\n".join(blocks)


class NotesUnread(ValueError):
    """The model gave no notes that could be read, which is not the same as finding nothing worth noting."""


def _read_notes(llm: Any, prompt: str) -> SutraBatch:
    try:
        raw = llm.generate(prompt, temperature=0.0, response_schema=CONSOLIDATION_SCHEMA)
    except TypeError:
        try:
            raw = llm.generate(prompt)
        except Exception as error:
            raise NotesUnread("The model did not answer.") from error
    except Exception as error:
        raise NotesUnread("The model did not answer.") from error
    if not raw:
        raise NotesUnread("The model did not answer.")
    try:
        return SutraBatch.model_validate_json(raw)
    except ValidationError:
        # Tolerate JSON wrapped in prose or fences if a model ignores strict schema mode.
        match = re.search(r"\{.*\}", str(raw), re.S)
        try:
            return SutraBatch.model_validate_json(match.group(0) if match else "")
        except ValidationError:
            raise NotesUnread("The model's answer could not be read.") from None


class MemoryZoneStore:
    """Scoped 3-tier memory store backed lazily by HalcyonStore."""

    def __init__(self, store_or_path: HalcyonStore | Path | str):
        if isinstance(store_or_path, HalcyonStore):
            self._store: HalcyonStore | None = store_or_path
            self._path: Path | None = store_or_path.path
        else:
            self._store = None
            self._path = Path(store_or_path)
        # Every command on a fact is logged here, and forgetting one takes its words out of the log too (P14-01).
        self.trail = PaperTrail(self._get_store, path=self._path)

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

    def saved_ids(self, scopes: Sequence[str]) -> set[str]:
        """Every fact that can still be used in these scopes."""
        return {entry.id for entry in self.list_entries(scopes, limit=100_000)}

    def remember(
        self,
        scope: str,
        content: str,
        *,
        zone: str = "sutra",
        source_turn: int | None = None,
        pinned: bool = False,
        embedder: OllamaEmbedder | None = None,
        keep_ids: Collection[str] = (),
    ) -> MemoryEntry:
        """Screen and store one sūtra. ``pinned`` means the person said it; otherwise it is a model's note.

        Only the same words count as the same fact, with one exception: a model's note may replace its own
        earlier note on the same turn, so summarising a chat twice does not pile up rewordings.
        """
        cleaned = " ".join(clean_text(content).split()).strip()
        if not cleaned:
            raise ValueError("Memory content cannot be empty.")
        if has_credential(cleaned):
            raise ValueError("Memory appears to contain a credential and was not saved.")
        cleaned = str(scrub_all(cleaned))[:MAX_SUTRA_CHARS].strip()
        if not cleaned or "[withheld:" in cleaned:
            raise ValueError("Memory appears to contain a credential and was not saved.")

        existing = self.list_entries([scope], zone=zone, limit=100)
        same = next((item for item in existing if _fact_key(item.content) == _fact_key(cleaned)), None)
        if same is not None and same.pinned and not pinned:
            return same
        if same is None and not pinned:
            own = [
                item for item in existing
                if not item.pinned and item.source_turn == source_turn and item.id not in keep_ids
            ]
            same = next(iter(self._near(cleaned, own, embedder, DEDUP_COSINE_THRESHOLD, 0.8)), None)

        if same is not None:
            salience = same.salience + 0.25
        else:
            salience = 1.5 if pinned else 1.0
        if pinned:
            # Recall warms what it uses, so an old fact can outrank its own correction. Start the newer one above it.
            rivals = self._near(cleaned, [item for item in existing if item.pinned], embedder)
            salience = max([1.5, salience, *(item.salience + 0.25 for item in rivals)])
        entry = MemoryEntry(
            id=same.id if same is not None else str(uuid4()),
            scope=scope,
            zone=zone,
            content=cleaned,
            source_turn=source_turn if source_turn is not None or same is None else same.source_turn,
            pinned=pinned,
            salience=min(5.0, salience),
            # Saying a thing again makes it the newest: "Leeds, no, Bristol, no, Leeds" ends in Leeds.
            created_at=time.time(),
            last_recalled_at=same.last_recalled_at if same is not None else None,
        )
        self._get_store().put_memory_zone(
            entry.id,
            entry.scope,
            entry.zone,
            entry.content,
            source_turn=entry.source_turn,
            pinned=entry.pinned,
            salience=entry.salience,
            created_at=entry.created_at,
        )
        return entry

    def save_fact(
        self,
        scope: str,
        text: str,
        *,
        visible_scopes: Sequence[str],
        source_turn: int | None = None,
        embedder: OllamaEmbedder | None = None,
        file_with: Any = None,
    ) -> tuple[MemoryEntry, MemoryEntry | None]:
        """Save what the person said. Also returns the earlier memory it sounds most like, which it may be meant to replace.

        ``file_with`` is the model that sorts the fact for the sprinkler, when facts are sprinkled.
        """
        known = [e for e in self.list_entries(visible_scopes, zone="sutra", limit=100) if _fact_key(e.content) != _fact_key(text)]
        entry = self.remember(scope, text, zone="sutra", source_turn=source_turn, pinned=True, embedder=embedder)
        if file_with is not None:
            self.file_fact(entry, file_with)
        return entry, next(iter(self._near(entry.content, known, embedder)), None)

    @staticmethod
    def _near(
        text: str,
        entries: Sequence[MemoryEntry],
        embedder: OllamaEmbedder | None,
        min_cosine: float = NEAR_COSINE_THRESHOLD,
        min_overlap: float = NEAR_STEM_OVERLAP,
    ) -> list[MemoryEntry]:
        """Entries that sound like ``text``, closest first. A hint only: near can mean reworded or reversed."""
        if not entries:
            return []
        if embedder is not None and hasattr(embedder, "embed_batch"):
            vecs = embedder.embed_batch([text, *[entry.content for entry in entries]])
            if vecs and len(vecs) == len(entries) + 1:
                scored = [(_cosine(vecs[0], vec), entry) for vec, entry in zip(vecs[1:], entries)]
                return [e for score, e in sorted(scored, key=lambda row: -row[0]) if score >= min_cosine]
        scored = [
            (min(_stem_overlap(text, entry.content), _stem_overlap(entry.content, text)), entry) for entry in entries
        ]
        return [e for score, e in sorted(scored, key=lambda row: -row[0]) if score >= min_overlap]

    def recall(
        self,
        scopes: Sequence[str],
        query: str,
        *,
        limit: int = MAX_PROMPT_SUTRAS,
        embedder: OllamaEmbedder | None = None,
        skip: Collection[str] = (),
    ) -> list[MemoryEntry]:
        """Return up to ``limit`` top sūtras ranked by pinned status, overlap, semantics, and salience.

        Facts in ``skip`` are passed over, and leave their places to others.
        """
        candidates = [e for e in self.list_entries(scopes, zone="sutra", limit=64 + len(skip)) if e.id not in skip]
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

    def tags_for(self, entry: MemoryEntry) -> FactTags | None:
        """How the sprinkler filed a fact, or None when it has not been filed since its words last changed."""
        saved = self._get_store().get_record(TAGS_KEY + entry.id) if self._has_backing() else None
        if not isinstance(saved, dict) or saved.get("fact") != _fact_key(entry.content):
            return None
        return FactTags.from_dict(saved)

    def save_tags(self, entry: MemoryEntry, tags: FactTags) -> None:
        self._get_store().put_record(TAGS_KEY + entry.id, {**tags.to_dict(), "fact": _fact_key(entry.content)})

    def file_fact(self, entry: MemoryEntry, llm: Any) -> FactTags | None:
        """Sort one fact by topic with the model, once. The person's own cues on it are kept."""
        found = tag_fact(llm, entry.content) if llm is not None else None
        if found is None:
            return None
        known = self.tags_for(entry)
        tags = FactTags(found.kind, found.topics, known.cues if known else ())
        self.save_tags(entry, tags)
        return tags

    def set_cues(self, entry: MemoryEntry, cues: Sequence[str], *, file_with: Any = None) -> None:
        """Keep the person's own words for bringing a fact up. ``file_with`` sorts the fact first, for the sprinkler."""
        tags = self.tags_for(entry) or (self.file_fact(entry, file_with) if file_with is not None else None) or FactTags()
        self.save_tags(entry, FactTags(tags.kind, tags.topics, tuple(cues)))

    def told(self, step: Step, did: str, entry: MemoryEntry) -> None:
        """Log what became of a fact, with its words as they are now."""
        tags = self.tags_for(entry)
        step.fact(did, entry.id, {"fact": entry.content, **(tags.to_dict() if tags else {})},
                  everywhere=entry.scope == GLOBAL_SCOPE, pinned=entry.pinned, turn=entry.source_turn)

    def find(self, id_or_prefix: str, allowed_scopes: Sequence[str]) -> MemoryEntry | None:
        prefix = id_or_prefix.strip().casefold()
        if not prefix or not self._has_backing():
            return None
        entries = self.list_entries(allowed_scopes, zone=None, limit=200)
        matches = [e for e in entries if e.id.casefold().startswith(prefix)]
        return matches[0] if len(matches) == 1 else None

    def forget(self, id_or_prefix: str, *, allowed_scopes: Sequence[str]) -> bool:
        entry = self.find(id_or_prefix, allowed_scopes)
        if entry is None:
            return False
        # The filing and the log's copy go first: they repeat the fact's words, so they must not outlive the fact.
        self.trail.erase_words([entry.id])
        self._get_store().delete_records(TAGS_KEY + entry.id)
        return self._get_store().delete_memory_zone(entry.id, allowed_scopes=allowed_scopes)

    def detach_turns(self, scope: str) -> dict[str, int]:
        """Unhook a scope's memories from the turns of a chat being cleared, and return the turns for an undo.

        Turn numbers start again in the emptied chat. Left alone, a new note from turn 3 could be taken for a
        rewording of the old turn 3's note and overwrite it.
        """
        if not self._has_backing():
            return {}
        store = self._get_store()
        turns = store.memory_turns(scope)
        store.set_memory_turns(dict.fromkeys(turns))
        return turns

    def attach_turns(self, turns: dict[str, int]) -> None:
        if turns and self._has_backing():
            self._get_store().set_memory_turns(dict(turns))

    def purge_scope(self, scope: str, step: Step | None = None) -> int:
        """Forget every fact in a scope. ``step`` is the command that asked, which logs each one."""
        if not self._has_backing():
            return 0
        store = self._get_store()
        gone = [row["id"] for row in store.list_memory_zones([scope], zone=None, limit=100_000)]
        self.trail.erase_words(gone)
        for fact_id in gone:
            store.delete_records(TAGS_KEY + fact_id)
            if step is not None:
                step.fact("forgot", fact_id)
        return store.delete_memory_scope(scope)

    def consolidate_exchanges(
        self,
        scope: str,
        exchanges: Sequence[tuple[str, str]],
        llm: Any,
        *,
        since_turn: int = 0,
        end_turn: int | None = None,
        embedder: OllamaEmbedder | None = None,
        unquoted: list[str] | None = None,
        strict: bool = False,
    ) -> list[MemoryEntry]:
        """Distill a slice of exchanges into up to 3 concise one-sentence notes, each quoting the person.

        A note whose quote the person never said is dropped, and added to ``unquoted`` when a list is given.
        ``strict`` raises NotesUnread when the model fails, for a person who asked and is waiting.
        """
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
            "keys, or speculative inferences.\n"
            "Take facts only from what the user said, about themselves or anyone else; the assistant's words are "
            "context. For each item, `quote` is "
            "a short run of the user's own words that states it, copied exactly. Leave out anything you cannot "
            "quote. Return JSON matching the schema.\n\n"
            f"Exchanges:\n{json.dumps(slice_items, ensure_ascii=False)}\n"
        )
        try:
            batch = _read_notes(llm, prompt)
        except NotesUnread:
            if strict:
                raise
            return []

        said = [(idx + 1, exchanges[idx][0]) for idx in range(start, stop)]
        saved: list[MemoryEntry] = []
        for note in batch.sutras[:MAX_BATCH_SUTRAS]:
            turn = _quoted_turn(note.quote, said)
            if turn is None:
                if unquoted is not None:
                    unquoted.append(note.fact)
                continue
            try:
                entry = self.remember(
                    scope,
                    note.fact,
                    zone="sutra",
                    source_turn=turn,
                    pinned=False,
                    embedder=embedder,
                    keep_ids=[item.id for item in saved],
                )
                saved.append(entry)
            except ValueError:
                continue
        return saved

    @staticmethod
    def command_name(text: str, *, cues: bool = False) -> str | None:
        """Which memory command this is, or None. ``cues`` is whether anything here listens for `/cue`."""
        known = [("/remember", _REMEMBER_CMD), ("/memories", _MEMORIES_CMD), ("/forget", _FORGET_CMD), ("/consolidate", _CONSOLIDATE_CMD)]
        return next((name for name, command in [*known, *([("/cue", _CUE_CMD)] if cues else [])] if command.match(text.strip())), None)

    def handle_command(
        self,
        text: str,
        *,
        chat_scope: str,
        exchanges: Sequence[tuple[str, str]],
        llm: Any,
        embedder: OllamaEmbedder | None = None,
        checkin_active: bool = False,
        sprinkle: bool = False,
        cues: bool = False,
        by: str = PERSON,
    ) -> MemoryCommandResult:
        """Handle `/remember`, `/memories`, `/forget`, and `/consolidate` commands.

        `/cue` works where something listens for the words: the sprinkler, or Morrie (``cues``).
        """
        name = self.command_name(text, cues=sprinkle or cues)
        if name is None:
            return MemoryCommandResult(handled=False)
        # What was typed after the command is a fact's words, or may be, so only its name goes in the entry.
        with self.trail.step(name, scope=chat_scope, by=by) as step:
            return self._run_command(
                step, text, chat_scope=chat_scope, exchanges=exchanges, llm=llm, embedder=embedder,
                checkin_active=checkin_active, sprinkle=sprinkle, cues=cues,
            )

    def _run_command(
        self,
        step: Step,
        text: str,
        *,
        chat_scope: str,
        exchanges: Sequence[tuple[str, str]],
        llm: Any,
        embedder: OllamaEmbedder | None,
        checkin_active: bool,
        sprinkle: bool,
        cues: bool,
    ) -> MemoryCommandResult:
        stripped = text.strip()
        allowed_scopes = [chat_scope, GLOBAL_SCOPE]

        if m := _REMEMBER_CMD.match(stripped):
            if checkin_active:
                step.refuse("A private check-in was open.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Memory commands are paused during a private check-in. Close it first with /checkin end.",
                )
            arg = (m.group(1) or "").strip()
            if not arg:
                step.refuse("It did not say what to do.")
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
                entry, near = self.save_fact(
                    target_scope,
                    arg,
                    visible_scopes=allowed_scopes,
                    source_turn=len(exchanges) or None,
                    embedder=embedder,
                    file_with=llm if sprinkle else None,
                )
            except ValueError as exc:
                step.refuse(str(exc))
                return MemoryCommandResult(handled=True, reply=f"[Memory] {exc}")
            self.told(step, "saved", entry)
            hint = "" if near is None else (
                f"\nClose to an earlier memory: {near.content} Both are kept, and the newer one counts if they disagree. "
                f"If this replaces it, use /forget {near.id[:8]}."
            )
            label = "global memory" if target_scope == GLOBAL_SCOPE else "this chat's memory"
            return MemoryCommandResult(
                handled=True,
                changed=True,
                entries=[entry],
                reply=f"Remembered in {label} ({entry.id[:8]}): {entry.content}{hint}",
            )

        if _MEMORIES_CMD.match(stripped):
            if checkin_active:
                step.refuse("A private check-in was open.")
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
                tag = "global" if e.scope == GLOBAL_SCOPE else ("saved" if e.pinned else f"from chat, turn {e.source_turn or '?'}")
                filed = _filed(self.tags_for(e), sorted_too=sprinkle) if sprinkle or cues else ""
                lines.append(f"- [{e.id[:8]}] ({tag}) {e.content}{filed}")
            return MemoryCommandResult(handled=True, entries=entries, reply="\n".join(lines))

        if (sprinkle or cues) and (m := _CUE_CMD.match(stripped)):
            if checkin_active:
                step.refuse("A private check-in was open.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Memory commands are paused during a private check-in.",
                )
            words = parse_cues(m.group(2) or "")
            if not m.group(1) or not words:
                step.refuse("It did not say what to do.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Usage: /cue <id-prefix> <word, word>. The fact comes up whenever you say one. "
                          "Use /cue <id-prefix> none to clear them.",
                )
            entry = self.find(m.group(1), allowed_scopes)
            if entry is None:
                step.refuse("No single fact matched.")
                return MemoryCommandResult(
                    handled=True,
                    reply=f"Could not find a unique memory matching '{m.group(1)}'. Run /memories to list IDs.",
                )
            words = () if words == ("none",) else words
            self.set_cues(entry, words, file_with=llm if sprinkle else None)
            self.told(step, "cued", entry)
            told = f"Cues for {entry.id[:8]}: {', '.join(words)}." if words else f"Cleared the cues for {entry.id[:8]}."
            return MemoryCommandResult(handled=True, changed=True, entries=[entry], reply=told)

        if m := _FORGET_CMD.match(stripped):
            if checkin_active:
                step.refuse("A private check-in was open.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Memory commands are paused during a private check-in.",
                )
            arg = (m.group(1) or "").strip()
            if not arg:
                step.refuse("It did not say what to do.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Usage: /forget <id-prefix> or /forget all",
                )
            if arg.casefold() == "all":
                removed = self.purge_scope(chat_scope, step)
                if not removed:
                    step.refuse("There was nothing to forget.")
                return MemoryCommandResult(
                    handled=True,
                    changed=removed > 0,
                    reply=f"Cleared {removed} memory item(s) from this chat. Global memories stay intact unless forgotten by ID.",
                )
            entry = self.find(arg, allowed_scopes)
            if entry is not None and self.forget(entry.id, allowed_scopes=allowed_scopes):
                step.fact("forgot", entry.id)
                return MemoryCommandResult(handled=True, changed=True, reply=f"Forgot memory {arg}.")
            step.refuse("No single fact matched.")
            return MemoryCommandResult(
                handled=True,
                reply=f"Could not find a unique memory matching '{arg}'. Run /memories to list IDs.",
            )

        if _CONSOLIDATE_CMD.match(stripped):
            if checkin_active:
                step.refuse("A private check-in was open.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Consolidation is disabled during a private check-in. Use /checkin keep after closing if you want to save it.",
                )
            if not exchanges:
                step.refuse("There was nothing to read yet.")
                return MemoryCommandResult(
                    handled=True,
                    reply="Nothing to consolidate yet—have a few exchanges first.",
                )
            unquoted: list[str] = []
            try:
                saved = self.consolidate_exchanges(
                    chat_scope,
                    exchanges,
                    llm,
                    since_turn=0,
                    embedder=embedder,
                    unquoted=unquoted,
                    strict=True,
                )
            except NotesUnread as error:
                step.fail(f"{error} Nothing was saved.")
                return MemoryCommandResult(handled=True, reply=f"{error} Nothing was saved.")
            for entry in saved:
                self.told(step, "noted", entry)
            left_out = (
                f"\nLeft out {len(unquoted)} that your own words did not state." if unquoted else ""
            )
            if not saved:
                step.note = "Nothing new was found."
                return MemoryCommandResult(
                    handled=True,
                    reply="No new durable memories were distilled from this conversation." + left_out,
                )
            lines = [f"Consolidated {len(saved)} memory item(s) into this chat:"]
            for e in saved:
                lines.append(f"- [{e.id[:8]}] (turn {e.source_turn}) {e.content}")
            return MemoryCommandResult(handled=True, changed=True, entries=saved, reply="\n".join(lines) + left_out)

        return MemoryCommandResult(handled=False)


def _filed(tags: FactTags | None, *, sorted_too: bool = True) -> str:
    if tags is not None and not sorted_too:
        return f" [cues: {', '.join(tags.cues)}]" if tags.cues else ""
    if tags is None or not (tags.cues or (tags.topics and tags.kind != "detail")):
        return ""
    parts = [", ".join(t.replace("_", " ") for t in tags.topics)] if tags.topics and tags.kind != "detail" else []
    parts += [f"cues: {', '.join(tags.cues)}"] if tags.cues else []
    return f" [{tags.kind}; {'; '.join(parts)}]"


def auto_consolidate_enabled(explicit: bool | None = None) -> bool:
    if explicit is not None:
        return bool(explicit)
    return os.environ.get(AUTO_CONSOLIDATE_ENV) == "1"
