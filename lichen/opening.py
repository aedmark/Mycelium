"""Ready-made opening scenes and their suggested first actions."""

from typing import Literal

from .cartographer import Room
from .inventory import Item
from .turn import Character


PlayMode = Literal["text", "free"]

STARTER_ACTIONS: dict[PlayMode, tuple[str, ...]] = {
    "text": ("Inspect the ticket window", "Take the brass key", "Go east"),
    "free": ("Ask who is looking for her", "Tell her we know each other", "Ask what is in the letter"),
}


def preset_rooms(mode: PlayMode) -> list[Room]:
    if mode == "text":
        return [
            Room(
                "lantern_station",
                "The Lantern Station",
                "Rain rattles the glass roof of a deserted waystation. A lantern burns beside "
                "the ticket window. The brass key on the counter is within reach. "
                "A stairwell descends to the east.",
                points_of_interest=["Ticket window (a lamp burns beside the shutter)", "Counter"],
                items=[Item("Brass Key", "on the counter")],
            ),
            Room("lower_platform", "Lower Platform", "Rainwater drips onto the tracks from the stairwell."),
        ]
    return [
        Room(
            "last_table",
            "The Last Table",
            "A courier slips into your booth as the tavern door bangs in the wind. She sets "
            "a sealed letter between you. “If anyone asks, we never met.” She starts to stand.",
            points_of_interest=["Sealed letter on the table.", "Open question: Who is following the courier?"],
            characters=[Character("Courier", "She has set a sealed letter on the table and is about to leave.")],
        )
    ]
