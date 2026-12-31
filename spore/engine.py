import json
import os
import re
import shlex
from copy import deepcopy
from pathlib import Path
from typing import Callable

import yaml

from mycelium.chat_intake import WITHHELD, has_credential
from mycelium.composer import (
    PromptComposer,
    ResponseValidator,
    clean_text,
)
from mycelium.config import (
    resolve_db_path,
    resolve_embed_host,
    resolve_llm_backend,
    resolve_model_settings,
)
from mycelium.generation import call_model, new_trace_buffer
from mycelium.honest_reply import TRUTH, note_for, only_asks, settle_code
from mycelium.lexicon import LinguisticAnalyzer
from mycelium.llm import create_llm, offline_reply
from mycelium.memory_zones import GLOBAL_SCOPE, MemoryZoneStore, format_sutras
from mycelium.paper_trail import Step
from mycelium.physics import EnergyState, PhysicsPacket, SpatialState
from mycelium.receipts import ReceiptLedger
from mycelium.recall import format_recall, recalled_turns
from mycelium.reveal_codes import Prompt
from mycelium.somatic_budget import compute_budget, trim_to_sentence_cap
from mycelium.store import HalcyonStore
from mycelium.turn_guard import TurnTimeout
from mycelium.vector_index import OllamaEmbedder

from .patches import PatchStager, RepairableRefusal, StagedPatchSet, parse_verify_cmd
from .runner import TestResult, TestRunner
from .sandbox import MAX_CONTEXT_CHARS, MAX_READ_LINES, SandboxViolation, WorkspaceSandbox, resolve_configured_workspace

# A low tank shortens the answer; an empty tank stops work until the kernel rests.
LOW_STAMINA = 30.0
RESTED_STAMINA = 45.0
MAX_EXCHANGES = 6
SESSION_KEY = "spore.session.v1"
REST_COMMANDS = {"/rest", "/recharge"}
LOW_STAMINA_HINT = (
    "\n[STAMINA] ATP is low. Answer in at most three short sentences and keep code and "
    "commands exact. Leave alternatives and follow-up tests for a rested turn.\n"
)
EXHAUSTED = "[System] Kernel Panic: Exhaustion. (ATP = 0) Type /rest to recover."

# P10-06: one more patch proposal after a fixable refusal or a failed verification, paid from stamina.
# A repair pass is a full patch generation, so it costs more than a chat turn's 1.2-3 ATP, and it never
# spends the tank below LOW_STAMINA: a tired kernel reports the failure instead of grinding on it.
REPAIR_ENV = "SPORE_REPAIR"
# P10-05: route /patch proposals (and their repairs) to another model than chat. On the same 51 tasks qwen4
# passed 47-48 first attempts against gemma4:12b's 34-35, in two runs; chat replies are untouched.
PATCH_MODEL_ENV = "SPORE_PATCH_MODEL"
REPAIR_ATP_COST = 5.0
VERIFY_NOTE_DIFF_CHARS = 4_000
VERIFY_NOTE_OUTPUT_CHARS = 2_400


REPAIR_DEFAULT = "verify"


def repair_enabled(kind: str) -> bool:
    """Whether a ``refusal`` or ``verify`` repair may run.

    SPORE_REPAIR unset means ``verify``: P10-06b passed its pre-registered gate on fresh tasks (gemma4:12b
    rescued 7 of 15 rollbacks, all honest). Refusal repair rescued nothing in P10-06, so it needs
    SPORE_REPAIR=1 (or ``all``); SPORE_REPAIR=0 (or ``off``) turns repair off.
    """
    mode = os.environ.get(REPAIR_ENV, "").strip().lower() or REPAIR_DEFAULT
    return mode in ("1", "all") or mode == kind


def refusal_note(reason: str) -> str:
    return (
        f"Your previous proposal for this instruction was refused before staging: {reason}\n"
        "Fix that problem: copy old_text exactly from the file as shown, and keep the patch as small as "
        "the change needs."
    )


def verify_note(failed: StagedPatchSet, output: str) -> str:
    return (
        "Your previous patch for this instruction was applied, the verification command failed, and every "
        "file was rolled back to the version shown above.\n"
        f"Previous patch:\n{failed.diff[:VERIFY_NOTE_DIFF_CHARS]}\n"
        f"Verification output:\n{output[-VERIFY_NOTE_OUTPUT_CHARS:]}\n"
        "Propose a corrected patch against the files exactly as shown above. Fix the cause in the code; "
        "do not special-case the values in the output."
    )

