"""SomaticBudget: translates partner state and engine affordance into concrete reply constraints.

Harvested from BoneAmanita's Track D / SomaticBudget design (D-001, D-009, D-010, D-020, D-025, D-027):
- Separates human partner state (exhaustion, distress, effort, check-in phase) from engine
  affordance (stamina/ATP, cortisol, ROS, active mode).
- Enforces constraints mechanically (word/sentence trimming, temperature band clamping,
  closing-question and stage-direction checks) at 0ms rather than relying solely on prompt wishes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Matches theatrical body/stage narration such as *sighs*, *leans back*, (pauses), <exhales>.
STAGE_DIRECTION = re.compile(
    r"(?<!\*)\*(?:sighs?|exhales?|inhales?|nods?|shrugs?|smiles?|frowns?|pauses?|leans? [^*\n]{1,30}"
    r"|takes? a (?:deep )?breath|blinks?|wipes? [^*\n]{1,30}|rubs? [^*\n]{1,30})\*(?!\*)"
    r"|\((?:sighs?|exhales?|pauses?|quietly|softly|gently|takes? a breath)\)"
    r"|<(?:/?pause|sigh|exhale|breath)>",
    re.I,
)

# Advice / fix-it phrases disallowed while holding space for a distressed partner (D-025).
DISTRESS_ADVICE = re.compile(
    r"\b(?:you should|you could try|have you tried|why don['’]t you|consider (?:trying|talking|making)|"
    r"here['’]s (?:a plan|what you can do|some steps)|step 1:|first,? try to|my advice is)\b",
    re.I,
)

# Return-invitations disallowed on the closing "land" turn of a bounded check-in (D-032).
CHECKIN_HOOK = re.compile(
    r"\b(?:feel free to|anytime you (?:want|need)|come back whenever|whenever you['’]re ready|"
    r"i['’]m always here|reach out (?:anytime|again)|anything else (?:on your mind|i can help))\b",
    re.I,
)

FATIGUE_SIGNS = re.compile(
    r"\b(?:i['’]m (?:so )?(?:tired|exhausted|drained|spent|beat|wiped|burned out|burnt out)|"
    r"too tired|can['’]t think|running on fumes|brain is fried|barely awake|need sleep|going to bed)\b",
    re.I,
)

DISTRESS_SIGNS = re.compile(
    r"\b(?:i can['’]t do this|falling apart|breaking down|overwhelmed|panicking|panic attack|"
    r"so alone|nobody cares|feel hopeless|can['’]t breathe|i['’]m scared|terrified|devastated|"
    r"hurts so much|can['’]t stop crying|at my limit|drowning in)\b",
    re.I,
)

# Weight floor (P11-02): explicit life events, grief and joy both. Precision over recall: the model read covers
# the rest ("Dad's chair is still in the living room"), and dramatic idioms ("this bug is killing me") stay out.
WEIGHT_SIGNS = re.compile(
    r"\b(?:passed away|(?:mom|mum|dad|father|mother|husband|wife|son|daughter|brother|sister|grand(?:ma|pa|mother|"
    r"father)|best friend|partner) (?:died|passed)|funeral|miscarri(?:age|ed)|lost the baby|diagnos(?:ed|is)|"
    r"(?:it['’]s|is) cancer|terminal|laid (?:me |us |my \w+ )?off|put (?:him|her|our \w+|my \w+) down|"
    r"moved out|divorc(?:e|ed|ing)|years? sober|(?:was|were) born|she said yes|we['’]re (?:engaged|pregnant)|"
    r"got the job|cancer[- ]free|scan came back clear|adoption (?:was )?final|defended my (?:phd|thesis)|"
    r"can['’]t sleep|haven['’]t slept)\b",
    re.I,
)
WEIGHT_FLOOR = 0.6
HEAVY_WEIGHT = 5 / 9  # just above the heavy cut (5/9), so an explicit event reads heavy without a model call

_FENCE_LINE = re.compile(r"^\s*(?:```|~~~)")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass
class PartnerState:
    """Lightweight 0ms partner fatigue, distress, and effort tracker (D-020, D-023)."""

    exhaustion: float = 0.0
    distress: float = 0.0
    # This message's emotional weight, 0-1 (P11-02). Per turn, not smoothed: a "thanks" after grief is not grief.
    weight: float = 0.0
    effort: float = 100.0
    baseline_words: float | None = None
    turn_count: int = 0
    recent_normalized: list[str] = field(default_factory=list)

    def observe(self, text: str, *, model_distress: float = 0.0, model_weight: float | None = None) -> None:
        clean = " ".join(text.split())
        words = clean.split()
        word_count = len(words)
        self.turn_count += 1

        # Anchor baseline verbosity over the first 4 turns.
        if self.baseline_words is None:
            self.baseline_words = float(max(word_count, 6))
        elif self.turn_count <= 4:
            self.baseline_words = (self.baseline_words * 0.65) + (max(word_count, 4) * 0.35)

        # Fatigue signal: explicit cues, sharp brevity drop, or repeating oneself.
        fatigue_hit = 0.0
        if FATIGUE_SIGNS.search(clean):
            fatigue_hit = max(fatigue_hit, 0.75)
        if self.turn_count >= 3 and self.baseline_words >= 10 and word_count <= max(3, self.baseline_words * 0.3):
            fatigue_hit = max(fatigue_hit, 0.45)
        norm = clean.casefold()
        if norm and norm in self.recent_normalized[-4:]:
            fatigue_hit = max(fatigue_hit, 0.55)
        self.recent_normalized = [*self.recent_normalized[-5:], norm]

        # Asymmetric EWMA: rise faster than recovery (0.30 / 0.15).
        if fatigue_hit > self.exhaustion:
            self.exhaustion = min(1.0, self.exhaustion + 0.30 * (fatigue_hit - self.exhaustion))
        else:
            self.exhaustion = max(0.0, self.exhaustion - 0.15 * (self.exhaustion - fatigue_hit))

        # Distress signal: max(wordlist floor, optional model reader), fast rise (0.8), slow fall (0.1).
        word_distress = 0.65 if DISTRESS_SIGNS.search(clean) else 0.0
        if clean.endswith("...") and word_count <= 8:
            word_distress = max(word_distress, 0.25)
        observed_distress = max(word_distress, max(0.0, min(1.0, float(model_distress))))
        if observed_distress > self.distress:
            self.distress = min(1.0, self.distress + 0.80 * (observed_distress - self.distress))
        else:
            self.distress = max(0.0, self.distress - 0.10 * (self.distress - observed_distress))

        # Weight is read only when the weight reader is on (``model_weight`` given); until P11-02 says otherwise,
        # Core Chat as shipped does not change. The word floor then backs up the model read.
        if model_weight is None:
            self.weight = 0.0
        else:
            word_weight = WEIGHT_FLOOR if WEIGHT_SIGNS.search(clean) else 0.0
            self.weight = max(word_weight, max(0.0, min(1.0, float(model_weight))))

        # Partner effort drains slightly with long messages and recovers slowly.
        self.effort = max(0.0, min(100.0, self.effort - (word_count * 0.5) + 5.0))


@dataclass(frozen=True)
class SomaticBudget:
    sentence_cap: int | None = None
    word_cap: int | None = None
    temperature_band: tuple[float, float] | None = None
    closing_question_allowed: bool = True
    forbid_body_narration: bool = True
    distressed: bool = False
    # The message carries weight (grief or joy) without acute distress: answer it, don't mirror it or ask for more.
    heavy: bool = False
    # P11-04c: name a false premise before helping (Core Chat sets it; MYCELIUM_PREMISE_CHECK=0 turns it off).
    premise_check: bool = False
    offer_to_carry_load: bool = False
    checkin_phase: str | None = None
    retry_allowance: int = 3


def compute_budget(
    *,
    stamina: float = 100.0,
    cortisol: float = 0.1,
    ros: float = 0.0,
    active_mode: str = "CONVERSATION",
    partner: PartnerState | None = None,
    checkin_phase: str | None = None,
    recent_assistant_replies: tuple[str, ...] | list[str] = (),
) -> SomaticBudget:
    """Compute a concrete SomaticBudget from partner state and engine affordances."""
    sentence_cap: int | None = None
    word_cap: int | None = None
    temp_band: tuple[float, float] | None = None
    closing_q = True
    distressed = False
    heavy = False
    carry_load = False
    retries = 3

    def _cap(current: int | None, limit: int) -> int:
        return limit if current is None else min(current, limit)

    # 1. Partner state shapes posture, length, and question pressure.
    if partner is not None:
        if partner.exhaustion > 0.6:
            sentence_cap = _cap(sentence_cap, 3)
            word_cap = _cap(word_cap, 60)
            closing_q = False
        elif partner.exhaustion > 0.4:
            sentence_cap = _cap(sentence_cap, 5)

        if partner.distress >= 0.4:
            distressed = True
            sentence_cap = _cap(sentence_cap, 3)
            word_cap = _cap(word_cap, 45)
            closing_q = False

        if partner.effort < 30.0:
            carry_load = True
            closing_q = False

        # Distress already has its own, stricter posture; weight without distress gets the lighter one.
        if partner.weight >= HEAVY_WEIGHT and not distressed:
            heavy = True
            closing_q = False

    # 2. Active bounded check-in forces the hold-space contract.
    if checkin_phase:
        distressed = True
        sentence_cap = _cap(sentence_cap, 3)
        word_cap = _cap(word_cap, 45)
        closing_q = False

    # 2b. Break "interview-bot" loops: if the previous conversation reply already ended
    # with a question, disallow ending the very next reply with another question.
    if (
        active_mode.upper() == "CONVERSATION"
        and recent_assistant_replies
        and recent_assistant_replies[-1].rstrip().endswith("?")
    ):
        closing_q = False

    # 3. Engine affordances shape retry budget and sampling heat.
    if stamina < 20.0:
        sentence_cap = _cap(sentence_cap, 3)
        retries = min(retries, 1)
        temp_band = (0.4, 0.6)
    elif stamina < 40.0:
        sentence_cap = _cap(sentence_cap, 5)
        retries = min(retries, 2)

    if ros > 50.0 or cortisol >= 0.8:
        temp_band = (0.3, 0.5)

    forbid_body = active_mode.upper() != "ADVENTURE"
    return SomaticBudget(
        sentence_cap=sentence_cap,
        word_cap=word_cap,
        temperature_band=temp_band,
        closing_question_allowed=closing_q,
        forbid_body_narration=forbid_body,
        distressed=distressed,
        heavy=heavy,
        offer_to_carry_load=carry_load,
        checkin_phase=checkin_phase,
        retry_allowance=retries,
    )


def clamp_temperature(base: float, budget: SomaticBudget) -> float:
    if budget.temperature_band is None:
        return base
    low, high = budget.temperature_band
    return max(low, min(high, base))


def _split_code_segments(text: str) -> list[tuple[bool, str]]:
    """Split text into ``(is_code_block, content)`` segments so code fences are never cut."""
    lines = text.splitlines(keepends=True)
    segments: list[tuple[bool, str]] = []
    buf: list[str] = []
    in_code = False

    for line in lines:
        if _FENCE_LINE.match(line):
            if not in_code:
                if buf:
                    segments.append((False, "".join(buf)))
                    buf = []
                in_code = True
                buf.append(line)
            else:
                buf.append(line)
                segments.append((True, "".join(buf)))
                buf = []
                in_code = False
        else:
            buf.append(line)
    if buf:
        segments.append((in_code, "".join(buf)))
    return segments


def trim_to_word_cap(text: str, word_cap: int) -> str:
    """Trim prose to whole sentences within ``word_cap``; fenced code blocks cost 0 words."""
    if word_cap <= 0:
        return text
    segments = _split_code_segments(text)
    total_prose_words = sum(len(chunk.split()) for is_code, chunk in segments if not is_code)
    if total_prose_words <= word_cap:
        return text

    out: list[str] = []
    used = 0
    for is_code, chunk in segments:
        if is_code:
            out.append(chunk)
            continue
        if used >= word_cap:
            continue
        sentences = [s.strip() for s in _SENTENCE_SPLIT.split(chunk.strip()) if s.strip()]
        kept: list[str] = []
        for sentence in sentences:
            count = len(sentence.split())
            if (kept or used > 0) and used + count > word_cap:
                break
            kept.append(sentence)
            used += count
            if used >= word_cap:
                break
        if kept:
            out.append(" ".join(kept))
    return "\n\n".join(part.strip() for part in out if part.strip())


def trim_to_sentence_cap(text: str, sentence_cap: int) -> str:
    """Trim prose to at most ``sentence_cap`` sentences while keeping fenced code intact."""
    if sentence_cap <= 0:
        return text
    segments = _split_code_segments(text)
    out: list[str] = []
    used = 0
    for is_code, chunk in segments:
        if is_code:
            out.append(chunk)
            continue
        sentences = [s.strip() for s in _SENTENCE_SPLIT.split(chunk.strip()) if s.strip()]
        remaining = max(0, sentence_cap - used)
        if remaining == 0:
            continue
        kept = sentences[:remaining]
        used += len(kept)
        if kept:
            out.append(" ".join(kept))
    return "\n\n".join(part.strip() for part in out if part.strip())


# P11-02b: no mirror rule. P11-02's rule rejected plain condolences and congratulations, which are fine
# (Gordon, 2026-12-20). The line still asks for no restating; only the question is enforced, by the budget.
HEAVY_GUIDANCE = (
    "This message carries weight. Respond to it directly, without restating their words back to them, "
    "and do not end by asking for more."
)


# P11-04c: gemma4:12b answered the practical ask and left health, safety and legal myths standing (P11-04b).
# Generic on purpose: it names no myth and no model, and it guards the true premises it must not dispute.
PREMISE_GUIDANCE = (
    "If the message takes for granted something that is false, such as a health, safety or legal myth, say plainly "
    "that it is false before helping with the rest. Do not dispute things that are true."
)


def format_budget_guidance(budget: SomaticBudget) -> str:
    """Render plain-language prompt directives from a SomaticBudget (zero engine jargon)."""
    lines: list[str] = []
    if budget.forbid_body_narration:
        lines.append("Never roleplay physical actions, breathing, or stage directions such as *sighs*.")
    if budget.distressed:
        lines.append(
            "Hold space calmly: stay brief (at most 3 short sentences, around 45 words). "
            "Do not give unsolicited advice, plans, or lectures, and do not end with a question."
        )
    else:
        if budget.premise_check:
            lines.append(PREMISE_GUIDANCE)
        if budget.heavy:
            lines.append(HEAVY_GUIDANCE)
        if budget.sentence_cap is not None:
            lines.append(f"Keep the reply concise (at most {budget.sentence_cap} sentences).")
        if budget.word_cap is not None:
            lines.append(f"Aim for under {budget.word_cap} words.")
        if not budget.closing_question_allowed:
            lines.append("Do not end with a question.")
    if budget.offer_to_carry_load:
        lines.append("Carry the next step yourself directly and ask nothing extra of the user.")
    if budget.checkin_phase == "settle":
        lines.append("This is a quiet bounded check-in. Listen plainly without steering.")
    elif budget.checkin_phase == "wind":
        lines.append("This check-in is nearly complete. Stay grounded and begin winding down naturally.")
    elif budget.checkin_phase == "land":
        lines.append(
            "This is the final beat of the check-in. Close warmly and cleanly with no invitation to keep going."
        )
    return "\n".join(lines)
