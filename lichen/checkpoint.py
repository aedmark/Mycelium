"""Lichen's Adventure revision stored as one Halcyon record."""

from dataclasses import asdict
import json
import time
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from mycelium.adventure_snapshot import SnapshotPickup
from mycelium.physics import EnergyState, PhysicsPacket, SpatialState

from .cartographer import PICKED_UP, Room, empty_item, item_parts, merge_points
from .inventory import Item, item_name_key
from .story import Story, StoryEntry, story_from_room
from .story_migration import (
    repair_last_table_pickup, restore_last_table_opening, restore_letter_reading, upgrade_story,
)
from .story_context import RECALL_REQUEST
from .story_scenes import SceneRecord
from .turn import Character, PendingTransfer

if TYPE_CHECKING:
    from .engine import LichenEngine


CHECKPOINT_KEY = "lichen.adventure.v1"
ARCHIVE_PREFIX = "lichen.archive.v1."


class InconsistentTurn(Exception):
    """A turn would lose, duplicate, or silently transfer a recorded entity."""


def verify_turn(before: dict, after: dict) -> None:
    if after["transcript"][:len(before["transcript"])] != before["transcript"]:
        raise InconsistentTurn("Earlier play history changed.")
    old_events = (before.get("story") or {}).get("object_events", [])
    new_events = (after.get("story") or {}).get("object_events", [])
    if new_events[:len(old_events)] != old_events:
        raise InconsistentTurn("Earlier object events changed.")
    for key in ("scenes", "scene_events", "observations", "journal", "inline_tags"):
        previous = (before.get("story") or {}).get(key, [])
        current = (after.get("story") or {}).get(key, [])
        if current[:len(previous)] != previous:
            raise InconsistentTurn("Earlier story records changed.")
    old_inventory = {item["item_id"] for item in stored_items(before["inventory"])}
    inventory = {item["item_id"]: item["name"] for item in stored_items(after["inventory"])}
    old_rooms = {room["slug"]: room for room in before["rooms"]}
    rooms = {room["slug"]: room for room in after["rooms"]}
    # An item may leave inventory only by entering a container or a room it was set down in.
    placed = {item["item_id"] for room in rooms.values() for item in room["items"]}
    if not old_inventory <= inventory.keys() | placed:
        raise InconsistentTurn("An inventory item disappeared.")
    if not old_rooms.keys() <= rooms.keys():
        raise InconsistentTurn("A mapped room disappeared.")

    item_ids = [item["item_id"] for item in stored_items(after["inventory"])]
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


def stored_items(records):
    """Walk carried items, including what each container holds."""
    for record in records:
        yield record
        yield from stored_items(record.get("contents") or ())


def item_record(item: Item) -> dict:
    return {
        **asdict(item), "item_id": str(item.item_id),
        "contents": [item_record(content) for content in item.contents],
    }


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
        "mode": engine.mode,
        "legacy_prose": engine.legacy_prose,
        "story": engine.story.model_dump(mode="json") if engine.story else None,
        "seeded_opening": engine.seeded_opening,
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


def switch_adventure(engine: "LichenEngine", previous: dict, next_save: dict | None) -> str | None:
    """Atomically archive the outgoing play log and change the active save. Returns the archive's key, if it made one."""
    archive = ARCHIVE_PREFIX + str(uuid4()) if previous["transcript"] and previous != next_save else None
    outgoing = json.dumps(previous)
    with engine.store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        now = time.time()
        # Taken up again and left without a move, an adventure is the one already filed, not another like it.
        if archive and db.execute(
            "UPDATE records SET updated_at = ? WHERE key GLOB ? AND value = ?", (now, ARCHIVE_PREFIX + "*", outgoing)
        ).rowcount:
            archive = None
        if archive:
            db.execute(
                "INSERT INTO records (key, value, updated_at) VALUES (?, ?, ?)", (archive, outgoing, now),
            )
        if next_save is None:
            db.execute("DELETE FROM records WHERE key = ?", (CHECKPOINT_KEY,))
            db.execute("DELETE FROM memories")
            db.execute("DELETE FROM lexicon_hive")
        else:
            db.execute(
                "INSERT INTO records (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (CHECKPOINT_KEY, json.dumps(next_save), now),
            )
    return archive


