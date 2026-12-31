"""Apply Free Adventure object outcomes to the saved scene by identity."""

import re
from collections.abc import Collection, Iterable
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
PLAYER_LOCATION = re.compile(
    r"^(?:player(?:[’']s (?:inventory|possession))?|with (?:the player|you)"
    r"|(?:tucked )?(?:(?:in|into|inside) )?(?:your|my|(?:the )?player[’']s) "
    r"(?:inventory|possession|(?:[a-z]+ )?pockets?|bags?|satchels?|(?:[a-z]+ )?(?:hands?|palm|fist|grip|grasp)|pack|jacket|coat)"
    r"|in (?:pocket|hand|inventory))$",
    re.I,
)
QUOTED = re.compile(r"“[^”]*”|\"[^\"]*\"")
# Null, as a narrator sometimes writes it out.
BLANK = {"none", "null", "unknown"}
# Words that carry no evidence when a new value is looked for in the prose.
FILLER = set("and are for from has her his its now onto the their them this that was with you your".split())
HOLDING = re.compile(
    r"\b(?:take|took|grab|snatch|pocket|hold|held|clutch|grip|lift|pick|pluck|tuck|stow|stuff|slip|accept|receive|"
    r"hand|give|gave|pass|press|offer|keep|kept|carry|carries)\w*\b", re.I,
)
IN_YOUR_HANDS = re.compile(
    r"\byour (?:\w+ )?(?:hands?|arms?|palms?|fingers|fist|grip|grasp|pockets?|coat|jacket|pack|bag|satchel)\b", re.I,
)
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


def plain(value: str | None) -> str:
    """A recorded value as words, so tags, quotes, and capitals do not make a copy look different."""
    text = re.sub(r"\[\[\s*(?:\w+\s*:)?(?:[^\[\]|]*\|)?|\]\]", " ", value or "")
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def copied(before: str | None, expected: str | None, recorded: str | None) -> bool:
    """The narrator reported the value on record, exactly or as the shortened text it was shown."""
    said = plain(before)
    if before == expected or (said not in BLANK and said or "") == plain(expected):
        return True
    return len(said) >= 24 and said in plain(recorded)


def names_object(text: str, name: str) -> bool:
    """Whether the text speaks of an object at all, by its last word and in the plural too."""
    last = item_name_key(name).rsplit(maxsplit=1)[-1]
    return bool(re.search(rf"(?<!\w){re.escape(last)}(?:e?s)?(?!\w)", text, re.I))


def points_at(text: str, name: str) -> bool:
    """A stricter reading of the last word, so that "you watch the door" is not about the pocket watch."""
    key = item_name_key(name)
    last = re.escape(key.rsplit(maxsplit=1)[-1])
    return mentions_object(text, name) or bool(
        re.search(rf"\b(?:the|your|a|an|his|her|their|its|this|that)\W+{last}(?!\w)", text, re.I)
    )


def shown_beside(narration: str, name: str, value: str, *, holder: bool = False) -> bool:
    """Whether the prose gives the object this value: most of its words, where the object is named or just after.
    A holder has to be shown holding, because people also look at things and stand beside them."""
    wanted = [word for word in re.findall(r"[^\W\d_]{3,}", value.casefold()) if word not in FILLER]
    sentences = re.split(r"(?<=[.!?])\s+|\n+", narration)
    for index, sentence in enumerate(sentences):
        if names_object(sentence, name):
            near = " ".join(sentences[index:index + 2])
            # "open" is shown by "opens" and "opened", "cracked" by "cracks".
            found = sum(bool(re.search(rf"\b{re.escape(word[:max(4, len(word) - 2)])}", near, re.I)) for word in wanted)
            # A pocket watch does not pocket anything.
            unnamed = re.sub(re.escape(item_name_key(name)), " ", near, flags=re.I)
            if wanted and 2 * found >= len(wanted) and (not holder or HOLDING.search(unnamed)):
                return True
    return False


