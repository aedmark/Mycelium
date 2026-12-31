from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError, model_validator
import os
import json
import sqlite3
from datetime import datetime, timezone
from lichen import checkpoint
from lichen.atlas import story_places, world_map
from lichen.cartographer import Room
from lichen.inventory import Item
from lichen.opening import PlayMode, STARTER_ACTIONS
from lichen.stage import carried_entries, carried_items, pockets, stage
from lichen.story import Story
from lichen.story_journal import transcript_journal
from lichen.turn import PendingTransfer
from mycelium.physics import PhysicsPacket
from mycelium.adventure_snapshot import SnapshotPickup
from typing import Literal
from uuid import UUID
from pydantic import Field, ConfigDict

from lichen.engine import PAUSE_PLAY, LichenEngine, UnresolvedTurn
from mycelium.chat_intake import has_credential
from mycelium.model_routes import attach_model_routes
from mycelium.paper_trail import attach_log_route
from mycelium.receipts import attach_diag_route
from mycelium.same_origin import SameOriginOnly
from mycelium.turn_guard import TurnBusy, TurnGuard, TurnTimeout

app = FastAPI(title="Lichen Adventure API")
app.add_middleware(SameOriginOnly)

# Initialize Engine globally for the session
engine = LichenEngine()
# Chat runs off the event loop and one turn owns the world at a time.
turns = TurnGuard()

# Setup static directory
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")
attach_model_routes(
    app,
    app_name="lichen",
    get_llm=lambda: engine.llm,
    is_busy=lambda: turns.is_busy,
)
attach_diag_route(app, engine.ledger)
attach_log_route(app, engine.trail, "Lichen")

class ChatRequest(BaseModel):
    message: str
    request_id: UUID | None = None

def state_payload():
    room = None
    if engine.cartographer.current_room:
        r = engine.cartographer.get_room(engine.cartographer.current_room)
        if r:
            room = {
                "name": r.name,
                "description": r.visible_description(),
                "pois": r.visible_points(),
                "items": [item.name for item in r.available_items()],
                "exits": [*r.exits, *sorted(r.uncharted_exits)],
                "characters": [
                    {"id": str(character.character_id), "name": character.name, "description": character.description}
                    for character in r.characters
                ],
            }
            
    vitals = {
        "stamina": engine.physics.energy.stamina,
        "dopamine": engine.physics.energy.dopamine,
        "cortisol": engine.physics.energy.cortisol,
        "drag": engine.physics.space.narrative_drag
    }
    
    inventory = engine.inventory.list_items()
    carried = carried_items(engine.inventory.inventory)
    if engine.story is not None:
        room = engine.story.scene_payload()
        inventory = [entry.name for entry in engine.story.possessions]
        carried = carried_entries(engine.story)
    starter_actions = list(STARTER_ACTIONS[engine.mode]) if (
        engine.mode and engine.seeded_opening and len(engine.transcript) == 1 and not engine.visible_from
    ) else []
    if (engine.story and engine.story.last_beat_turn == len(engine.transcript)
            and engine.story.reviewed_turn != engine.story.last_beat_turn):
        starter_actions.append("/review")
    if engine.can_pause_play:
        starter_actions.append(PAUSE_PLAY)
    # A question on the table wants an answer before anything else does.
    offered = engine.cmd_processor.pending_transfer
    if engine.cmd_processor.offer or offered and offered.room_id == engine.cartographer.current_room:
        starter_actions = ["Take it", "Leave it", *starter_actions]
    if engine.story is not None:
        journal = engine.story.journal_payload()
    else:
        people = [person.name for room_ in engine.cartographer.world_map.values() for person in room_.characters]
        journal = transcript_journal(engine.transcript, people)

    return {
        "mode": engine.mode,
        "shared_biology": True,
        "starter_actions": starter_actions,
        "room": room,
        "vitals": vitals,
        "inventory": inventory,
        # The sidebar shows what each container holds; inventory stays a name list for older callers.
        "inventory_items": [{"name": name, "contents": contents} for name, contents in carried],
        # What the page draws, and the words each click types (P13-07).
        "stage": stage(engine),
        "pockets": pockets(carried),
        # Tags and journal entries name their turn, and a cleared page shows only the last ones.
        "turns": len(engine.transcript),
        "map": story_places(engine.story) if engine.story is not None else world_map(engine.cartographer),
        "journal": journal,
        "inline_tags": engine.story.inline_tags_payload() if engine.story is not None else [],
        "max_slots": engine.inventory.max_slots
    }

