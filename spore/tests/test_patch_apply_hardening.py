"""Hardened patch-set apply: whole-file swaps, kept permissions, mid-set failures, PARTIAL, /restore
(P9-02, step 7). Disk failures are injected by wrapping `spore.patches._atomic_write`."""

from __future__ import annotations

import errno
import json
import stat
from unittest.mock import Mock

import pytest

import spore.patches as patches
from mycelium.turn_guard import TurnTimeout
from spore.engine import SporeEngine
from spore.patches import VERIFY_CMD_ENV, PatchSetProposal, PatchStager
from spore.sandbox import WorkspaceSandbox

FILES = {
    "calc.py": "def add(a, b):\n    return a - b\n",
    "tests/test_calc.py": "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
    "util.py": "def double(x):\n    return add(x, x)\n",
}
RENAME_SET = {
    "edits": [
        {"path": "calc.py", "old_text": "def add(a, b):\n    return a - b", "new_text": "def plus(a, b):\n    return a + b"},
        {"path": "util.py", "old_text": "return add(x, x)", "new_text": "return plus(x, x)"},
        {"path": "tests/test_calc.py", "old_text": "from calc import add", "new_text": "from calc import plus"},
    ],
    "rationale": "rename",
}
# Files are written in path order: calc.py (1), tests/test_calc.py (2), util.py (3).


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    root = tmp_path / "repo"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _snapshot(repo) -> dict[str, bytes]:
    return {rel: (repo / rel).read_bytes() for rel in FILES}


def _leftover_temps(repo) -> list[str]:
    return [str(p) for p in repo.rglob("*.spore-tmp")]


class DiskFaults:
    """Fail chosen `_atomic_write` calls (1-based) with ENOSPC, or every call while `broken` is set."""

    def __init__(self, monkeypatch, fail_calls=()):
        self.real = patches._atomic_write
        self.calls = 0
        self.fail_calls = set(fail_calls)
        self.broken = False
        monkeypatch.setattr(patches, "_atomic_write", self)

    def __call__(self, target, data, mode):
        self.calls += 1
        if self.broken or self.calls in self.fail_calls:
            raise OSError(errno.ENOSPC, "No space left on device")
        return self.real(target, data, mode)


def _engine(repo, verify_fn=None) -> SporeEngine:
    eng = SporeEngine(db_path=":memory:", workspace=repo, verify_fn=verify_fn)
    eng.runner._which = lambda *a, **k: None
    eng.llm = Mock()
    eng.llm.generate.return_value = json.dumps(RENAME_SET)
    eng.process_input("/grep add")
    assert eng.process_input("/patch rename").startswith("[Patch Staged] 3 files")
    return eng


def test_executable_bit_survives_apply_and_rollback(repo):
    script = repo / "calc.py"
    script.chmod(0o755)
    stager = PatchStager(WorkspaceSandbox(repo))
    stager.stage(PatchSetProposal(**RENAME_SET))
    assert stager.apply_staged().applied
    assert stat.S_IMODE(script.stat().st_mode) == 0o755

    stager = PatchStager(WorkspaceSandbox(repo), verify_fn=lambda root: (False, "boom"))
    stager.stage(PatchSetProposal(edits=[{"path": "calc.py", "old_text": "a + b", "new_text": "a * b"}]))
    assert stager.apply_staged().rolled_back
    assert stat.S_IMODE(script.stat().st_mode) == 0o755
    assert _leftover_temps(repo) == []


def test_write_failure_mid_set_restores_earlier_files(repo, monkeypatch):
    before = _snapshot(repo)
    eng = _engine(repo)
    DiskFaults(monkeypatch, fail_calls={2})
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Set Aborted] Could not write 'tests/test_calc.py' (No space left on device)")
    assert "restored" in reply
    assert _snapshot(repo) == before
    assert eng.stager.staged is None and eng.stager.pending_restore == []
    assert _leftover_temps(repo) == []


