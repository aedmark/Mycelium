from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError
import os
import json
from lichen import checkpoint
from lichen.cartographer import Room
from lichen.inventory import Item
from lichen.turn import PendingTransfer
from mycelium.physics import PhysicsPacket
from mycelium.adventure_snapshot import SnapshotPickup
from typing import Literal
from uuid import UUID
from pydantic import Field, ConfigDict

from lichen.engine import LichenEngine
from mycelium.chat_intake import has_credential

app = FastAPI(title="Lichen Adventure API")

# Initialize Engine globally for the session
engine = LichenEngine()

# Setup static directory
static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")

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
    
    return {
        "room": room,
        "vitals": vitals,
        "inventory": inventory,
        "max_slots": engine.inventory.max_slots
    }

@app.get("/api/state")
async def saved_adventure():
    return JSONResponse(
        {**state_payload(), "history": engine.transcript[engine.visible_from:], "cleared": bool(engine.visible_from)},
        headers={"Cache-Control": "no-store"},
    )

class AdventureFile(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    version: Literal[1]
    rooms: list[Room]
    current_room: str | None
    offer: tuple[str, str] | None = None
    pending_transfer: PendingTransfer | None = None
    pending_exit: tuple[str, str] | None
    inventory: list[Item]
    capacity: int = Field(ge=0)
    pickups: list[SnapshotPickup]
    history: list[tuple[str, str]]
    transcript: list[tuple[str, str]]
    visible_from: int = Field(default=0, ge=0)
    turn_receipts: dict[UUID, int] = Field(default_factory=dict)
    physics: PhysicsPacket


@app.get("/api/adventure/save")
async def download_adventure():
    return JSONResponse(checkpoint.capture(engine), headers={
        "Cache-Control": "no-store",
        "Content-Disposition": 'attachment; filename="lichen-adventure.json"',
    })


@app.post("/api/adventure/open")
async def open_adventure(save: AdventureFile):
    data = save.model_dump(mode="json")
    rooms = {room.slug: room for room in save.rooms}
    pending = save.pending_exit
    valid_route = not pending or pending[0] in rooms and (
        rooms[pending[0]].exits.get(pending[1]) == save.current_room and pending[1] in rooms[pending[0]].exits
        or pending[0] == save.current_room and pending[1] in rooms[pending[0]].uncharted_exits
    )
    if (has_credential(json.dumps(data)) or len(rooms) != len(save.rooms)
        or save.visible_from > len(save.transcript)
        or any(not 0 <= index < len(save.transcript) for index in save.turn_receipts.values())
        or (save.pending_transfer and save.pending_transfer.room_id != save.current_room)
        or not valid_route
        or (save.current_room is not None and save.current_room not in rooms and not pending)):
        return JSONResponse({"error": "Invalid adventure snapshot."}, status_code=422)
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, data)
    checkpoint.restore(engine, data)
    return await saved_adventure()


class AdventureAction(BaseModel):
    confirmed: Literal[True]


@app.post("/api/adventure/new")
async def new_adventure(request: AdventureAction):
    with engine.store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM records")
        db.execute("DELETE FROM memories")
        db.execute("DELETE FROM lexicon_hive")
    engine.reset_world()
    return await saved_adventure()


@app.post("/api/adventure/clear")
async def clear_conversation(request: AdventureAction):
    data = checkpoint.capture(engine)
    data["visible_from"] = len(engine.transcript)
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, data)
    engine.visible_from = len(engine.transcript)
    return await saved_adventure()


@app.post("/api/chat")
async def chat(request: ChatRequest):
    response_text = engine.process_input(
        request.message, str(request.request_id) if request.request_id else None
    )
    return {"response": response_text, **state_payload()}

@app.get("/api/context-snapshot")
async def export_snapshot():
    try:
        snapshot = engine.cmd_processor.snapshot()
    except ValidationError:
        return JSONResponse({"error": "The current room contains labels that cannot be shared."}, status_code=422)
    if snapshot is None:
        return JSONResponse({"error": "There is no mapped room to share."}, status_code=409)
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

