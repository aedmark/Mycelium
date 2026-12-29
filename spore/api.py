import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from mycelium.model_routes import attach_model_routes
from mycelium.receipts import attach_diag_route
from mycelium.same_origin import SameOriginOnly
from mycelium.turn_guard import TurnBusy, TurnGuard, TurnTimeout
from .engine import SporeEngine

app = FastAPI(title="Spore Technical")
app.add_middleware(SameOriginOnly)
engine = SporeEngine()
turns = TurnGuard()

static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")
attach_model_routes(
    app,
    app_name="spore",
    get_llm=lambda: engine.llm,
    is_busy=lambda: turns.is_busy,
)
attach_diag_route(app, engine.ledger)


class ChatRequest(BaseModel):
    message: str


def _vitals_payload() -> dict[str, float]:
    return {
        "stamina": engine.physics.energy.stamina,
        "dopamine": engine.physics.energy.dopamine,
        "cortisol": engine.physics.energy.cortisol,
        "drag": engine.physics.space.narrative_drag,
    }


@app.get("/api/state")
def state():
    return JSONResponse(
        {
            "exchanges": [list(pair) for pair in engine.exchanges],
            "vitals": _vitals_payload(),
            "workspace": engine.workspace_status(),
        },
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/workspace")
def workspace():
    return JSONResponse(engine.workspace_status(), headers={"Cache-Control": "no-store"})


@app.post("/api/session/new")
def new_session():
    try:
        with turns.exclusive():
            engine.reset_session()
    except TurnBusy:
        return JSONResponse({"error": "A turn is currently in progress."}, status_code=409)
    return JSONResponse(
        {"exchanges": [], "vitals": _vitals_payload(), "workspace": engine.workspace_status()},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/chat/clear")
def clear_chat():
    try:
        with turns.exclusive():
            cleared = engine.clear_chat()
    except TurnBusy:
        return JSONResponse({"error": "A reply is still being written. Nothing was cleared."}, status_code=409)
    return JSONResponse({"cleared": cleared}, headers={"Cache-Control": "no-store"})


@app.post("/api/chat/unclear")
def undo_clear():
    try:
        with turns.exclusive():
            restored = engine.undo_clear()
    except TurnBusy:
        return JSONResponse({"error": "A reply is still being written."}, status_code=409)
    if not restored:
        return JSONResponse({"error": "There is no cleared chat to bring back."}, status_code=409)
    return JSONResponse({"restored": True}, headers={"Cache-Control": "no-store"})


@app.post("/api/chat")
def chat(request: ChatRequest):
    try:
        response = turns.run(
            lambda abandoned: engine.process_input(request.message, aborted=abandoned)
        )
    except TurnBusy:
        return JSONResponse({"error": "The previous turn is still in progress."}, status_code=409)
    except TurnTimeout:
        return JSONResponse({"error": "This turn took too long. Nothing was saved."}, status_code=504)
    return {"response": response, "vitals": _vitals_payload(), "workspace": engine.workspace_status()}


@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    with open(os.path.join(static_dir, "index.html"), "r") as f:
        return HTMLResponse(f.read(), headers={"Cache-Control": "no-store"})
