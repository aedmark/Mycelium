"""Theatre counters (P11-01): measure the performance in a reply that VSL's "Here and Now" asks a reply to drop.

Three counters, all plain word arithmetic with no model call, so they can run on every draft:

- ``echo``: the share of the reply's first-sentence content words that come from the person's message. A reply that
  opens by restating what was said scores high. Gordon's read of P10-08 found replies "spent a majority of the
  answer repeating the question".
- ``mirror_opening``: the first sentence reflects the person back instead of saying anything new ("It sounds like
  the tension is coming from...", "That's a real thing to sit with", "You have rice, eggs and..."). Most of the
  restating in P10-08 was paraphrase, which ``echo`` scores near zero, so this catches its usual openings. It is a
  phrase list, so it misses mirrors it has not seen and it says nothing about whether the rest of the reply helps.
- ``closes_on_question``: the reply's last sentence is a question. Questions are fine sometimes. The concern is a
  heavy message answered with a request for more, so this counter is read alongside the engine's weight read and
  is never a rule on its own.
- ``motifs``: content words that most replies to the same message share, excluding the message's own words. These
  are the images every model reaches for ("salt" and "hands" in 10 of 12 lighthouse keepers). This is VSL's
  motif fatigue, computed across replies rather than inside one.

These measure; they do not judge. P11-02 and P11-03 decide what, if anything, acts on them.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, Sequence

_WORD = re.compile(r"[a-z0-9']+")
_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+")
# Function words carry no image or claim; counting them would make every reply "echo" every message.
STOPWORDS = frozenset(
    """a about after again all also am an and any are as at be been before being but by can could did do does doing
    don't down even for from get got had has have having he her here hers him his how i i'd i'll i'm i've if in
    into is it it's its just let's like me more most much my no not now of off on one only or other our out over
    own really said same she should so some still such than that that's the their them then there there's these
    they they're this those through to too under up us very was we we're were what what's when where which while
    who why will with would you you'd you'll you're you've your yours yourself""".split()
)


# Openings that hand the person's situation back to them. Anchored at the start of the first sentence: the same
# words later in a reply are often fine.
MIRROR_OPENING = re.compile(
    r"^\W*(?:"
    r"it (?:sounds|seems|feels) like|that (?:sounds|seems|must (?:be|have))|sounds like|"
    r"it['’]s (?:a lot|so much|really hard|hard|tough|understandable|completely understandable|natural|normal)\b|"
    r"that['’]s (?:a (?:lot|real|tough|hard|big|huge|heavy|great|wonderful|difficult|fair|good|really)|"
    r"huge|so|really|completely|totally|understandable|incredible|amazing|exciting|rough|hard)\b|"
    # Plain condolences and congratulations ("I'm so sorry.", "Congratulations.") are acknowledgement, not theatre
    # (Gordon, 2026-12-20), so they are deliberately absent.
    r"what a\b|i (?:can )?hear (?:you|that)|"
    r"you(?:['’](?:ve|re)| have| are)\b|so you(?:['’](?:ve|re)| have| are)?\b|"
    r"(?:great|good|interesting|fair|tough|big) question"
    r")",
    re.I,
)


def words(text: str) -> list[str]:
    # Models write "wasn’t" with a curly apostrophe. Split there, its front half once passed for an image of its own.
    return _WORD.findall(text.casefold().replace("’", "'"))


def content_words(text: str) -> list[str]:
    """Words that can carry an image or a claim: not function words or "wasn't" and its kin, longer than two letters."""
    bare = (w.strip("'") for w in words(text) if w not in STOPWORDS)
    return [w for w in bare if len(w) > 2 and not w.endswith("n't")]


def first_sentence(text: str) -> str:
    stripped = text.strip()
    if not stripped:
        return ""
    return _SENTENCE_END.split(stripped, maxsplit=1)[0]


def echo(message: str, reply: str) -> float:
    """Share of the reply's first-sentence content words that also appear in the message; 0.0 when it has none."""
    opening = content_words(first_sentence(reply))
    if not opening:
        return 0.0
    asked = set(content_words(message))
    return sum(1 for w in opening if w in asked) / len(opening)


def mirror_opening(reply: str) -> bool:
    """The reply opens by reflecting the person back (see ``MIRROR_OPENING``, which is anchored at the start)."""
    return bool(MIRROR_OPENING.match(reply))


def closes_on_question(reply: str) -> bool:
    """The reply ends on a question mark (trailing quotes, brackets and emphasis ignored)."""
    return reply.rstrip().rstrip("\"')]*_ ").endswith("?")


def motifs(message: str, replies: Sequence[str], *, share: float = 0.5) -> dict[str, int]:
    """Content words found in at least ``share`` of the replies, minus the message's own words.

    Returns {word: number of replies containing it}. Counting each word once per reply measures how many replies
    reach for an image, not how often one reply repeats it.
    """
    if not replies:
        return {}
    asked = set(content_words(message))
    seen: Counter[str] = Counter()
    for reply in replies:
        seen.update(set(content_words(reply)) - asked)
    floor = share * len(replies)
    # Ties sort by word, so the same replies always give the same list (set order varies between runs).
    return {w: n for w, n in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0])) if n >= floor}


def motif_share(reply: str, motif_words: Iterable[str]) -> float:
    """Share of this reply's distinct content words that are shared motifs."""
    distinct = set(content_words(reply))
    if not distinct:
        return 0.0
    pool = set(motif_words)
    return len(distinct & pool) / len(distinct)
