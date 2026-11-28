import json
import os
import re
from copy import deepcopy

import yaml

from mycelium.composer import (
    PromptComposer,
    ResponseValidator,
    clean_invisible_and_homoglyphs,
)
from mycelium.config import resolve_model_settings
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.llm import OllamaInterface
from mycelium.memory_zones import GLOBAL_SCOPE, MemoryZoneStore, format_sutras
from mycelium.physics import EnergyState, PhysicsPacket, SpatialState
from mycelium.receipts import ReceiptLedger
from mycelium.recall import format_recall, recalled_turns
from mycelium.somatic_budget import compute_budget, trim_to_sentence_cap
from mycelium.store import HalcyonStore
from mycelium.turn_guard import TurnTimeout
from mycelium.vector_index import OllamaEmbedder

# A low tank shortens the answer; an empty tank stops work until the kernel rests.
LOW_STAMINA = 30.0
RESTED_STAMINA = 45.0
MAX_EXCHANGES = 6
SESSION_KEY = "spore.session.v1"
REST_COMMANDS = {"/rest", "/recharge"}
LOW_STAMINA_HINT = (
    "\n[STAMINA] ATP is low. Answer in at most three short sentences and keep code and "
    "commands exact. Leave alternatives and follow-up tests for a rested turn.\n"
)
EXHAUSTED = "[System] Kernel Panic: Exhaustion. (ATP = 0) Type /rest to recover."

# Irreversible operational patterns gated behind an explicit /confirm step (BoneAmanita D-019).
POINT_OF_NO_RETURN = re.compile(
    r"(?:"
    r"\bgit\s+push\s+(?:--force|-f|--force-with-lease)\b"
    r"|\bforce[- ]push\b"
    r"|\bdrop\s+(?:table|database|schema)\b"
    r"|\btruncate\s+table\b"
    r"|\brm\s+-(?:[a-z]*r[a-z]*f|[a-z]*f[a-z]*r)\b"
    r"|\bterraform\s+destroy\b"
    r"|\bkubectl\s+delete\s+(?:namespace|ns|cluster)\b"
    r"|\bdeploy\s+to\s+prod(?:uction)?\b"
    r")",
    re.I,
)


def _baseline_physics() -> PhysicsPacket:
    physics = PhysicsPacket.void_state()
    # Technical Mode operates on cold efficiency (low baseline dopamine, low cortisol)
    physics.energy.stamina = 100.0
    physics.energy.dopamine = 0.1
    physics.energy.cortisol = 0.1
    return physics


