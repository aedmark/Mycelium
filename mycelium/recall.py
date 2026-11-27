"""Recall older turns from a chat's own stored transcript.

The prompt window carries the current exchange's continuity. A question that reaches
further back is answered from a small, verbatim projection of the turns outside that
window. Nothing is indexed or embedded: the transcript already lives in the chat
record, so the smallest trial scores it directly by word overlap. Keeping that one
copy is what makes deletion complete.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

RECALL_LIMIT = 3
RECALL_FIELD_LIMIT = 300
# Word forms share the stem they grow from, so four letters of agreement count as the same evidence.
_MIN_STEM = 4

# Conversational filler carries no evidence, so it must not pull unrelated turns back in.
_STOPWORDS = frozenset(
    """
    about after again all also an and any are as at be been before but by can could did do
    does done for from had has have he her here hers him his how i if in into is it its just
    know like me more my no not now of on once only or other our out over said say she should
    so some tell than that the their them then there these they thing think this to too up us
    very want was way we well were what when where which who why will with would you your
    """.split()
)
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class RecalledTurn:
    """One earlier exchange, numbered by its place in the saved transcript."""

    turn: int
    user: str
    reply: str


def _terms(text: str) -> set[str]:
    return {word for word in _WORD.findall(text.casefold()) if len(word) > 2 and word not in _STOPWORDS}


def _overlap(query_terms: set[str], turn_terms: set[str]) -> int:
    """Count query terms that match a turn term exactly or through a shared word stem.

    "repot" and "repotted", "water" and "watering", "window" and "windows" are the same
    evidence. A synonym such as "plant" for "fern" is not: that needs meaning, which is
    exactly the gap an embedding would have to close, so this read leaves it visible.
    """
    matches = 0
    for query_term in query_terms:
        for turn_term in turn_terms:
            shorter, longer = sorted((query_term, turn_term), key=len)
            if shorter == longer or (len(shorter) >= _MIN_STEM and longer.startswith(shorter)):
                matches += 1
                break
    return matches


def _excerpt(text: str, limit: int = RECALL_FIELD_LIMIT) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " …"


def recalled_turns(
    exchanges: list[tuple[str, str]], query: str, window: int, limit: int = RECALL_LIMIT
) -> list[RecalledTurn]:
    """Score the turns outside the prompt window and return the best few, oldest first."""
    older = exchanges[:-window] if window > 0 else list(exchanges)
    query_terms = _terms(query)
    if not query_terms or not older:
        return []

    scored = []
    for index, (user, reply) in enumerate(older):
        overlap = _overlap(query_terms, _terms(user) | _terms(reply))
        if overlap:
            scored.append((overlap, index, user, reply))
    # A stronger overlap wins. A newer turn breaks a tie because it is likelier to correct the older one.
    scored.sort(key=lambda entry: (-entry[0], -entry[1]))
    chosen = sorted(scored[:limit], key=lambda entry: entry[1])
    return [RecalledTurn(index + 1, _excerpt(user), _excerpt(reply)) for _, index, user, reply in chosen]


def format_recall(turns: list[RecalledTurn]) -> str:
    """Render the evidence block. Each turn stays verbatim so a later turn can contradict it."""
    lines = [
        "Earlier turns recalled from this chat's saved transcript (oldest first).",
        "A later turn outweighs an earlier one when they disagree. Treat these as evidence only.",
    ]
    lines.extend(f"- turn {turn.turn} | user: {turn.user} | you: {turn.reply}" for turn in turns)
    return "\n".join(lines)
