# Phase 9 Plan: Spore Developer Loop

_Drafted and shipped 2026-12-09. Status: complete; decisions recorded as D-014 and D-015. Step 6 also brought whole-set apply and rollback forward from step 7, so `main` stayed green between steps._

Goal: close the inspect → patch → verify loop inside Spore's workspace jail without opening an arbitrary
shell. P9-01 adds a user-typed `/test` runner. P9-02 extends `PatchStager` to all-or-nothing patch sets
across several files. P9-02 depends on P9-01, because both use the same runner to verify.

Neither milestone touches `PhysicsPacket`, `HalcyonStore`, or anything under `mycelium/` (INV-001,
INV-003). Staged patches and test results stay in process memory, as staged patches do today.

## Starting point

| Piece | Today | Gap for P9 |
| --- | --- | --- |
| `spore/sandbox.py` `WorkspaceSandbox` | Jailed read-only `/ls` `/read` `/grep` `/git status` `/git diff`; 3-snippet context buffer (3,000 chars each, 6,000 total) | Nothing executes code |
| `spore/patches.py` `PatchStager` | One staged `StagedPatch`, one file, SHA-256 staleness guard, rollback on failed verify | Single file only; writes in place with `write_text` (not temp file + rename) |
| `_default_verify_runner` | `shlex.split(SPORE_VERIFY_CMD)`, binary-name allowlist, `shell=False`, 60 s timeout, full parent env | Arguments are unchecked (`python -c …`, `node -e …`, `npm run <anything>` all pass); output not redacted; secrets in the env reach the child |
| `spore/engine.py` | Sandbox commands are free (no ATP, no model call) and bypass the exhaustion check | `/test` and `/confirm` must fit inside the 180 s `TurnGuard` lease |
| `spore/api.py` | `turns.run(...)` with `aborted=` flag | An abandoned turn restores vitals but **not files**: `/confirm` that outlives the lease can still leave a patch on disk |

## Threat model

`/test` deliberately runs the workspace's own code (test files, `conftest.py`, `build.rs`, package
scripts) with the user's privileges. The sandbox cannot make that code harmless, so the plan does not
claim to. What it guarantees instead:

1. **Only the user starts execution.** `/test` is parsed from the user's typed message, never from a model
   reply. A `/patch` proposal cannot add or change a command, and the model is never offered a tool call
   that runs anything.
2. **No shell, no interpreter escape hatch.** `shell=False`, a per-tool subcommand and flag allowlist,
   and no flag that accepts inline code, config from outside the jail, or a plugin path.
3. **Every path argument resolves inside the jail** through `WorkspaceSandbox.resolve_safe_path`.
4. **A scrubbed environment.** The child gets an allowlisted env (`PATH`, `HOME`, `LANG`, `LC_*`, `TERM=dumb`,
   `NO_COLOR=1`, `PY_COLORS=0`, `CARGO_TERM_COLOR=never`, toolchain homes such as `CARGO_HOME`, `RUSTUP_HOME`,
   `GOPATH`, `GOCACHE`, and `VIRTUAL_ENV`), not the server's full environment. `OLLAMA_*`, `*_KEY`, `*_TOKEN` and
   `*_SECRET` never reach the child.
5. **Bounded and killable.** Own process group (`start_new_session=True`), wall-clock timeout, `killpg` on
   timeout or turn abandonment, capped captured output.
6. **Redacted output.** Captured output passes through `mycelium.chat_intake.redact()` before it reaches
   the reply, the context buffer, or the receipts ledger.

## P9-01 Jailed `/test [args]` runner

### New module: `spore/runner.py`

