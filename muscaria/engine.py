import json
import os
import random
import re
from copy import deepcopy
from typing import Sequence

import yaml

from mycelium.chat_intake import WITHHELD, has_credential
from mycelium.composer import (
    PromptComposer,
    ResponseValidator,
    clean_text,
)
from mycelium.config import (
    resolve_db_path,
    resolve_embed_host,
    resolve_llm_backend,
    resolve_model_settings,
)
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.llm import create_llm, offline_reply
from mycelium import motif_ledger
from mycelium.memory_zones import GLOBAL_SCOPE, MemoryEntry, MemoryZoneStore, format_sutras
from mycelium.physics import EnergyState, PhysicsPacket, SpatialState
from mycelium.generation import call_model, new_trace_buffer
from mycelium.paper_trail import Step
from mycelium.receipts import ReceiptLedger
from mycelium.reveal_codes import Prompt, SentPrompt, reveal
from mycelium.recall import format_recall, recalled_turns
from mycelium.somatic_budget import (
    clamp_temperature,
    compute_budget,
    trim_to_sentence_cap,
)
from mycelium.sprinkler import cue_in, parse_cues
from mycelium.store import HalcyonStore
from mycelium.turn_guard import TurnTimeout
from mycelium.vector_index import OllamaEmbedder

# A low tank shortens the answer; an empty tank stops work until the muse dozes.
LOW_STAMINA = 30.0
RESTED_STAMINA = 45.0
MAX_EXCHANGES = 6
# P11-03, on by default (D-023): "off" stops the juggle and its two short calls a turn (see mycelium/motif_ledger.py).
MOTIFS_ENV = "MUSCARIA_MOTIFS"
SESSION_KEY = "muscaria.session.v1"
# Its own record, because New Session clears the chat and must not make Muscaria forget each model's ruts (P11-05).
WELLS_KEY = "muscaria.gravity_wells.v1"
WELLS_SHOWN = 15
# Whether Morrie was told to stay away (P13-10). Its own record too, so a new session does not bring him back.
MORRIE_KEY = "muscaria.morrie.v1"
FACT_SCOPES = ("muscaria", GLOBAL_SCOPE)
PICTURE_KEY = "muscaria.pictures.v1."
IMAGE_PREFIX = re.compile(r"^\[(?:image|\d+ images) attached\]\s*")
REST_COMMANDS = {"/rest", "/recharge"}
LOW_STAMINA_HINT = (
    "\n[STAMINA] ATP is low. Offer one short image or idea in at most three sentences. "
    "Leave further variations and branches for a rested turn.\n"
)
EXHAUSTED = "[System] The creative spark fades. You are exhausted. (ATP = 0) Type /rest to recover."
DEFAULT_IMAGE_PROMPT = "Describe what you see and let it spark an idea."
# The saved chat holds only words about past pictures. Left labelled "[image attached]", they read as the picture in
# hand, and an old description can crowd out what the eye is seeing now.
PAST_PICTURE = "[an earlier, different picture that you can no longer see]"
PAST_DESCRIPTION = "(You described that earlier picture. The description is left out here because a new one is attached.)"
NEW_PICTURE = (
    "[PICTURE] The message below comes with a new picture, and it is the only one you can see. Look at it before "
    "answering and say only what it shows. If it is small or unclear, say what you can make out."
)


def held_facts(facts: Sequence[MemoryEntry]) -> str:
    """The note after the message for facts the person said hold for this piece (P13-10).

    It gives an order where the list above the chat only offers, because here nobody guessed: they were asked.
    It must say "whoever is in it": told only to keep to "I don't eat pork", the Muse served pork to everyone else.
    """
    if not facts:
        return ""
    listed = "\n".join(f"- {fact.content}" for fact in facts)
    return (f"(They saved this earlier, and say it holds for this piece too:\n{listed}\n"
            "So it is a rule for everything in the piece, whoever is in it. What it rules out does not appear at all, not even "
            "for someone else or to be turned down. Choose something else in its place. If it has nothing to do with this "
            "request, leave it out, and do not mention this note.)")


