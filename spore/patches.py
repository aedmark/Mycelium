"""Phase 6 (P6-02) and Phase 9 (P9-02): staged patch sets for Spore with confirmation & rollback.

A patch set is one or more exact-substring edits across up to MAX_FILES files, staged and applied as a
unit: like a fruiting body, it either emerges whole or not at all.

Design guarantees:
- Zero unconfirmed disk mutations: patches are validated and diffed strictly in memory first.
- A set lands whole or not at all: every file is re-hashed before any write, and every touched file is
  restored if verification fails or the turn is abandoned.
- Every target path passes through `WorkspaceSandbox.resolve_safe_path()` (blocking traversal,
  symlink escapes, `.env`, `.db`, `.git`, and binary files).
- Rejects credential-bearing replacement text (`has_credential`).
- Checks SHA-256 base hash before writing so stale diffs never clobber concurrent edits.
- Optional verification hook (`verify_fn`, or `SPORE_VERIFY_CMD` run through the same jailed
  `TestRunner` policy as `/test`) automatically restores original file bytes on verification failure.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mycelium.chat_intake import has_credential
from mycelium.turn_guard import TurnTimeout
from .runner import TestCommand, TestRunner, parse_test_args
from .sandbox import SandboxViolation, WorkspaceSandbox

VERIFY_CMD_ENV = "SPORE_VERIFY_CMD"


MAX_EDITS = 12
MAX_FILES = 6
MAX_SET_DIFF_CHARS = 12_000


class FileEdit(BaseModel):
    """One exact-substring replacement in one file."""

    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=260)
    old_text: str = Field(min_length=1)
    new_text: str


class PatchProposal(FileEdit):
    """The original single-file shape, still accepted from older prompts and models."""

    rationale: str = Field(default="", max_length=300)


class PatchSetProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edits: list[FileEdit] = Field(min_length=1, max_length=MAX_EDITS)
    rationale: str = Field(default="", max_length=400)

    @classmethod
    def from_single(cls, proposal: PatchProposal) -> "PatchSetProposal":
        edit = FileEdit(path=proposal.path, old_text=proposal.old_text, new_text=proposal.new_text)
        return cls(edits=[edit], rationale=proposal.rationale)


PATCH_PROPOSAL_SCHEMA = PatchProposal.model_json_schema()
PATCH_SET_SCHEMA = PatchSetProposal.model_json_schema()


@dataclass(frozen=True)
class StagedFile:
    rel_path: str
    target: Path
    base_sha256: str
    original_bytes: bytes
    updated_content: str
    diff: str
    edit_count: int

    @property
    def updated_bytes(self) -> bytes:
        return self.updated_content.encode("utf-8")


@dataclass(frozen=True)
class StagedPatchSet:
    files: tuple[StagedFile, ...]
    diff: str
    rationale: str = ""

    @property
    def rel_paths(self) -> list[str]:
        return [f.rel_path for f in self.files]

    @property
    def rel_path(self) -> str:
        """One-line name for replies and the sidebar: the file, or a count for a set."""
        return self.files[0].rel_path if len(self.files) == 1 else f"{len(self.files)} files"

    @property
    def summary(self) -> str:
        if len(self.files) == 1:
            return self.files[0].rel_path
        return f"{len(self.files)} files ({', '.join(self.rel_paths)})"


# Kept for callers that imported the single-file name.
StagedPatch = StagedPatchSet


@dataclass(frozen=True)
class _AppliedWrite:
    """What one successful apply changed, kept until the turn that made it commits."""

    patch: StagedPatchSet
    writes: tuple[tuple[Path, bytes, str], ...]  # (target, before_bytes, after_sha256)


@dataclass(frozen=True)
class PatchApplyResult:
    applied: bool
    rolled_back: bool
    message: str
    files: tuple[str, ...] = field(default_factory=tuple)


def _parse_proposal(raw: str) -> PatchSetProposal:
    """Accept a patch set, or the legacy single-file object wrapped as a set of one."""
    for model in (PatchSetProposal, PatchProposal):
        try:
            parsed = model.model_validate_json(raw)
        except ValidationError:
            continue
        return parsed if isinstance(parsed, PatchSetProposal) else PatchSetProposal.from_single(parsed)
    raise ValueError("not a patch proposal")


def inspected_paths(sandbox: WorkspaceSandbox) -> list[str]:
    """Workspace files whose code the model has actually seen this session (the anchor rule).

    A `/read` snippet anchors its file; a `/grep` or `/git diff` snippet anchors every file it shows
    lines from. `/ls` and `/test` output name files without showing their code, so they anchor nothing.
    """
    seen: list[str] = []

    def add(rel: str) -> None:
        if rel and rel not in seen:
            seen.append(rel)

    for snippet in sandbox.context_buffer:
        label = snippet.label
        if label.startswith("read "):
            add(label[len("read "):].rsplit(" L", 1)[0])
        elif label.startswith("grep "):
            for line in snippet.content.splitlines()[1:]:
                match = re.match(r"(.+?):\d+: ", line)
                if match:
                    add(match.group(1))
        elif label.startswith("git diff"):
            for match in re.finditer(r"^\+\+\+ b/(.+)$", snippet.content, re.M):
                add(match.group(1).strip())
    return seen


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def parse_verify_cmd(sandbox: WorkspaceSandbox) -> TestCommand | None:
    """Validate `SPORE_VERIFY_CMD` through the `/test` policy; None when it is unset.

    Verification runs the same workspace code `/test` does, so it earns no looser rules: `python`,
    `python3`, and `npm` (inline-code escape hatches the old binary-name allowlist accepted) are refused.
    """
    raw_cmd = os.environ.get(VERIFY_CMD_ENV, "").strip()
    if not raw_cmd:
        return None
    try:
        tokens = shlex.split(raw_cmd)
    except ValueError as exc:
        raise SandboxViolation(f"{VERIFY_CMD_ENV} could not be parsed: {exc}") from exc
    if not tokens:
        return None
    try:
        return parse_test_args(sandbox, tokens)
    except SandboxViolation as exc:
        raise SandboxViolation(f"{VERIFY_CMD_ENV} refused: {exc}") from exc


def _default_verify_runner(
    sandbox: WorkspaceSandbox,
    runner: TestRunner | None = None,
    aborted: Callable[[], bool] | None = None,
) -> tuple[bool, str] | None:
    """Run `SPORE_VERIFY_CMD` in the jailed runner. A refused or missing command counts as a failure,
    so a misconfigured check rolls the patch back rather than letting it land unverified."""
    try:
        cmd = parse_verify_cmd(sandbox)
    except SandboxViolation as exc:
        return False, str(exc)
    if cmd is None:
        return None
    active = runner if runner is not None else TestRunner(sandbox)
    try:
        result = active.run(cmd, aborted=aborted)
    except SandboxViolation as exc:
        return False, str(exc)
    if result.passed:
        return True, result.tail
    outcome = "timed out" if result.timed_out else f"exit {result.exit_code}"
    return False, f"[verify {cmd.display} -> {outcome}]\n{result.tail}".rstrip()


class PatchStager:
    """Stages, previews, confirms, and rolls back patch sets inside a WorkspaceSandbox."""

    def __init__(
        self,
        sandbox: WorkspaceSandbox,
        *,
        verify_fn: Callable[[Path], tuple[bool, str]] | None = None,
        runner: TestRunner | None = None,
    ):
        self.sandbox = sandbox
        self.verify_fn = verify_fn
        self.runner = runner
        self.staged: StagedPatchSet | None = None
        self.last_applied: _AppliedWrite | None = None

    def forget_applied(self) -> None:
        """The turn that applied the last patch has committed; its write is now settled."""
        self.last_applied = None

    def revert_applied(self) -> bool:
        """Undo the last apply because its turn was abandoned, and stage the patch again.

        The set is only undone while every file still holds exactly what the apply wrote. If any file
        changed since, nothing is touched: a half-undone set would be worse than a whole one, and an
        edit made after the apply must never be clobbered.
        """
        applied = self.last_applied
        self.last_applied = None
        if applied is None:
            return False
        try:
            for target, _before, after_sha in applied.writes:
                if _sha256(target.read_bytes()) != after_sha:
                    return False
        except OSError:
            return False
        for target, before, _after_sha in applied.writes:
            target.write_bytes(before)
        self.staged = applied.patch
        return True

    def discard(self) -> bool:
        had = self.staged is not None
        self.staged = None
        return had

    def stage(
        self,
        proposal: PatchProposal | PatchSetProposal,
        *,
        require_anchor: bool = False,
    ) -> StagedPatchSet:
        """Validate a proposal fully in memory and stage it. Nothing is written.

        Edits to the same file apply in the order given, each to the result of the one before, and
        each `old_text` must match exactly once at that point. With `require_anchor`, every target file
        must be one the model has seen in the inspected context.
        """
        patch_set = proposal if isinstance(proposal, PatchSetProposal) else PatchSetProposal.from_single(proposal)
        rationale = patch_set.rationale.strip()

        anchored = inspected_paths(self.sandbox) if require_anchor else None
        groups: dict[Path, dict[str, Any]] = {}
        for edit in patch_set.edits:
            target = self.sandbox.resolve_safe_path(edit.path, allow_dir=False)
            rel_str = str(target.relative_to(self.sandbox.root))
            if anchored is not None and rel_str not in anchored:
                raise SandboxViolation(
                    f"'{rel_str}' has not been inspected. /read it (or /grep for it) before patching it."
                )
            if has_credential(edit.new_text):
                raise SandboxViolation("Proposed patch appears to contain a credential and was refused.")
            if edit.old_text == edit.new_text:
                raise SandboxViolation(
                    f"An edit to '{rel_str}' makes no textual changes; the patch was not staged."
                )
            if target not in groups:
                if len(groups) >= MAX_FILES:
                    raise SandboxViolation(f"A patch set may touch at most {MAX_FILES} files.")
                raw_bytes = target.read_bytes()
                if b"\x00" in raw_bytes[:4096]:
                    raise SandboxViolation(f"Cannot patch binary file: {rel_str}")
                try:
                    original = raw_bytes.decode("utf-8")
                except UnicodeDecodeError as exc:
                    raise SandboxViolation(f"Cannot patch non-UTF-8 file: {rel_str}") from exc
                groups[target] = {"rel": rel_str, "raw": raw_bytes, "original": original, "content": original, "edits": 0}
            group = groups[target]
            occurrences = group["content"].count(edit.old_text)
            if occurrences == 0:
                raise SandboxViolation(f"Target snippet not found in '{rel_str}'.")
            if occurrences > 1:
                raise SandboxViolation(
                    f"Target snippet matched {occurrences} times in '{rel_str}'; provide more context."
                )
            group["content"] = group["content"].replace(edit.old_text, edit.new_text, 1)
            group["edits"] += 1

        staged_files: list[StagedFile] = []
        for target, group in sorted(groups.items(), key=lambda item: item[1]["rel"]):
            rel_str = group["rel"]
            if group["content"] == group["original"]:
                raise SandboxViolation(f"The edits to '{rel_str}' cancel out; the patch was not staged.")
            diff_text = "".join(
                difflib.unified_diff(
                    group["original"].splitlines(keepends=True),
                    group["content"].splitlines(keepends=True),
                    fromfile=f"a/{rel_str}",
                    tofile=f"b/{rel_str}",
                )
            ).strip()
            staged_files.append(
                StagedFile(
                    rel_path=rel_str,
                    target=target,
                    base_sha256=_sha256(group["raw"]),
                    original_bytes=group["raw"],
                    updated_content=group["content"],
                    diff=diff_text,
                    edit_count=group["edits"],
                )
            )

        combined = "\n".join(f.diff for f in staged_files)
        if len(combined) > MAX_SET_DIFF_CHARS:
            raise SandboxViolation(
                f"The combined diff is {len(combined):,} characters; the limit is {MAX_SET_DIFF_CHARS:,}. "
                "Split the change into smaller patches."
            )
        patch = StagedPatchSet(files=tuple(staged_files), diff=combined, rationale=rationale)
        self.staged = patch
        return patch

    def propose_with_llm(self, instruction: str, llm: Any) -> StagedPatchSet:
        context = self.sandbox.format_context()
        if not context:
            raise SandboxViolation(
                "Inspect a file first with /read <path> so Spore has exact code to anchor the patch."
            )
        allowed = inspected_paths(self.sandbox)
        if not allowed:
            raise SandboxViolation(
                "No file's code is in the inspected context. /read the file(s) to change before /patch."
            )
        prompt = (
            "Propose an exact, surgical patch set to files shown in the inspected workspace context.\n"
            'Return JSON matching the schema: {"edits": [{"path", "old_text", "new_text"}, ...], "rationale"}.\n'
            "- path: a relative workspace path from the allowed list below.\n"
            "- old_text: an exact verbatim substring that appears once in the file at that point; several "
            "edits to one file apply in order, each to the result of the one before.\n"
            f"- Use as few edits as the change needs (at most {MAX_EDITS} across {MAX_FILES} files).\n"
            "Never include secrets, tokens, or unrelated edits.\n\n"
            f"ALLOWED FILES: {', '.join(allowed)}\n\n"
            f"{context}\n\n"
            f"INSTRUCTION: {instruction}\n"
        )
        try:
            raw = llm.generate(prompt, temperature=0.0, response_schema=PATCH_SET_SCHEMA)
        except TypeError:
            raw = llm.generate(prompt)
        if not raw:
            raise SandboxViolation("Model returned no patch proposal.")
        try:
            proposal = _parse_proposal(str(raw))
        except ValueError:
            match = re.search(r"\{.*\}", str(raw), re.S)
            if not match:
                raise SandboxViolation("Model did not return valid patch proposal JSON.") from None
            try:
                proposal = _parse_proposal(match.group(0))
            except ValueError:
                raise SandboxViolation("Model did not return a valid patch proposal.") from None
        return self.stage(proposal, require_anchor=True)

    def _restore(self, writes: list[tuple[Path, bytes]]) -> None:
        for target, before in reversed(writes):
            target.write_bytes(before)

    def apply_staged(self, aborted: Callable[[], bool] | None = None) -> PatchApplyResult:
        """Write the staged set, verify it, and roll every file back on failure.

        `aborted` is the turn lease's flag. A turn the caller has stopped waiting for must leave the
        workspace as it found it: no write if it is already abandoned, and the original bytes restored
        (with the patch staged again) if it is abandoned during verification. Either way TurnTimeout
        is raised so the engine restores its own state too.
        """
        self.last_applied = None
        if self.staged is None:
            return PatchApplyResult(applied=False, rolled_back=False, message="No staged patch waiting.")

        patch = self.staged
        names = tuple(patch.rel_paths)
        quoted = ", ".join(f"'{n}'" for n in names)

        # Precheck every file before writing any: jail and base hash, so a stale set writes nothing.
        targets: list[tuple[StagedFile, Path]] = []
        stale: list[str] = []
        for staged_file in patch.files:
            resolved = self.sandbox.resolve_safe_path(staged_file.rel_path, allow_dir=False)
            if _sha256(resolved.read_bytes()) != staged_file.base_sha256:
                stale.append(staged_file.rel_path)
            targets.append((staged_file, resolved))
        if stale:
            self.staged = None
            stale_names = ", ".join(f"'{n}'" for n in stale)
            return PatchApplyResult(
                applied=False,
                rolled_back=False,
                message=f"[Patch Aborted] {stale_names} changed on disk since staging. Nothing was written. Re-read and re-stage.",
                files=names,
            )

        if aborted is not None and aborted():
            raise TurnTimeout()

        written: list[tuple[Path, bytes]] = []
        applied_writes: list[tuple[Path, bytes, str]] = []
        for staged_file, resolved in targets:
            after = staged_file.updated_bytes
            resolved.write_bytes(after)
            written.append((resolved, staged_file.original_bytes))
            applied_writes.append((resolved, staged_file.original_bytes, _sha256(after)))

        # Run optional verification; roll back automatically on failure.
        verify_outcome: tuple[bool, str] | None = None
        if self.verify_fn is not None:
            verify_outcome = self.verify_fn(self.sandbox.root)
        else:
            verify_outcome = _default_verify_runner(self.sandbox, self.runner, aborted)

        if aborted is not None and aborted():
            # Nobody is waiting for this verdict. Put every file back and keep the set staged,
            # so the next /confirm starts from the same world this one found.
            self._restore(written)
            raise TurnTimeout()

        if verify_outcome is not None:
            ok, output = verify_outcome
            if not ok:
                self._restore(written)
                self.staged = None
                detail = f"\n{output}" if output else ""
                restored = "original file restored" if len(names) == 1 else "original files restored"
                return PatchApplyResult(
                    applied=False,
                    rolled_back=True,
                    message=f"[Patch Rolled Back] Verification failed after patching {quoted}; {restored}.{detail}",
                    files=names,
                )

        self.staged = None
        self.last_applied = _AppliedWrite(patch, tuple(applied_writes))
        if len(names) == 1:
            message = f"[Patch Applied] Updated '{names[0]}' inside workspace."
        else:
            message = f"[Patch Applied] Updated {len(names)} files inside workspace: {', '.join(names)}."
        return PatchApplyResult(applied=True, rolled_back=False, message=message, files=names)
