"""Where each known place goes on the map (P13-07). Drawn from the saved exits alone: nothing here is stored."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .cartographer import Cartographer
from .inventory import item_name_key

if TYPE_CHECKING:
    from .story import Story

# Stairs and doorways have no compass point, so they lean to a corner that a compass exit seldom needs.
STEP = {
    "NORTH": (0, -1), "SOUTH": (0, 1), "EAST": (1, 0), "WEST": (-1, 0),
    "NORTHEAST": (1, -1), "NORTHWEST": (-1, -1), "SOUTHEAST": (1, 1), "SOUTHWEST": (-1, 1),
    "UP": (1, -1), "DOWN": (-1, 1), "OUT": (1, 1), "IN": (-1, -1),
}
PLACES_A_ROW = 3


def place_name(slug: str) -> str:
    """A place only heard of has no name but its slug, and narrators like to add "unexplored" to those."""
    words = slug.replace("_", " ").strip()
    return (words.removesuffix("unexplored").strip() or words).title()


def _free_spot(taken: set[tuple[int, int]], start: tuple[int, int], step: tuple[int, int]) -> tuple[int, int]:
    """The next spot in that direction. A story's exits need not fit a grid, so a taken one pushes the place outward."""
    x, y = start
    for reach in range(1, 4):
        if (spot := (x + step[0] * reach, y + step[1] * reach)) not in taken:
            return spot
    x, y = x + step[0], y + step[1]
    ring = 1
    while True:
        for dy in range(-ring, ring + 1):
            for dx in range(-ring, ring + 1):
                if (x + dx, y + dy) not in taken:
                    return x + dx, y + dy
        ring += 1


def world_map(cartographer: Cartographer) -> dict:
    """Every charted room and each exit's far side, with the command that walks there from here."""
    rooms, here = cartographer.world_map, cartographer.current_room
    spots: dict[str, tuple[int, int]] = {}
    names: dict[str, str] = {}
    links: dict[frozenset, dict] = {}

    def exits(slug: str) -> list[tuple[str, str, str]]:
        room = rooms.get(slug)
        if room is None:
            return []
        named = [(direction, target, rooms[target].name if target in rooms else place_name(target))
                 for direction, target in room.exits.items()]
        # An unexplored way has no far side to share, so each is its own question mark.
        return named + [(direction, f"{slug}:{direction}", "?") for direction in sorted(room.uncharted_exits)]

    # From the first room charted, so a place never moves on the map just because the player did.
    for first in [*rooms, *([here] if here and here not in rooms else [])]:
        if first in spots:
            continue
        spots[first] = (0, max((y for _, y in spots.values()), default=-2) + 2)
        names[first] = rooms[first].name if first in rooms else place_name(first)
        line = [first]
        for slug in line:
            for direction, target, name in exits(slug):
                if target == slug:
                    continue
                if target not in spots:
                    spots[target] = _free_spot(set(spots.values()), spots[slug], STEP[direction])
                    names[target] = name
                    line.append(target)
                links.setdefault(frozenset((slug, target)), {"from": slug, "to": target, "way": direction})

    ways = {target: f"Go {direction.lower()}" for direction, target, _ in reversed(exits(here))} if here else {}
    return {
        "places": [
            {"id": slug, "name": names[slug], "x": x, "y": y, "here": slug == here, "known": slug in rooms,
             "do": None if slug == here else ways.get(slug)}
            for slug, (x, y) in spots.items()
        ],
        "links": list(links.values()),
    }


def story_places(story: "Story") -> dict:
    """Free Adventure keeps places without directions, so they are laid out in the order the story named them."""
    here = item_name_key(story.scene)
    ids = {scene.scene_id: str(scene.scene_id) for scene in story.scenes}
    walked = {frozenset((event.origin, event.destination)): event for event in story.scene_events}
    been = {place for pair in walked for place in pair}
    return {
        "places": [
            {"id": str(scene.scene_id), "name": scene.name, "x": index % PLACES_A_ROW, "y": index // PLACES_A_ROW,
             "here": item_name_key(scene.name) == here, "known": scene.scene_id in been or item_name_key(scene.name) == here,
             "do": None if item_name_key(scene.name) == here else f"Go to {scene.name}"}
            for index, scene in enumerate(story.scenes)
        ],
        "links": [
            {"from": ids[event.origin], "to": ids[event.destination], "way": None}
            for pair, event in walked.items() if len(pair) == 2 and event.origin in ids and event.destination in ids
        ],
    }
