import re
from dataclasses import dataclass, field
from typing import List, Dict, Optional

from .inventory import Item, item_name_key
from .turn import Character, CharacterDraft, RoomDraft


OPPOSITE = {
    "NORTH": "SOUTH", "SOUTH": "NORTH", "EAST": "WEST", "WEST": "EAST",
    "NORTHEAST": "SOUTHWEST", "SOUTHWEST": "NORTHEAST",
    "NORTHWEST": "SOUTHEAST", "SOUTHEAST": "NORTHWEST",
    "UP": "DOWN", "DOWN": "UP", "OUT": "IN", "IN": "OUT",
}
LOOSE = re.compile(
    r"(?:on\s+(?:(?:the|a|an)\s+)?(?:table|floor|ground|desk|shelf|counter|bench)|next to [\w -]+)\.?$",
    re.IGNORECASE,
)
BLOCKED = re.compile(
    r"\b(?:inside|behind|within)\b|\bin\s+(?:(?:the|a|an)\s+)?"
    r"(?:(?:locked|sealed|closed)\s+)?(?:case|cabinet|crate|box|chest)\b",
    re.IGNORECASE,
)
PLACEMENT_START = re.compile(
    r"\s+(?:(?:is|lies|rests|sits|stands)\s+)?(?P<location>(?:on|next to|inside|behind|within|in)\s+)",
    re.I,
)


def label_parts(label: str) -> tuple[str, str]:
    name, parenthesis, location = label.partition("(")
    if parenthesis:
        detail, _, trailing = location.partition(")")
        return name.strip(), (detail.rstrip(". ") + trailing).strip()
    if placement := PLACEMENT_START.search(label):
        location = label[placement.start("location"):].strip()
        if LOOSE.fullmatch(location) or BLOCKED.search(location):
            return label[:placement.start()].strip(), location
    return label.rstrip(".").strip(), ""

# Item lists sometimes arrive as sentences, with the placement after the noun.
ITEM_PLACEMENT = re.compile(
    r"\s+(?:is|lies|rests|sits|hangs|stands)\s+"
    r"(?=(?:on|under|beneath|inside|behind|within|in|beside|by|against|near)\b)", re.I,
)
PICKED_UP = re.compile(r"\s*[(*_]*picked up[)*_.!]*\s*$", re.I)


def item_parts(label: str) -> tuple[str, str]:
    if "(" in label:
        return label_parts(label)
    if placement := ITEM_PLACEMENT.search(label):
        return label[:placement.start()].strip(), label[placement.end():].rstrip(".")
    return label_parts(label)


def merge_points(points: list[str]) -> list[str]:
    by_feature = {}
    for point in points:
        name, _ = label_parts(point)
        # A trailing descriptive clause can change while the named feature stays in place.
        subject = re.split(r",\s+(?=where\b|which\b|covered\b|with\b|leading\b|lined\b)", name, maxsplit=1, flags=re.I)[0]
        by_feature[item_name_key(subject)] = point
    return list(by_feature.values())


def empty_item(label: str) -> bool:
    return label.strip().rstrip(".").casefold() in {"none", "none visible", "no items", "no items visible", "nothing visible"}


# Narrators asked for null here often write "cellar unexplored". Kept as a name, it is one no later turn arrives at.
NOT_A_NAME = re.compile(r"\b(?:unexplored|unknown|uncharted|unmapped)\b", re.I)


