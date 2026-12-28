"""Motif ledger (P11-03): notice the images Muscaria is wearing out, and ask the next draft to leave them alone.

VSL calls it motif fatigue: a trope loses value each time it returns. The P11-03 pilot found two kinds, and neither
comes from the chat's own history (unrelated chats share as many words as one chat does), so both belong to the model:

- **Habits:** the same words on every subject. gemma4:12b wrote "rhythmic" in 28 of 36 replies to 12 unrelated asks.
  ``HABITS`` lists the ones the pilot found, and any image in two or more of this chat's recent replies joins them, so
  a model nobody measured is covered once it starts repeating itself.
- **Clichés of the subject:** brass for clocks, star anise for night markets. No fixed list can hold these, so
  ``foresee`` asks the model to name them before it writes.

The ledger lives in memory and is recomputed from the chat each turn: nothing new is stored. It stands down when a
message builds on earlier work, because there a returning image is continuity and not fatigue.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable, Sequence

from mycelium.generation import call_model
from mycelium.theatre import content_words

MODES = ("off", "habits", "foresee")
MAX_WORN = 24
FORESEEN = 10
FORESEE_TEMPERATURE = 0.3

# From the design pilot (tools/p11d_design_runs.jsonl.gz): words in five or more of the 12 unrelated subjects on one
# model and in at most 3% of ordinary chat replies, kept by hand where they are an image or a mood. Plain nouns a
# subject may simply need ("light", "water", "hands") are left out: the ledger should tire of a trope, not of a lamp.
HABITS = (
    "rhythmic", "heavy", "thick", "pulse", "heartbeat", "frantic", "ghosts", "haunting", "jagged", "metallic",
    "amber", "silence", "breath", "weathered",
)

# Words in 2% or more of Core Chat's ordinary study replies (P10-01, P10-08): vocabulary, not imagery.
_ORDINARY = frozenset(
    """
    abatement across act actual actually add addressing admitting against aggressive ago alligator alligators
    almost already always american anchor another answer anymore anything apart apologies apologize apology
    appended application applies approach approaches areas around array ask asking available avoid awake away back
    bad based because become becomes behavior behind below best better between big bigger biology bit blame board
    bootstrapped borrow both box break broad bucket build building bylaw bylaws cabbage cache call carry case
    caused celsius chaining change changed changes check checker checks choice city clearly closed closes
    clustering coastal code cold collection collision collisions color come comes comfort coming common community
    complaint congratulations connection consider contact control conversation core cost critical crocodile
    crocodiles curious current curve daily darker data date day dealing debug decide decision deeper default
    degrades degrees depending depends desire determine difference differences different difficult direct directly
    disagreement discomfort dishwasher document done double draft driving drops during dynamic each easier
    ecosystem effort egg eggs ego either else email embedded empty end energy enforcement enough entries entry
    environments especially estuaries etc every everything evidence exactly exists expect explain fact factor
    factory familiar familiarity fast faster fault fear feel feeling feels few fight figure file find finding
    finds fine first fix form formal found four fourth frame freshwater fried friend frustrating fry full fully
    function funding future garbage garlic general generally generation genuinely gets getting give giving glands
    goal goes going gone good gracefully ground grow growing growth habitable habitat half hand handle handles
    handwriting happen happens hard harder harm hash hashing heat heating heavy hello help helps hesitate hey high
    hit hold holds home honest hot house housing huge hurt identify identity index infrastructure instead
    interested involves issue items itself jaw job jump keep keeping keeps kernel key keys kind know lakes
    landlord landlords language lately later lazy lead learning lease leave leaving left legal less let letter
    level life lighter likely linear linked linux list lists little live lived living load local location log
    logic logistics long longer look looking looks lookup losing loss lot love lower ltb machine made main
    maintain maintenance make makes making manage mangroves many map margins market marshes matter matters maybe
    mean means memory method methods might milestone mind minimum minutes moment money months mostly mouth move
    moving multiple municipal must naming narrower necessarily need needs never new next nobody non nostalgia
    notes nothing notice noticed occurs offer often old olive once ones ontario onto open option options order
    organize organizing output outside ownership pace pan paper part past people pepper performance period person
    personal photo physical pick picking piece pieces place places plan planning plates point pointed pointer
    position practical prefer pressure pride primary probably probe probing problem process production programming
    project proper protect pull pulling purpose push put python quadratic question questions quick raise rather
    reaction reading real reality realized reason reasonable record reduction regarding relationship rent repair
    request require requires residential responsibility result rice right risk rivers round run running runway
    rust safety sailed salt saltwater sauce saut say saying scattered scramble season second see seed seeing send
    sense separate sequence set shape shaped shared shift ship showing side significant simple since sincere
    single sit sitting situation size slot slots small snout snouts social softens solid someone something
    sometimes somewhere sorry sounds soy space spec specific specifically spot standard standards start starting
    starts state stating stay staying stays step stir stop store stored story strategies strategy stretch
    structure struggle stuff sure swamps system systems table take takes taking tan tangled task teeth tell
    temperature tenancies tenant tend tender tension text themselves thermometer thing things think thinking
    though thoughts tied time times today together tolerate tool tools tooth toss tough toward town trail tree try
    trying turns two typically underlying understand understanding unexpected unit untangle until upper use used
    useful uses using usually value version visible vulnerability wait walk want wanting washing water way ways
    web webassembly weigh weighing weight well whatever whether whole wide within without words work worked
    working works world worth writing written wrong year years yet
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


