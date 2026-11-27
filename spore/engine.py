import json
import yaml
import os
from copy import deepcopy
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.physics import PhysicsPacket
from mycelium.composer import PromptComposer, ResponseValidator
from mycelium.store import HalcyonStore
from mycelium.llm import OllamaInterface
from mycelium.turn_guard import TurnTimeout

class SporeEngine:
    """
    The Technical Mode Fruiting Body.
    Wraps Mycelium biological processing with strict lexical validation,
    low drag for code structures, and zero conversational fluff.
    """
    def __init__(self, db_path="spore.db"):
        print("[Spore] Booting Technical Kernel...")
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
        
        # Initialize Mycelium Core dependencies
        self.lexicon = LinguisticAnalyzer(lex_data["VOCAB"], lex_data["LINGUISTICS"])
        self.physics = PhysicsPacket.void_state()
        
        # Technical Mode operates on cold efficiency (low baseline dopamine, low cortisol)
        self.physics.energy.stamina = 100.0
        self.physics.energy.dopamine = 0.1 
        self.physics.energy.cortisol = 0.1
        
        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(db_path)
        self.llm = OllamaInterface()
        
        print("[Spore] Kernel Active. Ready for input.\n")

    def process_input(self, text: str, aborted=None) -> str:
        before = deepcopy(self.physics)
        try:
            reply = self._turn(text)
        except BaseException:
            # A crash during generation must not leave half a turn charged.
            self.physics = before
            raise
        if aborted is not None and aborted():
            # The caller stopped waiting, so neither draft nor ATP cost lands.
            self.physics = before
            raise TurnTimeout()
        return reply

    def _turn(self, text: str) -> str:
        # 1. Biological Processing via Mycelium
        vector = self.lexicon.vectorize(text)
        self.physics.apply_vector(vector)
        
        if self.physics.energy.stamina <= 0.0:
            return "[System] Kernel Panic: Exhaustion. (ATP = 0)"
            
        # 2. Compose Prompt via Mycelium
        state = self.physics.to_dict()
        prompt = self.composer.compose(text, state["energy"], state["space"], "TECHNICAL")

        # Spore leaves its vitals steady after a rejected draft, so its prompt stays valid.
        max_retries = 3
        for attempt in range(max_retries):
            try:
                raw_response = self.llm.generate(prompt, temperature=0.1)
            except (OSError, ValueError, AttributeError):
                return "[System] LLM offline."
            if not raw_response: return "[System] LLM offline."
            try:
                self.validator.validate(raw_response)
                return raw_response
            except ValueError as e:
                if attempt == max_retries - 1:
                    return f"[FIREWALL REJECTION]: {e}"
