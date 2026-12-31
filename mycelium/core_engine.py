import json
import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

import yaml

from .adventure_snapshot import AdventureSnapshot
from .chat_intake import has_credential
from .checkin import CheckInState
from .composer import (
    PromptComposer,
    ResponseValidator,
    clean_text,
    has_consecutive_opener_rut,
)
from .config import NO_MODEL_MESSAGE, resolve_embed_host, resolve_llm_backend, resolve_model_settings
from .distress import CRISIS_LINE, DistressReader, RiskReader, WeightReader, trim_companion_opener
from .gate import StageArbiter
from .generation import GenerationResult, call_model, new_trace_buffer
from .honest_reply import (
    ASK_SCHEMA, HONEST_READER_ENV, TRUTH, ask_prompt, claims_prompt, claims_schema, note_for, only_asks, read_ask, read_claims, settle,
)
from .lexicon import LinguisticAnalyzer
from .llm import OllamaInterface, create_llm
from .sprinkler import (
    SPRINKLE_ENV, SprinkleState, certainty, format_note, is_follow_up, judge_prompt, judge_schema, pick, read_verdicts,
)
from .memory_zones import (
    AUTO_CONSOLIDATE_EVERY,
    GLOBAL_SCOPE,
    MemoryEntry,
    MemoryZoneStore,
    auto_consolidate_enabled,
    format_sutras,
    same_fact,
)
from .paper_trail import ENGINE, PERSON, PaperTrail, TrailUnwritable
from .physics import PhysicsPacket
from .receipts import ReceiptLedger
from .recall import format_recall, recalled_turns, rewrite_prompt
from .reveal_codes import Prompt, SentPrompt, reveal
from .somatic_budget import (
    PartnerState,
    clamp_temperature,
    compute_budget,
    trim_to_sentence_cap,
    trim_to_word_cap,
)
from .suggest import FORM, form_prompt, might_want, offer_for, read_form
from .vector_index import OllamaEmbedder


MAX_MESSAGE_CHARS = 4_000
MAX_REPLY_CHARS = 4_000
MAX_EXCHANGES = 6
# Off by default: the rewrite spends a model call whenever the word read finds nothing past the window.
RECALL_REWRITE_ENV = "MYCELIUM_RECALL_REWRITE"


# P11-04c: ask the reply to name a false premise before helping. On by default since its study passed (D-022).
PREMISE_CHECK_ENV = "MYCELIUM_PREMISE_CHECK"
# P12-04: hold suggestions to the limits a person saved. Off: its study failed, and the switch is kept to repeat it.
MEMORY_LIMITS_ENV = "MYCELIUM_MEMORY_LIMITS"
# Facts saved before the sprinkler existed are filed a few at a time, so no one reply waits long for it.
FILE_PER_TURN = 3


@dataclass
class ChatSession:
    physics: PhysicsPacket = field(default_factory=PhysicsPacket.void_state)
    # Stamina charges each completed turn, bounding the transcript even when the prompt window rolls forward.
    exchanges: list[tuple[str, str]] = field(default_factory=list)
    adventure_snapshot: AdventureSnapshot | None = None
    # Which saved facts went to the model with each reply, by turn: [id, when it was saved]. Never the words, so a
    # forgotten fact leaves nothing here to read. Saying they were sent is all this can say (P12-02).
    cards: dict[int, list[tuple[str, float]]] = field(default_factory=dict)
    # Ephemeral per-session companions (not written to SQLite so /checkin stays private by default).
    partner: PartnerState = field(default_factory=PartnerState)
    checkin: CheckInState = field(default_factory=CheckInState)
    arbiter: StageArbiter = field(default_factory=StageArbiter)
    session_scope: str | None = None
    consolidated_up_to: int = 0
    sprinkle: SprinkleState = field(default_factory=SprinkleState)
    # What the model was sent for the last reply (P13-04). In memory only, like the check-in it may repeat.
    sent: SentPrompt | None = None

    def vitals(self) -> dict[str, float]:
        return {
            "stamina": self.physics.energy.stamina,
            "dopamine": self.physics.energy.dopamine,
            "cortisol": self.physics.energy.cortisol,
            "drag": self.physics.space.narrative_drag,
        }


