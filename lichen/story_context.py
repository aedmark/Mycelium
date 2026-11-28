"""Retrieve source excerpts for local narration while keeping the prompt bounded."""

import json
import re
from bisect import bisect_right
from heapq import nlargest

from .inventory import item_name_key
from .story import Story
from .story_objects import (
    DETAIL_WINDOW, custody_for_prompt, detail_before, entity_references, object_is_nearby,
    without_prior_object_state,
)
from .story_scenes import scene_references
from mycelium.vector_index import OllamaEmbedder, semantic_rank_texts


SCENE_BUDGET = 1_650
REFERENCE_BUDGET = 1_650
JOURNAL_BUDGET = 1_200
RECENT_TURNS = 2
RECENT_FIELD_LIMIT = 360
COMMON = set(
    "about again are could did does for from had has have how into know look might now say said "
    "says see should some remind remember repeat tell than that the their them then there these they this those through "
    "was were what when where which who will with would you your".split()
)
RECALL_REQUEST = re.compile(r"^(?:remind me\b|(?:what|when|where|who) (?:did|was|were)\b)", re.I)


def words(text: str) -> set[str]:
    return {word for word in re.findall(r"[^\W\d_]{3,}", text.casefold()) if word not in COMMON}


def excerpt(text: str, query: set[str], limit: int) -> str:
    if len(text) <= limit:
        return text
    match = next((part for part in re.finditer(r"[^\W\d_]{3,}", text) if part[0].casefold() in query), None)
    start = max(0, match.start() - limit // 3) if match else 0
    return ("…" if start else "") + text[start:start + limit].strip() + "…"


def bounded_json(rows, budget: int) -> str:
    accepted = []
    size = 2
    for row in rows:
        encoded = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        if size + len(encoded) + 1 <= budget:
            accepted.append(encoded)
            size += len(encoded) + 1
    return "[" + ",".join(accepted) + "]"


def narrator_context(
    story: Story,
    transcript: list[tuple[str, str]],
    action: str,
    *,
    cortisol: float = 0.10,
    embedder: OllamaEmbedder | None = None,
) -> tuple[str, list[tuple[str, str]]]:
    references_by_entity = entity_references(story.entries)
    refs = {entry.entry_id: ref for ref, entry in references_by_entity.items()}
    revisions = {}
    recalling = bool(RECALL_REQUEST.match(action))
    if not recalling:
        for event in story.object_events:
            if event.field != "detail":
                revisions[event.object_id] = event.turn
    names = {entry.entry_id: entry.name for entry in story.entries}
    locations = scene_references(story.scenes)
    location_by_id = {place.scene_id: place.name for place in story.scenes}
    current_ref = next(ref for ref, place in locations.items() if item_name_key(place.name) == item_name_key(story.scene))
    transitions = [event.turn for event in story.scene_events]

    def turn_scene(index: int) -> str | None:
        if index < story.scene_history_start:
            return None
        if not transitions:
            return story.scene
        position = bisect_right(transitions, index)
        scene_id = story.scene_events[position - 1].destination if position else story.scene_events[0].origin
        return location_by_id[scene_id]

    def historical_projection(index: int, text: str) -> str:
        superseded = [names[object_id] for object_id, turn in revisions.items() if index < turn]
        return without_prior_object_state(text, superseded) if superseded else text

    query = words(action)
    if not query and transcript:
        query = words(" ".join(transcript[-1]))
    nearby = []
    references = []
    scene = item_name_key(story.scene)
    for entry in story.entries:
        terms = words(f"{entry.name} {entry.known_as or ''} {entry.detail or ''} {entry.location or ''}")
        matches = len(query & terms)
        row = {"kind": entry.kind, "name": entry.name}
        if entry.known_as:
            row["known_as"] = entry.known_as
        if entry.entry_id in refs:
            row["ref"] = refs[entry.entry_id]
        if entry.kind == "object" and (before := detail_before(entry.detail)) != entry.detail:
            row["detail_before"] = before
        for field in ("status", "location", "at_scene", "detail"):
            if value := getattr(entry, field):
                if field == "location":
                    value = custody_for_prompt(value, references_by_entity)
                row[field] = excerpt(value, query, DETAIL_WINDOW)
        if (entry.kind == "object" and object_is_nearby(entry, story.entries, story.scene)
                or entry.kind == "character" and (not entry.at_scene or item_name_key(entry.at_scene) == scene)):
            nearby.append((entry.location == "player", matches, row))
        elif matches:
            references.append((4 * matches + 2 * len(query & words(entry.name)), {"note": row}))

    older = transcript[:-RECENT_TURNS]
    for index, (message, reply) in enumerate(older, start=1):
        if not recalling and index == story.last_beat_turn:
            continue
        reply = historical_projection(index, reply)
        matches = len(query & words(reply))
        if matches or query & words(message):
            references.append((3 * matches + len(query & words(message)), {
                "turn": index, "scene": turn_scene(index) or "Earlier play",
                "player": excerpt(message, query, 150), "gm": excerpt(reply, query, 420),
            }))

    scene_rows = (row for _, _, row in sorted(nearby, key=lambda item: item[:2], reverse=True))
    ranked_sources = (row for _, row in nlargest(8, references, key=lambda item: item[0]))
    recent = []
    for index, (message, reply) in enumerate(transcript[-RECENT_TURNS:], len(older) + 1):
        past_scene = turn_scene(index)
        if not recalling and past_scene != story.scene:
            reply = f"Earlier play at {past_scene}." if past_scene else "Earlier play, before the current scene record."
        elif not recalling and index == story.last_beat_turn:
            reply = "See the latest settled beat."
        else:
            reply = historical_projection(index, reply)
        recent.append((excerpt(message, query, RECENT_FIELD_LIMIT), excerpt(reply, query, RECENT_FIELD_LIMIT)))
    known_places = [
        {"ref": ref, "name": place.name}
        for ref, place in sorted(locations.items(), key=lambda row: len(query & words(row[1].name)), reverse=True)
        if ref != current_ref
    ]
    context = (
        f"Story JSON. Current scene: {json.dumps(story.scene, ensure_ascii=False)}\n"
        f"Current scene reference: {current_ref}\n"
        f"Other places (historical or off scene): {bounded_json(known_places, 450)}\n"
        f"Current entities: {bounded_json(scene_rows, SCENE_BUDGET)}\n"
        f"Relevant notes and older play (past settings are historical): {bounded_json(ranked_sources, REFERENCE_BUDGET)}\n"
    )
    if story.journal:
        nearby_ids = {
            entry.entry_id
            for entry in story.entries
            if (entry.kind == "object" and object_is_nearby(entry, story.entries, story.scene))
            or (entry.kind == "character" and (not entry.at_scene or item_name_key(entry.at_scene) == scene))
        }
        semantic_scores = (
            semantic_rank_texts(
                action,
                [
                    (str(item.entry_id), f"{item.category} {item.source_label}: {item.quote} {item.note or ''}")
                    for item in story.journal
                ],
                embedder=embedder,
                k=len(story.journal),
                cortisol=cortisol,
                min_score=0.35,
            )
            if embedder is not None
            else {}
        )
        ranked_journal = []
        for idx, item in enumerate(story.journal):
            terms = words(f"{item.source_label} {item.quote} {item.note or ''}")
            overlap = len(query & terms)
            is_doc_nearby = item.category == "document" and item.source_id in nearby_ids
            semantic_bonus = semantic_scores.get(str(item.entry_id), 0.0) * 10.0
            score = (
                (4.0 * overlap)
                + semantic_bonus
                + (3.0 if is_doc_nearby else 0.0)
                + (1.0 if item.category == "document" else 0.0)
            )
            row = {
                "turn": item.turn,
                "category": item.category,
                "source": item.source_label,
                "quote": item.quote,
            }
            if item.note:
                row["note"] = item.note
            ranked_journal.append((score, idx, row))
        journal_rows = (
            row for _, _, row in sorted(ranked_journal, key=lambda entry: (entry[0], entry[1]), reverse=True)
        )
        context += f"Journal (verbatim record): {bounded_json(journal_rows, JOURNAL_BUDGET)}\n"
    if story.last_beat:
        context += f"Latest settled beat: {json.dumps(story.last_beat, ensure_ascii=False)}\n"
    return context, recent
