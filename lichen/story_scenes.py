"""Free Adventure scene identity, transitions, and narration checks."""

import json
import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Literal
from uuid import UUID, uuid4

from pydantic import Field

from mycelium.adventure_snapshot import Label
from .inventory import item_name_key
from .story_objects import entity_references
from .turn import Description, TurnRecord, ollama_schema

if TYPE_CHECKING:
    from .story import Story


class SceneRecord(TurnRecord):
    scene_id: UUID = Field(default_factory=uuid4)
    name: Label


class SceneProposal(TurnRecord):
    origin: Label
    destination: Label | None
    places: list[Label] = Field(default_factory=list, max_length=8)
    companions: list[Label] = Field(default_factory=list, max_length=8)


class SceneAudit(TurnRecord):
    outcome: Literal["stay", "move", "conflict"]
    destination: Label | None
    witness: int = Field(ge=0)
    companions: list[Label] = Field(max_length=8)


SCENE_AUDIT_SCHEMA = ollama_schema(SceneAudit.model_json_schema())


class SceneEvent(TurnRecord):
    turn: int = Field(ge=1)
    origin: UUID
    destination: UUID
    arrival: Description
    companions: list[UUID] = Field(default_factory=list)


SCENE_REF = re.compile(r"s\d+")
TRAVEL_TARGET = re.compile(
    r"(?:^|[.;!]\s*|\b(?:and(?: then)?|then)\s+)(?:i\s+)?"
    r"(?:(?:go|head|walk|travel|run|hurry|get|return|make my way)\s+(?:to|into|towards?)"
    r"|(?:set out|leave)\s+for|arrive\s+(?:back\s+)?at|(?:enter|reach))\s+([^,.!?;]+)", re.I,
)
ARRIVAL = (
    r"(?:you (?:\w+ly )?(?:arrive (?:back )?(?:at|in)|return to|reach|enter|step (?:inside|into|onto)|"
    r"stand (?:at|in|outside)|land (?:at|in|on)|find yourself (?:at|in|outside)|wake(?: up)? (?:in|at)|"
    r"are (?:now )?(?:at|in|outside)|pull up at|make it to|(?:come|walk) back to|"
    r"make your way(?: back)?(?: (?:along|through|across|down) [^.!?,]{1,65})? to)"
    r"|(?:brings|leads) you (?:to|into))"
)
BLOCKED = re.compile(
    r"\b(?:(?:can't|cannot|couldn't|never) (?:reach|get to|enter|arrive)|"
    r"prevents? you from (?:reaching|entering)|blocks? (?:the road|the way|your path)|"
    r"(?:you )?(?:could|might|plan to|try to|attempt to|want to) (?:enter|step|go|reach|make))\b", re.I,
)
DISTANT = re.compile(
    r"\b(?:in the distance|still ahead|across the (?:river|valley|street)|"
    r"on the horizon|from here|far below|in your memory|you remember|you recall|you imagine)\b", re.I,
)
PLACENAME = re.compile(r"\b(?:at|in|to|toward|from) +(?:the )?([A-Z][\w'-]*(?: +[A-Z][\w'-]*){1,4})\b")
NAMED_ARRIVAL = re.compile(rf"\b(?i:{ARRIVAL} (?:the )?)([A-Z][\w'-]*(?: +[A-Z][\w'-]*){{0,4}})\b")
# An apostrophe inside a word (doesn't, I've) is not the end of the utterance.
QUOTED_SPEECH = re.compile(
    r'“[^”]*”'
    r'|‘(?:[^’]|(?<=\w)’(?=\w))*’(?=\s|[,.!?]|$)'
    r'|"[^"]*"'
    r"|(?<!\w)'(?:[^'\n]|(?<=\w)'(?=\w))*'(?=\s|[,.!?]|$)"
)
SCENE_HEADING = re.compile(r"^(?:#{1,6}\s+([^\n]+)|\*\*([^\n]+?)\*\*)[ \t]*\r?\n+")
BEAT_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")
THRESHOLD = r"(?:doors?|doorways?|gates?|entrances?|thresholds?|archways?|hatches|hatch|exits?|airlocks?)"
THRESHOLD_VIEW = re.compile(
    rf"\b(?:you (?:\w+ly )?(?:reach|approach|open|(?:push|pull) open|stop at|stand (?:at|before)|knock (?:on|at)|"
    rf"(?:look|peer|peek|glance) (?:out of|through|past))\b[^.!?,]{{0,70}}\b{THRESHOLD}\b"
    r"|you (?:\w+ly )?(?:look|peer|peek|glance) out\b"
    r"|you (?:still )?(?:stay|remain) (?:inside|outside|on this side)\b"
    r"|(?:opens?|push(?:es)? (?:it\s+)?open|swings? open)[^.!?]{0,70}\breveal(?:s|ing)\b)", re.I,
)
UNCOMPLETED = re.compile(
    r"\b(?:you (?:nearly|almost|barely begin to|fail to|don't|do not|start to|are about to)|"
    r"(?:if|before) you|as if you)\b", re.I,
)
PASSAGE = r"(?:out(?:side)?|inside|into|onto|through|across|beyond|past|down(?:ward)?|up(?:ward)?)"
# Someone else can move the player, and in a lively scene rarely by leading them.
MOVES_YOU = (r"(?:leads|carries|drags|ushers|guides|pulls|takes|pushes|jerks|yanks|hauls|shoves|tugs|hustles|"
             r"sweeps|marches|herds|bundles) you (?:back )?")
