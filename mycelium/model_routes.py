"""Shared FastAPI routes for inspecting and switching Ollama models."""

from __future__ import annotations

from typing import Callable

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .config import update_app_model
from .llm import OllamaInterface, list_ollama_models


class ModelSwitchRequest(BaseModel):
    model: str
    think: bool | None = None


def attach_model_routes(
    app: FastAPI,
    *,
    app_name: str,
    get_llm: Callable[[], OllamaInterface],
    is_busy: Callable[[], bool] | None = None,
) -> None:
    """Mount ``GET /api/models`` and ``POST /api/model`` on a FastAPI app."""

    @app.get("/api/models")
    def get_models():
        llm = get_llm()
        ok, models, err = list_ollama_models(llm.host)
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
