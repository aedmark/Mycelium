# Testing Mycelium Network

## Verification structure
| Scope | Location | Confidence in | Misses | Speed |
| --- | --- | --- | --- | --- |
| Unit | `mycelium/tests/` | pure core functions, config, model routes | live LLM, UI | seconds |
| Module | `<mode>/tests/` | fruiting body turn logic, prompt vitals, retry paths, journal, inline tags | live LLM | seconds |
| Integration | `tests/` | unified Hub mounting, onboarding, live model switching across apps | live LLM | seconds |

## Commands
- Run the offline suites with plain `pytest`. `pytest.ini` collects the four package suites plus `tests/`, and
  `conftest.py` isolates `MYCELIUM_CONFIG_PATH` so tests never read or modify `~/.config/mycelium/config.json`.
  It also shuts port 11434: a test that tries to reach the real Ollama fails and names the code that called it, even
  when the app hides the refusal. Stand-in servers on other ports work. Programs a test starts are not covered.
  Root-level `test_*.py` scripts are manual smoke runs; they call Ollama and use a temporary database.
- Run core tests: `pytest mycelium/tests/` (includes `test_phase5_core.py` covering `SomaticBudget`, soft-crime salvage, Luhn/SSN/entropy/`in_story` intake, `StageArbiter`, bounded `/checkin`, `DistressReader`/`RiskReader`, `ReceiptLedger`, and mocked `doctor`, plus `test_memory_zones.py` covering Phase 5.4 `MemoryZoneStore`, backward-compatible `HalcyonStore` migration, dedup, scope isolation, consolidation, and purge).
- Run fruiting-body & Hub Phase 5 integration checks: `pytest tests/test_phase5_fruiting.py` (covers Lichen `in_story` passwords + observation stall guard, Muscaria micro-tags + salvage, Spore `POINT_OF_NO_RETURN` `/confirm` gate + code-safe low-ATP trimming, and Hub `/api/hub/doctor` + `/api/hub/diag`).
- Run local substrate diagnostics against your environment: `python -m mycelium.doctor` (or `--no-probe` to skip the 8-token chat probe).
- Check repository references and handoff evidence with `python3 tools/check_docs.py`. Run the validation
  and build drift checks in the [documentation map](README.md#3x-manual) for manual changes.

Offline tests establish deterministic behavior such as prompt thresholds, state transitions, and chat recovery.
Assess model wording, recall quality, and the value of retries in live transcripts with the model and
generation settings recorded.
The offline Core Chat API suite checks that Core Chat sends the chosen model with its tested prompt and
`think: false`, and that a client with no model refuses before any request. Use the [local setup](../README.md#quick-start) for a live check.

`mycelium/tests/test_recall.py` covers recall from the chat's own transcript: an old fact, a later
correction, a deferred question, session isolation, an attached snapshot, restart, and deletion, plus the
three-turn bound and excerpt limit. Judge recall wording in live transcripts; the offline tests verify which
evidence reaches the prompt. The opt-in rewrite gate is covered there too: a rewrite that widens the search,
the `NONE` sentinel, refusal prose, a failing model call that falls back to the word read, a word-read hit
that skips the call, the `MYCELIUM_RECALL_REWRITE` switch off and on, and a prompt bounded to forty turns
that still carries the oldest ones.

The Lichen snapshot tests use deterministic room drafts so pickup state, item identity, and origin are
repeatable. Core Chat tests verify attachment intake, session isolation, and persistence after restart.
Lichen's Adventure tests also exercise checkpoint recovery, rollback on save failure, reciprocal routes,
blocked pickups, and same-name items in distinct rooms. Packing and placement are covered in both modes: a
narrated placement with its restart, the Free Adventure custody record for packed and set-down objects, and
the sidebar payload that lists what a carried container holds.

`spore/tests/test_spore.py` carries the code-preservation fixtures, and `spore/tests/test_sandbox_and_patches.py` covers Phase 6 workspace jail enforcement (traversal, symlink escape, `.env`/key/`.db`/`.git` blocking, in-file redaction), `/ls`/`/read`/`/grep`/`/git status`/`/git diff` context injection, and `/patch` → `/confirm` / `/discard` with SHA-256 staleness checks and automatic rollback on failed verification. The P9-01 `/test` runner is covered by `spore/tests/test_runner.py` (argument policy and jail refusals; parse only), `spore/tests/test_runner_exec.py` (scrubbed environment, redaction, bounded output, process-group kill on timeout and abandonment), `spore/tests/test_engine_test_cmd.py` (context label, receipts, `last_test`, zero ATP), `spore/tests/test_verify_cmd.py` (`SPORE_VERIFY_CMD` through the same policy), and `spore/tests/test_confirm_abandoned.py` (an abandoned `/confirm` leaves the workspace as it found it). P9-02 patch sets are covered by `spore/tests/test_patch_sets.py` (staging, anchor rule, limits, combined diff, whole-set apply and rollback) and `spore/tests/test_patch_apply_hardening.py` (whole-file swaps, kept permissions, injected disk failures mid-set, `[Patch Set PARTIAL]`, and `/restore`).

## Manual checks
For a complete step-by-step live Ollama walkthrough covering the Unified Hub, Core Chat (`/checkin`, SomaticBudget, recall), Lichen (custom Free Adventure premise, puzzle passwords, Journal), Muscaria (posture, micro-tags, vision), Spore (`POINT_OF_NO_RETURN` `/confirm` gate, fenced code), and Hub Diagnostics, see the [Live Trial Guide](LIVE_TRIAL_GUIDE.md).

Quick standalone Spore smoke check:
1. Boot Spore: `uvicorn spore.api:app --host 127.0.0.1 --port 42069`
2. Input flowery language: "I hope this helps! Here is the architecture."
3. Observe the rejection in the terminal and the clean output in the UI.
4. Send a fenced sample containing a banned word, such as a `def delve():` line, and confirm it arrives with
   its indentation and surrounding prose rather than a firewall rejection.
