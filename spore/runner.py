"""Phase 9 (P9-01): the argument policy for Spore's jailed `/test` runner.

`/test` deliberately runs the workspace's own code, so the jail cannot make that code harmless. What it
can do is keep the *command* honest. Like a hyphal tip that only grows along a known gradient, the
runner accepts a small, named set of tools, subcommands, and flags, and refuses everything else by name:

- No shell, and no tool that takes inline code (`python -c`, `node -e`, `npm run`).
- No flag that loads a plugin, config, or loader from outside the jail (`pytest -p`, `--rootdir`,
  `cargo --manifest-path`, `go test -exec`).
- No flag that mutates the tree (`ruff --fix`, bare `ruff format`).
- Every path positional resolves through `WorkspaceSandbox.resolve_safe_path`, and the argv carries the
  resolved workspace-relative path rather than what was typed, so a symlink cannot change meaning later.

Parsing never starts a process; execution lands in a later step behind the same `TestCommand`.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from typing import Callable

from .sandbox import SandboxViolation, WorkspaceSandbox

TEST_CMD_ENV = "SPORE_TEST_CMD"
DEFAULT_TEST_ARGS: tuple[str, ...] = ("pytest", "-q")

MAX_ARGS = 32
MAX_TOKEN_CHARS = 512
MAX_EXPR_CHARS = 200

# Positional kinds.
PATH = "path"                # file or directory inside the jail
PYTEST_NODE = "pytest_node"  # path, optionally followed by ::node::id
GO_PACKAGE = "go_package"    # ./relative/dir or ./relative/dir/... inside the jail
NAME = "name"                # a bare identifier (cargo test filter)

ValueCheck = Callable[[str], bool]


def _expr(value: str) -> bool:
    return 0 < len(value) <= MAX_EXPR_CHARS


def _int(value: str) -> bool:
    return re.fullmatch(r"\d{1,4}", value) is not None


def _choice(*options: str) -> ValueCheck:
    allowed = frozenset(options)
    return lambda value: value in allowed


_IDENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:\-]{0,127}")


def _ident(value: str) -> bool:
    return _IDENT.fullmatch(value) is not None


def _duration(value: str) -> bool:
    return re.fullmatch(r"\d{1,5}(?:ms|s|m|h)", value) is not None


@dataclass(frozen=True)
class FlagSet:
    """Flags a (sub)command accepts. `valued` maps a flag to the check its value must pass."""

    bare: frozenset[str] = frozenset()
    valued: dict[str, ValueCheck] = field(default_factory=dict)


@dataclass(frozen=True)
class CommandPolicy:
    flags: FlagSet
    positional: str | None = None
    # At least one of these flags must be present (e.g. `ruff format --check`, `node --test`).
    require_one_of: frozenset[str] = frozenset()
    # Flags after a `--` separator, passed to the test harness (cargo test only).
    trailing: FlagSet | None = None
    trailing_positional: str | None = None


@dataclass(frozen=True)
class ToolPolicy:
    # Either a single policy for a tool without subcommands, or one policy per allowed subcommand.
    direct: CommandPolicy | None = None
    subcommands: dict[str, CommandPolicy] = field(default_factory=dict)


_CARGO_COMMON = FlagSet(
    bare=frozenset({"-q", "--quiet", "--workspace", "--all-targets", "--offline", "--locked", "--lib", "--tests"}),
    valued={"-p": _ident, "--package": _ident},
)

POLICIES: dict[str, ToolPolicy] = {
    "pytest": ToolPolicy(
        direct=CommandPolicy(
            flags=FlagSet(
                bare=frozenset({
                    "-q", "-v", "-x", "--quiet", "--verbose", "--exitfirst",
                    "--lf", "--ff", "--last-failed", "--failed-first",
                }),
                valued={
                    "-k": _expr,
                    "-m": _expr,
                    "--tb": _choice("auto", "long", "short", "line", "native", "no"),
                    "--maxfail": _int,
                },
            ),
            positional=PYTEST_NODE,
        )
    ),
    "ruff": ToolPolicy(
        subcommands={
            "check": CommandPolicy(
                flags=FlagSet(
                    bare=frozenset({"-q", "--quiet", "--no-cache", "--statistics"}),
                    valued={"--output-format": _choice("concise", "full", "grouped")},
                ),
                positional=PATH,
            ),
            "format": CommandPolicy(
                flags=FlagSet(bare=frozenset({"--check", "--diff", "-q", "--quiet", "--no-cache"})),
                positional=PATH,
                require_one_of=frozenset({"--check", "--diff"}),
            ),
        }
    ),
    "mypy": ToolPolicy(
        direct=CommandPolicy(
            flags=FlagSet(
                bare=frozenset({
                    "--strict", "--no-incremental", "--ignore-missing-imports",
                    "--show-error-codes", "--pretty", "--no-color-output",
                })
            ),
            positional=PATH,
        )
    ),
    "node": ToolPolicy(
        direct=CommandPolicy(
            flags=FlagSet(
                bare=frozenset({"--test"}),
                valued={
                    "--test-name-pattern": _expr,
                    "--test-reporter": _choice("spec", "tap", "dot"),
                },
            ),
            positional=PATH,
            require_one_of=frozenset({"--test"}),
        )
    ),
    "cargo": ToolPolicy(
        subcommands={
            "test": CommandPolicy(
                flags=_CARGO_COMMON,
                positional=NAME,
                trailing=FlagSet(
                    bare=frozenset({"--nocapture", "--exact", "--ignored", "--include-ignored", "-q", "--quiet"}),
                    valued={"--test-threads": _int},
                ),
                trailing_positional=NAME,
            ),
            "check": CommandPolicy(flags=_CARGO_COMMON),
            "clippy": CommandPolicy(flags=_CARGO_COMMON),
        }
    ),
    "go": ToolPolicy(
        subcommands={
            "test": CommandPolicy(
                flags=FlagSet(
                    bare=frozenset({"-v", "-short", "-race"}),
                    valued={"-run": _expr, "-count": _int, "-timeout": _duration},
                ),
                positional=GO_PACKAGE,
            ),
            "vet": CommandPolicy(flags=FlagSet(), positional=GO_PACKAGE),
        }
    ),
}

ALLOWED_TOOLS = frozenset(POLICIES)


@dataclass(frozen=True)
class TestCommand:
    """A validated argv that only ever names an allowlisted tool and jailed paths."""

    __test__ = False  # Not a pytest test class, despite the name.

    argv: tuple[str, ...]

    @property
    def tool(self) -> str:
        return self.argv[0]

    @property
    def display(self) -> str:
        return shlex.join(self.argv)


def _screen_tokens(args: list[str]) -> None:
    if len(args) > MAX_ARGS:
        raise SandboxViolation(f"/test accepts at most {MAX_ARGS} arguments.")
    for token in args:
        if not token:
            raise SandboxViolation("/test refuses empty arguments.")
        if len(token) > MAX_TOKEN_CHARS:
            raise SandboxViolation(f"/test argument exceeds {MAX_TOKEN_CHARS} characters.")
        if any(ch in token for ch in ("\x00", "\n", "\r")):
            raise SandboxViolation("/test arguments may not contain NUL or line breaks.")


class _Parser:
    def __init__(self, sandbox: WorkspaceSandbox, tool: str, label: str):
        self.sandbox = sandbox
        self.tool = tool
        self.label = label  # e.g. "pytest" or "cargo test", used in refusal messages

    def _flags(self, tokens: list[str], idx: int, flags: FlagSet, out: list[str]) -> int:
        """Consume one flag at tokens[idx]; return the next index. Refuses anything unlisted."""
        token = tokens[idx]
        name, eq, inline_value = token.partition("=")
        if eq:
            check = flags.valued.get(name)
            if check is None:
                raise SandboxViolation(f"/test refused flag '{name}' for {self.label}.")
            if not check(inline_value):
                raise SandboxViolation(f"/test refused value for '{name}': {inline_value!r}.")
            out.append(f"{name}={inline_value}")
            return idx + 1
        if token in flags.bare:
            out.append(token)
            return idx + 1
        check = flags.valued.get(token)
        if check is None:
            raise SandboxViolation(f"/test refused flag '{token}' for {self.label}.")
        if idx + 1 >= len(tokens):
            raise SandboxViolation(f"/test flag '{token}' needs a value.")
        value = tokens[idx + 1]
        if not check(value):
            raise SandboxViolation(f"/test refused value for '{token}': {value!r}.")
        out.extend((token, value))
        return idx + 2

    def _rel(self, raw: str) -> str:
        resolved = self.sandbox.resolve_safe_path(raw, allow_dir=True)
        rel = resolved.relative_to(self.sandbox.root)
        return str(rel) if rel.parts else "."

    def _positional(self, kind: str | None, token: str) -> str:
        if kind is None:
            raise SandboxViolation(f"/test refused argument '{token}' for {self.label}.")
        if kind == PATH:
            return self._rel(token)
        if kind == PYTEST_NODE:
            path_part, sep, node = token.partition("::")
            rel = self._rel(path_part)
            if sep and not re.fullmatch(r"[\w\[\]\-.:,]+", node):
                raise SandboxViolation(f"/test refused pytest node id '{token}'.")
            return f"{rel}{sep}{node}"
        if kind == GO_PACKAGE:
            # A bare `...` or an import path can reach packages outside the module, so only
            # './'-relative directories that resolve inside the jail are accepted.
            if token in {".", "./..."}:
                return token
            if not token.startswith("./"):
                raise SandboxViolation(
                    f"/test only accepts './'-relative Go packages inside the workspace (refused '{token}')."
                )
            base, recursive = (token[:-4], "/...") if token.endswith("/...") else (token, "")
            rel = self._rel(base)
            if rel == ".":
                return "./..." if recursive else "."
            return f"./{rel}{recursive}"
        if kind == NAME:
            if not _ident(token):
                raise SandboxViolation(f"/test refused test name '{token}'.")
            return token
        raise AssertionError(f"unknown positional kind {kind!r}")  # pragma: no cover

    def parse(self, policy: CommandPolicy, tokens: list[str], out: list[str]) -> None:
        idx = 0
        while idx < len(tokens):
            token = tokens[idx]
            if token == "--":
                if policy.trailing is None:
                    raise SandboxViolation(f"/test refused '--' for {self.label}.")
                out.append("--")
                self._parse_trailing(policy, tokens[idx + 1:], out)
                break
            if token.startswith("-") and token != "-":
                idx = self._flags(tokens, idx, policy.flags, out)
                continue
            out.append(self._positional(policy.positional, token))
            idx += 1

        if policy.require_one_of and not any(
            arg.partition("=")[0] in policy.require_one_of for arg in out
        ):
            needed = " or ".join(sorted(policy.require_one_of))
            raise SandboxViolation(f"/test {self.label} requires {needed} so it never mutates or runs scripts.")

    def _parse_trailing(self, policy: CommandPolicy, tokens: list[str], out: list[str]) -> None:
        assert policy.trailing is not None
        idx = 0
        while idx < len(tokens):
            token = tokens[idx]
            if token.startswith("-"):
                idx = self._flags(tokens, idx, policy.trailing, out)
                continue
            out.append(self._positional(policy.trailing_positional, token))
            idx += 1


def parse_test_args(sandbox: WorkspaceSandbox, args: list[str] | tuple[str, ...]) -> TestCommand:
    """Validate user-typed `/test` arguments into a `TestCommand`, or raise `SandboxViolation`.

    Empty arguments fall back to `SPORE_TEST_CMD`, then to `pytest -q`; the fallback passes the same
    policy, so a misconfigured environment variable is refused with its reason rather than trusted.
    """
    tokens = list(args)
    source = "/test"
    if not tokens:
        configured = os.environ.get(TEST_CMD_ENV, "").strip()
        if configured:
            try:
                tokens = shlex.split(configured)
            except ValueError as exc:
                raise SandboxViolation(f"{TEST_CMD_ENV} could not be parsed: {exc}") from exc
            source = TEST_CMD_ENV
        else:
            tokens = list(DEFAULT_TEST_ARGS)

    try:
        _screen_tokens(tokens)
        if not tokens:
            raise SandboxViolation("/test needs a tool name.")
        tool = tokens[0]
        policy = POLICIES.get(tool)
        if policy is None:
            allowed = ", ".join(sorted(ALLOWED_TOOLS))
            raise SandboxViolation(f"/test refused tool '{tool}'. Allowed tools: {allowed}.")

        out: list[str] = [tool]
        rest = tokens[1:]
        if policy.direct is not None:
            _Parser(sandbox, tool, tool).parse(policy.direct, rest, out)
        else:
            if not rest:
                allowed = ", ".join(sorted(policy.subcommands))
                raise SandboxViolation(f"/test {tool} needs a subcommand: {allowed}.")
            sub = rest[0]
            sub_policy = policy.subcommands.get(sub)
            if sub_policy is None:
                allowed = ", ".join(sorted(policy.subcommands))
                raise SandboxViolation(f"/test refused '{tool} {sub}'. Allowed: {allowed}.")
            out.append(sub)
            _Parser(sandbox, tool, f"{tool} {sub}").parse(sub_policy, rest[1:], out)
    except SandboxViolation as exc:
        if source == TEST_CMD_ENV:
            raise SandboxViolation(f"{TEST_CMD_ENV} refused: {exc}") from exc
        raise

    return TestCommand(argv=tuple(out))
