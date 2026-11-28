"""Apply Free Adventure object outcomes to the saved scene by identity."""

import re
from collections.abc import Iterable
from hashlib import sha256
from typing import Literal, TYPE_CHECKING
from uuid import UUID

from pydantic import Field, TypeAdapter

from mycelium.adventure_snapshot import Label
from .inventory import item_name_key
from .turn import Description, TurnRecord

if TYPE_CHECKING:
    from .story import StoryEntry


ObjectField = Literal["custody", "condition", "detail"]
ENTRY_FIELD = {"custody": "location", "condition": "status", "detail": "detail"}
REF = re.compile(r"[oc]\d+")
NPC_LOCATION = "holder:"
# Custody inside a carried container names its holder by identity, not by label.
CONTAINER_LOCATION = "in:"
CONTAINER_REF = re.compile(r"in ([oc]\d+)\Z")
SHORT_VALUE = TypeAdapter(Label)
DETAIL_WINDOW = 240
CONDITION_VERB = (
    r"(?:open(?:s|ed)?|clos(?:e|es|ed)|unseal(?:s|ed)?|reseal(?:s|ed)?|"
    r"(?:un)?lock(?:s|ed)?|breaks?|broke|crack(?:s|ed)?|shatter(?:s|ed)?|"
    r"snap(?:s|ped)?|dents?|dented|bend(?:s|ing)?|bent|tear(?:s)?|tore|"
    r"extinguish(?:es|ed)?|repair(?:s|ed)?|lights?|lit)"
)


class ObjectChange(TurnRecord):
    target: Label
    field: ObjectField
    before: Description | None
    after: Description


class ObjectEvent(TurnRecord):
    turn: int = Field(ge=1)
    object_id: UUID
    field: ObjectField
    before: Description | None
    after: Description


def entity_references(entries: Iterable["StoryEntry"]) -> dict[str, "StoryEntry"]:
    counts = {"object": 0, "character": 0}
    references = {}
    for entry in entries:
        if entry.kind in counts:
            counts[entry.kind] += 1
            references[f"{entry.kind[0]}{counts[entry.kind]}"] = entry
    return references


def container_custody(container: "StoryEntry") -> str:
    return CONTAINER_LOCATION + str(container.entry_id)


def is_packed(location: str | None) -> bool:
    """A packed object is carried in a container, so it is not loose in the scene."""
    return bool(location and location.startswith(CONTAINER_LOCATION))


def custody_for_prompt(location: str | None, references: dict[str, "StoryEntry"]) -> str | None:
    if location and location.startswith(NPC_LOCATION):
        holder_id = location.removeprefix(NPC_LOCATION)
        return next((ref for ref, entry in references.items() if str(entry.entry_id) == holder_id), location)
    if is_packed(location):
        # "in o3" is what the narrator copies back into before when it unpacks.
        holder_id = location.removeprefix(CONTAINER_LOCATION)
        holder = next((ref for ref, entry in references.items() if str(entry.entry_id) == holder_id), None)
        return f"in {holder}" if holder else None
    return location


def custody_for_player(location: str | None, entries: Iterable["StoryEntry"]) -> str | None:
    if location and location.startswith(NPC_LOCATION):
        holder_id = location.removeprefix(NPC_LOCATION)
        holder = next((entry.name for entry in entries if str(entry.entry_id) == holder_id), None)
        return f"with {holder}" if holder else None
    if is_packed(location):
        holder_id = location.removeprefix(CONTAINER_LOCATION)
        holder = next((entry.name for entry in entries if str(entry.entry_id) == holder_id), None)
        return f"in {holder}" if holder else None
    return location


def current_object_scene(entry: "StoryEntry", entries: Iterable["StoryEntry"]) -> str | None:
    if entry.location and entry.location.startswith(NPC_LOCATION):
        holder_id = entry.location.removeprefix(NPC_LOCATION)
        holder = next((person for person in entries if str(person.entry_id) == holder_id), None)
        return (holder.at_scene or entry.at_scene) if holder and holder.status == "present" else None
    return entry.at_scene


def object_is_nearby(entry: "StoryEntry", entries: Iterable["StoryEntry"], scene: str) -> bool:
    if entry.location == "unavailable":
        return False
    if entry.location == "player":
        return True
    at_scene = current_object_scene(entry, entries)
    if not at_scene:
        return not (entry.location and entry.location.startswith(NPC_LOCATION))
    return item_name_key(at_scene) == item_name_key(scene)


def detail_before(detail: str | None) -> str | None:
    if detail and len(detail) > DETAIL_WINDOW:
        return "note:" + sha256(detail.encode("utf-8")).hexdigest()[:12]
    return detail


