"""Phase 6 (P6-01): Strictly jailed read-only workspace tooling for Spore.

Enforces defense-in-depth inside an explicitly configured root directory (`SPORE_WORKSPACE`):
- Blocks path traversal (`..`), absolute escapes, null bytes, and symlinks resolving outside root.
- Blocks secret/credential/database files (`.env*`, `*.pem`, `*.key`, `*.db`, `id_rsa*`, `.git/`).
- Redacts any credential-shaped content in returned snippets via `mycelium.chat_intake.redact()`.
- Runs `git status` / `git diff` with `shell=False` and fixed read-only argument lists.
"""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from mycelium.chat_intake import redact

WORKSPACE_ENV = "SPORE_WORKSPACE"
MAX_FILE_BYTES = 256 * 1024
MAX_READ_LINES = 200
MAX_LIST_ENTRIES = 200
MAX_SEARCH_HITS = 40
MAX_DIFF_CHARS = 12_000
MAX_CONTEXT_SNIPPETS = 3
MAX_CONTEXT_CHARS = 6_000

IGNORED_DIRS = frozenset({
    ".git",
    ".hg",
    ".svn",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "node_modules",
    ".tox",
    "dist",
    "build",
    ".aws",
    ".ssh",
    ".gnupg",
    ".kube",
    ".gcloud",
    ".azure",
    ".docker",
    ".idea",
    ".vscode",
    ".agents",
    ".codex",
    ".freebuff",
})

BLOCKED_DIRS = frozenset({
    ".git",
    ".aws",
    ".ssh",
    ".gnupg",
    ".kube",
    ".gcloud",
    ".azure",
    ".docker",
})

BLOCKED_BASENAME_PATTERNS: tuple[str, ...] = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "*.jks",
    "*.kdbx",
    "*.db",
    "*.db-wal",
    "*.db-shm",
    "*.sqlite",
    "*.sqlite3",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "credentials.json",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "service-account*.json",
)


class SandboxViolation(ValueError):
    """Raised whenever a path or operation attempts to breach the workspace jail."""


def _is_blocked_name(name: str) -> bool:
    low = name.casefold()
    return any(fnmatch.fnmatch(low, pat) for pat in BLOCKED_BASENAME_PATTERNS)


def _is_binary(sample: bytes) -> bool:
    return b"\x00" in sample[:4096]


@dataclass(frozen=True)
class ContextSnippet:
    label: str
    content: str


