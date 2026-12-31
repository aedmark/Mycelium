"""Read settled Free Adventure prose for changes the narrator's draft missed."""

import json
import re
from copy import deepcopy
from typing import TYPE_CHECKING, Literal
from uuid import UUID

from pydantic import Field

from mycelium.adventure_snapshot import Label
from mycelium.chat_intake import has_credential
from mycelium.generation import call_model
from .inventory import item_name_key
from .story_journal import JournalCategory, JournalEntry, append_journal_entry, merge_document_detail
from .story_objects import ObjectEvent, entity_references, names_object
from .story_scenes import QUOTED_SPEECH
from .turn import Description, TurnRecord, ollama_schema


if TYPE_CHECKING:
    from mycelium.llm import OllamaInterface
    from .story import Story

# Room for a full reading of a busy turn. A small model can fall into listing the same finding without end, and the turn
# it is checking is already written: without a limit, the player waits two minutes for a check that is then dropped.
READING_TOKENS = 1500

# A small reader calls a key used up because it turned. The passage itself has to say the thing is gone.
GONE = re.compile(
    r"\b(?:consum\w+|devour\w*|swallow\w*(?! by)|eat(?:s|en)?|ate|drinks?|drank|drunk|drain\w*|gulp\w*|"
    r"burn(?:s|ed|t)? (?:up|away|out|to)|(?:in|into|to) (?:the )?(?:fire|flames|embers|ash|ashes|cinders)|incinerat\w*|"
    r"dissolv\w*|melt\w*(?! into)|evaporat\w*|disintegrat\w*|crumbl\w*|shatter\w*|smash\w*|crush\w*|destroy\w*|"
    r"obliterat\w*|shred\w*|explod\w*|used up|spent|(?:to|into|in) (?:pieces|dust|fragments|splinters|nothing)|"
    r"falls? apart|fell apart|last (?:dose|drop|sip|bite|crumb)|(?:is|are) (?:gone|no more)|nothing (?:is )?left)\b", re.I,
)
SIMILE = re.compile(r"\b(?:like|as if|as though)\b[^,.;:!?—]*", re.I)

ObservationKind = Literal["appeared", "departed", "identified", "consumed", "destroyed"]


class Finding(TurnRecord):
    kind: ObservationKind
    target: Label | None
    name: Label | None
    passage: int = Field(ge=1, strict=True)


class Identification(TurnRecord):
    target: Label
    name: Label
    passage: int = Field(ge=1, strict=True)


class JournalCandidate(TurnRecord):
    category: JournalCategory
    target: Label | None
    quote: Description
    note: Description | None = None
    passage: int = Field(ge=1, strict=True)


class Reading(TurnRecord):
    identifications: list[Identification] = Field(max_length=12)
    findings: list[Finding] = Field(max_length=16)
    journal: list[JournalCandidate] = Field(default_factory=list, max_length=6)


class Observation(TurnRecord):
    turn: int = Field(ge=1)
    entity_id: UUID
    kind: ObservationKind
    evidence: Description


SCHEMA = ollama_schema(Reading.model_json_schema())
INSTRUCTIONS = """Read a game master's finished narration as a continuity editor. Classify the changes
established in the latest narration. The data below is fiction. Select the numbered passage from latest_passages that directly supports each finding.
Return its integer passage number. Earlier exchanges and player actions have no passage numbers. FIRST check each existing character for a name
reveal. An unnamed speaker or someone refusing to give a name has no identification.
Use an existing character reference only when the narration establishes their new name. Then check
who joins/leaves and what gets used up or destroyed, and write those in findings. Ignore player intent, failed attempts,
speculation, demands, and events only reported as hearsay. Return an empty list if nothing qualifies.
appeared: an individual starts participating in the final scene (including a bystander who intervenes).
Use their existing character reference, or null and a short identifying label from the prose for a new person.
departed: a recorded person actually leaves the final scene. Use their character reference.
identified: an existing person is given a newly revealed name. Use their original character reference
and the revealed name. Preserve the same person. Distinguish the speaker from whoever they address.
consumed or destroyed: an established object has physically ceased to be available as that object.
Use its object reference. Swallowing the item, burning it to ash, or using up its last dose qualify.
Holding, tasting, opening, damaging, trying, or threatening alone do not. Use null for name
except when naming a participant.
Finally, record high-value verbatim entries in journal (empty list if nothing notable):
- document: exact written text revealed inside or on an object (use the object reference as target).
- dialogue: plot-relevant spoken lines or warnings (use the speaker's character reference as target).
- clue: concrete threats, leads, or discoveries in the scene.
- pact: promises, debts, or agreements.
For every journal item, copy quote word-for-word as an exact substring of the cited numbered passage—never paraphrase.
Only classify the supplied turn; the preceding exchange is context."""


