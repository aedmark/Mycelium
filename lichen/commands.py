import re
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from pydantic import ValidationError

from mycelium.adventure_snapshot import (
    AdventureSnapshot, SnapshotExit, SnapshotItem, SnapshotPickup, SnapshotRoom,
)
from .inventory import CONTAINER_SLOTS, GordonKnot, Item, item_name_key
from .cartographer import BLOCKED, OPPOSITE, Cartographer, Room, label_parts
from .story import Story, StoryEntry
from .story_objects import container_custody
from .turn import HandoffDraft, PendingTransfer


def snapshot_item(item: Item) -> SnapshotItem:
    """Project a carried item and, if it is a container, the items it holds."""
    return SnapshotItem(
        id=item.item_id, name=item.name,
        contents=tuple(snapshot_item(held) for held in item.contents),
    )


DIRECTIONS = {
    **{direction.casefold(): direction for direction in OPPOSITE},
    "n": "NORTH", "s": "SOUTH", "e": "EAST", "w": "WEST",
    "ne": "NORTHEAST", "se": "SOUTHEAST", "nw": "NORTHWEST", "sw": "SOUTHWEST",
    "u": "UP", "d": "DOWN",
}
ROOM_QUESTIONS = {"where am i", "where am i now", "what room am i in"}
INVENTORY_QUESTIONS = {"what am i carrying", "what's in my inventory", "what is in my inventory"}
PICKUP_QUESTIONS = {"what did i pick up", "what did i just pick up", "what did i take", "what did i take last"}
HINT_QUESTIONS = {"what can i do", "what can i do next", "what should i do next", "give me a hint"}
ACCEPT_OFFER = {"yes", "yes please", "yes, please", "sure", "take it", "i take it", "carry it"}
DECLINE_OFFER = {"no", "no thanks", "no, thanks", "leave it"}
BOLD_MENTION = re.compile(r"(?<!\*)\*\*([^*\r\n]{1,96})\*\*(?!\*)")
# Packing and unpacking are custody changes inside what the player already carries.
PACK_INTO = re.compile(
    r"^(?:i\s+)?(?:put|pack|stow|place|tuck)\s+(?P<item>.+?)\s+(?:in|into|inside)\s+"
    r"(?P<container>.+?)[.!]?$",
    re.I,
)
UNPACK_FROM = re.compile(
    r"^(?:i\s+)?(?:take|remove|pull|tip|dig)\s+(?P<item>.+?)\s+(?:from|out of)\s+"
    r"(?P<container>.+?)[.!]?$",
    re.I,
)
EMPTY_CONTAINER = re.compile(r"^(?:i\s+)?(?:unpack|empty)\s+(?P<container>.+?)[.!]?$", re.I)
# Setting an item down puts it back in the room, with the surface in its placement.
PLACE_ON = re.compile(
    r"^(?:i\s+)?(?:put|place|set|lay|drop)\s+(?P<item>.+?)\s+(?:down\s+)?"
    r"(?P<where>on|onto|beside|under|next to)\s+(?P<surface>.+?)[.!]?$",
    re.I,
)
PLACE_DOWN = re.compile(r"^(?:i\s+)?(?:put|set|lay)\s+(?P<item>.+?)\s+down[.!]?$", re.I)
PLACE = re.compile(r"^(?:i\s+)?(?:drop|place)\s+(?P<item>.+?)[.!]?$", re.I)
PREPOSITION_IN_NAME = re.compile(
    r"\b(?:in|into|inside|on|onto|from|out of|under|behind|beside)\b", re.I
)

