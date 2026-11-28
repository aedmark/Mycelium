"""Compatibility for previously saved Free Adventure play logs."""

import re
from collections.abc import Iterable
from uuid import NAMESPACE_URL, uuid5

from .inventory import item_name_key
from .story import (
    COMPLETED_HANDOFF, PICKUP_REACH, RELEASE, Story, StoryEntry,
    narrated_pickup,
)
from .story_presence import named_departure


TRAVEL_ACTION = re.compile(
    r"(?:^|[.;!]\s*|\b(?:and(?: then)?|then)\s+)(?:i\s+)?"
    r"(?:(?:go|head|walk|travel|run|hurry|get|make my way)\s+(?:to|into|towards?)|(?:set out|leave)\s+for"
    r"|arrive\s+at|(?:enter|reach))\s+(?P<place>[^,.!?;]+)",
    re.I,
)
ARRIVAL_CUE = re.compile(
    r"\b(?:you (?:\w+ly )?(?:arrive (?:at|in)|reach|enter|step (?:inside|into|onto)|stand (?:at|outside|before)"
    r"|find yourself (?:at|in|outside)|wake(?: up)? (?:in|at)|are (?:now )?(?:at|in|outside)|pull up at|make it to)"
    r"|(?:brings|leads) you (?:to|into|right up to))\s+(?:the\s+)?",
    re.I,
)
OBSERVE = re.compile(r"^(?:i\s+)?(?:look|peer|scan|inspect|examine|observe|watch|listen|read)\b", re.I)
OPEN_LETTER = re.compile(r"\b(?:open(?:ed|s|ing)?|tear(?:s|ing)?|unseal(?:ed|s|ing)?|break(?:s|ing)?|unfold(?:s|ed|ing)?)[^.!?]{0,70}\b(?:letter|envelope|seal)\b|\b(?:letter|envelope)\b[^.!?]{0,50}\b(?:torn|unsealed|open)\b", re.I)
FAILED_OPEN = re.compile(r"\b(?:can't|cannot|couldn't|fail\w* to|unable to)\s+(?:open|tear|break|unseal)\b|\b(?:seal|letter|envelope)\s+(?:holds|won't budge)\b", re.I)
RESEAL = re.compile(r"\bre[- ]?seal(?:s|ed|ing)?\b|\b(?:appl(?:y|ies)|press(?:es)?)\b[^.!?]{0,60}\b(?:wax|new seal)\b", re.I)
LETTER_REFERENCE = re.compile(r"\b(?:letter|envelope|note)\b", re.I)
LETTER_HOVER = re.compile(
    r"\bhover(?:s|ed|ing)?\s+(?:just\s+)?(?:over|above)\s+(?:the |your )?"
    r"(?:(?:sealed|unsealed|open) )?(?:letter|envelope)\b", re.I,
)
LETTER_ON_TABLE = re.compile(
    r"\b(?:the |your )(?:(?:sealed|unsealed|open) )?(?:letter|envelope) "
    r"(?:is |still |lies |rests |sits )*on the table\b", re.I,
)
LETTER_SHOWN = re.compile(
    r"\b(?:letter|envelope)\b[^.!?]{0,25}\b(?:in your hands?|you hold(?: out| up)?)\b"
    r"|\byou (?:hold (?:out|up)|show (?:her|him|them)) (?:the |your )?(?:letter|envelope)\b",
    re.I,
)
LETTER_OPENED = re.compile(
    r"(?:^|[.!?]\s+|\bas )you (?:\w+ly )?(?:(?:tear open|open|unseal) (?:the |your )?(?:sealed )?(?:letter|envelope)"
    r"|(?:break|crack) (?:the |its )?(?:wax )?seal)\b", re.I,
)
LETTER_MESSAGE = re.compile(r"(?im)(?:^#+\s*Message on the Letter:|\b(?:the letter|it) reads:)\s*")
LETTER_HANDOFF = re.compile(
    r"\byou (?:\w+ly )?(?:drop|hand|give|pass|return) (?:back )?(?:the (?:sealed |unsealed )?(?:letter|envelope|note)|it)\b"
    r"|\b(?:takes|snatches|pulls|plucks)\b[^.!?]{0,60}\b(?:(?:from|out of) your (?:hands?|pocket|grasp)|from you)\b",
    re.I,
)


def outdated_letter_placement(sentence: str) -> bool:
    return bool(LETTER_ON_TABLE.search(sentence) or LETTER_HOVER.search(sentence) and not LETTER_SHOWN.search(sentence))


def letter_placement_conflicts(text: str) -> bool:
    return any(outdated_letter_placement(sentence) for sentence in re.split(r"(?<=[.!?])\s+|\n+", text))


def letter_released(action: str, narration: str) -> bool:
    for clause in re.split(r"[,.!?;]", narration):
        refers_to_letter = LETTER_REFERENCE.search(clause) or (
            LETTER_REFERENCE.search(action) and re.search(r"\bit\b", clause, re.I)
        )
        if refers_to_letter and (RELEASE.search(clause) or LETTER_HANDOFF.search(clause)):
            return True
    return False


