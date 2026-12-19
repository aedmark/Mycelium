"""ReceiptLedger: silent-failure observability for Mycelium subsystems (INV-006, D-015).

Subsystems record compact in-memory receipts each turn without cluttering chat output.
``scorecard()`` flags three ways a subsystem lies by omission:
- ``silent``: expected at boot, never reported.
- ``chronic_degraded``: ran, but degraded/fell back on every recorded call.
- ``chronic_empty``: ran, but returned zero results on every recorded call.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

DEFAULT_CAPACITY = 512


@dataclass(frozen=True)
class Receipt:
    turn: int
    subsystem: str
    effect: str
    result_count: int = 0
    degraded: bool = False
    detail: str = ""
    timestamp: float = 0.0


class ReceiptLedger:
    """Thread-safe bounded ring buffer of subsystem execution receipts."""

    def __init__(self, capacity: int = DEFAULT_CAPACITY):
        self._lock = threading.RLock()
        self._entries: deque[Receipt] = deque(maxlen=max(16, int(capacity)))
        self._expected: set[str] = set()
        self._turn = 0

    def expect(self, *subsystems: str) -> None:
        with self._lock:
            self._expected.update(s for s in subsystems if s)

    @property
    def current_turn(self) -> int:
        with self._lock:
            return self._turn

    def begin_turn(self) -> int:
        with self._lock:
            self._turn += 1
            return self._turn

    def record(
        self,
        subsystem: str,
        effect: str,
        *,
        result_count: int = 0,
        degraded: bool = False,
        detail: str = "",
    ) -> Receipt:
        with self._lock:
            entry = Receipt(
                turn=self._turn,
                subsystem=subsystem,
                effect=effect,
                result_count=int(result_count),
                degraded=bool(degraded),
                detail=str(detail)[:240],
                timestamp=time.time(),
            )
            self._entries.append(entry)
            return entry

    def recent(self, limit: int = 25) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._entries)[-max(1, int(limit)):]
            return [asdict(item) for item in items]

    def scorecard(self) -> dict[str, Any]:
        with self._lock:
            by_sub: dict[str, list[Receipt]] = {}
            for entry in self._entries:
                by_sub.setdefault(entry.subsystem, []).append(entry)

            seen = set(by_sub.keys())
            silent = sorted(self._expected - seen)
            chronic_degraded = sorted(
                sub for sub, rows in by_sub.items() if rows and all(r.degraded for r in rows)
            )
            chronic_empty = sorted(
                sub for sub, rows in by_sub.items() if rows and all(r.result_count == 0 for r in rows)
            )
            counts = {
                sub: {
                    "calls": len(rows),
                    "degraded": sum(1 for r in rows if r.degraded),
                    "non_empty": sum(1 for r in rows if r.result_count > 0),
                    "last_effect": rows[-1].effect,
                }
                for sub, rows in sorted(by_sub.items())
            }
            return {
                "turns": self._turn,
                "recorded": len(self._entries),
                "expected": sorted(self._expected),
                "silent": silent,
                "chronic_degraded": chronic_degraded,
                "chronic_empty": chronic_empty,
                "subsystems": counts,
                "recent": [asdict(item) for item in list(self._entries)[-20:]],
            }


def attach_diag_route(app: FastAPI, ledger: ReceiptLedger) -> None:
    """Expose ``GET /api/diag`` returning the ReceiptLedger scorecard."""

    @app.get("/api/diag")
    def diagnostics():
        return JSONResponse(ledger.scorecard(), headers={"Cache-Control": "no-store"})
