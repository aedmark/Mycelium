from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
from .engine import SporeEngine
from mycelium.model_routes import attach_model_routes
from mycelium.turn_guard import TurnBusy, TurnGuard, TurnTimeout

app = FastAPI(title="Spore Technical")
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

class ChatRequest(BaseModel): message: str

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
    vitals = {
        "stamina": engine.physics.energy.stamina,
        "dopamine": engine.physics.energy.dopamine,
        "cortisol": engine.physics.energy.cortisol,
        "drag": engine.physics.space.narrative_drag
    }
    return {"response": response, "vitals": vitals}

@app.get("/", response_class=HTMLResponse)
async def serve_ui():
    with open(os.path.join(static_dir, "index.html"), "r") as f: return f.read()
