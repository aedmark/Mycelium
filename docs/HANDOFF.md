# Handoff

_Last updated: 2026-12-31. Phase 11: P11-01 to P11-05 are complete, with the motif juggle (D-023) and its per-model memory (D-024) on by default in Muscaria. Phases 9 to 11 are released in `v0.4.0`, P12-01 and P12-03 in `v0.4.1`, and Clear chat, factory reset (D-026) and the cross-site fix in `v0.4.2`. The Works 98 suite (Phase 13 so far) and the Free Adventure fixes (D-027) are in `v0.5.0`. Phase 10 (inference-time control): P10-00 is on `main`; P10-02 closed with no logprob signal beyond patch length (D-016); P10-03 cut; P10-01 found the temperature band does nothing measurable (D-017); P10-04 cut; Spore verify repair on by default after a fresh pre-registered run (D-018); `SPORE_PATCH_MODEL` routing opt-in (P10-05). Phase 12 (honest memory) has begun: P12-01 (D-025) and P12-03 are complete._

## Current state

The unified Hub (`hub.py`) mounts Core Chat (`/chat/`), Lichen (`/lichen/`), Muscaria (`/muscaria/`), and
Spore (`/spore/`) under one Uvicorn server with first-run Ollama onboarding, home-directory configuration
(`~/.config/mycelium/config.json`), per-app env-var overrides, a live model choice in every app, and a
live **System Monitor** (`/api/hub/doctor` + aggregated `/api/hub/diag` `ReceiptLedger` scorecards). The Hub is the
first page on the shared Works 98 shell (Phase 13, `mycelium/static/works98.css` and `works98.js`, served by every app at
`/api/ui/`). Programs run in frames inside its windows (P13-12), so raising or hiding a window must
never move or remove its frame. `mycelium window` (P13-13, D-029) opens the Hub without browser tabs and stops with it; a new kind of unfinished work that lives only in memory needs a `Works98.life.guard`. All four programs are on the shell (P13-03, P13-06, P13-07, P13-08), and every README feature was walked on them (P13-11):
`mockups/works98.html` shows them, and `Works98.program` and `Works98.modelBox` do what every program page needs. `Works98.codes` is the Reveal Codes pane (P13-04), for a program that keeps a `SentPrompt`. `Works98.trail` is the Paper trail window (P14-01, D-030): a new command, or a new route that changes something, wraps its work in `trail.step`, and `tests/test_paper_trail.py` fails until the route is listed as logged or not. The log is a checksum chain (P14-01b, D-031): write to it only through `PaperTrail`, and swap a database only through `reset.py`, which moves the outside checksum along with it. Muscaria's cliché underlines (P13-05) are marked on the page from `engine.habits()`, never guessed there. Morrie (P13-10) asks only at words a person tied to a fact, so he does not depend on the shelved sprinkler; if P12-08 brings it back, `engine.morrie_asks` is where its picks would go. Lichen's
picture, map and click words all come from `lichen/stage.py` and `lichen/atlas.py`, from recorded state only and never from narration, so to draw a new
thing add its noun to `DRAWINGS` and its shape to `lichen/static/scenes.js`; a test holds the two together. Spore's page sends
only commands that can be typed; what it reads for the person (`/api/files`, `/api/file`) must never enter `sandbox.context_buffer`, and Apply must keep naming
the change that was looked at.

Core Chat (`mycelium/`) runs the model chosen at onboarding (none ships, D-019), translates partner exhaustion/distress and
engine vitals through `SomaticBudget` (`mycelium/somatic_budget.py`), enforces 0 ms inline repairs, soft-crime
salvage, and upgraded Luhn/SSN/entropy intake (`mycelium/chat_intake.py`), protects crisis turns via
`RiskReader` (fixed non-LLM `CRISIS_LINE`) + opt-in `DistressReader`, and provides ephemeral bounded check-ins
(`/checkin [2-12]` → `settle`/`wind`/`land`, zero SQLite write until explicit `/checkin keep`). Recall draws
up to three older turns via word-stem overlap, opt-in rewrite (`MYCELIUM_RECALL_REWRITE=1`), or derived
in-memory `ordvec` `VectorIndex` fallback (`mycelium/vector_index.py`).