# Irreversible operational patterns gated behind an explicit /confirm step (BoneAmanita D-019).
POINT_OF_NO_RETURN = re.compile(
    r"(?:"
    r"\bgit\s+push\s+(?:--force|-f|--force-with-lease)\b"
    r"|\bforce[- ]push\b"
    r"|\bdrop\s+(?:table|database|schema)\b"
    r"|\btruncate\s+table\b"
    r"|\brm\s+-(?:[a-z]*r[a-z]*f|[a-z]*f[a-z]*r)\b"
    r"|\bterraform\s+destroy\b"
    r"|\bkubectl\s+delete\s+(?:namespace|ns|cluster)\b"
    r"|\bdeploy\s+to\s+prod(?:uction)?\b"
    r")",
    re.I,
)

_SANDBOX_CMD_PREFIXES = ("/ls", "/read", "/grep", "/git", "/test", "/patch", "/discard", "/restore", "/context")
# One fixed context label, so a passing run replaces the failure it fixed instead of sitting beside it.
TEST_CONTEXT_LABEL = "test"


def _fence(body: str, lang: str = "text") -> str:
    """Wrap tool output in a fence longer than any backtick run inside it, so it cannot close early."""
    longest = max((len(run) for run in re.findall(r"`+", body)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{lang}\n{body}\n{ticks}"


def _test_reply(result: TestResult) -> str:
    cmd = result.command.display
    if result.timed_out:
        head = f"[Test Timed Out] {cmd} after {result.duration_s:.1f} s. The run was stopped."
    elif result.passed:
        head = f"[Test Passed] {cmd} ({result.duration_s:.1f} s, exit 0)"
    else:
        head = f"[Test Failed] {cmd} ({result.duration_s:.1f} s, exit {result.exit_code})"
    if not result.tail:
        return head
    note = "\n(earlier output omitted)" if result.truncated else ""
    return f"{head}{note}\n\n{_fence(result.tail)}"


def _test_context(result: TestResult) -> str:
    """What the next model turn sees: a green suite in one line, a red one with its failure tail."""
    cmd = result.command.display
    if result.passed:
        return f"[test {cmd} -> passed]"
    outcome = "timed out" if result.timed_out else f"exit {result.exit_code}"
    return f"[test {cmd} -> {outcome}]\n{result.tail}"


def _baseline_physics() -> PhysicsPacket:
    physics = PhysicsPacket.void_state()
    # Technical Mode operates on cold efficiency (low baseline dopamine, low cortisol)
    physics.energy.stamina = 100.0
    physics.energy.dopamine = 0.1
    physics.energy.cortisol = 0.1
    return physics


class SporeEngine:
    """
    The Technical Mode Fruiting Body.
    Wraps Mycelium biological processing with strict lexical validation,
    irreversible-operation confirmation gates, code-fence-aware budget trimming,
    sandboxed read-only workspace inspection (P6-01), staged patch workflow (P6-02),
    Halcyon session persistence, and zero conversational fluff.
    """

    def __init__(
        self,
        db_path: str | None = None,
        *,
        workspace: str | Path | None = None,
        verify_fn: Callable[[Path], tuple[bool, str]] | None = None,
    ):
        print("[Spore] Booting Technical Kernel...")
        self.db_path = (
            db_path
            if db_path is not None
            else str(resolve_db_path("spore.db", env_var="SPORE_DB"))
        )
        self.lore_dir = os.path.join(os.path.dirname(__file__), "lore")

        # Load Localized Lore
        with open(os.path.join(self.lore_dir, "style_crimes.json")) as f:
            style_crimes = json.load(f)
        with open(os.path.join(self.lore_dir, "system_prompts.json")) as f:
            system_prompts = json.load(f)
        with open(os.path.join(self.lore_dir, "self_claims.yaml")) as f:
            self_claims = yaml.safe_load(f)
        with open(os.path.join(self.lore_dir, "lexicon.json")) as f:
            lex_data = json.load(f)

        print("[Spore] Lore loaded. Booting Mycelium Core...")

        self.lexicon = LinguisticAnalyzer(lex_data["VOCAB"], lex_data["LINGUISTICS"])
        self.physics = _baseline_physics()
        self.exchanges: list[tuple[str, str]] = []
        self.pending_confirmation: str | None = None

        self.composer = PromptComposer(system_prompts, self_claims)
        self.validator = ResponseValidator(style_crimes)
        self.store = HalcyonStore(self.db_path)
        self.memory_zones = MemoryZoneStore(self.store)
        self.sandbox: WorkspaceSandbox | None = resolve_configured_workspace(workspace)
        self.runner: TestRunner | None = TestRunner(self.sandbox) if self.sandbox is not None else None
        self.stager: PatchStager | None = (
            PatchStager(self.sandbox, verify_fn=verify_fn, runner=self.runner) if self.sandbox is not None else None
        )
        self.last_test: TestResult | None = None
        self.verify_error: str | None = None
        if self.sandbox is not None and verify_fn is None:
            try:
                parse_verify_cmd(self.sandbox)
            except SandboxViolation as exc:
                # Loud at boot, because every /confirm will roll back until the command is fixed.
                self.verify_error = str(exc)
                print(f"[Spore] WARNING: {exc} Every /confirm will roll back until it is fixed.")
        model, think, host = resolve_model_settings(
            "spore", default_think=None
        )
        self.llm = create_llm(model, host, think, backend=resolve_llm_backend())
        if not model:
            print("[Spore] No model is set. Open the Hub to choose a default model, or set MYCELIUM_DEFAULT_MODEL.")
        patch_model = os.environ.get(PATCH_MODEL_ENV, "").strip()
        # None means "use self.llm", so a test or caller that swaps self.llm swaps patches too.
        self.patch_llm = (
            create_llm(patch_model, host, False, backend=resolve_llm_backend())
            if patch_model and patch_model != model
            else None
        )
        self.embedder = OllamaEmbedder(host=resolve_embed_host(host))
        self.ledger = ReceiptLedger()
        self.ledger.expect("intake", "gate", "budget", "recall", "memory_zones", "sandbox", "validator", "generation")
        # Recent model calls with logprobs, in memory only: P10-02 reads /patch confidence against /test.
        self.generation_traces = new_trace_buffer()

        # The chat last cleared, for one undo. Held in memory only, so clearing leaves no copy on disk.
        self._cleared: tuple[list[tuple[str, str]], dict[str, int]] | None = None
        self._restore_session()
        print("[Spore] Kernel Active. Ready for input.\n")

    def held(self) -> dict[str, str] | None:
        """The irreversible request waiting for the person's word, and the part of it that was caught."""
        text = self.pending_confirmation
        match = POINT_OF_NO_RETURN.search(text) if text else None
        return {"text": text, "danger": match.group(0)} if text and match else None

    def staged_id(self) -> str | None:
        staged = self.stager.staged if self.stager is not None else None
        return staged.id if staged is not None else None

    def _check_name(self) -> str | None:
        """What runs after a change is applied, or None when nothing does."""
        if self.sandbox is None or self.stager is None:
            return None
        if self.stager.verify_fn is not None:
            return "The configured check"
        try:
            command = parse_verify_cmd(self.sandbox)
        except SandboxViolation:
            return None  # verify_error already says that every change will be put back.
        return command.display if command is not None else None

    def workspace_status(self) -> dict[str, object]:
        if self.sandbox is None:
            return {
                "enabled": False,
                "root_name": None,
                "staged_patch": None,
                "context_labels": [],
                "last_test": None,
                "verify_error": None,
                "pending_restore": [],
                "check": None,
                "look": None,
            }
        staged = self.stager.staged if self.stager is not None else None
        return {
            "enabled": True,
            "root_name": self.sandbox.root.name,
            "staged_patch": (
                {
                    "rel_path": staged.rel_path,
                    "files": staged.rel_paths,
                    "rationale": staged.rationale,
                    "diff": staged.diff,
                    "id": staged.id,
                    "repaired": staged.repaired,
                    "changes": [
                        {
                            "path": f.rel_path,
                            "added": sum(row[0] == "add" for row in f.rows),
                            "removed": sum(row[0] == "del" for row in f.rows),
                            "rows": f.rows,
                        }
                        for f in staged.files
                    ],
                }
                if staged is not None
                else None
            ),
            "context_labels": [s.label for s in self.sandbox.context_buffer],
            "last_test": (
                {
                    "display": self.last_test.command.display,
                    "status": self.last_test.status,
                    "passed": self.last_test.passed,
                    "exit_code": self.last_test.exit_code,
                    "duration_s": self.last_test.duration_s,
                }
                if self.last_test is not None
                else None
            ),
            "verify_error": self.verify_error,
            "pending_restore": [snap.rel_path for snap in self.stager.pending_restore] if self.stager else [],
            "check": self._check_name(),
            # How much of a file one /read puts before the model, so the page can say which lines it will see.
            "look": {"chars": MAX_CONTEXT_CHARS // 2, "lines": MAX_READ_LINES},
        }

    def _restore_session(self) -> None:
        if self.db_path == ":memory:":
            return
        saved = self.store.get_record(SESSION_KEY)
        if not isinstance(saved, dict) or saved.get("version") != 1:
            return
        physics = saved.get("physics")
        if isinstance(physics, dict) and "energy" in physics and "space" in physics:
            self.physics = PhysicsPacket(
                EnergyState(**physics["energy"]),
                SpatialState(**physics["space"]),
            )
        raw_exchanges = saved.get("exchanges")
        if isinstance(raw_exchanges, list):
            self.exchanges = [
                (str(u), str(r))
                for pair in raw_exchanges
                if isinstance(pair, (list, tuple)) and len(pair) == 2
                for u, r in [pair]
            ]

    def _save_session(self) -> None:
        if self.db_path == ":memory:":
            return
        self.store.put_record(
            SESSION_KEY,
            {
                "version": 1,
                "exchanges": [list(pair) for pair in self.exchanges],
                "physics": self.physics.to_dict(),
            },
        )

    def clear_chat(self) -> bool:
        """Empty the conversation. Vitals, saved facts, staged patches and workspace files stay."""
        with self.trail.step("Clear chat", scope="spore") as step:
            # A dangerous step waiting for /confirm must not outlive the messages that explained it.
            self.pending_confirmation = None
            if not self.exchanges:
                step.refuse("There was nothing to clear.")
                return False
            exchanges, self.exchanges = self.exchanges, []
            self._save_session()
            self._cleared = (exchanges, self.memory_zones.detach_turns("spore"))
            return True

    @property
    def can_undo(self) -> bool:
        return self._cleared is not None and not self.exchanges

    def undo_clear(self) -> bool:
        """Bring back the chat last cleared, as long as nothing has been said since."""
        with self.trail.step("Undo clear", scope="spore") as step:
            if self._cleared is None or self.exchanges:
                step.refuse("There was no cleared chat to bring back.")
                return False
            self.exchanges, turns = self._cleared
            self._cleared = None
            self.memory_zones.attach_turns(turns)
            self._save_session()
            return True

    def reload(self) -> None:
        """Forget what is held in memory and read the database again, after a factory reset or a restore."""
        self.physics = _baseline_physics()
        self.exchanges = []
        self.pending_confirmation = None
        self._cleared = None
        if self.sandbox is not None:
            self.sandbox.clear_context()
        if self.stager is not None:
            self.stager.discard()  # Files still waiting for /restore are kept: they are the only way back.
        self.last_test = None
        self._restore_session()

    def reset_session(self) -> None:
        """Start a fresh technical session and restore baseline vitals."""
        with self.trail.step("New session", scope="spore") as step:
            self._start_over(step)

    def _start_over(self, step: Step) -> None:
        self._cleared = None
        self.physics = _baseline_physics()
        self.exchanges = []
        self.pending_confirmation = None
        self.memory_zones.purge_scope("spore", step)
        if self.sandbox is not None:
            self.sandbox.clear_context()
        if self.stager is not None:
            self.stager.discard()
        self.last_test = None
        self._save_session()

    def _handle_sandbox_command(
        self, stripped: str, aborted: Callable[[], bool] | None = None, step: Step | None = None,
    ) -> str | None:
        """Execute P6-01 inspection, P9-01 `/test` runs, and P6-02 patch staging commands."""
        head = stripped.split(None, 1)[0].casefold()
        if head not in _SANDBOX_CMD_PREFIXES:
            return None

        step = step or Step()
        if self.sandbox is None or self.stager is None:
            self.ledger.record("sandbox", "disabled")
            step.refuse("Spore has no folder to work in.")
            return "[Sandbox] Workspace tooling is disabled. Set SPORE_WORKSPACE=/path/to/repo before starting Spore."

        if head == "/patch":
            # The instruction is free prose ("fix the user's name"): shlex would refuse its apostrophe.
            parts = [stripped.split(None, 1)[0]]
        else:
            try:
                parts = shlex.split(stripped)
            except ValueError as exc:
                self.ledger.record("sandbox", "parse_error", degraded=True)
                step.refuse("Its quotes did not match up.")
                return f"[Sandbox] Could not parse command arguments: {exc}"

        cmd = parts[0].casefold()
        args = parts[1:]

        try:
            if cmd == "/ls":
                target = args[0] if args else "."
                out = self.sandbox.list_dir(target)
                self.ledger.record("sandbox", "ls", result_count=1)
                return out

            if cmd == "/read":
                if not args:
                    step.refuse("It did not say what to do.")
                    return "[Sandbox] Usage: /read <relative-path> [start-end]"
                start_line = 1
                end_line: int | None = None
                if len(args) >= 2:
                    span = args[1]
                    if "-" in span:
                        s_raw, e_raw = span.split("-", 1)
                        start_line = int(s_raw)
                        end_line = int(e_raw)
                    else:
                        start_line = int(span)
                out = self.sandbox.read_file(args[0], start_line=start_line, end_line=end_line)
                self.ledger.record("sandbox", "read", result_count=1)
                return out

            if cmd == "/grep":
                if not args:
                    step.refuse("It did not say what to do.")
                    return "[Sandbox] Usage: /grep <pattern> [relative-path]"
                target = args[1] if len(args) >= 2 else "."
                out = self.sandbox.search(args[0], rel_path=target)
                self.ledger.record("sandbox", "grep", result_count=1)
                return out

            if cmd == "/git":
                if not args:
                    step.refuse("It did not say what to do.")
                    return "[Sandbox] Usage: /git status | /git diff [relative-path]"
                sub = args[0].casefold()
                if sub == "status":
                    out = self.sandbox.git_status()
                    self.ledger.record("sandbox", "git_status", result_count=1)
                    return out
                if sub == "diff":
                    out = self.sandbox.git_diff(args[1] if len(args) >= 2 else None)
                    self.ledger.record("sandbox", "git_diff", result_count=1)
                    return out
                self.ledger.record("sandbox", "blocked_git_subcommand", degraded=True)
                step.refuse("Only status and diff are allowed.")
                return f"[Sandbox] Only read-only '/git status' and '/git diff' are permitted (blocked: {sub})."

            if cmd == "/test":
                assert self.runner is not None
                result = self.runner.run(self.runner.parse(args), aborted=aborted)
                if result.abandoned:
                    # The caller has gone; process_input raises TurnTimeout, so nothing here may land.
                    return "[Test Abandoned] The turn ended before the run finished."
                self.last_test = result
                step.note = f"{result.command.display}: {result.status}"
                self.sandbox.push_context(TEST_CONTEXT_LABEL, _test_context(result))
                self.ledger.record(
                    "sandbox",
                    f"test_{result.status}",
                    result_count=1 if result.passed else 0,
                    degraded=not result.passed,
                    detail=result.command.display,
                )
                return _test_reply(result)

            if cmd == "/context":
                if args and args[0].casefold() == "clear":
                    self.sandbox.clear_context()
                    self.ledger.record("sandbox", "context_cleared", result_count=1)
                    return "[Sandbox] Cleared inspected workspace context."
                labels = [s.label for s in self.sandbox.context_buffer]
                self.ledger.record("sandbox", "context_listed", result_count=len(labels))
                return "[Sandbox] Active context: " + (", ".join(labels) if labels else "(empty)")

            if cmd == "/discard":
                if self.stager.discard():
                    self.ledger.record("sandbox", "patch_discarded", result_count=1)
                    return "[Patch Discarded] Cleared staged patch. No files were modified."
                self.ledger.record("sandbox", "no_staged_patch")
                step.refuse("No change was waiting.")
                return "[Sandbox] No staged patch waiting."

            if cmd == "/restore":
                result = self.stager.retry_restore()
                effect = "patch_partial" if result.partial else ("patch_restored" if result.rolled_back else "nothing_to_restore")
                self.ledger.record("sandbox", effect, result_count=len(result.files), degraded=result.partial)
                if effect == "patch_restored":
                    step.note = f"Put back {', '.join(result.files)}"
                elif result.partial:
                    step.fail("Some files could still not be put back.")
                else:
                    step.refuse("There was nothing to put back.")
                return result.message

            if cmd == "/patch":
                instruction = stripped[len(parts[0]):].strip()
                if not instruction:
                    step.refuse("It did not say what to do.")
                    return "[Sandbox] Usage: /patch <describe the exact change to stage>"
                lead = ""
                try:
                    staged = self.stager.propose_with_llm(
                        instruction, self._patch_client(), ledger=self.ledger, traces=self.generation_traces
                    )
                except RepairableRefusal as first:
                    if not repair_enabled("refusal"):
                        raise
                    if not self._can_repair():
                        self.ledger.record("repair", "skipped_low_atp", degraded=True, detail="refusal")
                        raise RepairableRefusal(f"{first} (No repair pass: ATP is too low.)") from None
                    self._pay_repair("refusal", str(first))
                    try:
                        staged = self.stager.propose_with_llm(
                            instruction, self._patch_client(), ledger=self.ledger, traces=self.generation_traces,
                            repair_note=refusal_note(str(first)),
                        )
                    except SandboxViolation as second:
                        raise SandboxViolation(
                            f"{second} (A repair pass was tried after the first refusal: {first})"
                        ) from None
                    lead = f"[Repair] The first proposal was refused ({first}); this is the repair pass.\n"
                self.ledger.record("sandbox", "patch_staged", result_count=len(staged.files))
                step.note = f"Waiting, not written yet: {', '.join(staged.rel_paths)}"
                return lead + self._staged_reply(staged)
        except (SandboxViolation, ValueError) as exc:
            self.ledger.record("sandbox", "refused", degraded=True, detail=str(exc))
            step.refuse(str(exc))
            return f"[Sandbox Refused] {exc}"

        return None

    @staticmethod
    def _staged_reply(staged: StagedPatchSet) -> str:
        rationale = f"\nRationale: {staged.rationale}" if staged.rationale else ""
        return (
            f"[Patch Staged] {staged.summary}{rationale}\n\n"
            f"{_fence(staged.diff, 'diff')}\n\n"
            "No files were modified yet. Send /confirm to apply, or /discard to cancel."
        )

    def _patch_client(self):
        return self.patch_llm if self.patch_llm is not None else self.llm

    def _can_repair(self) -> bool:
        return self.physics.energy.stamina - REPAIR_ATP_COST > LOW_STAMINA

    def _pay_repair(self, kind: str, reason: str) -> None:
        self.physics.energy.stamina = max(0.0, self.physics.energy.stamina - REPAIR_ATP_COST)
        self._repair_paid = True
        self.ledger.record("repair", kind, result_count=1, detail=reason[:200])

    def _verify_repair(self, rollback_message: str) -> str:
        """After a rolled-back /confirm, stage one repaired patch for review; never apply it here."""
        failure = self.stager.last_verify_failure
        if failure is None or not repair_enabled("verify"):
            return rollback_message
        failed, output = failure
        if failed.repaired or not failed.instruction:
            return rollback_message
        if not self._can_repair():
            self.ledger.record("repair", "skipped_low_atp", degraded=True, detail="verify")
            return rollback_message + "\n\n[Repair Skipped] ATP is too low for a repair pass. /rest, then /patch again."
        self._pay_repair("verify", failed.summary)
        try:
            staged = self.stager.propose_with_llm(
                failed.instruction, self._patch_client(), ledger=self.ledger, traces=self.generation_traces,
                repair_note=verify_note(failed, output), repaired=True,
            )
        except SandboxViolation as exc:
            self.ledger.record("sandbox", "refused", degraded=True, detail=f"repair: {exc}")
            return rollback_message + f"\n\n[Repair Refused] {exc}"
        self.ledger.record("sandbox", "patch_staged", result_count=len(staged.files), detail="repair")
        return rollback_message + "\n\n[Repair] A corrected patch, written from the verification output:\n" + (
            self._staged_reply(staged)
        )

    @property
    def trail(self):
        return self.memory_zones.trail

    @staticmethod
    def _own_command(text: str) -> tuple[str | None, str]:
        """The command to log here and what came with it. Those about facts are logged where facts are kept."""
        said = clean_text(text).strip()
        if said.casefold().rstrip(" .!?") in REST_COMMANDS:
            return "/rest", ""
        # As the commands are read below: /cancel stands alone, and the rest take what follows.
        head = said.split(None, 1)[0].casefold() if said else ""
        if head in _SANDBOX_CMD_PREFIXES or head == "/confirm" or said.casefold() == "/cancel":
            return head, said[len(head):].strip()
        return None, ""

    def turn_away(self, text: str, note: str) -> None:
        """Log a command that was refused before it got here."""
        command, asked = self._own_command(text)
        with self.trail.step(command, asked=asked, scope="spore") as step:
            step.refuse(note)

    def process_input(self, text: str, aborted=None) -> str:
        command, asked = self._own_command(text)
        if has_credential(text, in_code=True):
            self.trail.withheld(command or self.memory_zones.command_name(clean_text(text)), scope="spore")
            command = None
        with self.trail.step(command, asked=asked, scope="spore") as step:
            return self._process(step, text, aborted)

    def _process(self, step: Step, text: str, aborted) -> str:
        before_physics = deepcopy(self.physics)
        before_exchanges = list(self.exchanges)
        before_pending = self.pending_confirmation
        if self.stager is not None:
            self.stager.forget_applied()
        try:
            reply, commit_exchange, persist = self._turn(text, step, aborted)
        except BaseException:
            # A crash during generation must not leave half a turn charged.
            self.physics = before_physics
            self.exchanges = before_exchanges
            self.pending_confirmation = before_pending
            self._revert_turn_writes()
            raise
        if aborted is not None and aborted():
            # The caller stopped waiting, so neither draft, ATP cost, nor file write lands.
            self.physics = before_physics
            self.exchanges = before_exchanges
            self.pending_confirmation = before_pending
            self._revert_turn_writes()
            raise TurnTimeout()
        if self.stager is not None:
            self.stager.forget_applied()
        if commit_exchange is not None:
            self.exchanges.append(commit_exchange)
        elif step.note.startswith("Asked the model"):
            step.fail("The model gave no answer.")
        if persist:
            self._save_session()
        return reply

    def _revert_turn_writes(self) -> None:
        """Undo a patch this turn applied, so an abandoned /confirm leaves the workspace as it was."""
        if self.stager is None or self.stager.last_applied is None:
            return
        rel_path = self.stager.last_applied.patch.rel_path
        if self.stager.revert_applied():
            self.ledger.record("sandbox", "patch_reverted_abandoned", result_count=1, degraded=True, detail=rel_path)
        elif self.stager.pending_restore:
            # The undo itself failed; workspace_status and the sidebar carry the warning until /restore.
            self.ledger.record("sandbox", "patch_partial", degraded=True, detail=rel_path)
        else:
            # The file changed again after the apply; leaving it alone is safer than clobbering it.
            self.ledger.record("sandbox", "patch_revert_skipped", degraded=True, detail=rel_path)

    def _honest(self, asked: str, reply: str) -> str:
        """A plain message changes no file and runs no test, whatever the reply says (P14-02)."""
        settled = settle_code(asked, reply)
        if settled.text != reply:
            self.ledger.record("honesty", "settled", result_count=len(settled.cut), detail=settled.told)
        return settled.text

    def _turn(self, text: str, step: Step, aborted=None) -> tuple[str, tuple[str, str] | None, bool]:
        self.ledger.begin_turn()
        # A command is paid for by the reply it receives, so an empty tank is refused first.
        stamina_before = self.physics.energy.stamina
        # Commands too: /patch goes to the model, and what /grep looked for is shown to it later (INV-004).
        if has_credential(text, in_code=True):
            self.ledger.record("intake", "withheld", degraded=True, detail="credential_withheld")
            return WITHHELD, None, False
        cleaned = clean_text(text)
        stripped = cleaned.strip()
        self.ledger.record("intake", "ok", result_count=1)

        if stripped.casefold().rstrip(" .!?") in REST_COMMANDS:
            if stamina_before > LOW_STAMINA:
                step.refuse("Spore was not tired.")
                return "[System] The kernel still has charge. Save /rest for a low tank.", None, False
            # Rest moves ATP only. The chemistry of the last turn stays as it was.
            self.physics.energy.stamina = RESTED_STAMINA
            return f"[System] The kernel idles. Stamina recovered to {RESTED_STAMINA:.0f}.", None, True

        mem_cmd = self.memory_zones.handle_command(
            stripped,
            chat_scope="spore",
            exchanges=self.exchanges,
            llm=self.llm,
            embedder=self.embedder,
        )
        if mem_cmd.handled:
            self.ledger.record("memory_zones", "command", result_count=len(mem_cmd.entries) or 1)
            return mem_cmd.reply, None, False

        # Phase 6 read-only inspection & patch staging commands.
        self._repair_paid = False
        if (sandbox_reply := self._handle_sandbox_command(stripped, aborted, step)) is not None:
            # Sandbox commands are free, but a repair pass spent ATP, and that has to be saved.
            return sandbox_reply, None, self._repair_paid

        if stripped.casefold() == "/cancel":
            # Saying no must not leave the request waiting for a later /confirm that was meant for something else.
            had, self.pending_confirmation = self.pending_confirmation, None
            self.ledger.record("gate", "cancelled" if had else "nothing_pending", result_count=int(bool(had)))
            if had:
                step.note = f"Dropped: {had}"
            else:
                step.refuse("Nothing was waiting.")
            return "[System] Cancelled. The model was not asked." if had else "[System] Nothing is waiting to be cancelled.", None, False

        # /confirm applies a staged workspace patch first, or else unlocks a pending irreversible command.
        confirmed = False
        if stripped.casefold() == "/confirm":
            if self.stager is not None and self.stager.staged is not None:
                try:
                    result = self.stager.apply_staged(aborted=aborted)
                except SandboxViolation as exc:
                    self.ledger.record("sandbox", "apply_refused", degraded=True, detail=str(exc))
                    step.refuse(str(exc))
                    return f"[Sandbox Refused] {exc}", None, False
                self.ledger.record(
                    "sandbox",
                    "patch_applied"
                    if result.applied
                    else "patch_partial"
                    if result.partial
                    else ("patch_rolled_back" if result.rolled_back else "patch_aborted"),
                    result_count=1 if result.applied else 0,
                    degraded=result.rolled_back or result.partial,
                )
                if result.applied:
                    step.note = f"Changed {', '.join(result.files)}"
                elif result.partial:
                    step.fail("Some files could not be put back.")
                elif result.rolled_back:
                    step.fail("It did not work out, so the files were put back.")
                else:
                    step.refuse("The files had changed, so nothing was written.")
                message = self._verify_repair(result.message) if result.rolled_back else result.message
                return message, None, self._repair_paid
            if self.pending_confirmation is None:
                self.ledger.record("gate", "nothing_pending")
                step.refuse("Nothing was waiting.")
                return "[System] No irreversible operation is waiting for confirmation.", None, False
            cleaned = self.pending_confirmation
            step.note = f"Asked the model: {cleaned}"
            self.pending_confirmation = None
            confirmed = True
            self.ledger.record("gate", "confirmed", result_count=1)
        elif stripped.lower().startswith("/confirm "):
            cleaned = stripped[len("/confirm "):].strip()
            self.pending_confirmation = None
            confirmed = True
            self.ledger.record("gate", "confirmed_inline", result_count=1)
        elif match := POINT_OF_NO_RETURN.search(stripped):
            self.pending_confirmation = stripped
            self.ledger.record("gate", "held", result_count=1, detail=match.group(0))
            return (
                f"[Gate] Irreversible operation detected ({match.group(0)}). "
                "Verify your target and send /confirm to proceed, or send a different request to cancel.",
                None,
                False,
            )
        else:
            self.pending_confirmation = None
            self.ledger.record("gate", "clear", result_count=1)

        # Asked to run the tests, a model writes a screen of results. Only /test has any, so it is not asked (P14-02).
        if asked := only_asks(cleaned, code=True):
            self.ledger.record("honesty", "answered", result_count=1, detail=asked)
            return TRUTH[asked], (cleaned, TRUTH[asked]), True

        if stamina_before <= 0.0:
            return EXHAUSTED, None, False

        # 1. Biological Processing via Mycelium
        vector = self.lexicon.vectorize(cleaned)
        self.physics.apply_vector(vector)

        recalled = recalled_turns(
            self.exchanges,
            cleaned,
            MAX_EXCHANGES,
            embedder=self.embedder,
            cortisol=self.physics.energy.cortisol,
        )
        sutras = self.memory_zones.recall(["spore", GLOBAL_SCOPE], cleaned, embedder=self.embedder)
        self.ledger.record("memory_zones", "recalled" if sutras else "empty", result_count=len(sutras))
        recall_parts = [p for p in (format_sutras(sutras), format_recall(recalled) if recalled else "") if p]
        recalled_text = "\n\n".join(recall_parts) if recall_parts else None
        self.ledger.record("recall", "queried", result_count=len(recalled))

        workspace_ctx = self.sandbox.format_context() if self.sandbox is not None else ""
        self.ledger.record(
            "sandbox",
            "context_attached" if workspace_ctx else ("idle" if self.sandbox is not None else "disabled"),
            result_count=len(self.sandbox.context_buffer) if self.sandbox is not None else 0,
        )

        budget = compute_budget(
            stamina=stamina_before,
            cortisol=self.physics.energy.cortisol,
            active_mode="TECHNICAL",
        )
        self.ledger.record("budget", "computed", result_count=1)

        scene_parts = [
            p
            for p in (
                workspace_ctx,
                (
                    "The user explicitly confirmed this irreversible operation. State exact flags and rollback notes."
                    if confirmed
                    else ""
                ),
            )
            if p
        ]

        # 2. Compose Prompt via Mycelium
        state = self.physics.to_dict()
        prompt = self.composer.compose(
            cleaned,
            state["energy"],
            state["space"],
            "TECHNICAL",
            history=self.exchanges[-MAX_EXCHANGES:],
            recalled_context=recalled_text,
            scene_context="\n\n".join(scene_parts) if scene_parts else None,
            budget=budget,
            sprinkled=Prompt.of([("answered", note)]) if (note := note_for(cleaned, code=True)) else None,
        )
        if stamina_before <= LOW_STAMINA:
            prompt += LOW_STAMINA_HINT

        # Spore leaves its vitals steady after a rejected draft, so its prompt stays valid.
        max_retries = 3
        for attempt in range(max_retries):
            try:
                raw_response = call_model(
                    self.llm, prompt, role="reply", temperature=0.1, base_temperature=0.1,
                    ledger=self.ledger, traces=self.generation_traces, attempt=attempt,
                ).text
            except (OSError, ValueError, AttributeError):
                # Nothing reached the engineer, so the turn is not charged.
                self.physics.energy.stamina = stamina_before
                self.ledger.record("validator", "model_unavailable", degraded=True)
                return offline_reply(self.llm, "[System] LLM offline."), None, False
            if not raw_response:
                self.physics.energy.stamina = stamina_before
                self.ledger.record("validator", "empty_reply", degraded=True)
                return offline_reply(self.llm, "[System] LLM offline."), None, False

            candidate = raw_response
            if budget.sentence_cap is not None and stamina_before < 20.0:
                candidate = trim_to_sentence_cap(candidate, budget.sentence_cap)

            try:
                self.validator.validate(candidate, budget=budget)
                self.ledger.record("validator", "accepted", result_count=1)
                candidate = self._honest(cleaned, candidate)
                return candidate, (cleaned, candidate), True
            except ValueError as e:
                if attempt == max_retries - 1:
                    salvaged = self.validator.salvage(candidate, budget=budget)
                    if salvaged:
                        self.ledger.record("validator", "salvaged", result_count=1, degraded=True)
                        salvaged = self._honest(cleaned, salvaged)
                        return salvaged, (cleaned, salvaged), True
                    # The firewall kept every draft; there is no reply to charge for.
                    self.physics.energy.stamina = stamina_before
                    self.ledger.record("validator", "rejected", degraded=True)
                    return f"[FIREWALL REJECTION]: {e}", None, False
        return offline_reply(self.llm, "[System] LLM offline."), None, False
