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
import tempfile
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from mycelium.chat_intake import has_credential
from mycelium.generation import call_model
from mycelium.turn_guard import TurnTimeout
from .runner import TestCommand, TestRunner, parse_test_args
from .sandbox import SandboxViolation, WorkspaceSandbox

VERIFY_CMD_ENV = "SPORE_VERIFY_CMD"


MAX_EDITS = 12
MAX_FILES = 6
MAX_SET_DIFF_CHARS = 12_000
# Token cap for a /patch proposal. gemma4:12b at temperature 0 can loop until the context fills (about 3,800
# tokens, 75 s); the largest real proposal in the P10-02 run was 850 tokens, a full rewrite of a tiny file.
PATCH_TOKEN_FLOOR = 1_536
PATCH_CHARS_PER_TOKEN = 2.5  # conservative for code inside JSON strings (observed about 3.1)


def patch_token_cap(context_chars: int) -> int:
    """Room for every inspected character twice (old_text and new_text) plus JSON, never below the floor."""
    return max(PATCH_TOKEN_FLOOR, int((2 * context_chars + 2_000) / PATCH_CHARS_PER_TOKEN))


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

    @cached_property
    def rows(self) -> list[list[object]]:
        """What will change, for the person who decides: ``[mark, old line, new line, text]`` with a little around it.

        The unified diff is for the model. It runs the last two lines together when a file ends without a line
        break, and hides a changed line ending, neither of which someone should have to guess at before applying.
        """
        before, after = self.original_bytes.decode("utf-8").split("\n"), self.updated_content.split("\n")
        # A last line break leaves an empty piece behind it, which is not a line.
        ended = [lines[-1] == "" for lines in (before, after)]
        for lines, had in zip((before, after), ended):
            if had:
                lines.pop()
        rows: list[list[object]] = []
        for group in difflib.SequenceMatcher(None, before, after).get_grouped_opcodes(3):
            if rows:
                rows.append(["gap", None, None, ""])
            for tag, i1, i2, j1, j2 in group:
                if tag == "equal":
                    rows += [["", i + 1, j1 + i - i1 + 1, before[i]] for i in range(i1, i2)]
                    continue
                rows += [["del", i + 1, None, before[i]] for i in range(i1, i2)]
                rows += [["add", None, j + 1, after[j]] for j in range(j1, j2)]
        if ended[0] != ended[1]:
            rows.append(["note", None, None, f"The line break at the end of the file is {'removed' if ended[0] else 'added'}."])
        return rows

    @property
    def updated_bytes(self) -> bytes:
        return self.updated_content.encode("utf-8")


class RepairableRefusal(SandboxViolation):
    """A refusal the model can fix by trying again with the reason in hand (P10-06).

    Credential, binary-file and restore-pending refusals stay plain ``SandboxViolation``: retrying cannot
    make them safe, so they are never repaired.
    """


@dataclass(frozen=True)
class StagedPatchSet:
    files: tuple[StagedFile, ...]
    diff: str
    rationale: str = ""
    # The /patch instruction behind this set, so a failed verification can ask for a repair of the same intent.
    instruction: str = ""
    # Staged by a verify repair (P10-06): such a set is never repaired again, which bounds the loop.
    repaired: bool = False

    @cached_property
    def id(self) -> str:
        """Names this exact change to these exact files, so an approval can say which change was looked at."""
        parts = [part for f in self.files for part in (f.rel_path, f.base_sha256, _sha256(f.updated_bytes))]
        return _sha256("\0".join(parts).encode())[:16]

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
class _FileSnapshot:
    """A file's bytes and permission bits as they were before Spore touched it."""

    rel_path: str
    target: Path
    before_bytes: bytes
    mode: int


@dataclass(frozen=True)
class _AppliedWrite:
    """What one successful apply changed, kept until the turn that made it commits."""

    patch: StagedPatchSet
    writes: tuple[tuple[_FileSnapshot, str], ...]  # (snapshot, after_sha256)


@dataclass(frozen=True)
class PatchApplyResult:
    applied: bool
    rolled_back: bool
    message: str
    files: tuple[str, ...] = field(default_factory=tuple)
    partial: bool = False


