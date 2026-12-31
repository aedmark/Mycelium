"""Bounded /checkin container for Core Chat.

Harvested from BoneAmanita's Track D check-in design (D-030 through D-034):
- Opens on `/checkin` or `/checkin <turns>` (default 10, clamped to 2..12).
- Runs a 3-phase arc: `settle` -> `wind` (penultimate turn) -> `land` (final turn).
- Keeps all check-in turns in an ephemeral in-memory buffer so nothing is persisted to
  SQLite automatically. After a normal close, `/checkin keep` explicitly appends the
  buffered turns to the persistent transcript.
- `/checkin forget` closes it and drops the buffer at once, keeping nothing.
- `end_for_risk()` closes the check-in immediately and discards any pending keep buffer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

DEFAULT_CHECKIN_TURNS = 10
MIN_CHECKIN_TURNS = 2
MAX_CHECKIN_TURNS = 12

_CHECKIN_CMD = re.compile(r"^/checkin(?:\s+(.*))?$", re.I)

OPENING_LINE_TEMPLATE = (
    "Checking in for {turns} turns. Nothing you say here is saved unless you ask to keep it at the end. "
    "Say what's on your mind, or send /checkin end whenever you want to stop."
)
CLOSING_LINE = (
    "That's the end of our check-in. Nothing was saved to your history—send /checkin keep if you want to keep it."
)
EARLY_CLOSE_LINE = (
    "Check-in closed. Nothing was saved to your history—send /checkin keep if you want to keep it."
)
FORGOTTEN_LINE = "Check-in closed and forgotten. Nothing was saved."
NOTHING_TO_KEEP_LINE = "There is no finished check-in waiting to be kept."
KEPT_LINE = "Saved the check-in exchanges into this chat."
ALREADY_ACTIVE_LINE = "A check-in is already open ({remaining} turns left). Send /checkin end to close it early."


@dataclass
class CheckInCommandResult:
    handled: bool
    reply: str = ""
    # Why nothing happened, for the paper trail, or "" when something did.
    refused: str = ""
    persist_exchanges: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class CheckInState:
    """Ephemeral bounded check-in state (lives in memory, never auto-persisted)."""

    active: bool = False
    total_turns: int = DEFAULT_CHECKIN_TURNS
    turns_taken: int = 0
    buffer: list[tuple[str, str]] = field(default_factory=list)
    pending_keep: list[tuple[str, str]] = field(default_factory=list)

    @property
    def remaining(self) -> int:
        if not self.active:
            return 0
        return max(0, self.total_turns - self.turns_taken)

    @property
    def phase(self) -> str | None:
        if not self.active:
            return None
        rem = self.remaining
        if rem <= 1:
            return "land"
        if rem == 2:
            return "wind"
        return "settle"

    @property
    def log(self) -> list[tuple[str, str]]:
        """What was said in the check-in that is open, or that waits to be kept or forgotten."""
        return self.buffer if self.active else self.pending_keep

    def status_payload(self) -> dict[str, object]:
        return {
            "active": self.active,
            "phase": self.phase,
            "turns_taken": self.turns_taken,
            "total_turns": self.total_turns if self.active else 0,
            "remaining": self.remaining,
            "log": self.log,
            "can_keep": bool(self.pending_keep) and not self.active,
        }

    def start(self, turns: int = DEFAULT_CHECKIN_TURNS) -> str:
        clamped = max(MIN_CHECKIN_TURNS, min(MAX_CHECKIN_TURNS, turns))
        self.active = True
        self.total_turns = clamped
        self.turns_taken = 0
        self.buffer = []
        self.pending_keep = []
        return OPENING_LINE_TEMPLATE.format(turns=clamped)

    @staticmethod
    def command_name(text: str) -> str | None:
        """What the paper trail calls this command. Anything else typed after it may be private, so it is left out."""
        match = _CHECKIN_CMD.match(text.strip())
        if not match:
            return None
        arg = (match.group(1) or "").strip().casefold()
        return f"/checkin {arg}" if arg in {"end", "stop", "close", "keep", "forget"} else "/checkin"

    def handle_command(self, text: str) -> CheckInCommandResult:
        """Intercept `/checkin [turns|end|stop|keep|forget]` commands before hitting the model."""
        match = _CHECKIN_CMD.match(text.strip())
        if not match:
            return CheckInCommandResult(handled=False)

        arg = (match.group(1) or "").strip().casefold()
        if arg in {"end", "stop", "close"}:
            if not self.active:
                return CheckInCommandResult(handled=True, reply="No check-in is currently open.", refused="No check-in was open.")
            self.active = False
            self.pending_keep = list(self.buffer)
            self.buffer = []
            return CheckInCommandResult(handled=True, reply=EARLY_CLOSE_LINE)

        if arg == "forget":
            if not self.active and not self.pending_keep:
                return CheckInCommandResult(handled=True, reply="No check-in is currently open.", refused="No check-in was open.")
            self.end_for_risk()
            return CheckInCommandResult(handled=True, reply=FORGOTTEN_LINE)

        if arg == "keep":
            if self.active:
                return CheckInCommandResult(
                    handled=True,
                    reply="Finish or close the check-in first (/checkin end), then send /checkin keep.",
                    refused="The check-in was still open.",
                )
            if not self.pending_keep:
                return CheckInCommandResult(handled=True, reply=NOTHING_TO_KEEP_LINE, refused="There was nothing to keep.")
            kept = list(self.pending_keep)
            self.pending_keep = []
            return CheckInCommandResult(handled=True, reply=KEPT_LINE, persist_exchanges=kept)

        if self.active:
            return CheckInCommandResult(
                handled=True,
                reply=ALREADY_ACTIVE_LINE.format(remaining=self.remaining),
                refused="A check-in was already open.",
            )

        turns = DEFAULT_CHECKIN_TURNS
        if arg:
            try:
                turns = int(arg)
            except ValueError:
                return CheckInCommandResult(
                    handled=True,
                    reply="Use /checkin [2-12], /checkin end, /checkin keep, or /checkin forget.",
                    refused="It did not say what to do.",
                )
        return CheckInCommandResult(handled=True, reply=self.start(turns))

    def record_turn(self, user_text: str, reply: str) -> str:
        """Record an ephemeral check-in exchange and append the calm closing notice on `land`."""
        self.buffer.append((user_text, reply))
        self.turns_taken += 1
        if self.turns_taken >= self.total_turns:
            self.active = False
            self.pending_keep = list(self.buffer)
            self.buffer = []
            return f"{reply}\n\n{CLOSING_LINE}"
        return reply

    def end_for_risk(self) -> None:
        """Terminate an active check-in on acute crisis risk and discard any keep buffer."""
        self.active = False
        self.buffer = []
        self.pending_keep = []
