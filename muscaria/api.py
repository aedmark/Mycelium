import base64
import os
import re
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from mycelium.model_routes import attach_model_routes
from mycelium.paper_trail import attach_log_route
from mycelium.receipts import attach_diag_route
from mycelium.same_origin import SameOriginOnly
from mycelium.turn_guard import TurnBusy, TurnGuard, TurnTimeout
from .engine import MuscariaEngine

MAX_IMAGES_PER_TURN = 4
MAX_IMAGE_B64_CHARS = 5_600_000  # ~4 MiB raw image
_PICTURE_TYPES = (
    (rb"\x89PNG\r\n\x1a\n", "image/png"),
    (rb"\xff\xd8\xff", "image/jpeg"),
    (rb"GIF8[79]a", "image/gif"),
    (rb"RIFF.{4}WEBP", "image/webp"),
)
_DATA_URL_RE = re.compile(r"^data:image/(?:png|jpeg|jpg|webp|gif);base64,(.+)$", re.I | re.S)

app = FastAPI(title="Muscaria Creative")
app.add_middleware(SameOriginOnly)
engine = MuscariaEngine()
turns = TurnGuard()

static_dir = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=static_dir), name="static")
attach_model_routes(
    app,
    app_name="muscaria",
    get_llm=lambda: engine.llm,
    is_busy=lambda: turns.is_busy,
)
attach_diag_route(app, engine.ledger)
attach_log_route(app, engine.trail, "Muscaria")


class ChatRequest(BaseModel):
    message: str = ""
    images: list[str] = Field(default_factory=list, max_length=MAX_IMAGES_PER_TURN)


class HabitChoice(BaseModel):
    word: str = Field(max_length=80)
    choice: Literal["avoid", "fine", ""]


class FactChoice(BaseModel):
    id: str = Field(max_length=80)
    choice: Literal["keep", "skip", ""]


class FactCues(BaseModel):
    id: str = Field(max_length=80)
    words: str = Field(max_length=400)


class FactId(BaseModel):
    id: str = Field(max_length=80)


class Draft(BaseModel):
    text: str
    passed: list[str] = Field(default_factory=list, max_length=500)


class MorrieChoice(BaseModel):
    shown: bool


def _vitals_payload() -> dict[str, float]:
    return {
        "stamina": engine.physics.energy.stamina,
        "dopamine": engine.physics.energy.dopamine,
        "cortisol": engine.physics.energy.cortisol,
        "drag": engine.physics.space.narrative_drag,
    }


def _validate_images(images: list[str]) -> list[str]:
    cleaned: list[str] = []
    for raw in images:
        text = raw.strip()
        if not text:
            continue
        match = _DATA_URL_RE.match(text)
        b64_data = match.group(1) if match else text
        if len(b64_data) > MAX_IMAGE_B64_CHARS:
            raise ValueError("Attached image exceeds the 4 MiB limit.")
        try:
            decoded = base64.b64decode(b64_data, validate=True)
        except Exception as exc:
            raise ValueError("Attached image must be valid base64 image data.") from exc
        if not decoded:
            raise ValueError("Attached image is empty.")
        cleaned.append(b64_data)
    return cleaned


