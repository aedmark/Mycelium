"""Continuity for Free Adventure, independent of the map and carrying slots."""

import re
from collections import Counter
from datetime import datetime
from typing import TYPE_CHECKING, Annotated, Literal
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from pydantic import Field, StringConstraints, model_validator

from mycelium.adventure_snapshot import (
    AdventureSnapshot, Label, SnapshotItem, SnapshotPickup, SnapshotRoom,
)

from .inventory import item_name_key
from .story_objects import (
    CONTAINER_LOCATION, PLAYER_LOCATION, ObjectChange, ObjectEvent, apply_object_changes, claims_condition,
    conflicts_with_held_object, container_custody, custody_for_player, custody_for_prompt, describes_condition_change,
    entity_references, is_packed, object_is_nearby, without_prior_object_state,
)
from .story_journal import JournalEntry, extract_document_quotes
from .story_observations import Observation
from .story_presence import DEPARTURE, presence_events, read_reveals
from .story_scenes import BLOCKED, QUOTED_SPEECH, UNCOMPLETED, SceneEvent, SceneProposal, SceneRecord, resolve_scene
from .story_tags import InlineTag, apply_inline_tags, strip_inline_tags
from .turn import Description, TurnRecord, ollama_schema

if TYPE_CHECKING:
    from .cartographer import Room


class StoryDetail(TurnRecord):
    kind: Literal["character", "object", "fact"]
    name: Label
    status: Label | None = None
    location: Label | None = None
    detail: Description | None = None


class StoryEntry(StoryDetail):
    known_as: Label | None = None
    entry_id: UUID = Field(default_factory=uuid4)
    at_scene: Label | None = None


Beat = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=650)]


class PendingIntent(TurnRecord):
    action: str
    question: Label


class StoryTurn(TurnRecord):
    clarification: Label | None = None
    narration: Description | Literal[""] | None
    object_changes: list[ObjectChange] = Field(max_length=12)
    scene: SceneProposal
    updates: list[StoryDetail] = Field(max_length=12)

    @model_validator(mode="before")
    @classmethod
    def without_empty_values(cls, draft: object) -> object:
        """An empty or oversized field in the record says nothing usable. It is no reason to lose the beat."""
        if not isinstance(draft, dict):
            return draft
        cleaned = dict(draft)
        if isinstance(updates := draft.get("updates"), list):
            cleaned["updates"] = [cls.cleaned_update(update) for update in updates]
        if isinstance(changes := draft.get("object_changes"), list):
            cleaned["object_changes"] = [
                {**change, "before": change.get("before") or None} for change in changes
                if isinstance(change, dict) and str(change.get("after") or "").strip()
            ]
        return cleaned

    @staticmethod
    def cleaned_update(update: object) -> object:
        if not isinstance(update, dict):
            return update
        cleaned = {key: value.strip() or None if isinstance(value, str) else value for key, value in update.items()}
        for key in ("status", "location"):
            if isinstance(value := cleaned.get(key), str) and len(value) > 96:
                cleaned[key] = None
        if isinstance(name := cleaned.get("name"), str):
            # "**Iron Key**" is the iron key, not a second one.
            cleaned["name"] = name.strip("*_` ") or name
        if re.fullmatch(r"s\d+", str(cleaned.get("location") or "")):
            cleaned["location"] = None
        return cleaned


STORY_SCHEMA = ollama_schema(StoryTurn.model_json_schema())
STORY_SCHEMA["$defs"]["StoryDetail"]["required"] = list(STORY_SCHEMA["$defs"]["StoryDetail"]["properties"])
STORY_SCHEMA["required"] = list(STORY_SCHEMA["properties"])