class CommandProcessor:
    """
    Parses and executes spatial/UI slash commands in Adventure Mode.
    """
    def __init__(self, inventory: GordonKnot, cartographer: Cartographer):
        self.inventory = inventory
        self.cartographer = cartographer
        self.offer: tuple[str, str] | None = None
        self.pending_transfer: PendingTransfer | None = None
        self.pickups: list[SnapshotPickup] = []
        self.registry: Dict[str, Callable] = {
            "inventory": self._cmd_inventory,
            "look": self._cmd_look,
            "go": self._cmd_go,
            "take": self._cmd_take,
            "inspect": self._cmd_inspect,
            "examine": self._cmd_inspect,
        }

    @property
    def last_pickup(self) -> SnapshotPickup | None:
        return self.pickups[-1] if self.pickups else None

    def scene(self) -> dict:
        room = self.cartographer.get_room(self.cartographer.current_room)
        return {
            "room": {
                "id": room.slug,
                "name": room.name,
                "description": room.visible_description(),
                "points_of_interest": room.visible_points(),
                "exits": room.exits,
                "confirmed_exits": room.confirmed_exits,
                "uncharted_exits": sorted(room.uncharted_exits),
                "visible_items": [
                    {"id": str(item.item_id), "name": item.name}
                    for item in room.available_items()
                ],
                "characters": [
                    {"id": str(character.character_id), "name": character.name, "description": character.description}
                    for character in room.characters
                ],
            } if room else None,
            "unmapped_destination": self.cartographer.current_room if room is None else None,
            "pending_exit": self.cartographer.pending_exit,
            "inventory": [
                {
                    "id": str(item.item_id), "name": item.name,
                    "contents": [
                        {"id": str(held.item_id), "name": held.name} for held in item.contents
                    ],
                }
                for item in self.inventory.inventory
            ],
            "last_pickup": self.last_pickup.model_dump(mode="json") if self.last_pickup else None,
            "pending_transfer": (
                self.pending_transfer.model_dump(mode="json") if self.pending_transfer else None
            ),
        }

    def untracked_mentions(self, narration: str) -> list[str]:
        """Return candidates for review. Emphasis alone never establishes an entity."""
        names = ["Points of Interest", "Items", "Exits", "Characters", "Inventory"]
        names.extend(item.name for item in self.inventory.inventory)
        names.extend(pickup.item.name for pickup in self.pickups)
        if self.pending_transfer:
            names.append(self.pending_transfer.item.name)
        for room in self.cartographer.world_map.values():
            names.append(room.name)
            names.extend(target.replace("_", " ") for target in room.exits.values())
            names.extend(person.name for person in room.characters)
            names.extend(item.name for item in room.items)
            names.extend(label_parts(point)[0] for point in room.visible_points())
            names.extend(room.blocked_items)

        known = {item_name_key(name) for name in names}
        candidates = {}
        for match in BOLD_MENTION.finditer(narration):
            mention = match[1].strip(" []:,.!?")
            key = item_name_key(mention)
            if key and key not in known and any(char.isalnum() for char in key):
                candidates.setdefault(key, mention)
        return list(candidates.values())[:8]

    def snapshot(self) -> AdventureSnapshot | None:
        room = self.cartographer.get_room(self.cartographer.current_room)
        if room is None:
            return None
        return AdventureSnapshot(
            version=1,
            source="lichen",
            captured_at=datetime.now(timezone.utc),
            room=SnapshotRoom(id=room.slug, name=room.name),
            exits=tuple(SnapshotExit(direction=direction, target=target) for direction, target in room.exits.items()),
            visible_items=tuple(snapshot_item(item) for item in room.available_items()),
            inventory=tuple(snapshot_item(item) for item in self.inventory.inventory),
            last_pickup=self.last_pickup,
        )

    def offer_item(self, name: str) -> str:
        room = self.cartographer.get_room(self.cartographer.current_room)
        if room is None:
            return "The handoff needs a mapped location."
        self.offer = (room.slug, name)
        return f"Would you like to carry the {name} as an item?"

    def accept_offer(self, name: str) -> str:
        room = self.cartographer.get_room(self.cartographer.current_room)
        if room is None:
            return "The handoff needs a mapped location."
        if self._room_items(room, name) or any(
            item_name_key(label_parts(point)[0]) == item_name_key(name) and BLOCKED.search(label_parts(point)[1])
            for point in room.visible_points()
        ):
            return self._cmd_take(["take", name])
        if self.inventory.has(name):
            return f"You're already carrying the {name}."
        return self._acquire(room, Item(name=name, description=""))

    def prepare_transfer(self, room: Room, draft: HandoffDraft) -> PendingTransfer:
        if draft.item_id is not None and draft.new_item_name is None:
            for item in room.available_items():
                if item.item_id == draft.item_id:
                    return PendingTransfer(
                        room_id=room.slug, item=snapshot_item(item), from_room=True
                    )
            raise ValueError("The offered item ID is not available in the current room.")
        if draft.item_id is not None or draft.new_item_name is None:
            raise ValueError("Provide a known item ID or a newly introduced item name.")
        name = draft.new_item_name
        if (self.inventory.has(name) or room.blocks_item(name) or self._room_items(room, name)
                or item_name_key(name) in room.discovered_items):
            raise ValueError("The proposed new item conflicts with an established item.")
        item = Item(name=name, description="")
        return PendingTransfer(
            room_id=room.slug, item=SnapshotItem(id=item.item_id, name=name), from_room=False
        )

    @staticmethod
    def explicitly_accepts(text: str, name: str) -> bool:
        return bool(re.fullmatch(
            r"(?:i )?(?:accept|take|pick up|put on|wear|carry) (?:the |a |his |her |their )?"
            + re.escape(item_name_key(name)) + r"[.!]?", text, re.I,
        ))

    def accept_transfer(self, transfer: PendingTransfer) -> str:
        room = self.cartographer.get_room(self.cartographer.current_room)
        if room is None or room.slug != transfer.room_id or room.blocks_item(transfer.item.name):
            return "That item is no longer within reach."
        if transfer.from_room:
            for item in room.available_items():
                if item.item_id == transfer.item.id:
                    return self._acquire(room, item)
            return "That item is no longer within reach."
        if (self.inventory.has(transfer.item.name) or self._room_items(room, transfer.item.name)
                or item_name_key(transfer.item.name) in room.discovered_items):
            return "That offer no longer matches the scene."
        return self._acquire(room, Item(
            item_id=transfer.item.id, name=transfer.item.name, description=""
        ))

    def execute(self, text: str) -> Optional[str]:
        if self.pending_transfer:
            answer = text.casefold().strip(" .!?")
            transfer = self.pending_transfer
            if answer in INVENTORY_QUESTIONS or answer in {"inventory", "/inventory", "check my pockets"}:
                return self.inventory.render_block()
            if transfer.room_id == self.cartographer.current_room:
                if answer in ACCEPT_OFFER or self.explicitly_accepts(text, transfer.item.name):
                    self.pending_transfer = None
                    return self.accept_transfer(transfer)
                if answer in DECLINE_OFFER:
                    self.pending_transfer = None
                    return f"You leave the {transfer.item.name} where it is."
        if self.offer:
            origin, name = self.offer
            answer = text.casefold().strip(" .!?")
            if answer in INVENTORY_QUESTIONS or answer in {"inventory", "/inventory", "check my pockets"}:
                return self.inventory.render_block()
            self.offer = None
            if origin == self.cartographer.current_room:
                if answer in ACCEPT_OFFER:
                    return self.accept_offer(name)
                if answer in DECLINE_OFFER:
                    return f"You leave the {name} where it is."
        explicit = text.startswith("/")
        if explicit:
            parts = text[1:].strip().split()
        else:
            question = " ".join(text.casefold().replace("’", "'").split()).rstrip(" ?.!")
            if answer := self._answer_world(question):
                return answer
            if packed := self._container_action(text):
                return packed
            if placed := self._placement_action(text):
                return placed
            action = re.sub(r"^i\s+", "", text.strip().rstrip(".!"), flags=re.I)
            action = re.sub(r"^(?:pick up|grab)\s+", "take ", action, flags=re.I)
            action = re.sub(r"^look at\s+", "inspect ", action, flags=re.I)
            if action.casefold() in {"check my pockets", "check my inventory"}:
                action = "inventory"
            if movement := re.fullmatch(r"(?:head|walk|go) (?:to the )?(\w+)", action, re.I):
                if movement[1].casefold() in DIRECTIONS:
                    action = "go " + movement[1]
            parts = action.split()
            # Bare commands cover standalone actions. Longer requests still reach the narrator.
            if not parts or "?" in text or any(word.casefold() in {"and", "then", "or"} for word in parts):
                return None
            cmd = parts[0].casefold()
            # Everyday expressions such as "I take a deep breath" belong to the narrator.
            if cmd == "take":
                room = self.cartographer.get_room(self.cartographer.current_room)
                target = " ".join(parts[1:])
                if room is None or not (
                    self._room_items(room, target)
                    or any(item_name_key(label_parts(point)[0]) == item_name_key(target) for point in room.visible_points())
                ):
                    if not text.casefold().startswith("take "):
                        return None
            if not (
                len(parts) == 1 and (cmd in DIRECTIONS or cmd in {"look", "inventory"})
                or cmd == "go" and len(parts) == 2 and parts[1].casefold() in DIRECTIONS
                or cmd in {"take", "inspect", "examine"} and 2 <= len(parts) <= 6
            ):
                return None
        if not parts:
            return "[System] Enter an adventure command."
            
        cmd = parts[0].lower()
        if cmd in self.registry:
            return self.registry[cmd](parts)
        
        # Check directional aliases
        if cmd in DIRECTIONS:
            return self._cmd_go(["go", DIRECTIONS[cmd]])
            
        return f"[System] Unknown command: {cmd}"

    def _container_action(self, text: str) -> str | None:
        if "?" in text or any(word.casefold() in {"and", "then", "or"} for word in text.split()):
            return None
        action = text.strip()
        if match := PACK_INTO.fullmatch(action):
            return self._pack_into(match["item"], match["container"])
        if match := UNPACK_FROM.fullmatch(action):
            return self._unpack_from(match["item"], match["container"])
        if match := EMPTY_CONTAINER.fullmatch(action):
            return self._unpack_all(match["container"])
        return None

    def _pack_into(self, item_name: str, container_name: str) -> str | None:
        container = self._container(container_name)
        if container is None:
            # A drawer, a crate, or someone else's pack belongs to the narrator.
            return None
        matches = self._carried_items(item_name)
        if len(matches) != 1:
            return f"[System] You aren't carrying {item_name.strip()}."
        item = matches[0]
        if refusal := self.pack_refusal(item, container):
            return f"[System] {refusal}"
        self.pack(item, container)
        return f"[System] You pack {item.name} in {container.name}."

    def _unpack_from(self, item_name: str, container_name: str) -> str | None:
        container = self._container(container_name)
        if container is None:
            return None
        if not container.contents:
            return f"[System] {container.name} is empty."
        matches = self._named(container.contents, item_name)
        if not matches:
            return f"[System] {item_name.strip()} isn't in {container.name}."
        item = matches[0]
        if refusal := self.unpack_refusal(container, item):
            return f"[System] {refusal}"
        self.unpack(item, container)
        return f"[System] You take {item.name} from {container.name}."

    def _unpack_all(self, container_name: str) -> str | None:
        container = self._container(container_name)
        if container is None:
            return None
        if not container.contents:
            return f"[System] {container.name} is empty."
        taken = []
        for item in list(container.contents):
            if self.unpack_refusal(container, item):
                break
            self.unpack(item, container)
            taken.append(item.name)
        if not taken:
            return "[System] You have no free hands for that."
        left = [item.name for item in container.contents]
        return (
            f"[System] You empty {container.name}: {', '.join(taken)}."
            + (f" {', '.join(left)} stays inside." if left else "")
        )

    def _placement_action(self, text: str) -> str | None:
        if "?" in text or any(word.casefold() in {"and", "then", "or"} for word in text.split()):
            return None
        action = text.strip()
        if match := PLACE_ON.fullmatch(action):
            return self._place(match["item"], f"{match['where']} {match['surface']}")
        if match := PLACE_DOWN.fullmatch(action):
            return self._place(match["item"], None)
        if match := PLACE.fullmatch(action):
            return self._place(match["item"], None)
        return None

    def _place(self, item_name: str, surface: str | None) -> str | None:
        room = self.cartographer.get_room(self.cartographer.current_room)
        if room is None or PREPOSITION_IN_NAME.search(item_name):
            # A phrase that names a preposition is a sentence for the narrator, not a placement.
            return None
        matches = self._carried_items(item_name)
        item = matches[0] if len(matches) == 1 else None
        if item is None:
            holder, held = next(
                ((carried, packed) for carried in self.inventory.inventory
                 for packed in self._named(carried.contents, item_name)),
                (None, None),
            )
            if holder is not None:
                return f"[System] {held.name} is in {holder.name}. Take it out first."
            return f"[System] You aren't carrying {item_name.strip()}."
        placement = (surface or "").strip() or "on the ground"
        item.description = placement
        self.inventory.inventory.remove(item)
        room.items.append(item)
        room.discovered_items.add(item_name_key(item.name))
        return f"[System] You set {item.name} down {placement}."

    def pack_refusal(self, item: Item, container: Item) -> str | None:
        """The one set of custody rules for typed commands and narrator proposals."""
        if item is container:
            return "A container cannot hold itself."
        if item.contents:
            return f"{item.name} holds something. Empty it first."
        if len(container.contents) >= CONTAINER_SLOTS:
            return f"{container.name} is full."
        return None

    def unpack_refusal(self, container: Item, item: Item) -> str | None:
        if len(self.inventory.inventory) >= self.inventory.max_slots:
            return "You have no free hands for that."
        return None

    def pack(self, item: Item, container: Item) -> None:
        """Move a carried item into a carried container after pack_refusal allows it."""
        self.inventory.inventory.remove(item)
        container.contents.append(item)
        if "container" not in container.traits:
            container.traits.append("container")

    def unpack(self, item: Item, container: Item) -> None:
        """Return a container's item to the player after unpack_refusal allows it."""
        container.contents.remove(item)
        self.inventory.acquire(item)

    def _answer_world(self, question: str) -> str | None:
        room = self.cartographer.get_room(self.cartographer.current_room)
        if question in ROOM_QUESTIONS:
            return f"You're in {room.name}." if room else "This room hasn't been mapped yet."
        if question in INVENTORY_QUESTIONS:
            items = ", ".join(self.inventory.list_items())
            return f"You're carrying {items}." if items else "You're not carrying anything."
        if question in PICKUP_QUESTIONS:
            pickup = self.last_pickup
            return f"You picked up {pickup.item.name} in {pickup.room.name}." if pickup else "You haven't picked anything up yet."
        if question in HINT_QUESTIONS and room:
            ideas = []
            if room.visible_points():
                ideas.append("look more closely at " + label_parts(room.visible_points()[0])[0].split(",")[0].rstrip("."))
            directions = [*room.exits, *sorted(room.uncharted_exits)]
            if directions:
                ideas.append("head " + directions[0].lower())
            return "You could " + " or ".join(ideas or ["explore your surroundings"]) + ", or try something of your own."
        if match := re.fullmatch(r"(?:what|which items?) did i (?:pick up|take) (?:in|from) (.+)", question):
            pickups = [pickup for pickup in self.pickups if item_name_key(pickup.room.name) == item_name_key(match[1])]
            if not pickups:
                return "There is no confirmed pickup recorded in that room."
            names = ", ".join(pickup.item.name for pickup in pickups)
            return f"You picked up {names} in {pickups[0].room.name}."
        if match := re.fullmatch(r"where did i (?:pick up|take) (.+)", question):
            # "the mug" answers from the pickup of "Chipped Enamel Mug".
            key = item_name_key(match[1])
            pickups = [pickup for pickup in self.pickups
                       if item_name_key(pickup.item.name) == key
                       or item_name_key(pickup.item.name).endswith(f" {key}")]
            if not pickups:
                return "There is no confirmed pickup recorded for that item."
            places = ", ".join(dict.fromkeys(pickup.room.name for pickup in pickups))
            return f"You picked up {pickups[-1].item.name} in {places}."
        return None

    def _cmd_inventory(self, parts: List[str]) -> str:
        return self.inventory.render_block()

    def _cmd_look(self, parts: List[str]) -> str | None:
        room_slug = self.cartographer.current_room
        if not room_slug:
            return None  # Let the narrator chart the starting room.
            
        room = self.cartographer.get_room(room_slug)
        if not room:
            return None  # The scene identifies the uncharted destination for the narrator.
            
        return self.describe_room(room)

    def describe_room(self, room: Room) -> str:
        out = f"**{room.name}**\n{room.visible_description()}\n"
        if points := room.visible_points():
            out += "Points of Interest:\n" + "\n".join(f"- {point}" for point in points) + "\n"
        if room.available_items():
            out += "Items:\n" + "\n".join(f"- {item.name}" for item in room.available_items()) + "\n"
        if room.exits or room.uncharted_exits:
            routes = [
                f"- {direction} to {destination.name if (destination := self.cartographer.get_room(target)) else target}"
                for direction, target in room.exits.items()
            ]
            routes.extend(f"- {direction} (unexplored)" for direction in sorted(room.uncharted_exits))
            out += "Exits:\n" + "\n".join(routes)
        return out

    def _cmd_inspect(self, parts: List[str]) -> str | None:
        if len(parts) < 2:
            return "[System] Inspect what?"
        room = self.cartographer.get_room(self.cartographer.current_room)
        matches = self._room_items(room, " ".join(parts[1:])) if room else []
        if not matches:
            # Scenery and characters can be examined without becoming inventory items.
            return None
        if len(matches) > 1:
            return "Which one do you mean? " + ", ".join(item.name for item in matches) + "."
        item, = matches
        return item.description or f"You can see {item.name} in {room.name}."

    def _cmd_go(self, parts: List[str]) -> str | None:
        if len(parts) < 2:
            return "[System] Go where? (for example, head north)"
            
        direction = DIRECTIONS.get(parts[1].casefold(), parts[1].upper())
        current_slug = self.cartographer.current_room
        if not current_slug:
            return "[System] You are nowhere."
            
        room = self.cartographer.get_room(current_slug)
        if room and direction in room.uncharted_exits:
            self.pending_transfer = None
            self.cartographer.pending_exit = (current_slug, direction)
            return None
        if room is None or direction not in room.exits:
            return f"[System] There is no exit to the {direction}."
            
        target_slug = room.exits[direction]
        self.pending_transfer = None
        destination = self.cartographer.get_room(target_slug)
        self.cartographer.current_room = target_slug
        if destination is None:
            self.cartographer.pending_exit = (current_slug, direction)
            return None  # The narrator charts the destination within this movement turn.
        self.cartographer.confirm_traversal(current_slug, direction, target_slug)
        return self.describe_room(destination)

    def _cmd_take(self, parts: List[str]) -> str:
        if len(parts) < 2:
            return "[System] Take what? (for example, take the brass key)"

        room = self.cartographer.get_room(self.cartographer.current_room)
        if room is None:
            return "[System] There is no mapped room to take items from."

        matches = self._room_items(room, " ".join(parts[1:]))
        if not matches:
            name = item_name_key(" ".join(parts[1:]))
            holder = next((carried for carried in self.inventory.inventory
                           if any(item_name_key(content.name) == name for content in carried.contents)), None)
            if holder is not None:
                return f"[System] {name.title()} is in {holder.name}. Take it from there."
            if any(item_name_key(label_parts(point)[0]) == name for point in room.visible_points()):
                return "[System] That item is visible but has no confirmed loose placement."
            return "[System] There is no such item in this room."
        if len(matches) > 1:
            return "[System] More than one item has that name."

        return self._acquire(room, matches[0])

    def _acquire(self, room: Room, item: Item) -> str:
        try:
            pickup = SnapshotPickup(
                item=snapshot_item(item),
                room=SnapshotRoom(id=room.slug, name=room.name),
            )
        except ValidationError:
            return "[System] The room or item has an invalid label for a pickup."
        if not self.inventory.acquire(item):
            return "[System] You cannot carry that item."

        # Record a pickup only after the item can move from the room into the inventory.
        if item in room.items:
            room.items.remove(item)
        room.discovered_items.add(item_name_key(item.name))
        self.pickups.append(pickup)
        return f"[System] You picked up {item.name}."

    @staticmethod
    def _named(items: list[Item], name: str) -> list[Item]:
        # "the mug" finds "Chipped Enamel Mug": exact name first, then a trailing word match.
        key = item_name_key(name)
        matches = [item for item in items if item_name_key(item.name) == key]
        return matches or [item for item in items if item_name_key(item.name).endswith(f" {key}")]

    @staticmethod
    def _room_items(room: Room, name: str) -> list[Item]:
        return CommandProcessor._named(room.available_items(), name)

    def _carried_items(self, name: str) -> list[Item]:
        return self._named(self.inventory.inventory, name)

    def _container(self, name: str) -> Item | None:
        matches = self._carried_items(name)
        return matches[0] if len(matches) == 1 else None