PLAYER_SUBJECT = (r"\byou (?:(?:both|all|then) )?(?:\w+ly )?"
                  r"(?:(?:reach|approach|open|(?:push|pull|slide|swing) open) [^.!?,]{1,80}?(?: and | then |, then ))?")
PLAYER_PASSAGE = re.compile(
    rf"(?:{PLAYER_SUBJECT}(?:(?:step|walk|pass|move|go|slip|run|dash|dart|rush|"
    rf"stumble|tumble|fall|squeeze|duck|climb|crawl|scramble|descend|ascend|push) (?:your way )?(?:back )?{PASSAGE}"
    rf"|follow(?: (?!\b(?:with|to|toward|until|hoping|as|while|when|but|and|before|after)\b)[\w’'-]+){{0,6}} {PASSAGE}"
    r"|arrive|enter|cross|emerge|exit|disembark|find yourself|(?:are|stand) now (?:in|on|outside|inside))"
    rf"|\b(?:{MOVES_YOU}|(?:sets|drops) you (?:back )?){PASSAGE}"
    rf"|\byou (?:\w+ly )?(?:pull|haul|drag|heave|hoist) yourself (?:back )?{PASSAGE}"
    r"|\byou (?:\w+ly )?clear the (?:\w+ )?(?:hatch|hatchway|doorway|threshold|gate|opening)"
    r"|\byou (?:\w+ly )?(?:descend|ascend|climb) [^.!?,]{1,40}? (?:into|onto|to) "
    r"|\b(?:door|gate|hatch)\b[^.!?,]{0,30}\b(?:shut|shuts|closed|closes) behind you"
    r"|\b(?:seal|shut|lock)(?:s|ing)? you (?:in|inside|out|outside)"
    r"|\b(?:outside|inside|across the threshold),\s+you)\b", re.I,
)
FOLLOW_BEHIND = re.compile(r"\byou (?:\w+ly )?follow (?:close(?:ly)? behind|suit)\b", re.I)
NPC_PASSAGE = re.compile(
    r"\b(?:steps|walks|slips|darts|departs|exits|goes|heads|ducks) (?:out|outside|through|into|inside)\b", re.I,
)
BOUNDARY_RISK = re.compile(
    r"\b(?:you\s+(?:(?:both|all|then|\w+ly)\s+)?(?:arrive|depart|leave|follow|cross|emerge|find yourself|"
    r"exit|disembark|slip out|step (?:outside|out(?! of the way))|walk out|head out|"
    r"(?:are|stand) now (?:at|in|on|outside|inside)|"
    r"(?:step|walk|pass|slip|move|push|tumble|fall|spill|climb|scramble)\b[^.!?]{0,40}\b(?:through|inside|outside|into|onto))"
    rf"|{MOVES_YOU}(?:out|through|into|away)"
    r"|(?:outside|inside|across the threshold),?\s+you)\b",
    re.I,
)