STORY_PROMPT = """Run a lively table. You decide what happens in the world and how NPCs respond.
Write one continuous beat in narration, with no heading or recap. Start at the result of the
action. Follow it with a concrete consequence, NPC response, or discovery if it adds something.
End where the player can respond, without a stock question or a menu. Let NPCs act and leave
the player's next choice to them.

For a turn that stays put, lead with what changes here or how someone responds. When a player
speaks, start with the response or reaction and skip paraphrasing what the player just said.
For arrival, land the player at the destination once, name it in the prose, and move on to
what happens there. One useful setting detail usually suffices. Skip routine travel.
If travel is blocked, lead with the obstacle in the
scene reached. Let the player assess it before suggesting any response.

Use the latest settled beat in Story JSON as the immediate starting point. Advance from its
final positions and actions. An earlier escape, interruption, or completed movement has already
happened. If a character fell and then stood, start with them standing. A new event may change
that state. Use earlier exchanges as evidence of past events. Honor
what they establish. A past pose or placement ends when someone moves the object. A held item
stays with its holder until you narrate a transfer. When asked about the past, say what the record establishes and leave
unknowns open. Answer a request for recollection directly, without taking another turn in the fiction.
Invent new developments in the present, without backfilling missing history.

Infer the player's likely goal from the latest action, the scene, and any accepted plan.
Resolve ordinary implications such as accepting a guide's offer with a condition. Keep the
actual speaker, apparent source, and person being addressed distinct. Keep established identities
when the player clarifies them. Ask one specific out-of-character question when plausible readings
lead to different outcomes. If two guides split up and the player says "I follow the guide",
ask which guide. Set clarification to that question and narration to null, and leave the scene
and all updates unchanged. A clarification answer continues the pending action. The player's
direction to the GM describes intent, while you decide what succeeds.

Return clarification, narration, object_changes, scene, and updates. For a resolved turn, set
clarification to null. Write narration first, and tag newly introduced or significant elements inline
(Lichen strips the tags invisibly before showing the prose to the player):
- [[npc:burly man]] for a newly entering or participating individual (never plural crowds)
- [[item:silver coin]] for a notable newly introduced object
- [[doc:Letter|exact written words]] for verbatim text read on or inside a document
- [[quote:Courier|exact spoken line]] for a memorable or plot-relevant spoken line
- [[clue:exact threat or discovery]] for a concrete lead, danger, or discovery
- [[place:the cellar]] for a named location mentioned off-scene
Keep tags minimal and natural; never invent extra prose just to add a tag.
Then record the matching structured object_changes, scene, and updates for what narration established. A detail entry never replaces a custody or condition change. Use scene.origin for the
current scene reference (for example "s1"). Use a null destination when the player stays there.
To advance the scene, set destination to a known s-reference or a new place name and narrate
the arrival in narration. Record the place the player actually reaches, including an unnamed
street, landing, or passage. Give an unnamed place a short descriptive label tied to its surroundings.
Reaching or opening a door, seeing beyond it, and another character crossing leave the player on
their current side. Move the player once the narration establishes their own crossing or presence there.
Use companions for the c-references of known characters who cross with the player. Lichen adds
the heading when the scene changes.
When a clue or dialogue introduces an important place, add its name to scene.places without
moving the player. Places mentioned in dialogue or noticed from a distance can stay off scene.
Use updates for people, facts, and newly introduced objects. Each update has kind, name, status,
location, and detail. Use object_changes for established objects. Every object change has
target (copy the object's o-reference), field (custody, condition, or detail), before (the
exact current location, status, or detail, or null), and after (the result). For custody use
player, a present character's c-reference, or a physical placement such as on the counter.
A container the player carries holds objects whose custody is `in` and its o-reference,
for example "in o2"; copy that exact value into before when the player takes one out.
Example: {"target":"o1","field":"custody","before":"on the counter","after":"player"}.
If an object has a detail_before reference, use it in before when updating its detail.
Record each actual outcome. Attempts, offers, and guesses leave object_changes empty.
You decide the outcome. Lichen renders each accepted change. Use narration for the reaction,
dialogue, and surrounding fiction. Keep the proposed outcome and narration consistent.
- character: register each individual who enters, approaches, or addresses the player, even on object-focused turns.
  Give an unnamed participant a stable descriptive label. Reuse existing identities and omit bystanders and people merely mentioned. Use present or away. Record departures as away even when the character said little.
- A newly noticed person is a character, for example
  {"kind":"character","name":"Hooded figure","status":"present","location":null,"detail":"Watching from the far corner."}
- object: use updates to establish a new object with its plain name, starting placement and
  condition. For a known object, record new clue text with a detail change and a physical
  change with a condition or custody change. Opening an object in place changes its condition.
- fact: record a durable clue, agreed fact, or open question. Attribute what a character or
  document claims. A rumor, offer, intention, or suggestion has yet to happen.

Use null to keep any unchanged field. Show the action or event that causes a change. Fictional
events you initiate can change established conditions through a visible cause. Record clues with
their source and key wording. Use the same outcome in the prose and updates.
"""