class StoryCustody:
    """Typed carrying commands for Free Adventure's story objects.

    The rules are the same ones CommandProcessor applies to the map inventory:
    a container must be carried, a packed item must come out before it moves,
    and a set-down item returns to the scene with its surface as placement.
    Custody is stored on the object entry, so no second list can drift.
    """

    def __init__(self, story: Story, turn: int, max_slots: int = 10):
        self.story = story
        self.turn = turn
        self.max_slots = max_slots

    def execute(self, text: str) -> tuple[Story, str] | None:
        if "?" in text or any(word.casefold() in {"and", "then", "or"} for word in text.split()):
            return None
        action = text.strip()
        if match := PACK_INTO.fullmatch(action):
            return self._pack(match["item"], match["container"])
        if match := UNPACK_FROM.fullmatch(action):
            return self._unpack(match["item"], match["container"])
        if match := EMPTY_CONTAINER.fullmatch(action):
            return self._empty(match["container"])
        if match := PLACE_ON.fullmatch(action):
            return self._place(match["item"], f"{match['where']} {match['surface']}")
        if match := PLACE_DOWN.fullmatch(action):
            return self._place(match["item"], None)
        if match := PLACE.fullmatch(action):
            return self._place(match["item"], None)
        return None

    def _carried(self, name: str) -> list[StoryEntry]:
        return self._named(
            [entry for entry in self.story.entries
             if entry.kind == "object" and entry.location == "player"],
            name,
        )

    def _held(self, name: str) -> StoryEntry | None:
        matches = self._carried(name)
        return matches[0] if len(matches) == 1 else None

    def _packed(self, name: str) -> tuple[StoryEntry, StoryEntry] | None:
        for container in self.story.possessions:
            for held in self.story.contents(container):
                if self._named([held], name):
                    return held, container
        return None

    def _pack(self, item_name: str, container_name: str) -> tuple[Story, str] | None:
        container = self._held(container_name)
        if container is None:
            # A crate, a drawer, or someone else's pack belongs to the narrator.
            return None
        matches = self._carried(item_name)
        item = matches[0] if len(matches) == 1 else None
        if item is None:
            if packed := self._packed(item_name):
                return self.story, f"[System] {packed[0].name} is in {packed[1].name}. Take it out first."
            return self.story, f"[System] You aren't carrying {item_name.strip()}."
        if item.entry_id == container.entry_id:
            return self.story, "[System] A container cannot hold itself."
        if self.story.contents(item):
            return self.story, f"[System] {item.name} holds something. Empty it first."
        if len(self.story.contents(container)) >= CONTAINER_SLOTS:
            return self.story, f"[System] {container.name} is full."
        return (
            self.story.moved(item, container_custody(container), self.turn),
            f"[System] You pack {item.name} in {container.name}.",
        )

    def _unpack(self, item_name: str, container_name: str) -> tuple[Story, str] | None:
        container = self._held(container_name)
        if container is None:
            return None
        held = self.story.contents(container)
        if not held:
            return self.story, f"[System] {container.name} is empty."
        matches = self._named(held, item_name)
        if not matches:
            return self.story, f"[System] {item_name.strip()} isn't in {container.name}."
        if self._free_slots(self.story) <= 0:
            return self.story, "[System] You have no free hands for that."
        item = matches[0]
        return (
            self.story.moved(item, "player", self.turn),
            f"[System] You take {item.name} from {container.name}.",
        )

    def _empty(self, container_name: str) -> tuple[Story, str] | None:
        container = self._held(container_name)
        if container is None:
            return None
        held = self.story.contents(container)
        if not held:
            return self.story, f"[System] {container.name} is empty."
        story, taken = self.story, []
        for item in held:
            if self._free_slots(story) <= 0:
                break
            story = story.moved(item, "player", self.turn)
            taken.append(item.name)
        if not taken:
            return self.story, "[System] You have no free hands for that."
        left = [item.name for item in story.contents(container)]
        return story, (
            f"[System] You empty {container.name}: {', '.join(taken)}."
            + (f" {', '.join(left)} stays inside." if left else "")
        )

    def _place(self, item_name: str, surface: str | None) -> tuple[Story, str] | None:
        if PREPOSITION_IN_NAME.search(item_name):
            # A phrase that names a preposition is a sentence for the narrator.
            return None
        matches = self._carried(item_name)
        item = matches[0] if len(matches) == 1 else None
        if item is None:
            if packed := self._packed(item_name):
                return self.story, f"[System] {packed[0].name} is in {packed[1].name}. Take it out first."
            return self.story, f"[System] You aren't carrying {item_name.strip()}."
        placement = (surface or "").strip() or "on the ground"
        # The scene is the only receiver, and the surface is the placement label.
        return (
            self.story.moved(item, placement, self.turn),
            f"[System] You set {item.name} down {placement}.",
        )

    def _free_slots(self, story: Story) -> int:
        return self.max_slots - len(story.possessions)

    @staticmethod
    def _named(entries: list[StoryEntry], name: str) -> list[StoryEntry]:
        key = item_name_key(name)
        matches = [entry for entry in entries if item_name_key(entry.name) == key]
        return matches or [entry for entry in entries if item_name_key(entry.name).endswith(f" {key}")]
