"""Unified Mycelium Hub: onboarding, model assignment, diagnostics, and mounted fruiting bodies.

Run with:
    mycelium
    # or: uvicorn mycelium_hub.app:app --host 127.0.0.1 --port 42069
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from lichen.checkpoint import CHECKPOINT_KEY as LICHEN_KEY
from lichen.api import app as lichen_app, engine as lichen_engine, turns as lichen_turns
from muscaria.api import app as muscaria_app, engine as muscaria_engine, turns as muscaria_turns
from muscaria.engine import IMAGE_PREFIX, SESSION_KEY as MUSCARIA_KEY
from mycelium.api import app as core_app
from mycelium.config import (
    DEFAULT_OLLAMA_HOST,
    REASONING_CHOICES,
    get_config_path,
    load_config,
    reasoning_label,
    resolve_llm_backend,
    save_config,
)
from mycelium.doctor import doctor_report
from mycelium.paper_trail import told
from mycelium.llm import list_models, ollama_reasoning_supported
from mycelium.model_routes import attach_ui_files
from mycelium.reset import FactoryReset, ResetRefused, ResetTarget
from mycelium.same_origin import SameOriginOnly
from mycelium.window import attach_window_routes
from spore.api import app as spore_app, engine as spore_engine, turns as spore_turns
from spore.engine import SESSION_KEY as SPORE_KEY

HUB_STATIC_DIR = Path(__file__).with_name("static")

APP_REGISTRY: dict[str, dict[str, Any]] = {
    "core": {
        "title": "Core Chat",
        "path": "/chat/",
        "description": "Talk things over. Remembers the facts you ask it to keep.",
        "get_llm": lambda: core_app.state.engine.llm,
        # D-005: Core Chat's prompt was chosen in a blind trial on this model (a note, not a default).
        "tested_with": "gemma4:12b",
        "get_ledger": lambda: core_app.state.engine.ledger,
    },
    "lichen": {
        "title": "Lichen",
        "path": "/lichen/",
        "description": "Play a text adventure, with a map, an inventory and a journal.",
        "get_llm": lambda: lichen_engine.llm,
        "get_ledger": lambda: lichen_engine.ledger,
    },
    "muscaria": {
        "title": "Muscaria",
        "path": "/muscaria/",
        "description": "Write with the Muse. Steer the style, and add pictures.",
        "get_llm": lambda: muscaria_engine.llm,
        "get_ledger": lambda: muscaria_engine.ledger,
    },
    "spore": {
        "title": "Spore",
        "path": "/spore/",
        "description": "Work on code in one folder. Dangerous steps wait for your OK.",
        "get_llm": lambda: spore_engine.llm,
        "get_ledger": lambda: spore_engine.ledger,
    },
}


def _last_message(exchanges: list[tuple[str, str]]) -> str | None:
    if not exchanges:
        return None
    return IMAGE_PREFIX.sub("", exchanges[-1][0]).strip() or "A picture"


def _lichen_scene() -> str | None:
    if lichen_engine.story is not None:
        return lichen_engine.story.scene
    room = lichen_engine.cartographer.get_room(lichen_engine.cartographer.current_room)
    return room.name if room else None


def _recent() -> list[dict[str, Any]]:
    """Where the person left off, newest first. Reads only what the apps already save.

    Core Chat is missing on purpose: only the browser knows which chats are its own, so the page adds them.
    """
    found = []
    for key, engine, record, title in (
        ("lichen", lichen_engine, LICHEN_KEY, _lichen_scene()),
        ("muscaria", muscaria_engine, MUSCARIA_KEY, _last_message(muscaria_engine.exchanges)),
        ("spore", spore_engine, SPORE_KEY, _last_message(spore_engine.exchanges)),
    ):
        saved_at = engine.store.record_saved_at(record) if title else None
        if saved_at is not None:
            found.append({"app": key, "title": " ".join(title.split())[:72], "saved_at": saved_at})
    return sorted(found, key=lambda item: item["saved_at"], reverse=True)


def _reset_targets() -> dict[str, ResetTarget]:
    core = core_app.state
    return {
        "core": ResetTarget("Core Chat", core.database, core.exclusive, core.reload),
        **{
            key: ResetTarget(APP_REGISTRY[key]["title"], Path(engine.store.path), turns.exclusive, engine.reload)
            for key, engine, turns in (
                ("lichen", lichen_engine, lichen_turns),
                ("muscaria", muscaria_engine, muscaria_turns),
                ("spore", spore_engine, spore_turns),
            )
        },
    }


class ResetLook(BaseModel):
    apps: list[str]


class ResetConfirm(ResetLook):
    token: str
    word: str


class BackupRestore(BaseModel):
    backup_id: str


class BackupDelete(BackupRestore):
    word: str


class AppModelChoice(BaseModel):
    # Empty means "use the default model".
    model: str = ""
    # P10-07: on, off or model (decides). ``think`` is the older form (false or null) kept for old callers.
    reasoning: Literal["on", "off", "model"] | None = None
    think: bool | None = None

    def think_value(self) -> bool | None:
        return REASONING_CHOICES[self.reasoning] if self.reasoning is not None else self.think


class OnboardRequest(BaseModel):
    ollama_host: str | None = None
    # Mycelium ships no model, so the person chooses one here; each app may override it.
    default_model: str
    models: dict[str, AppModelChoice] = {}


def _build_status() -> dict[str, Any]:
    cfg = load_config()
    host = cfg.get("ollama_host") or DEFAULT_OLLAMA_HOST
    backend = resolve_llm_backend()
    ollama_ok, available, ollama_error = list_models(host, backend)

    apps_payload: dict[str, dict[str, Any]] = {}
    for key, meta in APP_REGISTRY.items():
        llm = meta["get_llm"]()
        apps_payload[key] = {
            "title": meta["title"],
            "path": meta["path"],
            "description": meta["description"],
            "model": llm.model,
            "think": llm.think,
            "reasoning": reasoning_label(llm.think),
            "override": cfg["models"].get(key, {}).get("model", ""),
            "tested_with": meta.get("tested_with"),
        }

    return {
        "onboarded": bool(cfg.get("onboarded", False)),
        "default_model": cfg.get("default_model", ""),
        # Setup is shown until every app has a model, whatever the onboarded flag says.
        "needs_setup": not cfg.get("onboarded", False) or any(not a["model"] for a in apps_payload.values()),
        "config_path": str(get_config_path()),
        "ollama_ok": ollama_ok,
        "llm_backend": backend,
        "ollama_host": host,
        "ollama_error": ollama_error,
        "available_models": available,
        # Which installed models have a reasoning mode, so the switch can say "On" means nothing for the rest.
        "reasoning_models": (
            {name: ollama_reasoning_supported(host, name) for name in available} if backend == "ollama" else {}
        ),
        "apps": apps_payload,
    }


def create_hub_app() -> FastAPI:
    hub = FastAPI(title="Mycelium Network Hub")
    hub.add_middleware(SameOriginOnly)

    attach_ui_files(hub)
    attach_window_routes(hub)
    hub.state.busy = lambda: core_app.state.busy() or any(t.is_busy for t in (lichen_turns, muscaria_turns, spore_turns))

    @hub.get("/api/hub/recent")
    def hub_recent():
        return JSONResponse({"recent": _recent()}, headers={"Cache-Control": "no-store"})

    @hub.get("/api/hub/status")
    def hub_status():
        return JSONResponse(_build_status(), headers={"Cache-Control": "no-store"})

    @hub.get("/api/hub/doctor")
    def hub_doctor(probe: bool = False):
        cfg = load_config()
        host = cfg.get("ollama_host") or DEFAULT_OLLAMA_HOST
        report = doctor_report(host=host, backend=resolve_llm_backend(), probe_chat=probe)
        for title, trail in (("Core Chat", core_app.state.engine.trail), ("Lichen", lichen_engine.trail),
                             ("Muscaria", muscaria_engine.trail), ("Spore", spore_engine.trail)):
            checked = trail.check()
            problems = told(checked)
            lines = f"{checked['lines']} line{'' if checked['lines'] == 1 else 's'}"
            report["checks"].append({
                "name": f"Paper trail: {title}", "status": "WARN" if problems else "OK",
                "detail": " ".join(problems) or (f"{lines}, as written." if checked["lines"] else "No commands yet."), "fix": "",
            })
            if problems and report["status"] == "OK":
                report["status"] = "WARN"
        return JSONResponse(report, headers={"Cache-Control": "no-store"})

    @hub.get("/api/hub/diag")
    def hub_diag():
        apps = {key: meta["get_ledger"]().scorecard() for key, meta in APP_REGISTRY.items()}
        return JSONResponse({"apps": apps}, headers={"Cache-Control": "no-store"})

    @hub.post("/api/hub/onboard")
    def hub_onboard(request: OnboardRequest):
        cfg = load_config()
        host = (request.ollama_host or cfg.get("ollama_host") or DEFAULT_OLLAMA_HOST).strip().rstrip("/")
        if not host:
            return JSONResponse({"error": "Ollama host must not be empty."}, status_code=422)

        default_model = request.default_model.strip()
        if not default_model:
            return JSONResponse({"error": "Choose a default model."}, status_code=422)
        for app_key in request.models:
            if app_key not in APP_REGISTRY:
                return JSONResponse({"error": f"Unknown app '{app_key}'."}, status_code=422)
        chosen = {default_model} | {c.model.strip() for c in request.models.values() if c.model.strip()}
        ok, available, _ = list_models(host, resolve_llm_backend())
        missing = sorted(m for m in chosen if ok and available and m not in available)
        if missing:
            # Catch a typo or an unpulled model now, not on the first turn.
            return JSONResponse(
                {"error": f"Not installed on {host}: {', '.join(missing)}. Pull it first (ollama pull <model>)."},
                status_code=422,
            )

        cfg["default_model"] = default_model
        for app_key in APP_REGISTRY:
            choice = request.models.get(app_key)
            if choice is not None:
                cfg["models"][app_key] = {"model": choice.model.strip(), "think": choice.think_value()}

        cfg["ollama_host"] = host
        cfg["onboarded"] = True
        save_config(cfg)

        for app_key, meta in APP_REGISTRY.items():
            saved_entry = cfg["models"][app_key]
            llm = meta["get_llm"]()
            llm.set_model(saved_entry["model"] or default_model, think=saved_entry["think"], host=host)

        return JSONResponse(_build_status(), headers={"Cache-Control": "no-store"})

    targets = _reset_targets()
    factory = FactoryReset(targets, targets["core"].path.parent / "mycelium-backups")

    # These run on the event loop on purpose: Lichen starts, opens and clears adventures there, so nothing can
    # save a new one while a reset is under way. Turns on worker threads are kept out by each app's guard.
    @hub.exception_handler(ResetRefused)
    async def reset_refused(_: Request, error: ResetRefused):
        return JSONResponse({"error": str(error)}, status_code=error.status)

    @hub.get("/api/hub/reset")
    async def reset_overview():
        return JSONResponse(factory.overview(), headers={"Cache-Control": "no-store"})

    @hub.post("/api/hub/reset/look")
    async def reset_look(request: ResetLook):
        return JSONResponse(factory.look(request.apps), headers={"Cache-Control": "no-store"})

    @hub.post("/api/hub/reset")
    async def reset_confirm(request: ResetConfirm):
        return JSONResponse(factory.reset(request.apps, request.token, request.word))

    @hub.post("/api/hub/reset/restore")
    async def reset_restore(request: BackupRestore):
        return JSONResponse(factory.restore(request.backup_id))

    @hub.post("/api/hub/reset/delete-backup")
    async def reset_delete_backup(request: BackupDelete):
        factory.delete_backup(request.backup_id, request.word)
        return {"deleted": True}

    @hub.get("/")
    async def serve_hub():
        return FileResponse(
            HUB_STATIC_DIR / "index.html",
            media_type="text/html",
            headers={"Cache-Control": "no-store"},
        )

    hub.mount("/chat", core_app)
    hub.mount("/lichen", lichen_app)
    hub.mount("/muscaria", muscaria_app)
    hub.mount("/spore", spore_app)
    return hub


app = create_hub_app()