def past_pictures(exchanges: Sequence[tuple[str, str]], *, new_picture: bool) -> list[tuple[str, str]]:
    """The chat as the prompt should tell it: pictures from earlier turns are over, and never the one in hand."""
    told = []
    for user, reply in exchanges:
        if IMAGE_PREFIX.match(user):
            user = f"{PAST_PICTURE} {IMAGE_PREFIX.sub('', user)}".strip()
            reply = PAST_DESCRIPTION if new_picture else reply
        told.append((user, reply))
    return told

# Lightweight BoneAmanita-style steering micro-tags stripped cleanly before prompting.
_MICRO_TAG_RE = re.compile(r"\[!([rkls])\]", re.I)
_MICRO_TAG_HINTS: dict[str, str] = {
    "r": "Creative steering: riff boldly—offer 3 distinct, unexpected angles.",
    "k": "Creative steering: keep it tight—cut fluff and sharpen every sentence.",
    "l": "Creative steering: lean darker, stranger, and higher-contrast in imagery.",
    "s": "Creative steering: slow down and anchor in concrete sensory details.",
}


def steering_codes(text: str) -> str:
    """The steering letters in a message, each once, in the order given: ``"[!k] Shorter [!L]"`` is ``"kl"``."""
    return "".join(dict.fromkeys(code.lower() for code in _MICRO_TAG_RE.findall(text)))


