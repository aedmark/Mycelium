import json
import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .adventure_snapshot import AdventureSnapshot
from .chat_intake import has_credential
from .composer import PromptComposer, ResponseValidator
from .lexicon import LinguisticAnalyzer
from .config import resolve_model_settings
from .llm import OllamaInterface
from .physics import PhysicsPacket
from .recall import format_recall, recalled_turns, rewrite_prompt
from .vector_index import OllamaEmbedder


MAX_MESSAGE_CHARS = 4_000
MAX_REPLY_CHARS = 4_000
MAX_EXCHANGES = 6
# Off by default: the rewrite spends a model call whenever the word read finds nothing past the window.
RECALL_REWRITE_ENV = "MYCELIUM_RECALL_REWRITE"


@dataclass
class ChatSession:
    physics: PhysicsPacket = field(default_factory=PhysicsPacket.void_state)
    # Stamina charges each completed turn, bounding the transcript even when the prompt window rolls forward.
    exchanges: list[tuple[str, str]] = field(default_factory=list)
    adventure_snapshot: AdventureSnapshot | None = None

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


class MyceliumEngine:
    def __init__(
        self,
        llm: OllamaInterface | None = None,
        *,
        recall_rewrite: bool | None = None,
        embedder: OllamaEmbedder | None = None,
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
                "core", default_model="gemma4:12b", default_think=False
            )
            self.llm = OllamaInterface(model=model, host=host, think=think)
        host = getattr(self.llm, "host", "http://127.0.0.1:11434")
        self.embedder = embedder if embedder is not None else OllamaEmbedder(host=host)
        self.recall_rewrite = (
            os.environ.get(RECALL_REWRITE_ENV) == "1" if recall_rewrite is None else recall_rewrite
        )

    def _rewrite_query(self, question: str, older: list[tuple[str, str]]) -> str | None:
        """Ask the model for the transcript's own words, so a synonym can reach a turn the stem read misses."""
        try:
            reply = self.llm.generate(rewrite_prompt(question, older), temperature=0.0)
        except (OSError, ValueError, AttributeError):
            return None
        return reply

    def process_input(self, text: str, session: ChatSession) -> str:
        if has_credential(text):
            raise ChatTurnError(
                "credential_withheld",
                "This message appears to contain a credential. Remove it and try again.",
                422,
            )

        physics = session.physics
        physics.apply_vector(self.lexicon.vectorize(text))
        if physics.energy.stamina <= 0:
            raise ChatTurnError("exhausted", "This chat is exhausted. Start a new chat.", 409)

        snapshot = session.adventure_snapshot
        if snapshot and (answer := snapshot.pickup_answer(text)):
            session.exchanges.append((text, answer))
            return answer

        # The transcript is the only copy, so a question that reaches past the window reads it directly.
        recalled = recalled_turns(
            session.exchanges,
            text,
            MAX_EXCHANGES,
            rewrite=self._rewrite_query if self.recall_rewrite else None,
            embedder=self.embedder,
            cortisol=physics.energy.cortisol,
        )
        for _ in range(3):
            # Cortisol from a rejected draft shapes the next attempt's prompt.
            prompt = self.composer.compose(
                text,
                session.vitals(),
                physics.to_dict()["space"],
                history=session.exchanges[-MAX_EXCHANGES:],
                recalled_context=format_recall(recalled) if recalled else None,
                adventure_context=snapshot.model_dump_json() if snapshot else None,
            )
            try:
                reply = self.llm.generate(prompt)
            except (OSError, ValueError, AttributeError):
                raise ChatTurnError("model_unavailable", "Ollama could not return a reply.", 502) from None
            if not reply:
                raise ChatTurnError("model_unavailable", "Ollama could not return a reply.", 502)
            try:
                self.validator.validate(reply)
                if len(reply) > MAX_REPLY_CHARS or has_credential(reply):
                    raise ValueError("Reply failed the chat intake limits.")
            except ValueError:
                physics.energy.cortisol = min(1.0, physics.energy.cortisol + 0.1)
                continue
            session.exchanges.append((text, reply))
            return reply

        raise ChatTurnError("reply_rejected", "The model did not produce an acceptable reply.", 502)