@dataclass
class Room:
    slug: str
    name: str
    description: str
    points_of_interest: List[str] = field(default_factory=list)
    exits: Dict[str, str] = field(default_factory=dict)  # direction -> target_slug
    items: List[Item] = field(default_factory=list)
    confirmed_exits: Dict[str, str] = field(default_factory=dict)
    discovered_items: set[str] = field(default_factory=set)
    blocked_items: set[str] = field(default_factory=set)
    uncharted_exits: set[str] = field(default_factory=set)
    characters: list[Character] = field(default_factory=list)

    def with_character_updates(self, drafts: list[CharacterDraft]) -> list[Character]:
        characters = {character.character_id: character for character in self.characters}
        updated = set()
        for draft in drafts:
            existing = characters.get(draft.character_id)
            if draft.character_id is not None and existing is None:
                raise ValueError("Use a character ID from this room.")
            key = item_name_key(draft.name)
            for character in characters.values():
                if item_name_key(character.name) == key and character.character_id != draft.character_id:
                    if draft.character_id is not None:
                        raise ValueError("Keep established characters distinct.")
                    existing = character
                    break
            if existing:
                if existing.character_id in updated:
                    raise ValueError("Update each character at most once per turn.")
                character = Character(draft.name, draft.description or existing.description, existing.character_id)
            else:
                character = Character(draft.name, draft.description)
            characters[character.character_id] = character
            updated.add(character.character_id)
        return list(characters.values())

    def available_items(self) -> list[Item]:
        # An Items heading alone cannot override a specific barrier in the room.
        blocked = {
            item_name_key(name)
            for name, location in map(item_parts, self.points_of_interest)
            if BLOCKED.search(location)
        }
        return [item for item in self.items if item_name_key(item.name) not in blocked | self.blocked_items]

    def blocks_item(self, name: str) -> bool:
        key = item_name_key(name)
        return key in self.blocked_items or any(
            item_name_key(subject) == key and BLOCKED.search(location)
            for subject, location in map(item_parts, self.visible_points())
        )

    def visible_description(self) -> str:
        missing = self.discovered_items - {item_name_key(item.name) for item in self.items}
        if not missing:
            return self.description
        names = "|".join(re.escape(name) for name in sorted(missing) if name)
        if not names:
            return self.description
        placement = re.compile(
            rf"^\s*(?:you (?:see|notice|spot)\s+)?(?:(?:a|an|the)\s+)?(?:{names})\s+"
            r"(?:(?:is|lies|rests|sits|hangs|stands)\s+)?"
            r"(?:on|under|inside|in|beside|by|from|against)\s+",
            re.IGNORECASE,
        )
        lines = re.split(r"(?<=[.!?])\s+", self.description)
        kept = [line for line in lines if not placement.match(line)]
        return " ".join(kept) if len(kept) != len(lines) else self.description

    def visible_points(self) -> list[str]:
        missing = self.discovered_items - {item_name_key(item.name) for item in self.items}
        return [point for point in self.points_of_interest if item_name_key(label_parts(point)[0]) not in missing]

