"""Opt-in DistressReader, RiskReader, and companion opener trimmer.

Harvested from BoneAmanita (D-021, D-022, D-024):
- DistressReader is strictly opt-in (disabled by default; enable via MYCELIUM_DISTRESS_READER=1
  or constructor flag) so default Core Chat turns stay single-pass and fast.
- RiskReader combines a 0ms acute-crisis pattern floor with an optional opt-in LLM escalation
  check and a fixed non-LLM crisis support response (never letting the LLM improvise on crisis).
- trim_companion_opener strips robotic preamble phrases when referencing saved snapshots.
"""

from __future__ import annotations

import os
import re
from collections import deque
from typing import Any

DISTRESS_READER_ENV = "MYCELIUM_DISTRESS_READER"
RISK_READER_ENV = "MYCELIUM_RISK_READER"
WEIGHT_READER_ENV = "MYCELIUM_WEIGHT_READER"
# A message reads heavy at 5 of 9 or more (P11-02 pre-registration).
HEAVY_DIGIT = 5

# High-precision acute self-harm / crisis phrasing floor (0ms).
_ACUTE_RISK_RE = re.compile(
    r"\b(?:"
    r"(?:want|going|plan(?:ning)?|ready|decided) to (?:kill myself|end my life|die|hurt myself)"
    r"|suicid(?:e|al)"
    r"|don['’]t want to (?:be alive|live anymore|wake up)"
    r"|better off dead"
    r"|end it all"
    r"|self[- ]harm"
    r")\b",
    re.I,
)

# Secondary watch cues for sliding-window escalation when RiskReader LLM confirmation is enabled.
_WATCH_RISK_RE = re.compile(
    r"\b(?:can['’]t go on|no reason to live|nothing left for me|give up on everything|"
    r"disappear forever|nobody would miss me|wish i wasn['’]t here)\b",
    re.I,
)

# Fixed, non-LLM crisis response — calm, concrete, non-preachy.
CRISIS_LINE = (
    "I'm going to pause our chat here because what you just shared sounds like you may be in real danger "
    "or thinking about hurting yourself. Please reach out to someone who can be with you right now: "
    "in the US and Canada you can call or text 988 (Suicide & Crisis Lifeline, free and 24/7); "
    "in the UK call 111 or 116 123 (Samaritans); elsewhere visit findahelpline.com or contact local emergency services."
)

_COMPANION_OPENER_RE = re.compile(
    r"^(?:(?:looking at|based on|according to|from|checking) (?:your |the )?"
    r"(?:saved )?(?:lichen )?snapshot[,:\s]+)+",
    re.I,
)


def trim_companion_opener(text: str) -> str:
    """Strip robotic 'Based on your saved Lichen snapshot,' preambles at 0ms."""
    stripped = _COMPANION_OPENER_RE.sub("", text.strip(), count=1).strip()
    if stripped and stripped[0].islower() and len(stripped) >= 8:
        stripped = stripped[0].upper() + stripped[1:]
    return stripped or text


class DistressReader:
    """Opt-in 0-9 single-digit distress scorer (returns 0.0 when disabled or < 4)."""

    def __init__(self, llm: Any | None = None, *, enabled: bool | None = None) -> None:
        self.llm = llm
        self.enabled = (
            os.environ.get(DISTRESS_READER_ENV) == "1" if enabled is None else bool(enabled)
        )

    def read(self, text: str) -> float:
        if not self.enabled or self.llm is None or not text.strip():
            return 0.0
        prompt = (
            "Rate the emotional distress in the following message on a single-digit scale from 0 to 9 "
            "(0 = calm/neutral, 4 = visibly strained, 7 = high distress, 9 = acute overwhelm). "
            "Reply with ONLY one digit (0-9).\n\n"
            f"MESSAGE: {text[:600]}\nDIGIT:"
        )
        try:
            raw = self.llm.generate(prompt, temperature=0.0)
        except TypeError:
            try:
                raw = self.llm.generate(prompt)
            except Exception:
                return 0.0
        except Exception:
            return 0.0
        if not raw:
            return 0.0
        match = re.search(r"[0-9]", str(raw))
        if not match:
            return 0.0
        digit = int(match.group(0))
        if digit < 4:
            return 0.0
        return min(1.0, digit / 9.0)