CHARACTER_PRESENT = (
    r"(?:slips into|stands at|is still|still sits|sits (?:beside|across|at)|leans (?:closer|in)|"
    r"watches|watching|whispers|looks at|looks back|pauses|nods|"
    r"(?:darts?|runs?|rush(?:es)?|heads?|moves?) (?:towards?|for|to))\b"
)
FROM_OUTSIDE = re.compile(r"\b(?:outside|out in the street|through the window|from beyond)\b", re.I)
ARRIVAL = re.compile(r"\b(?:returns?|reappears?|comes? back|walks? back|arrives?|steps? in)\b", re.I)
UPRIGHT = r"\b(?:(?:back )?on (?:his|her|their) feet|got back up|stood back up|charg(?:es|ing))\b"
REPEATED_RECOVERY = (
    r"\b(?:still (?:down|on the floor|struggling|trying)|(?:struggl\w*|tr(?:y|ies|ying)) to "
    r"(?:get back up|rise|get back on (?:his|her|their) feet)|finally (?:gets|stands) back up)\b"
)
NEW_FALL = r"\b(?:falls?|slips?|stumbles?|loses? (?:his|her|their) footing|trips?)\b"
TRANSFER = re.compile(r"\b(?:pick(?:s|ed)? up|take[sn]?|took|grab(?:s|bed)?|pocket(?:s|ed)?|put[s]?|stash(?:es|ed)?|slip[s]?|hand[s]?|give[s]?|gave|receive[s]?|drop[s]?|set[s]?|place[s]?|pass(?:es)?)\b", re.I)
PICKUP_ACTION = (
    r"(?:pick up|take(?!\s+(?:a |another )?(?:(?:closer |quick )?look|glance|step|breath|moment)\b)"
    r"|pocket|grab|grasp(?!\s+(?:the )?(?:meaning|significance|implications?)\b)"
    r"|seize|accept|receive|stow|stash|scoop up|collect|keep)"
)
PICKUP_REACH = re.compile(
    r"\byou (?:\w+ly )?(?:reach(?: out| over| forward| across)?(?: for [^,.!?;]{1,55}?)?"
    r"|extend your (?:hand|arm))"
    r"(?:,\s*(?:and\s+)?|\s+(?:and(?: then)?|then)\s+)(?=" + PICKUP_ACTION + r"\b)",
    re.I,
)
TO_PLAYER = re.compile(
    r"\byou (?:\w+ly )?" + PICKUP_ACTION + r"\b"
    r"|\b(?:hands|passes|gives) (?:it to )?you\b"
    r"|\b(?:tucks?|slips?|stows?|puts?|drops?|slides?)\b[^.!?]{0,70}\b(?:in|into|inside) your "
    r"(?:pockets?|bags?|satchels?|hands?|lap|coat|jacket|pack)\b",
    re.I,
)
RELEASE = re.compile(r"\b(?:set|put|place|lay|leave)\b[^.!?]{0,45}\b(?:back|down|behind|on the table)\b", re.I)
COMPLETED_HANDOFF = re.compile(
    r"\b(?:lets? (?:it|the object) go|releases? (?:it|the object))\b[^.!?]{0,65}"
    r"\b(?:hand|fingers?)s? (?:brush(?:es|ing)?|touch(?:es|ing)?) yours\b",
    re.I,
)
BLOCKED_PICKUP = re.compile(
    r"\b(?:blocks? your (?:hand|reach)|(?:pulls?|snatches?) [^.!?]{0,45}\b(?:back|away)"
    r"|(?:cannot|can't|couldn't|fail(?:s|ed)? to|try to|tries to) (?:take|grasp|reach|pick up)|out of reach)\b",
    re.I,
)
CONDITIONAL = re.compile(r"\b(?:if|unless|until|when|whether|as though|will|would|could|should|may|might)\b", re.I)
NARRATOR_METADATA = re.compile(
    r"^\s*(?:\*\*|#{1,6}\s*)?(?:scene|updates?|object[ _-]+changes|(?:new )?npcs?|motive|inventory)\s*\*{0,2}:",
    re.I | re.M,
)


def player_narration(narration: str) -> str:
    body = NARRATOR_METADATA.split(narration, maxsplit=1)[0].strip()
    paragraphs = []
    seen = set()
    for paragraph in re.split(r"\r?\n[ \t]*\r?\n+", body):
        key = " ".join(paragraph.split()).casefold()
        substantial = len(key.split()) >= 6 and not key.startswith(("“", '"', "'"))
        if not substantial or key not in seen:
            paragraphs.append(paragraph)
        if substantial:
            seen.add(key)
    return "\n\n".join(paragraphs)


def narrated_release(entry: StoryEntry, narration: str) -> bool:
    """The GM's prose sets down what the player still holds. A surface phrase is required,
    so "you lay the letter flat" stays a held object rather than a placement."""
    target = rf"\b(?:{re.escape(item_name_key(entry.name))})\b"
    return bool(re.search(
        r"\byou (?:\w+ly )?(?:set|put|place|lay|drop|leave|rest)\b[^.!?]{0,60}"
        + target
        + r"[^.!?]{0,30}\b(?:down|back|aside|behind|beside|under|on|onto|in|into|inside)\b",
        narration, re.I,
    ))


def narrated_pickup(entry: StoryEntry, action: str, narration: str, *, aliases: tuple[str, ...] = ()) -> bool:
    """Require a completed transfer in the GM's prose, with a resolved target."""
    names = "|".join(re.escape(name) for name in (item_name_key(entry.name), *aliases))
    target = rf"\b(?:{names})\b"
    if RELEASE.search(narration):
        return False
    if re.search(target + r"\s+(?:is (?:now )?yours|(?:rests |is |lies )?(?:now )?in(?:to)? your "
                 r"(?:grip|grasp|hands?|palms?|fingers))\b", narration, re.I):
        return True
    requested = re.match(rf"^(?:i\s+)?{PICKUP_ACTION}\s+(?:(?:the|a|an|this|that)\s+)?"
                         rf"(?:sealed\s+|unsealed\s+)?{target}", action, re.I)
    if requested and COMPLETED_HANDOFF.search(narration) and not BLOCKED_PICKUP.search(narration):
        return True
    # The player is still the subject after the reach in "you reach out and take".
    coordinated_pickup = PICKUP_REACH.sub("you ", narration)
    for clause in re.split(r"[,!.?;]|\b(?:and|then)\b", coordinated_pickup, flags=re.I):
        if not TO_PLAYER.search(clause):
            continue
        if re.search(target, clause, re.I):
            return True
        if (re.search(r"\b(?:it|that)\b", clause, re.I) and TRANSFER.search(action)
                and re.search(target, action, re.I)):
            return True
    return False


