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
from .core_engine import MAX_MESSAGE_CHARS, ChatSession, ChatTurnError, MyceliumEngine
from .gate import StageArbiter
from .model_routes import attach_model_routes
from .receipts import attach_diag_route
from .somatic_budget import PartnerState


STATIC_DIR = Path(__file__).with_name("static")
CHAT_DATABASE = Path(__file__).resolve().parent.parent / "mycelium-chat.db"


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


def chat_error(code: str, message: str, status: int, session: ChatSession | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}}
    if session is not None:
        body["vitals"] = session.vitals()
    return JSONResponse(body, status_code=status)


def create_app(
    engine: MyceliumEngine | None = None, *, database: Path = CHAT_DATABASE
) -> FastAPI:
    app = FastAPI(title="Mycelium Core")
    engine = engine if engine is not None else MyceliumEngine()
    app.state.engine = engine
    store = ChatStore(database.resolve())
    active_turns: set[UUID] = set()
    active_turns_lock = Lock()
    # Keep PartnerState, CheckInState, and StageArbiter in memory per session ID so bounded
    # /checkin transcripts stay strictly ephemeral unless the user explicitly sends /checkin keep.
    ephemeral_state: dict[UUID, tuple[PartnerState, CheckInState, StageArbiter]] = {}
    ephemeral_lock = Lock()

    def attach_ephemeral(session_id: UUID, session: ChatSession) -> None:
        with ephemeral_lock:
            state = ephemeral_state.get(session_id)
            if state is None:
                state = (session.partner, session.checkin, session.arbiter)
                ephemeral_state[session_id] = state
            else:
                session.partner, session.checkin, session.arbiter = state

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
            if session_id in active_turns:
                raise ChatTurnError("turn_in_progress", "The current turn is still in progress.", 409)
            active_turns.add(session_id)
        try:
            saved = store.load(session_id)
            if saved is None:
                raise ChatTurnError("session_expired", "This chat could not be found. Open a saved chat or start a new one.", 404)
            session, revision = saved
            attach_ephemeral(session_id, session)
            yield session, revision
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
            with ephemeral_lock:
                ephemeral_state.pop(request.session_id, None)
            return {"deleted": True}
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.post("/api/chat")
    def chat(request: ChatRequest):
        text = request.message.strip()
        if not text:
            return chat_error("empty_message", "Enter a message to continue.", 422)

        session_id = request.session_id
        if session_id is None:
            session = ChatSession()
            try:
                response = engine.process_input(text, session)
            except ChatTurnError as error:
                return chat_error(error.code, str(error), error.status, session)
            session_id = uuid4()
            store.create(session_id, session)
            attach_ephemeral(session_id, session)
            return {
                "response": response,
                "vitals": session.vitals(),
                "session_id": str(session_id),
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
