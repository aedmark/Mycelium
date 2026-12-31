"""What the page can show of a scene, and the words a click on it types (P13-07).

The picture is put together only from what the world already records: an item, a feature, a person or an exit. No model
is asked, and nothing is read out of the narration, where "the lantern is gone" would still name a lantern. A thing with
no drawing stays in the list beside the picture, and a place that fits no backdrop gets a plain title card.

Every click is a command the player could have typed, sent the same way, so there is one set of rules and not two.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .cartographer import BLOCKED, Room, label_parts
from .commands import EMPTY_CONTAINER, UNPACK_FROM
from .inventory import Item, item_name_key
from .story_objects import NPC_LOCATION

if TYPE_CHECKING:
    from .engine import LichenEngine
    from .story import Story, StoryEntry

# The last word of a place's name says what it is: a "Garden Shed" is a shed.
BACKDROPS = {
    "indoors": """room hall hallway tavern inn pub kitchen library office chamber attic loft shop store workshop study
        bedroom corridor passage lobby foyer church chapel cabin cottage house hut shed barn parlor parlour pantry gallery
        museum theatre theater school classroom bathroom ward infirmary laboratory lab bar cafe diner restaurant booth
        forge smithy stable vestibule stairwell landing lounge salon archive studio bakery waystation""",
    "stone": "cave cavern grotto tunnel crypt tomb dungeon mine catacomb catacombs cellar vault sewer cistern burrow",
    "outdoors": """street road lane alley alleyway avenue square plaza courtyard yard field meadow path trail clearing hill
        hillside market marketplace village roof rooftop terrace garden crossroads plain plains moor moorland valley
        graveyard cemetery wasteland desert""",
    "woods": "forest woods woodland grove thicket jungle",
    "water": "shore beach dock docks harbor harbour pier quay riverbank lakeside lakeshore coast seashore jetty wharf",
}
_BACKDROP = {word: backdrop for backdrop, words in BACKDROPS.items() for word in words.split()}

# What each noun is drawn as. One noun, one honest shape: words with a second meaning ("board", "bar", "box") are left out.
DRAWINGS = {
    # Against the wall
    "window": "window windows porthole shutter shutters", "door": "door doors doorway", "shelf": "shelf shelves bookshelf bookcase",
    "frame": "painting portrait poster notice sign signboard plaque", "clock": "clock", "stairs": "stairs stairwell staircase stairway steps",
    # On the floor
    "table": "table counter desk workbench", "chair": "chair chairs stool stools", "crate": "crate crates chest", "barrel": "barrel barrels cask",
    "statue": "statue idol", "bed": "bed cot", "hearth": "fireplace hearth", "fire": "campfire bonfire", "lever": "lever levers",
    "tree": "tree trees oak pine willow", "well": "well fountain", "lantern": "lantern lanterns lamp",
    # Small enough to carry
    "key": "key keys", "letter": "letter envelope", "paper": "paper papers note page parchment scroll map ticket timetable dispatch",
    "book": "book journal diary ledger tome", "flask": "flask canteen", "bottle": "bottle vial potion", "compass": "compass",
    "coin": "coin coins", "knife": "knife dagger", "sword": "sword", "rope": "rope", "candle": "candle candles", "cup": "mug cup tankard goblet",
    "bag": "satchel bag pack backpack pouch sack", "ring": "ring", "gem": "gem jewel ruby emerald sapphire", "bell": "bell",
    "hammer": "hammer",
}
_DRAWING = {word: art for art, words in DRAWINGS.items() for word in words.split()}

# A label can name a thing in order to say it is not there, or is only a likeness of one.
_NOT_THERE = re.compile(
    r"\b(?:no|not|without|missing|absent|gone|stolen|vanished|former|removed|painted|picture|drawing|sketch|carving|outline|"
    r"shadow|reflection|smell|scent|sound|echo|trace|traces|remains|ruins|ashes|rumou?r|memory)\b", re.I,
)
# A plain figure would be wrong for these.
_NOT_A_FIGURE = re.compile(
    r"\b(?:cat|dog|hound|wolf|fox|horse|mule|rat|mouse|raven|crow|owl|bird|parrot|spider|snake|serpent|dragon|bear|fish|insect|"
    r"creature|beast|monster|ghost|spirit|voice|robot|machine|golem|automaton|statue|swarm|crowd|shape|shadow|presence|tree)s?\b", re.I,
)
# On record, but out of sight: in a belt, behind a curtain. "In the corner" is still in plain view.
_OUT_OF_SIGHT = re.compile(
    r"^(?:in|inside|within|behind|under|underneath|beneath|held|with|tucked|hidden|worn|buried)\b"
    r"(?!\s+(?:the\s+)?(?:corner|middle|cent(?:er|re)|open|room|mud|grass|snow|dust|puddle)\b)", re.I,
)
# Where a thing's own name ends and its placement or description begins.
_NAME_ENDS = re.compile(
    r"\s+(?:on|in|at|near|by|beside|behind|under|beneath|above|over|along|against|to|from|with|without|that|which|where|leading|"
    r"of|is|are|covered|marked|inside|within|between|across)\b|[,;:(—–]|\s-\s|\.(?:\s|$)", re.I,
)
_YOU_ARE_IN = re.compile(
    r"\byou(?:['’]re| are| stand| find yourself| arrive| step| emerge)\b[^.!?]{0,40}?\b(?:in|inside|into|on|onto|at)\s+(?:a|an|the)\s+([^.!?]+)", re.I,
)
_LIES_ON = re.compile(r"^on\b.*\b(table|counter|desk|workbench)\.?$", re.I)
_NIGHT = re.compile(r"\b(?:night|midnight|moonlight|moonlit|starlight|starlit)\b", re.I)
_RAIN = re.compile(r"\b(?:rain (?:falls|pours|lashes|beats|patters|drums)|raining|downpour|in the rain)\b", re.I)

# The Lantern Station's own two rooms are drawn by hand (lichen/static/scenes.js). Any other place is put together.
DRAWN = {"lantern_station", "lower_platform"}
LAST_TABLE = "The Last Table"


def short_name(label: str) -> str:
    """The thing itself: "Ticket window (a lamp burns beside the shutter)" is a "Ticket window"."""
    end = _NAME_ENDS.search(label.strip())
    name = label.strip()[:end.start()] if end and end.start() else label.strip()
    return re.sub(r"^(?:a|an|the)\s+", "", name.strip(" .*\"“”"), flags=re.I)


def drawing(label: str) -> str | None:
    """How a thing is drawn, by the last word of its name, or None when there is no honest shape for it."""
    if _NOT_THERE.search(label):
        return None
    words = re.findall(r"[a-z]+", short_name(label).casefold())
    return _DRAWING.get(words[-1]) if words else None


def backdrop(name: str, description: str = "") -> str | None:
    """The kind of place, from its name or from "you are in a ...". Anything vaguer gets a title card."""
    said = _YOU_ARE_IN.search(description)
    for phrase in (name, said[1] if said else ""):
        words = re.findall(r"[a-z]+", re.split(r"\s+of\s+", phrase.casefold())[0] if phrase is name else short_name(phrase).casefold())
        for word in reversed(words):
            if word in _BACKDROP:
                return _BACKDROP[word]
    return None


def _spoken(name: str) -> str:
    """A name as it reads in the middle of a sentence. "Ticket window" loses its capital; "Brass Key" and "Mara" keep theirs."""
    first, _, rest = name.partition(" ")
    return first.lower() + " " + rest if rest and rest == rest.lower() and first[1:] == first[1:].lower() else name


def _plain(words: str) -> bool:
    """Whether typed words reach the command they name. "Salt and pepper" would be read as two actions."""
    return len(words.split()) <= 6 and "?" not in words and not re.search(r"\b(?:and|then|or)\b", words, re.I) \
        and not UNPACK_FROM.fullmatch(words) and not EMPTY_CONTAINER.fullmatch(words)


def take_words(name: str) -> str:
    bare = re.sub(r"^(?:a|an|the)\s+", "", name, flags=re.I)
    said = f"Take the {bare}"
    return said if _plain(said) else f"/take {name}"


def _room_things(room: Room, carried: set[str]) -> list[dict]:
    things = [
        {"kind": "item", "name": item.name, "at": item.description or None, "do": take_words(item.name),
         "art": None if _OUT_OF_SIGHT.search(item.description or "") else drawing(item.name)}
        for item in room.available_items()
    ]
    items = {item_name_key(item.name) for item in room.available_items()}
    for point in room.visible_points():
        name = short_name(point)
        # A narrator now and then lists what is in the player's pockets as if it stood in the room.
        if not name or {item_name_key(name), item_name_key(label_parts(point)[0])} & (items | carried):
            continue
        # "Letter" beside the item "Sealed Letter" is the same letter.
        if any(item.endswith(f" {item_name_key(name)}") for item in items):
            continue
        # What is shut inside something is on record, but nobody can see it.
        thing, where = label_parts(point)
        hidden = room.blocks_item(thing) or BLOCKED.search(where) or _OUT_OF_SIGHT.search(where)
        art = None if hidden else drawing(point)
        things.append({"kind": "feature", "name": name, "art": art, "do": f"Inspect the {_spoken(name)}"})
    things += _surfaces(things)
    # A bare "Doors" beside a "Heavy oak door" may be the very same one, so only the fuller name is drawn.
    for thing in things:
        if thing["kind"] == "feature" and " " not in thing["name"] \
                and any(other["art"] == thing["art"] and " " in other["name"] for other in things):
            thing["art"] = None
    things += [_person(person.name, person.description, person.name) for person in room.characters]
    return things


def _surfaces(things: list[dict]) -> list[dict]:
    """The table something is said to lie on, when nothing else names it. Without it the letter would lie on the floor."""
    named = {words[-1] for thing in things if (words := thing["name"].casefold().split())}
    said = dict.fromkeys(found[1].casefold() for thing in things if (found := _LIES_ON.search(thing.get("at") or "")))
    return [{"kind": "feature", "name": word.capitalize(), "art": "table", "do": f"Inspect the {word}"}
            for word in said if word not in named]


def _person(name: str, about: str | None, address: str) -> dict:
    figure = not _NOT_A_FIGURE.search(f"{name} {about or ''}")
    return {"kind": "person", "name": name, "art": "person" if figure else None, "do": f"Talk to {address}"}


def _story_things(story: "Story") -> list[dict]:
    things = []
    for entry in story.nearby("object"):
        where = entry.location or ""
        seen = not (where.startswith(NPC_LOCATION) or entry.status == "hidden" or _OUT_OF_SIGHT.search(where))
        things.append({
            "kind": "item", "name": entry.name,
            "art": drawing(entry.name) if seen else None, "at": entry.location,
            "do": f"Examine the {_spoken(short_name(entry.name))}",
        })
    things += _surfaces(things)
    for entry in story.nearby("character"):
        # Until they give a name, the entry is what they are: "Courier" is spoken to as "the courier".
        address = entry.known_as or (entry.name if entry.name.casefold().startswith("the ") else f"the {entry.name.lower()}")
        things.append(_person(entry.known_as or entry.name, entry.detail, address))
    return things


def stage(engine: "LichenEngine") -> dict | None:
    """The scene as the page shows it: a picture's ingredients, the things in reach, and the ways out."""
    if engine.mode is None:
        return None
    room = engine.cartographer.get_room(engine.cartographer.current_room)
    if engine.story is not None:
        name = engine.story.scene
        opening = room.description if room and item_name_key(room.name) == item_name_key(name) else ""
        # The ready-made opening is set in a tavern, which its name does not say.
        setting = "indoors" if engine.seeded_opening and name == LAST_TABLE else backdrop(name, opening)
        return {"name": name, "drawn": None, "setting": setting, "night": bool(_NIGHT.search(f"{name} {opening}")),
                "rain": False, "lamp": False, "things": _story_things(engine.story), "ways": []}
    if room is None:
        return {"name": "Uncharted", "drawn": None, "setting": None, "night": False, "rain": False, "lamp": False, "things": [], "ways": []}
    description = room.visible_description()
    drawn = room.slug if engine.mode == "text" and engine.seeded_opening and room.slug in DRAWN else None
    ways = [{"way": way, "do": f"Go {way.lower()}",
             "to": target.name if (target := engine.cartographer.get_room(room.exits.get(way))) else None}
            for way in [*room.exits, *sorted(room.uncharted_exits)]]
    return {
        "name": room.name, "drawn": drawn, "setting": backdrop(room.name, description),
        "night": bool(_NIGHT.search(f"{room.name} {description}")), "rain": bool(_RAIN.search(description)),
        # The drawn station's lamp is lit for as long as its window is said to have one burning.
        "lamp": any(re.search(r"\b(?:lamp|lantern)\b[^.]*\b(?:burn|lit|glow)", point, re.I) for point in room.visible_points()),
        "things": _room_things(room, {item_name_key(item.name) for item in engine.inventory.inventory}), "ways": ways,
    }


def _choices(name: str, contents: list[str], others: list[str]) -> list[dict]:
    bare = re.sub(r"^(?:a|an|the)\s+", "", name, flags=re.I)
    return [
        {"say": "Look at it", "do": f"Inspect the {bare}"},
        {"say": "Put it down", "do": f"Drop the {bare}"},
        *({"say": f"Take out {held}", "do": f"Take the {held} from the {bare}"} for held in contents),
        # Only into something already used as a bag. The first time is the player's own idea, and typed.
        *({"say": f"Put it in {other}", "do": f"Put the {bare} in the {other}"} for other in others if not contents),
    ]


def pockets(carried: list[tuple[str, list[str]]]) -> list[dict]:
    """What is carried, what each thing holds, and what can be done with it."""
    return [
        {"name": name, "contents": contents, "art": drawing(name),
         "choices": _choices(name, contents, [other for other, held in carried if held and other != name])}
        for name, contents in carried
    ]


def carried_items(items: list[Item]) -> list[tuple[str, list[str]]]:
    return [(item.name, [held.name for held in item.contents]) for item in items]


def carried_entries(story: "Story") -> list[tuple[str, list[str]]]:
    return [(entry.name, [held.name for held in story.contents(entry)]) for entry in story.possessions]