def completed_pickup(entry: StoryEntry, action: str, narration: str, aliases: tuple[str, ...]) -> bool:
    """A pickup the prose finishes, so the program can record it. Offers, conditions, and a thing taken back are not."""
    if BLOCKED_PICKUP.search(narration):
        return False
    told = " ".join(
        sentence for sentence in re.split(r"(?<=[.!?])\s+|\n+", QUOTED_SPEECH.sub(" ", narration))
        if not (sentence.rstrip().endswith("?") or UNCOMPLETED.search(sentence) or BLOCKED.search(sentence)
                or CONDITIONAL.search(sentence))
    )
    return narrated_pickup(entry, action, told, aliases=aliases)


def object_labels(entry: StoryEntry, entries: list[StoryEntry]) -> tuple[str, ...]:
    """The names the prose can use for this object. "the letter" names "Sealed letter" when no other object shares it."""
    names = Counter(item_name_key(other.name) for other in entries if other.kind == "object")
    name = item_name_key(entry.name)
    if names[name] > 1:
        return ()
    last_word = name.rsplit(maxsplit=1)[-1]
    shared = Counter(other.rsplit(maxsplit=1)[-1] for other in names)
    return (name, last_word) if last_word != name and shared[last_word] == 1 else (name,)


def resolved_beat(narration: str) -> str:
    if len(narration) <= 650:
        return narration
    # Keep the immediate result and the final situation with their chronological order.
    return narration[:300].rsplit(maxsplit=1)[0] + " … " + narration[-345:].split(maxsplit=1)[-1]


