"""Deterministic verbatim journal entries for Free Adventure continuity.

Every journal entry stores an exact verbatim substring from the settled narration,
paired with stable identity and category metadata ready for future semantic/ordvec indexing.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid4

from pydantic import Field

from mycelium.adventure_snapshot import Label
from .inventory import item_name_key
from .turn import Description, TurnRecord

if TYPE_CHECKING:
    from .story import Story, StoryEntry

JournalCategory = Literal["document", "dialogue", "clue", "pact"]

READ_ACTION = re.compile(
    r"\b(?:read|open|unseal|unfold|inspect|examine|check|look (?:at|inside|in)|break the seal)\b",
    re.I,
)
DOCUMENT_PROSE = re.compile(
    r"\b(?:reads?|written|inscribed|engraved|scrawled|etched|letter|note|parchment|script|"
    r"scroll|journal|diary|page|message|sentence|words|seal|ink|handwriting|contains?)\b",
    re.I,
)
SPOKEN_ATTRIBUTION = re.compile(
    r"\b(?:says?|said|whispers?|whispered|murmurs?|murmured|replies?|replied|asks?|asked|"
    r"shouts?|shouted|mutters?|muttered|answers?|answered|calls?|called|snaps?|snapped)\b",
    re.I,
)

# Match double-quoted, curly-quoted, and non-contraction single-quoted spans of >= 12 chars.
QUOTED_SPAN = re.compile(
    r'“([^”]{12,1800})”'
    r'|"([^"\n]{12,1800})"'
    r'|(?<!\w)‘([^’]{12,1800})’(?!\w)'
    r"|(?<!\w)'([^'\n]{12,1800})'(?!\w)"
)


class JournalEntry(TurnRecord):
    entry_id: UUID = Field(default_factory=uuid4)
    turn: int = Field(ge=1)
    scene: Label
    category: JournalCategory
    source_id: UUID | None = None
    source_label: Label
    quote: Description
    note: Description | None = None


def _quote_key(quote: str) -> str:
    """Normalize surrounding whitespace and quote characters for deduplication."""
    return " ".join(quote.strip().strip("\"'“”‘’").split()).casefold()


def append_journal_entry(
    journal: list[JournalEntry], candidate: JournalEntry
) -> list[JournalEntry]:
    """Append a journal entry, deduplicating identical quotes across categories and passes.

    Within the same turn, an unattributed ``clue`` can be upgraded in place by a more
    specific attributed entry (such as ``dialogue`` or ``document``); explicit entries
    already captured earlier in the turn are preserved and never duplicated.
    """
    cand_key = _quote_key(candidate.quote)
    result = list(journal)
    for index, existing in enumerate(result):
        if _quote_key(existing.quote) != cand_key:
            continue
        if (
            existing.turn == candidate.turn
            and existing.category == "clue"
            and existing.source_id is None
            and (candidate.category != "clue" or candidate.source_id is not None)
        ):
            result[index] = candidate.model_copy(update={"entry_id": existing.entry_id})
        return result
    return [*result, candidate]


def merge_document_detail(current_detail: str | None, quote: str) -> str:
    """Attach verbatim document text to an object's detail field without duplicating it."""
    quoted = f'Reads: "{quote}"'
    if not current_detail:
        return quoted[:2000]
    if quote.casefold() in current_detail.casefold():
        return current_detail
    combined = f"{current_detail.rstrip()} {quoted}"
    return combined[:2000]


def _object_matches(entry: "StoryEntry", text: str) -> bool:
    name = item_name_key(entry.name)
    if not name:
        return False
    if re.search(rf"\b{re.escape(name)}\b", text, re.I):
        return True
    last_word = name.rsplit(maxsplit=1)[-1]
    return len(last_word) >= 4 and bool(re.search(rf"\b{re.escape(last_word)}\b", text, re.I))


# "The sign reads", right before a quote, whoever else is standing in the paragraph.
INTRODUCES_WRITING = re.compile(r"\b(?:reads?|written|inscribed|engraved|scrawled|etched|says? in)\b[^.!?]{0,30}$", re.I)
PICKED_UP_REPLY = re.compile(r"^\[System\] You picked up (.+)\.$")


