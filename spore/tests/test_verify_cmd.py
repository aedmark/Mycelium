"""SPORE_VERIFY_CMD runs through the jailed `/test` policy (P9-01, step 4)."""

from __future__ import annotations

import json
from unittest.mock import Mock

import pytest

from spore.engine import SporeEngine
from spore.patches import VERIFY_CMD_ENV, parse_verify_cmd
from spore.sandbox import SandboxViolation, WorkspaceSandbox

BROKEN_APP = "def add(a, b):\n    return a - b\n"
TEST_APP = "def test_add():\n    from app import add\n    assert add(2, 3) == 5\n"


def _no_binary(*_args, **_kwargs):
    return None


def _repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text(BROKEN_APP, encoding="utf-8")
    (repo / "test_app.py").write_text(TEST_APP, encoding="utf-8")
    return repo


def _engine(repo, new_line: str) -> SporeEngine:
    eng = SporeEngine(db_path=":memory:", workspace=repo)
    eng.runner._which = _no_binary  # the stager shares this runner
    eng.llm = Mock()
    eng.llm.generate.return_value = json.dumps(
        {"path": "app.py", "old_text": "    return a - b", "new_text": new_line, "rationale": "fix"}
    )
    return eng


def _stage_and_confirm(eng) -> str:
    eng.process_input("/read app.py")
    assert "[Patch Staged]" in eng.process_input("/patch fix add")
    return eng.process_input("/confirm")


@pytest.mark.parametrize(
    ("configured", "named"),
    [
        ("python -c 'import sys; sys.exit(0)'", "'python'"),
        ("python3 -m pytest", "'python3'"),
        ("npm test", "'npm'"),
        ("pytest -p evil", "'-p'"),
        ("pytest ../outside", "outside"),
    ],
)
def test_escape_hatches_roll_the_patch_back(tmp_path, monkeypatch, capsys, configured, named):
    repo = _repo(tmp_path)
    monkeypatch.setenv(VERIFY_CMD_ENV, configured)
    eng = _engine(repo, "    return a + b")

    boot = capsys.readouterr().out
    assert "WARNING" in boot and VERIFY_CMD_ENV in boot
    assert VERIFY_CMD_ENV in eng.workspace_status()["verify_error"]

    reply = _stage_and_confirm(eng)
    assert "[Patch Rolled Back]" in reply
    assert f"{VERIFY_CMD_ENV} refused" in reply or "could not be parsed" in reply
    assert named in reply
    assert (repo / "app.py").read_text(encoding="utf-8") == BROKEN_APP


def test_passing_verification_applies(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q")
    eng = _engine(repo, "    return a + b")
    assert eng.workspace_status()["verify_error"] is None

    reply = _stage_and_confirm(eng)
    assert "[Patch Applied]" in reply
    assert "a + b" in (repo / "app.py").read_text(encoding="utf-8")


def test_failing_verification_rolls_back_with_redacted_tail(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    (repo / "test_leak.py").write_text(
        'def test_leak():\n    print("key", "sk-" + "ab12" * 8)\n    assert False\n', encoding="utf-8"
    )
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q")
    monkeypatch.setenv("FAKE_API_KEY", "hunter2-not-for-children")
    eng = _engine(repo, "    return a * b")

    reply = _stage_and_confirm(eng)
    assert "[Patch Rolled Back]" in reply
    assert "[verify pytest -q -> exit 1]" in reply
    assert "2 failed" in reply
    assert ("sk-" + "ab12" * 8) not in reply
    assert "hunter2" not in reply
    assert (repo / "app.py").read_text(encoding="utf-8") == BROKEN_APP


def test_unset_verify_cmd_applies_without_running_anything(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    eng = _engine(repo, "    return a * b")
    eng.runner.run = Mock(side_effect=AssertionError("nothing should run"))
    assert "[Patch Applied]" in _stage_and_confirm(eng)


def test_parse_verify_cmd(tmp_path, monkeypatch):
    sb = WorkspaceSandbox(_repo(tmp_path))
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    assert parse_verify_cmd(sb) is None
    monkeypatch.setenv(VERIFY_CMD_ENV, "   ")
    assert parse_verify_cmd(sb) is None
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q test_app.py")
    assert parse_verify_cmd(sb).argv == ("pytest", "-q", "test_app.py")
    monkeypatch.setenv(VERIFY_CMD_ENV, "'unclosed")
    with pytest.raises(SandboxViolation, match="could not be parsed"):
        parse_verify_cmd(sb)
