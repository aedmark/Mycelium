import os

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from mycelium.model_routes import attach_model_routes
from mycelium.paper_trail import attach_log_route
from mycelium.receipts import attach_diag_route
from mycelium.same_origin import SameOriginOnly
from mycelium.turn_guard import TurnBusy, TurnGuard, TurnTimeout
from .engine import SporeEngine
from .sandbox import MAX_LIST_ENTRIES, SandboxViolation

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
attach_log_route(app, engine.trail, "Spore")


class ChatRequest(BaseModel):
    message: str
    # The waiting change this command is about (`staged_patch.id`). Another window may have replaced it since it was read.
    patch: str | None = None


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
            "busy": turns.is_busy,
            "can_undo": engine.can_undo,
        },
        headers={"Cache-Control": "no-store"},
    )


def _look(read):
    """Answer a look around the workspace. It is for the person: the model sees nothing of it."""
    if engine.sandbox is None:
        return JSONResponse({"error": "Spore has no folder to work in."}, status_code=409)
    try:
        return JSONResponse(read(engine.sandbox), headers={"Cache-Control": "no-store"})
    except SandboxViolation as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    except OSError as exc:
        return JSONResponse({"error": f"That could not be read: {exc.strerror or 'unknown error'}."}, status_code=400)


@app.get("/api/files")
def files(path: str = "."):
    def read(sandbox):
        folder, dirs, names = sandbox.entries(path)
        shown = dirs[:MAX_LIST_ENTRIES]
        rest = names[:MAX_LIST_ENTRIES - len(shown)]
        return {"path": folder, "folders": shown, "files": rest, "more": len(dirs) + len(names) - len(shown) - len(rest)}

    return _look(read)


@app.get("/api/file")
def file(path: str):
    return _look(lambda sandbox: sandbox.view_file(path))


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
    def turn(abandoned):
        if request.patch is not None and request.patch != engine.staged_id():
            engine.turn_away(request.message, "That change was no longer the one waiting.")
            return "[Sandbox Refused] That change is no longer the one waiting, so nothing was done. Look at what is waiting now.", False
        before = len(engine.exchanges)
        reply = engine.process_input(request.message, aborted=abandoned)
        return reply, len(engine.exchanges) > before

    try:
        response, saved = turns.run(turn)
    except TurnBusy:
        return JSONResponse({"error": "The previous turn is still in progress."}, status_code=409)
    except TurnTimeout:
        return JSONResponse({"error": "This turn took too long. Nothing was saved."}, status_code=504)
    # A reply that was not saved is a command's answer or a refusal, and is no part of the conversation.
    return {
        "response": response,
        "saved": saved,
        "held": engine.held(),
        "vitals": _vitals_payload(),
        "workspace": engine.workspace_status(),
    }


@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    with open(os.path.join(static_dir, "index.html"), "r") as f:
        return HTMLResponse(f.read(), headers={"Cache-Control": "no-store"})
