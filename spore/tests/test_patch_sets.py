"""Multi-file patch sets: staging, anchor rule, combined diff, whole-set apply (P9-02, step 6)."""

from __future__ import annotations

import json
import threading
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from mycelium.turn_guard import TurnTimeout
from spore.engine import SporeEngine
from spore.patches import (
    MAX_EDITS,
    MAX_FILES,
    PATCH_SET_SCHEMA,
    VERIFY_CMD_ENV,
    FileEdit,
    PatchSetProposal,
    PatchStager,
    inspected_paths,
)
from spore.sandbox import SandboxViolation, WorkspaceSandbox

FILES = {
    "calc.py": "def add(a, b):\n    return a - b\n",
    "util.py": "def double(x):\n    return add(x, x)\n",
    "tests/test_calc.py": "from calc import add\n\ndef test_add():\n    assert add(2, 3) == 5\n",
}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    root = tmp_path / "repo"
    for rel, text in FILES.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (root / "blob.bin").write_bytes(b"\x00\x01binary")
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")
    (root / "escape.py").symlink_to(outside)
    return root


def _snapshot(repo) -> dict[str, bytes]:
    return {rel: (repo / rel).read_bytes() for rel in FILES}


RENAME_SET = {
    "edits": [
        {"path": "calc.py", "old_text": "def add(a, b):\n    return a - b", "new_text": "def plus(a, b):\n    return a + b"},
        {"path": "util.py", "old_text": "return add(x, x)", "new_text": "return plus(x, x)"},
        {"path": "tests/test_calc.py", "old_text": "from calc import add", "new_text": "from calc import plus"},
        {"path": "tests/test_calc.py", "old_text": "assert add(2, 3)", "new_text": "assert plus(2, 3)"},
    ],
    "rationale": "Rename add to plus and fix the operator",
}


def _engine(repo, proposal: dict, verify_fn=None) -> SporeEngine:
    eng = SporeEngine(db_path=":memory:", workspace=repo, verify_fn=verify_fn)
    eng.runner._which = lambda *a, **k: None
    eng.llm = Mock()
    eng.llm.generate.return_value = json.dumps(proposal)
    return eng


def _inspect_all(eng) -> None:
    eng.process_input("/read calc.py")
    eng.process_input("/read util.py")
    eng.process_input("/read tests/test_calc.py")


# --- Staging ---------------------------------------------------------------------------------------


def test_three_file_set_stages_with_zero_writes_and_one_combined_diff(repo):
    before = _snapshot(repo)
    eng = _engine(repo, RENAME_SET)
    _inspect_all(eng)
    reply = eng.process_input("/patch rename add to plus")

    assert reply.startswith("[Patch Staged] 3 files (calc.py, tests/test_calc.py, util.py)")
    assert "Rationale: Rename add to plus" in reply
    for header in ("+++ b/calc.py", "+++ b/tests/test_calc.py", "+++ b/util.py"):
        assert header in reply
    assert _snapshot(repo) == before

    status = eng.workspace_status()["staged_patch"]
    assert status["rel_path"] == "3 files"
    assert status["files"] == ["calc.py", "tests/test_calc.py", "util.py"]
    assert eng.llm.generate.call_args.kwargs["response_schema"] == PATCH_SET_SCHEMA


def test_legacy_single_object_still_stages(repo):
    eng = _engine(repo, {"path": "calc.py", "old_text": "a - b", "new_text": "a + b", "rationale": "fix"})
    eng.process_input("/read calc.py")
    reply = eng.process_input("/patch fix add")
    assert reply.startswith("[Patch Staged] calc.py\nRationale: fix")
    assert eng.workspace_status()["staged_patch"]["files"] == ["calc.py"]


def test_edits_to_one_file_apply_in_order(repo):
    stager = PatchStager(WorkspaceSandbox(repo))
    staged = stager.stage(PatchSetProposal(edits=[
        FileEdit(path="calc.py", old_text="a - b", new_text="a + b"),
        FileEdit(path="calc.py", old_text="return a + b", new_text="return (a + b)"),  # text the first edit made
    ]))
    assert len(staged.files) == 1 and staged.files[0].edit_count == 2
    assert "return (a + b)" in staged.files[0].updated_content