def current_letter_context(text: str) -> str:
    """Keep old poses in the transcript and out of the current-scene projection."""
    return " ".join(
        sentence for sentence in re.split(r"(?<=[.!?])\s+|\n+", text)
        if not outdated_letter_placement(sentence)
    ).strip()


def letter_message(narration: str) -> str | None:
    if match := LETTER_MESSAGE.search(narration):
        message = narration[match.end():].split("\n\n", 1)[0].strip().strip("*_\"'“”")
        return message[:2000] or None
    return None


def travel_target(action: str) -> str:
    match = TRAVEL_ACTION.search(action)
    if not match:
        return ""
    destination = re.split(r"\b(?:and|then|where|to find|with)\b", match["place"], maxsplit=1, flags=re.I)[0]
    return item_name_key(destination)


def travel_arrival(action: str, narration: str) -> str | None:
    """Recover a narrated arrival when the GM omitted the scene field."""
    destination = travel_target(action)
    if not destination:
        return None
    canonical = destination.removeprefix("old ")
    place = r"(?P<place>(?:old\s+)?" + re.escape(canonical) + r")\b"
    for cue in (ARRIVAL_CUE.pattern, r"(?:^|[.!?]\s+)at\s+(?:the\s+)?"):
        if arrived := re.search(cue + place, narration, re.I):
            return (destination if destination != canonical else arrived["place"]).title()
    if arrived := re.search(place + r"\s+(?:stands|rises) (?:directly |right )?before you\b", narration, re.I):
        return (destination if destination != canonical else arrived["place"]).title()
    return None


def upgrade_story(story: Story, origin: str, transcript: Iterable[tuple[str, str]]) -> Story:
    """Repair definite arrivals and pickups that predated reconciliation."""
    letter = next((entry for entry in story.entries if entry.kind == "object" and item_name_key(entry.name) == "letter"), None)
    scene = origin
    picked_up = False
    for action, narration in transcript:
        scene = travel_arrival(action, narration) or scene
        if letter:
            if narrated_pickup(letter, action, narration, aliases=("envelope", "note")):
                picked_up = True
            elif RELEASE.search(narration) and re.search(r"\b(?:letter|envelope|note)\b", narration, re.I):
                picked_up = False
    if item_name_key(story.scene) == item_name_key(origin):
        story.scene = scene
    for entry in story.entries:
        if entry.kind in {"character", "object"} and entry.at_scene is None:
            entry.at_scene = origin
    if letter and picked_up:
        letter.location = "player"
    return story


def repair_last_table_pickup(story: Story, transcript: Iterable[tuple[str, str]]) -> None:
    """Recover a missed pickup without replacing later custody."""
    letter = next((entry for entry in story.entries if entry.kind == "object" and item_name_key(entry.name) == "letter"), None)
    if letter is None or letter.location != "on the table" or (
        letter.at_scene and item_name_key(letter.at_scene) != "last table"
    ):
        return
    missed_pickup = False
    for action, narration in transcript:
        if (PICKUP_REACH.search(narration) or COMPLETED_HANDOFF.search(narration)) and narrated_pickup(
            letter, action, narration, aliases=("envelope", "note")
        ):
            missed_pickup = True
        elif letter_released(action, narration):
            missed_pickup = False
    if missed_pickup:
        letter.location = "player"


def restore_letter_reading(story: Story, transcript: Iterable[tuple[str, str]]) -> None:
    letter = next((entry for entry in story.possessions if item_name_key(entry.name) == "letter"), None)
    if letter is None:
        return
    seal = letter.status
    for action, narration in transcript:
        if LETTER_REFERENCE.search(action) and LETTER_OPENED.search(narration) and not FAILED_OPEN.search(narration):
            seal = "open"
            if message := letter_message(narration):
                letter.detail = message
        elif LETTER_REFERENCE.search(action) and RESEAL.search(action) and RESEAL.search(narration):
            seal = "sealed"
    letter.status = seal
    for index, entry in enumerate(story.entries):
        if entry.kind == "character" and entry.detail:
            detail = current_letter_context(entry.detail)
            if detail != entry.detail:
                story.entries[index] = entry.model_copy(update={"detail": detail or None})


def restore_last_table_opening(story: Story, transcript: Iterable[tuple[str, str]]) -> None:
    """Recover events from saves that predate a structured story record."""
    letter = next(entry for entry in story.entries if entry.kind == "object" and entry.name == "Letter")
    courier = next((entry for entry in story.entries if entry.kind == "character"
                    and item_name_key(entry.name) == "courier"), None)
    message_id = uuid5(NAMESPACE_URL, "lichen:last_table:letter_message")
    for action, reply in transcript:
        if (OPEN_LETTER.search(action) and not OBSERVE.match(action) and OPEN_LETTER.search(reply)
                and not FAILED_OPEN.search(reply)):
            letter.status = "open"
            if (message := letter_message(reply)) and not any(entry.entry_id == message_id for entry in story.entries):
                story.entries.append(StoryEntry(kind="fact", name="Letter’s message", detail=message, entry_id=message_id))
        elif not OBSERVE.match(action) and RESEAL.search(action) and RESEAL.search(reply):
            letter.status = "sealed"
        if courier and not OBSERVE.match(action) and named_departure(courier.name, reply):
            courier.status = "away"
            courier.detail = "The courier left the tavern."
