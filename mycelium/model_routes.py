"""Shared FastAPI routes for inspecting and switching Ollama models."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .config import KEEP, REASONING_CHOICES, reasoning_label, update_app_model
from .llm import OllamaInterface, OpenAIInterface

_SAFE_MARKDOWN_JS = Path(__file__).with_name("static") / "safe_markdown.js"
_REASONING_SWITCH_JS = Path(__file__).with_name("static") / "reasoning_switch.js"


class ModelSwitchRequest(BaseModel):
    model: str
    # P10-07: on, off or model (decides). Omitted keeps the current setting, so a model switch alone
    # never changes reasoning. ``think`` is the older boolean form: true or false only.
    reasoning: Literal["on", "off", "model"] | None = None
    think: bool | None = None


def _reasoning_payload(llm: Any) -> dict[str, Any]:
    supported = llm.reasoning_supported() if callable(getattr(llm, "reasoning_supported", None)) else None
    return {"think": llm.think, "reasoning": reasoning_label(llm.think), "supports_reasoning": supported}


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

    @app.get("/api/ui/reasoning_switch.js")
    def reasoning_switch_script():
        return FileResponse(
            _REASONING_SWITCH_JS,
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
