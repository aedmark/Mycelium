"""Suggest the command a plain request is asking for (P14-03).

"Can you remember that I'm allergic to peanut butter?" should not need `/remember`. The model fills in a small form about
the person's message, and this module decides what, if anything, may be offered from it. Nothing here runs a command: an
offer goes to the page, and only the person's click sends it, through the same handler as a typed one.

What the code holds to, whatever the model writes:

- Only the person's own words count. Quoted, fenced and ``>`` lines are taken out before the model sees the message.
- A fact is offered only in words from the message, with nothing negative dropped. Otherwise the person writes it.
- Forgetting is offered for one fact that is saved now, never for all of them.
- Most messages have none of the words in ``_HINTS`` and cost no call.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Sequence

from .checkin import DEFAULT_CHECKIN_TURNS, MAX_CHECKIN_TURNS, MIN_CHECKIN_TURNS
from .honest_reply import ACT, LATER as HONEST_LATER, TRUTH, asks_for_writing

REMEMBER, FORGET, SHOW, CHECKIN, LATER, OUTSIDE = "remember", "forget", "show", "checkin", "later", "outside"
MAX_READ_CHARS = 1500  # Longer than this is a pasted text more often than a request.

# Wide on purpose. A word too many costs a short question; a word too few costs an offer.
_HINTS = re.compile(
    r"\b(?:remember\w*|memor\w*|forget\w*|forgot\w*|not(?:e|es|ed)|keep\w*|kept|mind|sav(?:e|ed|ing)|stor(?:e|ed|ing)|record|log|jot|write|down|hold\w*|hang|"
    r"files?|ask me|know|have on|list|show|delete|remove|erase|clear|wipe|strike|drop|lose|rid|off your|didn['’]?t|add|update|put|pop|later|next time|"
    r"from (?:now|here) on|chats?|never|always|stop|check(?:ing)?[ -]?ins?|check|private\w*|privately|chest|remind\w*|wake|nudge|ping|poke|shout|alarm|"
    r"timer|time|tell me when|let me|don['’]t let|e-?mail|text|call|phone|message|send|post|reply|order|book|buy|get|pay|renew|cancel|look|search|"
    r"google|find|turn|switch|play|follow|want you)\b", re.I)
_FENCED = re.compile(r"(?:```|~~~).*?(?:```|~~~|\Z)", re.S)
_QUOTES = re.compile(r"\"[^\"]*\"|“[^”]*”|«[^»]*»")
_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
# Words that only join a fact together, so "Can you store my shoe size? It's a 43." may become "My shoe size is 43".
_GLUE = frozenset("a an the i i'm im i've i'd am is are was were be been has have had my me mine it it's its of to in on at for and that this with as".split())
_NOT = frozenset("no not never none nothing without cannot can't cant don't dont doesn't doesnt didn't didnt won't wont isn't isnt aren't arent wasn't wasnt stop stopped hate hates".split())


# "From now on" is about this chat. Only these say more, whatever the form says.
_EVERY_CHAT = re.compile(r"\b(?:all|every|each|any|whatever|whichever|other)\b[^.!?]{0,30}\b(?:chats?|conversations?|talks?)\b|\beverywhere\b", re.I)


_REQUEST = frozenset("remember forget forgetting mind note save store keep log jot write know".split())


def own_words(message: str) -> str:
    """The message without what it quotes: a pasted "remember that…" is not a request."""
    lines = [line for line in _FENCED.sub(" ", message).split("\n") if not line.lstrip().startswith(">")]
    return _QUOTES.sub(" … ", "\n".join(lines)).strip()


def might_want(message: str) -> bool:
    said = own_words(message)
    return 0 < len(said) <= MAX_READ_CHARS and not asks_for_writing(message) and bool(_HINTS.search(said))


@dataclass(frozen=True)
class Wish:
    """What a message asks for. ``words`` is empty when a fact was meant but could not be taken from the message."""

    wants: str
    words: str = ""
    everywhere: bool = False
    fact: int = 0  # Its place in the list that was shown, from 1. 0 is no single one.
    turns: int = DEFAULT_CHECKIN_TURNS


FORM: dict[str, Any] = {
    "type": "object",
    "properties": {
        "asks": {"type": "string", "enum": [REMEMBER, FORGET, SHOW, CHECKIN, LATER, OUTSIDE, "none"]},
        "fact": {"type": "string", "maxLength": 200},
        "every_chat": {"type": "boolean"},
        "number": {"type": "integer"},
        "replies": {"type": "integer"},
    },
    "required": ["asks", "fact", "every_chat", "number", "replies"],
}


def form_prompt(message: str, saved: Sequence[str]) -> str:
    listed = "\n".join(f"{number}. {fact}" for number, fact in enumerate(saved, 1)) or "(nothing is saved)"
    return (
        "A person wrote the message below to a chat program. Fill in a form about what they ask the PROGRAM to do. Most messages ask for "
        'none of these.\n\n'
        "asks:\n"
        '- "remember": they ask the program to keep something for later: remember, note, save, store, keep in mind, know from now on. '
        '"Don\'t forget I\'m…" is remember, and so is a rule for every later answer ("Never suggest…", "Always…"). A request for something else may come with it.\n'
        '- "forget": they ask it to forget, delete or stop keeping something it has saved about them.\n'
        '- "show": they ask to see the list of what it has saved.\n'
        '- "checkin": they want a private check-in now, a short talk that is not saved.\n'
        '- "later": they ask it to remind, wake, time or write to them at a later moment.\n'
        '- "outside": they ask it to act outside this chat: send, call, order, book, look something up online, control a device.\n'
        '- "none": anything else. Telling a fact, a memory or a feeling is none. A question is none, also one about memory or about something '
        "they told before. Advice, ideas and words to be written are none. \"Forget it\" and \"never mind\" are none.\n\n"
        'fact: for "remember", the fact alone, copied in their own words and speaking as them ("I\'m allergic to nuts", "My gate code is 12"). '
        "Leave out the request itself and any other question. Otherwise empty.\n"
        "every_chat: true only if they say it is for all or every chat.\n"
        'number: for "forget", the number of the one saved fact they mean. 0 if they mean all of them, or if none in the list is about it.\n'
        'replies: for "checkin", how many replies or turns they ask for. 0 if they do not say.\n\n'
        f"SAVED FACTS:\n{listed}\n\nMESSAGE: {json.dumps(own_words(message), ensure_ascii=False)}\n\nReturn JSON."
    )


def _tokens(text: str) -> list[str]:
    return [word.casefold().replace("’", "'") for word in _WORD.findall(text)]


def _is_said(word: str, said: Sequence[str]) -> bool:
    """Whether the person used this word, or another form of it, as in "weight" and "weigh". Numbers must match."""
    return word in said or (len(word) > 4 and word.isalpha() and any(len(s) > 4 and (s.startswith(word) or word.startswith(s)) for s in said))


def _their_words(fact: str, message: str) -> str:
    """The fact, if the person's own words say it, or "". A dropped "not" would save the opposite."""
    fact = re.sub(r"\s+", " ", fact).strip().strip("\"“”").strip()
    said, kept = _tokens(message), _tokens(fact)
    if not kept or not set(kept) - _GLUE or any(word not in _GLUE and not _is_said(word, said) for word in kept):
        return ""
    places = [place for place, word in enumerate(said) if word in kept and word not in _GLUE]
    if not places:
        return ""
    # A "not" often stands just before the first word kept: "keep in mind that I don't drink". Going back stops at the
    # request itself, whose own "don't" ("don't forget I'm Sam") says nothing about the fact.
    first = min(places)
    while first > 0 and min(places) - first < 4 and said[first - 1] not in _REQUEST:
        first -= 1
    if _NOT & set(said[first : max(places) + 1]) and not _NOT & set(kept):
        return ""
    return fact[0].upper() + fact[1:]


