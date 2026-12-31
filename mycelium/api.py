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
from .memory_zones import GLOBAL_SCOPE, MAX_SUTRA_CHARS, MemoryZoneStore, NotesUnread
from .model_routes import attach_model_routes
from .paper_trail import APPROVED, PERSON, TrailUnwritable, attach_check_route
from .receipts import attach_diag_route
from .same_origin import SameOriginOnly
from .somatic_budget import PartnerState
from .suggest import may_be_offered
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
    # True when this command was suggested under a reply and the person said yes.
    suggested: bool = False


class ResumeRequest(BaseModel):
    session_id: UUID


class OfferRequest(ResumeRequest):
    # The offer is for the reply the page is showing, and for no other.
    expected_exchanges: int = Field(ge=1)


class LogRequest(BaseModel):
    # None before the first message, when no chat has an ID yet.
    session_id: UUID | None = None
    before: int | None = None


class SavedChatsRequest(BaseModel):
    session_ids: list[UUID]


class SnapshotRequest(ResumeRequest):
    snapshot: AdventureSnapshot


class MemoryActionRequest(BaseModel):
    memory_id: str
    session_id: UUID | None = None
    global_scope: bool = True


class NewMemoryRequest(BaseModel):
    content: str
    session_id: UUID
    global_scope: bool = False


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
    cleared: dict[UUID, tuple[list[tuple[str, str]], dict[int, list[tuple[str, float]]], dict[str, int], int]] = {}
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
    app.state.busy = lambda: bool(active_turns)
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
                    "sent": session.sent,
                }
            else:
                session.partner = state["partner"]  # type: ignore[assignment]
                session.checkin = state["checkin"]  # type: ignore[assignment]
                session.arbiter = state["arbiter"]  # type: ignore[assignment]
                session.consolidated_up_to = int(state["consolidated_up_to"])  # type: ignore[arg-type]
                session.sent = state["sent"]  # type: ignore[assignment]

    def sync_ephemeral(session_id: UUID, session: ChatSession) -> None:
        with ephemeral_lock:
            state = ephemeral_state.get(session_id)
            if state is not None:
                state["consolidated_up_to"] = session.consolidated_up_to
                state["sent"] = session.sent

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    attach_model_routes(
        app,
        app_name="core",
        get_llm=lambda: engine.llm,
        is_busy=lambda: bool(active_turns),
    )
    attach_diag_route(app, engine.ledger)
    attach_check_route(app, engine.trail, "Core Chat")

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

    @app.exception_handler(TrailUnwritable)
    async def unlogged(_: Request, _error: TrailUnwritable):
        # Nobody typed this command, so it does not run without its line in the paper trail (D-030).
        return chat_error("storage_unavailable", "The paper trail could not be written, so nothing was done.", 503)

    @app.exception_handler(sqlite3.Error)
    async def storage_error(_: Request, _error: sqlite3.Error):
        return chat_error("storage_unavailable", "Chat storage is unavailable. Reconnect and try again.", 503)

    @app.post("/api/chat/resume")
    def resume_chat(request: ResumeRequest):
        try:
            with open_session(request.session_id) as (session, _):
                with ephemeral_lock:
                    can_undo = request.session_id in cleared and not session.exchanges
                body = {
                    "exchanges": session.exchanges,
                    "cards": session.cards,
                    "can_undo": can_undo,
                    "vitals": session.vitals(),
                    "checkin": session.checkin.status_payload(),
                }
                if session.adventure_snapshot is not None:
                    body["adventure_snapshot"] = session.adventure_snapshot.model_dump(mode="json")
                return JSONResponse(body, headers={"Cache-Control": "no-store"})
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.post("/api/chat/prompt")
    def last_prompt(request: ResumeRequest):
        """What the model was sent for the last reply (P13-04).

        It never holds the chat, because a pane that only looks must not turn away a message sent at the same moment.
        """
        saved = store.load(request.session_id)
        if saved is None:
            return chat_error("session_expired", "This chat could not be found.", 404)
        session = saved[0]
        session.session_scope = f"chat:{request.session_id}"
        with ephemeral_lock:
            state = ephemeral_state.get(request.session_id)
            if state is not None:
                session.checkin, session.sent = state["checkin"], state["sent"]  # type: ignore[assignment]
        sent = session.sent
        shown = engine.reveal_codes(session)
        if shown["let_go"]:
            with ephemeral_lock:
                # A reply that finished meanwhile has put its own prompt there.
                if state is not None and state["sent"] is sent:
                    state["sent"] = None
        return JSONResponse(shown, headers={"Cache-Control": "no-store"})

    @app.post("/api/chat/offer")
    def offer(request: OfferRequest):
        """What to show under the last reply, if its message asked for a command in plain words (P14-03).

        Only a look: it runs nothing and never holds the chat, so a message sent meanwhile is not turned away.
        """
        saved = store.load(request.session_id)
        if saved is None:
            return chat_error("session_expired", "This chat could not be found.", 404)
        session = saved[0]
        if len(session.exchanges) != request.expected_exchanges:
            return JSONResponse({"offer": None}, headers={"Cache-Control": "no-store"})
        session.session_scope = f"chat:{request.session_id}"
        with ephemeral_lock:
            state = ephemeral_state.get(request.session_id)
            if state is not None:
                session.checkin = state["checkin"]  # type: ignore[assignment]
        message, reply = session.exchanges[-1]
        return JSONResponse({"offer": engine.suggest(message, reply, session)}, headers={"Cache-Control": "no-store"})

    @app.post("/api/chat/log")
    def paper_trail(request: LogRequest):
        """Every command, newest first (P14-01). A chat's ID is what opens it, so another chat's line gives away neither
        that ID nor the words of a fact kept to it."""
        trail = engine.trail.read(request.before)
        for entry in trail["entries"]:
            if entry["kind"] == "unreadable":
                continue
            if (scope := entry.pop("scope", "")).startswith("chat:") and scope != f"chat:{request.session_id}":
                entry["elsewhere"] = True
                for fact in entry["facts"]:
                    if not fact.get("everywhere"):
                        fact["words"] = None
                        fact["hidden"] = fact["did"] != "forgot"
        return JSONResponse(trail, headers={"Cache-Control": "no-store"})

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

    @app.post("/api/chat/snapshot/remove")
    def remove_snapshot(request: ResumeRequest):
        try:
            with open_session(request.session_id) as (session, revision):
                session.adventure_snapshot = None
                if not store.save(request.session_id, session, revision):
                    return chat_error("transcript_changed", "This chat changed. Try again.", 409)
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)
        return {"removed": True}

    @app.post("/api/chat/saved")
    def saved_chats(request: SavedChatsRequest):
        return JSONResponse(
            {"chats": store.titles(request.session_ids)}, headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/chat/delete")
    def delete_chat(request: ResumeRequest):
        try:
            with open_session(request.session_id) as (_, revision):
                with engine.trail.step("Delete chat", scope=f"chat:{request.session_id}") as step:
                    if not store.delete(request.session_id, revision):
                        raise ChatTurnError("transcript_changed", "This chat changed. Try again.", 409)
                    if engine.memory_zones is not None:
                        engine.memory_zones.purge_scope(f"chat:{request.session_id}", step)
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
            with (
                open_session(request.session_id) as (session, revision),
                engine.trail.step("Clear chat", scope=f"chat:{request.session_id}") as step,
            ):
                if not session.exchanges:
                    step.refuse("There was nothing to clear.")
                exchanges, cards, consolidated = session.exchanges, session.cards, session.consolidated_up_to
                session.exchanges, session.cards, session.consolidated_up_to = [], {}, 0
                if not store.save(request.session_id, session, revision):
                    raise ChatTurnError("transcript_changed", "This chat changed. Nothing was cleared.", 409)
                turns = engine.memory_zones.detach_turns(f"chat:{request.session_id}") if engine.memory_zones else {}
                with ephemeral_lock:
                    # A private check-in is part of what was said, so it goes too, and an undo cannot return it.
                    ephemeral_state.pop(request.session_id, None)
                    if exchanges:
                        cleared[request.session_id] = (exchanges, cards, turns, consolidated)
            return JSONResponse({"cleared": bool(exchanges)}, headers={"Cache-Control": "no-store"})
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

    @app.post("/api/chat/unclear")
    def undo_clear(request: ResumeRequest):
        try:
            with (
                open_session(request.session_id) as (session, revision),
                engine.trail.step("Undo clear", scope=f"chat:{request.session_id}") as step,
            ):
                with ephemeral_lock:
                    kept = cleared.get(request.session_id)
                if kept is None or session.exchanges:
                    step.refuse("There was no cleared chat to bring back.")
                    return chat_error("nothing_to_undo", "There is no cleared chat to bring back.", 409)
                session.exchanges, session.cards, turns, session.consolidated_up_to = kept
                if not store.save(request.session_id, session, revision):
                    raise ChatTurnError("transcript_changed", "This chat changed. Try again.", 409)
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
            engine.memory_zones.list_entries(scopes, zone="sutra", limit=500)
            if engine.memory_zones is not None
            else []
        )
        return JSONResponse(
            {"memories": [e.to_dict() for e in entries]},
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/memories/add")
    def add_memory(request: NewMemoryRequest):
        """Save a fact in the person's own words, as `/remember` does."""
        scope = f"chat:{request.session_id}"
        if has_credential(request.content):
            engine.trail.withheld("/remember", scope=scope)
            engine.ledger.record("intake", "withheld", degraded=True, detail="credential_withheld")
            return chat_error("credential_withheld", "This appears to contain a credential, so it was not saved.", 422)
        if len(request.content.strip()) > MAX_SUTRA_CHARS:
            return chat_error("memory_too_long", f"Keep it to {MAX_SUTRA_CHARS} characters.", 422)
        try:
            with open_session(request.session_id) as (session, _), engine.trail.step("/remember", scope=scope) as step:
                if session.checkin.active:
                    step.refuse("A private check-in was open.")
                    return chat_error("checkin_open", "Nothing is saved during a private check-in.", 409)
                entry, near = engine.memory_zones.save_fact(
                    GLOBAL_SCOPE if request.global_scope else scope,
                    request.content,
                    visible_scopes=[scope, GLOBAL_SCOPE],
                    source_turn=len(session.exchanges) or None,
                    embedder=engine.embedder,
                    file_with=engine.llm if engine.sprinkle else None,
                )
                engine.memory_zones.told(step, "saved", entry)
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)
        except ValueError as error:
            return chat_error("memory_refused", str(error), 422)
        engine.ledger.record("memory_zones", "command", result_count=1)
        return JSONResponse(
            {"memory": entry.to_dict(), "near": near.to_dict() if near else None}, headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/memories/distill")
    def distill_memories(request: ResumeRequest):
        """Have the model take notes from this chat, as `/consolidate` does."""
        scope = f"chat:{request.session_id}"
        unquoted: list[str] = []
        try:
            with open_session(request.session_id) as (session, _), engine.trail.step("/consolidate", scope=scope) as step:
                if session.checkin.active:
                    step.refuse("A private check-in was open.")
                    return chat_error("checkin_open", "Nothing is saved during a private check-in.", 409)
                before = {entry.id for entry in engine.memory_zones.list_entries([scope], limit=500)}
                saved = engine.memory_zones.consolidate_exchanges(
                    scope, session.exchanges, engine.llm, embedder=engine.embedder, unquoted=unquoted, strict=True,
                )
                for entry in saved:
                    engine.memory_zones.told(step, "noted", entry)
                if not saved:
                    step.note = "Nothing new was found."
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)
        except NotesUnread as error:
            engine.ledger.record("memory_zones", "command", degraded=True, detail="notes_unread")
            return chat_error("model_unavailable", f"{error} Nothing was saved.", 502)
        engine.ledger.record("memory_zones", "command", result_count=len(saved))
        return {
            "added": len({entry.id for entry in saved} - before), "found": len(saved), "left_out": len(unquoted),
        }

    @app.post("/api/memories/pin")
    def pin_memory(request: MemoryActionRequest):
        if engine.memory_zones is None:
            return chat_error("memory_unavailable", "Memory zones are not configured.", 503)
        allowed = [GLOBAL_SCOPE]
        fallback = None
        if request.session_id is not None:
            fallback = f"chat:{request.session_id}"
            allowed.insert(0, fallback)
        with engine.trail.step("Use in every chat" if request.global_scope else "Use in this chat only", scope=fallback or "") as step:
            ok = engine.memory_zones.pin_global(
                request.memory_id,
                allowed_scopes=allowed,
                to_global=request.global_scope,
                fallback_scope=fallback,
            )
            moved = engine.memory_zones.find(request.memory_id, allowed) if ok else None
            if moved is not None:
                engine.memory_zones.told(step, "moved", moved)
            else:
                step.refuse("No such fact.")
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
        with engine.trail.step("/forget", scope=allowed[0]) as step:
            fact = engine.memory_zones.find(request.memory_id, allowed)
            ok = fact is not None and engine.memory_zones.forget(fact.id, allowed_scopes=allowed)
            if ok:
                step.fact("forgot", fact.id)
            else:
                step.refuse("No such fact.")
        if not ok:
            return chat_error("memory_not_found", "Memory item not found.", 404)
        return JSONResponse({"deleted": True}, headers={"Cache-Control": "no-store"})

    @app.post("/api/chat")
    def chat(request: ChatRequest):
        text = request.message.strip()
        if not text:
            return chat_error("empty_message", "Enter a message to continue.", 422)
        if request.suggested and not may_be_offered(text):
            return chat_error("not_offered", "That command cannot be suggested. Type it if you want it.", 422)
        by = APPROVED if request.suggested else PERSON

        def answer(session_id: UUID, session: ChatSession, response: str, before: int) -> dict:
            count = len(session.exchanges)
            return {
                "response": response,
                "vitals": session.vitals(),
                "session_id": str(session_id),
                "exchanges_count": count,
                # False for a command, and for anything said in a private check-in.
                "saved": count > before,
                "cards": session.cards.get(count - 1, []) if count > before else [],
                "checkin": session.checkin.status_payload(),
            }

        session_id = request.session_id
        if session_id is None:
            prospective_id = uuid4()
            session = ChatSession(session_scope=f"chat:{prospective_id}")
            with active_turns_lock:
                if held_still:
                    return chat_error("turn_in_progress", "Mycelium is being reset. Try again in a moment.", 409)
                active_turns.add(prospective_id)
            try:
                # A new chat has no check-in to keep, so nothing here waits to be written.
                response = engine.process_input(text, session, by=by)
                store.create(prospective_id, session)
            except ChatTurnError as error:
                return chat_error(error.code, str(error), error.status, session)
            finally:
                with active_turns_lock:
                    active_turns.discard(prospective_id)
            attach_ephemeral(prospective_id, session)
            return answer(prospective_id, session, response, 0)

        try:
            with open_session(session_id) as (session, revision):
                if request.expected_exchanges is not None and request.expected_exchanges != len(session.exchanges):
                    return chat_error("transcript_changed", "This chat has a newer reply. Reconnecting…", 409)
                before = len(session.exchanges)
                written = False

                def save() -> None:
                    nonlocal written
                    if not store.save(session_id, session, revision):
                        raise ChatTurnError("transcript_changed", "This chat changed. Reconnecting…", 409)
                    written = True

                try:
                    response = engine.process_input(text, session, save=save, by=by)
                except ChatTurnError as error:
                    if error.code != "credential_withheld" and not store.save(session_id, session, revision):
                        return chat_error("transcript_changed", "This chat changed. Reconnecting…", 409)
                    return chat_error(error.code, str(error), error.status, session)
                if not written:
                    save()
                if session.exchanges:
                    with ephemeral_lock:
                        cleared.pop(session_id, None)
        except ChatTurnError as error:
            return chat_error(error.code, str(error), error.status)

        return answer(session_id, session, response, before)

    @app.get("/")
    async def serve_ui():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html", headers={"Cache-Control": "no-store"})

    return app


app = create_app()