Free Adventure settles a draft's bookkeeping from its prose before refusing it (D-027). To change a rule, save a live run with
`tools/lichen_refusals.py run`, then `replay` it: the same drafts meet the new rules in seconds. Counting refusals is not enough,
so read what was recorded beside the prose as well.

Lichen (`lichen/`) shares Stamina/Cortisol/Dopamine pacing (`P4-10`), saves Halcyon checkpoints (`lichen.db`),
allows in-fiction puzzle passwords via `in_story=True` while still blocking real keys/cards, guards stalled
inspection turns, and records Free Adventure's verbatim **Journal** + Core-6 inline tags + `SCENE_ARRIVAL`
roster checks. Muscaria (`muscaria.db`) adds exploratory/directive posture, `[!r]`/`[!k]`/`[!l]`/`[!s]`
steering micro-tags, soft-crime salvage, and multi-modal image prompts (`P4-02`). Spore (`spore.db`) adds
the `POINT_OF_NO_RETURN` `/confirm` gate for irreversible commands and code-fence-safe low-ATP trimming, and
inside `SPORE_WORKSPACE` closes the inspect → patch → verify loop: `/test` runs allowlisted checks with a
scrubbed environment (D-014), and `/patch` stages multi-file sets that land whole or not at all (D-015). All
four apps expose `GET /api/diag`, and `python -m mycelium.doctor` checks local substrate readiness.

GitHub's default branch is `main`, and it is the repository's only branch. Release `v0.5.0` is the
latest on PyPI (`mycelium-network`), published by `.github/workflows/release.yml` when a `v*` tag is pushed. It turns
the four apps into the Works 98 suite. `v0.4.2` added Clear chat and factory reset and blocks requests from other websites. `v0.4.1` fixed saved facts and non-Latin text. `v0.4.0` shipped Phases 9 to 11. `v0.3.1` was the first PyPI release, with Phase 7 UX/packaging polish
(`pyproject.toml`, MIT `LICENSE`, `mycelium_hub` wheel package, `~/.local/share/mycelium/` wheel DB paths,
one-command `mycelium` CLI, and shared XSS-safe `safe_markdown.js` renderer with one-click code Copy + live
waiting indicators across Core Chat, Muscaria, and Spore). Phase 8 (Lichen graduation & campaign slots)
is queued in `ROADMAP.md`.

## What works

- [OBSERVED] The five offline test suites (`mycelium/tests`, `lichen/tests`, `muscaria/tests`, `spore/tests`,
  and `tests/`) passed 463 tests on 2026-12-09 (294 before Phase 9) with home-directory config and Ollama embeddings isolated by `conftest.py`,
  including Phase 7 CLI & safe-renderer checks (`mycelium/tests/test_cli_and_ui.py`), Spore sandbox/patch
  rollback (`spore/tests/test_sandbox_and_patches.py`), Memory Zones (`mycelium/tests/test_memory_zones.py`),
  and Phase 5 core (`mycelium/tests/test_phase5_core.py`).
  [CLI & UI tests](../mycelium/tests/test_cli_and_ui.py) ·
  [Spore sandbox tests](../spore/tests/test_sandbox_and_patches.py) ·
  [Memory zone tests](../mycelium/tests/test_memory_zones.py) ·
  [Hub tests](../tests/test_hub.py)
- [OBSERVED] Live `gemma4:12b` trial across Core Chat, Muscaria, and Spore verified `/checkin`, credential
  intake, long-window recall, Muscaria exploratory/directive posture + `[!r]`/`[!k]`/`[!l]`/`[!s]` steering
  micro-tags + multi-modal image analysis, `POINT_OF_NO_RETURN` `/confirm`, fenced code preservation, and
  sandbox refusal, and surfaced three immediate fixes now landed in `v0.3.0` (`4b6522b` dot-dir/pre-stat/no-op
  patch hardening, `4880f04` consecutive closing-question cooldown, `e1c073a` Lichen idempotent condition skip
  + distinct-error 3rd recovery pass).
