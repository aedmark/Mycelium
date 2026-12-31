# Architecture

The Mycelium Network is a biological architecture for Language Model agents, isolating the generic math/physics from the mode-specific interaction layer.

## Boundaries and rules

- **Core independence:** `mycelium/` supplies shared primitives and runs Core Chat. It must remain independent of the fruiting bodies. [INV-001](INVARIANTS.md#inv-001-core-dependency-direction)
- **Lore delegation:** Each fruiting body (`lichen/`, `muscaria/`, `spore/`) defines its own `lore/` (dictionaries and system prompts) which override the baseline physics interactions.
- **Live LLM:** Interactions pipe directly into the local Ollama node.

## Components

| Component | Responsibility | Found in |
| --- | --- | --- |
| Lexicon | Maps raw text into physical vectors (`narrative_drag`, `flow`, `tension`) | `mycelium/lexicon.py` |
| Physics | Tracks somatic energy (Stamina) and neurochemistry (Dopamine/Cortisol) | `mycelium/physics.py` |
| Composer | Builds system prompts dynamically based on physical constraints | `mycelium/composer.py` |
| Store | Halcyon SQLite database for persisting memory | `mycelium/store.py` |
| Fruiting Body | A web UI that loads a specific lore and connects Mycelium to the user | `lichen/`, `muscaria/`, `spore/` |

## Data flow

1. User sends text to the FastAPI backend.
2. The Engine calculates the physical cost of the text via the localized Lexicon.
3. The Physics packet updates Stamina and Neurochemistry.
4. The Prompt Composer generates a state-aware prompt.
5. `OllamaInterface` queries the model chosen for that app. Mycelium ships no model: the person picks a default at Hub onboarding (or sets `MYCELIUM_DEFAULT_MODEL`), and each app may override it in the Hub, its sidebar, or its own env var. Until one is chosen, a client refuses to call and the app says no model is set ([D-019](DECISIONS.md#d-019-ship-no-model-and-ask-for-a-default-at-onboarding-2026-12-19-accepted)). Core Chat sends reasoning mode disabled; its prompt was tested with `gemma4:12b`.
6. The Firewall checks configured phrases. Core Chat, Lichen, and Muscaria update vitals after a rejected draft and recompose before the next attempt. Spore uses a fixed prompt during the turn because its retry policy leaves vitals steady.
7. The valid response and biological vitals are sent to the frontend.

Each fruiting body sends the current spatial drag and energy values to the composer. The turn applies
metabolism once and allows up to three generation calls, stopping as soon as a draft passes validation
or the model returns no response. Lichen applies an accepted room description after validation.

Stamina pays for a delivered reply. Below 30 ATP Spore and Muscaria append a brevity instruction, so a
low tank shortens the answer instead of ending the session. At zero ATP they refuse the turn before the
vector is applied, which costs nothing and reaches no model. `/rest` restores 45 ATP below that threshold
and leaves dopamine and cortisol alone; a model outage or a firewall stop refunds the turn's ATP.
Both Spore (`spore.db`) and Muscaria (`muscaria.db`) persist completed exchanges and vitals in Halcyon
records (`spore.session.v1`, `muscaria.session.v1`), pass the six most recent exchanges plus optional
`recalled_turns` to the composer, restore on `GET /api/state`, and reset deliberately via `POST /api/session/new`.
Muscaria also accepts up to four validated base64 images per turn (upload or clipboard paste) and forwards
them through `OllamaInterface.generate(..., images=...)` for vision-capable local models such as `gemma4:12b`.
Pictures are kept with their turn (`muscaria.pictures.v1.<turn>`) and served by `GET /api/pictures/{turn}/{index}` so
the page can show them again. Only the new picture is ever sent to the model, and `past_pictures` keeps descriptions of
earlier ones out of that prompt, so an old description cannot stand in for the picture in hand.

## Proposed successor boundaries

See [successor decisions](DECISIONS.md) for the session, turn, and context boundaries. Each fruiting body defines
a turn loop. Lichen adds map and inventory context and owns the world it presents.

## Core chat sessions

Core Chat saves each conversation's completed exchanges and vitals in the local `mycelium-chat.db` SQLite
file. The browser keeps the active chat ID in tab storage and the saved chat IDs in local storage for that
browser profile and address. The tab can retrieve a committed reply after a refresh, disconnect, or server
restart. **New chat** starts a separate conversation. **Delete chat** removes the selected conversation from the
database and the browser's saved list.

The prompt includes the current message and up to six prior completed exchanges. The full transcript is available
when reopening a saved chat. Messages and replies are limited to 4,000 characters each. The browser submits the
number of exchanges it last saw so it can reconcile a lost reply before a retry. Detected credentials make no
model call and do not enter the transcript. Only successful exchanges enter the transcript. A restart during a
turn can interrupt it before it commits.

A question that reaches past that window is answered from up to three older turns read out of the same
stored transcript by word overlap, with a newer turn winning a tie and each field excerpted to 300
characters. The evidence block names each turn's position and says a later turn outweighs an earlier one,
so a correction stays readable beside the fact it replaces. There is no index, embedding, or second copy,
which keeps deletion complete. Recall stays inside one chat and leaves an attached snapshot as separate
fictional context. Word forms that share a four-letter stem count as the same evidence, so "repot" finds
"repotted"; a true synonym does not, and that measured gap is the case for an embedding rather than an
index. An opt-in gate (`MYCELIUM_RECALL_REWRITE=1`) asks the model to restate the question in the
transcript's own words or answer `NONE` when that read finds no turn; the restatement only widens the words
the search accepts, so a refusal, or a model that cannot answer, leaves the word-stem read exactly as it was.
That transcript is sampled across the whole older history rather than cut to its newest turns.
When lexical recall finds nothing and local Ollama embeddings (`nomic-embed-text:latest` via
[vector_index.py](../mycelium/vector_index.py)) are reachable, Core Chat also runs a derived in-memory
`VectorIndex` (`ordvec` `SignBitmap` + `RankQuant`, with cosine similarity below 32 turns) gated by a
relative margin over distractors—storing no vectors on disk so deleting a chat still withdraws its memory
completely.
[Recall](../mycelium/recall.py) · [Recall trial](archive/RECALL_RESULTS.md)

## Lichen snapshot handoff

Lichen lists takeable objects separately from points of interest. A successful `/take` moves the
same item ID from its room to inventory and records the source room. The last successful pickup
stays available when the player moves to another room.

`GET /api/context-snapshot` exports the mapped room ID and label, known exits, visible items,
inventory, the last confirmed pickup, and capture time. Under the Hub, one click passes it on (D-028).
Lichen's page leaves the scene in the tab's session storage and opens Core Chat at `#job=scene`, and Core
Chat's page takes it from there and posts it to `POST /api/chat/snapshot`. The link holds no scene, so one
opened from anywhere else attaches nothing. Core Chat's own **Attach Lichen scene** reads the export directly.
Either app run by itself has no neighbor, so there the user saves a file and picks it. Core Chat validates the versioned projection and stores it alongside
the conversation. Old chats can load without an attachment. Attaching a newer snapshot replaces it.
The saved attachment remains at its original capture time until replaced.

Inventory items carry `contents` for anything packed inside them. Each nested entry repeats the item's
ID and name, so a packed object stays identifiable while it is out of the player's hands, and the field
is optional because it is additive: a snapshot written before containers loads with empty contents. The
version stays 1. A reader older than the change refuses the extra key because the projection forbids
unknown fields, so files move forward and old files still open in the new reader.

Core Chat answers a direct pickup-location question from the snapshot. Other model prompts can use
its values as game context. Core Chat has no command channel back to Lichen.

## Native Lichen Adventure

Lichen saves one active adventure in a versioned Halcyon record in `lichen.db`. It commits the
mapped rooms, confirmed routes, item IDs, inventory, pickup origins, vitals, and the transcript of completed exchanges together.
Only the six most recent exchanges enter the narrator prompt, limited to 2,000 characters per side. A failed checkpoint write restores the prior turn's state. The browser
loads the recovered room and saved transcript from `GET /api/state`. Set `LICHEN_DB` to select
another local save and use one Lichen process per save.

This follows BoneAmanita's native Adventure pattern. The narrator reads a JSON projection of the
current room, visible objects, confirmed routes, carried items, and latest pickup. Native commands
resolve standalone movement, inspection, and pickups. Known traversals establish valid return
routes. A draft for an uncharted destination must match the pending route. Room omissions leave
charted objects in place, and confirmed pickups remove the object from its room. Loose placement
provides access evidence. A matching contained or blocked label stays outside the takeable set.

Both play modes share one carrying rule. A packed item keeps its identity inside a carried container
(nested item records in Text Adventure, `in:<container entry id>` on the object entry in Free Adventure),
and a set-down item returns to the current room with its surface as the placement. The structured turn
carries `containers` and `placement` proposals, and the engine applies the refusals a typed command uses: a
carried container, a carried item, room inside, a free slot to take it back out, and no placement beside a
room change or a handoff.

The page draws only what this record holds (P13-07). `GET /api/state` and each turn's answer carry `stage` (the scene's
backdrop, the things and people in reach, the exits), `map`, and `pockets`, each with the exact words a click sends through
`POST /api/chat`. `lichen/stage.py` picks a drawing by the last word of a thing's own name and gives none to what is absent,
hidden, held by somebody or unknown; `lichen/atlas.py` lays the places out from their exits. All of it is worked out on
each request and nothing is stored. Text Adventure's journal is read out of the transcript in the same way.

World questions about the room, inventory, pickup origin, and visible exits can be answered directly.
Lichen keeps its native checkpoint independently of the selected Core Chat attachment.
[BoneAmanita native Adventure design](https://github.com/aedmark/BoneAmanita/blob/c9068525243b27accbf575685aea628be1ac0d35/docs/FRACTALOS_INTEGRATION.md#native-adventure-state-p13-19-d-059)

## Free Adventure continuity

A Free Adventure turn resolves in two passes. The narrator's validated draft settles the fiction and
writes the story, then [story_observations.py](../lichen/story_observations.py) reads that same accepted
prose with a second local call and records what the draft left unstated. The reader returns a `Reading`
of identifications (an existing participant given a new name) and findings (`appeared`, `departed`,
`consumed`, `destroyed`), each citing the integer number of one passage from that turn. The prompt lists
the scene-local entities by reference and the narration split into numbered passages, and the response
schema is narrowed per turn to the passages that exist and the references the prompt offered, so a
reading can neither invent a passage nor name an entity it was not shown.

Applying a reading appends `Observation` records (`turn`, `entity_id`, `kind`, `evidence`) and sets
`reviewed_turn`. Each observation keeps the passage that supports it, which is what `/review` and the
scene history read later. The reader can only add to what the prose states: a new participant's label
must appear verbatim in the cited passage, a revealed name binds to the existing record instead of
splitting one person into two, and a name another participant already answers to is refused. An explicit
apposition such as `Shadow, the hooded figure,` binds the name to that person even when the reader
overlooks it. A consumed or destroyed object must be resolved, empty of contents, and named in a passage that says it is gone (a key that
turned in a lock is still there, and a finding without that is dropped). It must also be supported by a
sentence stating the completed outcome rather than an attempt, a threat, or a plan. A reading that breaks
a rule gets one repair attempt on the same passage; if it fails again the engine keeps the validated
turn, leaves `reviewed_turn` unset, and offers `/review` beside the input, which reruns the same reading
without spending stamina on a new beat.

Deterministic checks run without a model and take precedence wherever the prose is explicit. Before the
reader, `reconcile_presence` registers local approaches, proximity stops, named departures, and returns,
and `reveal_names` binds a self-introduction only when a dialogue tag, or a pronoun tag whose neighbouring
sentence names exactly one person, pins the speaker; a bare untagged introduction follows the most
recently named participant. Player-attributed speech is never an introduction, and a pronoun tag that
stays ambiguous is left to the reader rather than guessed. Declines print
`[Lichen] Name reveal declined (<reason>)` so a live run shows how often the fallback was needed.
[story.py](../lichen/story.py) · [story_presence.py](../lichen/story_presence.py)

Story version 6 carries `observations`, `journal`, `inline_tags`, and `reviewed_turn`. Opening a pre-6 save replays the deterministic
passes over the turns since its last scene event, and an imported save whose observation or review turn
points past its transcript is rejected as invalid. The [checkpoint](../lichen/checkpoint.py) treats observations, journal entries, and inline tags as append-only: `verify_turn` refuses a turn that rewrites an earlier record, and a failed
write restores the prior state, roster included.
[D-013](DECISIONS.md#d-013-verify-the-free-adventure-roster-twice-2026-11-27-accepted) records why the two
passes stay separate.

### What the program settles, and what it sends back

A draft's prose and its bookkeeping are judged apart. Small models write a good beat and fill in the record badly, so
before a draft is refused Lichen settles each slip it can prove, using what it already has saved
([D-027](DECISIONS.md#d-027-settle-the-narrators-bookkeeping-from-the-prose-2026-12-30-accepted)):

| The narrator's slip | What Lichen does |
| --- | --- |
| The current scene as the destination | Reads it as staying (`settled_proposal`). |
| A move the prose never makes | The scene review decides. It cannot say *stay* if the prose may have moved the player. |
| Another place mentioned, such as a door heard from here | The scene review decides. |
| A wrong `before` | Uses the recorded value if the prose shows the change. If the prose never names the object, the change was meant for another one and is dropped. |
| A known object under `updates` | Reads it as object changes, each needing the same proof. |
| A finished pickup that was not recorded | Records it (`told_pickups`). Offers, conditions, speech, and things taken back do not count. |
| An object marked as taken that the prose names but leaves alone, and the player did not ask for | Leaves it where it was. |

Lichen still refuses a turn that ends somewhere the record does not, uses a consumed object, moves a held object on a
wrong idea of who holds it, sets something down without recording it, or gives one entity two states. The player sees
"The narrator couldn't continue" only when the last draft still does one of these. `tools/lichen_refusals.py` counts
refused turns over 30 fixed actions, and its `replay` puts saved drafts through today's rules.

## Free Adventure journal and inline tagging

Free Adventure captures verbatim written text, key dialogue, clues, and pacts in an append-only `journal`
ledger ([story_journal.py](../lichen/story_journal.py)) fed back to the narrator as `Journal (verbatim record)`
in `narrator_context()` and displayed in the page's Journal, which can be filtered by kind.

`StoryTurn` places `narration` before structured `object_changes`, `scene`, and `updates`, and instructs the
narrator to mark newly introduced or notable elements inline (`[[npc:...]]`, `[[item:...]]`, `[[doc:Source|...]]`,
`[[quote:Speaker|...]]`, `[[clue:...]]`, `[[place:...]]`). [story_tags.py](../lichen/story_tags.py) parses valid
tags, filters plural-crowd noise, defensively strips every `[[...]]` or malformed bracket before firewall
validation or display, and applies them deterministically onto `Story` while keeping `reconcile_presence`
(including `SCENE_ARRIVAL` for NPCs entering the room), `extract_document_quotes`, and `story_observations.classify`
active as safety nets. Cross-category duplicate quotes on the same turn are deduplicated in `append_journal_entry`.
Captured spans are saved in `story.inline_tags` for an optional, off-by-default **View > Mark what the narrator tagged**.
When local Ollama embeddings (`nomic-embed-text:latest` via [vector_index.py](../mycelium/vector_index.py)) are
available, `narrator_context()` ranks verbatim journal entries semantically using `ordvec` (`SignBitmap` + 4-bit
`RankQuant`, with exact cosine similarity below 32 entries) and cortisol-modulated recall breadth while keeping
Halcyon's verbatim `JournalEntry` records as the sole source of truth.

## Unified Hub and model configuration

[hub.py](../hub.py) mounts Core Chat (`/chat`), Lichen (`/lichen`), Muscaria (`/muscaria`), and Spore (`/spore`)
under one Uvicorn process while keeping `mycelium/` independent of all fruiting bodies ([INV-001](INVARIANTS.md#inv-001-core-dependency-direction)).
User preferences live in `~/.config/mycelium/config.json` (respecting `$XDG_CONFIG_HOME` and `MYCELIUM_CONFIG_PATH`),
managed by [config.py](../mycelium/config.py). Each engine resolves its Ollama model with priority: per-app
environment variable (`MYCELIUM_MODEL`, `LICHEN_MODEL`, `MUSCARIA_MODEL`, `SPORE_MODEL`) > saved config >
built-in default. [model_routes.py](../mycelium/model_routes.py) attaches `GET /api/models` (backed by
`list_ollama_models()` via `GET /api/tags`) and `POST /api/model` to all four apps so each model picker
auto-populates installed Ollama models and switches live when no turn is in progress.

The look is shared the same way. `mycelium/static/works98.css` and `works98.js` hold the Works 98 windows, menus, dialogs,
taskbar and icons, and every app serves its own copy from a fixed list at `/api/ui/<name>`, so an app still runs without the
Hub. The shell builds elements and sets words as text, never as markup. `Works98.desktop` is the window manager: each
program is a same-origin frame, raised by z-index and hidden by visibility, because moving a frame in the page reloads it.
`works98_guest.js` is the app's side: it takes jobs, model changes and picked chats from the Hub, and does nothing alone. In the other
direction, a program calls `Works98.host.tell` to name or close its window, and the desktop acts only on the frame that asked. The Hub's **Recent** list reads when each app last
saved (`HalcyonStore.record_saved_at`); Core Chat's part comes from the browser, which alone knows its own chats.

[window.py](../mycelium/window.py) runs the Hub with its window (P13-13, [D-029](DECISIONS.md#d-029-the-window-is-the-persons-own-browser-2026-12-31-accepted)).
`app.state.window` is a `WindowLife` then, and None under plain `mycelium` or `uvicorn`. One page in each browser holds
`GET /api/hub/window/line` open, chosen with a browser lock, because a browser opens only six lines to a place. The server stops 8
seconds after the last line closes, or 2 minutes after starting if no page ever came, but never while a reply is being written
(`app.state.busy`). A second launch finds the first by `GET /api/hub/window` and only opens another window.

`Works98.program` dresses a page as a program, and `Works98.modelBox` gives it the model picker. Muscaria and Core Chat use both.

Core Chat saves, for each reply, the ids and save times of the facts that were in its prompt (`cards` in the chat's saved state).
It never saves their words, so forgetting a fact leaves only an id behind. The page marks a card only when its save time still
matches, because a card saved again may read differently from the one that was sent.

Reveal Codes ([reveal_codes.py](../mycelium/reveal_codes.py)) shows the prompt behind the last reply. `PromptComposer.compose`
returns a `Prompt`, which is a string that also knows its named parts, so the model client sends exactly what the pane shows. A new
kind of part needs a name in `CODES` in `works98.js`. Each app holds one `SentPrompt` per chat, in memory only, because it repeats
saved facts and private check-ins. Reading it (`GET /api/prompt` in Muscaria, `POST /api/chat/prompt` in Core Chat) never holds the
chat, so a pane left open cannot turn a message away.

## The paper trail

[paper_trail.py](../mycelium/paper_trail.py) logs commands in Halcyon's `records`, with no schema change
(P14-01, [D-030](DECISIONS.md#d-030-an-entry-never-changes-so-words-live-beside-it-2026-12-31-accepted)). Each app keeps its own log
in its own database.

| Record | Holds |
| --- | --- |
| `log:<n>` with `kind: start` | When, which command, what came with it, whose word it ran on, and its scope. Written before the command runs. |
| `log:<n>` with `kind: end` | The start it belongs to, `done`, `refused` or `failed`, a short note, and the ids of facts it touched. |
| `log:<n>` with `kind: reset` or `restore` | Which backup, written by [reset.py](../mycelium/reset.py). |
| `log_words:<fact>:<n>` | A fact's words as entry `n` left them. Removed when the fact is forgotten. |

A new command wraps its work in `trail.step(name)` and calls `refuse`, `fail` or `fact` on the step. Pass `asked` only for words that
are not a fact's, because an entry cannot be changed later. `HalcyonStore.put_record` and `delete_records` refuse both prefixes.

Tampering shows (P14-01b, [D-031](DECISIONS.md#d-031-the-newest-checksum-lives-outside-the-database-2026-12-31-accepted)). Each entry holds `prev`, the checksum before it, and `sum`, a SHA-256
over its number and contents. A fact's words are covered through a `seal` made with a salt that is kept, and forgotten, with the words. The
newest checksum and its line number are also in `log-seals/` beside the config file, and in each backup's manifest. `PaperTrail.check()` compares
all of it, at startup, on `GET /api/log/check` and in the Hub's doctor report. It never writes. When a command follows a log that does not match its
outside checksum, a `mismatch` entry goes in first, so sealing the new line cannot hide the old problem. A command that can remove facts belongs in
`FORGETTING`, or a crash while it runs would look like tampering.

Core Chat's log is read with a chat's ID (`POST /api/chat/log`), and hides the words and the ID of any other chat; the rest use
`GET /api/log`. In Free Adventure a typed `/look` is a move in the story, not a command, so only `/pause`, `/review` and `/inventory` are logged there.

## False claims

[honest_reply.py](../mycelium/honest_reply.py) makes it rarer that a reply says something was saved, deleted, timed, sent or run
(P14-02, [D-032](DECISIONS.md#d-032-the-model-points-the-code-decides-and-it-is-only-a-partial-fix-2026-12-31-accepted)). It does not catch every claim, so
no feature may rely on it. The paper trail says what was done.

1. `only_asks` finds a message that is nothing but a request. The program answers with the line from `TRUTH`, and no model is called. In Core Chat a heavy message still goes to the model.
2. `note_for` tells the model that this part is answered, when the message says more. It names no command, because models explained them wrongly.
3. `settle` (Core Chat) and `settle_code` (Spore) run last, cut what is claimed and add the true line. In Core Chat `might_ask` decides whether
   the model is worth asking, then `ask_prompt` has it name the request and `claims_prompt` has it point at sentences.

A new command that saves, deletes or schedules something should get its line in `TRUTH` changed too, or the program will deny what it can do.
`MYCELIUM_HONEST_READER=0` turns off the two questions to the model. The `honesty` receipt says what was cut or answered.
`tools/p14_run.py` repeats a count, and `tools/p14_reads.json` holds the readings by eye.

## Suggested commands

[suggest.py](../mycelium/suggest.py) finds the command a plain request is asking for (P14-03). It runs nothing.

1. The page shows the reply, then asks `/api/chat/offer`, so no reply waits for a suggestion. `might_want` lets most messages through without a model call.
2. The model fills in a form (`FORM`). `read_form` decides what counts: quoted and pasted lines are removed first, a fact has to be in the person's own
   words with no "not" dropped, and only one saved fact at a time can be named for forgetting.
3. `offer_for` writes the line that is true now and the command a click would send. **Do it** sends it to `/api/chat` with `suggested`, through the same
   handler as a typed command. `may_be_offered` refuses anything off the list, and the paper trail records it as `approved`.

Nothing is offered in a private check-in or after the crisis reply. Tools, Suggest commands turns it off in that browser.
`tools/p1403_run.py` counts how often it is right.

## Clearing and factory reset

`POST /api/chat/clear` in Core Chat, Muscaria and Spore empties one conversation, and `/api/chat/unclear` brings it back until
the next message. Notes from a cleared chat lose their turn number, because turns start again at one and a new note could
otherwise overwrite an old one.

The Hub's reset lives in [reset.py](../mycelium/reset.py). The Hub hands it each app's database path, a way to hold the app
still, and a way to reload it, so the core still imports no fruiting body. The order is fixed: look, confirm, hold every chosen
app, back up and verify, erase, reload. Backups sit in `mycelium-backups/` beside the Core Chat database, each named only once
complete ([D-026](DECISIONS.md#d-026-prove-the-backup-before-a-factory-reset-2026-12-29-accepted)).

## SomaticBudget, safety gates, and diagnostics (Phase 5)

Phase 5 harvests BoneAmanita's proven single-pass guards into `mycelium/` while keeping `PhysicsPacket` and
`HalcyonStore` schemas unchanged ([INV-003](INVARIANTS.md)):

- **SomaticBudget & PartnerState ([somatic_budget.py](../mycelium/somatic_budget.py)):** Tracks partner
  exhaustion, distress, and effort at 0 ms and translates partner state + engine stamina/cortisol into concrete
  word/sentence caps, temperature bands, closing-question bans, and body-narration bans. `trim_to_word_cap`
  and `trim_to_sentence_cap` split fenced code blocks out first so code is never truncated.
- **Upgraded Firewall & Intake ([composer.py](../mycelium/composer.py), [chat_intake.py](../mycelium/chat_intake.py)):**
  Passes text on in any script, reads a copy with look-alike letters swapped for its checks, repairs leading sycophancy at 0 ms, flags
  `STOCK_EMPATHY`, `JUDGES_THE_OTHER_PERSON`, `STAGE_DIRECTION`, `DISTRESS_ADVICE`, `CHECKIN_HOOK`, and
  repeated 6+-word reply openers, and salvages soft-crime sentences (≤ 50% cut) on the final attempt while
  rejecting hard scaffold leaks and credentials. `chat_intake.py` adds Luhn card checks, SSN, mixed hex,
  high-entropy token blobs (with UUID-safe boundaries), `redact()`, `scrub_all()`, and `in_story=True` so
  Lichen and Muscaria allow in-fiction passwords while still blocking real keys and cards. Spore (`in_code=True`)
  checks known key formats and cards only.
- **StageArbiter, Bounded `/checkin`, & Crisis Protection ([gate.py](../mycelium/gate.py), [checkin.py](../mycelium/checkin.py), [distress.py](../mycelium/distress.py)):**
  `StageArbiter` enforces `MAX_CONSECUTIVE_HOLDS = 2`, a 5-turn post-hold grace window, and a distress shield
  (`distress >= 0.4` suppresses non-safety holds). Core Chat's `/checkin [2-12]` runs a 3-phase arc
  (`settle` → `wind` → `land`) strictly in memory with zero SQLite persistence unless explicitly committed via
  `/checkin keep`. `DistressReader` is opt-in (`MYCELIUM_DISTRESS_READER=1`). `WeightReader` is on by default
  (`MYCELIUM_WEIGHT_READER=0` disables it): a heavy, non-distressed message (weight ≥ 5/9, grief or joy) closes the
  question and gets a direct answer, with the weight and posture in the budget receipt
  ([D-021](DECISIONS.md#d-021-read-a-messages-weight-and-answer-a-heavy-one-without-asking-for-more-2026-12-20-accepted));
  [theatre.py](../mycelium/theatre.py) holds the P11 counters. The premise check (on by default,
  `MYCELIUM_PREMISE_CHECK=0` disables it) adds one guidance line on non-distressed turns asking the reply to name
  a false premise before helping ([D-022](DECISIONS.md#d-022-name-a-false-premise-before-helping-2026-12-20-accepted)). `RiskReader` pairs a 0 ms crisis
  floor and 6-turn sliding window with a fixed non-LLM support line (`CRISIS_LINE`) and immediately closes and
  clears any active check-in.
- **Fruiting Body Guards & Observability ([receipts.py](../mycelium/receipts.py), [doctor.py](../mycelium/doctor.py)):**
  Lichen guards stalled inspection turns; Muscaria adds exploratory/directive posture and `[!r]`/`[!k]`/`[!l]`/`[!s]`
  steering micro-tags, and forecasts its own clichés before writing ([motif_ledger.py](../mycelium/motif_ledger.py),
  on by default, `MUSCARIA_MOTIFS=off` disables it) and remembers each model's recurring images across chats in the
  `muscaria.gravity_wells.v1` record (`/wells`, `/wells clear`). `GET /api/habits` says which words of each reply to underline (P13-05); `POST` keeps
  the person's choice, for every chat in that record (`avoid`) or for this piece in the session record (`fine`).
  Morrie (P13-10) asks about a saved fact when a word tied to it with `/cue` is typed. `POST /api/morrie` matches the draft on the server
  with the sprinkler's `cue_in`, calls no model and keeps nothing. The answer sits in the session record (`here`): `keep` moves the fact
  from the list above the chat to a note after each request, `skip` leaves it out of the prompt, and both go with the piece. `muscaria.morrie.v1` remembers that he was sent away. Spore gates irreversible commands (`git push --force`, `DROP TABLE`, `rm -rf`,
  `terraform destroy`, `deploy to prod`) behind `/confirm`. Every app exposes `GET /api/diag` backed by
  `ReceiptLedger` (`silent`, `chronic_degraded`, `chronic_empty`), and `hub.py` exposes `/api/hub/doctor`
  and `/api/hub/diag` alongside the CLI `python -m mycelium.doctor`.
- **Generation receipts ([generation.py](../mycelium/generation.py)):** `call_model` wraps a client's
  `generate_detailed()` and records a `generation` receipt separating the caller's base temperature, the
  clamped value it asked for, and what the client sent, so a band that binds or a channel that is overwritten
  is visible (P10-00). Per-token Ollama logprobs stay in an in-memory trace buffer on the engine; nothing is
  written to Halcyon.
- **Memory Zones & Sūtra Consolidation ([memory_zones.py](../mycelium/memory_zones.py), [store.py](../mycelium/store.py)):**
  Adds a backward-compatible `memory_zones` table to `HalcyonStore` (`PRAGMA secure_delete = ON`) with a
  3-tier lifecycle: working window (6 exchanges) → episodic transcript recall → distilled single-sentence
  **sūtras** (`≤ 200` chars). Sūtras stay strictly scoped to `chat:<session_id>` (or `"muscaria"` / `"spore"`)
  by default, promote to `user:global` only via explicit `/remember --global` or the Core Chat **Card File**
  (every chat in that program's own database, not every program), reject credentials (`has_credential` + `scrub_all`), stay isolated from private `/checkin` sessions,
  consolidate on explicit `/consolidate` (or opt-in `MYCELIUM_AUTO_CONSOLIDATE=1` every 12 turns), and purge
  atomically on chat deletion or session reset. `pinned` marks what the person said; the rest are a model's notes,
  which must quote the person, never change a saved fact, and are labelled apart in the prompt
  ([D-025](DECISIONS.md#d-025-keep-what-the-person-said-apart-from-a-models-notes-2026-12-29-accepted)).

## Spore sandboxed workspace tooling & staged patches (Phase 6)

When `SPORE_WORKSPACE` is configured (disabled by default), Spore enables strictly jailed local kernel
tooling ([sandbox.py](../spore/sandbox.py), [patches.py](../spore/patches.py)) without violating
[INV-001](INVARIANTS.md#inv-001-core-dependency-direction):

- **Read-only workspace jail (`P6-01`):** `/ls`, `/read <path> [start-end]`, `/grep <pattern> [path]`,
  `/git status`, `/git diff [path]`, and `/context clear` resolve every path strictly inside
  `SPORE_WORKSPACE`, blocking `..` traversal, absolute paths, symlinks resolving outside the jail,
  `.git/` internals, `.env*`, private keys, and `.db` files, while redacting credential shapes via
  `mycelium.chat_intake.redact()` and attaching up to three inspected snippets to the next LLM turn.
- **Jailed test runner (`P9-01`):** `/test [args]` (`spore/runner.py`) runs only a typed, allowlisted command:
  `pytest`, `ruff check`, `ruff format --check|--diff`, `mypy`, `node --test`, `cargo test|check|clippy`, or
  `go test|vet`, each with its own flag list. Shells, interpreters, inline-code flags, plugin/config/loader
  flags, and mutating flags are refused by name; every path argument resolves inside the jail. The child runs
  with `shell=False`, an allowlisted environment (no keys, tokens, `OLLAMA_*`, `PYTEST_ADDOPTS`, `GOFLAGS`,
  `NODE_OPTIONS`, or `RUSTFLAGS`), and its own process group, killed on a timeout clamped to 1–150 s
  (`SPORE_TEST_TIMEOUT`, default 120) or when the turn is abandoned. The redacted, ANSI-stripped 2,400-char tail
  enters the context buffer under one `test` label, so a pass replaces the failure it fixed. Bare `/test` runs
  `SPORE_TEST_CMD` or `pytest -q`. `/test` costs no ATP and makes no model call; only the user can start it.
- **Opt-in staged patch sets (`P6-02`, `P9-02`):** `/patch <instruction>` asks the model for a strict JSON
  `PatchSetProposal` (`{"edits": [{path, old_text, new_text}, ...], "rationale"}`; the legacy single-file
  object still parses): at most 12 edits across 6 files and a 12,000-character combined diff. A model may only
  edit files whose code is in the inspected context (`/read`, `/grep` hits, `/git diff`). Edits to one file
  apply in order and must each match exactly once; one jail, binary, credential, or match failure refuses the
  whole set. The combined unified diff is previewed in memory with zero disk writes. `/discard` cancels;
  `/confirm` re-hashes every file before writing any, swaps each file whole (sibling temp file, `fsync`, original
  permission bits, `os.replace`), runs the optional verification command (`SPORE_VERIFY_CMD`, run by the same
  `/test` runner and policy), and restores every file on a failed write, failed verification, or abandoned
  turn. A rollback that cannot finish is reported as `[Patch Set PARTIAL]`, kept in `pending_restore`, and
  retried with `/restore`; nothing new is staged until it succeeds. After a failed verification Spore makes one
  repair pass by default: it asks the model again with the rolled-back diff and the verify output, and stages the
  result for review, never applying it (`SPORE_REPAIR`: `verify` by default, `1` also repairs fixable refusals,
  `0` off). A pass costs 5 ATP and is skipped when it would leave the tank at or below 30
  ([D-018](DECISIONS.md#d-018-repair-a-failed-spore-verification-once-by-default-2026-12-19-accepted)).
  `SPORE_PATCH_MODEL` sends `/patch` proposals and repairs to their own model. An anchor whose only difference is
  blank lines past the end of the file is accepted. A hard kill of the server mid-apply can
  still leave files patched ([D-015](DECISIONS.md#d-015-land-a-patch-set-whole-or-not-at-all-2026-12-09-accepted)).
  `GET /api/state` (`workspace`) surfaces jail, staged-set, last-test, verify-error, and pending-restore state to the
  Spore page.
- **The workshop page (`P13-08`):** every button posts a typed command to `POST /api/chat`. `GET /api/files` and `GET /api/file`
  are for the person's eyes: they use the jail and redaction of `/ls` and `/read` but add nothing to the inspected context.
  Before a question or `/patch` the page sends `/read` for the open file, cut to what one snippet holds (`look` in the workspace
  state). `staged_patch.changes` gives each changed line as it will be written, which the unified diff cannot when a file
  ends without a line break. Apply sends `/confirm` with the `id` of the change on the page, and a different one waiting is
  refused. A held request comes back as `held`; its dialog answers with `/confirm <the request>`, since a bare `/confirm`
  applies a waiting change first, or with `/cancel`.
