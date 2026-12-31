import json
import os
import re
import sqlite3
from collections import deque
from copy import deepcopy
from pathlib import Path

import yaml
from pydantic import ValidationError

from mycelium.chat_intake import WITHHELD, has_credential
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.physics import PhysicsPacket
from mycelium.composer import PromptComposer, ResponseValidator
from mycelium.generation import call_model, new_trace_buffer
from mycelium.paper_trail import PaperTrail, Step
from mycelium.receipts import ReceiptLedger
from mycelium.store import HalcyonStore
from mycelium.config import (
    resolve_db_path,
    resolve_embed_host,
    resolve_llm_backend,
    resolve_model_settings,
)
from mycelium.llm import create_llm, offline_reply
from mycelium.vector_index import OllamaEmbedder
from mycelium.turn_guard import TurnTimeout

from lichen.inventory import GordonKnot, Item, item_name_key
from lichen.cartographer import Cartographer, Room
from lichen.commands import ACCEPT_OFFER, DECLINE_OFFER, DIRECTIONS, CommandProcessor, StoryCustody
from lichen import checkpoint
from lichen.opening import PlayMode, preset_rooms
from lichen.premise import seed_room, seed_story
from lichen.story import STORY_PROMPT, STORY_SCHEMA, PendingIntent, Story, StoryTurn, player_narration, story_from_room
from lichen.story_observations import classify
from lichen.story_tags import extract_inline_tags
from lichen.story_context import RECALL_REQUEST, narrator_context
from lichen.story_objects import object_outcomes
from lichen.story_scenes import (
    SCENE_AUDIT_SCHEMA, SceneAudit, proposed_place, reconcile_scene, resolve_scene, scene_needs_review, settled_proposal,
    scene_review_prompt, stops_at_threshold, without_scene_heading,
)
from lichen.turn import (
    NARRATION_SCHEMA, OBSERVATION_SCHEMA, SOCIAL_PROMPT, SOCIAL_TURN_SCHEMA, TURN_SCHEMA,
    AdventureTurn, Character, NarrationDraft, PendingTransfer,
)

MAX_RECENT_EXCHANGES = 6
MAX_HISTORY_TEXT = 2_000
LOW_TABLE_STAMINA = 30.0
RESTED_TABLE_STAMINA = 45.0
HIGH_CORTISOL = 0.55
HIGH_DOPAMINE = 0.55
BASELINE_CORTISOL = 0.10
BASELINE_DOPAMINE = 0.10
MAX_DOPAMINE = 0.85
TENSION_PROSE = re.compile(
    r"\b(?:alarm|ambush|attack(?:s|ed|ing)?|blades?|chasing|coming through|cornered|"
    r"danger|draws? (?:a |his |her |their )?(?:blade|knife|sword|weapon)|footsteps|frantic|"
    r"overturn(?:s|ed|ing)?|panic|pursuers?|shatters?|shouting|threat(?:ens?)?|thud|urgency|urgent)\b",
    re.I,
)
PAUSE_PLAY = "Pause play"
# Answers that mean a command had nothing to do.
RESTED = "[System] The table has enough stamina to continue."
NO_BEAT = "[System] No pending story beat to review."
PAST_BEAT = "[System] Later turns already follow that beat."
NO_STORY = "[System] Only a Free Adventure has story beats to review. Here the map and your pockets keep the facts."
NOT_NOW = {RESTED, NO_BEAT, PAST_BEAT, NO_STORY}
GM_DIRECTION = re.compile(r"^(?:pause[.!]?\s+)?(?:gm|ooc)\s*:", re.I)
MOVEMENT = re.compile(r"^(?:i\s+)?(?:enter|explore|move|go|walk|head|step|cross|climb|descend)\s+", re.I)
OBSERVATION = re.compile(
    r"^(?:i\s+)?(?:look|peer|peek|examine|inspect|observe|study|listen|read)\b", re.I
)
ROOM_OVERVIEW = re.compile(r"^(?:i\s+)?look(?:\s+around(?: the room)?)?[.!]?$", re.I)
SOCIAL_ACTION = re.compile(r"^(?:i\s+)?(?:sit|chat|talk|greet|ask|thank)\b", re.I)
WORLD_ACTION = re.compile(
    r"\b(?:take|grab|carry|pick up|hand|give|accept|offer|open|unlock|go|walk|enter|leave)\b", re.I
)
HANDOFF_INTENT = re.compile(
    r"\b(?:accept|take|pick up|put on|wear|carry|grab|reach for|hand|hands|give|lend)\b", re.I
)
_OBSERVATION_STALL = re.compile(
    r"(?:would you like to|do you want to|shall i|want me to)\s+"
    r"(?:look closer|examine|inspect|read|open|check|describe)",
    re.I,
)


def _leaves_observation_pending(action: str, narration: str) -> bool:
    """Detect when a narrator stalls an explicit look/read/inspect action by asking permission."""
    if not OBSERVATION.match(action.strip()):
        return False
    return bool(_OBSERVATION_STALL.search(narration))


class UnresolvedTurn(Exception):
    """The current turn failed before a reply could be committed."""


def outward_passage(text: str, room: Room | None) -> str | None:
    # Following someone through a named door is the same crossing as an unnamed gap.
    if room is None or "?" in text or re.search(r"\b(?:not|never|avoid|without)\b", text, re.I) or not re.match(
        r"^(?:i\s+)?(?:move|go|exit|leave|step|climb|crawl|squeeze|try|attempt|walk|follow|chase|hurry|run)\b",
        text, re.I,
    ):
        return None
    match = re.search(
        r"\b(?:through|via) (?:the |an? )?(?:[\w’'-]+ )?"
        r"(doorway|door|gate|gateway|archway|hatch|stairwell|opening|gap|hole)\b",
        text, re.I,
    )
    if not match:
        return None
    feature = re.compile(r"\b" + match[1] + r"\b", re.I)
    labels = [point for point in room.visible_points() if feature.search(point.split(",")[0])]
    if len(labels) == 1 and not re.search(r"\b(?:blocked|sealed|locked|closed|barred|too narrow)\b", labels[0], re.I):
        return labels[0]
    return None


