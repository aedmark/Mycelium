"""Phase 6 (P6-02): Opt-in staged patch workflow for Spore with confirmation & rollback.

Design guarantees:
- Zero unconfirmed disk mutations: patches are validated and diffed strictly in memory first.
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
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mycelium.chat_intake import has_credential
from mycelium.turn_guard import TurnTimeout
from .runner import TestCommand, TestRunner, parse_test_args
from .sandbox import SandboxViolation, WorkspaceSandbox

VERIFY_CMD_ENV = "SPORE_VERIFY_CMD"


class PatchProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, max_length=260)
    old_text: str = Field(min_length=1)
    new_text: str
    rationale: str = Field(default="", max_length=300)


PATCH_PROPOSAL_SCHEMA = PatchProposal.model_json_schema()


@dataclass(frozen=True)
class StagedPatch:
    rel_path: str
    target: Path
    base_sha256: str
    old_text: str
    new_text: str
    updated_content: str
    diff: str
    rationale: str = ""


@dataclass(frozen=True)
class _AppliedWrite:
    """What one successful apply changed, kept until the turn that made it commits."""

    patch: StagedPatch
    target: Path
    before_bytes: bytes
    after_sha256: str


@dataclass(frozen=True)
class PatchApplyResult:
    applied: bool
    rolled_back: bool
    message: str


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
    """Stages, previews, confirms, and rolls back single-file patches inside a WorkspaceSandbox."""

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
        self.staged: StagedPatch | None = None
        self.last_applied: _AppliedWrite | None = None

    def forget_applied(self) -> None:
        """The turn that applied the last patch has committed; its write is now settled."""
        self.last_applied = None

    def revert_applied(self) -> bool:
        """Undo the last apply because its turn was abandoned, and stage the patch again.

        The write is only undone while the file still holds exactly what the apply wrote, so an
        edit made after it (by the user or another tool) is never clobbered.
        """
        applied = self.last_applied
        self.last_applied = None
        if applied is None:
            return False
        try:
            current = applied.target.read_bytes()
        except OSError:
            return False
        if _sha256(current) != applied.after_sha256:
            return False
        applied.target.write_bytes(applied.before_bytes)
        self.staged = applied.patch
        return True

    def discard(self) -> bool:
        had = self.staged is not None
        self.staged = None
        return had

    def stage(self, proposal: PatchProposal) -> StagedPatch:
        target = self.sandbox.resolve_safe_path(proposal.path, allow_dir=False)
        if has_credential(proposal.new_text):
            raise SandboxViolation("Proposed patch appears to contain a credential and was refused.")

        raw_bytes = target.read_bytes()
        if b"\x00" in raw_bytes[:4096]:
            raise SandboxViolation(f"Cannot patch binary file: {proposal.path}")
        original = raw_bytes.decode("utf-8")

        occurrences = original.count(proposal.old_text)
        if occurrences == 0:
            raise SandboxViolation(f"Target snippet not found in '{proposal.path}'.")
        if occurrences > 1:
            raise SandboxViolation(
                f"Target snippet matched {occurrences} times in '{proposal.path}'; provide more context."
            )

        if proposal.old_text == proposal.new_text:
            raise SandboxViolation("Proposed patch makes no textual changes and was not staged.")

        updated = original.replace(proposal.old_text, proposal.new_text, 1)
        rel_str = str(target.relative_to(self.sandbox.root))
        diff_lines = list(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                updated.splitlines(keepends=True),
                fromfile=f"a/{rel_str}",
                tofile=f"b/{rel_str}",
            )
        )
        diff_text = "".join(diff_lines).strip() or "(no textual changes)"
        patch = StagedPatch(
            rel_path=rel_str,
            target=target,
            base_sha256=_sha256(raw_bytes),
            old_text=proposal.old_text,
            new_text=proposal.new_text,
            updated_content=updated,
            diff=diff_text,
            rationale=proposal.rationale.strip(),
        )
        self.staged = patch
        return patch

    def propose_with_llm(self, instruction: str, llm: Any) -> StagedPatch:
        context = self.sandbox.format_context()
        if not context:
            raise SandboxViolation(
                "Inspect a file first with /read <path> so Spore has exact code to anchor the patch."
            )
        prompt = (
            "Propose ONE exact, surgical patch to a file shown in the inspected workspace context.\n"
            "Return JSON matching the schema with: path (relative workspace path), old_text (exact verbatim "
            "substring appearing once in the file), new_text (replacement text), and rationale.\n"
            "Never include secrets, tokens, or unrelated edits.\n\n"
            f"{context}\n\n"
            f"INSTRUCTION: {instruction}\n"
        )
        try:
            raw = llm.generate(prompt, temperature=0.0, response_schema=PATCH_PROPOSAL_SCHEMA)
        except TypeError:
            raw = llm.generate(prompt)
        if not raw:
            raise SandboxViolation("Model returned no patch proposal.")
        try:
            proposal = PatchProposal.model_validate_json(raw)
        except ValidationError:
            match = re.search(r"\{.*\}", str(raw), re.S)
            if not match:
                raise SandboxViolation("Model did not return valid patch proposal JSON.") from None
            try:
                proposal = PatchProposal.model_validate_json(match.group(0))
            except ValidationError as exc:
                raise SandboxViolation(f"Invalid patch proposal: {exc}") from exc
        return self.stage(proposal)

    def apply_staged(self, aborted: Callable[[], bool] | None = None) -> PatchApplyResult:
        """Write the staged patch, verify it, and roll back on failure.

        `aborted` is the turn lease's flag. A turn the caller has stopped waiting for must leave the
        workspace as it found it: no write if it is already abandoned, and the original bytes restored
        (with the patch staged again) if it is abandoned during verification. Either way TurnTimeout
        is raised so the engine restores its own state too.
        """
        self.last_applied = None
        if self.staged is None:
            return PatchApplyResult(applied=False, rolled_back=False, message="No staged patch waiting.")

        patch = self.staged
        # Re-verify jail and base hash immediately before writing.
        resolved = self.sandbox.resolve_safe_path(patch.rel_path, allow_dir=False)
        before_bytes = resolved.read_bytes()
        if _sha256(before_bytes) != patch.base_sha256:
            self.staged = None
            return PatchApplyResult(
                applied=False,
                rolled_back=False,
                message=f"[Patch Aborted] '{patch.rel_path}' changed on disk since staging. Re-read and re-stage.",
            )

        if aborted is not None and aborted():
            raise TurnTimeout()

        after_bytes = patch.updated_content.encode("utf-8")
        resolved.write_bytes(after_bytes)

        # Run optional verification; roll back automatically on failure.
        verify_outcome: tuple[bool, str] | None = None
        if self.verify_fn is not None:
            verify_outcome = self.verify_fn(self.sandbox.root)
        else:
            verify_outcome = _default_verify_runner(self.sandbox, self.runner, aborted)

        if aborted is not None and aborted():
            # Nobody is waiting for this verdict. Put the file back and keep the patch staged,
            # so the next /confirm starts from the same world this one found.
            resolved.write_bytes(before_bytes)
            raise TurnTimeout()

        if verify_outcome is not None:
            ok, output = verify_outcome
            if not ok:
                resolved.write_bytes(before_bytes)
                self.staged = None
                detail = f"\n{output}" if output else ""
                return PatchApplyResult(
                    applied=False,
                    rolled_back=True,
                    message=f"[Patch Rolled Back] Verification failed after patching '{patch.rel_path}'; original file restored.{detail}",
                )

        self.staged = None
        self.last_applied = _AppliedWrite(patch, resolved, before_bytes, _sha256(after_bytes))
        return PatchApplyResult(
            applied=True,
            rolled_back=False,
            message=f"[Patch Applied] Updated '{patch.rel_path}' inside workspace.",
        )