def _atomic_write(target: Path, data: bytes, mode: int) -> None:
    """Replace `target` whole: write a sibling temp file, fsync it, then rename it over the original.

    A reader (a test run, an editor) sees either the old file or the new one, never half of each,
    and the permission bits (an executable script stays executable) carry over.
    """
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.", suffix=".spore-tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _partial_message(failed: list[tuple[_FileSnapshot, str]], lead: str) -> str:
    lines = [f"[Patch Set PARTIAL] {lead} These files could not be restored and may hold patched content:"]
    for snap, err in failed:
        lines.append(f"  {snap.rel_path} (original sha256 {_sha256(snap.before_bytes)[:16]}…): {err}")
    lines.append("Spore still holds their original bytes. Fix the cause (permissions, disk space), then send /restore.")
    return "\n".join(lines)


def _parse_proposal(raw: str) -> PatchSetProposal:
    """Accept a patch set, or the legacy single-file object wrapped as a set of one."""
    for model in (PatchSetProposal, PatchProposal):
        try:
            parsed = model.model_validate_json(raw)
        except ValidationError:
            continue
        return parsed if isinstance(parsed, PatchSetProposal) else PatchSetProposal.from_single(parsed)
    raise ValueError("not a patch proposal")


def _eof_tail_match(content: str, old_text: str) -> tuple[str, str] | None:
    """Match an ``old_text`` whose only difference is blank lines past the end of the file.

    Models often end the last edit with ``"\n\n"`` as if another line followed; the P10-06 run found two
    correct patches refused for exactly that. The rest of ``old_text`` must still match exactly once and
    end the file, so nothing else is loosened. Returns ``(before, trailing_newlines)``.
    """
    trimmed = old_text.rstrip("\n")
    if trimmed == old_text or not trimmed or content.count(trimmed) != 1:
        return None
    idx = content.index(trimmed)
    after = content[idx + len(trimmed):]
    if after.strip("\n") or len(after) >= len(old_text) - len(trimmed):
        # Text follows the match, or the file already has every newline asked for (then it would have matched).
        return None
    return content[:idx], after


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
        # The set and verify output of the last rolled-back /confirm, for a verify repair (P10-06).
        self.last_verify_failure: tuple[StagedPatchSet, str] | None = None
        # Snapshots a rollback could not write back. Until /restore succeeds, nothing new is staged
        # or applied, so a half-restored workspace is never built on.
        self.pending_restore: list[_FileSnapshot] = []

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
            for snap, after_sha in applied.writes:
                if _sha256(snap.target.read_bytes()) != after_sha:
                    return False
        except OSError:
            return False
        failed = self._restore([snap for snap, _ in applied.writes])
        if failed:
            # Nobody is waiting for this turn, so the warning lives in workspace_status until /restore.
            return False
        self.staged = applied.patch
        return True

    def _restore(self, snapshots: list[_FileSnapshot]) -> list[tuple[_FileSnapshot, str]]:
        """Put every snapshot back, newest first. Failures are kept for /restore, never dropped."""
        failed: list[tuple[_FileSnapshot, str]] = []
        for snap in reversed(snapshots):
            try:
                _atomic_write(snap.target, snap.before_bytes, snap.mode)
            except OSError as exc:
                failed.append((snap, exc.strerror or str(exc)))
        failed.reverse()
        self.pending_restore = [snap for snap, _ in failed]
        return failed

    def retry_restore(self) -> PatchApplyResult:
        """`/restore`: try again to put back files a failed rollback left patched."""
        if not self.pending_restore:
            return PatchApplyResult(applied=False, rolled_back=False, message="[Sandbox] Nothing is waiting to be restored.")
        snapshots = list(self.pending_restore)
        names = tuple(s.rel_path for s in snapshots)
        failed = self._restore(snapshots)
        if failed:
            return PatchApplyResult(
                applied=False,
                rolled_back=False,
                partial=True,
                files=names,
                message=_partial_message(failed, "Restore failed again."),
            )
        return PatchApplyResult(
            applied=False,
            rolled_back=True,
            files=names,
            message=f"[Patch Restored] Original bytes restored for {', '.join(names)}.",
        )

    def _refuse_if_restore_pending(self) -> None:
        if self.pending_restore:
            names = ", ".join(s.rel_path for s in self.pending_restore)
            raise SandboxViolation(f"{names} still hold(s) patched content from a failed rollback. Send /restore first.")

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
        self._refuse_if_restore_pending()
        patch_set = proposal if isinstance(proposal, PatchSetProposal) else PatchSetProposal.from_single(proposal)
        rationale = patch_set.rationale.strip()

        anchored = inspected_paths(self.sandbox) if require_anchor else None
        groups: dict[Path, dict[str, Any]] = {}
        for edit in patch_set.edits:
            target = self.sandbox.resolve_safe_path(edit.path, allow_dir=False)
            rel_str = str(target.relative_to(self.sandbox.root))
            if anchored is not None and rel_str not in anchored:
                raise RepairableRefusal(
                    f"'{rel_str}' has not been inspected. /read it (or /grep for it) before patching it."
                )
            if has_credential(edit.new_text):
                raise SandboxViolation("Proposed patch appears to contain a credential and was refused.")
            if edit.old_text == edit.new_text:
                raise RepairableRefusal(
                    f"An edit to '{rel_str}' makes no textual changes; the patch was not staged."
                )
            if target not in groups:
                if len(groups) >= MAX_FILES:
                    raise RepairableRefusal(f"A patch set may touch at most {MAX_FILES} files.")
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
            if occurrences == 0 and (tail := _eof_tail_match(group["content"], edit.old_text)) is not None:
                group["content"] = tail[0] + edit.new_text.rstrip("\n") + tail[1]
                group["edits"] += 1
                continue
            if occurrences == 0:
                raise RepairableRefusal(f"Target snippet not found in '{rel_str}'.")
            if occurrences > 1:
                raise RepairableRefusal(
                    f"Target snippet matched {occurrences} times in '{rel_str}'; provide more context."
                )
            group["content"] = group["content"].replace(edit.old_text, edit.new_text, 1)
            group["edits"] += 1

        staged_files: list[StagedFile] = []
        for target, group in sorted(groups.items(), key=lambda item: item[1]["rel"]):
            rel_str = group["rel"]
            if group["content"] == group["original"]:
                raise RepairableRefusal(f"The edits to '{rel_str}' cancel out; the patch was not staged.")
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
            raise RepairableRefusal(
                f"The combined diff is {len(combined):,} characters; the limit is {MAX_SET_DIFF_CHARS:,}. "
                "Split the change into smaller patches."
            )
        patch = StagedPatchSet(files=tuple(staged_files), diff=combined, rationale=rationale)
        self.staged = patch
        return patch

    def propose_with_llm(
        self,
        instruction: str,
        llm: Any,
        *,
        ledger: Any = None,
        traces: Any = None,
        repair_note: str | None = None,
        repaired: bool = False,
    ) -> StagedPatchSet:
        """Ask the model for a patch set and stage it.

        ``repair_note`` carries why the previous attempt failed (P10-06); ``repaired`` marks a verify repair,
        so the engine never repairs that set a second time.
        """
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
            + (f"PREVIOUS ATTEMPT:\n{repair_note}\n\n" if repair_note else "")
            + f"INSTRUCTION: {instruction}\n"
        )
        cap = patch_token_cap(len(context))
        result = call_model(
            llm, prompt, role="patch", temperature=0.0, base_temperature=0.0,
            response_schema=PATCH_SET_SCHEMA, ledger=ledger, traces=traces, max_tokens=cap,
        )
        if result.done_reason == "length":
            raise RepairableRefusal(
                f"The model's patch reached the {cap}-token limit before finishing, often a sign it was "
                "repeating itself. Nothing was staged; try a narrower instruction."
            )
        raw = result.text
        if not raw:
            raise SandboxViolation("Model returned no patch proposal.")
        try:
            proposal = _parse_proposal(str(raw))
        except ValueError:
            match = re.search(r"\{.*\}", str(raw), re.S)
            if not match:
                raise RepairableRefusal("Model did not return valid patch proposal JSON.") from None
            try:
                proposal = _parse_proposal(match.group(0))
            except ValueError:
                raise RepairableRefusal("Model did not return a valid patch proposal.") from None
        staged = replace(self.stage(proposal, require_anchor=True), instruction=instruction, repaired=repaired)
        self.staged = staged
        return staged

    def apply_staged(self, aborted: Callable[[], bool] | None = None) -> PatchApplyResult:
        """Write the staged set, verify it, and roll every file back on failure.

        `aborted` is the turn lease's flag. A turn the caller has stopped waiting for must leave the
        workspace as it found it: no write if it is already abandoned, and the original bytes restored
        (with the patch staged again) if it is abandoned during verification. Either way TurnTimeout
        is raised so the engine restores its own state too.

        POSIX offers no multi-file transaction, so "atomic" means: each file is swapped whole, every
        file is updated or every file is put back, and a put-back that fails is reported as PARTIAL
        and kept for /restore, never silently dropped.
        """
        self.last_applied = None
        self.last_verify_failure = None
        self._refuse_if_restore_pending()
        if self.staged is None:
            return PatchApplyResult(applied=False, rolled_back=False, message="No staged patch waiting.")

        patch = self.staged
        names = tuple(patch.rel_paths)
        quoted = ", ".join(f"'{n}'" for n in names)

        # Precheck every file before writing any: jail and base hash, so a stale set writes nothing.
        plan: list[tuple[StagedFile, _FileSnapshot]] = []
        stale: list[str] = []
        for staged_file in patch.files:
            resolved = self.sandbox.resolve_safe_path(staged_file.rel_path, allow_dir=False)
            current = resolved.read_bytes()
            if _sha256(current) != staged_file.base_sha256:
                stale.append(staged_file.rel_path)
            mode = resolved.stat().st_mode & 0o7777
            plan.append((staged_file, _FileSnapshot(staged_file.rel_path, resolved, current, mode)))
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

        written: list[_FileSnapshot] = []
        applied_writes: list[tuple[_FileSnapshot, str]] = []
        for staged_file, snap in plan:
            after = staged_file.updated_bytes
            try:
                _atomic_write(snap.target, after, snap.mode)
            except OSError as exc:
                reason = exc.strerror or str(exc)
                failed = self._restore(written)
                self.staged = None
                if failed:
                    return PatchApplyResult(
                        applied=False,
                        rolled_back=False,
                        partial=True,
                        files=names,
                        message=_partial_message(failed, f"Writing '{snap.rel_path}' failed ({reason}), and the rollback did not finish."),
                    )
                return PatchApplyResult(
                    applied=False,
                    rolled_back=True,
                    files=names,
                    message=(
                        f"[Patch Set Aborted] Could not write '{snap.rel_path}' ({reason}). "
                        "Every file written before it was restored."
                    ),
                )
            written.append(snap)
            applied_writes.append((snap, _sha256(after)))

        # Run optional verification; roll back automatically on failure.
        verify_outcome: tuple[bool, str] | None = None
        if self.verify_fn is not None:
            verify_outcome = self.verify_fn(self.sandbox.root)
        else:
            verify_outcome = _default_verify_runner(self.sandbox, self.runner, aborted)

        if aborted is not None and aborted():
            # Nobody is waiting for this verdict. Put every file back and keep the set staged,
            # so the next /confirm starts from the same world this one found. A failed put-back
            # stays in pending_restore, where workspace_status reports it.
            if not self._restore(written):
                self.staged = patch
            else:
                self.staged = None
            raise TurnTimeout()

        if verify_outcome is not None:
            ok, output = verify_outcome
            if not ok:
                failed = self._restore(written)
                self.staged = None
                detail = f"\n{output}" if output else ""
                if failed:
                    return PatchApplyResult(
                        applied=False,
                        rolled_back=False,
                        partial=True,
                        files=names,
                        message=_partial_message(failed, "Verification failed, and the rollback did not finish.") + detail,
                    )
                restored = "original file restored" if len(names) == 1 else "original files restored"
                self.last_verify_failure = (patch, output or "")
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