# Any sign that the player went somewhere, wide on purpose: a proposed move is only set aside without one.
MAY_HAVE_MOVED = re.compile(
    r"\byou\b[^.!?]{0,60}\b(?:through|out|outside|into|inside|onto|across|beyond|past|down|up|away)\b"
    r"|\bbehind you\b[^.!?]{0,60}\b(?:door|gate|hatch|trapdoor)\b", re.I,
)


def scene_references(scenes: Iterable[SceneRecord]) -> dict[str, SceneRecord]:
    return {f"s{index}": scene for index, scene in enumerate(scenes, 1)}


def named_place(text: str) -> str:
    return item_name_key(text)


def requested_destination(action: str) -> str | None:
    match = TRAVEL_TARGET.search(action)
    if not match:
        return None
    return re.split(r"\b(?:and|then|where|to find|with)\b", match[1], maxsplit=1, flags=re.I)[0].strip()


def places_in_notes(notes: Iterable[str]) -> set[str]:
    return {match[1] for note in notes for match in PLACENAME.finditer(note)}


def lands_at(sentence: str, place: str) -> bool:
    text = QUOTED_SPEECH.sub("", sentence)
    if DISTANT.search(text) or BLOCKED.search(text) or UNCOMPLETED.search(text):
        return False
    name = rf"\b{re.escape(named_place(place))}\b"
    return bool(
        re.search(rf"(?:\b{ARRIVAL}\s+(?:the\s+)?|^at\s+(?:the\s+)?){name}", text, re.I)
        or re.search(
            PLAYER_SUBJECT + r"(?:step|walk|push|slip|stumble|tumble|fall|squeeze|duck|"
            r"climb|move|go|make|run) (?:your way )?(?:back )?(?:into|inside|onto|through)\s+(?:the\s+)?" + name,
            text, re.I,
        )
        or (re.search(
            rf"\b{THRESHOLD}\s+(?:of|to|into)\s+(?:the\s+)?{name}|{name}[’']s\s+{THRESHOLD}\b",
            text, re.I,
        ) and re.search(
            PLAYER_SUBJECT + r"(?:step|walk|pass|move|slip|duck) inside\b", text, re.I,
        ))
    )


def local_place_claim(text: str, place: str) -> bool:
    name = rf"\b{re.escape(named_place(place))}\b"
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", QUOTED_SPEECH.sub("", text)):
        if DISTANT.search(sentence):
            continue
        if lands_at(sentence, place):
            return True
        if THRESHOLD_VIEW.search(sentence):
            continue
        if re.search(
            name + r"[’']s\s+\w+[^.!?]*\b(?:creak\w*|slam\w*|rattl\w*|glow\w*|shak\w*|turn\w*|"
            r"loom\w*|stand\w*|echo\w*|swing\w*)\b"
            r"|\b(?:see|hear|touch|enter|cross|open|push|close|rattl\w*|shak\w*|thunder\w*)\b[^.!?]{0,55}"
            + name + r"[’']s\s+\w+",
            sentence, re.I,
        ):
            return True
    return False


def arrival_beat(narration: str, place: str) -> str | None:
    for line in re.split(r"(?<=[.!?])\s+|\n+", narration):
        if lands_at(line, place):
            return line
    return None


def without_scene_heading(narration: str, place: str | None = None) -> str:
    while heading := SCENE_HEADING.match(narration):
        if place is None and not heading[1]:
            break
        if place is not None and named_place(heading[1] or heading[2]) != named_place(place):
            break
        narration = narration[heading.end():].lstrip()
    return narration


def scene_beats(narration: str) -> list[str]:
    return [beat.strip() for beat in BEAT_BREAK.split(QUOTED_SPEECH.sub("\n", narration)) if beat.strip()]


