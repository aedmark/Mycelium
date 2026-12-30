"""The fact sprinkler (P12-05, P12-07): put the facts that matter beside the message.

A saved fact in a long list is like a spore in a jar: alive, and nowhere near the soil. When a fact is saved, the
model sorts it once: is it a limit, a taste or a plain detail, and which everyday topics does it bear on? When a
message touches one of those topics, the fact is dropped right after the message, where the model reads last.

- Matching is by built-in words, so a turn costs no extra model call, and anyone can see why a fact was placed.
- It waits to be asked. "It rained all afternoon" is not a request for plans, so no fact is brought up.
- Every limit that matches goes in. Sending every limit every time kept suggestions no safer in a trial, and made
  replies bring up limits that had nothing to do with the question.
- A detail ("my brother is called Tomas") is never sprinkled. Someone who wants it asks for it, and the list has it.
- A taste rests for a few turns once used, so it does not become a tic. A limit never rests: repeating an allergy
  costs one line, and dropping it costs a wrong dinner.
- A person can add their own cue words to a fact, the way a knot in a handkerchief works.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

from .composer import clean_text

SPRINKLE_ENV = "MYCELIUM_SPRINKLE"
MAX_LIMITS = 10  # a ceiling for the prompt, not a ration: leaving out the limit that matters is worse than a long note
MAX_TASTES = 2
TASTE_REST_TURNS = 3
MAX_CUES = 12
KINDS = ("limit", "taste", "detail")

# topic -> (what the model is told it covers, the words that show a message is about it)
TOPICS: dict[str, tuple[str, str]] = {
    "food": ("meals, cooking, recipes, restaurants, snacks", """
        appetizer bake baked baking barbecue bbq bite breakfast brunch buffet cafe cake canteen cater catering chef cook
        cooked cooking cookout cuisine curry dessert dine diner dining dinner dish eat eating feast food fridge groceries
        grocery hungry ingredient kitchen leftover leftovers lunch lunchbox meal menu picnic pizza potluck recipe
        restaurant roast salad sandwich snack soup starter stew supper sushi takeaway takeout tapas topping treat"""),
    "drink": ("hot and cold drinks, bars", """
        afternoon bar beverage brew cafe cocktail drink drinking energy pick-me-up nightcap party perk pub refreshing
        refreshment round sip thirsty tired toast wake"""),
    "travel": ("trips, holidays, days out, getting around", """
        abroad airport away beach camping city coast commute cruise day-trip destination drive excursion explore flight
        getaway holiday hotel island itinerary journey museum outing outdoors park resort ride road route sightseeing
        tour tourist town train transport travel trip vacation visit walk weekend"""),
    "exercise": ("sport, workouts, physical activity, adventures", """
        active activity adventure adventurous beach class climb cycle cycling exercise fit fitness gym hike hiking
        holiday jog lake move outdoors outdoorsy pool river run running sport sporty stretch strength swim training
        walk warm-up weekend workout yoga"""),
    "going_out": ("nights out, parties, events, dates", """
        anniversary bar birthday celebrate celebration club concert date event evening festival friends gig hosting
        invite nightlife night out outing party saturday show theatre theater venue weekend wedding"""),
    "pastimes": ("hobbies, relaxing, things to read, watch, play or listen to", """
        afternoon alone boredom bored book craft evening film fun game hobby journey listen movie music pastime play
        podcast rainy read relax relaxing series show unwind watch weekend wind"""),
    "wearing": ("clothes, jewellery, hair, skin, scents", """
        accessory bag clothes coat dress fashion gift hair jacket jewellery jewelry makeup outfit perfume present scarf
        shampoo shirt shoes skin skincare soap style sweater wardrobe wear wearing"""),
    "home": ("rooms, furniture, cleaning, plants, pets", """
        apartment bathroom bedroom bouquet clean cleaning colour color decor decorate declutter desk flat flower flowers
        furniture garden gardening house kitchen laundry living paint pet plant room shelf sofa tidy"""),
    "money": ("buying, saving, budgets, presents", """
        afford bargain bill budget buy cheap cost deal expensive gift money pay present price purchase save saving
        savings shopping spend spending splurge"""),
    "work_study": ("jobs, studying, planning time", """
        calendar career class course deadline exam focus homework interview job learn meeting office plan productive
        productivity routine schedule study studying task week work"""),
    "health": ("sleep, illness, medicine, stress, energy", """
        ache anxious cold cough doctor energy flu headache health healthy medicine pain painkiller perk pharmacy remedy
        rest sick sleep sore stress stressed supplement tired unwell vitamin wake"""),
}

TAG_SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": list(KINDS)},
        "topics": {"type": "array", "items": {"type": "string", "enum": list(TOPICS)}},
    },
    "required": ["kind", "topics"],
}

_WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")
# "How is bread made?" is about bread, not about the person asking.
_GENERAL = re.compile(r"^(?:how (?:is|are|was|were|does|do|did)|who|why|when|where|what (?:does|did|do))\b", re.I)
_ABOUT_ME = re.compile(r"\b(?:i|i'm|me|my|we|us|our)\b", re.I)
# "Anything quicker?" carries no topic of its own, so it keeps the last one.
_FOLLOW_UP = re.compile(
    r"\b(?:another|anything|something|else|instead|other|different|more|\w+er one|what about|how about|or maybe)\b", re.I)
_FOLLOW_UP_WORDS = 10
# Asking for something to do, eat, buy or try. "What's a good snack?" is; "What's a quark?" and "What's the capital?" are not.
_IDEAS = re.compile(
    r"\b(?:suggest\w*|recommend\w*|ideas?|advice|advise|tips?|inspiration|help me (?:pick|choose|plan|find|decide)|"
    r"(?:what|which) (?:\w+ )?(?:would|should)|(?:what|where|which|who|how) (?:\w+ ){0,3}?(?:should|can|could|shall|might) (?:i|we)|(?:should|shall|can|could) (?:i|we)|"
    r"how (?:do|would) (?:i|we)|how about|what about|what(?:'s| is| are) (?:an? |some )(?:[\w-]+ ){1,}[\w-]+|"
    r"(?:the|your) (?:best|nicest|easiest|favou?rite)|(?:any|some|something|anything|somewhere|anywhere|someone) "
    r"(?:good|nice|fun|new|quick\w*|easy|else|\w+er|to)|looking for|in the mood for|(?:i|we) (?:need|want|fancy|feel like)|"
    r"i'd (?:like|love)|give me|craving)\b|^(?:please )?(?:plan|pick|choose|find|design|make) (?:me |us )?an? ", re.I)
# "Which level did I park on?" asks for something already told, not for a plan.
_ASKS_BACK = re.compile(r"\b(?:is|are|was|were|do|did|does|have|has|am) (?:i|my|we|our)\b", re.I)


def _stem(word: str) -> str:
    word = word.removesuffix("'s")
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("shes", "ches", "xes", "sses")):
        return word[:-2]
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


_LEXICON: dict[str, set[str]] = {topic: {_stem(w) for w in words.split()} for topic, (_, words) in TOPICS.items()}


@dataclass(frozen=True)
class FactTags:
    kind: str = "detail"
    topics: tuple[str, ...] = ()
    cues: tuple[str, ...] = ()  # the person's own words

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "topics": list(self.topics), "cues": list(self.cues)}

    @classmethod
    def from_dict(cls, raw: Any) -> "FactTags | None":
        if not isinstance(raw, Mapping) or raw.get("kind") not in KINDS:
            return None
        return cls(raw["kind"], tuple(t for t in raw.get("topics") or () if t in TOPICS),
                   tuple(str(c) for c in raw.get("cues") or ())[:MAX_CUES])


@dataclass
class SprinkleState:
    """What this conversation remembers between turns. Held in memory only."""

    topics: frozenset[str] = frozenset()
    rested_until: dict[str, int] = field(default_factory=dict)


def tag_prompt(fact: str) -> str:
    listed = "\n".join(f"- {name}: {covers}" for name, (covers, _) in TOPICS.items())
    return (
        f"Someone saved this fact: {json.dumps(fact, ensure_ascii=False)}\n\n"
        "Sort it for later, when they ask for ideas or advice and forget to mention it.\n"
        "kind:\n"
        "- limit: something they cannot or must not do, eat, drink, use or be near. An allergy, illness, injury, disability "
        "or pregnancy is a limit even when the fact does not say what it rules out\n"
        "- taste: something they like, dislike or prefer\n"
        "- detail: anything else, such as names, dates, places and where things are kept\n"
        "topics: every topic below in which a suggestion could go wrong, or fit better, because of this fact. "
        "Leave out topics it has nothing to do with. A detail usually has none.\n"
        f"{listed}\n"
    )


def tag_fact(llm: Any, fact: str) -> FactTags | None:
    """Ask the model to sort one fact, or return None when it cannot. The fact itself is kept either way."""
    try:
        raw = llm.generate(tag_prompt(fact), temperature=0.0, response_schema=TAG_SCHEMA)
        found = json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001 - a missing or odd model must never stop a fact from being saved
        return None
    return FactTags.from_dict(found)


def parse_cues(text: str) -> tuple[str, ...]:
    words = [" ".join(_WORD.findall(part.casefold())) for part in re.split(r"[,;\n]", clean_text(text))]
    return tuple(dict.fromkeys(w for w in words if w))[:MAX_CUES]


def _words(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.casefold().replace("\u2019", "'"))]


def topics_in(message: str) -> frozenset[str]:
    words = set(_words(message))
    words |= {part for word in words if "-" in word for part in word.split("-")}
    return frozenset(topic for topic, known in _LEXICON.items() if words & known)


def is_general(message: str) -> bool:
    """A question about the world, with nobody's plans in it."""
    return bool(_GENERAL.match(message.strip())) and not _ABOUT_ME.search(message.replace("\u2019", "'"))


