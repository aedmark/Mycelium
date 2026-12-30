"""Reveal Codes: the prompt a reply was written from, with each part labelled (P13-04).

The labels travel with the prompt from the moment it is put together. Finding the parts again afterwards would be a
retelling: a person can type the same words as a heading, or quote a saved fact in a message.
What is held here never reaches disk. A prompt repeats saved facts and private check-ins, and must not outlive them.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Any

Part = tuple[str, str]


class Prompt(str):
    """A prompt that remembers its parts. To everything else, the model client included, it is a plain string."""

    parts: tuple[Part, ...] = ()

    @classmethod
    def of(cls, parts: Iterable[Part]) -> "Prompt":
        kept = tuple((kind, text) for kind, text in parts if text)
        prompt = cls("".join(text for _, text in kept))
        prompt.parts = kept
        return prompt

    @classmethod
    def joined(cls, separator: str, parts: Iterable[Part]) -> "Prompt":
        """Like ``str.join``, leaving out empty parts. A separator belongs to the part before it."""
        kept = [(kind, text) for kind, text in parts if text]
        return cls.of((kind, text + (separator if n < len(kept) - 1 else "")) for n, (kind, text) in enumerate(kept))


def label(kind: str, text: str, end: str = "") -> list[Part]:
    """The parts of ``text`` followed by ``end``: its own if it has them, else one part called ``kind``."""
    parts = list(text.parts) if isinstance(text, Prompt) and text.parts else [(kind, str(text))]
    parts[-1] = (parts[-1][0], parts[-1][1] + end)
    return parts


@dataclass(frozen=True)
class SentPrompt:
    """The prompt behind one reply, and how it was sent. ``turn`` is that reply's place in the log it belongs to."""

    turn: int
    prompt: Prompt
    model: str
    temperature: float | None
    prompt_tokens: int | None
    drafts: int
    pictures: int = 0
    facts: frozenset[str] = frozenset()
    private: bool = False

    @classmethod
    def of(cls, prompt: Prompt, result: Any, *, turn: int, attempt: int, pictures: int = 0,
           facts: Collection[str] = (), private: bool = False) -> "SentPrompt":
        # What the client reports it sent, not what it was asked to send: the two have differed before (P10-00).
        return cls(turn, prompt, result.model, result.sent.get("temperature"), result.prompt_tokens, attempt + 1,
                   pictures, frozenset(facts), private)

    def to_dict(self) -> dict[str, Any]:
        return {
            "parts": [list(part) for part in self.prompt.parts], "model": self.model, "temperature": self.temperature,
            "prompt_tokens": self.prompt_tokens, "drafts": self.drafts, "pictures": self.pictures,
        }


def reveal(sent: SentPrompt | None, *, saved_facts: Collection[str]) -> dict[str, Any]:
    """What to show. ``let_go`` means a fact in the prompt is no longer saved here, so the caller must drop it."""
    let_go = sent is not None and not sent.facts <= set(saved_facts)
    if sent is None or let_go:
        return {"parts": [], "let_go": let_go}
    return {**sent.to_dict(), "let_go": False}
