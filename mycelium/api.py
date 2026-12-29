import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Lock
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .adventure_snapshot import AdventureSnapshot
from .chat_intake import has_credential
from .chat_store import ChatStore
from .checkin import CheckInState
from .config import resolve_db_path
from .core_engine import MAX_MESSAGE_CHARS, ChatSession, ChatTurnError, MyceliumEngine
from .gate import StageArbiter
from .memory_zones import GLOBAL_SCOPE, MemoryZoneStore
from .model_routes import attach_model_routes
from .receipts import attach_diag_route
from .same_origin import SameOriginOnly
from .somatic_budget import PartnerState
from .turn_guard import TurnBusy


STATIC_DIR = Path(__file__).with_name("static")
CHAT_DATABASE = resolve_db_path(
    "mycelium-chat.db",
    env_var="MYCELIUM_CHAT_DB",
    repo_dir=Path(__file__).resolve().parent.parent,
)


class ChatRequest(BaseModel):
    message: str = Field(max_length=MAX_MESSAGE_CHARS)
    session_id: UUID | None = None
    expected_exchanges: int | None = Field(default=None, ge=0)


class ResumeRequest(BaseModel):
    session_id: UUID


class SavedChatsRequest(BaseModel):
    session_ids: list[UUID]


class SnapshotRequest(ResumeRequest):
    snapshot: AdventureSnapshot


class MemoryActionRequest(BaseModel):
    memory_id: str
    session_id: UUID | None = None
    global_scope: bool = True


def chat_error(code: str, message: str, status: int, session: ChatSession | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}}
    if session is not None:
        body["vitals"] = session.vitals()
    return JSONResponse(body, status_code=status)