class WorkspaceSandbox:
    """Strictly jailed, read-only repository inspector anchored at ``root``."""

    def __init__(self, root: str | Path):
        raw_root = Path(root)
        if not raw_root.exists() or not raw_root.is_dir():
            raise SandboxViolation(f"Workspace root does not exist or is not a directory: {root}")
        self.root = raw_root.resolve(strict=True)
        self.context_buffer: list[ContextSnippet] = []

    def clear_context(self) -> None:
        self.context_buffer.clear()

    def push_context(self, label: str, content: str) -> None:
        """Keep up to 3 recent inspected snippets for the next Spore LLM turn."""
        trimmed = content[: MAX_CONTEXT_CHARS // 2]
        self.context_buffer = [s for s in self.context_buffer if s.label != label]
        self.context_buffer.append(ContextSnippet(label=label, content=trimmed))
        if len(self.context_buffer) > MAX_CONTEXT_SNIPPETS:
            self.context_buffer = self.context_buffer[-MAX_CONTEXT_SNIPPETS:]

    def format_context(self) -> str:
        if not self.context_buffer:
            return ""
        parts = ["Inspected workspace context (read-only sandbox):"]
        budget = MAX_CONTEXT_CHARS
        for snippet in self.context_buffer:
            chunk = f"--- {snippet.label} ---\n{snippet.content}"
            if len(chunk) > budget:
                chunk = chunk[:budget] + "\n... [truncated]"
            parts.append(chunk)
            budget -= len(chunk)
            if budget <= 0:
                break
        return "\n\n".join(parts)

    def resolve_safe_path(self, rel_path: str, *, allow_dir: bool = False) -> Path:
        """Resolve ``rel_path`` strictly inside ``self.root``; block escapes, symlinks, and secrets."""
        if not rel_path or "\x00" in rel_path:
            raise SandboxViolation("Path must be a non-empty relative path.")
        candidate_input = Path(rel_path.strip())
        if candidate_input.is_absolute():
            raise SandboxViolation("Absolute paths are not allowed inside the Spore workspace sandbox.")

        # Screen raw path components before touching the filesystem so protected names
        # (e.g. `.env`, `.aws`, `.git`) are refused without leaking whether they exist.
        for part in candidate_input.parts:
            if part in BLOCKED_DIRS:
                raise SandboxViolation(f"Access denied: '{part}' is a protected directory.")
            if _is_blocked_name(part):
                raise SandboxViolation(f"Access denied: '{part}' matches a protected credential or database pattern.")

        raw_joined = self.root / candidate_input
        try:
            resolved = raw_joined.resolve(strict=True)
        except OSError as exc:
            raise SandboxViolation(f"Path not found in workspace: {rel_path}") from exc

        if not resolved.is_relative_to(self.root):
            raise SandboxViolation(f"Access denied: '{rel_path}' resolves outside the workspace root.")

        # Re-check resolved components in case a benign symlink pointed into a blocked dir or secret file.
        rel = resolved.relative_to(self.root)
        for idx, part in enumerate(rel.parts):
            is_last = idx == len(rel.parts) - 1
            if part in BLOCKED_DIRS:
                raise SandboxViolation(f"Access denied: '{part}' is a protected directory.")
            if not is_last and part in IGNORED_DIRS:
                raise SandboxViolation(f"Access denied: directory '{part}' is excluded from sandbox inspection.")
            if _is_blocked_name(part):
                raise SandboxViolation(f"Access denied: '{part}' matches a protected credential or database pattern.")

        if resolved.is_dir() and not allow_dir:
            raise SandboxViolation(f"'{rel_path}' is a directory. Use /ls {rel_path} to list it.")
        return resolved

    def entries(self, rel_path: str = ".") -> tuple[str, list[str], list[str]]:
        """The folder's own path and what may be seen in it. Tells the model nothing."""
        target = self.root if rel_path.strip() in {"", "."} else self.resolve_safe_path(rel_path, allow_dir=True)
        if not target.is_dir():
            raise SandboxViolation(f"'{rel_path}' is not a directory.")

        dirs: list[str] = []
        files: list[str] = []
        for entry in sorted(target.iterdir(), key=lambda p: p.name.casefold()):
            name = entry.name
            if name in IGNORED_DIRS or _is_blocked_name(name):
                continue
            try:
                resolved = entry.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(self.root):
                continue
            (dirs if resolved.is_dir() else files).append(name)
        return "." if target == self.root else str(target.relative_to(self.root)), dirs, files

    def list_dir(self, rel_path: str = ".") -> str:
        header_path, dirs, files = self.entries(rel_path)
        combined = [f"{name}/" for name in dirs] + files
        shown = combined[:MAX_LIST_ENTRIES]
        lines = [f"[ls {header_path}] ({len(combined)} entries)"]
        lines.extend(f"  {item}" for item in shown)
        if len(combined) > MAX_LIST_ENTRIES:
            lines.append(f"  ... ({len(combined) - MAX_LIST_ENTRIES} more omitted)")
        result = "\n".join(lines)
        self.push_context(f"ls {header_path}", result)
        return result

    def _all_lines(self, rel_path: str) -> tuple[str, list[str]]:
        target = self.resolve_safe_path(rel_path, allow_dir=False)
        size = target.stat().st_size
        if size > MAX_FILE_BYTES:
            raise SandboxViolation(f"File '{rel_path}' exceeds the {MAX_FILE_BYTES // 1024} KiB read limit.")
        raw_bytes = target.read_bytes()
        if _is_binary(raw_bytes):
            raise SandboxViolation(f"File '{rel_path}' appears to be binary.")

        return str(target.relative_to(self.root)), raw_bytes.decode("utf-8", errors="replace").splitlines()

    def view_file(self, rel_path: str) -> dict[str, object]:
        """A whole file for the person's own eyes: the same jail and withheld credentials as `/read`, but it tells
        the model nothing, so looking around never pushes out what Spore was shown on purpose."""
        rel_str, all_lines = self._all_lines(rel_path)
        lines: list[list[object]] = []
        for line in redact("\n".join(f"{idx}: {text}" for idx, text in enumerate(all_lines, start=1))).split("\n"):
            numbered = re.match(r"(\d+): (.*)", line, re.S)
            # Something withheld may have swallowed a line's number with it.
            lines.append([int(numbered[1]), numbered[2]] if numbered else [None, line])
        return {"path": rel_str, "lines": lines if all_lines else []}

    def read_file(self, rel_path: str, *, start_line: int = 1, end_line: int | None = None) -> str:
        rel_str, all_lines = self._all_lines(rel_path)
        start = max(1, int(start_line))
        stop = min(len(all_lines), start + MAX_READ_LINES - 1 if end_line is None else min(int(end_line), start + MAX_READ_LINES - 1))
        body = "\n".join(f"{idx:>4}: {all_lines[idx - 1]}" for idx in range(start, stop + 1))
        safe_body = redact(body)
        header = f"[read {rel_str} L{start}-L{stop} of {len(all_lines)}]"
        output = f"{header}\n{safe_body}" if safe_body else f"{header}\n(empty)"
        self.push_context(f"read {rel_str} L{start}-L{stop}", output)
        return output

    def search(self, pattern: str, *, rel_path: str = ".", max_hits: int = MAX_SEARCH_HITS) -> str:
        clean_pattern = pattern.strip()
        if not clean_pattern:
            raise SandboxViolation("Search pattern cannot be empty.")
        try:
            rx = re.compile(clean_pattern, re.I)
        except re.error:
            rx = re.compile(re.escape(clean_pattern), re.I)

        start_dir = self.root if rel_path.strip() in {"", "."} else self.resolve_safe_path(rel_path, allow_dir=True)
        hits: list[str] = []
        limit = max(1, min(MAX_SEARCH_HITS, int(max_hits)))

        def _walk(path: Path) -> None:
            if len(hits) >= limit:
                return
            if path.is_file():
                candidates = [path]
            else:
                candidates = sorted(path.iterdir(), key=lambda p: p.name.casefold())
            for entry in candidates:
                if len(hits) >= limit:
                    return
                if entry.name in IGNORED_DIRS or _is_blocked_name(entry.name):
                    continue
                try:
                    resolved = entry.resolve(strict=True)
                except OSError:
                    continue
                if not resolved.is_relative_to(self.root):
                    continue
                if resolved.is_dir():
                    _walk(resolved)
                    continue
                if resolved.stat().st_size > MAX_FILE_BYTES:
                    continue
                raw = resolved.read_bytes()
                if _is_binary(raw):
                    continue
                rel_str = str(resolved.relative_to(self.root))
                for lineno, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), start=1):
                    if rx.search(line):
                        hits.append(f"{rel_str}:{lineno}: {redact(line.strip())[:160]}")
                        if len(hits) >= limit:
                            return

        _walk(start_dir)
        header = f"[grep {clean_pattern!r}] ({len(hits)} hit(s))"
        output = header + ("\n" + "\n".join(hits) if hits else "\n(no matches)")
        self.push_context(f"grep {clean_pattern}", output)
        return output

    def git_status(self) -> str:
        try:
            proc = subprocess.run(
                ["git", "-C", str(self.root), "status", "--short", "--branch"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise SandboxViolation(f"git status unavailable: {exc}") from exc
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "not a git repository").strip()
            raise SandboxViolation(f"git status failed: {err}")
        output = f"[git status]\n{redact(proc.stdout.strip() or '(clean working tree)')}"
        self.push_context("git status", output)
        return output

    def git_diff(self, rel_path: str | None = None) -> str:
        cmd = ["git", "-C", str(self.root), "diff", "--no-ext-diff"]
        label = "git diff"
        if rel_path and rel_path.strip():
            safe = self.resolve_safe_path(rel_path, allow_dir=True)
            rel_str = str(safe.relative_to(self.root))
            cmd.extend(["--", rel_str])
            label = f"git diff {rel_str}"
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise SandboxViolation(f"git diff unavailable: {exc}") from exc
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "git diff failed").strip()
            raise SandboxViolation(f"git diff failed: {err}")
        raw_diff = proc.stdout.strip()
        if not raw_diff:
            return f"[{label}]\n(no unstaged diff)"
        safe_diff = redact(raw_diff)
        if len(safe_diff) > MAX_DIFF_CHARS:
            safe_diff = safe_diff[:MAX_DIFF_CHARS] + "\n... [diff truncated]"
        output = f"[{label}]\n{safe_diff}"
        self.push_context(label, output)
        return output


def resolve_configured_workspace(explicit: str | Path | None = None) -> WorkspaceSandbox | None:
    raw = explicit if explicit is not None else os.environ.get(WORKSPACE_ENV, "").strip()
    if not raw:
        return None
    return WorkspaceSandbox(raw)