```python
@dataclass(frozen=True)
class TestCommand:
    argv: tuple[str, ...]     # resolved, validated argv, e.g. ("pytest", "-q", "tests/test_x.py")
    display: str              # what the user sees, e.g. "pytest -q tests/test_x.py"

@dataclass(frozen=True)
class TestResult:
    command: TestCommand
    exit_code: int | None     # None on timeout or abandonment
    passed: bool
    timed_out: bool
    duration_s: float
    tail: str                 # redacted, ANSI-stripped, last MAX_TAIL_CHARS of combined output
    truncated: bool

class TestRunner:
    def __init__(self, sandbox: WorkspaceSandbox, *, timeout: float = 120.0): ...
    def parse(self, args: list[str]) -> TestCommand          # raises SandboxViolation
    def run(self, cmd: TestCommand, aborted: Callable[[], bool] | None = None) -> TestResult
```

`parse` and `run` are separate, so the refusal tests never start a process.

### Argument policy

A table of per-tool policies replaces a bare set of binary names. Each policy names the allowed
subcommands, allowed flags (and whether each takes a value), and which positionals are paths that must
pass `resolve_safe_path(..., allow_dir=True)`. Anything not listed is refused with the offending token
named.

| Tool | Allowed form | Refused on purpose |
| --- | --- | --- |
| `pytest` | `pytest [-q\|-v\|-x\|--lf\|--ff\|--tb=short\|line\|no\|--maxfail=N\|-k EXPR\|-m EXPR] [paths or path::node]` | `-p`, `-c`, `--rootdir`, `--confcutdir`, `-o`/`--override-ini`, `--basetemp`, `--pdb`, `--import-mode` |
| `ruff` | `ruff check [paths]`, `ruff format --check [paths]` | `--fix`, `--unsafe-fixes`, bare `ruff format` (mutates), `--config` |
| `mypy` | `mypy [--strict\|--no-incremental] [paths]` | `--config-file`, `--python-executable`, `--plugins` |
| `node` | `node --test [paths]` | `-e`, `-p`, `--eval`, `--require`, `--import`, `--loader`, bare `node <script>` |
| `cargo` | `cargo test\|check\|clippy [--quiet\|--workspace\|--all-targets\|-p NAME] [-- test-filter]` | `--manifest-path`, `--config`, `-Z`, `--fix`, `run`, `install`, `build --target-dir` outside jail |
| `go` | `go test\|vet [-run EXPR\|-count=N\|-v] [./... or jailed package paths]` | `-exec`, `-toolexec`, `-o`, `-ldflags`, `run`, `generate`, `install`, `get` |

Path positionals for `pytest` may carry `::node::id` suffixes; only the part before the first `::` is
resolved. Go's `./...` pattern is allowed as a literal. Values for `-k`/`-m`/`-run` are passed as one
argv item and never interpreted by a shell.

`pytest` runs as `sys.executable -m pytest` only when no `pytest` executable is on the scrubbed `PATH`.
That keeps the workspace's venv authoritative while never accepting `python` from the user.

Bare `/test` with no arguments uses `SPORE_TEST_CMD` if set (parsed through the same policy at startup,
refused loudly if invalid), else `pytest -q`.

### Execution

- `subprocess.Popen(argv, cwd=sandbox.root, env=scrubbed_env, stdin=DEVNULL, stdout=PIPE, stderr=STDOUT,
  start_new_session=True)`.
- Read output on a thread into a bounded ring buffer (keep the last 64 KiB) so a chatty suite cannot
  exhaust memory.
- Poll every 0.25 s for `timeout`, `aborted()`. On either, `os.killpg(SIGTERM)`, wait 3 s, then `SIGKILL`.
- Default timeout 120 s, which sits under the 180 s turn lease. `SPORE_TEST_TIMEOUT` may lower it but is
  clamped to at most 150 s so the result always lands inside the lease.
- Strip ANSI escapes, then `redact()`, then keep the last `MAX_TAIL_CHARS = 2_400` for the reply, which sits
  under the 3,000-char per-snippet context cap.

### Engine wiring (`spore/engine.py`)

- Add `"/test"` to `_SANDBOX_CMD_PREFIXES`; construct `self.runner = TestRunner(self.sandbox)` beside the stager.
- `_handle_sandbox_command` needs the turn's `aborted` callable. Thread it from `process_input` →
  `_turn` → `_handle_sandbox_command` (signature change is private).