class ChatTurnError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.status = status


REPLY_BASE_TEMPERATURE = 0.7


class MyceliumEngine:
    def __init__(
        self,
        llm: OllamaInterface | None = None,
        *,
        recall_rewrite: bool | None = None,
        embedder: OllamaEmbedder | None = None,
        distress_reader: DistressReader | None = None,
        risk_reader: RiskReader | None = None,
        weight_reader: WeightReader | None = None,
        premise_check: bool | None = None,
        memory_zones: MemoryZoneStore | None = None,
        auto_consolidate: bool | None = None,
        memory_limits: bool | None = None,
        sprinkle: bool | None = None,
    ):
        lore = Path(__file__).with_name("lore")
        with (lore / "style_crimes.json").open() as file:
            style_crimes = json.load(file)
        with (lore / "system_prompts.json").open() as file:
            system_prompts = json.load(file)
        with (lore / "self_claims.yaml").open() as file:
            self_claims = yaml.safe_load(file)
        with (lore / "lexicon.json").open() as file:
            lexicon = json.load(file)

        self.lexicon = LinguisticAnalyzer(lexicon["VOCAB"], lexicon["LINGUISTICS"])
        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        if llm is not None:
            self.llm = llm
        else:
            model, think, host = resolve_model_settings(
                "core", default_think=False
            )
            self.llm = create_llm(model, host, think, backend=resolve_llm_backend())
            if not model:
                print("[Mycelium] No model is set. Open the Hub to choose a default model, or set MYCELIUM_DEFAULT_MODEL.")
        host = getattr(self.llm, "host", "http://127.0.0.1:11434")
        embed_host = resolve_embed_host(host)
        self.embedder = embedder if embedder is not None else OllamaEmbedder(host=embed_host)
        self.recall_rewrite = (
            os.environ.get(RECALL_REWRITE_ENV) == "1" if recall_rewrite is None else recall_rewrite
        )
        self.distress_reader = distress_reader if distress_reader is not None else DistressReader(self.llm)
        self.risk_reader = risk_reader if risk_reader is not None else RiskReader(self.llm)
        self.weight_reader = weight_reader if weight_reader is not None else WeightReader(self.llm)
        self.premise_check = (
            os.environ.get(PREMISE_CHECK_ENV, "1").strip() != "0" if premise_check is None else bool(premise_check)
        )
        self.memory_zones = memory_zones
        self.memory_limits = (
            os.environ.get(MEMORY_LIMITS_ENV, "0").strip() == "1" if memory_limits is None else bool(memory_limits)
        )
        # P12-05: put the fact that matters beside the message. Off until its study passes.
        self.sprinkle = os.environ.get(SPRINKLE_ENV, "0").strip() == "1" if sprinkle is None else bool(sprinkle)
        self._filing_tried: set[str] = set()
        self.auto_consolidate = auto_consolidate_enabled(auto_consolidate)
        self.ledger = ReceiptLedger()
        self.ledger.expect("intake", "budget", "recall", "memory_zones", "validator", "generation")
        # Recent model calls with logprobs, kept in memory only (P10-00; no Halcyon schema change).
        self.generation_traces = new_trace_buffer()

    def _rewrite_query(self, question: str, older: list[tuple[str, str]]) -> str | None:
        """Ask the model for the transcript's own words, so a synonym can reach a turn the stem read misses."""
        try:
            result = call_model(
                self.llm, rewrite_prompt(question, older), role="recall_rewrite",
                temperature=0.0, base_temperature=0.0,
                ledger=self.ledger, traces=self.generation_traces,
            )
        except (OSError, ValueError, AttributeError):
            return None
        return result.text

    def _judge_limits(self, message: str, limits: list[str], before: str = "") -> list[bool | None]:
        """Ask the model which limits this message could run into. No answer means the word lists decide."""
        names, schema = judge_schema(limits)
        try:
            result = call_model(
                self.llm, judge_prompt(message, limits, before), role="sprinkler",
                temperature=0.0, base_temperature=0.0, response_schema=schema,
                # A model that starts repeating itself must not hold up the reply.
                max_tokens=40 * len(limits) + 40,
                want_logprobs=True,
                ledger=self.ledger, traces=self.generation_traces,
            )
        except Exception:  # noqa: BLE001 - the reply matters more than the note
            return [None] * len(limits)
        return read_verdicts(result.text, names, result.logprobs)

    def _what_it_asks(self, message: str) -> str:
        """What a message asks to have done, when the phrase lists see nothing in it."""
        result = self._put(ask_prompt(message), ASK_SCHEMA, max_tokens=16)
        return read_ask(result.text) if result else ""

    def _which_claim(self, message: str, sentences: list[str]) -> list[bool]:
        """Which sentences of a reply say that something was done."""
        count = len(sentences)
        result = self._put(claims_prompt(message, sentences), claims_schema(count), max_tokens=16 + 10 * count, want_logprobs=True)
        return read_claims(result.text, count, certainty(result.logprobs or (), count)) if result else [False] * count

    def _put(self, question: str, schema: dict, **limits) -> GenerationResult | None:
        try:
            return call_model(
                self.llm, question, role="honesty", temperature=0.0, base_temperature=0.0, response_schema=schema,
                ledger=self.ledger, traces=self.generation_traces, **limits,
            )
        except Exception:  # noqa: BLE001 - the phrase lists still work, and the reply is already written
            return None

    def _sprinkle(self, scopes: list[str], message: str, session: ChatSession) -> tuple[str, SprinkleState, list[MemoryEntry]]:
        """The note for this message, the state to keep if the turn succeeds, and the facts in the note.

        Only facts the person saved themselves: a model's note may be wrong, and would arrive here as an order.
        """
        assert self.memory_zones is not None
        entries = [e for e in self.memory_zones.list_entries(scopes, zone="sutra", limit=100) if e.pinned]
        entries.sort(key=lambda e: e.created_at, reverse=True)
        filed = {e.id: self.memory_zones.tags_for(e) for e in entries}
        waiting = [e for e in entries if filed[e.id] is None and e.id not in self._filing_tried]
        for entry in waiting[:FILE_PER_TURN]:
            self._filing_tried.add(entry.id)
            filed[entry.id] = self.memory_zones.file_fact(entry, self.llm)
        # A cleared chat starts its turn numbers again, so an old rest must not carry over.
        old = session.sprinkle if session.exchanges else SprinkleState()
        state = SprinkleState(old.topics, dict(old.rested_until))
        before = session.exchanges[-1][0] if session.exchanges and is_follow_up(message) else ""
        chosen = pick([(e.id, e.content, filed[e.id]) for e in entries], message, state, len(session.exchanges),
                      judge=lambda limits: self._judge_limits(message, limits, before))
        by_id = {e.id: e for e in entries}
        self.ledger.record("sprinkler", "placed" if chosen else "none", result_count=len(chosen),
                           detail=f"by={state.how} topics={','.join(sorted(state.topics)) or '-'} ids={','.join(i[:8] for i in chosen) or '-'}")
        return format_note([(filed[i].kind, by_id[i].content) for i in chosen]), state, [by_id[i] for i in chosen]

    def _generate(self, prompt: str, temperature: float | None, *, attempt: int = 0) -> GenerationResult:
        """Call the configured LLM and leave a generation receipt; 1-arg test doubles still work.

        ``base`` is Core Chat's unclamped 0.7, so a receipt shows when the somatic band binds.
        """
        return call_model(
            self.llm, prompt, role="reply", temperature=temperature, base_temperature=REPLY_BASE_TEMPERATURE,
            ledger=self.ledger, traces=self.generation_traces, attempt=attempt,
        )

    def reveal_codes(self, session: ChatSession) -> dict:
        """The prompt behind the reply now last on the page, or no parts when there is none to show."""
        sent = session.sent
        if sent is not None:
            log = session.checkin.log if sent.private else session.exchanges
            # The page shows a check-in in place of the chat, so the prompt must be from the one on show.
            if sent.turn != len(log) - 1 or sent.private != bool(session.checkin.active or session.checkin.log):
                sent = None
        scopes = [session.session_scope or "chat:default", GLOBAL_SCOPE]
        facts = self.memory_zones.saved_ids(scopes) if self.memory_zones is not None and sent and sent.facts else ()
        shown = reveal(sent, saved_facts=facts)
        if shown["let_go"]:
            session.sent = None
        return shown

    @property
    def trail(self) -> PaperTrail:
        """The log kept with the facts. Without a memory store there is nowhere to keep one."""
        return self.memory_zones.trail if self.memory_zones is not None else PaperTrail(None)

    def suggest(self, message: str, reply: str, session: ChatSession) -> dict | None:
        """What to show under a reply when the message asked for a command in plain words (P14-03). It runs nothing."""
        if session.checkin.active or session.checkin.pending_keep or reply == CRISIS_LINE or not might_want(message):
            return None
        scopes = [session.session_scope or "chat:default", GLOBAL_SCOPE]
        facts = self.memory_zones.list_entries(scopes, zone="sutra", limit=30) if self.memory_zones is not None else []
        saved = [(entry.id, entry.content) for entry in facts]
        try:
            result = call_model(
                self.llm, form_prompt(message, [fact for _, fact in saved]), role="suggest", temperature=0.0, base_temperature=0.0,
                response_schema=FORM, max_tokens=160, ledger=self.ledger, traces=self.generation_traces,
            )
        except Exception:  # noqa: BLE001 - the reply is there already, and commands can still be typed
            return None
        wish = read_form(result.text, message, [fact for _, fact in saved])
        return offer_for(wish, saved, reply, same=same_fact)

    def process_input(self, text: str, session: ChatSession, *, save: Callable[[], None] | None = None, by: str = PERSON) -> str:
        """Answer one message. ``save`` writes the chat, for a command that is not done until it is written.

        ``by`` is whose word a command runs on, for the paper trail.
        """
        self.ledger.begin_turn()
        cleaned_text = clean_text(text)
        chat_scope = session.session_scope or "chat:default"

        if has_credential(cleaned_text):
            self.trail.withheld(
                session.checkin.command_name(cleaned_text) or MemoryZoneStore.command_name(cleaned_text, cues=self.sprinkle),
                scope=chat_scope,
            )
            self.ledger.record("intake", "withheld", degraded=True, detail="credential_withheld")
            raise ChatTurnError(
                "credential_withheld",
                "This message appears to contain a credential. Remove it and try again.",
                422,
            )
        self.ledger.record("intake", "ok", result_count=1)

        # Handle `/checkin [turns|end|keep]` before touching physics or model.
        if checkin := session.checkin.command_name(cleaned_text):
            with self.trail.step(checkin, scope=chat_scope, by=by) as step:
                cmd = session.checkin.handle_command(cleaned_text)
                # The last prompt may repeat a check-in that this just ended.
                session.sent = None
                if cmd.refused:
                    step.refuse(cmd.refused)
                if cmd.persist_exchanges:
                    session.exchanges.extend(cmd.persist_exchanges)
                    if save is not None:
                        try:
                            save()
                        except BaseException:
                            # Still unsaved, so it can still be kept.
                            session.checkin.pending_keep = list(cmd.persist_exchanges)
                            raise
            self.ledger.record("budget", "checkin_command", result_count=1)
            self.ledger.record("recall", "skipped", detail="checkin_command")
            self.ledger.record("memory_zones", "skipped", detail="checkin_command")
            self.ledger.record("validator", "checkin_command", result_count=1)
            return cmd.reply

        # Handle `/remember`, `/memories`, `/forget`, `/consolidate` commands.
        if self.memory_zones is not None:
            mem_cmd = self.memory_zones.handle_command(
                cleaned_text,
                chat_scope=chat_scope,
                exchanges=session.exchanges,
                llm=self.llm,
                embedder=self.embedder,
                checkin_active=session.checkin.active,
                sprinkle=self.sprinkle,
                by=by,
            )
            if mem_cmd.handled:
                self.ledger.record("budget", "memory_command", result_count=1)
                self.ledger.record("recall", "skipped", detail="memory_command")
                self.ledger.record(
                    "memory_zones",
                    "command",
                    result_count=len(mem_cmd.entries) or (1 if mem_cmd.changed else 0),
                )
                self.ledger.record("validator", "memory_command", result_count=1)
                return mem_cmd.reply

        # Acute crisis protection returns a fixed non-LLM line and closes any active check-in.
        is_crisis, risk_source = self.risk_reader.assess(cleaned_text)
        if is_crisis:
            was_checkin = session.checkin.active
            session.checkin.end_for_risk()
            session.sent = None
            self.ledger.record("budget", "crisis", result_count=1, detail=risk_source)
            self.ledger.record("recall", "skipped", detail="crisis")
            self.ledger.record("memory_zones", "skipped", detail="crisis")
            self.ledger.record("validator", "crisis_fixed_line", result_count=1)
            if not was_checkin:
                session.exchanges.append((cleaned_text, CRISIS_LINE))
            return CRISIS_LINE

        physics = session.physics
        physics.apply_vector(self.lexicon.vectorize(cleaned_text))
        if physics.energy.stamina <= 0:
            raise ChatTurnError("exhausted", "This chat is exhausted. Start a new chat.", 409)

        snapshot = session.adventure_snapshot
        if not session.checkin.active and snapshot and (answer := snapshot.pickup_answer(cleaned_text)):
            session.exchanges.append((cleaned_text, answer))
            session.sent = None
            self.ledger.record("budget", "snapshot_pickup", result_count=1)
            self.ledger.record("recall", "snapshot_pickup", result_count=1)
            self.ledger.record("memory_zones", "skipped", detail="snapshot_pickup")
            self.ledger.record("validator", "snapshot_pickup", result_count=1)
            return answer

        # Update partner fatigue/distress state and derive the turn's concrete SomaticBudget.
        model_distress = self.distress_reader.read(cleaned_text)
        model_weight = self.weight_reader.read(cleaned_text) if self.weight_reader.enabled else None
        session.partner.observe(cleaned_text, model_distress=model_distress, model_weight=model_weight)
        active_history = (
            session.checkin.buffer[-MAX_EXCHANGES:]
            if session.checkin.active
            else session.exchanges[-MAX_EXCHANGES:]
        )
        budget = compute_budget(
            stamina=physics.energy.stamina,
            cortisol=physics.energy.cortisol,
            active_mode="CONVERSATION",
            partner=session.partner,
            checkin_phase=session.checkin.phase,
            recent_assistant_replies=[reply for _, reply in active_history],
        )
        if self.premise_check:
            budget = replace(budget, premise_check=True)
        self.ledger.record(
            "budget",
            "computed",
            result_count=1,
            detail=(
                f"phase={budget.checkin_phase or 'chat'} cap={budget.word_cap or '-'}"
                # P11-02: which posture the turn took, and why, so a heavy read that never fires is visible.
                f" weight={session.partner.weight:.2f}"
                f"{'' if self.weight_reader.last_digit is None else f'({self.weight_reader.last_digit})'}"
                f" posture={'distressed' if budget.distressed else 'heavy' if budget.heavy else 'plain'}"
                f"{' premise_check' if budget.premise_check and not budget.distressed else ''}"
            ),
        )

        # Only the program knows what was saved, so a message that asks for nothing else is not put to a model (P14-02).
        # A heavy message is: "Please remember that my mum died" deserves more than a line about commands.
        if not (session.checkin.active or budget.distressed or budget.heavy) and (asked := only_asks(cleaned_text)):
            session.exchanges.append((cleaned_text, TRUTH[asked]))
            session.sent = None
            self.ledger.record("recall", "skipped", detail="answered_by_program")
            self.ledger.record("memory_zones", "skipped", detail="answered_by_program")
            self.ledger.record("honesty", "answered", result_count=1, detail=asked)
            return TRUTH[asked]

        # During a bounded check-in, isolate from persistent recall and memory zones.
        sutra_block = sprinkled = ""
        sent: dict[str, float] = {}
        sprinkle_state = session.sprinkle
        if session.checkin.active:
            history_window = session.checkin.buffer[-MAX_EXCHANGES:]
            recalled: list[tuple[str, str]] = []
            self.ledger.record("recall", "checkin_isolated")
            self.ledger.record("memory_zones", "checkin_isolated")
        else:
            history_window = session.exchanges[-MAX_EXCHANGES:]
            # The transcript is the only copy, so a question that reaches past the window reads it directly.
            recalled = recalled_turns(
                session.exchanges,
                cleaned_text,
                MAX_EXCHANGES,
                rewrite=self._rewrite_query if self.recall_rewrite else None,
                embedder=self.embedder,
                cortisol=physics.energy.cortisol,
            )
            self.ledger.record("recall", "queried", result_count=len(recalled))
            if self.memory_zones is not None:
                sutras = self.memory_zones.recall(
                    [chat_scope, GLOBAL_SCOPE],
                    cleaned_text,
                    embedder=self.embedder,
                )
                sent.update((entry.id, entry.created_at) for entry in sutras)
                sutra_block = format_sutras(sutras, limits=self.memory_limits)
                self.ledger.record("memory_zones", "recalled" if sutras else "empty", result_count=len(sutras))
                # A heavy message is not asking for plans, so it gets no "suggest only what works with that".
                if self.sprinkle and not budget.distressed and not budget.heavy:
                    sprinkled, sprinkle_state, placed = self._sprinkle([chat_scope, GLOBAL_SCOPE], cleaned_text, session)
                    sent.update((entry.id, entry.created_at) for entry in placed)
            else:
                self.ledger.record("memory_zones", "disabled")

        combined_recall = Prompt.joined("\n\n", [
            ("facts", sutra_block), ("recalled", format_recall(recalled) if recalled else ""),
        ]) or None

        beside = Prompt.joined("\n", [
            ("reminder", sprinkled), ("answered", note_for(cleaned_text)),
        ])
        prev_reply = history_window[-1][1] if history_window else None
        clamped_temp = (
            clamp_temperature(REPLY_BASE_TEMPERATURE, budget) if budget.temperature_band is not None else None
        )
        attempts = max(1, budget.retry_allowance)
        retry_note: str | None = None

        for attempt in range(attempts):
            # Cortisol from a rejected draft shapes the next attempt's prompt.
            prompt = self.composer.compose(
                cleaned_text,
                session.vitals(),
                physics.to_dict()["space"],
                history=history_window,
                recalled_context=combined_recall,
                adventure_context=(
                    snapshot.model_dump_json() if (snapshot and not session.checkin.active) else None
                ),
                scene_context=Prompt.of([("retry", retry_note)]) if retry_note else None,
                budget=budget,
                sprinkled=beside,
            )
            try:
                result = self._generate(prompt, clamped_temp, attempt=attempt)
            except (OSError, ValueError, AttributeError):
                self.ledger.record("validator", "model_unavailable", degraded=True)
                raise ChatTurnError("model_unavailable", "Ollama could not return a reply.", 502) from None
            raw_reply = result.text
            if not raw_reply:
                self.ledger.record("validator", "empty_reply", degraded=True)
                if not getattr(self.llm, "model", "?"):
                    raise ChatTurnError("no_model", NO_MODEL_MESSAGE, 503)
                raise ChatTurnError("model_unavailable", "Ollama could not return a reply.", 502)

            reply = self.validator.inline_repair(raw_reply, budget=budget)
            if len(reply) > MAX_REPLY_CHARS or has_credential(reply):
                physics.energy.cortisol = min(1.0, physics.energy.cortisol + 0.1)
                retry_note = "Revision note: keep the reply brief and never include credentials or secrets."
                continue

            if budget.word_cap is not None:
                reply = trim_to_word_cap(reply, budget.word_cap)
            if budget.sentence_cap is not None:
                reply = trim_to_sentence_cap(reply, budget.sentence_cap)

            if attempt < attempts - 1 and has_consecutive_opener_rut(reply, prev_reply):
                physics.energy.cortisol = min(1.0, physics.energy.cortisol + 0.05)
                retry_note = "Revision note: open with fresh wording instead of repeating your previous opening."
                continue

            kind, hit, _ = self.validator.find_violation(reply, budget=budget)
            if kind is not None:
                if attempt == attempts - 1:
                    salvaged = self.validator.salvage(reply, budget=budget)
                    if salvaged and len(salvaged) <= MAX_REPLY_CHARS and not has_credential(salvaged):
                        reply = salvaged
                        self.ledger.record("validator", "salvaged", result_count=1, degraded=True, detail=kind)
                    else:
                        physics.energy.cortisol = min(1.0, physics.energy.cortisol + 0.1)
                        continue
                else:
                    physics.energy.cortisol = min(1.0, physics.energy.cortisol + 0.1)
                    retry_note = f"Revision note: avoid {kind.replace('_', ' ')} ({hit}) and answer plainly."
                    continue
            else:
                self.ledger.record("validator", "accepted", result_count=1)

            if snapshot and not session.checkin.active:
                reply = trim_companion_opener(reply)

            # Last, so nothing after it can put a claim back. A command never gets this far, so nothing was done (P14-02).
            reads = os.environ.get(HONEST_READER_ENV, "1").strip() != "0"
            settled = settle(
                cleaned_text, reply, earlier=[said for said, _ in history_window[-2:]],
                in_checkin=session.checkin.active, gently=budget.distressed or budget.heavy,
                ask=self._what_it_asks if reads else None, judge=self._which_claim if reads else None,
            )
            if settled.text != reply:
                reply = settled.text
                self.ledger.record("honesty", "settled", result_count=len(settled.cut), detail=settled.told)

            physics.settle_homeostasis()
            session.arbiter.record_spoke()
            private = session.checkin.active
            session.sent = SentPrompt.of(
                prompt, result, turn=len(session.checkin.log if private else session.exchanges), attempt=attempt,
                facts=sent, private=private,
            )
            if private:
                return session.checkin.record_turn(cleaned_text, reply)
            session.exchanges.append((cleaned_text, reply))
            if sent:
                session.cards[len(session.exchanges) - 1] = list(sent.items())
            session.sprinkle = sprinkle_state

            # Optional opt-in background consolidation (MYCELIUM_AUTO_CONSOLIDATE=1) every 12 turns.
            if (
                self.auto_consolidate
                and self.memory_zones is not None
                and len(session.exchanges) > MAX_EXCHANGES
                and len(session.exchanges) - session.consolidated_up_to >= AUTO_CONSOLIDATE_EVERY
            ):
                cutoff = len(session.exchanges) - MAX_EXCHANGES
                unquoted: list[str] = []
                try:
                    with self.trail.step("/consolidate", scope=chat_scope, by=ENGINE) as step:
                        distilled = self.memory_zones.consolidate_exchanges(
                            chat_scope,
                            session.exchanges,
                            self.llm,
                            since_turn=session.consolidated_up_to,
                            end_turn=cutoff,
                            embedder=self.embedder,
                            unquoted=unquoted,
                        )
                        for entry in distilled:
                            self.memory_zones.told(step, "noted", entry)
                except TrailUnwritable:
                    # Nobody asked for these notes, so without a line in the log they wait for a later turn.
                    self.ledger.record("memory_zones", "auto_consolidated", degraded=True, detail="log_unwritable")
                else:
                    session.consolidated_up_to = cutoff
                    self.ledger.record("memory_zones", "auto_consolidated", result_count=len(distilled),
                                       detail=f"unquoted={len(unquoted)}")

            return reply

        self.ledger.record("validator", "rejected", degraded=True, detail="reply_rejected")
        raise ChatTurnError("reply_rejected", "The model did not produce an acceptable reply.", 502)
