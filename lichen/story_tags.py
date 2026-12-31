"""Parse, strip, and apply hidden inline narrator tags in Free Adventure prose.

Supported inline tags (Core 6):
    [[npc:burly man]]
    [[item:silver coin]]
    [[doc:Letter|The debt of the hearth is paid in blood...]]
    [[quote:Courier|If anyone asks, we never met.]]
    [[clue:They're coming through the cellar!]]
    [[place:the cellar]]

All raw [[...]] wrappers are stripped before the narration reaches the player,
including any malformed or unclosed tag fragments.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Literal
from uuid import uuid5

from pydantic import Field

from mycelium.adventure_snapshot import Label
from .inventory import item_name_key
from .story_journal import JournalEntry, append_journal_entry, merge_document_detail
from .story_objects import entity_references
from .story_scenes import SceneRecord
from .turn import Description, TurnRecord

if TYPE_CHECKING:
    from .story import Story

TagKind = Literal["npc", "item", "doc", "quote", "clue", "place"]
VALID_KINDS: frozenset[str] = frozenset({"npc", "item", "doc", "quote", "clue", "place"})

# Innermost well-formed tag: [[kind:body]] where body contains no nested brackets.
_TAG_RE = re.compile(
    r"\[\[\s*(npc|item|doc|quote|clue|place)\s*:\s*([^\[\]]+?)\s*\]\]",
    re.I,
)
# Defensive cleanup for any leftover malformed/unknown [[...]] or stray brackets.
_MALFORMED_OPEN_RE = re.compile(r"\[\[\s*(?:[a-z_]+\s*:\s*)?", re.I)
_MALFORMED_CLOSE_RE = re.compile(r"\]\]")

_LEADING_ARTICLE = re.compile(r"^(?:the|a|an)\s+", re.I)
_PLURAL_OR_CROWD = re.compile(
    r"^(?:several|many|some|few|most|all|both|two|three|four|five|six|dozen|dozens|"
    r"crowd|group|mob|band|pair|couple|handful|cluster|number|patrons|guards|thugs|"
    r"people|men|women|soldiers|customers|bystanders|onlookers|villagers|townsfolk|"
    r"voices|shadows|figures|strangers|everyone|everybody|someone|somebody|anyone|"
    r"anybody|nobody|no one|you|your|yourself|player)\b",
    re.I,
)
_NOISE_THING = re.compile(
    r"^(?:it|this|that|these|those|them|here|there|somewhere|nowhere|anywhere|"
    r"nothing|something|anything|everything|you|your|yourself)\b",
    re.I,
)


class InlineTag(TurnRecord):
    turn: int = Field(ge=1)
    kind: TagKind
    text: Description
    source: Label | None = None
    start: int = Field(ge=0)
    end: int = Field(ge=0)


def _clean_entity_label(raw: str) -> str:
    stripped = _LEADING_ARTICLE.sub("", raw.strip(" *_`")).strip(" .,;:!?\"'“”‘’*_`")
    if not stripped:
        return ""
    return stripped[0].upper() + stripped[1:]


def _is_noisy_npc(text: str) -> bool:
    clean = _clean_entity_label(text)
    if not clean or len(clean) > 60 or re.search(r"[.!?\n]", clean):
        return True
    if _PLURAL_OR_CROWD.match(text.strip()) or _PLURAL_OR_CROWD.match(clean):
        return True
    if re.search(r"\b(?:and|or)\b", clean, re.I):
        return True
    return False


def _is_noisy_thing(text: str) -> bool:
    clean = _clean_entity_label(text)
    if not clean or len(clean) > 64 or re.search(r"[.!?\n]", clean):
        return True
    if _NOISE_THING.match(text.strip()) or _NOISE_THING.match(clean):
        return True
    return False


def strip_inline_tags(text: str) -> str:
    """Remove all inline [[kind:...]] markup and stray bracket fragments cleanly."""
    clean, _ = extract_inline_tags(text, 1)
    return clean


def extract_inline_tags(raw_narration: str, turn: int) -> tuple[str, list[InlineTag]]:
    """Extract Core-6 inline tags and return ``(clean_narration, validated_tags)``.

    Handles up to three levels of nested tags and defensively strips any malformed
    or unknown ``[[...]]`` fragments so raw markup never leaks to the player.
    """
    if "[[" not in raw_narration and "]]" not in raw_narration:
        return raw_narration, []

    working = raw_narration
    captured: list[tuple[TagKind, str | None, str]] = []

    for _ in range(3):
        if not _TAG_RE.search(working):
            break

        def _replace(match: re.Match[str]) -> str:
            kind = match.group(1).lower()
            body = match.group(2).strip()
            source: str | None = None
            visible = body
            if "|" in body:
                left, right = body.split("|", 1)
                left_clean = left.strip()
                right_clean = right.strip()
                if right_clean:
                    source = left_clean[:96] if left_clean else None
                    visible = right_clean
                else:
                    visible = left_clean
            # Avoid duplicated leading articles such as "A [[npc:Bouncer|A broad-shouldered man]]".
            before = working[:match.start()]
            prev_art = re.search(r"\b(a|an|the)\s+$", before, re.I)
            lead_art = re.match(r"^(a|an|the)\s+", visible, re.I)
            if prev_art and lead_art and prev_art.group(1).casefold() == lead_art.group(1).casefold():
                visible = visible[lead_art.end():]
            captured.append((kind, source, visible))  # type: ignore[arg-type]
            return visible

        working = _TAG_RE.sub(_replace, working)

    # Defensively remove any unclosed/unknown [[...]] or stray ]] fragments.
    clean = _MALFORMED_OPEN_RE.sub("", working)
    clean = _MALFORMED_CLOSE_RE.sub("", clean)
    clean = re.sub(r"[ \t]{2,}", " ", clean).strip()

    tags: list[InlineTag] = []
    seen_spans: set[tuple[str, int, int]] = set()
    cursors: dict[str, int] = {}

    for kind, source, visible in captured:
        text = _MALFORMED_CLOSE_RE.sub("", _MALFORMED_OPEN_RE.sub("", visible)).strip()
        if not text:
            continue
        if kind == "npc" and _is_noisy_npc(text):
            continue
        if kind in ("item", "place") and _is_noisy_thing(text):
            continue
        if kind in ("doc", "quote", "clue") and len(text) < 4:
            continue

        search_from = cursors.get(text, 0)
        pos = clean.find(text, search_from)
        if pos == -1:
            pos = clean.find(text)
        if pos == -1:
            continue
        end = pos + len(text)
        cursors[text] = end
        span_key = (kind, pos, end)
        if span_key in seen_spans:
            continue
        seen_spans.add(span_key)
        tags.append(
            InlineTag(
                turn=turn,
                kind=kind,
                text=text[:2000],
                source=source,
                start=pos,
                end=end,
            )
        )

    tags.sort(key=lambda item: (item.start, item.end))
    return clean, tags


def _find_entry(story: "Story", entries: dict, refs: dict, kind: str, hint: str | None):
    if not hint:
        return None
    if hint in refs and refs[hint].kind == kind:
        return entries[refs[hint].entry_id]
    hint_key = item_name_key(_clean_entity_label(hint) or hint)
    if not hint_key:
        return None
    for entry in entries.values():
        if entry.kind != kind:
            continue
        names = {item_name_key(entry.name)}
        if entry.known_as:
            names.add(item_name_key(entry.known_as))
        if hint_key in names:
            return entry
    # Unique last-word match (e.g. "letter" -> "Sealed letter").
    matches = [
        entry
        for entry in entries.values()
        if entry.kind == kind
        and (
            item_name_key(entry.name).endswith(" " + hint_key)
            or hint_key.endswith(" " + item_name_key(entry.name))
        )
    ]
    return matches[0] if len(matches) == 1 else None


def apply_inline_tags(
    story: "Story",
    tags: list[InlineTag],
    turn: int,
    *,
    declared_away: set[str] | frozenset[str] = frozenset(),
) -> "Story":
    """Apply validated inline tags deterministically onto Story entries, scenes, and journal."""
    if not tags:
        return story

    from .story import StoryEntry

    entries = {entry.entry_id: entry for entry in story.entries}
    refs = entity_references(story.entries)
    scenes = list(story.scenes)
    scene_keys = {item_name_key(place.name) for place in scenes}
    current_scene_key = item_name_key(story.scene)
    scene_id = next(place.scene_id for place in scenes if item_name_key(place.name) == current_scene_key)
    journal = list(story.journal)

    # Pass 1: register entities and places first so doc/quote/clue tags in the same turn can link to them.
    for tag in tags:
        if tag.kind == "npc":
            existing = _find_entry(story, entries, refs, "character", tag.source or tag.text)
            if existing is None and tag.source:
                existing = _find_entry(story, entries, refs, "character", tag.text)
            if existing is not None:
                key = item_name_key(existing.name)
                updates = {}
                if key not in declared_away and existing.status != "present":
                    updates["status"] = "present"
                    updates["at_scene"] = story.scene
                if not existing.detail and item_name_key(tag.text) != key:
                    updates["detail"] = tag.text
                if updates:
                    entries[existing.entry_id] = existing.model_copy(update=updates)
            else:
                label = _clean_entity_label(tag.text)
                key = item_name_key(label)
                if not label or key in declared_away:
                    continue
                new_npc = StoryEntry(
                    kind="character",
                    name=label,
                    entry_id=uuid5(scene_id, "character:" + key),
                    status="present",
                    at_scene=story.scene,
                )
                entries[new_npc.entry_id] = new_npc

        elif tag.kind == "item":
            existing = _find_entry(story, entries, refs, "object", tag.source or tag.text)
            if existing is None and tag.source:
                existing = _find_entry(story, entries, refs, "object", tag.text)
            if existing is None:
                label = _clean_entity_label(tag.text)
                key = item_name_key(label)
                if not label:
                    continue
                new_item = StoryEntry(
                    kind="object",
                    name=label,
                    entry_id=uuid5(scene_id, "object:" + key),
                    at_scene=story.scene,
                )
                entries[new_item.entry_id] = new_item

        elif tag.kind == "place":
            label = _clean_entity_label(tag.text)
            key = item_name_key(label)
            if label and key not in scene_keys:
                scenes.append(SceneRecord(name=label))
                scene_keys.add(key)

    # Refresh references now that newly tagged NPCs/items exist.
    refs = entity_references(list(entries.values()))

    # Pass 2: record verbatim journal entries (doc, quote, clue).
    for tag in tags:
        if tag.kind == "doc":
            obj = _find_entry(story, entries, refs, "object", tag.source)
            if obj is None:
                opened = [e for e in entries.values() if e.kind == "object" and e.status == "open"]
                if len(opened) == 1:
                    obj = opened[0]
            source_id = obj.entry_id if obj else None
            source_label = obj.name if obj else (tag.source or story.scene)
            journal = append_journal_entry(
                journal,
                JournalEntry(
                    turn=turn,
                    scene=story.scene,
                    category="document",
                    source_id=source_id,
                    source_label=source_label,
                    quote=tag.text,
                    note=f"Read from {source_label}" if obj else None,
                ),
            )
            if obj is not None:
                merged = merge_document_detail(obj.detail, tag.text)
                if merged != obj.detail:
                    entries[obj.entry_id] = obj.model_copy(update={"detail": merged})

        elif tag.kind == "quote":
            speaker = _find_entry(story, entries, refs, "character", tag.source)
            if speaker is None:
                present = [
                    e
                    for e in entries.values()
                    if e.kind == "character"
                    and e.status == "present"
                    and (not e.at_scene or item_name_key(e.at_scene) == current_scene_key)
                ]
                if len(present) == 1:
                    speaker = present[0]
            source_id = speaker.entry_id if speaker else None
            source_label = (speaker.known_as or speaker.name) if speaker else (tag.source or story.scene)
            journal = append_journal_entry(
                journal,
                JournalEntry(
                    turn=turn,
                    scene=story.scene,
                    category="dialogue",
                    source_id=source_id,
                    source_label=source_label,
                    quote=tag.text,
                ),
            )

        elif tag.kind == "clue":
            source_entry = (
                _find_entry(story, entries, refs, "character", tag.source)
                or _find_entry(story, entries, refs, "object", tag.source)
            )
            source_id = source_entry.entry_id if source_entry else None
            source_label = (
                (source_entry.known_as or source_entry.name)
                if source_entry
                else (tag.source or story.scene)
            )
            journal = append_journal_entry(
                journal,
                JournalEntry(
                    turn=turn,
                    scene=story.scene,
                    category="clue",
                    source_id=source_id,
                    source_label=source_label,
                    quote=tag.text,
                ),
            )

    return story.model_copy(
        update={
            "entries": list(entries.values()),
            "scenes": scenes,
            "journal": journal,
            "inline_tags": [*story.inline_tags, *tags],
        }
    )
