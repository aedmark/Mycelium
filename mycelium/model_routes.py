"""Shared FastAPI routes for inspecting and switching Ollama models."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .config import update_app_model
from .llm import OllamaInterface, OpenAIInterface

_SAFE_MARKDOWN_JS = Path(__file__).with_name("static") / "safe_markdown.js"


class ModelSwitchRequest(BaseModel):
    model: str
    think: bool | None = None


def attach_model_routes(
    app: FastAPI,
    *,
    app_name: str,
    get_llm: Callable[[], OllamaInterface | OpenAIInterface],
    is_busy: Callable[[], bool] | None = None,
) -> None:
    """Mount ``GET /api/models``, ``POST /api/model``, and shared UI helper scripts on a FastAPI app."""

    @app.get("/api/ui/safe_markdown.js")
    def safe_markdown_script():
        return FileResponse(
            _SAFE_MARKDOWN_JS,
            media_type="application/javascript",
            headers={"Cache-Control": "no-store"},
        )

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
                "think": llm.think,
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

        llm = get_llm()
        llm.set_model(clean_model, think=request.think)
        update_app_model(app_name, clean_model, think=request.think)
        return JSONResponse(
            {
                "app": app_name,
                "current": llm.model,
                "think": llm.think,
            },
            headers={"Cache-Control": "no-store"},
        )