def crossing_evidence(beats: list[str], index: int) -> bool:
    beat = beats[index]
    if BLOCKED.search(beat) or DISTANT.search(beat) or UNCOMPLETED.search(beat):
        return False
    if PLAYER_PASSAGE.search(beat):
        return True
    follow = FOLLOW_BEHIND.search(beat)
    if not follow:
        return False
    preceding = beats[index - 1] if index else ""
    # Following establishes a crossing only after someone else has already crossed.
    return bool(NPC_PASSAGE.search(beat[:follow.start()]) or NPC_PASSAGE.search(preceding))


def settled_proposal(story: "Story", proposal: SceneProposal) -> SceneProposal:
    """Put the narrator's scene record in the program's own terms. Each step uses only what is already known.

    Naming the current scene as the destination says the player stays, so it is read as staying. The checks on the
    prose are the same ones a null destination gets, and still catch a turn that ends somewhere else.
    """
    refs = scene_references(story.scenes)
    here = named_place(story.scene)
    current_ref = next(ref for ref, scene in refs.items() if named_place(scene.name) == here)
    known = {named_place(scene.name) for scene in refs.values()}
    origin = proposal.origin
    if origin not in refs and (named_place(origin) == here or named_place(origin) not in known):
        origin = current_ref
    new_places = [place for place in dict.fromkeys(proposal.places)
                  if not SCENE_REF.fullmatch(place) and named_place(place) not in known]
    destination = proposal.destination
    if destination and SCENE_REF.fullmatch(destination) and destination not in refs:
        # The narrator numbers a place it adds on this turn the way the record will.
        index = int(destination[1:]) - len(refs) - 1
        destination = new_places[index] if 0 <= index < len(new_places) else destination
    if destination and named_place(proposed_place(story, destination)) == here:
        destination = None
    elif destination:
        # Where the player set out from is on record, and the prose still has to show them arriving.
        origin = current_ref
    # Staying somewhere else is a real mistake about where the player is, and is left to be refused.
    people = {ref: entry for ref, entry in entity_references(story.entries).items() if entry.kind == "character"}
    by_name = {named_place(name): ref for ref, entry in people.items() for name in (entry.name, entry.known_as) if name}
    companions = [people_ref for label in proposal.companions
                  if (people_ref := label if label in people else by_name.get(named_place(label)))]
    return proposal.model_copy(update={
        "origin": origin, "destination": destination, "companions": list(dict.fromkeys(companions)),
        "places": [place for place in proposal.places if not SCENE_REF.fullmatch(place) or place in refs],
    })


def proposed_place(story: "Story", reference: str) -> str:
    saved = scene_references(story.scenes).get(reference)
    return saved.name if saved else reference


def stops_at_threshold(story: "Story", proposal: SceneProposal, narration: str) -> bool:
    beats = scene_beats(narration)
    blocked = proposal.destination and any(BLOCKED.search(beat) for beat in beats) and not any(
        BOUNDARY_RISK.search(beat) for beat in beats
    )
    if not blocked and not any(THRESHOLD_VIEW.search(beat) for beat in beats):
        return False
    places = {record.name for record in story.scenes if named_place(record.name) != named_place(story.scene)}
    if proposal.destination:
        places.add(proposed_place(story, proposal.destination))
    return not any(crossing_evidence(beats, index) or any(lands_at(beat, place) for place in places)
                   for index, beat in enumerate(beats))


def scene_needs_review(story: "Story", proposal: SceneProposal, narration: str) -> bool:
    beats = scene_beats(narration)
    if proposal.destination:
        name = proposed_place(story, proposal.destination)
        arrival = next((index for index, beat in enumerate(beats) if lands_at(beat, name)), -1)
        if arrival < 0:
            # The record says the player moves and the prose does not show it. The review can settle that they stay.
            return True
    else:
        # A known off-scene claim gets a precise correction unless the player crosses again later.
        other_places = [place.name for place in story.scenes if named_place(place.name) != named_place(story.scene)]
        arrival = next((index for index, beat in enumerate(beats)
                        if any(local_place_claim(beat, name) for name in other_places)), -1)
        if arrival >= 0 and not any(lands_at(beat, name) for beat in beats for name in other_places):
            # "The cellar's door creaks" can be heard from here. It takes a reading to tell.
            return True
    return any(BOUNDARY_RISK.search(beats[index]) or crossing_evidence(beats, index)
               for index in range(arrival + 1, len(beats)))


