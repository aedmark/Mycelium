"""Offline execution tests for Spore's jailed `/test` runner (P9-01, step 2).

Each test builds a tiny pytest suite in a temporary workspace and runs it through `TestRunner` with the
server's own interpreter (`sys.executable -m pytest`), so no network, model, or global tool is needed.
"""

from __future__ import annotations

import os
import textwrap
import threading
import time

import pytest

from spore.runner import (
    MAX_TAIL_CHARS,
    MAX_TIMEOUT_S,
    MIN_TIMEOUT_S,
    TestRunner,
    clamp_timeout,
    scrubbed_env,
)
from spore.sandbox import SandboxViolation, WorkspaceSandbox


def _no_binary(*_args, **_kwargs):
    # Force the `sys.executable -m pytest` path so the test does not depend on what is on PATH.
    return None


def _workspace(tmp_path, body: str) -> WorkspaceSandbox:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_suite.py").write_text(textwrap.dedent(body), encoding="utf-8")
    return WorkspaceSandbox(repo)


def _run(sb: WorkspaceSandbox, *, timeout: float | None = None, aborted=None, args=("pytest", "-q")):
    runner = TestRunner(sb, timeout=timeout, which=_no_binary)
    return runner.run(runner.parse(list(args)), aborted=aborted)


def _wait_gone(pid: int, within: float = 5.0) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


def test_passing_suite_reports_passed(tmp_path):
    sb = _workspace(tmp_path, "def test_ok():\n    assert 1 + 1 == 2\n")
    result = _run(sb)
    assert result.passed and result.status == "passed"
    assert result.exit_code == 0
    assert "1 passed" in result.tail
    assert not result.truncated


def test_failing_suite_reports_failure_tail(tmp_path):
    sb = _workspace(tmp_path, "def test_bad():\n    assert 1 == 2\n")
    result = _run(sb)
    assert not result.passed and result.status == "failed"
    assert result.exit_code == 1
    assert "assert 1 == 2" in result.tail
    assert "1 failed" in result.tail


def test_node_id_runs_only_the_named_test(tmp_path):
    sb = _workspace(tmp_path, "def test_ok():\n    pass\n\ndef test_bad():\n    assert False\n")
    result = _run(sb, args=("pytest", "-q", "test_suite.py::test_ok"))
    assert result.passed
    assert "1 passed" in result.tail


def test_child_gets_a_scrubbed_environment(tmp_path, monkeypatch):
    # PYTEST_ADDOPTS would load a missing plugin and break the run if it leaked through.
    monkeypatch.setenv("FAKE_API_KEY", "hunter2-not-for-children")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:11434")
    monkeypatch.setenv("PYTEST_ADDOPTS", "-p definitely_missing_plugin")
    sb = _workspace(
        tmp_path,
        """
        import os

        def test_env_is_clean():
            for leaked in ("FAKE_API_KEY", "OLLAMA_HOST", "PYTEST_ADDOPTS"):
                assert leaked not in os.environ, leaked
            assert os.environ["TERM"] == "dumb"
            assert os.environ["NO_COLOR"] == "1"
        """,
    )
    result = _run(sb)
    assert result.passed, result.tail
    assert "hunter2" not in result.tail


def test_credentials_in_output_are_redacted(tmp_path):
    sb = _workspace(
        tmp_path,
        """
        def test_leaks():
            key = "sk-" + "ab12" * 8
            print("token:", key)
            assert False
        """,
    )
    result = _run(sb)
    assert not result.passed
    assert ("sk-" + "ab12" * 8) not in result.tail
    assert "[withheld: credential]" in result.tail


def test_ansi_escapes_are_stripped(tmp_path):
    sb = _workspace(
        tmp_path,
        """
        def test_colour():
            print("\\x1b[31mRED-ALERT\\x1b[0m")
            assert False
        """,
    )
    result = _run(sb)
    assert "RED-ALERT" in result.tail
    assert "\x1b" not in result.tail