def test_second_edit_must_match_once_after_the_first(repo):
    stager = PatchStager(WorkspaceSandbox(repo))
    with pytest.raises(SandboxViolation, match="matched 2 times"):
        stager.stage(PatchSetProposal(edits=[
            FileEdit(path="calc.py", old_text="a - b", new_text="a - b  # a - b"),
            FileEdit(path="calc.py", old_text="a - b", new_text="a + b"),
        ]))


def test_edits_that_cancel_out_are_refused(repo):
    stager = PatchStager(WorkspaceSandbox(repo))
    with pytest.raises(SandboxViolation, match="cancel out"):
        stager.stage(PatchSetProposal(edits=[
            FileEdit(path="calc.py", old_text="a - b", new_text="a + b"),
            FileEdit(path="calc.py", old_text="a + b", new_text="a - b"),
        ]))


@pytest.mark.parametrize(
    ("bad_edit", "message"),
    [
        (FileEdit(path=".env", old_text="SECRET", new_text="X"), "Access denied"),
        (FileEdit(path="escape.py", old_text="x", new_text="y"), "outside the workspace"),
        (FileEdit(path="blob.bin", old_text="binary", new_text="text"), "binary"),
        (FileEdit(path="util.py", old_text="return", new_text="token = 'sk-" + "a" * 24 + "'"), "credential"),
        (FileEdit(path="util.py", old_text="not in the file", new_text="y"), "not found"),
    ],
)
def test_one_bad_edit_refuses_the_whole_set(repo, bad_edit, message):
    stager = PatchStager(WorkspaceSandbox(repo))
    with pytest.raises(SandboxViolation, match=message):
        stager.stage(PatchSetProposal(edits=[FileEdit(path="calc.py", old_text="a - b", new_text="a + b"), bad_edit]))
    assert stager.staged is None


def test_limits(repo):
    stager = PatchStager(WorkspaceSandbox(repo))
    for i in range(MAX_FILES + 1):
        (repo / f"m{i}.py").write_text("v = 0\n", encoding="utf-8")
    with pytest.raises(SandboxViolation, match=f"at most {MAX_FILES} files"):
        stager.stage(PatchSetProposal(edits=[
            FileEdit(path=f"m{i}.py", old_text="v = 0", new_text="v = 1") for i in range(MAX_FILES + 1)
        ]))

    with pytest.raises(ValidationError):
        PatchSetProposal(edits=[FileEdit(path="calc.py", old_text="a", new_text="b")] * (MAX_EDITS + 1))

    (repo / "big.py").write_text("x = 0\n", encoding="utf-8")
    with pytest.raises(SandboxViolation, match="combined diff"):
        stager.stage(PatchSetProposal(edits=[
            FileEdit(path="big.py", old_text="x = 0", new_text="\n".join(f"line_{n} = {n}" for n in range(2000)))
        ]))


# --- Anchor rule -----------------------------------------------------------------------------------


def test_patch_to_an_uninspected_file_is_refused(repo):
    eng = _engine(repo, RENAME_SET)
    eng.process_input("/read calc.py")  # util.py and the test were never shown to the model
    reply = eng.process_input("/patch rename add to plus")
    assert reply.startswith("[Sandbox Refused]") and "has not been inspected" in reply
    assert eng.stager.staged is None


def test_inspected_paths_follow_read_grep_and_diff_but_not_ls_or_test(repo):
    sb = WorkspaceSandbox(repo)
    sb.list_dir(".")
    sb.push_context("test", "[test pytest -q -> exit 1]\ntests/test_calc.py:4: AssertionError")
    assert inspected_paths(sb) == []

    sb.read_file("calc.py")
    sb.search("add(")
    assert set(inspected_paths(sb)) == {"calc.py", "util.py", "tests/test_calc.py"}

    sb.clear_context()
    sb.push_context("git diff", "[git diff]\n--- a/util.py\n+++ b/util.py\n@@ -1 +1 @@")
    assert inspected_paths(sb) == ["util.py"]