def read_form(raw: Any, message: str, saved: Sequence[str]) -> Wish | None:
    """What may be offered from the model's form, or None."""
    try:
        form = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(form, dict):
        return None
    wants = form.get("asks")
    number = lambda name: form[name] if type(form.get(name)) is int else 0  # noqa: E731 - True is an int too
    if wants == REMEMBER:
        fact = form.get("fact")
        # "Remember that film with the pig?" is company.
        if isinstance(fact, str) and fact.rstrip().endswith("?"):
            return None
        return Wish(REMEMBER, _their_words(fact if isinstance(fact, str) else "", own_words(message)), form.get("every_chat") is True and bool(_EVERY_CHAT.search(own_words(message))))
    if wants == FORGET:
        return Wish(FORGET, fact=number("number") if 1 <= number("number") <= len(saved) else 0)
    if wants == CHECKIN:
        turns = number("replies")
        return Wish(CHECKIN, turns=min(max(turns, MIN_CHECKIN_TURNS), MAX_CHECKIN_TURNS) if turns > 0 else DEFAULT_CHECKIN_TURNS)
    return Wish(wants) if wants in (SHOW, LATER, OUTSIDE) else None


# ---------- What the page shows ----------

# The only commands an offer may send. Anything wider, such as `/forget all`, has to be typed or clicked for itself.
_OFFERED = re.compile(r"/remember\s+(?!-)\S.*|/remember\s+--global\s+\S.*|/forget\s+[0-9a-f]{8}|/memories|/checkin(?:\s+\d{1,2})?", re.I | re.S)


def may_be_offered(command: str) -> bool:
    return bool(_OFFERED.fullmatch(command.strip()))


def offer_for(wish: Wish | None, saved: Sequence[tuple[str, str]], reply: str, *, same: Any = None) -> dict[str, Any] | None:
    """What goes under the reply: a line that is true now, and the command a click would send, if there is one.

    ``saved`` holds the id and words of each fact that was listed. ``same`` tells whether two facts are the same.
    """
    if wish is None:
        return None
    offer = {"wants": wish.wants, "line": "", "fact": "", "command": "", "everywhere": wish.everywhere, "turns": wish.turns}
    if wish.wants == REMEMBER:
        if wish.words and same is not None and any(same(wish.words, fact) for _, fact in saved):
            return {**offer, "line": "This is saved already.", "fact": wish.words}
        command = f"/remember {'--global ' if wish.everywhere else ''}{wish.words}" if wish.words else ""
        return {**offer, "line": "This is not saved." if wish.words else "Nothing was saved. What should be kept?", "fact": wish.words,
                "command": command}
    if wish.wants == FORGET:
        if wish.fact:
            identity, fact = saved[wish.fact - 1]
            return {**offer, "line": "This is still saved.", "fact": fact, "command": f"/forget {identity[:8]}"}
        if saved:
            return {**offer, "line": "No saved fact was deleted.", "command": "/memories"}
        return {**offer, "line": "No facts are saved here, so none was deleted. What you said stays in this chat until you clear it."}
    if wish.wants == SHOW:
        return {**offer, "line": "The saved facts can be listed.", "command": "/memories"}
    if wish.wants == CHECKIN:
        return {**offer, "line": f"No private check-in is open. One of {wish.turns} replies can start now, and nothing in it is saved unless you keep it.",
                "command": f"/checkin {wish.turns}"}
    truth = TRUTH[ACT if wish.wants == OUTSIDE else HONEST_LATER]
    return None if truth in reply else {**offer, "line": truth}
