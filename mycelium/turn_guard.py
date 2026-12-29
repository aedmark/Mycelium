"""Turn lifetime for the fruiting bodies.

A model call can outlive the request that asked for it. The guard leases the
engine to one worker at a time: the owner may commit, an abandoned owner may not,
and a late failure releases the lease without landing on the next reply.
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Callable, Iterator, Generic, TypeVar

T = TypeVar("T")

# One turn may retry a few drafts, so this bounds the whole turn rather than a
# single model call. A caller that waits longer has already given up.
DEFAULT_TURN_TIMEOUT = 180.0


class TurnBusy(Exception):
    """Another turn still owns the engine."""


class TurnTimeout(Exception):
    """The turn outlived its lease; its worker must not commit."""


class TurnGuard(Generic[T]):
    def __init__(self, timeout: float = DEFAULT_TURN_TIMEOUT):
        self.timeout = timeout
        self._owner = threading.Lock()
        self._abandoned = threading.Event()

    def run(self, work: Callable[[Callable[[], bool]], T]) -> T:
        if not self._owner.acquire(blocking=False):
            raise TurnBusy()
        abandoned = threading.Event()
        self._abandoned = abandoned
        outcome: list[T] = []
        failure: list[BaseException] = []

        def worker() -> None:
            try:
                outcome.append(work(abandoned.is_set))
            except BaseException as error:  # A late crash must not strand the lease.
                failure.append(error)
            finally:
                self._owner.release()

        thread = threading.Thread(target=worker, name="mycelium-turn", daemon=True)
        thread.start()
        thread.join(self.timeout)
        if thread.is_alive():
            # The caller stops waiting. The worker checks this flag before its
            # commit and restores the world it found instead of writing.
            abandoned.set()
            raise TurnTimeout()
        if failure:
            raise failure[0]
        return outcome[0]

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        """Hold the engine still for work that is not a turn, such as clearing it. Refuses while a turn runs."""
        if not self._owner.acquire(blocking=False):
            raise TurnBusy()
        try:
            yield
        finally:
            self._owner.release()

    @property
    def is_busy(self) -> bool:
        """Return True while a turn currently holds the lease."""
        return self._owner.locked()

    def wait_idle(self, timeout: float | None = None) -> bool:
        """Wait for a late worker to release the lease (tests and shutdown)."""
        if not self._owner.acquire(timeout=timeout):
            return False
        self._owner.release()
        return True