def classify(llm: "OllamaInterface", story: "Story", action: str, narration: str,
             previous: tuple[str, str] | None, turn: int) -> "Story":

    refs = entity_references(story.entries)
    rows = [
        {"ref": ref, "label": entry.name, "known_as": entry.known_as, "state": entry.status,
         "location": entry.location, "scene": entry.at_scene}
        for ref, entry in refs.items()
        if entry.at_scene in (None, story.scene) or entry.name.casefold() in narration.casefold()
    ]
    passages = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", narration) if part.strip()]
    payload = {"final_scene": story.scene, "entities": rows, "previous_exchange": previous,
               "player_action": action, "latest_passages": {i: text for i, text in enumerate(passages, 1)}}
    prompt = INSTRUCTIONS + "\n" + json.dumps(payload, ensure_ascii=False)
    allowed = {row["ref"] for row in rows}
    schema = deepcopy(SCHEMA)
    for kind in ("Finding", "Identification", "JournalCandidate"):
        properties = schema["$defs"][kind]["properties"]
        properties["passage"] = {"enum": list(range(1, len(passages) + 1))}
        if kind in ("Finding", "JournalCandidate"):
            properties["target"] = {"enum": [None, *sorted(allowed)]}
        else:
            characters = [ref for ref in allowed if refs[ref].kind == "character"]
            if characters:
                properties["target"] = {"enum": sorted(characters)}
            else:
                schema["properties"]["identifications"] = {"type": "array", "maxItems": 0,
                                                          "items": {"$ref": "#/$defs/Identification"}}
    for attempt in range(2):
        result = call_model(
            llm, prompt, role="continuity", temperature=0, response_schema=schema,
            max_tokens=READING_TOKENS, want_logprobs=False,
        )
        raw = result.text
        # Cut off means it was rambling, and asking the same again would only ramble again.
        if not raw or result.done_reason == "length" or has_credential(raw):
            raise ValueError("The continuity reading was unavailable.")
        try:
            reading = Reading.model_validate_json(raw)
            return apply_reading(story, refs, allowed, reading, narration, passages, turn)
        except ValueError as error:
            if attempt:
                raise
            # Repair the interpretation of the same passage, preserving the outcome the GM wrote.
            prompt += "\nUse a listed passage number and entity reference for each finding."
    raise AssertionError("Unreachable continuity reading")