class SporeEngine:
    """
    The Technical Mode Fruiting Body.
    Wraps Mycelium biological processing with strict lexical validation,
    irreversible-operation confirmation gates, code-fence-aware budget trimming,
    Halcyon session persistence, and zero conversational fluff.
    """

    def __init__(self, db_path: str = "spore.db"):
        print("[Spore] Booting Technical Kernel...")
        self.db_path = db_path
        self.lore_dir = os.path.join(os.path.dirname(__file__), "lore")

        # Load Localized Lore
        with open(os.path.join(self.lore_dir, "style_crimes.json")) as f:
            style_crimes = json.load(f)
        with open(os.path.join(self.lore_dir, "system_prompts.json")) as f:
            system_prompts = json.load(f)
        with open(os.path.join(self.lore_dir, "self_claims.yaml")) as f:
            self_claims = yaml.safe_load(f)
        with open(os.path.join(self.lore_dir, "lexicon.json")) as f:
            lex_data = json.load(f)

        print("[Spore] Lore loaded. Booting Mycelium Core...")

        self.lexicon = LinguisticAnalyzer(lex_data["VOCAB"], lex_data["LINGUISTICS"])
        self.physics = _baseline_physics()
        self.exchanges: list[tuple[str, str]] = []
        self.pending_confirmation: str | None = None

        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(db_path)
        self.memory_zones = MemoryZoneStore(self.store)
        model, think, host = resolve_model_settings(
            "spore", default_model="mistral-nemo:latest", default_think=None
        )
        self.llm = OllamaInterface(model=model, host=host, think=think)
        self.embedder = OllamaEmbedder(host=host)
        self.ledger = ReceiptLedger()
        self.ledger.expect("intake", "gate", "budget", "recall", "memory_zones", "validator")

        self._restore_session()
        print("[Spore] Kernel Active. Ready for input.\n")

    def _restore_session(self) -> None:
        if self.db_path == ":memory:":
            return
        saved = self.store.get_record(SESSION_KEY)
        if not isinstance(saved, dict) or saved.get("version") != 1:
            return
        physics = saved.get("physics")
        if isinstance(physics, dict) and "energy" in physics and "space" in physics:
            self.physics = PhysicsPacket(
                EnergyState(**physics["energy"]),
                SpatialState(**physics["space"]),
            )
        raw_exchanges = saved.get("exchanges")
        if isinstance(raw_exchanges, list):
            self.exchanges = [
                (str(u), str(r))
                for pair in raw_exchanges
                if isinstance(pair, (list, tuple)) and len(pair) == 2
                for u, r in [pair]
            ]

    def _save_session(self) -> None:
        if self.db_path == ":memory:":
            return
        self.store.put_record(
            SESSION_KEY,
            {
                "version": 1,
                "exchanges": [list(pair) for pair in self.exchanges],
                "physics": self.physics.to_dict(),
            },
        )

    def reset_session(self) -> None:
        """Start a fresh technical session and restore baseline vitals."""
        self.physics = _baseline_physics()
        self.exchanges = []
        self.pending_confirmation = None
        self.memory_zones.purge_scope("spore")
        self._save_session()

    def process_input(self, text: str, aborted=None) -> str:
        before_physics = deepcopy(self.physics)
        before_exchanges = list(self.exchanges)
        before_pending = self.pending_confirmation
        try:
            reply, commit_exchange, persist = self._turn(text)
        except BaseException:
            # A crash during generation must not leave half a turn charged.
            self.physics = before_physics
            self.exchanges = before_exchanges
            self.pending_confirmation = before_pending
            raise
        if aborted is not None and aborted():
            # The caller stopped waiting, so neither draft nor ATP cost lands.
            self.physics = before_physics
            self.exchanges = before_exchanges
            self.pending_confirmation = before_pending
            raise TurnTimeout()
        if commit_exchange is not None:
            self.exchanges.append(commit_exchange)
        if persist:
            self._save_session()
        return reply

    def _turn(self, text: str) -> tuple[str, tuple[str, str] | None, bool]:
        self.ledger.begin_turn()
        # A command is paid for by the reply it receives, so an empty tank is refused first.
        stamina_before = self.physics.energy.stamina
        cleaned = clean_invisible_and_homoglyphs(text)
        stripped = cleaned.strip()
        self.ledger.record("intake", "ok", result_count=1)

        if stripped.casefold().rstrip(" .!?") in REST_COMMANDS:
            if stamina_before > LOW_STAMINA:
                return "[System] The kernel still has charge. Save /rest for a low tank.", None, False
            # Rest moves ATP only. The chemistry of the last turn stays as it was.
            self.physics.energy.stamina = RESTED_STAMINA
            return f"[System] The kernel idles. Stamina recovered to {RESTED_STAMINA:.0f}.", None, True

        mem_cmd = self.memory_zones.handle_command(
            stripped,
            chat_scope="spore",
            exchanges=self.exchanges,
            llm=self.llm,
            embedder=self.embedder,
        )
        if mem_cmd.handled:
            self.ledger.record("memory_zones", "command", result_count=len(mem_cmd.entries) or 1)
            return mem_cmd.reply, None, False

        # Irreversible-operation confirmation gate (no LLM call or ATP cost while held).
        confirmed = False
        if stripped.casefold() == "/confirm":
            if self.pending_confirmation is None:
                self.ledger.record("gate", "nothing_pending")
                return "[System] No irreversible operation is waiting for confirmation.", None, False
            cleaned = self.pending_confirmation
            self.pending_confirmation = None
            confirmed = True
            self.ledger.record("gate", "confirmed", result_count=1)
        elif stripped.lower().startswith("/confirm "):
            cleaned = stripped[len("/confirm "):].strip()
            self.pending_confirmation = None
            confirmed = True
            self.ledger.record("gate", "confirmed_inline", result_count=1)
        elif match := POINT_OF_NO_RETURN.search(stripped):
            self.pending_confirmation = stripped
            self.ledger.record("gate", "held", result_count=1, detail=match.group(0))
            return (
                f"[Gate] Irreversible operation detected ({match.group(0)}). "
                "Verify your target and send /confirm to proceed, or send a different request to cancel.",
                None,
                False,
            )
        else:
            self.pending_confirmation = None
            self.ledger.record("gate", "clear", result_count=1)

        if stamina_before <= 0.0:
            return EXHAUSTED, None, False

        # 1. Biological Processing via Mycelium
        vector = self.lexicon.vectorize(cleaned)
        self.physics.apply_vector(vector)

        recalled = recalled_turns(
            self.exchanges,
            cleaned,
            MAX_EXCHANGES,
            embedder=self.embedder,
            cortisol=self.physics.energy.cortisol,
        )
        sutras = self.memory_zones.recall(["spore", GLOBAL_SCOPE], cleaned, embedder=self.embedder)
        self.ledger.record("memory_zones", "recalled" if sutras else "empty", result_count=len(sutras))
        recall_parts = [p for p in (format_sutras(sutras), format_recall(recalled) if recalled else "") if p]
        recalled_text = "\n\n".join(recall_parts) if recall_parts else None
        self.ledger.record("recall", "queried", result_count=len(recalled))

        budget = compute_budget(
            stamina=stamina_before,
            cortisol=self.physics.energy.cortisol,
            active_mode="TECHNICAL",
        )
        self.ledger.record("budget", "computed", result_count=1)

        # 2. Compose Prompt via Mycelium
        state = self.physics.to_dict()
        prompt = self.composer.compose(
            cleaned,
            state["energy"],
            state["space"],
            "TECHNICAL",
            history=self.exchanges[-MAX_EXCHANGES:],
            recalled_context=recalled_text,
            scene_context=(
                "The user explicitly confirmed this irreversible operation. State exact flags and rollback notes."
                if confirmed
                else None
            ),
            budget=budget,
        )
        if stamina_before <= LOW_STAMINA:
            prompt += LOW_STAMINA_HINT

        # Spore leaves its vitals steady after a rejected draft, so its prompt stays valid.
        max_retries = 3
        for attempt in range(max_retries):
            try:
                raw_response = self.llm.generate(prompt, temperature=0.1)
            except (OSError, ValueError, AttributeError):
                # Nothing reached the engineer, so the turn is not charged.
                self.physics.energy.stamina = stamina_before
                self.ledger.record("validator", "model_unavailable", degraded=True)
                return "[System] LLM offline.", None, False
            if not raw_response:
                self.physics.energy.stamina = stamina_before
                self.ledger.record("validator", "empty_reply", degraded=True)
                return "[System] LLM offline.", None, False

            candidate = raw_response
            if budget.sentence_cap is not None and stamina_before < 20.0:
                candidate = trim_to_sentence_cap(candidate, budget.sentence_cap)

            try:
                self.validator.validate(candidate, budget=budget)
                self.ledger.record("validator", "accepted", result_count=1)
                return candidate, (cleaned, candidate), True
            except ValueError as e:
                if attempt == max_retries - 1:
                    salvaged = self.validator.salvage(candidate, budget=budget)
                    if salvaged:
                        self.ledger.record("validator", "salvaged", result_count=1, degraded=True)
                        return salvaged, (cleaned, salvaged), True
                    # The firewall kept every draft; there is no reply to charge for.
                    self.physics.energy.stamina = stamina_before
                    self.ledger.record("validator", "rejected", degraded=True)
                    return f"[FIREWALL REJECTION]: {e}", None, False
        return "[System] LLM offline.", None, False
