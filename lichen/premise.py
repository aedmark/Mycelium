"""Seed the objects and passages a player's premise puts in the opening scene.

The opening draft decides what a premise-owned room holds, and two runs of the same
premise produced different rooms. A prop the premise hands over therefore has to enter
the saved state even when the draft omits it, and it has to enter as an addressable
object rather than a note, so a narrated handoff can carry a custody change.

Extraction is deliberately narrow. A prop counts only when a placement verb puts it in
the scene, which keeps scenery ("rain hammers the glass") and body parts out.
"""

import re
from dataclasses import dataclass
from uuid import uuid4

from mycelium.adventure_snapshot import Label

from .cartographer import BLOCKED, Room, label_parts
from .inventory import Item, item_name_key
from .story import Story, StoryEntry


# Verbs that put a physical thing somewhere. A premise that merely names an object
# ("a lantern hangs by the door") stays the draft's business.
PLACEMENT_VERB = (
    r"(?:sets?|slides?|pushes?|shoves?|hands?|gives?|gave|offers?|places?|placed|"
    r"tucks?|drops?|leaves?|left|holds? out|presents?|shows?|puts?|put|brings?|brought|"
    r"carries|clutches?|grips?|slides? over)"
)
PHRASE = re.compile(
    rf"\b{PLACEMENT_VERB}\s+(?:(?:me|you|us)\s+)?(?P<phrase>[^.!?;]{{1,60}})", re.I,
)
DETERMINER = re.compile(r"^(?:a|an|the|another|this|that|his|her|their|its|my|your)\s+", re.I)
# A placement starts at the first spatial preposition after the noun.
PLACE_SPLIT = re.compile(
    r"\s+(on|in|between|under|beside|near|behind|by|at|inside|within|across|against|over|through)\s+(.+)$",
    re.I,
)
# A second preposition ends the placement: "on the table between us" is "on the table".
SECOND_PLACE = re.compile(
    r"\s+(?:on|in|between|under|beside|near|behind|by|at|inside|within|across|against|over|through)\s+",
    re.I,
)
# These describe the path a prop travelled, not where it now sits.
PATH_PREPOSITION = {"through", "across", "over", "around"}
# A promise inside dialogue places nothing: "I'll leave the key under the mat."
QUOTED = re.compile(r'"[^"]*"|“[^”]*”|(?<!\w)\x27[^\x27\n]+\x27(?=\s|[,.!?]|$)')
# "Nobody has come through the north door" describes an unused passage, not a route.
NEGATED = re.compile(
    r"\b(?:nobody|no one|none|nothing|never|not|hasn't|haven't|hadn't|didn't|isn't|wasn't|without)\b",
    re.I,
)
TRAILING_CLAUSE = re.compile(r"[,\s]+(?:and|but|then|while|when|as|which|who)\b.*$", re.I)
# A hand, a gaze, or a breath is not a takeable prop.
NOT_A_PROP = {
    "hand", "hands", "arm", "arms", "shoulder", "shoulders", "eye", "eyes", "head",
    "face", "gaze", "attention", "voice", "word", "words", "breath", "step", "smile",
    "silence", "mind", "look", "looks", "foot", "feet", "lap", "knee", "knees",
}
MAX_PROP_WORDS = 4

PASSAGE = re.compile(
    r"\b(?:(?P<qualifier>back|front|side|kitchen|cellar|street|garden|stable|service|yard)\s+)?"
    r"(?P<feature>doorways?|doors?|gates?|gateway|stairwells?|staircases?|stairs|archways?|hatches?|hatch"
    r"|passages?|hallways?|corridors?)\b",
    re.I,
)
COMPASS = {
    "north": "NORTH", "south": "SOUTH", "east": "EAST", "west": "WEST",
    "upstairs": "UP", "up": "UP", "downstairs": "DOWN", "down": "DOWN", "out": "OUT",
}
# A passage with no stated compass heading leads where that feature usually leads.
FEATURE_DIRECTION = {
    "stairs": "DOWN", "staircase": "DOWN", "stairwell": "DOWN", "hatch": "DOWN",
}


@dataclass(frozen=True)
class PremiseObject:
    name: str
    placement: str | None = None


@dataclass(frozen=True)
class PremisePassage:
    name: Label
    direction: str
    feature: str


def _sentences(text: str) -> list[str]:
    return [sentence for sentence in re.split(r"(?<=[.!?])\s+|\n+", text) if sentence.strip()]


def _plain(sentence: str) -> str:
    return QUOTED.sub(" ", sentence)


def _clauses(sentence: str) -> list[str]:
    # "She hands me a key and puts a hand on my shoulder" hides two props in one sentence.
    return [clause for clause in re.split(r"[,\s]*\b(?:and|then)\b[,\s]*", sentence) if clause.strip()]


def _label(text: str) -> str:
    return text.strip().strip(" .,:;\"'“”‘’").strip()[:96]


def _name(text: str) -> str:
    label = _label(text)
    return label[:1].upper() + label[1:] if label else label


