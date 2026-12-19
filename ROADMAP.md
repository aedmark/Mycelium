# Roadmap

## Phase 1: Core Sporulation (Completed)
Goal: Extract the core engine from BoneAmanita into a generic Mycelium network.
- [x] P1-01 Extract `mycelium/` components (Lexicon, Physics, Composer, Store).
- [x] P1-02 Implement `lichen/` Adventure MUD wrapper.
- [x] P1-03 Implement `muscaria/` Creative wrapper.
- [x] P1-04 Implement `spore/` Technical wrapper.

## Phase 2: Web UIs (Completed)
Goal: Replace the CLI experience with interactive Bio-Terminal interfaces.
- [x] P2-01 FastAPI backend and HTML frontend for Lichen.
- [x] P2-02 FastAPI backend and HTML frontend for Muscaria.
- [x] P2-03 FastAPI backend and HTML frontend for Spore.
- [x] P2-04 FastAPI backend and HTML frontend for Mycelium Core.

## Phase 3: Live LLM Integration (Completed)
Goal: Wire the generic engines to a local Ollama instance.
- [x] P3-01 Build `OllamaInterface` hitting `localhost:11434`.
- [x] P3-02 Integrate Live Anti-RLHF retry loops into the engines.

## Phase 4: Future Agent Expansions
Goal: Prove sustained Conversation and establish app boundaries before expanding the launcher.
See [successor decisions](docs/DECISIONS.md). The launcher and multimodal expansion follow the Conversation
comparison.
- [x] P4-01 Build a unified launcher or dashboard to manage the fruiting bodies. (`hub.py` mounts `/chat`, `/lichen`, `/muscaria`, and `/spore` with first-run onboarding, `~/.config/mycelium/config.json` persistence, and live auto-populated Ollama model dropdowns.)
- [x] P4-02 Add multi-modal inputs (e.g. vision support for Muscaria). (`OllamaInterface.generate` accepts base64 `images`; Muscaria supports up to 4 PNG/JPEG/WebP/GIF uploads or clipboard pastes per turn, and both Muscaria and Spore now persist conversation history and vitals in Halcyon SQLite with `GET /api/state` and `POST /api/session/new`.)

