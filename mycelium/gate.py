"""StageArbiter: lean refusal / hold arbiter for Mycelium.

Harvested from BoneAmanita's StageManager (D-003, D-014, D-029):
- Mediates between competing pause/hold nominations (e.g. severe overload, repeated
  firewall stalls, acute safety) and speaking.
- Enforces MAX_CONSECUTIVE_HOLDS = 2 so the engine can never lock a user in a refusal loop.
- Enforces a 5-turn grace window after a hold clears so back-to-back nags do not stack.
- Enforces D-029: when partner distress >= 0.4, non-safety holds step aside so the engine
  stays present rather than refusing a distressed person.
"""

from __future__ import annotations

from dataclasses import dataclass

MAX_CONSECUTIVE_HOLDS = 2
GRACE_TURNS = 5

SILENCE_REASONS: dict[str, tuple[str, ...]] = {
    "overload": (
        "Let's pause for a beat—this thread is running hot, and a shorter prompt will get a cleaner answer.",
        "Holding here for a second so we don't spin in circles; give me the single piece you want next.",
    ),
    "firewall_stall": (
        "I couldn't land a clean draft on that pass—rephrase the core point and I'll answer plainly.",
        "That turn kept drifting into boilerplate; tell me the concrete part you want addressed.",
    ),
    "safety": (
        "I need to stop before taking that step.",
    ),
    "default": (
        "Let's pause here for a moment and take the next piece one step at a time.",
    ),
}


@dataclass(frozen=True)
class Nomination:
    gate: str
    reason: str
    magnitude: float = 0.5
    bypass_distress: bool = False


@dataclass(frozen=True)
class ArbiterDecision:
    action: str  # "SPEAK" | "HOLD"
    winner: Nomination | None = None
    message: str | None = None


class StageArbiter:
    """Bounded hold arbiter with consecutive-hold cap, grace window, and distress shield."""

    def __init__(
        self,
        *,
        max_consecutive_holds: int = MAX_CONSECUTIVE_HOLDS,
        grace_turns: int = GRACE_TURNS,
    ) -> None:
        self.max_consecutive_holds = max_consecutive_holds
        self.grace_turns = grace_turns
        self.consecutive_holds = 0
        self.grace_remaining = 0
        self._line_cursor = 0

    def _pick_line(self, gate: str) -> str:
        pool = SILENCE_REASONS.get(gate) or SILENCE_REASONS["default"]
        line = pool[self._line_cursor % len(pool)]
        self._line_cursor += 1
        return line

    def record_spoke(self) -> None:
        """Reset consecutive hold counter and tick down any post-hold grace window."""
        if self.consecutive_holds > 0:
            self.consecutive_holds = 0
            self.grace_remaining = self.grace_turns
        elif self.grace_remaining > 0:
            self.grace_remaining -= 1

    def negotiate(
        self,
        nominations: list[Nomination],
        *,
        distress: float = 0.0,
    ) -> ArbiterDecision:
        """Choose between SPEAK and HOLD given candidate nominations and partner distress."""
        if not nominations:
            self.record_spoke()
            return ArbiterDecision(action="SPEAK")

        # D-029: when the partner is distressed, only explicit safety/bypass nominations may hold.
        eligible = [
            nom for nom in nominations
            if nom.bypass_distress or distress < 0.4
        ]
        if not eligible:
            self.record_spoke()
            return ArbiterDecision(action="SPEAK")

        # Pick highest-magnitude nomination; safety/bypass breaks ties.
        winner = max(eligible, key=lambda n: (n.bypass_distress, n.magnitude))

        # Non-safety holds respect both the consecutive-hold cap and the post-hold grace window.
        if not winner.bypass_distress:
            if self.consecutive_holds >= self.max_consecutive_holds:
                self.record_spoke()
                return ArbiterDecision(action="SPEAK")
            if self.grace_remaining > 0:
                self.record_spoke()
                return ArbiterDecision(action="SPEAK")

        self.consecutive_holds += 1
        return ArbiterDecision(
            action="HOLD",
            winner=winner,
            message=winner.reason or self._pick_line(winner.gate),
        )
