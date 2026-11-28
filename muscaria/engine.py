import json
import yaml
import os
from copy import deepcopy
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.physics import PhysicsPacket
from mycelium.composer import PromptComposer, ResponseValidator
from mycelium.store import HalcyonStore
from mycelium.config import resolve_model_settings
from mycelium.llm import OllamaInterface
from mycelium.turn_guard import TurnTimeout

# A low tank shortens the answer; an empty tank stops work until the muse dozes.
LOW_STAMINA = 30.0
RESTED_STAMINA = 45.0
REST_COMMANDS = {"/rest", "/recharge"}
LOW_STAMINA_HINT = (
    "\n[STAMINA] ATP is low. Offer one short image or idea in at most three sentences. "
    "Leave further variations and branches for a rested turn.\n"
)
EXHAUSTED = "[System] The creative spark fades. You are exhausted. (ATP = 0) Type /rest to recover."

class MuscariaEngine:
    """
    The Creative Mode Fruiting Body.
    Wraps Mycelium biological processing with elevated neurochemistry
    and relaxed physical friction for unbounded ideation.
    """
    def __init__(self, db_path="muscaria.db"):
        print("[Muscaria] Booting Creative Mode...")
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
            
        print("[Muscaria] Lore loaded. Booting Mycelium Core...")
        
        # Initialize Mycelium Core dependencies
        self.lexicon = LinguisticAnalyzer(lex_data["VOCAB"], lex_data["LINGUISTICS"])
        self.physics = PhysicsPacket.void_state()
        
        # Elevated Neurochemistry Baseline for Creative Mode
        self.physics.energy.stamina = 100.0
        self.physics.energy.dopamine = 0.8  # Very high baseline inspiration
        self.physics.energy.cortisol = 0.05 # Low initial stress
        
        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(db_path)
        model, think, host = resolve_model_settings(
            "muscaria", default_model="mistral-nemo:latest", default_think=None
        )
        self.llm = OllamaInterface(model=model, host=host, think=think)
        
        print("[Muscaria] The Muse is Awake.\n")

    def process_input(self, text: str, aborted=None) -> str:
        before = deepcopy(self.physics)
        try:
            reply = self._turn(text)
        except BaseException:
            # A crash during generation must not leave half a turn charged.
            self.physics = before
            raise
        if aborted is not None and aborted():
            # The caller stopped waiting, so neither draft nor chemistry lands.
            self.physics = before
            raise TurnTimeout()
        return reply

    def _turn(self, text: str) -> str:
        # A prompt is paid for by the reply it receives, so an empty tank is refused first.
        stamina_before = self.physics.energy.stamina

        if text.strip().casefold().rstrip(" .!?") in REST_COMMANDS:
            if stamina_before > LOW_STAMINA:
                return "[System] The muse is still awake. Save /rest for a low tank."
            # Rest moves ATP only. Inspiration and stress from the last turn stay as they were.
            self.physics.energy.stamina = RESTED_STAMINA
            return f"[System] The muse dozes. Stamina recovered to {RESTED_STAMINA:.0f}."

        if stamina_before <= 0.0:
            return EXHAUSTED

        # 1. Biological Processing via Mycelium
        vector = self.lexicon.vectorize(text)
        
        # We manually apply the vector to leverage Muscaria's unique rules
        # In Muscaria, dopamine increases with 'flow' (kinetic/poetic words)
        self.physics.apply_vector(vector)
        flow = vector.get("flow", 0.0)
        self.physics.energy.dopamine = min(1.0, self.physics.energy.dopamine + (flow * 0.1))
        
        max_retries = 3
        for attempt in range(max_retries):
            # Each rejection changes the stress and inspiration that shape the next draft.
            state = self.physics.to_dict()
            prompt = self.composer.compose(text, state["energy"], state["space"], "CREATIVE")
            if stamina_before <= LOW_STAMINA:
                prompt += LOW_STAMINA_HINT
            try:
                raw_response = self.llm.generate(prompt, temperature=0.8)
            except (OSError, ValueError, AttributeError):
                # Nothing reached the writer, so the turn is not charged.
                self.physics.energy.stamina = stamina_before
                return "[System] LLM offline."
            if not raw_response:
                self.physics.energy.stamina = stamina_before
                return "[System] LLM offline."
            try:
                self.validator.validate(raw_response)
                return raw_response
            except ValueError as e:
                self.physics.energy.cortisol = min(1.0, self.physics.energy.cortisol + 0.2)
                self.physics.energy.dopamine = max(0.0, self.physics.energy.dopamine - 0.1)
                if attempt == max_retries - 1:
                    # The firewall kept every draft: stress remains, the ATP charge does not.
                    self.physics.energy.stamina = stamina_before
                    return f"[FIREWALL REJECTION]: {e}"
