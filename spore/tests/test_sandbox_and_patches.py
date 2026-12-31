"""Offline security, jail-escape, read-only inspection, and staged-patch rollback tests (Phase 6)."""

from __future__ import annotations

import asyncio
import json
import subprocess
from unittest.mock import Mock

import pytest

from spore.engine import SporeEngine
from spore.patches import PatchProposal, PatchStager
from spore.sandbox import SandboxViolation, WorkspaceSandbox


def _make_repo(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("TOP_SECRET_OUTSIDE\n", encoding="utf-8")

    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text(
        "def add(a: int, b: int) -> int:\n"
        "    return a - b\n"
        "\n"
        "TOKEN = 'sk-1234567890abcdef1234567890'\n",
        encoding="utf-8",
    )
    (repo / ".env").write_text("SECRET=super-secret\n", encoding="utf-8")
    (repo / "private.pem").write_text("-----BEGIN PRIVATE KEY-----\n", encoding="utf-8")
    (repo / "local.db").write_bytes(b"SQLite format 3\x00dummy")
    (repo / "escape_link.txt").symlink_to(outside)

    # Initialize a real git repo for /git status and /git diff checks.
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
    subprocess.run(["git", "add", "app.py"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=repo, check=True)
    return repo, outside


def test_sandbox_blocks_traversal_symlink_escape_and_secret_files(tmp_path):
    repo, _ = _make_repo(tmp_path)
    sb = WorkspaceSandbox(repo)

    # Path traversal & absolute path escapes.
    with pytest.raises(SandboxViolation):
        sb.read_file("../outside.txt")
    with pytest.raises(SandboxViolation):
        sb.read_file("/etc/passwd")
    with pytest.raises(SandboxViolation):
        sb.read_file("app.py\x00.txt")

    # Symlink resolving outside the workspace root is blocked.
    with pytest.raises(SandboxViolation):
        sb.read_file("escape_link.txt")

    # Secret files, DBs, and protected dot-dirs are blocked (even if non-existent, without probing existence).
    (repo / ".aws").mkdir()
    (repo / ".aws" / "credentials").write_text("[default]\naws_secret_access_key=abc\n", encoding="utf-8")
    for blocked in (".env", ".env.nonexistent", "private.pem", "local.db", ".git/config", ".aws/credentials"):
        with pytest.raises(SandboxViolation, match="Access denied"):
            sb.read_file(blocked)
    with pytest.raises(SandboxViolation, match="Access denied"):
        sb.list_dir(".aws")

    # /ls hides secret files, DBs, .git, .aws, and escaping symlinks.
    listing = sb.list_dir(".")
    assert "app.py" in listing
    for hidden in (".env", "private.pem", "local.db", "escape_link.txt", ".git", ".aws"):
        assert hidden not in listing

    # In-file credentials are redacted in /read and /grep.
    read_out = sb.read_file("app.py", start_line=1, end_line=10)
    assert "def add(a: int, b: int)" in read_out
    assert "sk-1234567890" not in read_out
    assert "[withheld: credential]" in read_out

    grep_out = sb.search("def add")
    assert "app.py:1: def add" in grep_out
    assert "TOP_SECRET_OUTSIDE" not in sb.search("TOP_SECRET")


def test_spore_sandbox_commands_git_diff_and_context_injection(tmp_path):
    repo, _ = _make_repo(tmp_path)
    engine = SporeEngine(db_path=":memory:", workspace=repo)
    engine.llm = Mock()
    engine.llm.generate.return_value = "Change `return a - b` to `return a + b`."

    # Read-only commands spend zero stamina and zero LLM calls.
    ls_out = engine.process_input("/ls")
    assert "app.py" in ls_out
    read_out = engine.process_input("/read app.py 1-3")
    assert "return a - b" in read_out
    status_out = engine.process_input("/git status")
    assert "[git status]" in status_out

    # Non-readonly git subcommands are blocked.
    blocked_git = engine.process_input("/git push")
    assert "Only read-only" in blocked_git
    assert engine.physics.energy.stamina == 100.0
    assert engine.llm.generate.call_count == 0

    # Follow-up LLM question automatically receives inspected workspace context.
    reply = engine.process_input("Spot the bug in add().")
    assert "return a + b" in reply
    prompt = engine.llm.generate.call_args.args[0]
    assert "Inspected workspace context" in prompt
    assert "return a - b" in prompt

    # Clearing context removes it from subsequent prompts.
    assert "Cleared" in engine.process_input("/context clear")
    engine.process_input("General Python question.")
    assert "Inspected workspace context" not in engine.llm.generate.call_args.args[0]


def test_staged_patch_zero_unconfirmed_writes_confirm_discard_and_rollback(tmp_path):
    repo, _ = _make_repo(tmp_path)
    app_file = repo / "app.py"
    original_text = app_file.read_text(encoding="utf-8")

    # 1. Stage via /patch (LLM proposal) -> zero disk writes before /confirm.
    verify_should_pass = {"ok": False}
    engine = SporeEngine(
        db_path=":memory:",
        workspace=repo,
        verify_fn=lambda root: (verify_should_pass["ok"], "pytest: 1 failed" if not verify_should_pass["ok"] else "1 passed"),
    )
    engine.llm = Mock()
    engine.llm.generate.return_value = json.dumps({
        "path": "app.py",
        "old_text": "    return a - b",
        "new_text": "    return a + b",
        "rationale": "Fix addition operator",
    })

    engine.process_input("/read app.py 1-3")
    staged_reply = engine.process_input("/patch fix add() to sum a and b")
    assert "[Patch Staged] app.py" in staged_reply
    assert "-    return a - b" in staged_reply
    assert "+    return a + b" in staged_reply
    assert app_file.read_text(encoding="utf-8") == original_text  # Zero disk mutation!

    # 2. /confirm triggers verify_fn failure -> automatic byte-exact rollback!
    rolled = engine.process_input("/confirm")
    assert "[Patch Rolled Back]" in rolled
    assert "pytest: 1 failed" in rolled
    assert app_file.read_text(encoding="utf-8") == original_text

    # 3. Re-stage and /discard -> zero disk mutation.
    engine.process_input("/patch fix add() again")
    assert "[Patch Discarded]" in engine.process_input("/discard")
    assert app_file.read_text(encoding="utf-8") == original_text

    # 4. Re-stage and /confirm with passing verification -> applied and visible in /git diff!
    verify_should_pass["ok"] = True
    engine.process_input("/patch fix add() for real")
    applied = engine.process_input("/confirm")
    assert "[Patch Applied]" in applied
    assert "return a + b" in app_file.read_text(encoding="utf-8")
    diff_out = engine.process_input("/git diff app.py")
    assert "+    return a + b" in diff_out

    # 5. Stale-file protection, no-op refusal & credential refusal in PatchStager.
    stager = PatchStager(WorkspaceSandbox(repo))
    with pytest.raises(SandboxViolation, match="no textual changes"):
        stager.stage(PatchProposal(path="app.py", old_text="return a + b", new_text="return a + b"))
    stager.stage(PatchProposal(path="app.py", old_text="return a + b", new_text="return a + b + 0"))
    app_file.write_text(app_file.read_text(encoding="utf-8") + "\n# external edit\n", encoding="utf-8")
    stale = stager.apply_staged()
    assert not stale.applied and "changed on disk" in stale.message

    with pytest.raises(SandboxViolation, match="credential"):
        stager.stage(PatchProposal(path="app.py", old_text="return a + b", new_text="key = 'sk-" + "a" * 24 + "'"))


def test_sandbox_disabled_by_default_and_workspace_endpoint(monkeypatch):
    monkeypatch.delenv("SPORE_WORKSPACE", raising=False)
    engine = SporeEngine(db_path=":memory:")
    assert engine.sandbox is None
    assert "disabled" in engine.process_input("/ls").lower()
    assert engine.workspace_status()["enabled"] is False

    from spore import api
    monkeypatch.setattr(api, "engine", engine)

    async def get_ws():
        msgs = []
        async def recv(): return {"type": "http.request", "body": b"", "more_body": False}
        async def send(m): msgs.append(m)
        await api.app({"type": "http", "method": "GET", "path": "/api/state", "query_string": b"", "headers": []}, recv, send)
        return msgs[0]["status"], json.loads(msgs[1]["body"])["workspace"]

    status, payload = asyncio.run(get_ws())
    assert status == 200
    assert payload["enabled"] is False