def archived_adventures(engine: "LichenEngine") -> list[dict]:
    with engine.store.connect() as db:
        rows = db.execute(
            "SELECT key, updated_at, json_extract(value, '$.mode') AS mode, "
            "COALESCE(json_extract(value, '$.story.scene'), (SELECT json_extract(room.value, '$.name') "
            "FROM json_each(records.value, '$.rooms') AS room "
            "WHERE json_extract(room.value, '$.slug') = json_extract(records.value, '$.current_room'))) AS scene, "
            "json_extract(value, '$.current_room') AS room, "
            "json_array_length(value, '$.transcript') AS turns FROM records "
            "WHERE key GLOB ? ORDER BY updated_at DESC",
            (ARCHIVE_PREFIX + "*",),
        )
        return [{
            "id": row["key"].removeprefix(ARCHIVE_PREFIX), "archived_at": row["updated_at"],
            "mode": row["mode"], "scene": row["scene"] or (row["room"] or "Adventure").replace("_", " ").title(),
            "turns": row["turns"],
        } for row in rows]


def load_item(data: dict) -> Item:
    return Item(**{
        **data, "item_id": UUID(data["item_id"]),
        "contents": [load_item(content) for content in data.get("contents") or ()],
    })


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
    engine.mode = data.get("mode")
    engine.legacy_prose = data.get("legacy_prose", False)
    engine.seeded_opening = data.get("seeded_opening", False)
    physics = data["physics"]
    engine.physics = PhysicsPacket(EnergyState(**physics["energy"]), SpatialState(**physics["space"]))
    engine.cartographer.world_map = rooms
    engine.cartographer.current_room = data["current_room"]
    engine.cartographer.pending_exit = tuple(data["pending_exit"]) if data.get("pending_exit") else None
    engine.inventory.inventory = [load_item(item) for item in data["inventory"]]
    engine.inventory.max_slots = data["capacity"]
    engine.cmd_processor.offer = tuple(data["offer"]) if data.get("offer") else None
    engine.cmd_processor.pending_transfer = (
        PendingTransfer.model_validate(data["pending_transfer"]) if data.get("pending_transfer") else None
    )
    engine.cmd_processor.pickups = [SnapshotPickup.model_validate(pickup) for pickup in data["pickups"]]
    engine.visible_from = data.get("visible_from", 0)
    transcript = data.get("transcript")
    engine.transcript = [tuple(exchange) for exchange in (data["history"] if transcript is None else transcript)]
    engine.turn_receipts = dict(data.get("turn_receipts", {}))
    engine.context_history.clear()
    engine.context_history.extend(tuple(exchange) for exchange in data["history"])
    raw_story = data.get("story")
    engine.story = Story.model_validate(raw_story) if raw_story else None
    if engine.story is None and engine.mode == "free" and not engine.legacy_prose:
        room = rooms.get(engine.cartographer.current_room)
        last_table = bool(engine.seeded_opening and room and room.slug == "last_table")
        engine.story = story_from_room(room, last_table=last_table)
        if last_table:
            restore_last_table_opening(engine.story, engine.transcript)
        objects = {item_name_key(entry.name): entry for entry in engine.story.entries if entry.kind == "object"}
        for item in engine.inventory.inventory:
            if item.description == "A starting item.":
                continue
            if entry := objects.get(item_name_key(item.name)):
                entry.location = "player"
            else:
                entry = StoryEntry(kind="object", name=item.name, entry_id=item.item_id, location="player")
                engine.story.entries.append(entry)
                objects[item_name_key(item.name)] = entry
    if engine.story is not None and (not raw_story or "version" not in raw_story):
        room = rooms.get(engine.cartographer.current_room)
        origin = room.name if room else engine.story.scene
        engine.story = upgrade_story(engine.story, origin, engine.transcript)
    if engine.story is not None and (not raw_story or raw_story.get("version", 0) < 3):
        if engine.seeded_opening and "last_table" in rooms:
            repair_last_table_pickup(engine.story, engine.transcript)
            restore_letter_reading(engine.story, engine.transcript)
    if engine.story is not None and (not raw_story or raw_story.get("version", 0) < 5):
        if not any(item_name_key(scene.name) == item_name_key(engine.story.scene) for scene in engine.story.scenes):
            engine.story.scenes.append(SceneRecord(name=engine.story.scene))
        engine.story.scene_history_start = len(engine.transcript) + 1
        engine.story.version = 5

    if engine.story is not None and engine.story.version < 6:
        # Earlier scenes and the crossing itself can mention people left behind.
        start = (engine.story.scene_events[-1].turn + 1 if engine.story.scene_events
                 else engine.story.scene_history_start)
        # The final structured roster already knows about explicit departures,
        # even when the prose used a construction this replay cannot interpret.
        away = {item_name_key(e.name) for e in engine.story.entries
                if e.kind == "character" and e.status == "away"}
        for action, reply in engine.transcript[start - 1:]:
            if not action or RECALL_REQUEST.match(action):
                continue
            engine.story = engine.story.reconcile_presence(reply, declared_away=away)
            # Replay must not re-report declines that the live turn already logged.
            engine.story = engine.story.reveal_names(reply, report=False)
        engine.story.version = 6