class Cartographer:
    """
    Parses spatial descriptions from the LLM and maps them into graph nodes.
    Expects format:
    **[Room Name]**
    Description...
    **Points of Interest:**
    - point
    **Items:**
    - item name
    **Exits:**
    - North to [Room Name]
    """
    def __init__(self):
        self.world_map: Dict[str, Room] = {}
        self.current_room: Optional[str] = None
        self.pending_exit: tuple[str, str] | None = None

    def _slugify(self, text: str) -> str:
        return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_')

    def proposed_room(self, draft: RoomDraft) -> Room:
        slug = self._slugify(draft.name)
        if not slug:
            raise ValueError("Provide a room name with a usable identifier.")
        points = [point for point in draft.points_of_interest if any(char.isalnum() for char in point)]
        room = Room(slug, draft.name, draft.description, points)
        for exit in draft.exits:
            if exit.direction in room.exits or exit.direction in room.uncharted_exits:
                raise ValueError("Provide each exit direction once.")
            if exit.destination is None or NOT_A_NAME.search(exit.destination):
                room.uncharted_exits.add(exit.direction)
                continue
            target = self._slugify(exit.destination)
            if not target:
                raise ValueError("Provide a usable destination name or null for an uncharted exit.")
            room.exits[exit.direction] = target

        names = set()
        for item in draft.items:
            key = item_name_key(item.name)
            if key in names or empty_item(item.name) or PICKED_UP.search(item.name):
                raise ValueError("List distinct physical items by name.")
            names.add(key)
            if not item.reachable or BLOCKED.search(item.placement):
                room.blocked_items.add(key)
                room.points_of_interest.append(f"{item.name} ({item.placement})")
            else:
                room.items.append(Item(name=item.name, description=item.placement))
        return room

    def read_room(self, llm_output: str) -> Optional[Room]:
        sections = list(re.finditer(
            r"^[ \t]*\*\*(Points of Interest|Items|Exits):\*\*[ \t]*\r?$",
            llm_output, re.IGNORECASE | re.MULTILINE,
        ))
        intro = llm_output[:sections[0].start()] if sections else llm_output
        title = re.search(r"^[ \t]*\*\*\[([^\]\r\n]+)\]\*\*[ \t]*(?:\r?\n|$)", intro, re.MULTILINE)
        if title:
            name = title[1].strip()
            description = intro[title.end():].strip()
        else:
            # A narrator can greet the player before introducing a room in prose.
            if len({section[1].casefold() for section in sections}) < 2:
                return None
            heading = re.match(r"\s*\*\*([^*\[\]\r\n]+)\*\*[ \t]*(?:\r?\n|$)", intro)
            body = intro[heading.end():] if heading else intro
            introduction = re.search(
                r"\byou (?:find yourself|are|arrive) (?:now )?(?:in|at|inside) (?:the )?\*\*([^*\r\n]+)\*\*",
                body, re.IGNORECASE,
            )
            if introduction:
                name = introduction[1].strip()
            elif heading and not heading[1].endswith(("!", "?")):
                name = heading[1].strip()
            else:
                return None
            description = body.strip()

        slug = self._slugify(name)
        if not slug:
            return None

        bullets: dict[str, list[str]] = {}
        for index, section in enumerate(sections):
            end = sections[index + 1].start() if index + 1 < len(sections) else len(llm_output)
            lines = llm_output[section.end():end].strip().splitlines()
            labels = bullets.setdefault(section[1].casefold(), [])
            for line in lines:
                match = re.match(r"\s*-\s+(.+)", line)
                if not match:
                    break
                labels.append(match[1].strip().replace("**", ""))

        pois = bullets.get("points of interest", [])
        exits = {}
        for label in bullets.get("exits", []):
            direction, _, route = label.partition(" ")
            direction = direction.rstrip(",:").upper()
            if direction not in OPPOSITE:
                continue
            target = re.search(r"\[([^\]]+)\]", route) or re.search(r"\bto\s+(.+)", route, re.I)
            if target and (target_slug := self._slugify(target[1])):
                exits[direction] = target_slug

        items = []
        known_items = set()
        for label in bullets.get("items", []):
            if empty_item(label) or PICKED_UP.search(label):
                continue
            item_name, location = item_parts(label)
            key = item_name_key(item_name)
            if BLOCKED.search(location):
                pois.append(label)
            elif key and key not in known_items and len(item_name) <= 96 and len(items) < 32:
                if LOOSE.fullmatch(location):
                    pois.append(label)
                items.append(Item(name=item_name, description=label if label != item_name else ""))
                known_items.add(key)

        pois.sort(key=lambda point: bool(BLOCKED.search(label_parts(point)[1])))
        known_items = {item_name_key(item.name) for item in items}
        for point in pois:
            item_name, location = label_parts(point)
            key = item_name_key(item_name)
            if key and key not in known_items and len(item_name) <= 96 and len(items) < 32 and LOOSE.fullmatch(location):
                items.append(Item(name=item_name, description=point))
                known_items.add(key)

        return Room(slug=slug, name=name, description=description,
                    points_of_interest=pois, exits=exits, items=items)

    def record_room(self, room: Room, action: str = "") -> Room | None:
        if self.pending_exit:
            origin, direction = self.pending_exit
            if direction in self.world_map[origin].uncharted_exits:
                if room.slug == origin:
                    return None
            elif room.slug != self.current_room:
                return None
        existing = self.world_map.get(room.slug)
        if existing is not None:
            # A fresh description can add discoveries. Replacing a feature needs a
            # physical action directed at the feature or its recorded placement.
            changed = re.fullmatch(
                r"(?:i\s+)?(?:open|unlock|close|break|cut|scrape|wipe|clean|paint|move|push|pull)"
                r"\s+(?:the\s+|a\s+|an\s+)?([\w -]+)[.!]?", action.strip(), re.I,
            )
            protected = [
                point for point in existing.points_of_interest
                if not changed or not re.search(r"\b" + re.escape(changed[1].strip()) + r"\b", point, re.I)
            ]
            existing.points_of_interest = merge_points(existing.points_of_interest + room.points_of_interest + protected)
            existing.exits = {**room.exits, **existing.exits, **existing.confirmed_exits}
            existing.uncharted_exits = (existing.uncharted_exits | room.uncharted_exits) - existing.exits.keys()
            existing.description = existing.description or room.description
            existing.blocked_items.update(room.blocked_items)
            # Omission is a change in narration. A successful take is what removes an item placement.
            for item in room.items:
                key = item_name_key(item.name)
                if key not in existing.discovered_items and len(existing.discovered_items) < 32:
                    existing.discovered_items.add(key)
                    existing.items.append(item)
            room = existing
        else:
            room.points_of_interest = merge_points(room.points_of_interest)
            room.discovered_items = {item_name_key(item.name) for item in room.items}
            self.world_map[room.slug] = room

        self.current_room = room.slug
        if self.pending_exit:
            origin, direction = self.pending_exit
            self.confirm_traversal(origin, direction, room.slug)
            self.pending_exit = None
        return room

    def parse_room(self, llm_output: str) -> Optional[Room]:
        room = self.read_room(llm_output)
        return self.record_room(room) if room is not None else None

    def confirm_traversal(self, origin: str, direction: str, target: str) -> None:
        start = self.world_map[origin]
        start.uncharted_exits.discard(direction)
        start.confirmed_exits[direction] = start.exits[direction] = target
        reverse = OPPOSITE.get(direction)
        if reverse and target != origin:
            destination = self.world_map[target]
            destination.uncharted_exits.discard(reverse)
            destination.exits[reverse] = destination.confirmed_exits.setdefault(reverse, origin)

    def get_room(self, slug: str | None) -> Optional[Room]:
        return self.world_map.get(slug) if slug is not None else None
