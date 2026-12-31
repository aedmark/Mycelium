"""Motif ledger (P11-03): notice the images Muscaria is wearing out, and ask the next draft to leave them alone.

VSL calls it motif fatigue: a trope loses value each time it returns. The P11-03 pilot found two kinds, and neither
comes from the chat's own history (unrelated chats share as many words as one chat does), so both belong to the model:

- **Habits:** the same words on every subject. gemma4:12b wrote "rhythmic" in 28 of 36 replies to 12 unrelated asks.
  ``HABITS`` lists the ones the pilot found, and any image in two or more of this chat's recent replies joins them, so
  a model nobody measured is covered once it starts repeating itself.
- **Clichés of the subject:** brass for clocks, star anise for night markets. No fixed list can hold these, so the model
  is asked to forecast them before it writes.

The forecast is Gordon's juggle. There are four ways of asking (foresee, survey, foreshadow, divine), because each sees
clichés the others miss. Two are used a turn, for a wide net at the price of two short calls. The same pair never runs
twice in succession, so the net keeps changing shape and the writing cannot settle into a new rut around it.

The ledger lives in memory and is recomputed from the chat each turn: nothing new is stored. It stands down when a
message builds on earlier work, because there a returning image is continuity and not fatigue.
"""

from __future__ import annotations

import random
import re
from collections import Counter
from itertools import combinations, zip_longest
from typing import Any, Iterable, Sequence

from mycelium.generation import call_model
from mycelium.theatre import content_words

MODES = ("off", "juggle")
FORESEEN = 10
# All of them, in practice: about 36 were worn at a time in the first P11-05 run, and a cap of 10 let glaciers through.
MAX_WELLS = 40
# Room for two full forecasts, the wells and every habit, so a long forecast never pushes "rhythmic" back into the writing.
MAX_WORN = 74
FORECAST_TEMPERATURE = 0.3
FORECASTS = {
    "foresee": f"Most writers reach for the same stock images. List the {FORESEEN} most predictable ones for this request, ",
    "survey": f"We asked 100 writers to answer this request. List the {FORESEEN} images that came up most often, ",
    "foreshadow": (
        f"The request already foreshadows what will be written. List the {FORESEEN} images it foreshadows most plainly, "
    ),
    "divine": f"You are an oracle. Before a word is written, divine the {FORESEEN} images that will appear in the piece, ",
}
PAIRS = tuple(combinations(FORECASTS, 2))

# From the P11-03 design pilot (72 replies, in git at d2809cf): words in five or more of the 12 unrelated subjects on one
# model and in at most 3% of ordinary chat replies, kept by hand where they are an image or a mood. Plain nouns a
# subject may simply need ("light", "water", "hands") are left out: the ledger should tire of a trope, not of a lamp.
HABITS = (
    "rhythmic", "heavy", "thick", "pulse", "heartbeat", "frantic", "ghosts", "haunting", "jagged", "metallic",
    "amber", "silence", "breath", "weathered",
)