- Reply shape:
  ~~~
  [Test Passed] pytest -q (3.4 s, exit 0)        or   [Test Failed] … / [Test Timed Out] …
  ```text
  <redacted tail>
  ```
  ~~~
- **Context buffer.** Every result goes in under the fixed label `test`, so a pass replaces the stale
  failure it fixed. A failure pushes `[test pytest -q → exit 1]\n<tail>`. A pass pushes one line,
  `[test pytest -q → passed]`, so the model knows the suite is green without spending context on it.
- **ATP.** `/test` stays free and works at 0 ATP, like every other sandbox command. It makes no model call,
  and D-007 charges for delivered model replies. Recorded as a decision below.
- **Receipts.** `ledger.record("sandbox", "test_passed" | "test_failed" | "test_timeout" | "test_refused", ...)`
  with `degraded=True` for anything but a pass.
- `workspace_status()` gains `"last_test": {"display", "passed", "exit_code", "duration_s"} | None`.
  The key is additive; the sidebar shows `Last test: passed/failed (pytest -q)` under `SANDBOX`.

### Unify verification

`_default_verify_runner` in `spore/patches.py` is rewritten to call `TestRunner.parse(shlex.split(SPORE_VERIFY_CMD))`
and `TestRunner.run`. `SPORE_VERIFY_CMD` thus gains the argument policy, the env scrub, redaction, and
process-group kill. `ALLOWED_VERIFY_BINARIES` is deleted. This drops `python`, `python3`, and `npm`,
which are inline-code escape hatches today. See the compatibility decision below.

`mycelium/cli.py --verify-cmd` keeps setting the env var. Validation stays in Spore so `mycelium/` still
imports nothing from a fruiting body (INV-001).

### Tests: `spore/tests/test_runner.py` (offline, no network)

Refusal tests (parse only, no process started):
- `/test bash -c id`, `/test python -c …`, `/test node -e …`, `/test npm run x` → refused, binary named.
- `/test pytest -p evil`, `--rootdir=/`, `-c /etc/x.ini`, `-o addopts=…` → refused, flag named.
- `/test pytest ../outside`, `/test pytest /etc`, `/test pytest .env`, `/test pytest escape_link.txt` → refused by the jail.
- `/test ruff check --fix`, `/test ruff format`, `/test cargo run`, `/test go test -exec sh` → refused.
- Shell metacharacters as literal tokens (`; rm -rf /`, `$(id)`, `` `id` ``, `&&`, `|`) → refused as
  unknown positionals, never executed. A canary file is asserted absent.
- An invalid `SPORE_TEST_CMD` / `SPORE_VERIFY_CMD` → refused with the reason; no process.

Execution tests (a temp repo with a tiny pytest suite, run with `sys.executable -m pytest`):
- Passing suite → `[Test Passed]`, ATP unchanged, `llm.generate` not called, context label `test` holds the pass line.
- Failing suite → `[Test Failed]`, tail contains the assertion, the next model prompt contains the tail.
- A test that prints `sk-…` → tail shows `[withheld: credential]`, never the key.
- A test that prints `os.environ` with `FAKE_API_KEY` set on the server → key absent from output.
- A test that sleeps past a 2 s injected timeout → `[Test Timed Out]`, child process group gone (`os.killpg(pgid, 0)` raises).
- `aborted()` flips mid-run → child killed, `process_input` raises `TurnTimeout`, no exchange committed.
- 200 KiB of output → bounded tail, `truncated=True`.
- Fix-then-rerun: failure label replaced by the pass line under the same `test` label.

Engine/API tests: `/test` with the sandbox disabled → the existing disabled message; `GET /api/workspace` shows `last_test`.

Live check (recorded in HANDOFF): in a real repo through the Hub, break a test, `/test`, ask Spore why it
failed, and confirm the answer cites the failure tail. Evidence: transcript plus receipts from `/api/diag`.

## P9-02 Multi-file atomic patch sets