def scene_companions(story: "Story", proposal: SceneProposal, narration: str) -> dict[str, str]:
    folded = QUOTED_SPEECH.sub("", narration).casefold()
    candidates = {
        ref: entry.name for ref, entry in entity_references(story.entries).items()
        if entry.kind == "character" and entry.status == "present"
        and (not entry.at_scene or named_place(entry.at_scene) == named_place(story.scene))
        and (ref in proposal.companions or entry.name.casefold() in folded)
    }
    return dict(list(candidates.items())[:8])


def reconcile_scene(
    story: "Story", proposal: SceneProposal, audit: SceneAudit, narration: str,
) -> tuple[SceneProposal, int | None]:
    if audit.outcome == "conflict":
        raise ValueError("The prose mixes physical settings. Settle where the player ends the turn.")
    if audit.outcome == "stay" and (audit.destination or audit.witness or audit.companions):
        raise ValueError("A stationary scene review must have no destination, witness, or companions.")
    current_names = {proposal.origin, named_place(story.scene)}
    if audit.outcome == "stay" or (audit.destination and named_place(audit.destination) in current_names):
        if proposal.destination and any(
            MAY_HAVE_MOVED.search(beat) and not (BLOCKED.search(beat) or UNCOMPLETED.search(beat))
            for beat in scene_beats(narration)
        ):
            raise ValueError("The player has not reached the proposed destination in the narration.")
        # The narrator meant to move the player and the prose stops short, so they are still here.
        return proposal.model_copy(update={"destination": None, "companions": []}), None
    beats = scene_beats(narration)
    if not audit.destination or not 1 <= audit.witness <= len(beats):
        raise ValueError("A scene review needs the numbered prose describing the player's crossing.")
    index = audit.witness - 1
    if not (crossing_evidence(beats, index) or lands_at(beats[index], proposed_place(story, audit.destination))):
        raise ValueError("Show the player crossing or occupying the destination. Opening or looking through a gateway leaves them on this side.")
    candidates = scene_companions(story, proposal, narration)
    companions = [ref for ref in audit.companions if ref in candidates]
    return proposal.model_copy(update={"destination": audit.destination, "companions": companions}), index


def scene_review_prompt(story: "Story", proposal: SceneProposal, narration: str) -> str:
    refs = scene_references(story.scenes)
    previous_id = story.scene_events[-1].origin if story.scene_events else None
    previous = next((ref for ref, entry in refs.items() if entry.scene_id == previous_id), None)
    relevant = {proposal.origin, proposal.destination, previous}
    settings = {ref: entry.name for ref, entry in refs.items()
                if ref in relevant or entry.name.casefold() in narration.casefold()}
    ordered_places = sorted(settings.items(), key=lambda row: row[0] not in relevant)
    beats = scene_beats(narration)
    possible_crossings = [index + 1 for index, beat in enumerate(beats)
                          if crossing_evidence(beats, index) or any(lands_at(beat, place) for place in settings.values())]
    data = {"origin": story.scene, "previous_scene": previous,
            "known_places": dict(ordered_places[:8]), "characters": scene_companions(story, proposal, narration),
            "beats": dict(enumerate(beats, 1)), "possible_crossings": possible_crossings}
    return (
        "Review the player's physical location at the end of this fictional passage. "
        "Read the numbered beats in order. A later crossing supersedes an earlier arrival. For example, "
        "if the player enters a hall in beat 1 and goes through a hatch into a cellar in beat 2, use the cellar "
        "and witness 2. The narration is already written. Do not rewrite it or decide a new outcome.\n"
        "Use stay for movement within the current setting, a failed attempt, an NPC leaving alone, a view through "
        "a doorway, or a travel plan. Reaching or opening a door can reveal a place while the player stays here. "
        "Use move if the player actually occupies a distinct setting, including "
        "an unnamed exterior, passage, or interruption on the way to the intended destination. "
        "Use conflict if the prose gives the player incompatible locations without a crossing.\n"
        "For stay or conflict return null destination, witness 0, and empty companions. For move copy a "
        "known scene reference if this is that place. For a new unnamed place, use a short descriptive name "
        "tied to the nearest named setting, such as Street outside the Tavern or Cellar below the East Hall. "
        "For witness use a number from possible_crossings where the player reaches the final setting. "
        "If a character goes first and the player follows, use the beat where the player follows. "
        "For companions use keys from characters (for example c2) for anyone who crosses with the player "
        "and remains with them in the final setting. Do not identify an unnamed or new person as an existing character. "
        "Return outcome, destination, witness, and companions.\n"
        + json.dumps(data, ensure_ascii=False)
    )