def test_failed_rollback_is_partial_blocks_new_work_and_restore_recovers(repo, monkeypatch):
    before = _snapshot(repo)
    eng = _engine(repo)
    faults = DiskFaults(monkeypatch)

    # Write 1 (calc.py) lands, write 2 fails, then the disk stays full so calc.py cannot go back.
    def fail_from_second(target, data, mode):
        faults.calls += 1
        if faults.calls >= 2:
            raise OSError(errno.ENOSPC, "No space left on device")
        return faults.real(target, data, mode)

    monkeypatch.setattr(patches, "_atomic_write", fail_from_second)
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Set PARTIAL]")
    assert "calc.py (original sha256" in reply and "/restore" in reply
    assert (repo / "calc.py").read_bytes() != before["calc.py"]  # still patched
    assert eng.workspace_status()["pending_restore"] == ["calc.py"]
    assert "patch_partial" in json.dumps(eng.ledger.recent(), default=str)

    # Nothing new may be staged or applied on a half-restored workspace.
    assert "Send /restore first" in eng.process_input("/patch rename again")
    assert eng.stager.staged is None

    # Still full: /restore reports PARTIAL again and keeps the snapshot.
    assert eng.process_input("/restore").startswith("[Patch Set PARTIAL] Restore failed again.")
    assert eng.workspace_status()["pending_restore"] == ["calc.py"]

    # Space freed: /restore puts the original bytes back.
    monkeypatch.setattr(patches, "_atomic_write", faults.real)
    assert eng.process_input("/restore") == "[Patch Restored] Original bytes restored for calc.py."
    assert _snapshot(repo) == before
    assert eng.workspace_status()["pending_restore"] == []
    assert eng.process_input("/restore") == "[Sandbox] Nothing is waiting to be restored."
    assert _leftover_temps(repo) == []


def test_verify_failure_with_failed_rollback_is_partial(repo, monkeypatch):
    eng = _engine(repo, verify_fn=lambda root: (False, "1 failed"))
    faults = DiskFaults(monkeypatch)
    real = faults.real

    def writes_ok_then_restore_fails(target, data, mode):
        faults.calls += 1
        if faults.calls > 3:  # the three apply writes succeed; the first restore fails
            if target.name == "util.py":
                raise OSError(errno.EACCES, "Permission denied")
        return real(target, data, mode)

    monkeypatch.setattr(patches, "_atomic_write", writes_ok_then_restore_fails)
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Set PARTIAL] Verification failed, and the rollback did not finish.")
    assert "util.py" in reply and "Permission denied" in reply and "1 failed" in reply
    assert (repo / "calc.py").read_bytes() == FILES["calc.py"].encode()  # the others did go back
    assert eng.workspace_status()["pending_restore"] == ["util.py"]


def test_abandoned_turn_with_failed_rollback_leaves_a_visible_warning(repo, monkeypatch):
    gone = {"flag": False}

    def verify_then_lose_lease(_root):
        gone["flag"] = True
        return True, "ok"

    eng = _engine(repo, verify_fn=verify_then_lose_lease)
    faults = DiskFaults(monkeypatch)
    real = faults.real

    def restore_fails(target, data, mode):
        faults.calls += 1
        if faults.calls > 3:
            raise OSError(errno.EROFS, "Read-only file system")
        return real(target, data, mode)

    monkeypatch.setattr(patches, "_atomic_write", restore_fails)
    with pytest.raises(TurnTimeout):
        eng.process_input("/confirm", aborted=lambda: gone["flag"])
    assert sorted(eng.workspace_status()["pending_restore"]) == sorted(FILES)
    assert eng.stager.staged is None

    monkeypatch.setattr(patches, "_atomic_write", real)
    assert eng.process_input("/restore").startswith("[Patch Restored]")
    assert _snapshot(repo) == {rel: text.encode() for rel, text in FILES.items()}


def test_new_session_clears_nothing_it_should_not(repo):
    """reset_session discards a staged set but never touches the workspace."""
    eng = _engine(repo)
    eng.reset_session()
    assert eng.stager.staged is None
    assert _snapshot(repo) == {rel: text.encode() for rel, text in FILES.items()}