# Adapt BoneAmanita gate/recall.py's word overlap and recency ranking to saved dialogue.
READING_RECALL = re.compile(r"what did (?:the |that |my )?(.+?) (?:say|read)(?: again)?[?.!]*$", re.I)


def recall_reading(question: str, transcript: list[tuple[str, str]]) -> str | None:
    match = READING_RECALL.fullmatch(question)
    if not match:
        return None
    subject = set(re.findall(r"\w+", match[1].casefold())) - {"the", "a", "an"}
    if not subject:
        return None
    for turn in range(len(transcript) - 1, -1, -1):
        action, reply = transcript[turn]
        if not re.match(r"^(?:i )?(?:read|decipher)\b", action, re.I):
            continue
        if subject <= set(re.findall(r"\w+", action.casefold())):
            return f'When you wrote “{action}”, the recorded reply was:\n{reply}'
    return f"I couldn't find a recorded reading of {match[1]}."


class LichenEngine:
    """
    The Adventure Mode Fruiting Body.
    Wraps Mycelium biological processing with MUD mechanics and live Ollama.
    """
    def __init__(self, db_path: str | None = None, *, structured_turns: bool | None = None):
        print("[Lichen] Booting Adventure Mode...")
        self.lore_dir = os.path.join(os.path.dirname(__file__), "lore")
        
        # Load Localized Lore
        with open(os.path.join(self.lore_dir, "style_crimes.json")) as f:
            style_crimes = json.load(f)
        with open(os.path.join(self.lore_dir, "system_prompts.json")) as f:
            system_prompts = json.load(f)
        with open(os.path.join(self.lore_dir, "self_claims.yaml")) as f:
            self_claims = yaml.safe_load(f)
        with open(os.path.join(self.lore_dir, "lexicon.json")) as f:
            lex_data = json.load(f)
        system_prompts["STRUCTURED_ADVENTURE"] = (Path(self.lore_dir) / "structured_turn.txt").read_text()
        system_prompts["SOCIAL_ADVENTURE"] = SOCIAL_PROMPT
        system_prompts["FREE_ADVENTURE"] = STORY_PROMPT
        self.default_mode: PlayMode = "text" if (
            os.environ.get("LICHEN_STRUCTURED_TURNS") == "1" if structured_turns is None else structured_turns
        ) else "free"
            
        print("[Lichen] Lore loaded. Booting Mycelium Core...")
        
        self.lexicon = LinguisticAnalyzer(lex_data["VOCAB"], lex_data["LINGUISTICS"])
        self.physics = PhysicsPacket.void_state()
        self.physics.energy.stamina = 100.0
        
        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(
            db_path or str(resolve_db_path("lichen.db", env_var="LICHEN_DB"))
        )
        self.trail = PaperTrail(lambda: self.store)
        model, think, host = resolve_model_settings(
            "lichen", default_think=None
        )
        self.llm = create_llm(model, host, think, backend=resolve_llm_backend())
        if not model:
            print("[Lichen] No model is set. Open the Hub to choose a default model, or set MYCELIUM_DEFAULT_MODEL.")
        self.embedder = OllamaEmbedder(host=resolve_embed_host(host))
        self.ledger = ReceiptLedger()
        self.ledger.expect("intake", "validator", "inline_tags", "observations")
        # Recent model calls, in memory only (P10-07 brings P10-00's receipts to Lichen).
        self.generation_traces = new_trace_buffer()
        
        print("[Lichen] Booting MUD Mechanics...")
        
        self.reload()

        print("[Lichen] Stage Manager is Ready.\n")

    def reload(self) -> None:
        """Set the table again from the database: at boot, and after a factory reset or a restore."""
        self.reset_world()
        if saved := self.store.get_record(checkpoint.CHECKPOINT_KEY):
            checkpoint.restore(self, saved)
            if self.mode is None and (self.transcript or self.cartographer.current_room):
                self.mode = self.default_mode
                self.legacy_prose = self.mode == "free"
            current = checkpoint.capture(self)
            if saved.get("mode") != self.mode or saved.get("story") != current["story"]:
                self.store.put_record(checkpoint.CHECKPOINT_KEY, current)

    def reset_world(self):
        self.mode: PlayMode | None = None
        self.story: Story | None = None
        self.legacy_prose = False
        self.seeded_opening = False
        self.physics = PhysicsPacket.void_state()
        self.visible_from = 0
        self.inventory = GordonKnot(starters=["Compass", "Flask"])
        self.cartographer = Cartographer()
        self.cmd_processor = CommandProcessor(self.inventory, self.cartographer)
        
        self.transcript: list[tuple[str, str]] = []
        self.context_history: deque[tuple[str, str]] = deque(maxlen=MAX_RECENT_EXCHANGES)
        self.turn_receipts: dict[str, int] = {}

    @property
    def structured_turns(self) -> bool:
        return (self.mode or self.default_mode) == "text"

    @property
    def can_pause_play(self) -> bool:
        return self.physics.energy.stamina <= LOW_TABLE_STAMINA

    def start_adventure(self, mode: PlayMode, premise: str | None) -> None:
        before = checkpoint.capture(self)
        self.mode = mode
        try:
            if premise is None:
                rooms = preset_rooms(mode)
                for room in reversed(rooms):
                    self.cartographer.record_room(room)
                if mode == "text":
                    self.cartographer.confirm_traversal(rooms[0].slug, "EAST", rooms[1].slug)
                self.seeded_opening = True
                reply = f"## {rooms[0].name}\n\n{rooms[0].description}"
            else:
                reply = self._structured_turn(premise, opening_mode=mode)
            if mode == "text":
                # The draft decides the room, so the premise's own props and passages are
                # seeded after it and the player sees the scene that actually exists.
                if premise and seed_room(self.cartographer.get_room(self.cartographer.current_room), premise):
                    reply = self.cmd_processor.describe_room(
                        self.cartographer.get_room(self.cartographer.current_room)
                    )
            if mode == "free":
                room = self.cartographer.get_room(self.cartographer.current_room)
                self.story = story_from_room(room, last_table=self.seeded_opening)
                if premise:
                    # A premise prop becomes an addressable object, not only a note.
                    self.story = seed_story(self.story, premise)
            self._remember("" if premise is None else premise, reply)
            self.store.put_record(checkpoint.CHECKPOINT_KEY, checkpoint.capture(self))
        except (UnresolvedTurn, sqlite3.Error):
            checkpoint.restore(self, before)
            raise

    def _remember(self, message: str, reply: str) -> None:
        self.transcript.append((message, reply))
        self.context_history.append((message[:MAX_HISTORY_TEXT], reply[:MAX_HISTORY_TEXT]))

    def process_input(self, text: str, request_id: str | None = None, aborted=None) -> str:
        self.ledger.begin_turn()
        text = text.strip()
        if not text:
            self.ledger.record("intake", "empty", degraded=True)
            return "[System] Enter an adventure turn."
        # Adventure actions allow in-story puzzle passwords ("the password is oak") while still
        # blocking real API keys, PEM blocks, Luhn cards, SSNs, and high-entropy blobs.
        if has_credential(text, in_story=True):
            self.ledger.record("intake", "withheld", degraded=True, detail="credential_withheld")
            self.trail.withheld(self._command(text)[0], scope="lichen")
            return WITHHELD
        self.ledger.record("intake", "ok", result_count=1)
        if request_id is not None and request_id in self.turn_receipts:
            original, reply = self.transcript[self.turn_receipts[request_id]]
            return reply if text == original else "[System] That turn ID was already used for a different action."

        command, asked = self._command(text)
        with self.trail.step(command, asked=asked, scope="lichen") as step:
            return self._play(step, text, request_id, aborted)

    def _command(self, text: str) -> tuple[str | None, str]:
        """The command to log, if this is one, and what came with it. Everything else typed here is play."""
        head, _, rest = text.partition(" ")
        action = text.casefold().rstrip(" ?.!")
        if action in {PAUSE_PLAY.casefold(), "/pause"}:
            return "/pause", ""
        if action in {"/review", "/inventory"}:
            return action, ""
        # In a Free Adventure the narrator reads the rest, so there "/look" is a move in the story like any other.
        if self.story is None and head[:1] == "/" and head[1:].casefold() in {*self.cmd_processor.registry, *DIRECTIONS}:
            return head.casefold(), rest
        return None, ""

    def _play(self, step: Step, text: str, request_id: str | None, aborted) -> str:
        before = checkpoint.capture(self)
        try:
            reply = self._run_turn(text)
        except UnresolvedTurn as error:
            checkpoint.restore(self, before)
            step.fail("It could not be worked out, so nothing changed.")
            return str(error)
        except BaseException:
            # A crash during generation must not leave half a turn in memory.
            checkpoint.restore(self, before)
            raise
        if aborted is not None and aborted():
            # A caller that stopped waiting cannot leave a played turn behind,
            # and its draft must not reach the next prompt.
            checkpoint.restore(self, before)
            raise TurnTimeout()
        if reply in NOT_NOW:
            step.refuse(reply.removeprefix("[System] "))
        after = checkpoint.capture(self)
        if before != after:
            if self.mode is None:
                self.mode = self.default_mode
                self.legacy_prose = self.mode == "free"
                after = checkpoint.capture(self)
            if request_id is not None:
                if len(self.transcript) == len(before["transcript"]):
                    self._remember(text, reply)
                    after = checkpoint.capture(self)
                self.turn_receipts[request_id] = len(self.transcript) - 1
                after["turn_receipts"][request_id] = self.turn_receipts[request_id]
            try:
                checkpoint.verify_turn(before, after)
                self.store.put_record(checkpoint.CHECKPOINT_KEY, after)
            except checkpoint.InconsistentTurn as error:
                checkpoint.restore(self, before)
                print(f"[Lichen] Turn rolled back: {error}")
                step.fail("It did not fit the saved world, so it was undone.")
                return "[System] That turn conflicted with the saved world. You can try again."
            except sqlite3.Error as error:
                checkpoint.restore(self, before)
                print(f"[Lichen] Checkpoint write failed: {type(error).__name__}")
                step.fail("It could not be saved, so it was undone.")
                return "[System] Could not save this turn. Try again."
            if self.structured_turns:
                candidates = self.cmd_processor.untracked_mentions(reply)
                if candidates:
                    print(f"[Lichen] Unverified bold mentions: {json.dumps(candidates, ensure_ascii=False)}")
        return reply

    def _run_turn(self, text: str) -> str:
        if reply := self._direct_reply(text):
            self._remember(text, reply)
            return reply

        # The table can consult its story notes even when too tired for a new beat.
        if self.story is not None and RECALL_REQUEST.match(text):
            reply = self._free_turn(text)
            self._remember(text, reply)
            return reply
        if self.physics.energy.stamina <= 0.0:
            return "[System] The table is out of stamina. Choose Pause play to recover."

        # 1. Biological Processing
        pending = self.story.pending_intent if self.story else None
        previous_physics = deepcopy(self.physics) if self.story else None
        action_text = f"{pending.action}\n{text}" if pending and not RECALL_REQUEST.match(text) else text
        vector = self.lexicon.vectorize(action_text)
        self.physics.apply_vector(vector)
        
        if self.story is not None:
            reply = self._free_turn(text)
            if self.story.pending_intent and self.story.pending_intent is not pending:
                self.physics = previous_physics
            self._remember(text, reply)
            return reply

        if self.structured_turns:
            reply = self._structured_turn(text)
            self._remember(text, reply)
            return reply

        # Drafts see the same world facts until Lichen accepts and charts a room.
        scene = self.cmd_processor.scene()
        context = f"\n[SCENE]\n{json.dumps(scene, ensure_ascii=False)}\n"

        origin = self.cartographer.get_room(self.cartographer.current_room)
        passage = outward_passage(text, origin)
        if passage:
            context += f"\nThe player is crossing {passage} Describe the destination as a new structured room now. An empty exit list means no route has been charted yet."
        max_retries = 3
        for attempt in range(1, max_retries + 1):
            # Rebuild the prompt so rejection-induced cortisol can shape the next draft.
            state = self.physics.to_dict()
            prompt = self.composer.compose(
                text, state["energy"], state["space"], "ADVENTURE", history=self.context_history, include_vitals=False
            )
            prompt += "\n" + self._pacing_instruction() + context
            raw_response = call_model(
                self.llm, prompt, role="narration", temperature=0.7, base_temperature=0.7,
                ledger=self.ledger, traces=self.generation_traces, attempt=attempt - 1,
            ).text
            if not raw_response:
                return offline_reply(self.llm, "[System] LLM offline or timed out.")
                
            try:
                self.validator.validate(raw_response)
                if has_credential(raw_response, in_story=True):
                    raise ValueError("The draft appears to contain a credential.")
                raw_response = re.split(r"(?im)^\s*USER:\s*", raw_response, maxsplit=1)[0]
                if not raw_response.strip():
                    raise ValueError("The draft supplied only a player turn.")
                marker = r"\[\[OFFER:[^\]\r\n]*\]\]"
                offer = re.search(r"(?im)^\[\[OFFER: ([^\[\]\r\n]{1,96})\]\]\s*\Z", raw_response)
                if re.search(marker, raw_response, re.I):
                    raw_response = re.sub(marker, "", raw_response, flags=re.I).rstrip()
                if offer and offer[1].casefold() not in raw_response.casefold():
                    raise ValueError("The offered item must be named in the scene.")
                room = self.cartographer.read_room(raw_response)
                if passage and (room is None or room.slug == origin.slug):
                    if attempt < max_retries:
                        continue
                    return "The narrator could not chart the other side of the opening. You can try crossing again."
                if not passage and not self._room_matches_turn(text, room):
                    raise ValueError("The draft changed rooms without confirming the requested route.")
                break
            except ValueError as e:
                print(f"[Lichen] Firewall Block (Attempt {attempt}/{max_retries}): {e}")
                # Increase cortisol on rejection
                self.physics.energy.cortisol = min(1.0, self.physics.energy.cortisol + 0.1)
                if attempt == max_retries:
                    return f"[FIREWALL REJECTION]: {e}"
                    
        if room is not None:
            draft_exits = dict(room.exits)
            draft_points = list(room.points_of_interest)
            draft_labels = [item.name for item in room.items]
            recorded = self.cartographer.record_room(room, text)
            assert recorded is not None  # The accepted draft already matched the pending route.
            if passage and "OUT" not in origin.exits:
                self.cartographer.confirm_traversal(origin.slug, "OUT", recorded.slug)
            if (
                recorded.exits != draft_exits
                or [item.name for item in recorded.available_items()] != draft_labels
                or recorded.visible_points() != draft_points
                or recorded.visible_description() != recorded.description
            ):
                # The player sees the same exits and loose items that commands and export use.
                raw_response = self.cmd_processor.describe_room(recorded)
        if offer:
            name = offer[1].strip()
            if self.cmd_processor.explicitly_accepts(text, name):
                outcome = self.cmd_processor.accept_offer(name)
            else:
                outcome = self.cmd_processor.offer_item(name)
            raw_response += "\n\n" + outcome
        self._remember(text, raw_response)
        return raw_response

    def _direct_reply(self, text: str) -> str | None:
        action = text.casefold().rstrip(" ?.!")
        if action == "/review" and self.story is None and self.mode == "text":
            return NO_STORY
        if self.story is not None and action == "/review":
            turn = self.story.last_beat_turn
            if not turn or turn > len(self.transcript) or self.story.reviewed_turn == turn:
                return NO_BEAT
            if turn != len(self.transcript):
                return PAST_BEAT
            message, narration = self.transcript[turn - 1]
            try:
                self.story = classify(self.llm, self.story, message, narration,
                                      self.transcript[turn - 2] if turn > 1 else None, turn)
            except ValueError as error:
                raise UnresolvedTurn("[System] The continuity review could not be verified. Try again.") from error
            return "[System] Reviewed the last story beat."
        if action in {PAUSE_PLAY.casefold(), "/pause"}:
            if not self.can_pause_play:
                return RESTED
            self.physics.energy.stamina = RESTED_TABLE_STAMINA
            self.physics.energy.cortisol = max(
                BASELINE_CORTISOL, round(self.physics.energy.cortisol - 0.25, 2)
            )
            return "[System] The table takes a breather. Shared stamina has recovered."
        if self.story is None:
            return self.cmd_processor.execute(text) or recall_reading(text, self.transcript)
        if action in {
            "inventory", "/inventory", "check my pockets", "what am i carrying", "what do i have",
        }:
            return self._carried_summary()
        # Packing and placement use the typed rules in both modes; the narrator keeps
        # custody changes that are part of a scene beat.
        if command := StoryCustody(self.story, len(self.transcript) + 1, self.inventory.max_slots).execute(text):
            self.story, reply = command
            return reply
        return None

    def _carried_summary(self) -> str:
        names = []
        for entry in self.story.possessions:
            held = [item.name for item in self.story.contents(entry)]
            names.append(f"{entry.name} (holds {', '.join(held)})" if held else entry.name)
        return f"You're carrying {', '.join(names)}." if names else "You have no recorded possessions."

    def _pacing_instruction(self) -> str:
        if self.can_pause_play:
            parts = [
                "The table's shared stamina is low. Resolve the immediate action in at most two short sentences. "
                "Use one concrete detail and end with a consequence the player can act on. Leave extra threads for later.\n"
            ]
        else:
            parts = [
                "The table has room for a fuller beat. Resolve the player's action and let a consequential "
                "NPC response, discovery, or change in the scene unfold.\n"
            ]
        if self.physics.energy.cortisol >= HIGH_CORTISOL:
            parts.append(
                "Tension at the table is high. Tighten the pace: keep sentences crisp, foreground the immediate "
                "threat or time pressure, and leave the player a sharp decision.\n"
            )
        elif self.physics.energy.dopamine >= HIGH_DOPAMINE and not self.can_pause_play:
            parts.append(
                "Momentum is high after a real discovery. Let the world feel vivid and responsive: reward curiosity "
                "with a telling sensory detail or an opening worth pursuing.\n"
            )
        return "".join(parts)

    def _apply_story_biology(self, before: Story, after: Story, narration: str) -> None:
        """Let committed Free Adventure beats move shared cortisol and dopamine."""
        new_journal = after.journal[len(before.journal):]
        new_events = after.object_events[len(before.object_events):]

        has_threat = any(item.category == "clue" for item in new_journal) or bool(TENSION_PROSE.search(narration))
        if has_threat:
            self.physics.energy.cortisol = min(1.0, round(self.physics.energy.cortisol + 0.15, 2))
        else:
            self.physics.energy.cortisol = max(
                BASELINE_CORTISOL, round(self.physics.energy.cortisol - 0.05, 2)
            )

        before_known = {e.entry_id: e.known_as for e in before.entries if e.kind == "character" and e.known_as}
        after_known = {e.entry_id: e.known_as for e in after.entries if e.kind == "character" and e.known_as}
        discovered = (
            any(item.category == "document" for item in new_journal)
            or len(after_known) > len(before_known)
            or len(after.scenes) > len(before.scenes)
            or any(ev.field == "custody" and ev.after == "player" for ev in new_events)
        )
        if discovered:
            self.physics.energy.dopamine = min(MAX_DOPAMINE, round(self.physics.energy.dopamine + 0.20, 2))
        else:
            self.physics.energy.dopamine = max(
                BASELINE_DOPAMINE, round(self.physics.energy.dopamine - 0.05, 2)
            )

    def _free_turn(self, text: str) -> str:
        recalling = bool(RECALL_REQUEST.match(text))
        pending = self.story.pending_intent if not recalling else None
        action = f"{pending.action}\n{text}" if pending else text
        context, recent = narrator_context(
            self.story,
            self.transcript,
            action,
            cortisol=self.physics.energy.cortisol,
            embedder=self.embedder,
        )
        if recalling:
            context += (
                "This is a read-only recall request. Answer from the recorded notes and history. "
                "Do not narrate a new event, a player action, or the passage of time. "
                "Use the current scene origin with a null destination. Leave places, updates, and object_changes empty. "
                "Use null for clarification.\n"
            )
        else:
            context += self._pacing_instruction()
        if not recalling:
            if pending:
                context += (
                    "Pending player intent (JSON): "
                    f"{json.dumps({'action': pending.action[:1200], 'question': pending.question}, ensure_ascii=False)}\n"
                    "Use the latest player message to settle or replace this pending action. "
                    "Continue the same beat when the answer resolves it.\n"
                )
            if GM_DIRECTION.match(text):
                context += "The player's message is guidance to the GM. Keep it out of character dialogue.\n"
        correction = ""
        prev_reason: str | None = None
        for attempt in range(3):
            state = self.physics.to_dict()
            prompt = self.composer.compose(
                text, state["energy"], state["space"], "FREE_ADVENTURE",
                history=recent, include_vitals=False, scene_context=context + correction,
            )
            raw = call_model(
                self.llm, prompt, role="story", temperature=0.55, base_temperature=0.55, response_schema=STORY_SCHEMA,
                ledger=self.ledger, traces=self.generation_traces, attempt=attempt,
            ).text
            if not raw:
                raise UnresolvedTurn(offline_reply(self.llm, "[System] LLM offline or timed out."))
            try:
                if has_credential(raw, in_story=True):
                    raise ValueError("The draft appears to contain a credential.")
                draft = StoryTurn.model_validate_json(raw)
                draft.scene = settled_proposal(self.story, draft.scene)
                if draft.clarification:
                    if (recalling or draft.scene.destination or draft.updates
                            or draft.object_changes or draft.narration not in {None, "", draft.clarification}
                            or not draft.clarification.endswith("?")):
                        raise ValueError("Ask one intent question and leave the story, beat, and narration unchanged.")
                    resolve_scene(self.story, draft.scene, "", "", len(self.transcript) + 1)
                    self.story = self.story.model_copy(
                        update={"pending_intent": PendingIntent(action=pending.action if pending else text,
                                                               question=draft.clarification)}
                    )
                    return draft.clarification
                if not draft.narration:
                    raise ValueError("Write narration or ask a clarification.")
                raw_narration = without_scene_heading(player_narration(draft.narration))
                if draft.scene.destination:
                    raw_narration = without_scene_heading(
                        raw_narration, proposed_place(self.story, draft.scene.destination),
                    )
                turn_number = len(self.transcript) + 1
                clean_narration, inline_tags = extract_inline_tags(raw_narration, turn_number)
                draft.narration = clean_narration
                if not draft.narration:
                    raise ValueError("Describe what happens in the scene, beyond its heading.")
                self.validator.validate(draft.narration)
                if attempt == 0 and not recalling and _leaves_observation_pending(action, draft.narration):
                    raise ValueError(
                        "The player already inspected this. Describe what they actually find instead of asking whether to look closer."
                    )
                self.ledger.record("validator", "accepted", result_count=1)
                self.ledger.record("inline_tags", "parsed", result_count=len(inline_tags))
                if recalling:
                    if draft.scene.destination or draft.updates or draft.object_changes:
                        raise ValueError("Answer the recall request without advancing or changing the story.")
                    resolve_scene(self.story, draft.scene, "", "", turn_number)
                    return draft.narration
                witness_index = None
                reviewed_stay = False
                if stops_at_threshold(self.story, draft.scene, draft.narration):
                    draft.scene = draft.scene.model_copy(update={"destination": None, "companions": []})
                elif scene_needs_review(self.story, draft.scene, draft.narration):
                    review = call_model(
                        self.llm, scene_review_prompt(self.story, draft.scene, draft.narration), role="scene_review",
                        temperature=0, base_temperature=0, response_schema=SCENE_AUDIT_SCHEMA,
                        ledger=self.ledger, traces=self.generation_traces,
                    ).text
                    if not review:
                        raise ValueError("The location review could not settle where the player ends the turn.")
                    if has_credential(review):
                        raise ValueError("The scene review appears to contain a credential.")
                    try:
                        audit = SceneAudit.model_validate_json(review)
                    except ValidationError as error:
                        raise ValueError("Return an unambiguous scene transition grounded in the narration.") from error
                    draft.scene, witness_index = reconcile_scene(self.story, draft.scene, audit, draft.narration)
                    reviewed_stay = draft.scene.destination is None
                story = self.story.resolve(
                    draft, action, turn_number, witness_index=witness_index, inline_tags=inline_tags,
                    reviewed_stay=reviewed_stay,
                )
                if inline_tags:
                    summary = ", ".join(f"{tag.kind}:{tag.text[:40]}" for tag in inline_tags)
                    print(f"[Lichen] Inline tags (turn {turn_number}): {summary}")
            except ValueError as error:
                reason = "Return the requested story JSON." if isinstance(error, ValidationError) else str(error)
                print(f"[Lichen] Free Adventure draft {attempt + 1} rejected: {reason}")
                # Stop after 2 attempts if the model repeats the same failure; grant a 3rd attempt
                # only when attempt 2 fixed the first issue and hit a new, distinct constraint.
                if attempt == 1 and reason == prev_reason:
                    break
                prev_reason = reason
                correction += f"Correct the rejected draft. {reason}\n"
                continue
            try:
                story = classify(self.llm, story, action, draft.narration,
                                 self.context_history[-1] if self.context_history else None, len(self.transcript) + 1)
                self.ledger.record("observations", "classified", result_count=len(story.observations))
            except ValueError:
                # The narrator's validated world update can commit independently.
                # Leave reviewed_turn untouched so the player can recheck this beat.
                self.ledger.record("observations", "deferred", degraded=True)
                print("[Lichen] Continuity review deferred for the accepted turn.")
            transition = story.scene_events[-1] if len(story.scene_events) > len(self.story.scene_events) else None
            outcomes = object_outcomes(story.object_events[len(self.story.object_events):], story.entries, draft.narration)
            self._apply_story_biology(self.story, story, draft.narration)
            self.story = story
            narration = "\n\n".join([without_scene_heading(draft.narration, story.scene), *outcomes])
            return f"## {story.scene}\n\n{narration}" if transition else narration
        raise UnresolvedTurn("[System] The narrator couldn't continue from the saved story. You can try again.")

    def _structured_turn(self, text: str, *, opening_mode: PlayMode | None = None) -> str:
        scene = self.cmd_processor.scene()
        origin = self.cartographer.get_room(self.cartographer.current_room)
        passage = outward_passage(text, origin)
        context = f"\n[SCENE]\n{json.dumps(scene, ensure_ascii=False)}\n"
        context += self._pacing_instruction()
        recent_mentions = self.cmd_processor.untracked_mentions(
            "\n".join(reply for _, reply in self.context_history)
        )
        if recent_mentions:
            context += (
                "\nEarlier bold phrases without a matching record (unverified, may be emphasis): "
                f"{json.dumps(recent_mentions, ensure_ascii=False)}. If relevant here, register only "
                "entities actually established or revealed. Use characters for people and room "
                "data for items and places. Bold text gives no evidence of access or possession.\n"
            )
        route = self.cartographer.pending_exit
        if route and origin and route[1] in origin.uncharted_exits:
            context += f"\nThe player is following the uncharted exit {route[1]}. Name the destination.\n"
        elif origin is None and not route:
            context += "\nThis is the opening turn. Establish a room from the player's premise.\n"
            if opening_mode == "free":
                context += (
                    "Open an improvised story. In narration, show how the player's stated character "
                    "fits the scene and bring their stated situation or story hook into play. "
                    "Use one concrete setting detail and a situation already in motion. "
                    "Record the people present in characters. Leave the player's first action open.\n"
                )
            elif opening_mode == "text":
                context += (
                    "Put the complete opening in the room description. Register each object the "
                    "premise places here as an item and each passage it names as an exit. "
                    "Leave the player's first action open.\n"
                )
        observation = bool(OBSERVATION.match(text))
        social = bool(
            origin and not route and not passage
            and SOCIAL_ACTION.match(text) and not WORLD_ACTION.search(text)
        )
        if origin and observation and not ROOM_OVERVIEW.fullmatch(text):
            context += (
                "\nThis is an observation. In narration, focus on the feature the player "
                "examined or ask which one they mean. Save any discoveries in the room data. "
                "Leave handoff null.\n"
            )
        if social:
            steps = re.split(r"\s+(?:and|then)\s+(?=(?:i\s+)?(?:sit|chat|talk|greet|ask|thank)\b)", text, flags=re.I)
            context += (
                "\nResolve each part of the social action here. If the player already ordered "
                "something, have the character respond to that order. Use null for room and handoff. "
                "Record any character introductions.\n"
            )
            if len(steps) > 1:
                context += f"Resolve these player actions in order: {json.dumps(steps, ensure_ascii=False)}\n"
        if passage:
            context += f"Propose the new room reached by crossing this opening: {passage}\n"

        correction = ""
        schema = SOCIAL_TURN_SCHEMA if social else OBSERVATION_SCHEMA if observation else TURN_SCHEMA
        for attempt in range(2):
            state = self.physics.to_dict()
            prompt = self.composer.compose(
                text, state["energy"], state["space"],
                "SOCIAL_ADVENTURE" if social else "STRUCTURED_ADVENTURE",
                history=self.context_history, include_vitals=False, scene_context=context + correction,
            )
            reply_temperature = 0.35 if social else 0.7
            raw = call_model(
                self.llm, prompt, role="social" if social else "structured", temperature=reply_temperature,
                base_temperature=reply_temperature, response_schema=schema,
                ledger=self.ledger, traces=self.generation_traces, attempt=attempt,
            ).text
            if not raw:
                raise UnresolvedTurn(offline_reply(self.llm, "[System] LLM offline or timed out."))
            try:
                if schema is NARRATION_SCHEMA:
                    if has_credential(raw):
                        raise ValueError("The draft appears to contain a credential.")
                    narration = NarrationDraft.model_validate_json(raw).narration
                    self.validator.validate(narration)
                    return narration
                draft, room, transfer, characters = self._validate_turn(raw, text, origin, passage)
                if social and (room is not None or transfer is not None or draft.containers
                               or draft.placement is not None):
                    raise ValueError(
                        "Resolve this social action in place without a room change, handoff, packing, or placement."
                    )
                break
            except ValidationError as error:
                fields = {"narration", "room", "handoff", "characters"}
                problems = sorted({
                    f"{issue['loc'][0] if issue['loc'] and issue['loc'][0] in fields else 'response'}: {issue['type']}"
                    for issue in error.errors(include_input=False)
                })
                reason = ", ".join(problems)
                if social or (origin and observation and not route and not passage):
                    schema = NARRATION_SCHEMA
            except ValueError as error:
                reason = str(error)
                if social:
                    schema = NARRATION_SCHEMA
            print(f"[Lichen] Structured draft {attempt + 1} rejected: {reason}")
            correction = (
                "\nReturn only a JSON object with the narration field. Continue this interaction "
                "in place. Do not claim inventory changes or a move to a different room.\n"
                if schema is NARRATION_SCHEMA
                else f"\nThe previous proposal was rejected. Correct these validation errors: {reason}.\n"
            )
        else:
            raise UnresolvedTurn("[System] The narrator couldn't resolve this turn. You can try again.")

        # The inventory changes are committed only after the whole draft passed validation.
        changes = [*self._apply_containers(draft.containers), *self._apply_placement(draft.placement)]

        def with_changes(reply: str) -> str:
            return "\n\n".join([reply, *changes]) if changes else reply

        if room is not None:
            if (origin and room.slug != origin.slug and not passage and not route):
                named_routes = [direction for direction, target in origin.exits.items() if target == room.slug]
                if len(named_routes) == 1:
                    self.cartographer.pending_exit = (origin.slug, named_routes[0])
                    self.cartographer.current_room = room.slug
            recorded = self.cartographer.record_room(room, text)
            assert recorded is not None  # The proposed room already matched the pending route.
            if characters is not None:
                recorded.characters = characters
            if passage and origin and "OUT" not in origin.exits:
                self.cartographer.confirm_traversal(origin.slug, "OUT", recorded.slug)
            if origin is not recorded:
                self.cmd_processor.pending_transfer = None
            if opening_mode == "free":
                return with_changes(
                    f"## {recorded.name}\n\n{without_scene_heading(draft.narration, recorded.name)}"
                )
            if origin is not recorded or route:
                return with_changes(self.cmd_processor.describe_room(recorded))
            return with_changes(draft.narration)
        if origin and characters is not None:
            origin.characters = characters
        if transfer is not None:
            if self.cmd_processor.explicitly_accepts(text, transfer.item.name):
                self.cmd_processor.pending_transfer = None
                return with_changes(self.cmd_processor.accept_transfer(transfer))
            self.cmd_processor.pending_transfer = transfer
            return with_changes(f"Would you like to carry {transfer.item.name} as an item?")
        return with_changes(draft.narration)

    def _validate_turn(
        self, raw: str, text: str, origin: Room | None, passage: str | None
    ) -> tuple[AdventureTurn, Room | None, PendingTransfer | None, list[Character] | None]:
        if has_credential(raw):
            raise ValueError("The draft appears to contain a credential.")
        draft = AdventureTurn.decode(raw)
        self.validator.validate(draft.narration)
        self._check_containers(draft.containers)
        self._check_placement(draft.placement, origin)
        if draft.room and draft.handoff:
            raise ValueError("Resolve a room change and a handoff on separate turns.")
        if draft.room and draft.placement:
            raise ValueError("Resolve a room change and a placement on separate turns.")
        if draft.handoff and draft.placement:
            raise ValueError("Resolve a handoff and a placement on separate turns.")
        room = self.cartographer.proposed_room(draft.room) if draft.room else None
        if room:
            # Drafts sometimes lay the player's own things out in the room, which would leave two of each.
            room.items = [item for item in room.items if not self.inventory.has(item.name)]
        if passage and origin and (room is None or room.slug == origin.slug):
            raise ValueError("Describe the room on the other side of the opening.")
        if not passage and not self._room_matches_turn(text, room):
            raise ValueError("The draft must match the requested route and keep established locations.")
        if (origin and room and room.slug != origin.slug and not passage
                and not self.cartographer.pending_exit and room.slug not in origin.exits.values()):
            raise ValueError("Use an established exit or describe how to reach the route first.")
        if origin is None and room is None:
            raise ValueError("Provide the initial or requested destination room.")
        if origin and OBSERVATION.match(text) and not ROOM_OVERVIEW.fullmatch(text):
            if draft.containers or draft.placement:
                raise ValueError(
                    "Resolve packing or setting an item down in a normal action, not while examining a feature."
                )
            narration = " ".join(re.findall(r"\w+", draft.narration.casefold()))
            overview = self.cmd_processor.describe_room(origin)
            if any(narration == " ".join(re.findall(r"\w+", known.casefold()))
                   for known in (origin.visible_description(), overview)):
                raise ValueError("Describe the feature being examined and what a closer look reveals.")
        characters = None
        if draft.characters:
            destination = (self.cartographer.get_room(room.slug) or room) if room else origin
            try:
                characters = destination.with_character_updates(draft.characters)
            except ValueError as error:
                print(f"[Lichen] Skipping character updates: {error}")
        if draft.handoff:
            if origin is None:
                raise ValueError("The handoff needs a mapped location.")
            if OBSERVATION.match(text):
                raise ValueError("Describe the observation or clarify its target. Leave handoff null.")
            if text.casefold().strip(" .!?") in ACCEPT_OFFER | DECLINE_OFFER:
                raise ValueError("There is no pending handoff to answer. Continue the established dialogue.")
            if draft.handoff.new_item_name:
                name = item_name_key(draft.handoff.new_item_name)
                reference = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)
                mentioned = reference.search(text) or any(
                    reference.search(line) for exchange in self.context_history for line in exchange
                )
                if not mentioned:
                    raise ValueError("Introduce the object in the story before proposing a transfer.")
                if not HANDOFF_INTENT.search(text):
                    print("[Lichen] Skipping new item handoff without a transfer action.")
                    return draft, room, None, characters
            return draft, room, self.cmd_processor.prepare_transfer(origin, draft.handoff), characters
        return draft, room, None, characters

    def _container_change(self, change):
        """Resolve one proposed pack or unpack against the carried inventory."""
        container = next(
            (item for item in self.inventory.inventory if item.item_id == change.container_id), None
        )
        if container is None:
            raise ValueError("Use a container_id for a container the player carries.")
        if change.action == "pack":
            item = next(
                (item for item in self.inventory.inventory if item.item_id == change.item_id), None
            )
            if item is None:
                raise ValueError("Pack only an item_id the player currently carries.")
            if refusal := self.cmd_processor.pack_refusal(item, container):
                raise ValueError(refusal)
            return item, container
        item = next(
            (held for held in container.contents if held.item_id == change.item_id), None
        )
        if item is None:
            raise ValueError("Unpack only an item_id the container holds.")
        if refusal := self.cmd_processor.unpack_refusal(container, item):
            raise ValueError(refusal)
        return item, container

    def _placement_item(self, placement) -> Item:
        item = next(
            (carried for carried in self.inventory.inventory if carried.item_id == placement.item_id), None
        )
        if item is None:
            raise ValueError("Set down only an item_id the player carries.")
        return item

    def _check_placement(self, placement, origin: Room | None) -> None:
        if placement is None:
            return
        if origin is None:
            raise ValueError("Set an item down after the scene is mapped.")
        self._placement_item(placement)

    def _check_containers(self, changes) -> None:
        seen = set()
        for change in changes:
            marker = (change.action, change.item_id, change.container_id)
            if marker in seen:
                raise ValueError("Propose each container change once.")
            seen.add(marker)
            self._container_change(change)

    def _apply_containers(self, changes) -> list[str]:
        lines = []
        for change in changes:
            item, container = self._container_change(change)
            if change.action == "pack":
                self.cmd_processor.pack(item, container)
                lines.append(f"You pack {item.name} in {container.name}.")
            else:
                self.cmd_processor.unpack(item, container)
                lines.append(f"You take {item.name} from {container.name}.")
        return lines

    def _apply_placement(self, placement) -> list[str]:
        """Set a carried item down with the same custody rule as the typed command."""
        if placement is None:
            return []
        room = self.cartographer.get_room(self.cartographer.current_room)
        item = self._placement_item(placement)
        item.description = placement.placement
        self.inventory.inventory.remove(item)
        room.items.append(item)
        room.discovered_items.add(item_name_key(item.name))
        return [f"You set {item.name} down {placement.placement}."]

    def _room_matches_turn(self, text: str, room: Room | None) -> bool:
        current = self.cartographer.current_room
        if self.cartographer.pending_exit:
            origin, direction = self.cartographer.pending_exit
            if direction in self.cartographer.world_map[origin].uncharted_exits:
                return room is not None and room.slug != origin
            return room is not None and room.slug == current
        return room is None or not current or room.slug == current or bool(MOVEMENT.match(text))
