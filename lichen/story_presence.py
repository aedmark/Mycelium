"""Reconcile explicit, local character actions omitted from a Free Adventure draft."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from .inventory import item_name_key
from .story_scenes import QUOTED_SPEECH


# Require an actor to engage the player. A noun appearing in a clue or in the
# scenery is insufficient evidence to create a person in the current scene.
ENGAGES = (
    r"(?:approaches you|"
    # Halting within reach is an arrival: the figure is in the player's space
    # even when the prose never uses a verb of motion toward them.
    r"(?:stops?|halts?|pauses?) (?:(?:a few|couple of|two) )?(?:feet|steps|paces) "
    r"(?:away )?from (?:you|your \w+)|"
    r"(?:strides?|walks?|steps?|comes?|hurries|crosses) "
    r"(?:(?:over|up) )?(?:to|toward|towards) (?:you|your \w+)|"
    r"(?:greets|addresses|beckons to|speaks to|calls out to|introduces \w+ to) you)"
)
LABEL = r"[\w’-]+(?: [\w’-]+){0,4}?"
QUALIFIER = r"(?: (?:in|with|wearing) [^,.!?;]{1,64})?"
SUBJECT = re.compile(rf"^(?:A|An|The) (?P<label>{LABEL}){QUALIFIER} {ENGAGES}\b", re.I)
PERSON_HEAD = (
    r"man|woman|figure|stranger|person|boy|girl|lad|youth|child|elder|"
    r"guard|soldier|watchman|officer|inspector|detective|captain|courier|messenger|runner|scout|"
    r"merchant|peddler|vendor|barkeep|bartender|innkeeper|keeper|host|owner|patron|guest|"
    r"waiter|barmaid|server|servant|sailor|dockworker|smith|mechanic|pilot|driver|rider|"
    r"clerk|scribe|scholar|doctor|healer|priest|mage|knight|lord|lady|noble|"
    r"thief|bandit|ruffian|thug|bouncer|hunter|traveler|wanderer|beggar|urchin|apprentice|warden|jailer"
)
ENTERS_SCENE = (
    r"(?:bursts?|storms?|rushes?|barrels?|charges?|stumbles?|dashes?|hurries|barges?|crashes?|"
    r"slips?|steps?|strides?|walks?|pushes?) "
    r"(?:(?:through|in through) the (?:door(?:way)?|entrance|curtain|archway) )?"
    r"(?:into|in through) the "
    r"(?:room|common area|common room|tavern|hall(?:way)?|chamber|booth|bar|shop|alley|"
    r"courtyard|clearing|cabin|office|kitchen|cellar|taproom|lobby|foyer|saloon|parlor|parlour|space|area)"
)
SCENE_ARRIVAL = re.compile(
    rf"^(?:A|An|The) (?P<label>(?:[\w’-]+ ){{0,3}}(?:{PERSON_HEAD})){QUALIFIER} {ENTERS_SCENE}\b",
    re.I,
)
APPOSITIVE = re.compile(rf", (?:a|an) (?P<label>{LABEL}){QUALIFIER}[.!?]$", re.I)
PRONOUN_ENGAGES = re.compile(rf"^(?:he|she|they) {ENGAGES}\b", re.I)

# A self-introduction can be bound without a model when the dialogue tag pins
# the speaker. An ambiguous tag is left for the continuity reader rather than
# guessed, so a name never lands on the wrong person.
SPEECH_VERB = (
    r"(?:say|says|said|repl(?:y|ies|ied)|answer(?:s|ed)?|whisper(?:s|ed)?|add(?:s|ed)?|"
    r"explain(?:s|ed)?|offer(?:s|ed)?|continu(?:e|es|ed)|ask(?:s|ed)?|mutter(?:s|ed)?|"
    r"announce(?:s|d)?|declare(?:s|d)?)"
)
REVEAL = re.compile(
    # Dialogue opens with a capital, so only the phrase is case-insensitive;
    # the captured name still has to be capitalised to count as a name.
    r"(?i:\b(?:(?:you can )?call me|my name(?:’s|'s| is)|I(?:’m|'m| am)))\s+"
    r"(?P<name>[A-Z][^\W\d_]*(?:[-’'][^\W\d_]+)*(?: [A-Z][^\W\d_]*){0,2})"
)
PLAYER_SPEECH = re.compile(
    r"\byou\s+(?:\w+\s+){0,2}(?:say|says|said|ask|asked|reply|replied|whisper|whispered|"
    r"answer|answered|call|called|tell|told)\b[^.!?]{0,24}[,;:]?\s*$",
    re.I,
)
PLAYER_SPEECH_AFTER = re.compile(
    r"^\s*[,;:]?\s*you\s+(?:say|says|said|ask|asked|reply|replied|whisper|whispered|"
    r"answer|answered)\b",
    re.I,
)
PRONOUN_TAG = rf"\b(?:he|she|they)\s+(?:\w+\s+){{0,2}}{SPEECH_VERB}\b"
VERB_FIRST_PRONOUN = rf"\b{SPEECH_VERB}\s+(?:he|she|they)\b"
TAG_TAIL = r"[^.!?]{0,24}[,;:]?\s*$"
TAG_HEAD = r"^\s*[,;:]?\s*"
SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
NON_EVENT = re.compile(r"\b(?:if|unless|perhaps|might|would|should|imagines?|recalls?|remembers?|describes?)\b", re.I)


DEPARTURE = re.compile(
    r"\b(?:(?:leaves?|left)(?=\s*(?:[,.!?]|$)|\s+(?:the (?:tavern|room|booth|building)|through|for good))"
    r"|departs?|slips? (?:out|away)|disappears?|walks? (?:out|away)|exits?|heads? out"
    r"|melts? into the crowd(?:ed tavern)?|(?:is |was )?(?:already |now )gone|"
    r"(?:darts?|runs?|slips?|rush(?:es)?) (?:past [^.,!?]{1,25} and )?(?:out|through the (?:door|exit)))\b",
    re.I,
)


def named_departure(name: str, narration: str) -> bool:
    subject = re.escape(item_name_key(name))
    actor = rf"\b{subject}\s+(?:(?:quietly|quickly|slowly|then)\s+)?"
    coordinated = rf"\b{subject}\s+[^.!?]{{0,65}},\s*(?:and |then )"
    if re.search(rf"(?:{actor}|{coordinated})" + DEPARTURE.pattern, narration, re.I):
        return True
    # A player can address one named character and narrate their exit in the next sentence.
    addressed = rf"\b(?:nod to|turn to|dismiss|thank|wave to) (?:the )?{subject}[.!?]\s+"
    return bool(re.search(addressed + r"(?:She|He|They)\s+" + DEPARTURE.pattern, narration, re.I))


def presence_events(narration: str, known: set[str]) -> Iterator[tuple[str, str]]:
    """Yield witnessed changes in order. Ignore dialogue and hypothetical actions."""
    previous = ""
    labels = set(known)
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", QUOTED_SPEECH.sub(" ", narration)):
        sentence = sentence.strip()
        if NON_EVENT.search(sentence):
            previous = ""
            continue
        match = SUBJECT.match(sentence) or SCENE_ARRIVAL.match(sentence)
        if not match and PRONOUN_ENGAGES.match(sentence):
            match = APPOSITIVE.search(previous)
        if match:
            label = match["label"]
            if len(label) <= 96 and not re.search(r"\b(?:that|who|when|will|could|never)\b", label, re.I):
                labels.add(item_name_key(label))
                yield label, "present"
        for key in sorted(labels):
            if re.search(rf"\b{re.escape(key)}\s+(?:returns|reappears|comes back|walks back)\b", sentence, re.I):
                yield key, "present"
            elif named_departure(key, sentence) or (
                previous and re.match(r"(?:She|He|They)\b", sentence, re.I)
                and not named_departure(key, previous)
                and named_departure(key, previous + " " + sentence)
            ):
                yield key, "away"
        previous = sentence


def _keys(person) -> set[str]:
    return {item_name_key(person.name)} | (
        {item_name_key(person.known_as)} if person.known_as else set()
    )


def _only_mention(sentence: str, people) -> object | None:
    """A sentence points at one person only, so a tag there has one antecedent."""
    found = [
        person for person in people
        if any(re.search(rf"(?<!\w){re.escape(key)}(?!\w)", sentence, re.I) for key in _keys(person))
    ]
    return found[0] if len(found) == 1 else None


def _last_mention(prose: str, people):
    """A bare quote belongs to the most recently named person on stage.

    Untagged dialogue has no grammatical anchor, so the last name mentioned is
    the strongest local hint the prose gives. Only the final sentence counts:
    an older scene cannot claim a line spoken now. The player is never a
    candidate because no entry describes them, and explicit player
    attributions are rejected before this runs.
    """
    sentence = _last_sentence(prose)
    speaker, end = None, -1
    for person in people:
        for key in _keys(person):
            for match in re.finditer(rf"(?<!\w){re.escape(key)}(?!\w)", sentence, re.I):
                if match.end() > end:
                    speaker, end = person, match.end()
    return speaker


def _pronoun_tagged(before: str, after: str) -> bool:
    """Report a pronoun tag so an unresolved one stays a decline, not a guess."""
    return any(
        re.search(tag + TAG_TAIL, before, re.I) or re.match(TAG_HEAD + tag, after, re.I)
        for tag in (PRONOUN_TAG, VERB_FIRST_PRONOUN)
    )


def _last_sentence(text: str) -> str:
    parts = [part.strip() for part in SENTENCE_BREAK.split(text) if part.strip()]
    return parts[-1] if parts else ""


def _tagged_speaker(prose: str, people, *, before: bool):
    """Match a character named next to a speech verb on either side of a quote."""
    for person in people:
        for key in _keys(person):
            name_first = rf"\b{re.escape(key)}\b\s+(?:\w+\s+){{0,2}}{SPEECH_VERB}\b"
            verb_first = rf"\b{SPEECH_VERB}\s+(?:the\s+)?{re.escape(key)}\b"
            if before:
                if re.search(name_first + TAG_TAIL, prose, re.I) or re.search(verb_first + TAG_TAIL, prose, re.I):
                    return person
            elif re.match(TAG_HEAD + name_first, prose, re.I) or re.match(TAG_HEAD + verb_first, prose, re.I):
                return person
    return None


def _pronoun_speaker(before: str, after: str, people):
    """Resolve he/she/they only when the neighbouring sentence names one person."""
    for tag in (PRONOUN_TAG, VERB_FIRST_PRONOUN):
        match = re.search(tag + TAG_TAIL, before, re.I)
        if match:
            return _only_mention(_last_sentence(before[:match.start()]), people)
        if re.match(TAG_HEAD + tag, after, re.I):
            return _only_mention(_last_sentence(before), people)
    return None


@dataclass(frozen=True)
class DeclinedReveal:
    """A self-introduction the prose did not pin to one speaker."""

    # "unattributed" means no local hint at all; "ambiguous" means the prose
    # named more than one candidate, so the reader has to choose.
    reason: Literal["unattributed", "ambiguous"]
    name: str
    quote: str


@dataclass(frozen=True)
class RevealReport:
    """What the deterministic pass bound, and what it handed to the reader."""

    bindings: list[tuple[UUID, str]] = field(default_factory=list)
    declines: list[DeclinedReveal] = field(default_factory=list)


def _excerpt(quote: str) -> str:
    """One log-sized line, so a decline can be read without the whole beat."""
    flat = " ".join(quote.split())
    return flat if len(flat) <= 120 else flat[:117] + "..."


def read_reveals(narration: str, entries: Iterable, scene: str) -> RevealReport:
    """Read self-introductions from quoted speech, binding only pinned speakers."""
    people = [
        entry for entry in entries
        if entry.kind == "character" and entry.status == "present"
        and (not entry.at_scene or item_name_key(entry.at_scene) == item_name_key(scene))
    ]
    report = RevealReport()
    for quote in QUOTED_SPEECH.finditer(narration):
        match = REVEAL.search(quote[0])
        name = match["name"] if match else None
        if not name or len(name) > 96:
            continue
        before = QUOTED_SPEECH.sub(" ", narration[:quote.start()])
        after = QUOTED_SPEECH.sub(" ", narration[quote.end():])
        # The player naming themselves is not an NPC introduction, so it is
        # neither a binding nor a decline the reader has to resolve.
        if PLAYER_SPEECH.search(before[-80:]) or PLAYER_SPEECH_AFTER.match(after):
            continue
        tagged = _pronoun_tagged(before, after)
        speaker = (
            _tagged_speaker(before, people, before=True)
            or _tagged_speaker(after, people, before=False)
            or _pronoun_speaker(before, after, people)
        )
        if speaker is None and not tagged:
            # A pronoun tag that did not resolve is the prose stating the
            # speaker ambiguously; do not let an untagged fallback override it.
            speaker = _last_mention(before, people)
        if speaker is not None:
            report.bindings.append((speaker.entry_id, name))
        else:
            report.declines.append(DeclinedReveal(
                reason="ambiguous" if tagged else "unattributed",
                name=name,
                quote=_excerpt(quote[0]),
            ))
    return report