def test_grep_alone_anchors_every_file_it_shows(repo):
    eng = _engine(repo, RENAME_SET)
    eng.process_input("/grep add")
    assert eng.process_input("/patch rename add to plus").startswith("[Patch Staged] 3 files")


# --- Apply -----------------------------------------------------------------------------------------


def test_confirm_applies_every_file(repo):
    eng = _engine(repo, RENAME_SET, verify_fn=lambda root: (True, "1 passed"))
    _inspect_all(eng)
    eng.process_input("/patch rename")
    reply = eng.process_input("/confirm")
    assert reply == "[Patch Applied] Updated 3 files inside workspace: calc.py, tests/test_calc.py, util.py."
    assert "def plus" in (repo / "calc.py").read_text()
    assert "plus(x, x)" in (repo / "util.py").read_text()
    assert "from calc import plus" in (repo / "tests/test_calc.py").read_text()


def test_failed_verification_restores_every_file(repo):
    before = _snapshot(repo)
    eng = _engine(repo, RENAME_SET, verify_fn=lambda root: (False, "1 failed"))
    _inspect_all(eng)
    eng.process_input("/patch rename")
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Rolled Back]") and "original files restored" in reply
    assert _snapshot(repo) == before


def test_real_pytest_verification_of_the_set(repo, monkeypatch):
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q tests")
    (repo / "tests" / "conftest.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parents[1]))\n", encoding="utf-8"
    )
    eng = _engine(repo, RENAME_SET)
    _inspect_all(eng)
    eng.process_input("/patch rename")
    assert eng.process_input("/confirm").startswith("[Patch Applied] Updated 3 files")


def test_one_stale_file_aborts_the_set_with_no_writes(repo):
    eng = _engine(repo, RENAME_SET)
    _inspect_all(eng)
    eng.process_input("/patch rename")
    (repo / "util.py").write_text(FILES["util.py"] + "# edited elsewhere\n", encoding="utf-8")
    after_edit = _snapshot(repo)
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Aborted] 'util.py' changed on disk") and "Nothing was written" in reply
    assert _snapshot(repo) == after_edit


def test_abandoned_after_apply_reverts_every_file(repo):
    before = _snapshot(repo)
    eng = _engine(repo, RENAME_SET)
    _inspect_all(eng)
    eng.process_input("/patch rename")
    gone = threading.Event()
    real_apply = eng.stager.apply_staged

    def apply_then_lose_lease(aborted=None):
        result = real_apply(aborted=aborted)
        gone.set()
        return result

    eng.stager.apply_staged = apply_then_lose_lease
    with pytest.raises(TurnTimeout):
        eng.process_input("/confirm", aborted=gone.is_set)
    assert _snapshot(repo) == before
    assert eng.stager.staged is not None and len(eng.stager.staged.files) == 3


def test_revert_touches_nothing_if_any_file_changed_after_apply(repo):
    stager = PatchStager(WorkspaceSandbox(repo))
    stager.stage(PatchSetProposal(**RENAME_SET))
    assert stager.apply_staged().applied
    applied = _snapshot(repo)
    (repo / "util.py").write_text("# rewritten by hand\n", encoding="utf-8")
    assert stager.revert_applied() is False
    assert (repo / "calc.py").read_bytes() == applied["calc.py"]
    assert (repo / "util.py").read_text() == "# rewritten by hand\n"


def test_diff_with_backticks_cannot_close_the_fence(repo):
    (repo / "doc.py").write_text('HELP = """use ``` fences"""\n', encoding="utf-8")
    eng = _engine(repo, {"edits": [{"path": "doc.py", "old_text": "use", "new_text": "never use"}]})
    eng.process_input("/read doc.py")
    reply = eng.process_input("/patch tweak help")
    assert "````diff" in reply