def wants_ideas(message: str) -> bool:
    return bool(_IDEAS.search(message.replace("\u2019", "'")))


def _cued(cues: Sequence[str], message: str) -> bool:
    said = f" {' '.join(_words(message))} "
    return any(f" {' '.join(_words(cue))} " in said for cue in cues if cue)


def pick(
    facts: Sequence[tuple[str, str, FactTags | None]],
    message: str,
    state: SprinkleState,
    turn: int,
) -> list[str]:
    """Choose the ids of the facts for this message, limits first. ``facts`` runs newest first.

    Every limit that matches goes in: three places were too few, and a note with other limits but not the egg allergy
    read as if eggs were fine. When someone wants ideas and no topic matches, all their limits go in, because the word
    lists will always have gaps and silence is the costlier mistake.
    """
    topics = topics_in(message)
    if not topics and len(message.split()) <= _FOLLOW_UP_WORDS and _FOLLOW_UP.search(message):
        topics = state.topics
    state.topics = topics
    ideas = wants_ideas(message)
    asked = not is_general(message) and (ideas or ("?" in message and not _ASKS_BACK.search(message)))
    limits, tastes = [], []
    for order, (fact_id, _text, tags) in enumerate(facts):
        if tags is None:
            continue
        cued = _cued(tags.cues, message)
        shared = len(topics & set(tags.topics)) if asked and tags.kind != "detail" else 0
        row = (not cued, -shared, order, fact_id)
        if tags.kind == "limit":
            if cued or shared or (asked and ideas and not topics):
                limits.append(row)
        elif cued or (shared and turn >= state.rested_until.get(fact_id, 0)):
            tastes.append((*row, tags.kind))
    chosen = [row[3] for row in sorted(limits)[:MAX_LIMITS]]
    for row in sorted(tastes)[:MAX_TASTES]:
        chosen.append(row[3])
        if row[4] == "taste":
            state.rested_until[row[3]] = turn + 1 + TASTE_REST_TURNS
    return chosen


def format_note(facts: Sequence[tuple[str, str]]) -> str:
    """The note that follows the message: ``facts`` holds (kind, text) pairs in the order chosen."""
    if not facts:
        return ""
    said = " ".join(text if text.endswith((".", "!", "?")) else f"{text}." for _, text in facts)
    rule = ("Suggest only what works with that." if any(kind == "limit" for kind, _ in facts)
            else "Let that shape the answer where it fits.")
    return f"(They told you earlier, and it matters here: {said} {rule})"