class Story(TurnRecord):
    version: Literal[1, 2, 3, 4, 5, 6] = 6
    scene: Label
    entries: list[StoryEntry] = Field(default_factory=list)
    object_events: list[ObjectEvent] = Field(default_factory=list)
    scenes: list[SceneRecord] = Field(default_factory=list)
    scene_events: list[SceneEvent] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    journal: list[JournalEntry] = Field(default_factory=list)
    inline_tags: list[InlineTag] = Field(default_factory=list)
    reviewed_turn: int | None = Field(default=None, ge=1)
    scene_history_start: int = Field(default=1, ge=1)
    last_beat: Beat | None = None
    last_beat_turn: int | None = Field(default=None, ge=1)
    pending_intent: PendingIntent | None = None

    @model_validator(mode="after")
    def distinct_entries(self) -> "Story":
        ids = {entry.entry_id for entry in self.entries}
        names = [(entry.kind, item_name_key(entry.name)) for entry in self.entries if entry.kind != "object"]
        if len(ids) != len(self.entries) or len(set(names)) != len(names):
            raise ValueError("Story entities must have distinct references.")
        if any(record.entity_id not in ids for record in self.observations):
            raise ValueError("Every observation must reference a recorded entity.")
        journal_ids = {record.entry_id for record in self.journal}
        if len(journal_ids) != len(self.journal):
            raise ValueError("Journal entries must have distinct identities.")
        if any(record.source_id is not None and record.source_id not in ids for record in self.journal):
            raise ValueError("Every journal source must reference a recorded entity.")
        objects = {entry.entry_id for entry in self.entries if entry.kind == "object"}
        if any(event.object_id not in objects for event in self.object_events):
            raise ValueError("Object events must reference a recorded object.")
        if not self.scenes:
            scenes = {}
            for name in [self.scene, *(entry.at_scene for entry in self.entries if entry.at_scene)]:
                scenes.setdefault(item_name_key(name), name)
            self.scenes = [SceneRecord(name=name) for name in scenes.values()]
        scene_ids = {scene.scene_id for scene in self.scenes}
        scene_names = {item_name_key(scene.name) for scene in self.scenes}
        if len(scene_ids) != len(self.scenes) or len(scene_names) != len(self.scenes) or (
            item_name_key(self.scene) not in scene_names
        ):
            raise ValueError("Scenes must have distinct identities and include the current scene.")
        if any(event.origin not in scene_ids or event.destination not in scene_ids for event in self.scene_events):
            raise ValueError("Scene events must reference recorded scenes.")
        characters = {entry.entry_id for entry in self.entries if entry.kind == "character"}
        if any(companion not in characters for event in self.scene_events for companion in event.companions):
            raise ValueError("Scene companions must reference recorded characters.")
        if self.scene_events:
            first = self.scene_events[0]
            if first.turn < self.scene_history_start or any(
                following.origin != previous.destination or following.turn <= previous.turn
                for previous, following in zip(self.scene_events, self.scene_events[1:])
            ):
                raise ValueError("Scene events must follow the recorded journey in turn order.")
            current = next(scene for scene in self.scenes if scene.scene_id == self.scene_events[-1].destination)
            if item_name_key(current.name) != item_name_key(self.scene):
                raise ValueError("The last scene event must lead to the current scene.")
        return self

    @property
    def possessions(self) -> list[StoryEntry]:
        return [entry for entry in self.entries if entry.kind == "object" and entry.location == "player"]

    def contents(self, container: StoryEntry) -> list[StoryEntry]:
        """Objects packed in a carried container, found by the container's identity."""
        custody = container_custody(container)
        return [entry for entry in self.entries if entry.kind == "object" and entry.location == custody]

    def moved(self, entry: StoryEntry, location: str, turn: int) -> "Story":
        """Record one custody change exactly as a narrator proposal would have."""
        loose = location not in {"player"} and not location.startswith(CONTAINER_LOCATION)
        updated = entry.model_copy(update={
            "location": location,
            # A packed or carried object has no place of its own in the scene.
            "at_scene": self.scene if loose else None,
        })
        event = ObjectEvent(
            turn=turn, object_id=entry.entry_id, field="custody", before=entry.location, after=location,
        )
        return self.model_copy(update={
            "entries": [updated if held.entry_id == entry.entry_id else held for held in self.entries],
            "object_events": [*self.object_events, event],
        })

    def scene_name_at(self, turn: int) -> str:
        """Name the scene the player occupied when a saved event happened."""
        names = {scene.scene_id: scene.name for scene in self.scenes}
        if not self.scene_events:
            return self.scene
        if turn < self.scene_events[0].turn:
            return names[self.scene_events[0].origin]
        return names[next(event for event in reversed(self.scene_events) if event.turn <= turn).destination]

    def snapshot(self, captured_at: datetime) -> AdventureSnapshot:
        """Project the story for Core Chat: the scene, its objects, and confirmed pickups."""
        objects = [entry for entry in self.entries if entry.kind == "object"]
        last_pickup = None
        for event in reversed(self.object_events):
            if event.field != "custody" or event.after != "player":
                continue
            # The receiving room is where the player stood when the transfer happened,
            # not where the later story ends.
            if item := next((entry for entry in objects if entry.entry_id == event.object_id), None):
                scene = self.scene_name_at(event.turn)
                last_pickup = SnapshotPickup(
                    item=SnapshotItem(id=item.entry_id, name=item.name),
                    room=SnapshotRoom(id=scene_slug(scene), name=scene),
                )
            break
        return AdventureSnapshot(
            version=1, source="lichen", captured_at=captured_at,
            room=SnapshotRoom(id=scene_slug(self.scene), name=self.scene), exits=(),
            visible_items=tuple(SnapshotItem(id=entry.entry_id, name=entry.name)
                                for entry in objects if entry.location != "player"
                                and not is_packed(entry.location)
                                and object_is_nearby(entry, self.entries, self.scene)),
            inventory=tuple(self.snapshot_item(entry) for entry in self.possessions),
            last_pickup=last_pickup,
        )

    def snapshot_item(self, entry: StoryEntry) -> SnapshotItem:
        """Project a carried object and, if it holds anything, its contents."""
        return SnapshotItem(
            id=entry.entry_id, name=entry.name,
            contents=tuple(self.snapshot_item(held) for held in self.contents(entry)),
        )

    def journal_payload(self) -> list[dict]:
        """Project verbatim journal entries for the sidebar UI."""
        return [
            {
                "id": str(record.entry_id),
                "turn": record.turn,
                "scene": record.scene,
                "category": record.category,
                "source": record.source_label,
                "quote": record.quote,
                "note": record.note,
            }
            for record in self.journal
        ]

    def inline_tags_payload(self) -> list[dict]:
        """Project captured inline tag spans for the optional UI highlight toggle."""
        return [
            {
                "turn": tag.turn,
                "kind": tag.kind,
                "text": tag.text,
                "source": tag.source,
                "start": tag.start,
                "end": tag.end,
            }
            for tag in self.inline_tags
        ]

    def nearby(self, kind: str) -> list[StoryEntry]:
        """People present, or objects in the scene that the player is not carrying."""
        if kind == "character":
            return [entry for entry in self.entries if entry.kind == "character" and entry.status == "present"
                    and (entry.at_scene is None or item_name_key(entry.at_scene) == item_name_key(self.scene))]
        return [entry for entry in self.entries if entry.kind == "object" and entry.location != "player"
                and not is_packed(entry.location) and object_is_nearby(entry, self.entries, self.scene)]

    def scene_payload(self) -> dict:
        notes = []
        characters = []
        here = {entry.entry_id for kind in ("character", "object") for entry in self.nearby(kind)}
        for entry in self.entries:
            if entry.kind == "character" and entry.entry_id in here:
                characters.append({"id": str(entry.entry_id), "name": entry.known_as or entry.name, "description": entry.detail})
            elif entry.kind == "fact":
                notes.append(f"{entry.name}: {entry.detail}" if entry.detail else entry.name)
            elif entry.kind == "object" and entry.entry_id in here:
                condition = entry.status.capitalize() if entry.status in {"open", "sealed"} else None
                label = f"{condition} {entry.name.lower()}" if condition else entry.name
                if entry.status and not condition:
                    label = f"{label} ({entry.status})"
                location = custody_for_player(entry.location, self.entries)
                notes.append(f"{label} {location}." if location else label)
            if entry.kind == "object" and entry.detail:
                notes.append(f"{entry.name}: {entry.detail}")
        # A narrator's tag can end up inside a note, where nothing reads it.
        notes = [strip_inline_tags(note) for note in notes]
        return {"name": self.scene, "description": None, "pois": notes, "items": [], "exits": [], "characters": characters}

    def reconcile_presence(self, narration: str, *, declared_away=()) -> "Story":
        entries = list(self.entries)
        people = {item_name_key(e.name): i for i, e in enumerate(entries) if e.kind == "character"}
        scene_key = item_name_key(self.scene)
        scene_id = next(s.scene_id for s in self.scenes if item_name_key(s.name) == scene_key)
        local = {key for key, i in people.items()
                 if not entries[i].at_scene or item_name_key(entries[i].at_scene) == scene_key}
        revealed = {item_name_key(e.known_as): item_name_key(e.name) for e in entries
                    if e.kind == "character" and e.known_as}
        for label, status in presence_events(narration, local | {alias for alias, key in revealed.items() if key in local}):
            key = revealed.get(item_name_key(label), item_name_key(label))
            if key not in people:
                aliases = [name for name in local if name.endswith(" " + key) or key.endswith(" " + name)]
                if len(aliases) > 1:
                    continue
                if aliases:
                    key = aliases[0]
            if key in declared_away:
                continue
            if key in people:
                i = people[key]
                entries[i] = entries[i].model_copy(update={"status": status, "at_scene": self.scene})
            else:
                people[key] = len(entries)
                entries.append(StoryEntry(kind="character", name=label[0].upper() + label[1:],
                                          entry_id=uuid5(scene_id, "character:" + key),
                                          status=status, at_scene=self.scene))
            local.add(key)
        return self.model_copy(update={"entries": entries})

    def reveal_names(self, narration: str, *, report: bool = True) -> "Story":
        """Bind a self-introduction to its speaker when the prose pins them down.

        Declines are logged so a live run shows how often a reveal was left to
        the continuity reader. Replay of saved turns passes report=False.
        """
        entries = list(self.entries)
        reveals = read_reveals(narration, entries, self.scene)
        if report:
            for decline in reveals.declines:
                print(f"[Lichen] Name reveal declined ({decline.reason}): {decline.name}: {decline.quote}")
        for entry_id, name in reveals.bindings:
            index = next((i for i, entry in enumerate(entries) if entry.entry_id == entry_id), None)
            if index is None:
                continue
            current = entries[index]
            revealed = item_name_key(name)
            if revealed == item_name_key(current.known_as or current.name):
                continue
            # A revealed name belongs to one person; keep both records distinct.
            if any(
                other.entry_id != entry_id
                and revealed in {item_name_key(other.name), item_name_key(other.known_as or other.name)}
                for other in entries if other.kind == "character"
            ):
                if report:
                    print(f"[Lichen] Name reveal declined (collision): {name} already names another character")
                continue
            entries[index] = current.model_copy(update={"known_as": name})
        return self.model_copy(update={"entries": entries})

    def resolve(
        self,
        draft: StoryTurn,
        action: str,
        turn: int,
        *,
        witness_index: int | None = None,
        inline_tags: list[InlineTag] = (),
        reviewed_stay: bool = False,
    ) -> "Story":
        authored = draft.narration
        if not authored:
            raise ValueError("Supply narration for the resolved action.")
        scene, scenes, transitions = resolve_scene(
            self, draft.scene, authored, action, turn, witness_index=witness_index, reviewed_stay=reviewed_stay,
        )
        entries = {entry.entry_id: entry for entry in self.entries}
        names = {(entry.kind, item_name_key(entry.name)): entry.entry_id for entry in self.entries}
        names.update({("character", item_name_key(e.known_as)): e.entry_id
                      for e in self.entries if e.kind == "character" and e.known_as})
        updated = set()
        object_changes = [change.model_copy(update={"after": strip_inline_tags(change.after) or change.after})
                          for change in draft.object_changes]
        for update in self.merged_updates(draft.updates):
            name = item_name_key(update.name)
            old = entries.get(names.get((update.kind, name)))
            changes = update.model_dump(exclude_none=True, exclude={"name", "kind"})
            if update.kind == "object" and old:
                object_changes += self.restated_object(old, changes, object_changes)
                continue
            entry = old.model_copy(update=changes) if old else StoryEntry(name=update.name, kind=update.kind, **changes)
            if entry.entry_id in updated:
                raise ValueError("Update each entity only once.")
            if entry.kind == "object":
                if entry.location and PLAYER_LOCATION.fullmatch(entry.location):
                    entry.location = "player"
                entry.at_scene = scene if entry.location != "player" else None
            elif entry.kind == "character":
                self.apply_character_change(old, entry, authored)
                if entry.status == "present" and (not old or not old.at_scene or update.status == "present"):
                    entry.at_scene = scene
            else:
                entry.status = entry.location = None
                if old and old.detail:
                    entry.detail = old.detail
            updated.add(entry.entry_id)
            entries[entry.entry_id] = entry
            names[(entry.kind, name)] = entry.entry_id

        # Smaller models also list who is simply in the room. When nobody moves that says nothing new, so it is left alone.
        if draft.scene.companions and transitions:
            if len(set(draft.scene.companions)) != len(draft.scene.companions):
                raise ValueError("Record each companion once.")
            refs = entity_references(self.entries)
            declared_status = {item_name_key(update.name): update.status for update in draft.updates
                               if update.kind == "character" and update.status}
            companion_ids = []
            for reference in draft.scene.companions:
                companion = refs.get(reference)
                if companion is None or companion.kind != "character" or companion.status != "present" or (
                    companion.at_scene and item_name_key(companion.at_scene) != item_name_key(self.scene)
                ):
                    raise ValueError("Use a present character from the current scene as a companion.")
                entry = entries[companion.entry_id]
                if declared_status.get(item_name_key(entry.name), "present") != "present":
                    raise ValueError(f"{entry.name} cannot end the turn both away and accompanying the player.")
                entries[companion.entry_id] = entry.model_copy(update={"status": "present", "at_scene": scene})
                companion_ids.append(companion.entry_id)
            transitions[0] = transitions[0].model_copy(update={"companions": companion_ids})
        events = apply_object_changes(entries, object_changes, scene, turn, authored, action, updated)
        events += self.told_pickups(entries, events, authored, action, turn)
        moved = {event.object_id for event in events if event.field == "custody"}
        moved_names = [entries[object_id].name for object_id in moved]
        for entry in self.entries:
            current_entry = entries[entry.entry_id]
            if moved_names and entry.kind == "character" and entry.detail and current_entry.detail == entry.detail:
                detail = without_prior_object_state(entry.detail, moved_names)
                entries[entry.entry_id] = current_entry.model_copy(update={"detail": detail or None})
        story = Story(
            scene=scene, entries=list(entries.values()), object_events=[*self.object_events, *events],
            scenes=scenes, scene_events=[*self.scene_events, *transitions], scene_history_start=self.scene_history_start,
            observations=self.observations, journal=self.journal, inline_tags=self.inline_tags,
            reviewed_turn=self.reviewed_turn,
            last_beat=resolved_beat(authored), last_beat_turn=turn,
        )
        declared_away = {
            item_name_key(update.name) for update in draft.updates
            if update.kind == "character" and update.status == "away"
        }
        if inline_tags:
            story = apply_inline_tags(story, list(inline_tags), turn, declared_away=declared_away)
        # A transition can describe people on both sides. Structured updates and
        # companions determine the roster there; infer omissions only in a settled scene.
        if not transitions:
            story = story.reconcile_presence(authored, declared_away=declared_away)
        story = story.reveal_names(authored)
        updated_journal, detail_updates = extract_document_quotes(story, action, authored, turn)
        if detail_updates or len(updated_journal) != len(story.journal):
            updated_entries = [
                entry.model_copy(update={"detail": detail_updates[entry.entry_id]})
                if entry.entry_id in detail_updates else entry
                for entry in story.entries
            ]
            story = story.model_copy(update={"entries": updated_entries, "journal": updated_journal})
        self.check_narration(story, authored, action)
        return story

    @staticmethod
    def merged_updates(updates: list[StoryDetail]) -> list[StoryDetail]:
        """Read several updates of one entity as one. Only two different states or places cannot both be true."""
        merged: dict[tuple[str, str], StoryDetail] = {}
        for update in updates:
            key = (update.kind, item_name_key(update.name))
            first = merged.setdefault(key, update)
            if first is update:
                continue
            for field in ("status", "location", "detail"):
                given, again = getattr(first, field), getattr(update, field)
                if given and again and given != again and update.kind != "fact" and field != "detail":
                    raise ValueError(f"Give {update.name} one {field}. The updates name both {given} and {again}.")
            details = dict.fromkeys(detail for detail in (first.detail, update.detail) if detail)
            merged[key] = first.model_copy(update={
                "status": first.status or update.status, "location": first.location or update.location,
                "detail": " ".join(details)[:2000] or None,
            })
        return list(merged.values())

    def restated_object(
        self, old: StoryEntry, fields: dict[str, str], proposed: list[ObjectChange],
    ) -> list[ObjectChange]:
        """Read an update of a known object as the object changes it implies.

        The narrator gave no `before`, so each one has to be shown by the prose like any other unproven change."""
        reference = next(ref for ref, entry in entity_references(self.entries).items() if entry.entry_id == old.entry_id)
        given = {(change.target, change.field) for change in proposed}
        places = {item_name_key(scene.name) for scene in self.scenes}
        changes = []
        for key, field in (("location", "custody"), ("status", "condition"), ("detail", "detail")):
            value = strip_inline_tags(fields.get(key) or "")
            # Being in this scene, or present, is where the object already is.
            if (not value or value == getattr(old, key) or (reference, field) in given
                    or key == "location" and item_name_key(value) in places
                    or key == "status" and value.casefold() in {"present", "away"}):
                continue
            changes.append(ObjectChange(target=reference, field=field, before="not given", after=value))
        return changes

    def told_pickups(
        self, entries: dict[UUID, StoryEntry], events: list[ObjectEvent], narration: str, action: str, turn: int,
    ) -> list[ObjectEvent]:
        """Record a pickup the prose completes and the narrator's own record leaves out."""
        moved = {event.object_id for event in events if event.field == "custody"}
        pickups = []
        for item in self.entries:
            if item.kind != "object" or item.location == "player" or item.entry_id in moved:
                continue
            labels = object_labels(item, list(entries.values()))
            if (labels and object_is_nearby(item, self.entries, self.scene)
                    and completed_pickup(item, action, narration, labels[1:])):
                current = entries[item.entry_id]
                entries[item.entry_id] = current.model_copy(update={"location": "player", "at_scene": None})
                pickups.append(ObjectEvent(
                    turn=turn, object_id=item.entry_id, field="custody", before=current.location, after="player",
                ))
        return pickups

    @staticmethod
    def apply_character_change(old: StoryEntry | None, new: StoryEntry, narration: str) -> None:
        previous_status = old.status if old else "present"
        if new.status not in {"present", "away"}:
            new.status = previous_status
        if old and new.status != previous_status:
            event = DEPARTURE if new.status == "away" else ARRIVAL
            if not event.search(narration):
                new.status = previous_status
                new.location = old.location
                new.detail = old.detail

    def check_narration(self, story: "Story", narration: str, action: str) -> None:
        current = {entry.entry_id: entry for entry in story.entries}
        # What someone says about taking a thing is not the player taking it.
        told = QUOTED_SPEECH.sub(" ", narration)
        for item in self.entries:
            if item.kind != "object" or not (references := object_labels(item, story.entries)):
                continue
            settled = current[item.entry_id]
            if (item.location == settled.location == "player"
                    and conflicts_with_held_object(narration, item.name)):
                raise ValueError(
                    f"The player holds {item.name}. Record a custody change if they set it down. "
                    "Continue from its current custody."
                )
            if (narrated_pickup(item, action, told, aliases=references[1:])
                    and settled.location != "player"):
                refs = entity_references(self.entries)
                reference = next(ref for ref, entry in refs.items()
                                 if entry.entry_id == item.entry_id)
                before = custody_for_prompt(item.location, refs)
                change = ObjectChange(target=reference, field="custody", before=before, after="player")
                raise ValueError(
                    f"Include an object_changes custody change when the player takes {item.name}. "
                    f"{change.model_dump_json()}"
                )
            # A narrated set-down needs the same custody record as a narrated pickup.
            if (item.location == settled.location == "player" and narrated_release(item, told)):
                raise ValueError(
                    f"Include an object_changes custody change when the player sets {item.name} down."
                )
            if settled.status == item.status and describes_condition_change(narration, references):
                raise ValueError(f"Include an object_changes condition change for the narrated change to {item.name}.")
            for event in reversed(story.object_events):
                if event.object_id == item.entry_id and event.field == "condition" and event.before:
                    if event.before != settled.status and claims_condition(narration, item.name, event.before):
                        raise ValueError(f"{item.name} is {settled.status}. Continue from its current condition.")
                    break
        for character in self.entries:
            if character.kind != "character":
                continue
            status = current[character.entry_id].status
            subject = re.escape(item_name_key(character.name))
            presence = rf"\b{subject}(?:,\s*[^.,!?]{{1,80}},)?\s+" + CHARACTER_PRESENT
            if character.status == status == "away" and any(
                re.search(presence, sentence, re.I) and not FROM_OUTSIDE.search(sentence)
                for sentence in re.split(r"(?<=[.!?])\s+|\n+", narration)
            ):
                raise ValueError(f"{character.name} left the scene. Continue from their departure.")
            actor = rf"\b{subject}\b[^.!?]{{0,90}}"
            if (self.last_beat and re.search(actor + UPRIGHT, self.last_beat, re.I)
                    and re.search(actor + REPEATED_RECOVERY, narration, re.I)
                    and not re.search(actor + NEW_FALL, narration, re.I)):
                raise ValueError(f"{character.name} already got up. Continue from where they ended the last beat.")


