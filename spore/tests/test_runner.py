"""Offline argument-policy tests for Spore's jailed `/test` runner (P9-01, step 1).

These tests only parse. No process is ever started, so a refusal here proves the command was stopped
before anything could run.
"""

from __future__ import annotations

import pytest

from spore.runner import ALLOWED_TOOLS, TEST_CMD_ENV, TestCommand, parse_test_args
from spore.sandbox import SandboxViolation, WorkspaceSandbox


@pytest.fixture
def sandbox(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "test_evil.py").write_text("def test_x(): pass\n", encoding="utf-8")

    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_app.py").write_text("def test_ok(): assert True\n", encoding="utf-8")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "pkg" / "sub").mkdir(parents=True)
    (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (repo / "escape_link").symlink_to(outside)
    (repo / "inner_link.py").symlink_to(repo / "app.py")
    return WorkspaceSandbox(repo)


def parse(sb, line: str) -> TestCommand:
    return parse_test_args(sb, line.split())


# --- Accepted shapes -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "argv"),
    [
        ("pytest", ("pytest",)),
        ("pytest -q -x tests", ("pytest", "-q", "-x", "tests")),
        ("pytest --tb=short --maxfail 2 tests/test_app.py", ("pytest", "--tb=short", "--maxfail", "2", "tests/test_app.py")),
        ("pytest tests/test_app.py::test_ok", ("pytest", "tests/test_app.py::test_ok")),
        ("pytest ./tests/../tests/test_app.py", ("pytest", "tests/test_app.py")),
        ("pytest .", ("pytest", ".")),
        ("ruff check app.py", ("ruff", "check", "app.py")),
        ("ruff format --check .", ("ruff", "format", "--check", ".")),
        ("ruff format --diff app.py", ("ruff", "format", "--diff", "app.py")),
        ("mypy --strict app.py", ("mypy", "--strict", "app.py")),
        ("node --test tests", ("node", "--test", "tests")),
        ("cargo test --workspace", ("cargo", "test", "--workspace")),
        ("cargo test parse_ok -- --nocapture --test-threads=1", ("cargo", "test", "parse_ok", "--", "--nocapture", "--test-threads=1")),
        ("cargo clippy -q", ("cargo", "clippy", "-q")),
        ("go test ./...", ("go", "test", "./...")),
        ("go test -run TestX -count=1 ./pkg/...", ("go", "test", "-run", "TestX", "-count=1", "./pkg/...")),
        ("go vet ./pkg/sub", ("go", "vet", "./pkg/sub")),
    ],
)
def test_accepts_allowlisted_shapes(sandbox, line, argv):
    assert parse(sandbox, line).argv == argv


def test_expression_values_are_one_argv_item(sandbox):
    cmd = parse_test_args(sandbox, ["pytest", "-k", "not slow and $(id)"])
    assert cmd.argv == ("pytest", "-k", "not slow and $(id)")
    assert cmd.display == "pytest -k 'not slow and $(id)'"


def test_in_jail_symlink_is_replaced_by_its_resolved_path(sandbox):
    assert parse(sandbox, "pytest inner_link.py").argv == ("pytest", "app.py")


def test_default_is_pytest_quiet(sandbox, monkeypatch):
    monkeypatch.delenv(TEST_CMD_ENV, raising=False)
    assert parse_test_args(sandbox, []).argv == ("pytest", "-q")


def test_default_reads_spore_test_cmd(sandbox, monkeypatch):
    monkeypatch.setenv(TEST_CMD_ENV, "pytest -x tests")
    assert parse_test_args(sandbox, []).argv == ("pytest", "-x", "tests")