@app.get("/api/state")
def saved_adventure():
    return JSONResponse(
        {**state_payload(), "history": engine.transcript[engine.visible_from:], "cleared": bool(engine.visible_from)},
        headers={"Cache-Control": "no-store"},
    )

class AdventureFile(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: Literal[1]
    mode: PlayMode | None = None
    seeded_opening: bool = False
    legacy_prose: bool = False
    story: Story | None = None
    # The typed Story fills a default version on a versionless file. Remember the
    # version the file declared so checkpoint migration still recognizes an old save.
    story_version: int | None = Field(default=None, exclude=True)
    rooms: list[Room]
    current_room: str | None
    offer: tuple[str, str] | None = None
    pending_transfer: PendingTransfer | None = None
    pending_exit: tuple[str, str] | None
    inventory: list[Item]
    capacity: int = Field(ge=0)
    pickups: list[SnapshotPickup]
    history: list[tuple[str, str]]
    transcript: list[tuple[str, str]] | None = None
    visible_from: int = Field(default=0, ge=0)
    turn_receipts: dict[UUID, int] = Field(default_factory=dict)
    physics: PhysicsPacket

    @model_validator(mode="before")
    @classmethod
    def note_story_version(cls, values):
        story = values.get("story") if isinstance(values, dict) else None
        if isinstance(story, dict):
            values["story_version"] = story.get("version")
        return values


@app.get("/api/adventure/save")
async def download_adventure():
    return JSONResponse(checkpoint.capture(engine), headers={
        "Cache-Control": "no-store",
        "Content-Disposition": 'attachment; filename="lichen-adventure.json"',
    })


@app.get("/api/adventure/history")
async def adventure_history():
    return JSONResponse(
        {"transcript": engine.transcript, "archives": checkpoint.archived_adventures(engine)},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/adventure/history/{archive_id}")
async def archived_adventure(archive_id: UUID):
    data = engine.store.get_record(checkpoint.ARCHIVE_PREFIX + str(archive_id))
    if data is None:
        return JSONResponse({"error": "Adventure history not found."}, status_code=404)
    return JSONResponse(data, headers={"Cache-Control": "no-store"})


@app.post("/api/adventure/open")
async def open_adventure(save: AdventureFile, legacy_mode: PlayMode | None = None):
    data = save.model_dump(mode="json")
    if save.story is not None and save.story_version is None:
        data["story"].pop("version", None)
    transcript = save.history if save.transcript is None else save.transcript
    rooms = {room.slug: room for room in save.rooms}
    pending = save.pending_exit
    valid_route = not pending or pending[0] in rooms and (
        rooms[pending[0]].exits.get(pending[1]) == save.current_room and pending[1] in rooms[pending[0]].exits
        or pending[0] == save.current_room and pending[1] in rooms[pending[0]].uncharted_exits
    )
    if (has_credential(json.dumps(data)) or len(rooms) != len(save.rooms)
        or save.visible_from > len(transcript)
        or (save.story is not None and (save.mode != "free" or save.legacy_prose))
        or (save.story is not None and any(event.turn > len(transcript) for event in save.story.object_events))
        or (save.story is not None and any(event.turn > len(transcript) for event in save.story.scene_events))
        or (save.story is not None and any(record.turn > len(transcript) for record in save.story.observations))
        or (save.story is not None and (save.story.reviewed_turn or 0) > len(transcript))
        or (save.story is not None and (save.story.last_beat_turn or 0) > len(transcript))
        or any(not 0 <= index < len(transcript) for index in save.turn_receipts.values())
        or (save.pending_transfer and save.pending_transfer.room_id != save.current_room)
        or not valid_route
        or (save.current_room is not None and save.current_room not in rooms and not pending)):
        return JSONResponse({"error": "Invalid adventure snapshot."}, status_code=422)
    if save.mode is None and legacy_mode is None:
        return JSONResponse({"error": "Choose a play mode for this older save."}, status_code=409)
    data["mode"] = save.mode or legacy_mode
    data["transcript"] = transcript
    try:
        with turns.exclusive():
            with engine.trail.step("Open adventure file", scope="lichen") as step:
                before = checkpoint.capture(engine)
                try:
                    checkpoint.restore(engine, data)
                    checkpoint.switch_adventure(engine, before, checkpoint.capture(engine))
                except (ValueError, sqlite3.Error):
                    checkpoint.restore(engine, before)
                    step.fail("The file could not be opened, so nothing changed.")
                    return JSONResponse({"error": "Could not open the adventure snapshot."}, status_code=422)
                return saved_adventure()
    except TurnBusy:
        return _busy()


def _busy() -> JSONResponse:
    return JSONResponse({"error": "A turn is still being played. Try again when it is done."}, status_code=409)


class AdventureAction(BaseModel):
    confirmed: Literal[True]


class AdventureStart(BaseModel):
    mode: PlayMode
    opening: Literal["preset", "custom", "surprise"]
    premise: str = Field(default="", max_length=2_000)
    # Put the adventure under way in Play history first. Without it, one under way is never replaced.
    replace: bool = False


@app.post("/api/adventure/start")
def start_adventure(request: AdventureStart):
    if engine.mode is not None and not request.replace:
        return JSONResponse({"error": "There is already an active adventure."}, status_code=409)
    premise = request.premise.strip()
    if request.opening == "custom":
        if not premise:
            return JSONResponse({"error": "Enter a premise before starting."}, status_code=422)
        if has_credential(premise):
            return JSONResponse({"error": "This premise appears to contain a credential."}, status_code=422)
    elif request.opening == "surprise":
        premise = "Surprise me with an opening scene."
    else:
        premise = None
    try:
        with turns.exclusive():
            with engine.trail.step("New adventure", scope="lichen") as step:
                opened = _open_on(request.mode, premise)
                if opened.status_code != 200:
                    step.fail("It could not be started, so the adventure before it was kept.")
                return opened
    except TurnBusy:
        return _busy()


def _open_on(mode: PlayMode, premise: str | None) -> JSONResponse:
    """Start an adventure in place of any under way, which comes back untouched if the new one cannot open."""
    before, archive = checkpoint.capture(engine), None
    # Saves from before there were modes have a story to keep too.
    under_way = engine.mode is not None or bool(engine.transcript)
    try:
        if under_way:
            # Into Play history before the model is asked, so even a crash while it writes loses nothing.
            archive = checkpoint.switch_adventure(engine, before, None)
            engine.reset_world()
        engine.start_adventure(mode, premise)
    except (UnresolvedTurn, sqlite3.Error):
        checkpoint.restore(engine, before)
        if under_way:
            engine.store.put_record(checkpoint.CHECKPOINT_KEY, before)
        if archive:
            engine.store.delete_records(archive)
        return JSONResponse(
            {"error": "Could not start this adventure. Try again or choose a ready-made opening."},
            status_code=503,
        )
    return saved_adventure()


@app.post("/api/adventure/clear")
def clear_conversation(request: AdventureAction):
    try:
        with turns.exclusive():
            with engine.trail.step("Clear the page", scope="lichen"):
                data = checkpoint.capture(engine)
                data["visible_from"] = len(engine.transcript)
                engine.store.put_record(checkpoint.CHECKPOINT_KEY, data)
                engine.visible_from = len(engine.transcript)
                return saved_adventure()
    except TurnBusy:
        return _busy()


@app.post("/api/chat")
def chat(request: ChatRequest):
    try:
        response_text = turns.run(
            lambda abandoned: engine.process_input(
                request.message, str(request.request_id) if request.request_id else None,
                aborted=abandoned,
            )
        )
    except TurnBusy:
        return JSONResponse({"error": "The previous turn is still in progress."}, status_code=409)
    except TurnTimeout:
        return JSONResponse({"error": "This turn took too long. The world was not changed."}, status_code=504)
    return {"response": response_text, **state_payload()}

@app.get("/api/context-snapshot")
async def export_snapshot():
    try:
        snapshot = (engine.cmd_processor.snapshot() if engine.story is None
                    else engine.story.snapshot(datetime.now(timezone.utc)))
    except ValidationError:
        return JSONResponse({"error": "The current room contains labels that cannot be shared."}, status_code=422)
    if snapshot is None:
        return JSONResponse({"error": "Lichen has no scene to share yet. Start an adventure there first."}, status_code=409)
    if has_credential(snapshot.model_dump_json()):
        return JSONResponse({"error": "The snapshot appears to contain a credential."}, status_code=422)
    return JSONResponse(
        snapshot.model_dump(mode="json"),
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": 'attachment; filename="lichen-snapshot.json"',
        },
    )

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    with open(os.path.join(static_dir, "index.html"), "r") as f:
        return HTMLResponse(f.read(), headers={"Cache-Control": "no-store"})

