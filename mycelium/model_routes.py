"""Shared FastAPI routes for inspecting and switching Ollama models."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .config import KEEP, REASONING_CHOICES, reasoning_label, update_app_model
from .llm import OllamaInterface, OpenAIInterface

_STATIC = Path(__file__).with_name("static")
# Scripts and styles every page may load. A fixed list, so no request can name another file.
_UI_FILES = {
    "safe_markdown.js": "application/javascript",
    "reasoning_switch.js": "application/javascript",
    "works98.js": "application/javascript",
    "works98_guest.js": "application/javascript",
    "works98.css": "text/css",
}


class ModelSwitchRequest(BaseModel):
    model: str
    # P10-07: on, off or model (decides). Omitted keeps the current setting, so a model switch alone
    # never changes reasoning. ``think`` is the older boolean form: true or false only.
    reasoning: Literal["on", "off", "model"] | None = None
    think: bool | None = None


def _reasoning_payload(llm: Any) -> dict[str, Any]:
    supported = llm.reasoning_supported() if callable(getattr(llm, "reasoning_supported", None)) else None
    return {"think": llm.think, "reasoning": reasoning_label(llm.think), "supports_reasoning": supported}


def attach_ui_files(app: FastAPI) -> None:
    """Serve the shared UI files at ``/api/ui/<name>``, from each app itself so it also works without the Hub."""

    @app.get("/api/ui/{name}")
    def ui_file(name: str):
        if name not in _UI_FILES:
            return JSONResponse({"error": "No such file."}, status_code=404)
        return FileResponse(_STATIC / name, media_type=_UI_FILES[name], headers={"Cache-Control": "no-store"})


def attach_model_routes(
    app: FastAPI,
    *,
    app_name: str,
    get_llm: Callable[[], OllamaInterface | OpenAIInterface],
    is_busy: Callable[[], bool] | None = None,
) -> None:
    """Mount ``GET /api/models``, ``POST /api/model``, and shared UI helper scripts on a FastAPI app."""

    attach_ui_files(app)

    @app.get("/api/models")
    def get_models():
        llm = get_llm()
        ok, models, err = llm.list_models()
        available = list(models)
        if llm.model and llm.model not in available:
            available.insert(0, llm.model)
        return JSONResponse(
            {
                "app": app_name,
                "current": llm.model,
                **_reasoning_payload(llm),
                "available": available,
                "ollama_ok": ok,
                "backend": getattr(llm, "backend", "ollama"),
                "host": llm.host,
                "error": err,
            },
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/model")
    def switch_model(request: ModelSwitchRequest):
        clean_model = request.model.strip()
        if not clean_model:
            return JSONResponse({"error": "Model name must not be empty."}, status_code=422)
        if is_busy is not None and is_busy():
            return JSONResponse({"error": "A turn is currently in progress."}, status_code=409)

        if request.reasoning is not None:
            think: Any = REASONING_CHOICES[request.reasoning]
        elif request.think is not None:
            think = request.think
        else:
            think = KEEP
        llm = get_llm()
        llm.set_model(clean_model, think=think)
        update_app_model(app_name, clean_model, think=think)
        return JSONResponse(
            {
                "app": app_name,
                "current": llm.model,
                **_reasoning_payload(llm),
            },
            headers={"Cache-Control": "no-store"},
        )