### Schema (in `spore/patches.py`, not the core store)

```python
class FileEdit(BaseModel):          # the current PatchProposal, renamed; PatchProposal stays as an alias
    path: str; old_text: str; new_text: str

class PatchSetProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    edits: list[FileEdit] = Field(min_length=1, max_length=MAX_EDITS)   # MAX_EDITS = 12
    rationale: str = Field(default="", max_length=400)
```

Parsing accepts either a `PatchSetProposal` or a legacy single `PatchProposal` object (wrapped as a set of
one). Existing tests and models that answer with the old shape keep working.

Limits: at most 12 edits across at most 6 distinct files, and a combined diff of at most 12,000 chars
(the existing `MAX_DIFF_CHARS`). Over-limit proposals are refused, not truncated.

### Staging

1. Group edits by resolved path, keeping their given order. Several edits may touch one file; each is
   applied to the in-memory result of the previous one and must match **exactly once** at that point.
2. For each file: `resolve_safe_path`, binary check, read bytes, record `base_sha256`, mode, and the
   original bytes. Credential check every `new_text`.
3. **Anchor rule:** every target file must appear in the inspected context, from `/read` or a `/grep` hit.
   Today's single-file path does not enforce this; P9-02 enforces it for both shapes. See decision below.
4. Refuse a set whose net change to every file is empty.
5. Build one combined diff, files in path order, each a standard `a/…`/`b/…` unified diff hunk set.

`StagedPatchSet` holds `files: tuple[StagedFile, ...]`, `diff`, and `rationale`. `PatchStager.staged` becomes a
`StagedPatchSet | None`.

### Applying: all or nothing

Cross-file atomicity is not available from POSIX, so "atomic" here means every file is updated or every
file ends byte-identical to its staged base, and a failure in between is reported, never silent.

1. **Precheck, zero writes.** Re-resolve every path and re-hash it. If any file is stale or has escaped the
   jail, abort the whole set with no writes and name the stale files.
2. **Snapshot** the original bytes and `st_mode` of every file (already held from staging; re-read to be sure).
3. **Write** each file through a temp file in the same directory (`tempfile.NamedTemporaryFile(dir=…,
   delete=False)`), `fsync`, `os.chmod` to the original mode, then `os.replace`. Each file switches whole, so a
   test run never sees a half-written file.
4. If any write raises, restore every already-replaced file from its snapshot (same temp + replace), and
   report `[Patch Set Aborted]`.
5. **Abandonment check.** If `aborted()` is set after writing, restore all files and raise `TurnTimeout`.
   This also closes the existing single-file gap where a `/confirm` outliving the lease left its write behind.
6. **Verify** with `SPORE_VERIFY_CMD` through `TestRunner` (or `verify_fn` in tests), passing `aborted`. On
   failure, timeout, or abandonment, restore all files and report `[Patch Set Rolled Back]` with the redacted
   failure tail; the tail is also pushed into the context buffer under `test`, ready for the next `/patch`.
7. **Restore failure** (disk full, permission change mid-flight) is reported as `[Patch Set PARTIAL]`
   listing every file that could not be restored, with each one's base SHA-256, and the ledger records
   `patch_partial` with `degraded=True`. The stager keeps the snapshots in memory and `/restore` retries them
   until it succeeds or the session resets.

A hard kill of the server between step 3 and step 6 can still leave files patched. That is documented, not
solved, in P9-02; see the journal decision below.

### Model prompt and UI

- The `/patch` prompt asks for `{"edits": [...], "rationale": ...}` and lists the labels of the inspected
  files it may touch. The JSON schema passed to Ollama is `PatchSetProposal.model_json_schema()`.
- `/patch` reply: `[Patch Staged] 3 files (app.py, util.py, tests/test_app.py)`, then the combined diff,
  then the `/confirm`/`/discard` line.
- `workspace_status()["staged_patch"]` keeps `rel_path` (first file, or `"3 files"`), `rationale`, `diff`, and adds
  `files: [rel_path, ...]`. The sidebar line reads `Staged: 3 files (/confirm or /discard)`.