# Words in 2% or more of Core Chat's ordinary study replies (P10-01, P10-08): vocabulary, not imagery.
_ORDINARY = frozenset(
    """
    abatement across act actual actually add addressing admitting against aggressive ago almost already always
    american another answer anymore anything apart apologies apologize apology appended application applies
    approach approaches areas around array ask asking available avoid awake away back bad based because become
    becomes behavior behind below best better between big bigger biology bit blame board bootstrapped borrow
    both box break broad bucket build building bylaw bylaws cache call carry case caused celsius chaining change
    changed changes check checker checks choice city clearly closed closes clustering code cold collection
    collision collisions color come comes comfort coming common community complaint congratulations connection
    consider contact control conversation core cost critical curious current curve daily darker data date day
    dealing debug decide decision deeper default degrades degrees depending depends desire determine difference
    differences different difficult direct directly disagreement discomfort dishwasher document done double
    draft driving drops during dynamic each easier ecosystem effort ego either else email embedded empty end
    energy enforcement enough entries entry environments especially etc every everything evidence exactly exists
    expect explain fact factor familiar familiarity fast faster fault fear feel feeling feels few fight figure
    file find finding finds fine first fix form formal found four fourth frame fried friend frustrating fry full
    fully function funding future general generally generation genuinely gets getting give giving goal goes
    going gone good gracefully ground grow growing growth habitable habitat half hand handle handles handwriting
    happen happens hard harder harm hash hashing heat heating hello help helps hesitate hey high hit hold holds
    home honest hot house housing huge hurt identify identity index infrastructure instead interested involves
    issue items itself jaw job jump keep keeping keeps kernel key keys kind know landlord landlords language
    lately later lazy lead learning lease leave leaving left legal less let letter level life lighter likely
    linear linked linux list lists little live lived living load local location log logic logistics long longer
    look looking looks lookup losing loss lot love lower ltb made main maintain maintenance make makes making
    manage many map margins market matter matters maybe mean means memory method methods might milestone mind
    minimum minutes moment money months mostly mouth move moving multiple municipal must naming narrower
    necessarily need needs never new next nobody non nostalgia notes nothing notice noticed occurs offer often
    old once ones ontario onto open option options order organize organizing output outside ownership pace pan
    paper part past people performance period person personal photo physical pick picking piece pieces place
    places plan planning plates point pointed pointer position practical prefer pressure pride primary probably
    probe probing problem process production programming project proper protect pull pulling purpose push put
    python quadratic question questions quick raise rather reaction reading real reality realized reason
    reasonable record reduction regarding relationship rent repair request require requires residential
    responsibility result right risk round run running runway safety sailed saut say saying scattered scramble
    season second see seeing send sense separate sequence set shape shaped shared shift ship showing side
    significant simple since sincere single sit sitting situation size slot slots small social softens solid
    someone something sometimes somewhere sorry sounds soy space spec specific specifically spot standard
    standards start starting starts state stating stay staying stays step stir stop store stored story
    strategies strategy stretch structure struggle stuff sure system systems table take takes taking tan tangled
    task tell temperature tenancies tenant tend tender tension text themselves thing things think thinking
    though thoughts tied time times today together tolerate tool tools toss tough toward try trying turns two
    typically underlying understand understanding unexpected unit untangle until upper use used useful uses
    using usually value version visible vulnerability wait walk want wanting washing way ways web webassembly
    weigh weighing weight well whatever whether whole wide within without words work worked working works world
    worth writing written wrong year years yet
    """.split()
)
# Narration's own machinery, which every story repeats without anyone tiring of it.
_NARRATION = frozenset(
    """above beneath beyond below across behind beside inside carries carried carrying came come held holding holds
    moved moving moves sat sit sits sitting stood stands standing turned turning turns watched watching waited waiting
    whose whoever seems seemed felt feels threw thrown man woman men women boy girl room wall walls window windows
    slowly faint single first last two three somewhere someone smell smells smelled sound sounds""".split()
)

# "Continue", "that paragraph", "make it darker": the message works on something already written.
_BUILDS_ON = re.compile(
    r"\b(?:continu\w*|keep going|go on|carry on|next (?:part|chapter|scene|paragraph|verse|stanza)|"
    r"re-?(?:write|word|work|draft|vise|phrase)\w*|edit|polish|expand|extend|shorten|tighten|trim|"
    r"(?:same|previous|earlier|last|first|second|third|that|this|your) (?:one|piece|paragraph|story|scene|draft|version|"
    r"idea|poem|line|sentence|ending|opening|character)|"
    r"(?:make|give|turn|change|take) (?:it|that|this|them|him|her)|another (?:version|take|draft))\b",
    re.I,
)
# "the heron", "those reeds", or a capitalised name that does not open a sentence.
_POINTS_AT = re.compile(r"\b(?:[Tt]he|[Tt]hose|[Tt]hese)\s+(\w+)|(?<=[a-z,;] )([A-Z][a-z]+)")


def _stem(word: str) -> str:
    """Fold a plural onto its singular, so "ghost" and "ghosts" wear out together."""
    word = word.removesuffix("'s")
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def as_word(stem: str) -> str:
    """A stem as a word to read. Folding "echoes" or "cities" leaves "echoe" and "citie", so those go back to the plural."""
    return stem + "s" if stem.endswith(("oe", "ie", "she", "che", "xe", "sse")) else stem


_PLAIN = frozenset(_stem(w) for w in _ORDINARY | _NARRATION)
_HABIT_STEMS = frozenset(_stem(w) for w in HABITS)


def image_words(text: str) -> set[str]:
    """Stems of the words that can carry an image: content words that are neither ordinary chat nor narration."""
    return {s for s in map(_stem, content_words(text)) if len(s) > 2 and s not in _PLAIN}


