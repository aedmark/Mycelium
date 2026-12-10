"""An abandoned /confirm leaves the workspace as it found it (P9-01, step 5).

Before step 5, a /confirm that outlived its turn lease restored Spore's vitals but left the patched file
on disk. These tests pin every point at which the lease can expire.
"""

from __future__ import annotations

import json
import threading
from unittest.mock import Mock

import pytest

from mycelium.turn_guard import TurnTimeout
from spore.engine import SporeEngine
from spore.patches import VERIFY_CMD_ENV, PatchProposal, PatchStager
from spore.sandbox import WorkspaceSandbox

ORIGINAL = "def add(a, b):\n    return a - b\n"
PATCHED = "def add(a, b):\n    return a + b\n"


def _no_binary(*_args, **_kwargs):
    return None


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text(ORIGINAL, encoding="utf-8")
    return root


def _engine(repo, verify_fn=None) -> SporeEngine:
    eng = SporeEngine(db_path=":memory:", workspace=repo, verify_fn=verify_fn)
    eng.runner._which = _no_binary
    eng.llm = Mock()
    eng.llm.generate.return_value = json.dumps(
        {"path": "app.py", "old_text": "    return a - b", "new_text": "    return a + b", "rationale": "fix"}
    )
    eng.process_input("/read app.py")
    assert "[Patch Staged]" in eng.process_input("/patch fix add")
    return eng


def _app(repo) -> str:
    return (repo / "app.py").read_text(encoding="utf-8")


def test_abandoned_before_write_writes_nothing(repo):
    eng = _engine(repo)
    with pytest.raises(TurnTimeout):
        eng.process_input("/confirm", aborted=lambda: True)
    assert _app(repo) == ORIGINAL
    assert eng.stager.staged is not None


def test_abandoned_during_verify_restores_and_keeps_patch_staged(repo):
    gone = threading.Event()

    def verify_then_lose_lease(_root):
        gone.set()  # the lease expires while verification is still running
        return True, "1 passed"

    eng = _engine(repo, verify_fn=verify_then_lose_lease)
    with pytest.raises(TurnTimeout):
        eng.process_input("/confirm", aborted=gone.is_set)
    assert _app(repo) == ORIGINAL
    assert eng.stager.staged is not None

    # The next, un-abandoned /confirm starts from the same world and lands.
    assert "[Patch Applied]" in eng.process_input("/confirm")
    assert _app(repo) == PATCHED


def test_abandoned_after_apply_returns_is_reverted(repo):
    """The lease can expire after apply_staged succeeds but before the turn commits."""
    gone = threading.Event()
    eng = _engine(repo)
    real_apply = eng.stager.apply_staged

    def apply_then_lose_lease(aborted=None):
        result = real_apply(aborted=aborted)
        gone.set()
        return result

    eng.stager.apply_staged = apply_then_lose_lease
    with pytest.raises(TurnTimeout):
        eng.process_input("/confirm", aborted=gone.is_set)
    assert _app(repo) == ORIGINAL
    assert eng.stager.staged is not None
    assert "patch_reverted_abandoned" in json.dumps(eng.ledger.recent(), default=str)


def test_abandoned_slow_verify_command_is_killed_and_restored(repo, monkeypatch):
    (repo / "test_slow.py").write_text("import time\n\ndef test_slow():\n    time.sleep(60)\n", encoding="utf-8")
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q test_slow.py")
    eng = _engine(repo)
    gone = threading.Event()
    timer = threading.Timer(1.0, gone.set)
    timer.start()
    try:
        with pytest.raises(TurnTimeout):
            eng.process_input("/confirm", aborted=gone.is_set)
    finally:
        timer.cancel()
    assert _app(repo) == ORIGINAL
    assert eng.stager.staged is not None


def test_committed_apply_is_not_reverted_by_a_later_abandoned_turn(repo):
    eng = _engine(repo)
    assert "[Patch Applied]" in eng.process_input("/confirm")
    with pytest.raises(TurnTimeout):
        eng.process_input("/ls", aborted=lambda: True)
    assert _app(repo) == PATCHED
    assert eng.stager.staged is None


def test_revert_never_clobbers_a_later_edit(repo):
    stager = PatchStager(WorkspaceSandbox(repo))
    stager.stage(PatchProposal(path="app.py", old_text="return a - b", new_text="return a + b"))
    assert stager.apply_staged().applied
    edited = PATCHED + "# edited by hand after the apply\n"
    (repo / "app.py").write_text(edited, encoding="utf-8")
    assert stager.revert_applied() is False
    assert _app(repo) == edited