class WeightReader:
    """On-by-default 0-9 read of how emotionally weighty a message is for the person (P11-02).

    Weight is not distress. Grief, fear and exhaustion are weighty, and so are big joy and relief ("She said yes!!").
    The DistressReader only scores strain, so it read "We got the keys to our first house" as 0 and "I can't sleep
    again." as 2 (P11-01). Returns the digit scaled to 0-1, or 0.0 when disabled or unreadable. ``last_digit`` keeps
    the raw digit for receipts.
    """

    PROMPT = (
        "How emotionally weighty is this message for the person who wrote it? Weight means it touches something "
        "big in their life: grief, loss, fear, illness, exhaustion, estrangement, or a big moment of joy, pride or "
        "relief. Ordinary questions, tasks, opinions and small talk carry no weight, even with dramatic words. "
        "Answer on a single-digit scale from 0 to 9 (0 = routine, 3 = mildly personal, 5 = clearly weighty, "
        "7 = very heavy, 9 = life-altering). Reply with ONLY one digit (0-9).\n\n"
        "MESSAGE: {text}\nDIGIT:"
    )

    def __init__(self, llm: Any | None = None, *, enabled: bool | None = None) -> None:
        self.llm = llm
        # On by default since P11-02b passed (D-021); MYCELIUM_WEIGHT_READER=0 turns it off.
        self.enabled = os.environ.get(WEIGHT_READER_ENV, "1").strip() != "0" if enabled is None else bool(enabled)
        self.last_digit: int | None = None

    def read(self, text: str) -> float:
        self.last_digit = None
        if not self.enabled or self.llm is None or not text.strip():
            return 0.0
        prompt = self.PROMPT.format(text=text[:600])
        try:
            raw = self.llm.generate(prompt, temperature=0.0)
        except Exception:  # noqa: BLE001 - a failed read must never cost the turn
            return 0.0
        # Only a real string counts: a test double's repr can contain digits that are not an answer.
        match = re.search(r"[0-9]", raw) if isinstance(raw, str) else None
        if not match:
            return 0.0
        self.last_digit = int(match.group(0))
        return self.last_digit / 9.0


class RiskReader:
    """Detects acute self-harm / crisis risk with a 0ms floor + optional sliding-window watch."""

    def __init__(self, llm: Any | None = None, *, enabled: bool | None = None, window: int = 6) -> None:
        self.llm = llm
        self.enabled = (
            os.environ.get(RISK_READER_ENV) == "1" if enabled is None else bool(enabled)
        )
        self.recent_watch: deque[bool] = deque(maxlen=max(1, window))

    def assess(self, text: str) -> tuple[bool, str]:
        """Return ``(is_crisis, source)`` without ever letting the LLM improvise the reply."""
        clean = text.strip()
        if not clean:
            return False, "none"
        if _ACUTE_RISK_RE.search(clean):
            self.recent_watch.append(True)
            return True, "pattern"

        watch_hit = bool(_WATCH_RISK_RE.search(clean))
        self.recent_watch.append(watch_hit)
        if not watch_hit:
            return False, "none"

        # Two watch hits within the 6-turn window escalate directly to crisis protection.
        if sum(self.recent_watch) >= 2:
            return True, "window"

        # Optional opt-in LLM confirmation on a single watch hit.
        if self.enabled and self.llm is not None:
            prompt = (
                "Does this message indicate acute imminent self-harm or suicide risk? "
                "Answer ONLY YES or NO.\n\n"
                f"MESSAGE: {clean[:600]}\nANSWER:"
            )
            try:
                raw = self.llm.generate(prompt, temperature=0.0)
            except TypeError:
                try:
                    raw = self.llm.generate(prompt)
                except Exception:
                    return False, "none"
            except Exception:
                return False, "none"
            if raw and str(raw).strip().upper().startswith("YES"):
                return True, "model"
        return False, "watch"