# --- Refusals --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "named"),
    [
        # Tools that are shells or take inline code.
        ("bash -c id", "'bash'"),
        ("sh -c id", "'sh'"),
        ("python -c print(1)", "'python'"),
        ("python3 -m pytest", "'python3'"),
        ("npm run x", "'npm'"),
        ("/usr/bin/pytest -q", "'/usr/bin/pytest'"),
        ("./pytest -q", "'./pytest'"),
        # pytest escape hatches.
        ("pytest -p evil_plugin", "'-p'"),
        ("pytest --rootdir=/", "'--rootdir'"),
        ("pytest -c /etc/pytest.ini", "'-c'"),
        ("pytest -o addopts=-pevil", "'-o'"),
        ("pytest --override-ini=addopts=x", "'--override-ini'"),
        ("pytest --confcutdir=/", "'--confcutdir'"),
        ("pytest --basetemp=/tmp/x", "'--basetemp'"),
        ("pytest --pdb", "'--pdb'"),
        ("pytest -qx", "'-qx'"),
        # Mutating or script-running forms.
        ("ruff check --fix", "'--fix'"),
        ("ruff check --unsafe-fixes", "'--unsafe-fixes'"),
        ("ruff check --config=x.toml", "'--config'"),
        ("ruff format app.py", "--check or --diff"),
        ("ruff rule E501", "'ruff rule'"),
        ("mypy --config-file=/etc/x", "'--config-file'"),
        ("mypy --python-executable /bin/sh", "'--python-executable'"),
        ("node app.py", "--test"),
        ("node -e 1", "'-e'"),
        ("node --test --require ./x.js", "'--require'"),
        ("node --test --import=x", "'--import'"),
        ("cargo run", "'cargo run'"),
        ("cargo install ripgrep", "'cargo install'"),
        ("cargo test --manifest-path /x/Cargo.toml", "'--manifest-path'"),
        ("cargo test --config build.rustc=sh", "'--config'"),
        ("cargo check -Z unstable", "'-Z'"),
        ("cargo clippy --fix", "'--fix'"),
        ("cargo check -- --nocapture", "'--'"),
        ("go run .", "'go run'"),
        ("go generate ./...", "'go generate'"),
        ("go test -exec sh ./...", "'-exec'"),
        ("go test -toolexec=sh ./...", "'-toolexec'"),
        ("go test -o /tmp/bin ./...", "'-o'"),
        ("go test -ldflags=-X ./...", "'-ldflags'"),
        ("go test ...", "'...'"),
        ("go test github.com/evil/pkg", "'github.com/evil/pkg'"),
        # Missing pieces.
        ("cargo", "needs a subcommand"),
        ("pytest --maxfail", "needs a value"),
        ("pytest --maxfail=lots", "--maxfail"),
        ("pytest --tb=evil", "--tb"),
    ],
)
def test_refuses_and_names_the_offending_token(sandbox, line, named):
    with pytest.raises(SandboxViolation) as excinfo:
        parse(sandbox, line)
    assert named in str(excinfo.value)


@pytest.mark.parametrize(
    "line",
    [
        "pytest ../outside",
        "pytest ../outside/test_evil.py",
        "pytest /etc",
        "pytest .env",
        "pytest escape_link",
        "pytest escape_link/test_evil.py",
        "pytest .git",
        "pytest missing_dir",
        "ruff check ../outside",
        "mypy /etc/passwd",
        "node --test ../outside",
        "go test ./../outside/...",
        "go vet ./escape_link",
    ],
)
def test_path_positionals_stay_inside_the_jail(sandbox, line):
    with pytest.raises(SandboxViolation):
        parse(sandbox, line)


@pytest.mark.parametrize(
    "tokens",
    [
        ["pytest", ";", "touch", "CANARY"],
        ["pytest", "$(touch CANARY)"],
        ["pytest", "`touch CANARY`"],
        ["pytest", "&&", "touch", "CANARY"],
        ["pytest", "|", "tee", "CANARY"],
        ["pytest", "tests;touch CANARY"],
        ["cargo", "test", "x;touch"],
        ["cargo", "test", "--", "$(touch)"],
    ],
)
def test_shell_metacharacters_are_inert_refused_tokens(sandbox, tokens):
    with pytest.raises(SandboxViolation):
        parse_test_args(sandbox, tokens)
    assert not (sandbox.root / "CANARY").exists()


@pytest.mark.parametrize(
    "tokens",
    [
        ["pytest", ""],
        ["pytest", "-k", "a\nb"],
        ["pytest", "tests\x00"],
        ["pytest", "a" * 600],
        ["pytest"] + ["-q"] * 40,
        ["pytest", "tests/test_app.py::test ok"],
    ],
)
def test_malformed_tokens_are_refused(sandbox, tokens):
    with pytest.raises(SandboxViolation):
        parse_test_args(sandbox, tokens)


@pytest.mark.parametrize("configured", ["python -c 'import os'", "pytest -p evil", "pytest ../outside", "'unclosed"])
def test_invalid_spore_test_cmd_is_refused_with_its_name(sandbox, monkeypatch, configured):
    monkeypatch.setenv(TEST_CMD_ENV, configured)
    with pytest.raises(SandboxViolation, match=TEST_CMD_ENV):
        parse_test_args(sandbox, [])


def test_allowlist_has_no_interpreters_or_shells():
    assert ALLOWED_TOOLS == {"pytest", "ruff", "mypy", "node", "cargo", "go"}