@app.get("/api/state")
def state():
    return JSONResponse(
        {
            "exchanges": [list(pair) for pair in engine.exchanges],
            "pictures": {turn: len(kept) for turn in range(len(engine.exchanges)) if (kept := engine.pictures(turn))},
            "styles": engine.styles,
            "can_undo": engine.can_undo_clear,
            "vitals": _vitals_payload(),
            "morrie": engine.morrie_shown,
        },
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/prompt")
def last_prompt():
    """What the Muse was sent for the last reply (P13-04)."""
    return JSONResponse(engine.reveal_codes(), headers={"Cache-Control": "no-store"})


@app.get("/api/habits")
def habits():
    """The images the model keeps falling into, and where they are on the page (P13-05)."""
    return JSONResponse(engine.habits(), headers={"Cache-Control": "no-store"})


@app.post("/api/habits")
def choose_habit(request: HabitChoice):
    try:
        with turns.exclusive():
            known = engine.choose_habit(request.word, request.choice)
    except TurnBusy:
        return JSONResponse({"error": "A reply is still being written. Choose again when it is done."}, status_code=409)
    if not known:
        return JSONResponse({"error": "That image is no longer one of the Muse's habits."}, status_code=404)
    return JSONResponse(engine.habits(), headers={"Cache-Control": "no-store"})


@app.get("/api/facts")
def facts():
    """The saved facts, the words that bring each one up, and what was said about it in this piece (P13-10)."""
    return JSONResponse(engine.facts(), headers={"Cache-Control": "no-store"})


def _change_fact(change) -> JSONResponse:
    try:
        with turns.exclusive():
            known = change()
    except TurnBusy:
        return JSONResponse({"error": "A reply is still being written. Try again when it is done."}, status_code=409)
    except ValueError as err:
        return JSONResponse({"error": str(err)}, status_code=422)
    if not known:
        return JSONResponse({"error": "That fact is no longer saved."}, status_code=404)
    return facts()


@app.post("/api/facts/here")
def choose_fact(request: FactChoice):
    return _change_fact(lambda: engine.choose_fact(request.id, request.choice))


@app.post("/api/facts/cues")
def cue_fact(request: FactCues):
    return _change_fact(lambda: engine.cue_fact(request.id, request.words))


@app.post("/api/facts/forget")
def forget_fact(request: FactId):
    return _change_fact(lambda: engine.forget_fact(request.id))


@app.post("/api/morrie")
def morrie(request: Draft):
    """Whether Morrie has a question about the words in the box. They are matched here and not kept."""
    return JSONResponse({"ask": engine.morrie_asks(request.text, request.passed)}, headers={"Cache-Control": "no-store"})


@app.post("/api/morrie/shown")
def show_morrie(request: MorrieChoice):
    engine.show_morrie(request.shown)
    return {"shown": engine.morrie_shown}


@app.get("/api/pictures/{turn}/{index}")
def picture(turn: int, index: int):
    kept = engine.pictures(turn)
    data = base64.b64decode(kept[index]) if 0 <= index < len(kept) else b""
    # The type comes from the bytes, so nothing but a picture is ever served as one.
    kind = next((kind for magic, kind in _PICTURE_TYPES if re.match(magic, data, re.S)), None)
    if kind is None:
        return JSONResponse({"error": "No such picture."}, status_code=404)
    return Response(data, media_type=kind, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.post("/api/session/new")
def new_session():
    try:
        with turns.exclusive():
            engine.reset_session()
    except TurnBusy:
        return JSONResponse({"error": "A turn is currently in progress."}, status_code=409)
    return JSONResponse(
        {"exchanges": [], "vitals": _vitals_payload()},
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
        images = _validate_images(request.images)
    except ValueError as err:
        return JSONResponse({"error": str(err)}, status_code=422)
    if not request.message.strip() and not images:
        return JSONResponse({"error": "Enter a prompt or attach an image."}, status_code=422)

    def write(abandoned) -> tuple[str, bool]:
        before = len(engine.exchanges)
        reply = engine.process_input(request.message, aborted=abandoned, images=images or None)
        return reply, len(engine.exchanges) > before

    try:
        response, saved = turns.run(write)
    except TurnBusy:
        return JSONResponse({"error": "The previous turn is still in progress."}, status_code=409)
    except TurnTimeout:
        return JSONResponse({"error": "This turn took too long. Nothing was saved."}, status_code=504)
    # A reply that was not saved is a command's answer or a refusal, and is no part of the piece being written.
    return {"response": response, "saved": saved, "vitals": _vitals_payload()}


@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    with open(os.path.join(static_dir, "index.html"), "r") as f:
        return HTMLResponse(f.read(), headers={"Cache-Control": "no-store"})
