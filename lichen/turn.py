"""Structured Adventure turns. The narrator proposes changes to the scene."""

import json
from dataclasses import dataclass, field
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from mycelium.adventure_snapshot import Label, SnapshotItem

Direction = Literal[
    "NORTH", "SOUTH", "EAST", "WEST", "NORTHEAST", "NORTHWEST",
    "SOUTHEAST", "SOUTHWEST", "UP", "DOWN", "OUT", "IN",
]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class TurnRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExitDraft(TurnRecord):
    direction: Direction
    destination: Label | None


class ItemDraft(TurnRecord):
    name: Label
    placement: Label
    reachable: bool


class RoomDraft(TurnRecord):
    name: Label
    description: Description
    points_of_interest: list[Label] = Field(max_length=32)
    exits: list[ExitDraft] = Field(max_length=12)
    items: list[ItemDraft] = Field(max_length=32)


class HandoffDraft(TurnRecord):
    item_id: UUID | None
    new_item_name: Label | None


class CharacterDraft(TurnRecord):
    character_id: UUID | None
    name: Label
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)] | None


@dataclass
class Character:
    name: str
    description: str | None
    character_id: UUID = field(default_factory=uuid4)


class ContainerDraft(TurnRecord):
    action: Literal["pack", "unpack"]
    item_id: UUID
    container_id: UUID


class PlacementDraft(TurnRecord):
    item_id: UUID
    # The surface phrase the player used, such as "on the bench".
    placement: Label


class AdventureTurn(TurnRecord):
    narration: Description
    room: RoomDraft | None
    handoff: HandoffDraft | None
    characters: list[CharacterDraft] = Field(default_factory=list, max_length=12)
    containers: list[ContainerDraft] = Field(default_factory=list, max_length=4)
    placement: PlacementDraft | None = None

    @classmethod
    def decode(cls, raw: str) -> "AdventureTurn":
        try:
            return cls.model_validate_json(raw)
        except ValidationError as error:
            issues = error.errors(include_input=False)
            if not all(issue["loc"][:1] == ("characters",) for issue in issues):
                raise
            # Character updates are optional. Keep the rest of the proposal subject
            # to the same validation, even when the narrator miscopies an ID.
            payload = json.loads(raw)
            del payload["characters"]
            draft = cls.model_validate(payload)
            print("[Lichen] Skipping invalid character updates.")
            return draft


class NarrationDraft(TurnRecord):
    narration: Description


class PendingTransfer(TurnRecord):
    room_id: str
    item: SnapshotItem
    from_room: bool


def ollama_schema(value):
    # The local grammar compiler rejects some validation constraints. Pydantic
    # still enforces these on every completed proposal.
    if isinstance(value, dict):
        return {
            key: ollama_schema(child) for key, child in value.items()
            if key not in {"format", "pattern", "maxLength", "minLength", "maxItems"}
        }
    if isinstance(value, list):
        return [ollama_schema(child) for child in value]
    return value


TURN_SCHEMA = ollama_schema(AdventureTurn.model_json_schema())
TURN_SCHEMA["required"].append("characters")
OBSERVATION_SCHEMA = {
    **TURN_SCHEMA, "properties": {
        **TURN_SCHEMA["properties"], "handoff": {"type": "null"}, "placement": {"type": "null"},
    }
}
SOCIAL_TURN_SCHEMA = {
    **OBSERVATION_SCHEMA, "properties": {**OBSERVATION_SCHEMA["properties"], "room": {"type": "null"}}
}
NARRATION_SCHEMA = ollama_schema(NarrationDraft.model_json_schema())

SOCIAL_PROMPT = """You are the dungeon master. Continue the conversation in the current scene.
The player already spoke or attempted every action in their message. Have the other characters
react to those actions. If the player placed an order, answer the order in character.
Write the immediate result in narration. Set room and handoff to null.
In characters, include only new or newly identified characters. Copy an existing character's id
into character_id when updating their name. Use [] if nobody needs updating.
If you introduce a character in bold, include that character in the structured updates.
"""
