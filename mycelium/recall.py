"""Recall older turns from a chat's own stored transcript.

The prompt window carries the current exchange's continuity. A question that reaches
further back is answered from a small, verbatim projection of the turns outside that
window. Nothing is indexed or embedded: the transcript already lives in the chat
record, so the smallest trial scores it directly by word overlap. Keeping that one
copy is what makes deletion complete.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

RECALL_LIMIT = 3
RECALL_FIELD_LIMIT = 300
# A rewrite reads the older turns, so its own prompt needs a bound of its own. The bound is spread over the
# whole history: a question that reaches past the window asks about an old fact, so keeping only the newest
# turns hid exactly the turns recall exists to find.
REWRITE_TURNS_LIMIT = 40
REWRITE_FIELD_LIMIT = 200
REWRITE_REPLY_LIMIT = 300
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

# The refusal sentinel is not decoration: without a way to decline, the model answers in prose, and that
# prose matched real turns through words like "keeping" and "every", granting evidence to absent questions.
_REWRITE_PROMPT = """Rewrite the question below in the words this transcript already uses, so a word search
can find the turn that answers it. Keep every fact the question asks about. Use only words from the
transcript. If no turn in the transcript answers the question, reply with exactly NONE and nothing else.

Transcript:
{transcript}

Question: {question}

Rewritten question:"""

_REFUSALS = ("does not contain", "impossible", "no information")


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


def _spread(items: list[tuple[str, str]], limit: int) -> list[tuple[str, str]]:
    """Take at most `limit` turns spread evenly over the whole list, keeping both ends.

    Sampling rather than cutting is what lets a fixed prompt bound cover a long chat: the newest turns alone
    drop the oldest facts, and those are the facts a question reaching past the window is asking for.
    """
    if len(items) <= limit:
        return list(items)
    if limit <= 1:
        return items[-1:]
    step = (len(items) - 1) / (limit - 1)
    return [items[round(index * step)] for index in range(limit)]


def rewrite_prompt(question: str, older: list[tuple[str, str]]) -> str:
    """Frame the question against the older turns so the model can answer in their words or decline."""
    transcript = "\n".join(
        f"- {_excerpt(user, REWRITE_FIELD_LIMIT)}" for user, _ in _spread(older, REWRITE_TURNS_LIMIT)
    )
    return _REWRITE_PROMPT.format(transcript=transcript, question=question)


def parse_rewrite(reply: str | None) -> str | None:
    """Keep a rewrite the model stood behind, and discard a refusal in any form."""
    if not reply:
        return None
    text = " ".join(reply.split()).strip().strip('"').strip()
    if not text or text.upper() == "NONE":
        return None
    lowered = text.casefold()
    if any(marker in lowered for marker in _REFUSALS):
        return None
    return _excerpt(text, REWRITE_REPLY_LIMIT)


def _scored(older: list[tuple[str, str]], query_terms: set[str]) -> list[tuple[int, int, str, str]]:
    """Rank the turns that match at least one query term, strongest first."""
    scored = []
    for index, (user, reply) in enumerate(older):
        overlap = _overlap(query_terms, _terms(user) | _terms(reply))
        if overlap:
            scored.append((overlap, index, user, reply))
    # A stronger overlap wins. A newer turn breaks a tie because it is likelier to correct the older one.
    scored.sort(key=lambda entry: (-entry[0], -entry[1]))
    return scored


def recalled_turns(
    exchanges: list[tuple[str, str]],
    query: str,
    window: int,
    limit: int = RECALL_LIMIT,
    rewrite: Callable[[str, list[tuple[str, str]]], str | None] | None = None,
) -> list[RecalledTurn]:
    """Score the turns outside the prompt window and return the best few, oldest first.

    A rewrite only widens the words the search accepts. It never adds a turn of its own, and it is asked
    only for turns already outside the window, so the stored transcript stays the single copy.
    """
    older = exchanges[:-window] if window > 0 else list(exchanges)
    query_terms = _terms(query)
    if not query_terms or not older:
        return []

    scored = _scored(older, query_terms)
    # A rewrite can only add words, so it earns its model call only where the word read came back empty:
    # on a hit it restates evidence already in hand, for the same turns and about 0.4 s more.
    if not scored and rewrite is not None:
        try:
            expanded = parse_rewrite(rewrite(query, older))
        except (OSError, ValueError, AttributeError):
            # Recall is optional evidence, so a rewrite that fails leaves the word-stem read intact.
            expanded = None
        if expanded:
            scored = _scored(older, query_terms | _terms(expanded))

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
