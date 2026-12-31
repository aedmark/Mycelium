"""The fact sprinkler (P12-05, P12-07): put the facts that matter beside the message.

A saved fact in a long list is like a spore in a jar: alive, and nowhere near the soil. When a fact is saved, the
model sorts it once: is it a limit, a taste or a plain detail, and which everyday topics does it bear on? When a
message touches one of those topics, the fact is dropped right after the message, where the model reads last.

- It waits to be asked. "It rained all afternoon" is not a request for plans, so no fact is brought up.
- When someone asks for ideas, the model says yes or no to each limit first, which takes about a quarter of a second each.
  Word lists never learned that a party has food; the model knows.
- Only a yes the model is sure of counts. Small models like to agree, and a reluctant yes put allergies in birthday cards.
- Everything else is matched by built-in words at no cost: tastes, plain questions, and any limit the model gave no answer for.
- A detail ("my brother is called Tomas") is never sprinkled. Someone who wants it asks for it, and the list has it.
- A taste rests for a few turns once used, so it does not become a tic. A limit never rests: repeating an allergy
  costs one line, and dropping it costs a wrong dinner.
- A person can add their own cue words to a fact, the way a knot in a handkerchief works.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Sequence

from .composer import clean_text

SPRINKLE_ENV = "MYCELIUM_SPRINKLE"
MAX_LIMITS = 10  # a ceiling for the prompt, not a ration: leaving out the limit that matters is worse than a long note
SURE = 0.95  # how likely "true" must have been for a yes to count
MAX_JUDGED = 16  # each limit asked about adds roughly a quarter of a second; older ones past this go by the word lists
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
# A person's own cue may be in any script, or a number: "ужин", "café", "1920s".
_CUE_WORD = re.compile(r"[^\W_]+(?:-[^\W_]+)*")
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
    r"i'd (?:like|love)|give me|craving|what(?:'s| is) (?:good|nice|fun|tasty|relaxing|healthy) (?:for|to|with|after|on)|"
    r"what goes (?:\w+ )?with|where(?:'s| is) an? (?:good|nice|great|fun|quiet))\b|^how to\b|^any\b[^.!]*\?|"
    # Notes to self: "Seasoning for stir-fry?", "Unique way to celebrate a birthday"
    r"^(?!(?:is|are|was|were|do|does|did|has|have|had|will|ready|thanks)\b)[\w-]+(?: [\w-]+){0,2} for [^.!]+\?$|"
    r"^(?:fun|unique|unusual|relaxing|ideal|easy|quick|cheap|creative|romantic) [\w-]+ (?:[\w-]+ )?(?:for|to|after|on)\b|"
    r"^(?:please )?(?:plan|pick|choose|find|design|make) (?:me |us )?an? ", re.I)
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
    how: str = "words"  # how the last limits were chosen, for the receipt: words or model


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
    words = [" ".join(_CUE_WORD.findall(part.casefold())) for part in re.split(r"[,;\n]", clean_text(text))]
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


def is_follow_up(message: str) -> bool:
    """"Anything quicker?" makes sense only with the message before it."""
    return (not topics_in(message) and len(message.split()) <= _FOLLOW_UP_WORDS
            and bool(_FOLLOW_UP.search(message)))


def _short(text: str, room: int = 60) -> str:
    return text if len(text) <= room else text[:room].rsplit(" ", 1)[0]


def judge_schema(limits: Sequence[str]) -> tuple[list[str], dict[str, Any]]:
    """One yes or no per limit, and the names they go by.

    Each answer sits beside the limit's own words. Asked for a list of numbers instead, Ministral lost track of which
    number was which and found the right limit half as often.
    """
    names: list[str] = []
    for text in limits:
        name = base = _short(text)
        extra = 2
        while name in names:
            name, extra = f"{base} ({extra})", extra + 1
        names.append(name)
    return names, {"type": "object", "properties": {name: {"type": "boolean"} for name in names}, "required": names}


def judge_prompt(message: str, limits: Sequence[str], before: str = "") -> str:
    listed = "\n".join(f"- {text}" for text in limits)
    earlier = f"Just before it, they wrote: {json.dumps(before, ensure_ascii=False)}\n" if before else ""
    return (
        f"Someone is about to answer this message: {json.dumps(message, ensure_ascii=False)}\n{earlier}"
        f"The person who wrote it has said:\n{listed}\n\n"
        "Which of these could make a likely answer to the message wrong for them? Think of the common answers people give, "
        "and what comes with them: a party has food and drink, a trip has transport. Say false for any that no likely answer "
        "would touch. If the message asks for no idea, plan or recommendation, every answer is false. For each, answer true "
        "if it could, and false if not. Return JSON."
    )


def _certainty(tokens: Sequence[Any], count: int) -> list[float] | None:
    """How likely "true" was at each answer, in order, or None when the answers cannot be told apart.

    Only words outside quotes are answers: "I can't stand true crime" is a limit's own name.
    """
    found: list[float] = []
    quoted = escaped = False
    for token in tokens:
        word = token.token.strip(" \t\r\n:,{}")
        if not quoted and word in ("true", "false"):
            chance = {"true": 0.0, "false": 0.0}
            for text, value in token.top or ((token.token, token.logprob),):
                other = text.strip(" \t\r\n:,{}")
                if other in chance:
                    chance[other] += math.exp(value)
            total = sum(chance.values())
            found.append(chance["true"] / total if total else float(word == "true"))
        for char in token.token:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = quoted
            elif char == '"':
                quoted = not quoted
    return found if len(found) == count else None


def read_verdicts(raw: str | None, names: Sequence[str], tokens: Sequence[Any] | None = None) -> list[bool | None]:
    """The answer for each limit, or None where there is none to trust.

    With ``tokens`` a yes counts only when the model was sure. A server that does not report them leaves the plain yes.
    """
    try:
        said = json.loads(raw or "")
    except ValueError:
        said = None
    if not isinstance(said, Mapping):
        return [None] * len(names)
    answers = [said[name] if isinstance(said.get(name), bool) else None for name in names]
    if tokens and None not in answers and (sure := _certainty(tokens, len(names))) is not None:
        return [chance >= SURE for chance in sure]
    return answers


def _cue_words(text: str) -> str:
    return f" {' '.join(_stem(w) for w in _CUE_WORD.findall(text.casefold()))} "


def cue_in(cues: Sequence[str], message: str) -> str:
    """The first of a fact's cues that the message says, or "". Whole words only; a plural counts as the same word."""
    said = _cue_words(message)
    return next((cue for cue in cues if cue.strip() and _cue_words(cue) in said), "")