def resolve_scene(
    story: "Story", proposal: SceneProposal, narration: str, action: str, turn: int,
    *, witness_index: int | None = None, reviewed_stay: bool = False,
) -> tuple[str, list[SceneRecord], list[SceneEvent]]:
    scenes = list(story.scenes)
    refs = scene_references(scenes)
    current_ref, current = next(
        (ref, entry) for ref, entry in refs.items() if named_place(entry.name) == named_place(story.scene)
    )
    if proposal.origin != current_ref:
        raise ValueError(f"The current scene is {current_ref} ({current.name}). Use that as scene.origin.")
    by_name = {named_place(scene.name): scene for scene in scenes}
    for name in proposal.places:
        if SCENE_REF.fullmatch(name):
            if name not in refs:
                raise ValueError("Use an existing place reference or a new place name in scene.places.")
            continue
        if named_place(name) not in by_name:
            record = SceneRecord(name=name)
            by_name[named_place(name)] = record
            scenes.append(record)

    events = []
    active = current
    final_beats = scene_beats(narration)[witness_index:] if witness_index is not None else []
    if proposal.destination:
        active = refs.get(proposal.destination) or by_name.get(named_place(proposal.destination))
        if active is None:
            if SCENE_REF.fullmatch(proposal.destination):
                raise ValueError("Use a known scene reference or a new destination name.")
            active = SceneRecord(name=proposal.destination)
            scenes.append(active)
        if active.scene_id == current.scene_id:
            raise ValueError("Use a null destination when the scene stays the same.")
        beat = final_beats[0] if final_beats else arrival_beat(narration, active.name)
        if beat is None:
            reason = "A blocked approach stays in the current scene." if BLOCKED.search(narration) else (
                f"Open the narration with the player actually reaching {active.name}."
            )
            raise ValueError(reason)
        events.append(SceneEvent(turn=turn, origin=current.scene_id, destination=active.scene_id,
                                 arrival=beat))

    known_places = {scene.name for scene in scenes}
    known_places.update(places_in_notes(entry.detail for entry in story.entries if entry.detail))
    known_places.update(match[1] for match in NAMED_ARRIVAL.finditer(narration))
    if target := requested_destination(action):
        known_places.add(target)
    # For an audited crossing, earlier scenery can belong to the departure or an intermediate stop.
    final_prose = "\n".join(final_beats) if final_beats else narration
    # A review that found the player still here has already weighed mentions such as a door heard from this side.
    claims = arrival_beat if reviewed_stay else local_place_claim
    for place in sorted(known_places):
        if named_place(place) != named_place(active.name) and claims(final_prose, place):
            destination = next(
                (ref for ref, scene in refs.items() if named_place(scene.name) == named_place(place)), place,
            )
            raise ValueError(
                f"The turn ends at {active.name}, but the narration places the player at {place}. "
                f"For that arrival, use scene.origin={current_ref!r}, destination={destination!r}, and open the narration there. "
                "If they stay, use null destination and keep the narration there."
            )
    return active.name, scenes, events
