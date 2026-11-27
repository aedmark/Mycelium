"""Lichen's Adventure revision stored as one Halcyon record."""

from dataclasses import asdict
from typing import TYPE_CHECKING
from uuid import UUID

from mycelium.adventure_snapshot import SnapshotPickup
from mycelium.physics import EnergyState, PhysicsPacket, SpatialState

from .cartographer import PICKED_UP, Room, empty_item, item_parts, merge_points
from .inventory import Item, item_name_key
from .turn import Character, PendingTransfer

if TYPE_CHECKING:
    from .engine import LichenEngine


CHECKPOINT_KEY = "lichen.adventure.v1"


class InconsistentTurn(Exception):
    """A turn would lose, duplicate, or silently transfer a recorded entity."""


def verify_turn(before: dict, after: dict) -> None:
    old_inventory = {item["item_id"] for item in before["inventory"]}
    inventory = {item["item_id"]: item["name"] for item in after["inventory"]}
    if not old_inventory <= inventory.keys():
        raise InconsistentTurn("An inventory item disappeared.")

    old_rooms = {room["slug"]: room for room in before["rooms"]}
    rooms = {room["slug"]: room for room in after["rooms"]}
    if not old_rooms.keys() <= rooms.keys():
        raise InconsistentTurn("A mapped room disappeared.")

    item_ids = [item["item_id"] for item in after["inventory"]]
    character_ids = []
    for room in rooms.values():
        item_ids.extend(item["item_id"] for item in room["items"])
        character_ids.extend(person["character_id"] for person in room["characters"])
    if len(set(item_ids)) != len(item_ids) or len(set(character_ids)) != len(character_ids):
        raise InconsistentTurn("An entity ID was duplicated.")

    old_pickups = before["pickups"]
    if after["pickups"][:len(old_pickups)] != old_pickups:
        raise InconsistentTurn("The pickup history changed.")
    new_pickups = after["pickups"][len(old_pickups):]
    pickup_rooms = {pickup["item"]["id"]: pickup["room"]["id"] for pickup in new_pickups}
    if len(pickup_rooms) != len(new_pickups) or pickup_rooms.keys() != inventory.keys() - old_inventory:
        raise InconsistentTurn("Inventory and new pickup records disagree.")
    for pickup in new_pickups:
        item = pickup["item"]
        if pickup["room"]["id"] not in rooms or inventory[item["id"]] != item["name"]:
            raise InconsistentTurn("A pickup does not match the saved world.")

    for slug, old_room in old_rooms.items():
        room = rooms[slug]
        previous_characters = {person["character_id"] for person in old_room["characters"]}
        if not previous_characters <= {person["character_id"] for person in room["characters"]}:
            raise InconsistentTurn("A recorded character disappeared from its room.")
        remaining_items = {item["item_id"] for item in room["items"]}
        for item in old_room["items"]:
            item_id = item["item_id"]
            if item_id not in remaining_items and pickup_rooms.get(item_id) != slug:
                raise InconsistentTurn("A room item disappeared without a matching pickup.")


def item_record(item: Item) -> dict:
    return {**asdict(item), "item_id": str(item.item_id)}


def room_record(room: Room) -> dict:
    return {
        "slug": room.slug, "name": room.name, "description": room.description,
        "points_of_interest": list(room.points_of_interest), "exits": dict(room.exits),
        "items": [item_record(item) for item in room.items],
        "confirmed_exits": dict(room.confirmed_exits), "discovered_items": sorted(room.discovered_items),
        "blocked_items": sorted(room.blocked_items),
        "uncharted_exits": sorted(room.uncharted_exits),
        "characters": [
            {**asdict(character), "character_id": str(character.character_id)}
            for character in room.characters
        ],
    }


def capture(engine: "LichenEngine") -> dict:
    return {
        "version": 1,
        "visible_from": engine.visible_from,
        "rooms": [room_record(room) for room in engine.cartographer.world_map.values()],
        "current_room": engine.cartographer.current_room,
        "pending_exit": engine.cartographer.pending_exit,
        "offer": engine.cmd_processor.offer,
        "pending_transfer": (
            engine.cmd_processor.pending_transfer.model_dump(mode="json")
            if engine.cmd_processor.pending_transfer else None
        ),
        "inventory": [item_record(item) for item in engine.inventory.inventory],
        "capacity": engine.inventory.max_slots,
        "pickups": [pickup.model_dump(mode="json") for pickup in engine.cmd_processor.pickups],
        "history": list(engine.context_history),
        "transcript": list(engine.transcript),
        "turn_receipts": dict(engine.turn_receipts),
        "physics": engine.physics.to_dict(),
    }


def load_item(data: dict) -> Item:
    return Item(**{**data, "item_id": UUID(data["item_id"])})


def load_room(entry: dict) -> Room:
    items = []
    keys = set()
    for data in entry["items"]:
        label = data["name"]
        if empty_item(label) or PICKED_UP.search(label):
            continue
        name, _ = item_parts(label)
        key = item_name_key(name)
        if key not in keys:
            items.append(load_item({**data, "name": name, "description": data["description"] or (label if name != label else "")}))
            keys.add(key)
    discovered = {
        item_name_key(item_parts(label)[0])
        for label in entry["discovered_items"]
        if not empty_item(label) and not PICKED_UP.search(label)
    }
    return Room(**{
        **entry, "items": items, "discovered_items": discovered | keys,
        "points_of_interest": merge_points(entry["points_of_interest"]),
        "blocked_items": set(entry.get("blocked_items", ())),
        "uncharted_exits": set(entry.get("uncharted_exits", ())),
        "characters": [
            Character(**{**character, "character_id": UUID(character["character_id"])})
            for character in entry.get("characters", ())
        ],
    })


def restore(engine: "LichenEngine", data: dict) -> None:
    if data["version"] != 1:
        raise ValueError("Unsupported Lichen Adventure checkpoint version.")

    rooms = {entry["slug"]: load_room(entry) for entry in data["rooms"]}
    physics = data["physics"]
    engine.physics = PhysicsPacket(EnergyState(**physics["energy"]), SpatialState(**physics["space"]))
    engine.cartographer.world_map = rooms
    engine.cartographer.current_room = data["current_room"]
    engine.cartographer.pending_exit = tuple(data["pending_exit"]) if data["pending_exit"] else None
    engine.inventory.inventory = [load_item(item) for item in data["inventory"]]
    engine.inventory.max_slots = data["capacity"]
    engine.cmd_processor.offer = tuple(data["offer"]) if data.get("offer") else None
    engine.cmd_processor.pending_transfer = (
        PendingTransfer.model_validate(data["pending_transfer"]) if data.get("pending_transfer") else None
    )
    engine.cmd_processor.pickups = [SnapshotPickup.model_validate(pickup) for pickup in data["pickups"]]
    engine.visible_from = data.get("visible_from", 0)
    engine.transcript = [tuple(exchange) for exchange in data.get("transcript", data["history"])]
    engine.turn_receipts = dict(data.get("turn_receipts", {}))
    engine.context_history.clear()
    engine.context_history.extend(tuple(exchange) for exchange in data["history"])