# Scenery, bodies and filler that every writer needs. Repeating them is not a rut, and barring "water" would wreck a pond.
_SCENERY = frozenset(_stem(w) for w in """
    air along anyone arrive cannot ceiling cut dark decade deep dry earth edge ever eye face finger floor gray great grey
    hang herself himself kept light line low morning movement name near pale particular present pressed read remain
    remember skin sky slow slowly stopped sun surface thin thousand twice water wet white wind
    """.split())


class GravityWells:
    """The images one model keeps falling back into for one person, remembered across chats (P11-05).

    A forecast names a model's first choice, so it cannot see the second: bar the river and gemma pours out glaciers,
    chat after chat, each too new to know about the last. This memory starts empty and holds no list of clichés. It
    learns from the replies this person was actually given, a separate memory for each model, because wells differ:
    in the P11-03 replies gemma4 used four times as many of its own favourites as qwen4 did.

    - Each reply adds pull to its images, and every pull fades by ``DECAY`` a reply, so an old rut heals by itself.
    - A word is worn from ``WORN_AT`` until it falls below ``HEALED_AT``. The gap matters: with a single line, a word
      that was successfully avoided would dip under it and be back within a few replies.
    - A word the person types is theirs. A novel set in a lighthouse must not have its lighthouse taken away, so it is
      dropped from every model's memory and left alone for ``YOURS_FOR`` replies.
    - An image the person asked to avoid (P13-05) is a choice, not a rut: it holds for every model and never heals. Only
      the person takes it back.

    Only single words and numbers are kept, never a message or a reply.
    """

    DECAY = 0.96  # half gone after 17 replies
    WORN_AT = 2.5  # three replies close together
    HEALED_AT = 1.0
    FORGET_AT = 0.5
    YOURS_FOR = 200

    def __init__(self, saved: Any = None):
        self.pull: dict[str, dict[str, float]] = {}
        self.worn: dict[str, set[str]] = {}
        self.yours: dict[str, int] = {}
        self.avoid: list[str] = []
        if not isinstance(saved, dict) or saved.get("version") != 1:
            return
        try:
            self.pull = {str(m): {str(w): float(p) for w, p in words.items()} for m, words in saved["pull"].items()}
            self.worn = {str(m): {str(w) for w in words} for m, words in saved["worn"].items()}
            self.yours = {str(w): int(n) for w, n in saved["yours"].items()}
            # Memories saved before P13-05 have none.
            self.avoid = [str(w) for w in saved.get("avoid", ())]
        except (KeyError, TypeError, ValueError, AttributeError):
            # A damaged memory is only a lost convenience; it must never stop the app from opening.
            self.pull, self.worn, self.yours, self.avoid = {}, {}, {}, []

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "pull": {m: {w: round(p, 3) for w, p in words.items()} for m, words in self.pull.items()},
            "worn": {m: sorted(words) for m, words in self.worn.items()},
            "yours": self.yours,
            "avoid": self.avoid,
        }

    def learn(self, model: str, message: str, reply: str, *, continues: bool = False) -> None:
        """Take in one delivered reply. In a continuing piece a returning image is continuity, so it adds no pull."""
        self.yours = {w: n - 1 for w, n in self.yours.items() if n > 1}
        for word in {_stem(w) for w in content_words(message)}:
            self.yours[word] = self.YOURS_FOR
            for words in self.pull.values():
                words.pop(word, None)
            for worn in self.worn.values():
                worn.discard(word)
        if continues:
            return
        pull = {w: p * self.DECAY for w, p in self.pull.get(model, {}).items()}
        for word in image_words(reply) - _SCENERY - _HABIT_STEMS - set(self.yours):
            if "'" not in word:
                pull[word] = pull.get(word, 0.0) + 1.0
        self.pull[model] = {w: p for w, p in pull.items() if p >= self.FORGET_AT}
        before = self.worn.get(model, set())
        self.worn[model] = {
            w for w, p in self.pull[model].items() if p >= self.WORN_AT or (w in before and p >= self.HEALED_AT)
        }

    def choose(self, word: str, avoid: bool) -> None:
        """Keep, or take back, the person's wish to avoid an image. It answers any use of the word before now."""
        self.avoid = [w for w in self.avoid if w != word]
        if avoid:
            self.avoid.append(word)
            self.yours.pop(word, None)

    def asked_for(self, messages: Iterable[str]) -> set[str]:
        """Images these messages use that are still the person's own: none they have since asked to avoid."""
        return {_stem(w) for message in messages for w in content_words(message)} & set(self.yours)

    def wells(self, model: str) -> list[str]:
        """This model's deepest wells, deepest first."""
        pull = self.pull.get(model, {})
        return sorted(self.worn.get(model, ()), key=lambda w: (-pull.get(w, 0.0), w))[:MAX_WELLS]