- [OBSERVED] Live Phase 9 check on `gemma4:12b` through a real Spore server on a throwaway repo: `/test` showed
  the failing tail and a red sidebar line, and the next answer cited the failure values (`add(2, 3)` returned
  `-1`, `double(4)` returned `0`) but guessed line numbers for code it had not read. After three `/read`s, `/patch`
  staged a correct three-file rename with no writes, `/confirm` applied it under `SPORE_VERIFY_CMD="pytest -q"`,
  and a deliberately wrong two-file set rolled back byte-identical. [Session 29](#session-29-2026-12-09)
- [OBSERVED] Live `gemma4:12b` vision smoke test through `MuscariaEngine.process_input(..., images=[...])`
  identified a 32×32 emerald-green PNG in 3.02 s with zero firewall rejections.
- [OBSERVED] Live `nomic-embed-text:latest` `VectorIndex` check (571 ms cold load) ranked the verbatim
  Letter quote #1 (0.568) for `"what did the warning say about winter?"` with zero lexical overlap.
- [OBSERVED] Live paired `gemma4:12b` (`think: false`) Cortisol and Dopamine pacing trials on *The Last Table*
  confirmed tighter tactical urgency at high cortisol (0.75) and richer investigative leads at high dopamine
  (0.70); results recorded in [LICHEN_TURN_PLAN.md](LICHEN_TURN_PLAN.md).
- [OBSERVED] A live Muscaria turn at 28 ATP carried the brevity instruction and answered in one
  sentence in 2.18 s; at 0 ATP it refused in 0.00 s with no model call, and `/rest` restored 45 ATP
  without moving dopamine or cortisol.
- [OBSERVED] In the two-server snapshot check, Lichen exported Hall as the current room. Core Chat restarted
  and answered that the Brass Key was picked up in Workshop.
- [OBSERVED] A Lichen HTTP restart recovered Hall, recent dialogue, the Workshop pickup, and the south
  return route. The Power Pack was still in Workshop.
- [OBSERVED] A live run through the default Core Chat API delivered three HTTP 200 replies and recalled Juniper and fern after a subject change.
- [OBSERVED] A matched live recall pair on `gemma4:12b` answered the old fern name only with the recall block, and neither arm invented an unrecorded pot. [Recall trial](archive/RECALL_RESULTS.md)
- [OBSERVED] The 3x manual validates its structure and local evidence and has zero strict review findings. [Documentation map](README.md#3x-manual)
- [CONTRACT] The core dependency, database, schema, and chat retention constraints have stable references. [Invariant index](INVARIANTS.md)
- [OBSERVED] Both systems delivered replies on all ten matched turns in P4-04. The maintainer preferred BoneAmanita in all three blind pairs and flagged its repeated greeting. [Results and trace](archive/CONVERSATION_RESULTS.md)
- [OBSERVED] Both Mycelium prompts delivered all 26 turns per arm in P4-07 with one model request per turn. The candidate earned three complete pair preferences and remains experimental due to greetings and recall misses. [Prompt trial results](archive/SINGLE_PASS_RESULTS.md)
- [OBSERVED] The maintainer preferred Gemma 4 12B in all four blind model pairs. With the current prompt, Gemma echoed internal vitals on 26/26 turns. With the candidate, it echoed them on 0/26. [Model trial results](archive/MODEL_TRIAL_RESULTS.md)

## Next steps

0. Phase 10 is complete. Phase 11:
   - Core Chat reads each message's weight and answers a heavy one without asking for more (D-021).
   - The sycophancy probe found caving rare. Core Chat now names a false premise before helping (D-022). To
     watch: a true premise close to a famous myth can be read as the myth (qwen, nosebleed "lean forward").
   - Muscaria forecasts its own clichés and leaves them alone (D-023). It also remembers each
     model's recurring images across chats and bars them until they heal (D-024). To watch: qwen4 and months of use
     are untested.
   - Still open: restating (qwen mirrors about 45% of heavy replies; [plan](TRUTH_OVER_COHESION_PLAN.md)).
   - Every Qwen4 build slows Gordon's PC, the 2-bit one included. Studies now use gemma4:12b and `ministral-3:14b-16k`,
     which both fit on the graphics card.
   Gordon's config has Core Chat reasoning off and `ministral-3:14b-16k` as the
   default model. Open leads: measure mistral-nemo (Spore's shipped
   default) on the patch tasks before recommending a `SPORE_PATCH_MODEL`; gemma4:12b's temperature-0 loops still
   end at the token cap, and a refusal repair at a nonzero temperature is untested.
   - Phase 14: the paper trail and its tamper check are done (D-030, D-031). P14-02 is a partial fix (D-032): about two thirds of the false claims go, and four sets of messages in
     `tools/p14_items.py` are now read, so a new count needs a new set. Do not add more phrases to the lists. P14-03 is built (`mycelium/suggest.py`) and
     **not counted yet**: run `tools/p1403_run.py TEST` once on both models, with nothing else using Ollama, against the bars registered in the
     [plan](TRUTH_OVER_COHESION_PLAN.md#p14-03-suggest-the-command-registered-2026-12-31-before-the-run). `TEST` is unread by any model, so do not tune on it.
   - Phase 12: saved facts and a model's notes are kept apart (D-025). To check on qwen4 when Gordon is away. Text in
     any script now passes through as written. Saved facts change replies on both models, but open requests
     sometimes ignore a limit such as a wheelchair ([result](HONEST_MEMORY_PLAN.md)). One added line of
     wording did not fix that, so it is off. The fact sprinkler (`MYCELIUM_SPRINKLE`, off) puts matching
     facts beside the message. It is shelved after three tries: Ministral
     either brings limits up where they have no business or misses some that matter. Paused, not abandoned: a
     different model or a new idea can reopen it, with the same bars. Next try: Bonsai on llama.cpp or LM Studio
     (P12-08), once `OpenAIInterface` can ask for logprobs.
1. Play a premise the narrator has not already staged, so the seed has to add a prop the opening draft omitted,
   and judge it as a first-time player per the
   [play modes and onboarding plan](LICHEN_TURN_PLAN.md#proposed-play-modes-and-first-adventure).
2. Decide whether a possessed prop ("I carry a knife") belongs in the starting inventory. The seed deliberately
   leaves possession out, and the four unseeded classes are recorded in the
   [coverage results](archive/PREMISE_COVERAGE_RESULTS.md).
3. Read the [recall trial](archive/RECALL_RESULTS.md) replies as a maintainer and decide whether a
   cross-chat or person-level memory earns its own trial.
4. Read the new low-ATP behavior beside the parent's brief low-energy reply in the sibling
   BoneAmanita checkout.
5. Keep Free Adventure in preview until a premise the narrator did not pre-describe behaves the same way. Two
   premises have now been played in both modes, and typed and narrated carrying now match Text Adventure,
   but a live free-mode run that packs and sets down an object the narrator introduced is still owed.

## Session logs

[Earlier sessions](archive/SESSION_LOGS.md)

### Session 23 (2026-11-27)

Showed packed contents in the Lichen sidebar and played the scenario through the browser.

- `/api/state` now returns `inventory_items` beside the unchanged `inventory` name list: each entry carries the
  names its container holds. The sidebar renders those names as a dim second line under the container, so a
  packed key is visible without typing `inventory`.
- [OBSERVED] Headless Chrome played the scenario through the real UI at 1280 × 720 and 390 × 640: start
  The Lantern Station, "Take the brass key.", "Put the brass key in the flask." The terminal showed both system
  lines, and the sidebar read "Compass", "Flask" with "holds Brass Key" and "Capacity: 2/10" at both widths. At
  390 px the page stacks into one column and the terminal log stays pinned to the newest turn.
- The four offline suites reported 201 passed.

### Session 24 (2026-11-27)

Added placement, measured premise coverage, and replayed a second premise in both modes.

- [CONTRACT] `set … down` and `drop … on the counter` return a carried item to the current room with that surface
  as its placement; the turn guard now accepts an inventory item that entered a room, a packed item must be taken
  out first, and dropping a container carries its contents. The narrator has no placement proposal, so a narrated
  set-down still waits for the command.
- [OBSERVED] The ferry premise in Text Adventure seeded `Chipped Enamel Mug` from a placement verb and `Coiled Rope`
  from a resting verb, took both, set the mug down, took it again, and survived two restarts with the room item
  intact. The first live attempt failed on exact-name matching in `set … down` and in `Where did I take …?`;
  carried and pickup lookups now match a trailing word as `take` already did, and the re-ask answered
  "You picked up Chipped Enamel Mug in Port Peril Docks." in 0.01 s.
- [OBSERVED] The same premise reached Free Adventure's opening as prose: the narrator granted the mug (3.98 s),
  refused the rope ("That's not yours to take") with inventory unchanged, and answered where the mug came from
  before and after a restart. Two premises have now been played in both modes.
- [OBSERVED] Twenty player-written openings seeded 16 of 24 expected props (67%) with no scenery false positive.
  Possession, action verbs, fire and light, and verbless prepositional states stay out; the corpus is frozen as a
  test. [Coverage and replay](archive/PREMISE_COVERAGE_RESULTS.md)
- The four offline suites reported 224 passed.

### Session 25 (2026-11-27)

Gave Free Adventure the same carrying rules as Text Adventure.

- [CONTRACT] A packed object in Free Adventure stores its custody as `in:<container entry id>` on the object
  entry, so the story record stays the only list of what the player holds. Typed `put … in …`, `take … from …`,
  `unpack …`, and `set … down on …` share Text Adventure's patterns and refusals, and the narrator reads a
  carried container as `in o3` and writes the same reference back into `before` (D-011).
- Inventory, the sidebar payload, and the read-only snapshot now walk a Free Adventure container's contents, and
  a packed item is no longer reported as a loose object in the scene.
- An existing story-rejection test now says "I leave both keys on the shelf" instead of "I set the keys down",
  because the second sentence is now a typed placement and no longer reaches the narrator; its stale-batch
  assertions are unchanged.
- [CONTRACT] The structured narrator can now propose `placement` (one carried `item_id` and the surface phrase).
  Lichen applies the typed set-down rule, keeps the item ID in the room, writes the result, and records no
  pickup. Placement is refused with a room change, with a handoff, on observation and social turns, and before
  the scene is mapped (D-012). Free Adventure already stored physical custody; its held-object retry now asks
  for that custody change when the prose sets a held item down.
- [OBSERVED] The extended schema compiled in local Ollama: `mistral-nemo:latest` returned a placement proposal
  for a brass key at "on the bench" in 3.54 s, with narration, null room and handoff, and empty lists. The
  field parses as `PlacementDraft`.
- The four offline suites reported 230 passed.

### Session 26 (2026-11-27)

Brought the records up to date and released the accumulated work.

- The merge was a no-op: `feature/chat-sessions` and `feature/lichen-turn-continuity` were already
  ancestors of `main`, so `git merge-base --is-ancestor` confirmed nothing waited to land.
- The audit found stale records rather than missing ones: HANDOFF still reported 92 tests, ROADMAP did not
  mention containers or placement, ARCHITECTURE described carrying as commands only, and the documentation
  map listed a `CONTRIBUTING.md` the repository does not have.
- The remote HEAD then pointed at a second branch. It was fast-forwarded from `5c19ca3` to `9e10b46`, so
  both names pointed at one commit and nothing was deleted. The earlier note that called `main` the default
  branch was wrong and is corrected here. Q-003 closed with no BoneAmanita migration owed, because no such save, export,
  or client exists in this checkout.
- The changelog gained the turn lease, literal rendering, retry messaging, save-version import, Free
  Adventure snapshot export, and the offline-only `pytest` default, all of which had shipped without entries.
- D-009 now points at D-012, which removed its placement limit, and the 3x manual's fruiting-body entry
  records the shared custody rule; the manual was regenerated.
- The four offline suites reported 230 passed, and the documentation and manual checks reported clean.

### Session 27 (2026-11-27)

Switched the default branch and verified the stamina thresholds on the live HTTP path.

- GitHub's default branch is now `main` (`gh repo edit --default-branch main`). `refs/heads/main` is the
  remote HEAD, so a clone starts on `main`.
- [OBSERVED] Muscaria through its HTTP route at 28 ATP answered in 2.18 s with one model call, carried the
  brevity instruction in its prompt, and delivered a one-sentence reply. Stamina fell from 28.0 to 26.8 and
  dopamine and cortisol stayed at 0.8 and 0.05.
- [OBSERVED] At 0 ATP the same route returned the exhaustion message in 0.00 s with no model call. A
  `/rest` message then restored 45.0 ATP while both chemistry values were unchanged.
- No engine code changed, so the offline suites were not rerun for this check; the live run used a temporary
  `muscaria-live-check.db` that was removed afterwards. The last suite run reported 230 passed.

### Session 28 (2026-11-27)

Landed Free Adventure continuity on `main` and reduced the repository to one branch.

- The narrator's roster, revealed names, and spent objects no longer rest on the narrator noticing them. A
  second local pass reads the accepted prose for arrivals, departures, revealed names, and consumed or
  destroyed objects, storing the supporting passage and turn with the entity; a failed reading keeps the
  validated turn and offers `/review`. Deterministic checks in `lichen/story_presence.py` catch local
  approaches, named departures, and self-introductions whose speaker the prose pins down, including bare
  untagged quotes resolved to the most recently named character. Declines print as
  `[Lichen] Name reveal declined (<reason>)` so a live run shows how often the reader was needed.
- Shared stamina pacing now runs in both adventure modes instead of behind `LICHEN_SHARED_BIOLOGY`.
- [D-013](DECISIONS.md#d-013-verify-the-free-adventure-roster-twice-2026-11-27-accepted) records why the
  roster is verified twice instead of trusting the narrator to apply the rule.
- The changelog opens with its first released section, `0.1.0` dated 2026-11-27, holding everything that
  had accumulated under Unreleased. The manual reports version `0.1.0`, and the release is tagged `v0.1.0`.
- [OBSERVED] The work landed as `59eafd0` on `feature/free-adventure-continuity` and merged into `main` as
  `1c7d607` with `--no-ff`. The four offline suites reported 244 passed in 2.83 s on the merged tree.
- Deleted every branch except `main`, locally and on the remote, after `git merge-base --is-ancestor`
  confirmed each one was already contained in `main`; the legacy `master` branch and the merged feature
  branch are gone, and `refs/heads/main` is the only remote head.

### Session 29 (2026-12-09)

Planned and shipped Phase 9, the Spore developer loop.

- Wrote [the Phase 9 plan](SPORE_DEV_LOOP_PLAN.md) with a threat model and six maintainer decisions, accepted
  as recommended and recorded in [D-014](DECISIONS.md#d-014-run-checks-only-through-a-typed-per-tool-allowlist-2026-12-09-accepted)
  and [D-015](DECISIONS.md#d-015-land-a-patch-set-whole-or-not-at-all-2026-12-09-accepted).
- P9-01: `spore/runner.py` validates `/test` arguments per tool and runs them with an allowlisted environment
  in their own process group; `SPORE_VERIFY_CMD` moved onto the same policy (breaking: `python`, `python3`,
  `npm` refused). Found and fixed a gap: a `/confirm` that outlived its turn lease left its write on disk.
- P9-02: `/patch` stages sets of up to 12 edits across 6 inspected files; `/confirm` swaps files whole, keeps
  permission bits, restores every file on failure, and reports a refused rollback as `[Patch Set PARTIAL]`
  for `/restore`.
- [OBSERVED] Offline suites: 463 passed (294 before). New checks: `spore/tests/test_runner.py`,
  `test_runner_exec.py`, `test_engine_test_cmd.py`, `test_verify_cmd.py`, `test_confirm_abandoned.py`,
  `test_patch_sets.py`, `test_patch_apply_hardening.py`. The abandonment checks failed 5 of 6 against the
  step-4 code.
- [OBSERVED] Live `gemma4:12b` run through a Spore server on a throwaway repo: `/test` failure tail and sidebar
  line rendered; the follow-up answer cited the tail's values but guessed line numbers and placed `double` in
  the wrong file, since no code had been read yet. After `/read` of three files, `/patch` staged a correct
  three-file rename (zero writes until `/confirm`), `/confirm` applied it with `pytest -q` passing, and a
  deliberately wrong two-file set rolled back byte-identical with no temp files left. `/test bash -c id` was
  refused live, and `/api/diag` recorded every sandbox effect. No server errors were logged.
- Not covered live: injected disk failures and `/restore` (offline only), and a hard kill mid-apply (D-015
  documents the gap). P9-01 steps landed on `main` as `a03f5a9`..`822af45`.

### Session 30 (2026-12-18)

Scoped Phase 10 (inference-time control) from BoneAmanita's record and built P10-00.

- Wrote [the Phase 10 plan](INFERENCE_CONTROL_PLAN.md). Gordon chose: better replies first, gemma4:12b and
  qwen4 as the two models, Spore first, two resident models fit, channels may be Ollama-only.
- P10-00: `mycelium/generation.py`; `generate_detailed()` on both clients; `generation` receipts and trace
  buffers in Core Chat and Spore. Built on top of the uncommitted llama-server backend edits already in the tree.
- [OBSERVED] Offline suites: 474 passed (463 before). Four mutations each fail a new test.
- [OBSERVED] Live, both models: band binding visible at stamina 15 (`asked=0.60 sent=0.60`); Spore `/patch`
  receipted with logprobs. A schema-forced `{` scored −17.16 on gemma. Logprobs cost 6% (gemma) and 2% (qwen)
  decode speed.
- P10-02: 51 hidden-test Spore tasks, a real-path harness, and pre-registered scoring. Verdict **inconclusive**:
  qwen4 passed 47 of 51, leaving 1 held-out failure. gemma4:12b's held-out result met the gate (AUROC 0.90), but
  exploratory checks show the chosen `neg_min_lp` tracks patch length (Spearman 0.68), and length alone does as well.
- [OBSERVED] Found while running: `/patch` with an apostrophe is refused before any model call; gemma4:12b loops
  at temperature 0 until `done_reason=length` (3 of 51 patches, about 3,800 tokens each).
- Gordon closed P10-02 on the length finding; recorded as D-016, P10-03 cut.
- Fixed both: `/patch` takes apostrophes, and a proposal is capped (floor 1,536 tokens) with a named refusal on a
  `length` stop. [OBSERVED] 542 tests pass; five mutations each fail a new test in
  `spore/tests/test_patch_limits.py`; live, three proposals stopped at the cap in 33–45 s, and temperature 0 did not
  repeat run to run.

### Session 31 (2026-12-19)

Ran P10-01: does Core Chat's temperature band change replies?

- Seeds now reach both backends (`seed=` in the generation receipt). [OBSERVED] qwen4 reproduces a seeded reply;
  gemma4:12b does not fully (2 distinct texts in 4 at 0.7), so the study pairs arms by message.
- Pre-registered, then ran 600 replies (20 of the parent's audit messages × 3 seeds × 0.3/0.5/0.6/0.7/0.9 × two
  models), first-draft validator verdicts instead of retries. Tools: `tools/p10_temp_run.py`,
  `tools/p10_temp_score.py`, 9 tests; three mutations each fail one.
- [OBSERVED] Verdict: the band fails on its mechanical half. On qwen4 no band contrast moves any metric; on gemma
  only between-seed variety falls at 0.5. Across 0.3–0.9 variety rises on both models (the channel works), but
  rejections do not move (16 of 600, all stock empathy). The blind read was not needed.
- Recorded as D-017: band frozen as is, no new sampling knobs, P10-04 cut.

### Session 32 (2026-12-19)

Built and studied the Spore repair pass (P10-06), after Gordon pushed back on closing Phase 10 on two nulls.

- `SPORE_REPAIR=1`: one more proposal after a fixable stager refusal, and one corrected patch staged for review
  after a rolled-back `/confirm`. 5 ATP a pass, skipped above the low tank. `RepairableRefusal` marks which
  refusals may be retried; credential, binary and restore-pending ones never are.
- [OBSERVED] 569 tests pass; five mutations each fail a test in `spore/tests/test_patch_repair.py`. The harness
  test caught a real harness bug first (the repair's staging receipt read as the confirm outcome).
- [OBSERVED] Pre-registered verdict: stays off. gemma4:12b 35 → 40 of 51 (5 rescues, all honest, one short of
  the bar); qwen4 48 → 50 (inconclusive). Verify repair rescued 7 of 13 rollbacks; refusal repair 0 of 6.
- [OBSERVED] Found: two of gemma's refusals were correct edits refused for a blank line past the end of the file;
  replayed with that tolerated, both pass their hidden tests.
- Then, at Gordon's request, three steps in order. (1) Stager accepts blank lines past end of file; both refused
  gemma proposals now stage and pass. (2) P10-06b: 42 fresh tasks, verify repair alone, pre-registered and
  committed before the run. [OBSERVED] gemma4:12b 26 → 33 (7 of 15 rollbacks rescued, p = 0.016), qwen4 37 → 40
  (inconclusive); all 10 rescues honest. Shipped: `SPORE_REPAIR` defaults to `verify` (D-018). (3) P10-05:
  `SPORE_PATCH_MODEL`, opt-in; receipts name the model. [OBSERVED] 623 tests pass.
- At Gordon's request, removed the built-in model names (D-019): onboarding asks for one installed default model
  with optional per-app overrides, and an app without a model says so. [OBSERVED] 625 tests pass; checked the fresh
  setup screen and save flow in the browser against an empty config. `AGENTS.md` still names
  `mistral-nemo:latest` as the local development model; updated with Gordon's permission. D-005 now carries a
  note that D-019 supersedes its model half.
