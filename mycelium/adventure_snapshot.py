import re
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints


Label = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=96, pattern=r"^[^\x00-\x1f\x7f]+$"),
]
Slug = Annotated[str, StringConstraints(min_length=1, max_length=96, pattern=r"^[a-z0-9]+(?:_[a-z0-9]+)*$")]


class SnapshotRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SnapshotRoom(SnapshotRecord):
    id: Slug
    name: Label


class SnapshotItem(SnapshotRecord):
    id: UUID
    name: Label
    # Contents are optional: a snapshot written before containers, or by any older
    # reader, still loads and simply has no packed items.
    contents: tuple["SnapshotItem", ...] = Field(default=(), max_length=16)


SnapshotItem.model_rebuild()


class SnapshotExit(SnapshotRecord):
    direction: Label
    target: Slug


class SnapshotPickup(SnapshotRecord):
    item: SnapshotItem
    room: SnapshotRoom


class AdventureSnapshot(SnapshotRecord):
    version: Literal[1]
    source: Literal["lichen"]
    captured_at: AwareDatetime
    room: SnapshotRoom
    exits: tuple[SnapshotExit, ...] = Field(max_length=20)
    visible_items: tuple[SnapshotItem, ...] = Field(max_length=32)
    inventory: tuple[SnapshotItem, ...] = Field(max_length=32)
    last_pickup: SnapshotPickup | None

    def pickup_answer(self, message: str) -> str | None:
        match = re.fullmatch(
            r"where did i (?:pick up (?:the )?(.+?)|pick (?:it|that) up)",
            message.strip().rstrip(".?!").strip(),
            flags=re.IGNORECASE,
        )
        if not match:
            return None
        pickup = self.last_pickup
        if pickup is None:
            return "The saved Lichen snapshot has no confirmed pickup."
        item = match[1]
        if item and item.casefold() != pickup.item.name.casefold():
            return "The saved Lichen snapshot has no confirmed pickup for that item."
        return f"In the saved Lichen snapshot, you picked up {pickup.item.name} in {pickup.room.name}."