def _placement(preposition: str, rest: str) -> str | None:
    if preposition.casefold() in PATH_PREPOSITION:
        return None
    rest = TRAILING_CLAUSE.sub("", rest).strip(" ,.;:")
    if second := SECOND_PLACE.search(rest):
        rest = rest[:second.start()]
    return _label(f"{preposition} {rest}") or None


def premise_objects(text: str) -> list[PremiseObject]:
    props: dict[str, PremiseObject] = {}
    for sentence in _sentences(text):
        for clause in _clauses(_plain(sentence)):
            for match in PHRASE.finditer(clause):
                phrase = DETERMINER.sub("", match["phrase"].strip())
                placement = None
                if split := PLACE_SPLIT.search(phrase):
                    phrase, placement = phrase[:split.start()], _placement(split[1], split[2])
                words = [word for word in re.split(r"\s+", phrase) if word]
                if not words or len(words) > MAX_PROP_WORDS:
                    continue
                if re.sub(r"[^a-z]", "", words[-1].casefold()) in NOT_A_PROP:
                    continue
                name = _name(" ".join(words))
                if not name or not any(char.isalpha() for char in name):
                    continue
                key = item_name_key(name)
                if key not in props:
                    props[key] = PremiseObject(name=name, placement=placement)
    return list(props.values())


def premise_passages(text: str) -> list[PremisePassage]:
    passages: dict[str, PremisePassage] = {}
    for sentence in _sentences(text):
        for clause in _clauses(_plain(sentence)):
            if NEGATED.search(clause):
                continue
            heading = next((direction for word, direction in COMPASS.items()
                            if re.search(rf"\b{word}\b", clause, re.I)), None)
            for match in PASSAGE.finditer(clause):
                feature = match["feature"].casefold()
                name = _label(
                    " ".join(part for part in (match["qualifier"], match["feature"]) if part).capitalize()
                )
                key = item_name_key(name)
                if not name or key in passages:
                    continue
                direction = heading or FEATURE_DIRECTION.get(feature.rstrip("s"), "OUT")
                passages[key] = PremisePassage(name=name, direction=direction, feature=feature)
    return list(passages.values())


def seed_room(room: Room | None, premise: str) -> bool:
    """Guarantee the opening room carries what the premise places in it.

    Returns whether the room changed, so the caller can show the seeded scene rather
    than the narration that left the prop out.
    """
    if room is None or not premise.strip():
        return False
    changed = False
    items = {item_name_key(item.name) for item in room.items}
    points = {item_name_key(label_parts(point)[0]) for point in room.visible_points()}
    for prop in premise_objects(premise):
        key = item_name_key(prop.name)
        if key in items or key in points or key in room.blocked_items:
            continue
        if prop.placement and BLOCKED.search(prop.placement):
            # Behind a lock or lid the prop is scenery until the player opens it.
            room.blocked_items.add(key)
            room.points_of_interest.append(f"{prop.name} ({prop.placement})")
        else:
            room.items.append(Item(name=prop.name, description=prop.placement or ""))
            room.discovered_items.add(key)
        items.add(key)
        changed = True
    for passage in premise_passages(premise):
        key = item_name_key(passage.name)
        if key not in points:
            room.points_of_interest.append(passage.name)
            points.add(key)
            changed = True
        if passage.direction not in room.exits and passage.direction not in room.uncharted_exits:
            room.uncharted_exits.add(passage.direction)
            changed = True
    return changed


def _fact_placement(fact: StoryEntry, prop: PremiseObject) -> str | None:
    body = label_parts(fact.name)[0]
    key = item_name_key(prop.name)
    if item_name_key(body).startswith(key + " "):
        # The premise's prop was stored as a note such as "Sealed letter between us".
        return _label(body[len(prop.name):]) or None
    return _label(label_parts(fact.name)[1]) or None


def seed_story(story: Story, premise: str) -> Story:
    """Make each premise prop an addressable object in the opening story.

    A note that already names the prop is promoted instead of duplicated, so the GM
    keeps one entity and gains an o-reference and a custody field for it.
    """
    props = premise_objects(premise)
    if not props:
        return story
    entries = list(story.entries)
    objects = {item_name_key(entry.name) for entry in entries if entry.kind == "object"}
    facts = [entry for entry in entries if entry.kind == "fact"]
    changed = False
    for prop in props:
        key = item_name_key(prop.name)
        if key in objects:
            continue
        fact = next((entry for entry in facts
                     if item_name_key(label_parts(entry.name)[0]) == key
                     or item_name_key(label_parts(entry.name)[0]).startswith(key + " ")), None)
        entry = StoryEntry(
            kind="object", name=prop.name,
            location=prop.placement or (_fact_placement(fact, prop) if fact else None),
            detail=fact.detail if fact else None,
            at_scene=story.scene,
            entry_id=fact.entry_id if fact else uuid4(),
        )
        if fact is not None:
            entries[entries.index(fact)] = entry
            facts.remove(fact)
        else:
            entries.append(entry)
        objects.add(key)
        changed = True
    return story.model_copy(update={"entries": entries}) if changed else story