def create_app(
    engine: MyceliumEngine | None = None, *, database: Path = CHAT_DATABASE
) -> FastAPI:
    app = FastAPI(title="Mycelium Core")
    app.add_middleware(SameOriginOnly)
    engine = engine if engine is not None else MyceliumEngine()
    resolved_db = database.resolve()
    if engine.memory_zones is None:
        engine.memory_zones = MemoryZoneStore(resolved_db)
    app.state.engine = engine
    store = ChatStore(resolved_db)
    active_turns: set[UUID] = set()
    active_turns_lock = Lock()
    # Keep PartnerState, CheckInState, StageArbiter, and consolidation cursor in memory per session
    # so bounded /checkin transcripts stay strictly ephemeral unless explicitly kept.
    ephemeral_state: dict[UUID, dict[str, object]] = {}
    ephemeral_lock = Lock()
    # The last clear of each chat, for one undo. Held in memory only, so clearing leaves no copy on disk.
    cleared: dict[UUID, tuple[list[tuple[str, str]], dict[str, int], int]] = {}
    held_still = False

    @contextmanager
    def exclusive():
        """Keep every chat still for a factory reset or a restore."""
        nonlocal held_still
        with active_turns_lock:
            if held_still or active_turns:
                raise TurnBusy()
            held_still = True
        try:
            yield
        finally:
            with active_turns_lock:
                held_still = False

    def forget_open_chats() -> None:
        with ephemeral_lock:
            ephemeral_state.clear()
            cleared.clear()

    app.state.database = resolved_db
    app.state.exclusive = exclusive
    app.state.reload = forget_open_chats

    def attach_ephemeral(session_id: UUID, session: ChatSession) -> None:
        session.session_scope = f"chat:{session_id}"
        with ephemeral_lock:
            state = ephemeral_state.get(session_id)
            if state is None:
                ephemeral_state[session_id] = {
                    "partner": session.partner,
                    "checkin": session.checkin,
                    "arbiter": session.arbiter,
                    "consolidated_up_to": session.consolidated_up_to,
                }
            else:
                session.partner = state["partner"]  # type: ignore[assignment]
                session.checkin = state["checkin"]  # type: ignore[assignment]
                session.arbiter = state["arbiter"]  # type: ignore[assignment]
                session.consolidated_up_to = int(state["consolidated_up_to"])  # type: ignore[arg-type]

    def sync_ephemeral(session_id: UUID, session: ChatSession) -> None:
        with ephemeral_lock:
            state = ephemeral_state.get(session_id)
            if state is not None:
                state["consolidated_up_to"] = session.consolidated_up_to

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    attach_model_routes(
        app,
        app_name="core",
        get_llm=lambda: engine.llm,
        is_busy=lambda: bool(active_turns),
    )
    attach_diag_route(app, engine.ledger)

    @contextmanager
    def open_session(session_id: UUID):
        with active_turns_lock:
            if held_still or session_id in active_turns:
                raise ChatTurnError("turn_in_progress", "The current turn is still in progress.", 409)
            active_turns.add(session_id)
        try:
            saved = store.load(session_id)
            if saved is None:
                raise ChatTurnError("session_expired", "This chat could not be found. Open a saved chat or start a new one.", 404)
            session, revision = saved
            attach_ephemeral(session_id, session)
            yield session, revision
            sync_ephemeral(session_id, session)
        finally:
            with active_turns_lock:
                active_turns.remove(session_id)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, _error: RequestValidationError):
        # Validation errors may include the original input, including credentials.
        return chat_error(
            "invalid_request",
            f"Send a message of up to {MAX_MESSAGE_CHARS:,} characters and a valid session ID if one was issued.",
            422,
        )

    @app.exception_handler(sqlite3.Error)
    async def storage_error(_: Request, _error: sqlite3.Error):
        return chat_error("storage_unavailable", "Chat storage is unavailable. Reconnect and try again.", 503)

    @app.post("/api/chat/resume")
    def resume_chat(request: ResumeRequest):
        try:
            with open_session(request.session_id) as (session, _):
                body = {
                    "exchanges": session.exchanges,
                    "vitals": session.vitals(),
                    "checkin": session.checkin.status_payload(),
                }
                if session.adventure_snapshot is not None:
                    body["adventure_snapshot"] = session.adventure_snapshot.model_dump(mode="json")
                return JSONResponse(body, headers={"Cache-Control": "no-store"})
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.post("/api/chat/session")
    def start_session():
        session_id = uuid4()
        store.create(session_id, ChatSession())
        return {"session_id": str(session_id)}

    @app.post("/api/chat/snapshot")
    def attach_snapshot(request: SnapshotRequest):
        # Serialize only the validated projection. Unknown fields are rejected during intake.
        snapshot = request.snapshot
        if has_credential(snapshot.model_dump_json()):
            return chat_error("credential_withheld", "This snapshot appears to contain a credential.", 422)
        try:
            with open_session(request.session_id) as (session, revision):
                session.adventure_snapshot = snapshot
                if not store.save(request.session_id, session, revision):
                    return chat_error("transcript_changed", "This chat changed. Reconnecting…", 409)
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)
        return JSONResponse(
            {"adventure_snapshot": snapshot.model_dump(mode="json")},
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/chat/saved")
    def saved_chats(request: SavedChatsRequest):
        return JSONResponse(
            {"chats": store.titles(request.session_ids)}, headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/chat/delete")
    def delete_chat(request: ResumeRequest):
        try:
            with open_session(request.session_id) as (_, revision):
                if not store.delete(request.session_id, revision):
                    return chat_error("transcript_changed", "This chat changed. Try again.", 409)
            if engine.memory_zones is not None:
                engine.memory_zones.purge_scope(f"chat:{request.session_id}")
            with ephemeral_lock:
                ephemeral_state.pop(request.session_id, None)
                cleared.pop(request.session_id, None)
            return {"deleted": True}
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.post("/api/chat/clear")
    def clear_chat(request: ResumeRequest):
        """Empty a chat's messages. Its vitals, saved facts and Lichen snapshot stay."""
        try:
            with open_session(request.session_id) as (session, revision):
                exchanges, consolidated = session.exchanges, session.consolidated_up_to
                session.exchanges, session.consolidated_up_to = [], 0
                if not store.save(request.session_id, session, revision):
                    return chat_error("transcript_changed", "This chat changed. Nothing was cleared.", 409)
                turns = engine.memory_zones.detach_turns(f"chat:{request.session_id}") if engine.memory_zones else {}
                with ephemeral_lock:
                    # A private check-in is part of what was said, so it goes too, and an undo cannot return it.
                    ephemeral_state.pop(request.session_id, None)
                    if exchanges:
                        cleared[request.session_id] = (exchanges, turns, consolidated)
            return JSONResponse({"cleared": bool(exchanges)}, headers={"Cache-Control": "no-store"})
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.post("/api/chat/unclear")
    def undo_clear(request: ResumeRequest):
        try:
            with open_session(request.session_id) as (session, revision):
                with ephemeral_lock:
                    kept = cleared.get(request.session_id)
                if kept is None or session.exchanges:
                    return chat_error("nothing_to_undo", "There is no cleared chat to bring back.", 409)
                session.exchanges, turns, session.consolidated_up_to = kept
                if not store.save(request.session_id, session, revision):
                    return chat_error("transcript_changed", "This chat changed. Try again.", 409)
                if engine.memory_zones is not None:
                    engine.memory_zones.attach_turns(turns)
                with ephemeral_lock:
                    cleared.pop(request.session_id, None)
            return JSONResponse({"restored": True}, headers={"Cache-Control": "no-store"})
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.get("/api/memories")
    def list_memories(session_id: UUID | None = None):
        scopes = [GLOBAL_SCOPE]
        if session_id is not None:
            scopes.insert(0, f"chat:{session_id}")
        entries = (
            engine.memory_zones.list_entries(scopes, zone="sutra", limit=50)
            if engine.memory_zones is not None
            else []
        )
        return JSONResponse(
            {"memories": [e.to_dict() for e in entries]},
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/memories/pin")
    def pin_memory(request: MemoryActionRequest):
        if engine.memory_zones is None:
            return chat_error("memory_unavailable", "Memory zones are not configured.", 503)
        allowed = [GLOBAL_SCOPE]
        fallback = None
        if request.session_id is not None:
            fallback = f"chat:{request.session_id}"
            allowed.insert(0, fallback)
        ok = engine.memory_zones.pin_global(
            request.memory_id,
            allowed_scopes=allowed,
            to_global=request.global_scope,
            fallback_scope=fallback,
        )
        if not ok:
            return chat_error("memory_not_found", "Memory item not found.", 404)
        return JSONResponse({"updated": True}, headers={"Cache-Control": "no-store"})

    @app.post("/api/memories/forget")
    def forget_memory(request: MemoryActionRequest):
        if engine.memory_zones is None:
            return chat_error("memory_unavailable", "Memory zones are not configured.", 503)
        allowed = [GLOBAL_SCOPE]
        if request.session_id is not None:
            allowed.insert(0, f"chat:{request.session_id}")
        ok = engine.memory_zones.forget(request.memory_id, allowed_scopes=allowed)
        if not ok:
            return chat_error("memory_not_found", "Memory item not found.", 404)
        return JSONResponse({"deleted": True}, headers={"Cache-Control": "no-store"})

    @app.post("/api/chat")
    def chat(request: ChatRequest):
        text = request.message.strip()
        if not text:
            return chat_error("empty_message", "Enter a message to continue.", 422)

        session_id = request.session_id
        if session_id is None:
            prospective_id = uuid4()
            session = ChatSession(session_scope=f"chat:{prospective_id}")
            with active_turns_lock:
                if held_still:
                    return chat_error("turn_in_progress", "Mycelium is being reset. Try again in a moment.", 409)
                active_turns.add(prospective_id)
            try:
                response = engine.process_input(text, session)
                store.create(prospective_id, session)
            except ChatTurnError as error:
                return chat_error(error.code, str(error), error.status, session)
            finally:
                with active_turns_lock:
                    active_turns.discard(prospective_id)
            attach_ephemeral(prospective_id, session)
            return {
                "response": response,
                "vitals": session.vitals(),
                "session_id": str(prospective_id),
                "exchanges_count": len(session.exchanges),
                "checkin": session.checkin.status_payload(),
            }

        try:
            with open_session(session_id) as (session, revision):
                if request.expected_exchanges is not None and request.expected_exchanges != len(session.exchanges):
                    return chat_error("transcript_changed", "This chat has a newer reply. Reconnecting…", 409)
                try:
                    response = engine.process_input(text, session)
                except ChatTurnError as error:
                    if error.code != "credential_withheld" and not store.save(session_id, session, revision):
                        return chat_error("transcript_changed", "This chat changed. Reconnecting…", 409)
                    return chat_error(error.code, str(error), error.status, session)
                if not store.save(session_id, session, revision):
                    return chat_error("transcript_changed", "This chat changed. Reconnecting…", 409)
                if session.exchanges:
                    with ephemeral_lock:
                        cleared.pop(session_id, None)
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

        return {
            "response": response,
            "vitals": session.vitals(),
            "session_id": str(session_id),
            "exchanges_count": len(session.exchanges),
            "checkin": session.checkin.status_payload(),
        }

    @app.get("/")
    async def serve_ui():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html", headers={"Cache-Control": "no-store"})

    return app


app = create_app()