def apply_object_changes(
    entries: dict[UUID, "StoryEntry"], changes: list[ObjectChange], scene: str, turn: int,
) -> list[ObjectEvent]:
    references = entity_references(entries.values())
    events = []
    for change in changes:
        referenced = references.get(change.target)
        if referenced is None or referenced.kind != "object":
            raise ValueError(f"Use an object reference from Current entities. Unknown object {change.target}.")
        old = entries[referenced.entry_id]
        if old.location == "unavailable":
            raise ValueError(f"{old.name} is {old.status} and cannot change again.")
        field = ENTRY_FIELD[change.field]
        before = getattr(old, field)
        expected = before
        if change.field == "custody":
            expected = custody_for_prompt(before, references)
        elif change.field == "detail":
            expected = detail_before(before)
        if change.field == "condition" and expected is not None and change.after.strip().casefold() == expected.strip().casefold():
            # Skip redundant no-op condition confirmations (e.g. marking an already-'open' object 'open').
            continue
        if expected != change.before:
            raise ValueError(f"{change.target} {change.field} is {expected!r}. Copy the current value into before.")
        after = change.after
        fields = {}
        if change.field == "custody":
            after = SHORT_VALUE.validate_python(after)
            if holder := references.get(after):
                holder = entries[holder.entry_id]
                if holder.kind != "character" or holder.status != "present" or (
                    holder.at_scene and item_name_key(holder.at_scene) != item_name_key(scene)
                ):
                    raise ValueError("Use a present character as the new holder.")
                after = NPC_LOCATION + str(holder.entry_id)
            elif packed := CONTAINER_REF.fullmatch(after):
                container = references.get(packed[1])
                if container is None or container.kind != "object" or container.location != "player":
                    raise ValueError("Pack into a container the player carries.")
                after = container_custody(container)
                fields["at_scene"] = None
            elif REF.fullmatch(after) or after.startswith(NPC_LOCATION) or is_packed(after):
                raise ValueError("Use a known character reference, player, or a physical placement.")
            fields["at_scene"] = scene if after != "player" else None
        elif change.field == "condition":
            after = SHORT_VALUE.validate_python(after)
        if before == after:
            raise ValueError(f"{change.target} has the same {change.field}. Leave unchanged facts out of object_changes.")
        entries[old.entry_id] = old.model_copy(update={field: after, **fields})
        events.append(ObjectEvent(
            turn=turn, object_id=old.entry_id, field=change.field, before=before, after=after,
        ))
    return events


def object_outcomes(events: Iterable[ObjectEvent], entries: list["StoryEntry"], narration: str) -> list[str]:
    names = {entry.entry_id: entry.name for entry in entries}
    lines = []
    for event in events:
        name = names[event.object_id]
        if event.field == "custody":
            place = custody_for_player(event.after, entries)
            if place == "unavailable":
                continue
            lines.append(f"Added to inventory: {name}" if place == "player" else f"{name} is now {place}.")
        elif event.field == "condition":
            lines.append(f"{name} is now {event.after}.")
        elif event.after not in narration:
            lines.append(f"{name}: {event.after}")
    return lines


def mentions_object(text: str, name: str) -> bool:
    return bool(re.search(rf"(?<!\w){re.escape(item_name_key(name))}(?!\w)", text, re.I))


def without_prior_object_state(text: str, names: Iterable[str]) -> str:
    return " ".join(
        sentence for sentence in re.split(r"(?<=[.!?])\s+|\n+", text)
        if not any(mentions_object(sentence, name) for name in names)
    ).strip()


def conflicts_with_held_object(text: str, name: str) -> bool:
    item = rf"\b(?:the |your )?(?:[\w-]+ )?{re.escape(item_name_key(name))}\b"
    surface = re.compile(item + r"\s+(?:is |still |lies |rests |sits )*on (?:the|a) \w+", re.I)
    hover = re.compile(r"\bhover(?:s|ed|ing)?\s+(?:just\s+)?(?:over|above)\s+" + item, re.I)
    shown = re.compile(item + r"\s+(?:in your hands?|you hold(?: out| up)?)\b", re.I)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        if surface.search(sentence) or hover.search(sentence) and not shown.search(sentence):
            return True
    return False


def claims_condition(text: str, name: str, value: str) -> bool:
    item = rf"\b{re.escape(item_name_key(name))}\b"
    condition = rf"\b{re.escape(value)}\b"
    return bool(re.search(
        rf"\b(?:the|your)\s+{condition}\s+{item}|{item}\s+(?:is|remains|still looks)\s+{condition}", text, re.I,
    ))


def describes_condition_change(text: str, names: Iterable[str]) -> bool:
    noun = "(?:" + "|".join(re.escape(name) for name in names) + ")"
    return bool(re.search(
        rf"\b(?:you (?:\w+ly )?{CONDITION_VERB} (?:the |your )?{noun}"
        rf"|{noun} (?:suddenly )?{CONDITION_VERB})\b", text, re.I,
    ))