def shown_with_player(narration: str, name: str) -> bool:
    """Whether the prose puts the object in the player's hands: by name in one sentence, or as "it" in the next."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", narration)
    unmentioned = not names_object(narration, name)
    for index, sentence in enumerate(sentences):
        unnamed = re.sub(re.escape(item_name_key(name)), " ", sentence, flags=re.I)
        in_hand = (re.search(r"\byou\b", unnamed, re.I) and HOLDING.search(unnamed)) or IN_YOUR_HANDS.search(unnamed)
        meant = names_object(sentence, name) or (
            re.search(r"\b(?:it|them|this)\b", sentence, re.I)
            and (unmentioned or index and names_object(sentences[index - 1], name))
        )
        if in_hand and meant:
            return True
    return False


def settles_despite_before(
    change: ObjectChange, entry: "StoryEntry", expected: str | None, references: dict[str, "StoryEntry"],
    narration: str, action: str,
) -> bool:
    """Decide a change whose `before` is not the recorded value. True applies it, False leaves the record alone.

    The recorded value is already known, so a wrong copy costs nothing by itself. It is still a warning: a narrator
    that describes another state is often writing about another object, such as a gate's lock under the watch's
    reference. The prose decides which it was.
    """
    if not (names_object(narration, entry.name) or names_object(action, entry.name)):
        return False
    if change.field == "custody":
        value = change.after
        holder = references.get(value)
        if named := holder or references.get(value.removeprefix("in ")):
            value = named.name.rsplit(maxsplit=1)[-1]
        held = entry.location == "player" or is_packed(entry.location)
        if value != "player" and not held and shown_beside(narration, entry.name, value, holder=bool(holder)):
            return True
        if entry.location is None or value == "player":
            # A pickup the prose completes is recorded from the prose itself.
            return False
        # Who holds a thing is what the next turns build on, so an unproven move goes back to the narrator.
        raise ValueError(f"{change.target} custody is {expected!r}. Copy the current value into before.")
    if change.field == "detail":
        # A detail can hold a document's words. Only a narrator that has read them may write over them.
        return entry.detail is None and names_object(narration, entry.name)
    if entry.status is None and (points_at(narration, entry.name) or points_at(action, entry.name)):
        # Nothing is on record to be contradicted, and the prose is about this object.
        return True
    return shown_beside(narration, entry.name, change.after)


def object_named(target: str, references: dict[str, "StoryEntry"]) -> "StoryEntry | None":
    if entry := references.get(target):
        return entry if entry.kind == "object" else None
    named = [entry for entry in references.values()
             if entry.kind == "object" and item_name_key(entry.name) == item_name_key(target)]
    return named[0] if len(named) == 1 else None


def settled_custody(after: str, references: dict[str, "StoryEntry"]) -> str:
    """The recorded form of a holder the narrator put in words: "your coat pocket", "with the watchman"."""
    if PLAYER_LOCATION.fullmatch(after):
        return "player"
    name = item_name_key(re.sub(r"^(?:with|held by)\s+", "", after, flags=re.I))
    holders = [ref for ref, entry in references.items() if entry.kind == "character"
               and name in {item_name_key(entry.name), item_name_key(entry.known_as or entry.name)}]
    return holders[0] if len(holders) == 1 else after


def apply_object_changes(
    entries: dict[UUID, "StoryEntry"], changes: list[ObjectChange], scene: str, turn: int,
    narration: str = "", action: str = "", new: Collection[UUID] = (),
) -> list[ObjectEvent]:
    references = entity_references(entries.values())
    told = QUOTED.sub(" ", narration)
    events = []
    for change in changes:
        referenced = object_named(change.target, references)
        if referenced is None:
            # Nothing on record answers to this, so there is nothing it could change.
            continue
        old = entries[referenced.entry_id]
        if old.location == "unavailable":
            if not names_object(narration, old.name):
                continue
            raise ValueError(f"{old.name} is {old.status} and cannot change again.")
        if change.field == "custody":
            change = change.model_copy(update={"after": settled_custody(change.after, references)})
        field = ENTRY_FIELD[change.field]
        before = getattr(old, field)
        expected = before
        if change.field == "custody":
            expected = custody_for_prompt(before, references)
        elif change.field == "detail":
            expected = detail_before(before)
        if expected is not None and plain(change.after) == plain(expected):
            # The narrator confirms what is already so, such as marking an open letter open.
            continue
        # An object introduced on this turn has no earlier value to have been copied from.
        introduced = old.entry_id in new and names_object(narration, old.name)
        if not introduced and not copied(change.before, expected, before) and not settles_despite_before(
            change, old, expected, references, narration, action,
        ):
            continue
        if change.field != "custody" and expected is None and not introduced and not (
            points_at(narration, old.name) or points_at(action, old.name)
        ):
            # Null matches an empty record whatever the narrator had in mind, so the prose has to be about this object.
            continue
        if (change.field == "custody" and change.after == "player" and not names_object(action, old.name)
                and not shown_with_player(told, old.name)):
            # The player did not ask for this, and the prose never puts it in their hands.
            continue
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
            continue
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
