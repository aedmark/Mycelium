# Changelog

## Unreleased

Phase 9 (Spore developer loop): a jailed `/test` runner and all-or-nothing multi-file patch sets.

- **BREAKING (`SPORE_VERIFY_CMD`):** the verify command now runs through the `/test` policy, so `python`, `python3`, `npm`, and flags outside each tool's allowlist are refused; a refused command rolls the patch back and is announced at boot and in the sidebar ([D-014](DECISIONS.md#d-014-run-checks-only-through-a-typed-per-tool-allowlist-2026-12-09-accepted)).
- **Jailed `/test [args]` runner (`P9-01`):** added `spore/runner.py` with a per-tool subcommand/flag policy (`pytest`, `ruff`, `mypy`, `node --test`, `cargo`, `go`), jailed path arguments, an allowlisted child environment, absolute-only `PATH`, its own process group killed on timeout (`SPORE_TEST_TIMEOUT`, clamped to 1–150 s) or turn abandonment, and a redacted 2,400-char tail fed to the next turn under one `test` context label. `/test` costs no ATP; bare `/test` runs `SPORE_TEST_CMD` or `pytest -q`. The sidebar shows the last run.
- **Multi-file patch sets (`P9-02`):** `/patch` stages up to 12 edits across 6 files as one combined diff, only to files whose code the model has been shown; `/confirm` prechecks every hash, swaps each file whole with its permission bits, and restores every file on a failed write, failed verification, or abandoned turn. A rollback the disk refuses is reported as `[Patch Set PARTIAL]` and retried with the new `/restore` command ([D-015](DECISIONS.md#d-015-land-a-patch-set-whole-or-not-at-all-2026-12-09-accepted)).
- **Fix:** a `/confirm` that outlived its turn lease restored Spore's vitals but left the patched file on disk; the write is now undone.

## 0.3.1 (2026-11-28)

First PyPI release (`mycelium-network`), Phase 7 UX & packaging polish, collision-free `mycelium_hub` wheel packaging, unified `~/.local/share/mycelium/` database paths for wheel installs, and GitHub Actions OIDC Trusted Publishing.

- **PyPI Packaging & Release Automation:** Added MIT `LICENSE`, moved the Unified Hub into `mycelium_hub/` (keeping root `hub.py` as a checkout shim), added `muscaria/__init__.py` and `spore/__init__.py`, unified default wheel `.db` paths under `~/.local/share/mycelium/` via `resolve_db_path()`, and added `.github/workflows/release.yml` for zero-secret PyPI Trusted Publishing.
- **Phase 7 UX & Packaging Polish (`P7-01`, `P7-02`):** Added `pyproject.toml` and `mycelium/cli.py` providing the one-command `mycelium` CLI (`mycelium [--workspace .]`, `mycelium doctor`, `mycelium core|lichen|muscaria|spore`); added a shared XSS-safe Markdown & code-block Copy renderer (`mycelium/static/safe_markdown.js` served at `GET /api/ui/safe_markdown.js`, zero `innerHTML`, literal HTML preserved) and live waiting indicators across Core Chat, Muscaria, and Spore; roadmapped Phase 8 (Lichen graduation & campaign slots) and Phase 9 (Spore developer loop).

## 0.3.0 (2026-11-28)

Phase 5.4 (Memory Zones & Sūtra Consolidation), Phase 6 (Spore Sandboxed Workspace Tooling & Staged Patches with Auto-Rollback), live-trial hardening across Core Chat, Lichen, and Spore, and fresh-clone documentation polish.

- **Live-trial hardening (`4b6522b`, `4880f04`, `e1c073a`):** Hid and blocked credential dot-directories (`.aws`, `.ssh`, `.gnupg`, `.kube`, `.gcloud`, `.azure`, `.docker`) in Spore's sandbox, enforced pre-stat refusal for protected filenames (`.env`, keys, `.db`), rejected no-op `/patch` diffs, added a consecutive closing-question cooldown + 0 ms trailing-question trim in Core Chat to prevent interview-bot loops, skipped redundant idempotent condition updates in Lichen Free Adventure, and granted a 3rd recovery pass when a second draft fixes error #1 and hits a distinct constraint.
- **Documentation pass:** Refreshed [README.md](../README.md) (5-step Quick Start, venv/env-var guidance, slash command reference table) and [docs/LIVE_TRIAL_GUIDE.md](LIVE_TRIAL_GUIDE.md) (Memory Zones walkthrough, copy-safe prompts, Phase 6 sandbox checks) for fresh-clone onboarding.
- **Phase 6 Spore Sandboxed Workspace Tooling & Staged Patches (`P6-01`, `P6-02`):** Added `spore/sandbox.py` (`WorkspaceSandbox` jailed to `SPORE_WORKSPACE`, disabled by default) with `/ls`, `/read`, `/grep`, `/git status`, `/git diff`, `/context clear`, symlink/traversal/secret-file refusal, and credential redaction; added `spore/patches.py` (`PatchStager`) with `/patch`, in-memory unified diff preview, SHA-256 staleness guard, `/confirm` apply with automatic rollback on failed verification (`SPORE_VERIFY_CMD`), `/discard`, `GET /api/workspace`, and a sidebar `[SANDBOX]` status indicator in Spore.
- **Phase 5.4 Memory Zones & Sūtra Consolidation (`P5-04`):** Added an additive backward-compatible `memory_zones` table (`PRAGMA secure_delete = ON`) to `HalcyonStore` (`mycelium/store.py`) and built `MemoryZoneStore` (`mycelium/memory_zones.py`) for Core Chat, Muscaria, and Spore. Supports `/remember [--global] <fact>`, `/memories`, `/forget <id|all>`, `/consolidate` (strict JSON `SutraBatch` distillation, opt-in `MYCELIUM_AUTO_CONSOLIDATE=1`), `ordvec` semantic deduplication, credential rejection, `/checkin` isolation, atomic purge on chat deletion or session reset, and a **Memories** drawer (`GET /api/memories`, `POST /api/memories/pin`, `POST /api/memories/forget`) in Core Chat.

## 0.2.0 (2026-11-28)

Phase 4 completion (Unified Hub, `ordvec` semantic recall, Free Adventure Journal & inline narrator tags, Muscaria vision & session persistence) and Phase 5 BoneAmanita Harvest (`SomaticBudget`, safety gates, bounded `/checkin`, fruiting body guards, and Substrate Doctor).

- **Phase 5 BoneAmanita Harvest (core primitives):** Added `mycelium/somatic_budget.py` (`PartnerState`, `SomaticBudget`, code-fence-safe word/sentence trimming, temperature banding), upgraded `ResponseValidator` in `mycelium/composer.py` (homoglyph/zero-width cleaning, 0 ms leading-sycophancy repair, `STOCK_EMPATHY`/`JUDGES_THE_OTHER_PERSON`/`STAGE_DIRECTION`/`DISTRESS_ADVICE`/`CHECKIN_HOOK` checks, 6+-word opener-rut guard, soft-crime sentence salvage), added `PhysicsPacket.settle_homeostasis()`, upgraded `mycelium/chat_intake.py` (Luhn card, SSN, mixed hex, high-entropy token blobs, `in_story=True`, `redact`, `scrub_all`), and added `mycelium/receipts.py` (`ReceiptLedger` + `/api/diag`) and `mycelium/doctor.py` (`python -m mycelium.doctor`).
- **Phase 5 Core Chat safety & bounded `/checkin`:** Added `mycelium/gate.py` (`StageArbiter`), `mycelium/checkin.py` (ephemeral `/checkin [2-12]` 3-phase arc with opt-in `/checkin keep` and UI toggle), and `mycelium/distress.py` (opt-in `DistressReader`, `RiskReader` with fixed non-LLM crisis support line, and `trim_companion_opener`).
- **Phase 5 Fruiting Body upgrades & Hub diagnostics:** Enabled `in_story=True` puzzle passwords and observation-stall retry in Lichen; added exploratory/directive posture, `[!r]`/`[!k]`/`[!l]`/`[!s]` steering micro-tags, and soft-crime salvage in Muscaria; added `POINT_OF_NO_RETURN` `/confirm` gate and code-safe low-ATP trimming in Spore; and added `GET /api/hub/doctor`, `GET /api/hub/diag`, and a collapsible **Diagnostics** drawer in the Unified Hub.
- **Live Trial Guide & Homepage refresh:** Added [docs/LIVE_TRIAL_GUIDE.md](LIVE_TRIAL_GUIDE.md) and updated the static homepage (`docs/index.html`, `docs/app.js`) and 3x manual (`docs/manual.html`) for `v0.2.0`.
- The documentation site opens with a self-contained homepage: a vitals monitor, a semantic-physics and composer preview, a fruiting-body inspector with each launch command, a prose-aware firewall demo that masks fenced and inline code, and the Ollama quickstart.
- Added the unified Uvicorn Hub (`hub.py`) mounting Core Chat (`/chat/`), Lichen (`/lichen/`), Muscaria (`/muscaria/`), and Spore (`/spore/`) with first-run Ollama onboarding, home-directory configuration (`~/.config/mycelium/config.json`), per-app model env overrides, and auto-populated live model dropdowns in every app's sidebar (`P4-01`).
- Added a deterministic verbatim **Journal** (`document`, `dialogue`, `clue`, `pact`) to Lichen Free Adventure with zero-LLM document quote extraction, cross-pass deduplication, GM prompt injection, and a filterable sidebar Journal panel.
- Reordered Free Adventure `StoryTurn` so `narration` comes before structured updates and added hidden Core-6 inline narrator tags (`npc`, `item`, `doc`, `quote`, `clue`, `place`) with defensive bracket stripping, plural-crowd filtering, and an optional **Show tagged spans** sidebar audit toggle.
- Added deterministic `SCENE_ARRIVAL` detection in `lichen/story_presence.py` so newly entering NPCs (e.g. someone bursting into a room without heading directly to the player) join the character roster automatically.
- Added shared `ordvec` (`SignBitmap` + 4-bit `RankQuant`) semantic vector retrieval in `mycelium/vector_index.py` with cached local Ollama embeddings (`nomic-embed-text:latest`), cortisol-modulated recall breadth, integration into Lichen's verbatim Journal ranking, and margin-gated in-memory semantic fallback in Core Chat recall (`mycelium/recall.py`).
- Added Halcyon SQLite session persistence, multi-turn history/recall, `GET /api/state`, and **New Session** (`POST /api/session/new`) to both Muscaria and Spore.
- Added multi-modal image input support (`P4-02`) to `OllamaInterface.generate(..., images=...)` and Muscaria (file upload, clipboard paste, thumbnail preview, 4-image / 4 MiB validation, and vision-model guidance when a text-only model is active).

## 0.1.0 (2026-11-27)

The first released section, collecting everything that had accumulated under Unreleased.

- Core Chat saves conversations locally and resumes them after refresh, connection loss, or server restart.
- **New chat** preserves earlier conversations in **Saved chats**. **Delete** removes the selected chat.
- Core Chat rejects messages with detected credentials before sending them to Ollama and displays turn failures in the chat UI.
- Core Chat and Muscaria now apply the configured stamina thresholds when composing claims about fatigue or alertness.
- Lichen, Muscaria, and Spore now send the actual turn drag to Ollama. Lichen and Muscaria include updated vitals in retries. Muscaria uses the first draft when it passes validation.
- Core Chat defaults to Gemma 4 12B with reasoning mode disabled and the conversation prompt preferred in the blind trial.
- Lichen can pick up room items and download a read-only snapshot. Attach it in Core Chat to preserve the room, inventory, and last confirmed pickup across restarts.
- Lichen terminal output scrolls within the terminal. The snapshot download is in the terminal header.
- Lichen keeps recent narrated replies and command outcomes in the active game's model context so follow-up questions can refer to clues and actions.
- Lichen maps a bold room title without brackets when the draft includes structured room sections.
- Lichen resumes its native adventure after restart, keeps confirmed return routes and pickup origins, and answers common world questions from saved state.
- Core Chat recalls up to three older turns from the same saved chat when a question reaches past the six-exchange window, matching inflected forms of a stored word. No memory crosses chats, and deleting the chat withdraws it.
- Core Chat can opt into a rewrite gate (`MYCELIUM_RECALL_REWRITE=1`): when the word read finds no older turn, the model restates the question in the transcript's own words or answers `NONE`, which recovers synonyms without storing vectors. Off by default; the call was measured at 0.25–0.46 s, so it is skipped whenever the word read already matches. The transcript it shows is sampled across the whole older history, so a long chat still reaches its oldest turns.
- Spore and Muscaria ask for a briefer answer below 30 ATP, refuse new work at zero ATP until `/rest`, and charge ATP only for a delivered reply.
- Spore's style firewall reads prose only, so a fenced sample containing a word it bans in prose reaches the terminal verbatim with its indentation; a banned phrase in the surrounding prose still costs a draft.
- A premise that hands a character an object now seeds it. Text Adventure adds the prop and any passage the premise names when the opening draft omits them, and Free Adventure enters the prop as an addressable object whose custody a narrated pickup must record.
- Text Adventure treats following someone through a named door like crossing an unnamed opening.
- Lichen Text Adventure carries packed containers: `put … in …`, `take … from …`, and `unpack …` move items into a carried container with its own custody, and a packed container keeps its contents across rooms, saves, and server restarts.
- The read-only Lichen snapshot keeps what a carried container holds, as an optional `contents` field on each inventory item, so Core Chat can answer what is packed; a snapshot written before containers still loads.
- Text Adventure's structured narrator can propose a pack or unpack by item and container ID, and the engine applies the same container rules as the typed commands.
- The Lichen sidebar lists what each carried container holds, under the container's own entry.
- Text Adventure lets a player set a carried item down (`set … down`, `drop … on the counter`): the item leaves inventory for the current room, keeps its identity across restarts, and the checkpoint accepts that transfer.
- A premise's resting props (`a key card lies on the desk`) and every coordinated object after a verb (`a drink and a room key`) now seed. Possession, action verbs, fire and light, and verbless prepositional states still stay with the opening draft.
- Carried items and pickup answers accept a trailing word, so `the mug` finds `Chipped Enamel Mug` when setting down, packing, unpacking, and asking `Where did I take …?`.
- Free Adventure now carries items the way Text Adventure does: `put … in …`, `take … from …`, `unpack …`, and `set … down on …` resolve without a model call, keep the item's identity, and apply the same refusals (a carried container, four slots, and a packed item must come out before it moves).
- A carried container in Free Adventure reports what it holds in Inventory, the sidebar, and the read-only snapshot, and the narrator can pack or unpack by naming the container's object reference, such as `in o3`.
- Free Adventure's typed placement returns an item to the current scene with the surface as its placement, so an item that leaves the pocket is findable in the scene again and survives a restart.
- Text Adventure's structured narrator can propose a placement (`item_id` plus the surface phrase) when the player sets a carried item down. Lichen applies the typed placement rule, keeps the item's identity in the room, records no pickup, and refuses a placement that rides with a room change or a handoff.
- Free Adventure's narrator must record a custody change when its prose sets a held item down, and the held-object retry now asks for that change or an honest continuation.
- Spore and Muscaria show the player's input and the reply as literal text, so a pasted `<div>` or `<script>` stays visible instead of becoming markup.
- A turn holds a lease while it generates: a second turn in the same conversation is refused, an overrun answers as expired, and the abandoned worker restores the world and chemistry it found. Retrying the same Lichen turn ID returns the committed reply with one action, one stamina charge, and one transcript entry.
- Lichen, Muscaria, and Spore show the server's reason when a turn is refused or abandoned and keep the typed action in the prompt so it can be sent again.
- Lichen keeps the story version a save file declares on import, and the read-only snapshot exports Free Adventure objects with the provenance of their pickup.
- Plain `pytest` now collects only the four package suites, so the manual smoke scripts no longer reach Ollama or touch the development saves during a test run.
- Free Adventure reads every accepted beat with a second local pass that records arrivals, departures, revealed names, and consumed or destroyed objects, saving the supporting passage and turn with each change. A reading that fails twice keeps the validated turn and offers `/review` in the input row.
- Free Adventure no longer depends on the narrator to keep its roster honest: a character who stops within reach, leaves the scene, or introduces themselves in dialogue the prose pins to them joins or leaves the cast, and a bare untagged introduction follows the last character named. The sidebar shows the revealed name, and each unattributed or ambiguous introduction prints a `[Lichen] Name reveal declined` line for the log.
- Shared stamina pacing runs in both adventure modes by default: **Pause play** appears at 30 stamina or less, the table can still consult its own notes at zero stamina, and the `LICHEN_SHARED_BIOLOGY` trial flag is gone.