def builds_on_earlier(message: str, history: Sequence[tuple[str, str]]) -> bool:
    """The message continues, edits or refers back to earlier work in this chat."""
    if not history:
        return False
    if _BUILDS_ON.search(message):
        return True
    # "The heron" or "Mara", when this chat has already had one, points at that piece. A bare shared word does not:
    # in the pilot, "a ghost story" followed an unrelated reply with a ghost in it, and standing down there was wrong.
    earlier = set().union(*(image_words(text) for exchange in history for text in exchange))
    pointed_at = {_stem(w.casefold()) for pair in _POINTS_AT.findall(message) for w in pair if w}
    return bool(pointed_at & earlier)


def worn_images(
    message: str, history: Sequence[tuple[str, str]], foreseen: Iterable[str] = (), wells: Iterable[str] = (),
    *, avoid: Iterable[str] = (), fine: Iterable[str] = (),
) -> list[str]:
    """Images the next reply should leave alone, never one the person has asked for or called ``fine`` in this piece.

    First the ones they asked to ``avoid``, then the foreseen. Only the first kind holds in a rewrite: there a returning
    image is continuity, unless the person has said they are tired of it.
    """
    seen = {_stem(w) for w in content_words(message)} | set(fine)
    chosen = [w for w in avoid if w not in seen]
    if builds_on_earlier(message, history):
        return chosen
    seen |= set(chosen)
    counts = Counter(s for _, reply in history for s in image_words(reply))
    repeated = [w for w, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if n >= 2]
    worn: list[str] = []
    for word in (*foreseen, *repeated, *wells, *HABITS):
        # A foreseen phrase ("salt spray") is the person's own image if any word of it is.
        stems = {_stem(w) for w in word.split()}
        if not stems & seen:
            seen |= stems
            worn.append(word)
    return chosen + worn[:MAX_WORN]


def marked(message: str, reply: str, listed: Iterable[str]) -> dict[str, str]:
    """The words of a reply to underline (P13-05), each with the listed image it is a form of.

    A word the message used is never marked in the answer to it.
    """
    listed = set(listed) - {_stem(w) for w in content_words(message)}
    return {w: _stem(w) for w in content_words(reply) if _stem(w) in listed}


def next_pair(rng: random.Random, last: tuple[str, str] | None) -> tuple[str, str]:
    """Two of the four forecasts, never the pair the last turn used."""
    return rng.choice([pair for pair in PAIRS if pair != last])


def forecast(llm: Any, message: str, way: str, *, ledger: Any = None, traces: Any = None) -> list[str]:
    """Ask the model, one of four ways, which images it would reach for first.

    An outage returns none: the reply matters more than the forecast.
    """
    prompt = (
        f"A writer is given this request:\n{message}\n\n{FORECASTS[way]}"
        "each a single concrete word. Reply with the words only, separated by commas."
    )
    try:
        text = call_model(
            llm, prompt, role=way, temperature=FORECAST_TEMPERATURE, base_temperature=FORECAST_TEMPERATURE,
            max_tokens=80, ledger=ledger, traces=traces,
        ).text
    except (OSError, ValueError, AttributeError):
        return []
    words = (re.sub(r"[^a-z' -]", "", part.lower()).strip(" -'") for part in re.split(r"[,\n]", text or ""))
    # A phrase or a sentence is not an image word; keeping it would paste the model's chatter into the next prompt.
    return [w for w in dict.fromkeys(words) if len(w) > 2 and len(w.split()) <= 2][:FORESEEN]


def merge(first: Sequence[str], second: Sequence[str]) -> list[str]:
    """Both forecasts, taken in turn: if the cap bites, it trims the weakest guesses of each, not one whole forecast."""
    return list(dict.fromkeys(w for pair in zip_longest(first, second) for w in pair if w))


def guidance(worn: Sequence[str]) -> str:
    if not worn:
        return ""
    return (
        f"Worn-out images, used too often already: {', '.join(map(as_word, worn))}. Write without them, and without a near-synonym "
        "standing in for one. Choose details that belong to this subject and no other. Do not mention this note."
    )