def extract_steering_tags(text: str) -> tuple[str, list[str]]:
    """Strip inline `[!r]`, `[!k]`, `[!l]`, `[!s]` micro-tags and return `(clean_text, hints)`."""
    hints: list[str] = []
    seen: set[str] = set()

    def _collect(match: re.Match[str]) -> str:
        code = match.group(1).lower()
        if code not in seen and code in _MICRO_TAG_HINTS:
            seen.add(code)
            hints.append(_MICRO_TAG_HINTS[code])
        return ""

    cleaned = _MICRO_TAG_RE.sub(_collect, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return cleaned, hints


def _baseline_physics() -> PhysicsPacket:
    physics = PhysicsPacket.void_state()
    physics.energy.stamina = 100.0
    physics.energy.dopamine = 0.8   # Very high baseline inspiration
    physics.energy.cortisol = 0.05  # Low initial stress
    return physics


class MuscariaEngine:
    """
    The Creative Mode Fruiting Body.
    Wraps Mycelium biological processing with elevated neurochemistry,
    Halcyon session persistence, steering micro-tags, and multi-modal image prompts.
    """

    def __init__(self, db_path: str | None = None):
        print("[Muscaria] Booting Creative Mode...")
        self.db_path = (
            db_path
            if db_path is not None
            else str(resolve_db_path("muscaria.db", env_var="MUSCARIA_DB"))
        )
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

        print("[Muscaria] Lore loaded. Booting Mycelium Core...")

        self.lexicon = LinguisticAnalyzer(lex_data["VOCAB"], lex_data["LINGUISTICS"])
        self.physics = _baseline_physics()
        self.exchanges: list[tuple[str, str]] = []
        # Which turns were steered, as {turn: "kl"}, so the page can still say so after a reload. Never sent to the model.
        self.styles: dict[int, str] = {}
        # Worn images the person called fine in this piece (P13-05). They go with the piece; other chats still avoid them.
        self.fine: list[str] = []
        # What they said about a saved fact in this piece (P13-10): fact id -> "keep" to it, or "skip" it. Goes with the piece.
        self.here: dict[str, str] = {}

        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(self.db_path)
        self.memory_zones = MemoryZoneStore(self.store)
        model, think, host = resolve_model_settings(
            "muscaria", default_think=None
        )
        self.llm = create_llm(model, host, think, backend=resolve_llm_backend())
        if not model:
            print("[Muscaria] No model is set. Open the Hub to choose a default model, or set MYCELIUM_DEFAULT_MODEL.")
        self.embedder = OllamaEmbedder(host=resolve_embed_host(host))
        self.ledger = ReceiptLedger()
        self.ledger.expect("intake", "budget", "recall", "memory_zones", "validator")
        # Recent model calls, in memory only (P10-07 brings P10-00's receipts to Muscaria).
        self.generation_traces = new_trace_buffer()

        mode = os.environ.get(MOTIFS_ENV, "juggle").strip().lower()
        self.motif_mode = mode if mode in motif_ledger.MODES else "off"
        # In memory only: after a restart any pair may come first, which costs nothing.
        self.motif_rng = random.Random()
        self.motif_pair: tuple[str, str] | None = None
        self.wells = motif_ledger.GravityWells(self.store.get_record(WELLS_KEY))

        # The chat last cleared, for one undo. Held in memory only, so clearing leaves no copy on disk.
        self._cleared: tuple[
            list[tuple[str, str]], dict[int, str], list[str], dict[str, str], dict[int, list[str]], dict[str, int]
        ] | None = None
        # What the Muse was sent for the last reply (P13-04), also in memory only, and the same for a reply not yet kept.
        self.sent: SentPrompt | None = None
        self._sending: SentPrompt | None = None
        self._restore_session()
        print("[Muscaria] The Muse is Awake.\n")

    def reveal_codes(self) -> dict:
        """The prompt behind the last reply on the page, or no parts when there is none to show."""
        sent = self.sent
        if sent is not None and sent.turn != len(self.exchanges) - 1:
            sent = None
        facts = self.memory_zones.saved_ids(FACT_SCOPES) if sent is not None and sent.facts else ()
        shown = reveal(sent, saved_facts=facts)
        # The page may look while a reply is landing, and must not wipe the prompt that came with it.
        if shown["let_go"] and self.sent is sent:
            self.sent = None
        return shown

    def _restore_session(self) -> None:
        if self.db_path == ":memory:":
            return
        saved = self.store.get_record(SESSION_KEY)
        if not isinstance(saved, dict) or saved.get("version") != 1:
            return
        physics = saved.get("physics")
        if isinstance(physics, dict) and "energy" in physics and "space" in physics:
            self.physics = PhysicsPacket(
                EnergyState(**physics["energy"]),
                SpatialState(**physics["space"]),
            )
        raw_exchanges = saved.get("exchanges")
        if isinstance(raw_exchanges, list):
            self.exchanges = [
                (str(u), str(r))
                for pair in raw_exchanges
                if isinstance(pair, (list, tuple)) and len(pair) == 2
                for u, r in [pair]
            ]
        styles = saved.get("styles")
        if isinstance(styles, dict):
            self.styles = {int(turn): str(codes) for turn, codes in styles.items() if str(turn).isdecimal()}
        fine = saved.get("fine")
        if isinstance(fine, list):
            self.fine = [str(word) for word in fine]
        here = saved.get("here")
        if isinstance(here, dict):
            self.here = {str(fact): said for fact, said in here.items() if said in ("keep", "skip")}

    def _save_session(self) -> None:
        if self.db_path == ":memory:":
            return
        self.store.put_record(
            SESSION_KEY,
            {
                "version": 1,
                "exchanges": [list(pair) for pair in self.exchanges],
                "styles": {str(turn): codes for turn, codes in self.styles.items()},
                "fine": self.fine,
                "here": self.here,
                "physics": self.physics.to_dict(),
            },
        )

    def _save_pictures(self, images: Sequence[str] | None) -> None:
        """Keep a turn's pictures for the page to show again. The model is only ever sent the new ones."""
        kept = [img for img in (images or ()) if img]
        if kept and self.db_path != ":memory:":
            # One record a turn, so a long chat does not rewrite every picture on every message.
            self.store.put_record(f"{PICTURE_KEY}{len(self.exchanges) - 1}", kept)

    def pictures(self, turn: int) -> list[str]:
        """The base64 pictures sent with a turn; empty for text turns and for chats saved before pictures were kept."""
        if not 0 <= turn < len(self.exchanges) or not IMAGE_PREFIX.match(self.exchanges[turn][0]):
            return []
        saved = self.store.get_record(f"{PICTURE_KEY}{turn}")
        return [img for img in saved if isinstance(img, str)] if isinstance(saved, list) else []

    def clear_chat(self) -> bool:
        """Empty the conversation and its pictures. Vitals, saved facts and learned clichés stay."""
        with self.trail.step("Clear chat", scope="muscaria") as step:
            if not self.exchanges:
                step.refuse("There was nothing to clear.")
                return False
            return self._clear()

    def _clear(self) -> bool:
        pictures = {turn: kept for turn in range(len(self.exchanges)) if (kept := self.pictures(turn))}
        exchanges, self.exchanges = self.exchanges, []
        styles, self.styles = self.styles, {}
        fine, self.fine = self.fine, []
        here, self.here = self.here, {}
        self.sent = None
        self._save_session()
        self.store.delete_records(PICTURE_KEY)
        self._cleared = (exchanges, styles, fine, here, pictures, self.memory_zones.detach_turns("muscaria"))
        return True

    @property
    def can_undo_clear(self) -> bool:
        return self._cleared is not None and not self.exchanges

    def undo_clear(self) -> bool:
        """Bring back the chat last cleared, as long as nothing has been said since."""
        with self.trail.step("Undo clear", scope="muscaria") as step:
            if not self.can_undo_clear:
                step.refuse("There was no cleared chat to bring back.")
                return False
            return self._unclear()

    def _unclear(self) -> bool:
        self.exchanges, self.styles, self.fine, self.here, pictures, turns = self._cleared
        self._cleared = None
        for turn, kept in pictures.items():
            self.store.put_record(f"{PICTURE_KEY}{turn}", kept)
        self.memory_zones.attach_turns(turns)
        self._save_session()
        return True

    def reload(self) -> None:
        """Forget what is held in memory and read the database again, after a factory reset or a restore."""
        self.physics = _baseline_physics()
        self.exchanges = []
        self.styles = {}
        self.fine = []
        self.here = {}
        self.sent = None
        self._cleared = None
        self.wells = motif_ledger.GravityWells(self.store.get_record(WELLS_KEY))
        self._restore_session()

    def reset_session(self) -> None:
        """Start a fresh creative session and restore baseline vitals."""
        with self.trail.step("New session", scope="muscaria") as step:
            self._start_over(step)

    def _start_over(self, step: Step) -> None:
        self._cleared = None
        self.physics = _baseline_physics()
        self.exchanges = []
        self.styles = {}
        self.fine = []
        self.here = {}
        self.sent = None
        self.store.delete_records(PICTURE_KEY)
        self.memory_zones.purge_scope("muscaria", step)
        self._save_session()

    def process_input(
        self,
        text: str,
        aborted=None,
        *,
        images: Sequence[str] | None = None,
    ) -> str:
        with self.trail.step(*self._own_command(text, images), scope="muscaria") as step:
            return self._process(step, text, aborted, images)

    @property
    def trail(self):
        return self.memory_zones.trail

    @staticmethod
    def _own_command(text: str, images: Sequence[str] | None) -> tuple[str | None]:
        """The command to log here, if this is one of Muscaria's own. Those about facts are logged where facts are kept."""
        said = "" if any(images or ()) else " ".join(extract_steering_tags(clean_text(text))[0].casefold().split())
        if has_credential(text, in_story=True):
            return (None,)
        return ("/rest" if said.rstrip(" .!?") in REST_COMMANDS else said if said in ("/wells", "/wells clear") else None,)

    def _process(self, step: Step, text: str, aborted, images: Sequence[str] | None) -> str:
        before_physics = deepcopy(self.physics)
        before_exchanges = list(self.exchanges)
        try:
            reply, commit_exchange, persist = self._turn(text, step, images=images)
            sending, self._sending = self._sending, None
        except BaseException:
            # A crash during generation must not leave half a turn charged.
            self.physics = before_physics
            self.exchanges = before_exchanges
            raise
        if aborted is not None and aborted():
            # The caller stopped waiting, so neither draft nor chemistry lands.
            self.physics = before_physics
            self.exchanges = before_exchanges
            raise TurnTimeout()
        if commit_exchange is not None:
            self._learn_wells(*commit_exchange)
            if codes := steering_codes(text):
                self.styles[len(self.exchanges)] = codes
            self.exchanges.append(commit_exchange)
            self.sent = sending
            self._cleared = None
            self._save_pictures(images)
        if persist:
            self._save_session()
        return reply

    def _turn(
        self, text: str, step: Step, *, images: Sequence[str] | None = None
    ) -> tuple[str, tuple[str, str] | None, bool]:
        self.ledger.begin_turn()
        # A prompt is paid for by the reply it receives, so an empty tank is refused first.
        stamina_before = self.physics.energy.stamina
        # A character may say "the password is oak"; a real key never reaches the model, the page or the habits (INV-004).
        if has_credential(text, in_story=True):
            self.ledger.record("intake", "withheld", degraded=True, detail="credential_withheld")
            self.trail.withheld(None if any(images or ()) else MemoryZoneStore.command_name(clean_text(text), cues=True), scope="muscaria")
            return WITHHELD, None, False
        image_list = [img for img in (images or ()) if img]
        cleaned_raw = clean_text(text)
        stripped_text, steering_hints = extract_steering_tags(cleaned_raw)
        effective_text = stripped_text or (DEFAULT_IMAGE_PROMPT if image_list else "")
        self.ledger.record("intake", "ok", result_count=1, detail=f"tags={len(steering_hints)}")

        if not image_list and effective_text.casefold().rstrip(" .!?") in REST_COMMANDS:
            if stamina_before > LOW_STAMINA:
                step.refuse("The Muse was not tired.")
                return "[System] The muse is still awake. Save /rest for a low tank.", None, False
            # Rest moves ATP only. Inspiration and stress from the last turn stay as they were.
            self.physics.energy.stamina = RESTED_STAMINA
            return f"[System] The muse dozes. Stamina recovered to {RESTED_STAMINA:.0f}.", None, True

        if not image_list and (wells_reply := self._wells_command(effective_text)) is not None:
            return wells_reply, None, False

        if not image_list:
            mem_cmd = self.memory_zones.handle_command(
                effective_text,
                chat_scope="muscaria",
                exchanges=self.exchanges,
                llm=self.llm,
                embedder=self.embedder,
                cues=True,
            )
            if mem_cmd.handled:
                self.ledger.record("memory_zones", "command", result_count=len(mem_cmd.entries) or 1)
                away = mem_cmd.changed and effective_text.casefold().startswith("/cue") and not self.morrie_shown
                return mem_cmd.reply + (
                    "\nMorrie is hidden, so nobody will ask. Help > Morrie the Morel brings him back." if away else ""
                ), None, False

        if stamina_before <= 0.0:
            return EXHAUSTED, None, False

        # 1. Biological Processing via Mycelium
        vector = self.lexicon.vectorize(effective_text)

        # In Muscaria, dopamine increases with 'flow' (kinetic/poetic words)
        self.physics.apply_vector(vector)
        flow = vector.get("flow", 0.0)
        self.physics.energy.dopamine = min(1.0, self.physics.energy.dopamine + (flow * 0.1))

        told = past_pictures(self.exchanges, new_picture=bool(image_list))
        recalled = recalled_turns(
            told,
            effective_text,
            MAX_EXCHANGES,
            embedder=self.embedder,
            cortisol=self.physics.energy.cortisol,
        )
        # A fact they said holds here goes beside the message instead of in the list, and one they ruled out goes nowhere.
        held = [fact for fact in self._facts() if self.here.get(fact.id) == "keep"]
        sutras = self.memory_zones.recall(FACT_SCOPES, effective_text, embedder=self.embedder, skip=self.here)
        self.ledger.record(
            "memory_zones", "recalled" if sutras or held else "empty", result_count=len(sutras) + len(held), detail=f"held={len(held)}")
        recalled_text = Prompt.joined("\n\n", [
            ("facts", format_sutras(sutras)), ("recalled", format_recall(recalled) if recalled else ""),
        ]) or None
        self.ledger.record("recall", "queried", result_count=len(recalled))

        if image_list:
            prefix = "[image attached]" if len(image_list) == 1 else f"[{len(image_list)} images attached]"
            recorded_input = f"{prefix} {stripped_text}".strip()
        else:
            recorded_input = stripped_text or text

        motif_note = self._motif_note(effective_text, bool(image_list))
        steering_block = Prompt.joined("\n", [
            ("style", "\n".join(steering_hints)), ("motifs", motif_note), ("picture", NEW_PICTURE if image_list else ""),
        ]) or None
        max_retries = 3
        for attempt in range(max_retries):
            # Each rejection changes the stress and inspiration that shape the next draft.
            budget = compute_budget(
                stamina=stamina_before,
                cortisol=self.physics.energy.cortisol,
                active_mode="CREATIVE",
            )
            self.ledger.record("budget", "computed", result_count=1)
            state = self.physics.to_dict()
            prompt = self.composer.compose(
                effective_text,
                state["energy"],
                state["space"],
                "CREATIVE",
                history=told[-MAX_EXCHANGES:],
                recalled_context=recalled_text,
                scene_context=steering_block,
                budget=budget,
                sprinkled=held_facts(held),
            )
            if stamina_before <= LOW_STAMINA:
                prompt = Prompt.of([*prompt.parts, ("tired", LOW_STAMINA_HINT)])
            try:
                result = call_model(
                    self.llm, prompt, role="reply", temperature=clamp_temperature(0.8, budget), base_temperature=0.8,
                    images=image_list or None, ledger=self.ledger, traces=self.generation_traces,
                )
            except (OSError, ValueError, AttributeError):
                # Nothing reached the writer, so the turn is not charged.
                self.physics.energy.stamina = stamina_before
                self.ledger.record("validator", "model_unavailable", degraded=True)
                return offline_reply(self.llm, "[System] LLM offline."), None, False
            raw_response = result.text
            if not raw_response:
                self.physics.energy.stamina = stamina_before
                self.ledger.record("validator", "empty_reply", degraded=True)
                last_err = (getattr(self.llm, "last_error", None) or "").lower()
                if image_list and any(word in last_err for word in ("image", "vision", "multimodal", "unsupported", "400")):
                    return (
                        "[System] The active model could not process images. "
                        "Switch to a vision-capable model (such as gemma4:12b) in Tools > Model.",
                        None,
                        False,
                    )
                return offline_reply(self.llm, "[System] LLM offline."), None, False

            self._sending = SentPrompt.of(
                prompt, result, turn=len(self.exchanges), attempt=attempt, pictures=len(image_list),
                facts=[entry.id for entry in [*sutras, *held]],
            )
            repaired = self.validator.inline_repair(raw_response)
            if budget.sentence_cap is not None:
                repaired = trim_to_sentence_cap(repaired, budget.sentence_cap)

            try:
                self.validator.validate(repaired, budget=budget)
                self.ledger.record("validator", "accepted", result_count=1)
                return repaired, (recorded_input, repaired), True
            except ValueError as e:
                if attempt == max_retries - 1:
                    salvaged = self.validator.salvage(repaired, budget=budget)
                    if salvaged:
                        self.ledger.record("validator", "salvaged", result_count=1, degraded=True)
                        return salvaged, (recorded_input, salvaged), True
                self.physics.energy.cortisol = min(1.0, self.physics.energy.cortisol + 0.2)
                self.physics.energy.dopamine = max(0.0, self.physics.energy.dopamine - 0.1)
                if attempt == max_retries - 1:
                    # The firewall kept every draft: stress remains, the ATP charge does not.
                    self.physics.energy.stamina = stamina_before
                    self.ledger.record("validator", "rejected", degraded=True)
                    return f"[FIREWALL REJECTION]: {e}", None, True
        return offline_reply(self.llm, "[System] LLM offline."), None, False

    def _model_name(self) -> str:
        return str(getattr(self.llm, "model", None) or "unknown")

    def _learn_wells(self, recorded_input: str, reply: str) -> None:
        """Called only for a reply that was delivered: an abandoned draft wore nothing out."""
        if self.motif_mode == "off":
            return
        message = IMAGE_PREFIX.sub("", recorded_input)
        continues = motif_ledger.builds_on_earlier(message, self.exchanges[-MAX_EXCHANGES:])
        self.wells.learn(self._model_name(), message, reply, continues=continues)
        self._save_wells()

    def _save_wells(self) -> None:
        if self.db_path != ":memory:":
            self.store.put_record(WELLS_KEY, self.wells.to_dict())

    def _wells_command(self, text: str) -> str | None:
        """``/wells`` shows what this memory holds for the current model; ``/wells clear`` empties it for every model."""
        command = text.casefold().split()
        if command == ["/wells", "clear"]:
            self.wells = motif_ledger.GravityWells()
            self.fine = []
            self._save_wells()
            self._save_session()
            return "[System] The wells are filled in. Muscaria will learn each model's ruts afresh."
        if command != ["/wells"]:
            return None
        wells = self.wells.wells(self._model_name())
        chosen = "".join(
            f" {said}: {', '.join(map(motif_ledger.as_word, words))}."
            for said, words in (("You asked to avoid", self.wells.avoid), ("Fine in this piece", self.fine)) if words
        )
        if not wells:
            return f"[System] No wells yet for {self._model_name()}. They form as the same images keep coming back.{chosen}"
        more = f", and {len(wells) - WELLS_SHOWN} more" if len(wells) > WELLS_SHOWN else ""
        return (
            f"[System] {self._model_name()} keeps falling into: {', '.join(map(motif_ledger.as_word, wells[:WELLS_SHOWN]))}{more}. New replies steer around these. "
            "Use a word yourself to keep it, or /wells clear to start over."
            f"{chosen}"
        )

    def habits(self) -> dict:
        """The images this model keeps falling into and what the person said about each, with where they are on the page."""
        if self.motif_mode == "off":
            return {"on": False, "model": self._model_name(), "turns": [], "words": []}
        wells, avoid, fine = self.wells.wells(self._model_name()), list(self.wells.avoid), list(self.fine)
        words = list(dict.fromkeys([*wells, *avoid, *fine]))
        exchanges = list(self.exchanges)
        own = {*fine, *self.wells.asked_for(user for user, _ in exchanges)}
        turns = [
            motif_ledger.marked(IMAGE_PREFIX.sub("", user), reply, [w for w in words if w not in own])
            for user, reply in exchanges
        ]
        return {
            "on": True,
            "model": self._model_name(),
            "turns": turns,
            "words": [{"word": w, "shown": motif_ledger.as_word(w), "worn": w in wells, "avoid": w in avoid, "fine": w in fine} for w in words],
        }

    def choose_habit(self, word: str, choice: str) -> bool:
        """Keep what the person said about one image: ``avoid`` it everywhere, ``fine`` in this piece, or "" for neither.

        Only an image already on the list can be chosen, so nothing else is ever written into a prompt this way.
        """
        said = {"avoid": "Avoid a cliché", "fine": "Allow a cliché here", "": "Leave a cliché to the Muse"}[choice]
        with self.trail.step(said, scope="muscaria") as step:
            if all(word != known["word"] for known in self.habits()["words"]):
                step.refuse("It was no longer on the list.")
                return False
            return self._choose_habit(word, choice)

    def _choose_habit(self, word: str, choice: str) -> bool:
        # Fine here is about this piece alone, so it leaves a wish to avoid the image standing for the next one.
        if choice != "fine":
            self.wells.choose(word, avoid=choice == "avoid")
        self.fine = [w for w in self.fine if w != word] + ([word] if choice == "fine" else [])
        self._save_wells()
        self._save_session()
        return True

    def _facts(self) -> list[MemoryEntry]:
        return self.memory_zones.list_entries(FACT_SCOPES, limit=500)

    def _fact(self, fact_id: str) -> MemoryEntry | None:
        return next((fact for fact in self._facts() if fact.id == fact_id), None)

    def _cues(self, fact: MemoryEntry) -> tuple[str, ...]:
        tags = self.memory_zones.tags_for(fact)
        return tags.cues if tags else ()

    @property
    def morrie_shown(self) -> bool:
        return self.store.get_record(MORRIE_KEY) != "hidden"

    def show_morrie(self, shown: bool) -> None:
        self.store.put_record(MORRIE_KEY, "shown" if shown else "hidden")

    def facts(self) -> dict:
        """Every saved fact, the words that have Morrie ask about it, and what was said about it in this piece."""
        return {
            "morrie": self.morrie_shown,
            "facts": [
                {"id": fact.id, "fact": fact.content, "said": fact.pinned, "everywhere": fact.scope == GLOBAL_SCOPE,
                 "cues": list(self._cues(fact)), "here": self.here.get(fact.id, "")}
                for fact in self._facts()
            ],
        }

    def morrie_asks(self, text: str, passed: Sequence[str] = ()) -> dict | None:
        """The fact Morrie should ask about, given what is being typed, or None (P13-10).

        He speaks only at words the person tied to a fact themselves, and once a piece. No model is asked, and nothing
        typed is kept. ``passed`` holds facts he asked about and got no answer on.
        """
        if text.lstrip().startswith("/") or not self.morrie_shown:
            return None
        for fact in self._facts():
            if fact.id not in self.here and fact.id not in passed and (word := cue_in(self._cues(fact), text)):
                return {"id": fact.id, "fact": fact.content, "said": fact.pinned, "word": word}
        return None

    def choose_fact(self, fact_id: str, choice: str) -> bool:
        """``keep`` to a fact in this piece, ``skip`` it, or "" to leave it to the Muse as before."""
        if self._fact(fact_id) is None:
            return False
        self.here.pop(fact_id, None)
        if choice:
            self.here[fact_id] = choice
        self._save_session()
        return True

    def cue_fact(self, fact_id: str, words: str) -> bool:
        """Change the words that have Morrie ask about a fact. No words means he never does."""
        if has_credential(words):
            self.trail.withheld("/cue", scope="muscaria")
            raise ValueError("That looks like a password or key, so it was not saved.")
        with self.trail.step("/cue", scope="muscaria") as step:
            fact = self._fact(fact_id)
            if fact is None:
                step.refuse("No such fact.")
                return False
            self.memory_zones.set_cues(fact, parse_cues(words))
            self.memory_zones.told(step, "cued", fact)
            return True

    def forget_fact(self, fact_id: str) -> bool:
        with self.trail.step("/forget", scope="muscaria") as step:
            if self._fact(fact_id) is None:
                step.refuse("No such fact.")
                return False
            self.here.pop(fact_id, None)
            self._save_session()
            gone = self.memory_zones.forget(fact_id, allowed_scopes=FACT_SCOPES)
            if gone:
                step.fact("forgot", fact_id)
            return gone

    def _motif_note(self, message: str, has_images: bool) -> str:
        """The worn-out images this reply should leave alone (P11-03), or "" when the ledger is off or stands down."""
        if self.motif_mode == "off":
            return ""
        history = self.exchanges[-MAX_EXCHANGES:]
        if motif_ledger.builds_on_earlier(message, history):
            # "Tighten" must not take the cathedral out of the piece they asked to have a cathedral in.
            own = [*self.fine, *self.wells.asked_for(user for user, _ in history)]
            avoided = motif_ledger.worn_images(message, history, avoid=self.wells.avoid, fine=own)
            self.ledger.record(
                "motifs", "stood_down", result_count=len(avoided),
                detail="builds on earlier work" + (f" avoided={','.join(avoided)}" if avoided else ""),
            )
            return motif_ledger.guidance(avoided)
        lists: list[list[str]] = []
        # A forecast reads text only, so it cannot predict the clichés of an attached picture.
        if not has_images:
            self.motif_pair = motif_ledger.next_pair(self.motif_rng, self.motif_pair)
            lists = [
                motif_ledger.forecast(self.llm, message, way, ledger=self.ledger, traces=self.generation_traces)
                for way in self.motif_pair
            ]
        foreseen = motif_ledger.merge(*lists) if lists else []
        wells = self.wells.wells(self._model_name())
        worn = motif_ledger.worn_images(message, history, foreseen, wells, avoid=self.wells.avoid, fine=self.fine)
        self.ledger.record(
            "motifs", "juggled" if lists else "habits", result_count=len(worn), degraded=bool(lists) and not all(lists),
            detail=f"pair={'+'.join(self.motif_pair) if lists else 'none'} foreseen={len(foreseen)} wells={len(wells)} worn={','.join(worn)}",
        )
        return motif_ledger.guidance(worn)