_PLAIN = frozenset(_stem(w) for w in _ORDINARY | _NARRATION)


def image_words(text: str) -> set[str]:
    """Stems of the words that can carry an image: content words that are neither ordinary chat nor narration."""
    return {s for s in map(_stem, content_words(text)) if len(s) > 2 and s not in _PLAIN}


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


def worn_images(message: str, history: Sequence[tuple[str, str]], foreseen: Iterable[str] = ()) -> list[str]:
    """Images the next reply should leave alone, foreseen first, never one the person has asked for."""
    if builds_on_earlier(message, history):
        return []
    counts = Counter(s for _, reply in history for s in image_words(reply))
    repeated = [w for w, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if n >= 2]
    seen = {_stem(w) for w in content_words(message)}
    worn: list[str] = []
    for word in (*foreseen, *repeated, *HABITS):
        # A foreseen phrase ("salt spray") is the person's own image if any word of it is.
        stems = {_stem(w) for w in word.split()}
        if not stems & seen:
            seen |= stems
            worn.append(word)
    return worn[:MAX_WORN]


def foresee(llm: Any, message: str, *, ledger: Any = None, traces: Any = None) -> list[str]:
    """Ask the model which images it would reach for first. An outage returns none: the reply matters more."""
    prompt = (
        f"A writer is given this request:\n{message}\n\n"
        f"Most writers reach for the same stock images. List the {FORESEEN} most predictable ones for this request, "
        "each a single concrete word. Reply with the words only, separated by commas."
    )
    try:
        text = call_model(
            llm, prompt, role="foresee", temperature=FORESEE_TEMPERATURE, base_temperature=FORESEE_TEMPERATURE,
            max_tokens=80, ledger=ledger, traces=traces,
        ).text
    except (OSError, ValueError, AttributeError):
        return []
    words = (re.sub(r"[^a-z' -]", "", part.lower()).strip(" -'") for part in re.split(r"[,\n]", text or ""))
    # A phrase or a sentence is not an image word; keeping it would paste the model's chatter into the next prompt.
    return [w for w in dict.fromkeys(words) if len(w) > 2 and len(w.split()) <= 2][:FORESEEN]


def guidance(worn: Sequence[str]) -> str:
    if not worn:
        return ""
    return (
        f"Worn-out images, used too often already: {', '.join(worn)}. Write without them, and without a near-synonym "
        "standing in for one. Choose details that belong to this subject and no other. Do not mention this note."
    )
