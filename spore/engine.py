import json
import os
from copy import deepcopy

import yaml

from mycelium.composer import PromptComposer, ResponseValidator
from mycelium.config import resolve_model_settings
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.llm import OllamaInterface
from mycelium.physics import EnergyState, PhysicsPacket, SpatialState
from mycelium.recall import format_recall, recalled_turns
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
    low drag for code structures, Halcyon session persistence, and zero conversational fluff.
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

        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(db_path)
        model, think, host = resolve_model_settings(
            "spore", default_model="mistral-nemo:latest", default_think=None
        )
        self.llm = OllamaInterface(model=model, host=host, think=think)
        self.embedder = OllamaEmbedder(host=host)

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
        self._save_session()

    def process_input(self, text: str, aborted=None) -> str:
        before_physics = deepcopy(self.physics)
        before_exchanges = list(self.exchanges)
        try:
            reply, commit_exchange, persist = self._turn(text)
        except BaseException:
            # A crash during generation must not leave half a turn charged.
            self.physics = before_physics
            self.exchanges = before_exchanges
            raise
        if aborted is not None and aborted():
            # The caller stopped waiting, so neither draft nor ATP cost lands.
            self.physics = before_physics
            self.exchanges = before_exchanges
            raise TurnTimeout()
        if commit_exchange is not None:
            self.exchanges.append(commit_exchange)
        if persist:
            self._save_session()
        return reply

    def _turn(self, text: str) -> tuple[str, tuple[str, str] | None, bool]:
        # A command is paid for by the reply it receives, so an empty tank is refused first.
        stamina_before = self.physics.energy.stamina

        if text.strip().casefold().rstrip(" .!?") in REST_COMMANDS:
            if stamina_before > LOW_STAMINA:
                return "[System] The kernel still has charge. Save /rest for a low tank.", None, False
            # Rest moves ATP only. The chemistry of the last turn stays as it was.
            self.physics.energy.stamina = RESTED_STAMINA
            return f"[System] The kernel idles. Stamina recovered to {RESTED_STAMINA:.0f}.", None, True

        if stamina_before <= 0.0:
            return EXHAUSTED, None, False

        # 1. Biological Processing via Mycelium
        vector = self.lexicon.vectorize(text)
        self.physics.apply_vector(vector)

        recalled = recalled_turns(
            self.exchanges,
            text,
            MAX_EXCHANGES,
            embedder=self.embedder,
            cortisol=self.physics.energy.cortisol,
        )
        recalled_text = format_recall(recalled) if recalled else None

        # 2. Compose Prompt via Mycelium
        state = self.physics.to_dict()
        prompt = self.composer.compose(
            text,
            state["energy"],
            state["space"],
            "TECHNICAL",
            history=self.exchanges[-MAX_EXCHANGES:],
            recalled_context=recalled_text,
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
                return "[System] LLM offline.", None, False
            if not raw_response:
                self.physics.energy.stamina = stamina_before
                return "[System] LLM offline.", None, False
            try:
                self.validator.validate(raw_response)
                return raw_response, (text, raw_response), True
            except ValueError as e:
                if attempt == max_retries - 1:
                    # The firewall kept every draft; there is no reply to charge for.
                    self.physics.energy.stamina = stamina_before
                    return f"[FIREWALL REJECTION]: {e}", None, False
        return "[System] LLM offline.", None, False