def transcript_journal(transcript: list[tuple[str, str]], people: list[str]) -> list[dict]:
    """Text Adventure's journal: words quoted in its replies, and what was picked up where they said so (P13-07).

    It is read out of the saved transcript each time, so older adventures have one too and nothing new is stored. No
    model sorts it, so a quote nobody is named for is filed as a clue rather than guessed to be somebody's.
    """
    entries: list[dict] = []
    seen: set[str] = set()

    def add(turn: int, category: str, source: str, quote: str, note: str | None = None) -> None:
        entries.append({"id": f"t{turn}.{len(entries)}", "turn": turn, "scene": None, "category": category,
                        "source": source, "quote": quote, "note": note})

    for turn, (action, reply) in enumerate(transcript, 1):
        if found := PICKED_UP_REPLY.match(reply):
            add(turn, "find", "Picked up", found[1])
            continue
        if reply.startswith("["):
            continue
        for paragraph in reply.splitlines():
            spans = list(QUOTED_SPAN.finditer(paragraph))
            # Prose gives each speaker a paragraph, so the one person named outside its quotes is the one speaking.
            told = QUOTED_SPAN.sub(" ", paragraph)
            named = [name for name in people if re.search(rf"\b{re.escape(item_name_key(name))}\b", told, re.I)]
            speaker = named[0] if len(named) == 1 else None
            for match in spans:
                quote = next(group for group in match.groups() if group is not None).strip()
                key = _quote_key(quote)
                if len(quote) < 12 or key in seen:
                    continue
                seen.add(key)
                if INTRODUCES_WRITING.search(paragraph[:match.start()]):
                    add(turn, "document", action.strip()[:96] or "The opening", quote)
                elif speaker or SPOKEN_ATTRIBUTION.search(told):
                    add(turn, "dialogue", speaker or "Somebody", quote)
                elif DOCUMENT_PROSE.search(told) or READ_ACTION.match(action.strip()):
                    add(turn, "document", action.strip()[:96] or "The opening", quote)
                else:
                    add(turn, "clue", "Nobody named", quote)
    return entries


def _resolve_document_target(
    story: "Story", action: str, sentence: str, narration: str
) -> "StoryEntry | None":
    objects = [entry for entry in story.entries if entry.kind == "object"]
    if not objects:
        return None
    for scope in (action, sentence, narration):
        matched = [obj for obj in objects if _object_matches(obj, scope)]
        if len(matched) == 1:
            return matched[0]
        if matched:
            opened = [obj for obj in matched if obj.status == "open"]
            return opened[0] if len(opened) == 1 else matched[0]
    opened_all = [obj for obj in objects if obj.status == "open"]
    if len(opened_all) == 1:
        return opened_all[0]
    return None


def extract_document_quotes(
    story: "Story", action: str, narration: str, turn: int
) -> tuple[list[JournalEntry], dict[UUID, str]]:
    """Deterministically capture verbatim written text revealed when reading/opening an object.

    Returns ``(updated_journal, detail_updates_by_object_id)``.
    """
    journal = list(story.journal)
    detail_updates: dict[UUID, str] = {}

    action_reads = bool(READ_ACTION.search(action or ""))
    if not action_reads and not DOCUMENT_PROSE.search(narration):
        return journal, detail_updates

    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", narration) if part.strip()]
    for sentence in sentences:
        matches = list(QUOTED_SPAN.finditer(sentence))
        if not matches:
            continue
        # Skip dialogue attributed to a speaker unless the sentence clearly quotes written text.
        has_doc_cue = bool(DOCUMENT_PROSE.search(sentence))
        if SPOKEN_ATTRIBUTION.search(sentence) and not has_doc_cue:
            continue
        if not has_doc_cue and not (action_reads and DOCUMENT_PROSE.search(narration)):
            continue

        target = _resolve_document_target(story, action, sentence, narration)
        if target is None:
            continue

        for match in matches:
            quote = next(group for group in match.groups() if group is not None).strip()
            if len(quote) < 12 or quote not in narration:
                continue
            quote_key = _quote_key(quote)
            if any(_quote_key(existing.quote) == quote_key for existing in journal):
                continue
            entry = JournalEntry(
                turn=turn,
                scene=story.scene,
                category="document",
                source_id=target.entry_id,
                source_label=target.name,
                quote=quote,
                note=f"Read from {target.name}",
            )
            journal = append_journal_entry(journal, entry)
            current_detail = detail_updates.get(target.entry_id, target.detail)
            merged = merge_document_detail(current_detail, quote)
            if merged != target.detail:
                detail_updates[target.entry_id] = merged

    return journal, detail_updates