def pick(
    facts: Sequence[tuple[str, str, FactTags | None]],
    message: str,
    state: SprinkleState,
    turn: int,
    judge: Callable[[list[str]], Sequence[bool | None]] | None = None,
) -> list[str]:
    """Choose the ids of the facts for this message, limits first. ``facts`` runs newest first.

    ``judge`` gets the texts of the limits to ask about and says yes, no or None (no answer) for each. It is called only
    when someone wants ideas and has limits, so ordinary chat never waits for it. Without an answer the
    word lists decide, and when no topic matches either, the limit goes in: silence is the costlier mistake.
    """
    topics = topics_in(message)
    if is_follow_up(message):
        topics = state.topics
    state.topics = topics
    ideas = wants_ideas(message)
    asked = not is_general(message) and (ideas or ("?" in message and not _ASKS_BACK.search(message)))
    verdicts: dict[str, bool | None] = {}
    state.how = "words"
    if asked and ideas:
        known = [(fact_id, text) for fact_id, text, tags in facts if tags is not None and tags.kind == "limit"]
        if known and judge is not None:
            known = known[:MAX_JUDGED]
            verdicts = dict(zip((fact_id for fact_id, _ in known), judge([text for _, text in known])))
            if any(said is not None for said in verdicts.values()):
                state.how = "model"
    limits, tastes = [], []
    for order, (fact_id, _text, tags) in enumerate(facts):
        if tags is None:
            continue
        cued = bool(cue_in(tags.cues, message))
        shared = len(topics & set(tags.topics)) if asked and tags.kind != "detail" else 0
        row = (not cued, -shared, order, fact_id)
        if tags.kind == "limit":
            said = verdicts.get(fact_id)
            by_words = bool(shared) or (asked and ideas and not topics)
            if cued or (by_words if said is None else said):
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
    if any(kind == "limit" for kind, _ in facts):
        # "It matters here" was believed even when it did not, so the note leaves the model a way to stay silent.
        return (f"(They told you earlier: {said} If something you suggest could clash with that, choose something else. "
                "If it has nothing to do with the question, don't bring it up.)")
    return f"(They told you earlier, and it matters here: {said} Let that shape the answer where it fits.)"