def test_large_output_is_bounded(tmp_path):
    sb = _workspace(
        tmp_path,
        """
        def test_chatty():
            for i in range(4000):
                print("line", i, "x" * 48)
            assert False
        """,
    )
    result = _run(sb)
    assert result.truncated
    assert len(result.tail) <= MAX_TAIL_CHARS
    assert "1 failed" in result.tail  # the summary at the end survives


def test_timeout_kills_the_whole_process_group(tmp_path):
    sb = _workspace(
        tmp_path,
        """
        import os, subprocess, time

        def test_hangs():
            child = subprocess.Popen(["sleep", "60"])
            with open("pids.txt", "w") as fh:
                fh.write(f"{os.getpid()} {child.pid}")
            time.sleep(60)
        """,
    )
    started = time.monotonic()
    result = _run(sb, timeout=3.0)
    assert time.monotonic() - started < 15
    assert result.timed_out and result.status == "timed_out"
    assert result.exit_code is None and not result.passed
    pids = [int(p) for p in (sb.root / "pids.txt").read_text().split()]
    assert all(_wait_gone(pid) for pid in pids), "a test process outlived the timeout"


def test_abandoned_turn_kills_the_run(tmp_path):
    sb = _workspace(
        tmp_path,
        """
        import time

        def test_slow():
            time.sleep(60)
        """,
    )
    gone = threading.Event()
    timer = threading.Timer(1.0, gone.set)
    timer.start()
    try:
        started = time.monotonic()
        result = _run(sb, aborted=gone.is_set)
    finally:
        timer.cancel()
    assert time.monotonic() - started < 15
    assert result.abandoned and result.status == "abandoned"
    assert not result.timed_out and not result.passed


def test_missing_tool_is_refused_without_running(tmp_path):
    sb = _workspace(tmp_path, "def test_ok():\n    pass\n")
    runner = TestRunner(sb, which=_no_binary)
    with pytest.raises(SandboxViolation, match="could not find 'go'"):
        runner.run(runner.parse(["go", "test", "./..."]))


def test_scrubbed_env_drops_secrets_and_relative_path_entries():
    env = scrubbed_env({
        "PATH": f"/usr/bin{os.pathsep}{os.pathsep}.{os.pathsep}bin{os.pathsep}/opt/tool/bin",
        "HOME": "/home/u",
        "LC_ALL": "C.UTF-8",
        "OLLAMA_HOST": "http://x",
        "OPENAI_API_KEY": "x",
        "GITHUB_TOKEN": "x",
        "GOFLAGS": "-toolexec=sh",
        "NODE_OPTIONS": "--require ./evil.js",
        "RUSTFLAGS": "-C linker=sh",
        "TERM": "xterm-256color",
    })
    assert env["PATH"] == f"/usr/bin{os.pathsep}/opt/tool/bin"
    assert env["HOME"] == "/home/u" and env["LC_ALL"] == "C.UTF-8"
    assert env["TERM"] == "dumb"
    for dropped in ("OLLAMA_HOST", "OPENAI_API_KEY", "GITHUB_TOKEN", "GOFLAGS", "NODE_OPTIONS", "RUSTFLAGS"):
        assert dropped not in env


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, 120.0),
        ("", 120.0),
        ("30", 30.0),
        ("0", MIN_TIMEOUT_S),
        ("-5", MIN_TIMEOUT_S),
        ("9999", MAX_TIMEOUT_S),
        ("nan", 120.0),
        ("soon", 120.0),
    ],
)
def test_timeout_is_clamped_inside_the_turn_lease(raw, expected):
    assert clamp_timeout(raw) == expected


def test_timeout_env_is_read_and_clamped(tmp_path, monkeypatch):
    monkeypatch.setenv("SPORE_TEST_TIMEOUT", "600")
    sb = _workspace(tmp_path, "def test_ok():\n    pass\n")
    assert TestRunner(sb).timeout == MAX_TIMEOUT_S