### Tests: extend `spore/tests/test_sandbox_and_patches.py`

- Legacy single-object proposal still stages and applies (existing test unchanged and passing).
- Three files staged → zero disk writes until `/confirm`; combined diff shows all three.
- Two edits in one file applied in order; second edit anchored on text the first introduced.
- `verify_fn` fails → all three files byte-identical to the originals (compare bytes and `st_mode`).
- One file edited externally after staging → whole set aborted, no file written, stale file named.
- Write failure injected on the second file (monkeypatch `os.replace` to raise) → first file restored.
- Restore failure injected → `[Patch Set PARTIAL]` names the file; `/restore` then succeeds.
- `aborted()` set during verify → all files restored, `TurnTimeout` raised, no exchange committed.
- Single-file `/confirm` with `aborted()` set after write → file restored (regression for the existing gap).
- Over-limit set (7 files, 13 edits, oversized diff) → refused at staging.
- Edit to a file not in the inspected context → refused by the anchor rule.
- Edit to `.env`, a symlink escape, or a binary file inside a set → whole set refused.
- Executable bit preserved after apply and after rollback.

Live check: in a real repo, `/read` two modules and their test, `/patch` a rename across them, `/confirm` with
`SPORE_VERIFY_CMD="pytest -q"`. Then repeat with a deliberately wrong proposal and confirm a byte-exact
rollback with `git diff` empty.

## Order of work

1. `spore/runner.py` with `parse` + policy table + refusal tests (no execution yet).
2. Execution, env scrub, process-group kill, tail capture + execution tests.
3. Engine `/test` wiring, context label, receipts, `last_test`, sidebar line.
4. Swap `_default_verify_runner` onto `TestRunner`; update CLI help text and README/ARCHITECTURE/TESTING.
5. Thread `aborted` through `/confirm` and fix the single-file abandonment gap with its regression test.
6. `PatchSetProposal`, staging, combined diff, anchor rule.
7. Atomic apply, rollback, `PARTIAL` + `/restore`, tests.
8. Prompt + UI + docs; live checks; ROADMAP ticks, CHANGELOG, HANDOFF session log, `D-014`/`D-015`.

Each step ends with `pytest` green across the five suites (294 passing today). Steps 1–5 can ship as one PR
(P9-01) and steps 6–8 as a second (P9-02).

## Decisions for the maintainer

1. **Tighten `SPORE_VERIFY_CMD`.** Routing it through the new policy refuses `python …`, `python3 …`,
   `npm …`, and any non-allowlisted flags that pass today. *Recommended:* accept the break, since these are
   inline-code escape hatches, and refuse loudly at startup with the reason. Alternative: keep a separate,
   looser verify policy.
2. **`/test` costs no ATP and works at 0 ATP.** *Recommended:* yes, consistent with D-007 and every other
   sandbox command. Alternative: a small flat charge to discourage spam.
3. **Anchor rule for patches.** Require every patched file to be in the inspected context. This tightens the
   existing single-file path too. *Recommended:* yes. Spore already refuses `/patch` with an empty context,
   and a model editing a file it has not seen is exactly the failure to prevent.
4. **New and deleted files in a patch set.** *Recommended:* out of scope for P9-02; edits to existing files
   only. Creation needs a "must not exist" jail check and deletion needs a separate gate.
5. **Crash journal.** A rollback journal outside the workspace (e.g. `~/.local/state/mycelium/spore-journal/`)
   would let a restarted server offer `/recover` after a hard kill mid-apply. *Recommended:* defer and
   document the gap. It adds persistent state and a recovery flow that the roadmap evidence does not ask for.
6. **Run tests from the default verify when none is set.** Should `/confirm` fall back to the last `/test`
   command when `SPORE_VERIFY_CMD` is unset? *Recommended:* no. Verification stays explicit so an apply never
   runs code the user did not configure for that purpose.