def scene_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "scene"


def story_from_room(
    room: "Room | None", *, last_table: bool = False,
) -> Story:
    if room is None:
        return Story(scene="Opening scene")
    characters = [
        StoryEntry(kind="character", name=person.name, entry_id=person.character_id,
                   at_scene=room.name,
                   status="present", detail=(
                       "She delivered the letter." if last_table and item_name_key(person.name) == "courier"
                       else person.description
                   ))
        for person in room.characters
    ]
    if not last_table:
        return Story(scene=room.name, entries=[
            *characters,
            *(StoryEntry(kind="object", name=item.name, entry_id=item.item_id,
                         at_scene=room.name,
                         location=item.description if 0 < len(item.description) <= 96 else None)
              for item in room.available_items()),
            *(StoryEntry(kind="fact", name=point) for point in dict.fromkeys(
                point[:96].strip() for point in room.visible_points() if point.strip()
            )),
        ])

    # Keep preset identities stable when reopening older saves.
    letter = StoryEntry(kind="object", name="Letter", status="sealed", location="on the table",
                        at_scene=room.name,
                        entry_id=uuid5(NAMESPACE_URL, "lichen:last_table:letter"))
    question = StoryEntry(kind="fact", name="Open question: Who is following the courier?",
                          entry_id=uuid5(NAMESPACE_URL, "lichen:last_table:courier_question"))
    return Story(scene=room.name, entries=[*characters, letter, question])