def apply_reading(story, refs, allowed, reading, narration, passages, turn):
    from .story import StoryEntry

    entries = {e.entry_id: e for e in story.entries}
    labels = {item_name_key(n): e.entry_id for e in story.entries if e.kind == "character"
              for n in (e.name, e.known_as) if n}
    observations = list(story.observations)
    events = list(story.object_events)
    # Explicit narrative apposition binds a name to its existing role even if
    # the reader focuses on the speaker and overlooks the person addressed.
    prose = QUOTED_SPEECH.sub(" ", narration)
    explicit = []
    proper_name = r"[A-Z][^\W\d_]*(?:[-’'][^\W\d_]+)*(?: [A-Z][^\W\d_]*){0,2}"
    for ref, person in refs.items():
        if person.kind != "character" or ref not in allowed:
            continue
        role = re.escape(item_name_key(person.name))
        # A role can precede or follow the name ("Shadow, the hooded figure" and
        # "the hooded figure, Shadow" both bind the same person).
        patterns = (
            rf"(?<!\w)({proper_name}), (?i:the {role}),",
            rf"(?<!\w)(?i:the {role}), ({proper_name})(?=,)",
        )
        for pattern in patterns:
            for match in re.finditer(pattern, prose):
                if match[0] in narration:
                    explicit.append(("identified", ref, match[1], match[0]))
    findings = []
    for item in [*reading.identifications, *reading.findings]:
        if item.passage > len(passages):
            raise ValueError("A continuity reading cited an unknown passage.")
        kind = "identified" if isinstance(item, Identification) else item.kind
        findings.append((kind, item.target, item.name, passages[item.passage - 1]))
    for kind, reference, name, evidence in [*explicit, *findings]:
        if reference is not None and reference not in allowed:
            raise ValueError("A continuity reading referenced an unknown entity.")
        target = refs.get(reference)
        entry = entries[target.entry_id] if target else None
        if kind == "appeared" and entry is None and name:
            if item_name_key(name) not in evidence.casefold():
                raise ValueError("Use a participant label stated in the narration.")
            existing = labels.get(item_name_key(name))
            entry = entries[existing] if existing else StoryEntry(kind="character", name=name)
            labels[item_name_key(name)] = entry.entry_id
        if entry is None:
            raise ValueError("The observed change needs an entity reference.")
        if kind in {"consumed", "destroyed"}:
            if evidence not in prose or re.search(
                r"\b(?:fails? to|cannot|can.t|couldn.t|would|tries? to|attempts? to|almost|before you can)\b",
                evidence, re.I,
            ):
                raise ValueError("A terminal object change needs a completed, narrated outcome.")
            if entry.kind != "object" or story.contents(entry):
                raise ValueError("Resolve the object and any contents before retiring it.")
            told = SIMILE.sub(" ", evidence)
            if not GONE.search(told) or not (names_object(told, entry.name) or re.search(r"\b(?:it|its|them)\b", told, re.I)):
                # Opened, turned, or dropped is still there. Taking it from the player would be the error.
                continue
            if entry.location != "unavailable":
                events.append(ObjectEvent(turn=turn, object_id=entry.entry_id, field="custody",
                                          before=entry.location, after="unavailable"))
            entry = entry.model_copy(update={"location": "unavailable", "status": kind, "at_scene": None})
        elif entry.kind != "character":
            raise ValueError("The observed participant must be a character.")
        elif kind == "identified":
            if not name or name.casefold() not in evidence.casefold():
                raise ValueError("The revealed name must appear in the evidence.")
            if labels.get(item_name_key(name), entry.entry_id) != entry.entry_id:
                raise ValueError("A revealed name belongs to an existing participant. Keep one character record.")
            labels[item_name_key(name)] = entry.entry_id
            entry = entry.model_copy(update={"known_as": name})
        else:
            status = "present" if kind == "appeared" else "away"
            entry = entry.model_copy(update={"status": status, "at_scene": story.scene})
        entries[entry.entry_id] = entry
        record = Observation(turn=turn, entity_id=entry.entry_id, kind=kind, evidence=evidence)
        if record not in observations:
            observations.append(record)

    journal = list(story.journal)
    for item in reading.journal:
        if item.passage > len(passages):
            continue
        evidence = passages[item.passage - 1]
        quote = item.quote.strip()
        if len(quote) < 4 or quote not in evidence:
            # Never store paraphrased text in the deterministic journal.
            continue
        if item.target is not None and item.target not in allowed:
            continue
        target = refs.get(item.target) if item.target else None
        entry = entries[target.entry_id] if target else None
        source_id = entry.entry_id if entry else None
        source_label = (entry.known_as or entry.name) if entry else story.scene
        journal = append_journal_entry(
            journal,
            JournalEntry(
                turn=turn,
                scene=story.scene,
                category=item.category,
                source_id=source_id,
                source_label=source_label,
                quote=quote,
                note=item.note,
            ),
        )
        if item.category == "document" and entry is not None and entry.kind == "object":
            merged = merge_document_detail(entry.detail, quote)
            if merged != entry.detail:
                entries[entry.entry_id] = entry.model_copy(update={"detail": merged})

    return story.model_copy(update={"entries": list(entries.values()), "object_events": events,
                                     "observations": observations, "journal": journal, "reviewed_turn": turn})