- [x] P4-03 Give the Mycelium chat entry point a bounded, chat-owned session that starts on user input. Offline checks cover plain startup, continuity, session isolation, withholding, and structured failures.
- [x] P4-06 Correct the fruiting bodies' physics-to-prompt and retry paths identified in the [foundation review](docs/archive/FOUNDATION_REVIEW.md). Offline checks trace non-default drag, changes to retry prompts, generation counts, and the retry limit.
- [x] P4-04 Compare ordinary multi-turn Conversation with BoneAmanita at the same model setting. [Human judgments and call trace](docs/archive/CONVERSATION_RESULTS.md)
- [x] P4-07 Compare the current Core Chat prompt with a grounded single-pass variant. [Blind read and measurements](docs/archive/SINGLE_PASS_RESULTS.md)
- [x] P4-08 Compare Gemma 4 with Mistral Nemo and adopt the tested Gemma 4 12B model and prompt for Core Chat. [Blind results](docs/archive/MODEL_TRIAL_RESULTS.md)
- [x] P4-05 Export an explicit Lichen snapshot and save it with Core Chat. Rehearse a two-room pickup and recall after Core Chat restarts. [Snapshot contract](docs/ARCHITECTURE.md#lichen-snapshot-handoff)
- [x] P4-09 Adapt BoneAmanita's native Adventure checkpoint, confirmed routes, and state-based commands in Lichen. [Native Lichen Adventure](docs/ARCHITECTURE.md#native-lichen-adventure)
- [x] P4-10 Give Lichen a structured turn contract, starting with pickups and NPC handoffs. Test how Mycelium's biology shapes play. [SLASH implementation plan](docs/LICHEN_TURN_PLAN.md) Structured turns cover rooms, exits, handoffs, characters, packing, placement, deterministic verbatim Journal, hidden inline narrator tags, and shared stamina/cortisol/dopamine pacing.

## Phase 5: BoneAmanita Harvest (Slim & Proven)
Goal: Port BoneAmanita's empirically validated core primitives and mode-specific ergonomics into Mycelium without monolith bloat or schema changes.
- [x] P5-01 Core primitives (`mycelium/somatic_budget.py`, `mycelium/composer.py` soft-crime salvage & 0ms inline repairs, `mycelium/physics.py` `settle_homeostasis()`, upgraded Luhn/SSN/entropy/`in_story` `mycelium/chat_intake.py`, `mycelium/receipts.py` `/api/diag`, `mycelium/doctor.py`).
- [x] P5-02 Core Chat safety & bounded check-in (`mycelium/gate.py` `StageArbiter`, `mycelium/checkin.py` ephemeral `/checkin [2-12]` with opt-in `/checkin keep`, opt-in `mycelium/distress.py` `DistressReader`/`RiskReader` with fixed non-LLM crisis line, UI check-in controls).
- [x] P5-03 Fruiting body upgrades & Hub diagnostics (Lichen `in_story=True` puzzle passwords + observation stall guard; Muscaria exploratory/directive posture + `[!r]`/`[!k]`/`[!l]`/`[!s]` micro-tags + creative salvage; Spore `POINT_OF_NO_RETURN` `/confirm` gate + code-safe low-ATP trimming; Hub `/api/hub/doctor`, `/api/hub/diag`, and Diagnostics drawer).
- [x] P5-04 Memory zones & Sūtra consolidation — additive backward-compatible `memory_zones` table in `HalcyonStore` (`mycelium/store.py`) and `MemoryZoneStore` (`mycelium/memory_zones.py`) supporting 3-tier memory (`working` → `episodic` → distilled `sutra`), `/remember [--global]`, `/memories`, `/forget`, `/consolidate`, opt-in `MYCELIUM_AUTO_CONSOLIDATE=1`, credential refusal (`INV-004`), `/checkin` isolation, Core Chat Memories drawer + REST endpoints, and atomic scope purge on chat delete / session reset.

## Phase 6: Local Kernel Tooling (Completed)
Goal: Give Spore strictly bounded, auditable local repository inspection without turning Mycelium into an unbounded shell agent.
- [x] P6-01 Sandboxed read-only workspace tooling for Spore — `spore/sandbox.py` (`WorkspaceSandbox`) jails `/ls`, `/read`, `/grep`, `/git status`, `/git diff`, and `/context clear` inside `SPORE_WORKSPACE`, blocking traversal, symlink escapes, `.git/` internals, `.env*`, private keys, and `.db` files, while redacting credential shapes and feeding inspected snippets into the next turn's prompt.
- [x] P6-02 Opt-in staged patch workflow for Spore — `spore/patches.py` (`PatchStager`) proposes strict JSON surgical patches via `/patch`, previews unified diffs strictly in memory with zero unconfirmed disk mutations, verifies SHA-256 base hash on `/confirm`, and automatically rolls back original bytes on verification failure (`verify_fn` or allowlisted `SPORE_VERIFY_CMD`).

## Phase 7: UX & Packaging Polish (Completed)
Goal: Make first-run setup one command and render replies cleanly across all web UIs without sacrificing literal HTML/XSS safety.
- [x] P7-01 Shared XSS-safe Markdown & code-block Copy renderer (`mycelium/static/safe_markdown.js`, served at `GET /api/ui/safe_markdown.js`) wired into Core Chat, Muscaria, and Spore — builds DOM strictly with `createElement`/`createTextNode` (zero `innerHTML`, literal HTML tags preserved), adds syntax-styled fenced blocks with one-click Copy, and shows live waiting indicators while a turn runs.
- [x] P7-02 One-command `mycelium` CLI launcher (`pyproject.toml`, `mycelium/cli.py`) — `pip install -e .` provides `mycelium [--workspace .] [--port 8000]`, `mycelium doctor [--no-probe]`, and standalone shortcuts (`mycelium core|lichen|muscaria|spore`) while keeping `mycelium/` free of fruiting-body imports (`INV-001`).

## Phase 8: Lichen Graduation & Campaign Slots (Planned)
Goal: Graduate Free Adventure out of preview and make multi-campaign play effortless in the browser.
- [ ] P8-01 Graduate Free Adventure out of preview — verify live custom-premise play end-to-end (including packing and setting down a narrator-introduced object) and confirm zero unresolved draft stalls. Evidence: recorded live transcript and offline regression coverage.
- [ ] P8-02 Named campaign slots & sidebar Scene Map — switch between saved Lichen adventures in the UI without restarting with `LICHEN_DB`, and display a compact Scene Map of visited locations, confirmed exits, and last-seen NPC positions. Evidence: offline campaign-switch persistence tests and UI verification.

## Phase 9: Spore Developer Loop (Completed)
Goal: Close the inspect → patch → verify loop inside Spore's workspace jail without opening an arbitrary shell.
- [x] P9-01 Jailed `/test [args]` runner inside `SPORE_WORKSPACE` — execute only allowlisted verification binaries (`pytest`, `ruff`, `mypy`, `node`, `cargo`, `go`) with `shell=False`, redact output, and attach failure tails to Spore's inspected context buffer. Evidence: offline allowlist/shell-injection refusal tests and live failure-capture check. (`spore/runner.py`: per-tool flag policy, scrubbed env, process-group kill, `SPORE_VERIFY_CMD` on the same policy; [D-014](docs/DECISIONS.md#d-014-run-checks-only-through-a-typed-per-tool-allowlist-2026-12-09-accepted); live check in [HANDOFF](docs/HANDOFF.md) session 29.)
- [x] P9-02 Multi-file atomic patch sets — extend `PatchStager` to stage edits across multiple files, preview one combined unified diff, and apply or roll back all modified files atomically if verification fails. Evidence: offline multi-file rollback fixtures verifying byte-exact restoration across all touched files. (Up to 12 edits across 6 inspected files, whole-file swaps, `[Patch Set PARTIAL]` + `/restore`; [D-015](docs/DECISIONS.md#d-015-land-a-patch-set-whole-or-not-at-all-2026-12-09-accepted).)

## Phase 10: Inference-Time Control (In progress)
Goal: let engine state act on generation (sampling, retries, routing, passes) and let what the model emitted feed back into state, measured on gemma4:12b and qwen4 before anything is claimed. [Plan](docs/INFERENCE_CONTROL_PLAN.md)
- [x] P10-00 Generation receipts — every Core Chat and Spore model call records base, asked, and sent sampling values plus Ollama logprobs; llama-server skips are degraded receipts. Evidence: 11 offline tests with four mutation checks, live turns on both models. (Built 2026-12-18; Lichen, Muscaria, and the readers are not yet covered.)
- [x] P10-02 Does a logprob score predict a failed Spore patch (`/test`) on held-out tasks? **Closed 2026-12-18: no signal beyond patch length.** The pre-registered run was inconclusive (qwen4 had 1 held-out failure in 17); exploratory checks found the best score to be a length proxy, and Gordon closed it without a rerun ([D-016](docs/DECISIONS.md#d-016-keep-logprobs-as-a-receipt-not-a-physics-input-2026-12-18-accepted)). [Result](docs/INFERENCE_CONTROL_PLAN.md#p10-02-result-run-2026-12-18-inconclusive)
- [-] P10-03 Feed generation strain into `ros` and a verified success into `dopamine`. **Cut 2026-12-18** by [D-016](docs/DECISIONS.md#d-016-keep-logprobs-as-a-receipt-not-a-physics-input-2026-12-18-accepted).
- [x] P10-05 Route by role: `SPORE_PATCH_MODEL` sends `/patch` proposals to their own model (opt-in; qwen4 passed 37–48 first attempts where gemma4:12b passed 26–35, across three task runs). Routing low-stamina turns to a small model was not built: nothing measured says it would stay usable. [Result](docs/INFERENCE_CONTROL_PLAN.md#p10-05-result-2026-12-19-opt-in-patch-routing)
- [x] P10-01 Core Chat: does the existing temperature band measurably change replies? **Closed 2026-12-19: no.** A pre-registered run of 600 replies on both models found no band contrast that moves any metric on qwen4, and no temperature from 0.3 to 0.9 that moves rejections; the band is frozen as is ([D-017](docs/DECISIONS.md#d-017-freeze-the-temperature-band-and-add-no-sampling-knobs-2026-12-19-accepted)). [Result](docs/INFERENCE_CONTROL_PLAN.md#p10-01-result-run-2026-12-19-the-band-does-nothing-measurable)
- [-] P10-04 State-aware resampling on a rejected draft. **Cut 2026-12-19** by [D-017](docs/DECISIONS.md#d-017-freeze-the-temperature-band-and-add-no-sampling-knobs-2026-12-19-accepted).
- [x] P10-06 ATP-bounded multi-pass revision, for Spore. **Verify repair ships on by default** ([D-018](docs/DECISIONS.md#d-018-repair-a-failed-spore-verification-once-by-default-2026-12-19-accepted)): a pre-registered run on 42 fresh tasks rescued 7 of 15 gemma4:12b rollbacks (p = 0.016) and 3 of 3 on qwen4, all honest, after a first pooled study missed by one rescue. Refusal repair rescued 0 of 6 and stays opt-in. Prose revision is not attempted: the parent's redraft reader did little in BoneAmanita. [Result](docs/INFERENCE_CONTROL_PLAN.md#p10-06b-result-run-2026-12-19-verify-repair-ships)

## Proposed BoneAmanita pulls

This is a discussion draft. The order below expresses dependencies and recommendations. P4-10 remains active. The existing [decisions](docs/DECISIONS.md) record which contracts the maintainer has accepted.

| Milestone | Proposed scope | Evidence for completion |
| --- | --- | --- |
| 1. Repair the review findings that can be fixed independently — **completed 2026-11-27** | Render literal input and replies in Spore and Muscaria. Make default pytest discovery offline and isolate smoke-test state. Preserve the original story version during Lichen file import. Export Free Adventure objects and pickup provenance wherever the story establishes them. | A browser displays an HTML example verbatim. Plain pytest succeeds with Ollama stopped and leaves existing saves untouched. Opening the versionless Letter fixture from a file and restarting from its checkpoint both recover Old Mill and the Letter. Core Chat answers a confirmed pickup from an attached Free Adventure snapshot after restart and withholds an unknown origin. |
| 2. Protect the lifetime of a turn — **completed 2026-11-27** | Adapt the parent's late-worker and failure tests to each fruiting body's HTTP path. Move blocking generation off the event loop and define when a turn may commit. Preserve Lichen's existing request receipts. | Hold generation open and read committed state from another request. Force a timeout, a late success, and a late crash. Check that an abandoned turn cannot alter the next reply or saved world. Lose the HTTP response after a successful Lichen commit and retry the same ID. Verify one action, one stamina charge, and the original reply. |
| 3. Make depletion playable in Spore and Muscaria — **completed 2026-11-27** | Choose the user-visible behavior at zero ATP and what a failed request costs. Compare the chosen behavior with the parent's brief low-energy reply. Evaluate recovery separately from changes to chemistry. | Drive each app from rested to depleted through its normal interface, recover, and complete a useful turn in the same session. Check the agreed cost for a model outage, a rejected draft, and a completed reply. Record whether a technical answer remains usable at low ATP. |
| 4. Trial recall beyond Core Chat's six-exchange window — **completed 2026-11-27** | First agree on the owner and lifetime of a memory. The smallest proposed trial retrieves evidence from the existing saved conversation. Compare it with the current six-exchange prompt before choosing an index, embeddings, or a separate memory store. | Try an old fact, a corrected fact, an unanswered question, and the same name in another chat and an attached fictional snapshot. Repeat after restart and deletion. Inspect the evidence sent to the model and judge the answer separately. |
| 5. Extend the mode with the strongest demonstrated need — **completed 2026-11-27** | For Text Adventure, extend P4-10 with carried containers after the shared-premise replay. For Spore, adapt the parent's code-preservation fixtures after literal browser rendering works. Each can ship independently. | Carry a packed object across a room boundary, save, reopen, unpack, and verify identities and custody. For Spore, send a fenced sample containing a phrase forbidden in prose and verify code, whitespace, and surrounding prose through the browser. The Spore half shipped and was verified in the terminal at 1280 × 720 and 390 × 640 on 2026-11-27. The Text Adventure half ran through Uvicorn on the same date: the brass key packed in the flask crossed to the Lower Platform, survived a server restart, and unpacked with its original item ID. Free Adventure's own custody followed on 2026-11-27: typed pack, take, and set-down reuse the same rules, and a narrated set-down must carry a custody change (D-011, D-012). |

### Decisions before implementation

- **Turn ownership.** Settled by the turn lease in [`mycelium/turn_guard.py`](mycelium/turn_guard.py): one turn owns an app at a time, a second turn is refused while it runs, and a turn that outlives its 180-second lease answers as expired. The abandoned worker checks the flag before committing and restores the world and chemistry it found, so a browser disconnect lets the turn finish or expire server-side rather than landing later. A lost response after a Lichen commit is retried with the same turn ID and returns the committed reply, with one action, one stamina charge, and one transcript entry.
- **Biology.** Settled for Spore and Muscaria by [D-007](docs/DECISIONS.md#d-007-charge-for-delivered-replies-and-rest-on-stamina-alone-2026-11-27-accepted): below 30 ATP the reply carries a brevity instruction, at zero ATP the turn is refused before the vector lands or a model is called, and `/rest` restores 45 ATP without moving dopamine or cortisol. An outage or firewall stop refunds the turn. Lichen uses shared stamina pacing and Pause play in both adventure modes.
- **Memory.** An ordinary fact belongs to the chat that recorded it, and deletion withdraws it. Recall reads that chat's stored transcript by word overlap; cross-chat and person-level memory wait for this read to show value. Explicit snapshot attachment already has an accepted contract. A local embedding ranked the right turn first in 33 of 34 paraphrased questions, but its scores carry no usable confidence — absent-topic questions scored higher than genuine paraphrases — so recall stays lexical. Rewriting the question into the transcript's words then recovered both word-stem misses with no new false evidence, at 0.57 s per question, and now ships behind `MYCELIUM_RECALL_REWRITE=1`. [Recall decision](docs/DECISIONS.md#d-008-recall-a-memory-from-the-chat-that-recorded-it-2026-11-27-accepted) · [Embedding trial](docs/archive/RECALL_RESULTS.md#embedding-trial) · [Rewrite trial](docs/archive/RECALL_RESULTS.md#query-rewriting-trial)
- **Compatibility.** No BoneAmanita save, export, or integration client exists in this checkout, so the overhaul owes no migration and Q-003 closed on 2026-11-27. A real file would get its own compatibility decision before import.

Parent evidence in the sibling checkout includes `tests/test_turn_guard.py`, `tests/test_energy_budget.py`, `tests/test_homeostasis.py`, `tests/test_scoped_recall.py`, `tests/test_inventory.py`, and `tests/test_code_in_replies.py`. Use deterministic fixtures for state and failure claims. Use matched live transcripts for claims about usefulness, pacing, or voice. Any proposed change to the core physics or store schemas requires maintainer confirmation.
