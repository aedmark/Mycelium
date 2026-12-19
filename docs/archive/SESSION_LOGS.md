# Archived Mycelium session logs

### Session 1 (2026-10-01)

Gordon and the agent extracted four packages from BoneAmanita, wired their Uvicorn entry points to local
Ollama with retry firewalls, and adopted the Hypervisor Agent Template. The local package suites reported
12/12 core tests and 3/3 tests in each fruiting body.

### Session 2 (2026-11-26)

Captured the BoneAmanita transition. Recorded predecessor evidence and proposed successor boundaries.
Documentation-only handoff.

### Session 3 (2026-11-26)

Implemented P4-03 on the existing core chat path. Offline API tests cover startup, recall, bounded history,
session isolation, reset on app restart, credential rejection, and structured failures.
The four offline package suites passed (29 tests). A live two-turn smoke test with `mistral-nemo:latest`
recalled `Fern` on the second turn. The first reply added a mycelial aside to the requested brief acknowledgement.

The retention decision was then revised to save completed exchanges and vitals through refresh, disconnect,
and server restart, with explicit controls to start, reopen, and delete conversations.
The revised offline suites passed (31 tests). An actual Uvicorn restart preserved the transcript and vitals,
and the follow-up with local Ollama returned `Fern` from the recovered context.

### Session 4 (2026-11-26)

Adopted the 3x manual and selected Vedas evidence practices. Reviewed Hypervisor v7.0 against the running
architecture and fixed the approved stamina threshold gap. The [foundation review](FOUNDATION_REVIEW.md)
records the exact inputs and remaining transfer work. Live conversation quality remains to be measured in P4-04.

### Session 5 (2026-11-26)

Completed P4-06. All three fruiting bodies send measured drag, and Lichen and Muscaria recompose with updated
vitals after a rejection. Muscaria validates its first draft and uses one call if it passes. New offline
regressions reproduced the drag and draft-handling defects before the fix. The full offline run reported
48 passed.

### Session 6 (2026-11-26)

Ran three matched conversations with `mistral-nemo:latest` and fresh local state. The Mycelium baseline was
`49ec743` with the foundation changes in the working tree. The BoneAmanita baseline was `c906852` with its
current Conversation changes. Each engine used its native generation settings. BoneAmanita used its hash
embedding backend for this same-session probe, and its critic used the same installed model as the primary
reply path. The comparison tests ordinary turns. Associative recall and cross-session memory were outside
the probe. The maintainer preferred BoneAmanita in all three blind pairs and flagged its repetitive address
in Open studio. [Results](CONVERSATION_RESULTS.md) records the grades, unblinded mapping, request counts,
and what changed at each traced stage.

### Session 7 (2026-11-26)

Ran the current Core Chat prompt and a candidate single-pass prompt through the three earlier scenarios and
a new scenario about a borrowed bike lock. Both used the same model, temperature 0.7, fresh state per
conversation, and matched seeds 4040 and 4041. The human panel displays seed 4040, the first declared seed.
The second seed measures variation. Timing, draft trace, prompt text, and mapping are held for the reveal.
The candidate was injected only into the isolated trial engine.

In Desk plant, the maintainer preferred B on the first two turns and flagged B's contradictory recall
answer on the third. The sent prompt contained the plant type and name. No overall pair preference was
recorded.

In Weekend plan, the maintainer preferred A and flagged B's fabricated history. B's first prompt had no
prior exchanges, and its reply claimed to remember an earlier mention of Oakridge. It also suggested a
three-hour train journey without support in the conversation.

In Open studio, the maintainer preferred A and flagged B's invented term “yourcelium” in a message
drafted in the person's voice. The sent prompt did not contain that term. This is a grounding and
task-adherence failure.

In Bike lock, the maintainer preferred B, flagged A's invented context about Nora, and objected to
repeating greetings. B's second reply omitted the requested name despite Nora being present in context.
The [results](SINGLE_PASS_RESULTS.md) preserve the prompt text, mapping, judgments, and measurements.

Ran Gemma 4 12B on both prompts with the same inputs, seeds, and temperature. Reasoning mode was disabled
for the Gemma run. All 52 replies arrived in one call each. The blind model panel uses the candidate
prompt for both models and the first declared seed. The [results](MODEL_TRIAL_RESULTS.md) record
the unblinded mapping and measured summaries.

For the blind model read, the maintainer welcomes follow-up questions that show genuine curiosity or
help the person move forward. Judge each question in context and respect explicit output requests.

In the model panel's Desk plant pair, the maintainer leaned toward A because it felt like a continuous
conversation. Its opening felt slightly overfamiliar and helpful by default, while remaining welcome.

In Weekend plan, the maintainer preferred B and found the repeated departure-time question unnecessary
but minor.

In Open studio, the maintainer strongly preferred A. In Bike lock, the maintainer picked B.

### Session 8 (2026-11-26)

Completed P4-08 after maintainer approval. The default Core Chat transport sends `gemma4:12b` and
`think: false` alongside the tested prompt. The new payload regression failed against the old
default and passed after the change. The offline run reported 49 passed. A live Core Chat run
recalled “You named it Juniper, and it's a fern.”

### Session 9 (2026-11-26)

Completed P4-05. A confirmed pickup moves an identified item into Lichen inventory and records the source
room. The user downloads a versioned snapshot and attaches it to a Core Chat conversation. The two-server
check used deterministic Lichen room drafts, restarted Core Chat, and recovered the saved Workshop pickup
with Hall still recorded as the capture room. The four offline suites reported 52 passed.

Fixed the terminal layout after the maintainer reported clipped output and a missing download control.
Headless Firefox verified scrollable output and visible input and download controls at 1280×720 and 390×640.

The maintainer then reported that Lichen was forgetting earlier turns. The original run yielded no
recoverable transcript. An offline probe reproduced prose replies and command outcomes dropping out
of the next prompt. Lichen now supplies six recent complete exchanges and the last confirmed pickup.
The live smoke exposed an unbracketed room title, so Lichen also accepts that format with structured
room sections. Both regressions failed before the fixes and passed after them. The offline run reported 54 passes.

### Session 10 (2026-11-26)

Completed P4-09 using BoneAmanita's confirmed traversal, access, scene projection, and checkpoint
patterns. The maintainer selected native Lichen saves first. An actual Lichen server restart recovered
the room, pickup origin, dialogue, and return route from a temporary checkpoint. Offline tests also
verified distinct IDs for same-name objects and rollback on an injected checkpoint write failure.
In a separate live Mistral run, Lichen reopened Workshop from disk and recalled the clue “blue heron.”

A follow-up audit found the six-exchange narrator window also limited browser recovery. Lichen now
saves the full text of completed exchanges and restores the history available in older checkpoints.
The look command charts an unexplored destination after restart. A locked placement overrides a
generic item listing across command handling, scene projection, and snapshot export. All 60 tests passed.
Remaining Adventure comparisons include BoneAmanita's unresolved-action retries and carried container
contents. Long-range recall of narrative clues beyond the six-exchange window remains open.

### Session 11 (2026-11-26)

Turned the recurring pickup and narration mismatches into P4-10 using SLASH as a review lens. The
structured preview sends proposals through the native checkpoint and pickup rules. It differentiates
observation, social narration, and transfer. It can preserve a pending handoff or a character's
identity across restart and rejects turns that lose or duplicate recorded entities. Compounds in
free-form narration can still miss part of a player's request.

Live Mistral Nemo runs exercised the toy-store key, helmet offer, Carousel route, tavern identity and
dialogue, and cave carving inspection. Firefox checks covered desktop and mobile transcript layout.
The maintainer approved designing Text Adventure and Free Adventure as distinct play styles with guided
openings. Mode persistence, the onboarding UI, and the durable Free Adventure story record remain
pending. The next session should begin from the proposed implementation sequence in the turn plan.

### Session 12 (2026-11-27)

Completed milestone 1 of the proposed BoneAmanita pulls.

- Spore and Muscaria render prompt lines and replies with `textContent`, so an HTML example in a
  message reaches the terminal verbatim. The innerHTML interpolation that built live markup is gone.
- Plain `pytest` now discovers only the four package suites through `pytest.ini`. The root smoke
  scripts stay manual, and the Lichen smoke run uses a temporary checkpoint instead of `lichen.db`.
- Lichen file import keeps the story version the file declared. The typed model no longer fills a
  default version before checkpoint migration, so a versionless save recovers the same arrival and
  pickup from a file as from its own checkpoint.
- The Free Adventure snapshot exports objects at the current scene and the scene where the last
  transfer into the player's possession happened. Core Chat answers the pickup from that origin and
  withholds an item the record never shows.

### Session 13 (2026-11-27)

Completed milestone 2 of the proposed BoneAmanita pulls.

- `mycelium/turn_guard.py` leases the engine to one worker at a time. A second request is refused with
  409, a turn that outlives its lease returns 504, and the abandoned worker sees the flag before its
  commit and restores the world it found.
- Lichen, Spore, and Muscaria chat endpoints are now synchronous handlers, so FastAPI runs generation in
  its threadpool instead of blocking the event loop. A state read during a held generation returns the
  committed turn.
- Each engine restores its starting vitals and world when generation raises or is abandoned. Spore and
  Muscaria also treat a model crash like an offline model instead of returning a server error.
- New HTTP tests hold a generation open, read `/api/state`, force overlap, timeout, late success, and
  late crash, then verify the next reply and saved world. A lost Lichen response retried with the same
  turn ID returns the original reply with one action, one stamina charge, and one receipt.
- The four offline package suites reported 144 passed.

### Session 14 (2026-11-27)

Completed milestone 3 of the proposed BoneAmanita pulls.

- Spore and Muscaria refuse a turn at zero ATP before the semantic vector is applied. The refusal makes
  no model call, charges no stamina, and leaves the chemistry untouched. It names `/rest` as the way out.
- `/rest` or `/recharge` is refused while the app holds more than 30 ATP. Below that it restores 45 ATP,
  the same breather Lichen uses, and changes no other vital, so recovery is read separately from chemistry.
- Below 30 ATP each app appends a brevity instruction to its prompt. Spore keeps code and commands exact
  and drops alternatives; Muscaria offers one short image. A low tank shortens the answer instead of
  ending the session, which follows the parent's brief low-energy reply and Lichen's two-sentence beat.
- ATP now pays for a delivered reply. A model outage or a firewall stop refunds the turn's cost, while
  Muscaria keeps the cortisol its retries produced. A delivered reply costs its drag price, 1.2 at the
  default drag.
- New offline tests drive each app through 84 mocked turns to zero, check that a refused command makes no
  model call, rest, and complete a useful turn in the same session. The same drive runs over the HTTP
  chat route, so the browser receives the refusal, the recovered vitals, and the later reply. They also
  check the cost of an outage, a firewall stop, and a delivered reply, and that a technical answer stays
  usable at low ATP. The four offline package suites reported 152 passed.
- [OBSERVED] Live `mistral-nemo:latest` turns at 28 ATP carried the brevity instruction and used one
  call each. Spore answered with a fenced `def reverse_string(s): return s[::-1]`; Muscaria answered a
  lighthouse prompt in one sentence. Both spent 1.2 ATP, so a technical answer stays usable at low ATP.
- The parent's live low-energy reply was not compared here: its checkout sits outside this repository.
  The comparison in the record is the parent's brief reply and Lichen's tested low-stamina beat.

### Session 15 (2026-11-27)

Completed milestone 4 of the proposed BoneAmanita pulls.

- An ordinary fact now belongs to the chat that recorded it (D-008). Core Chat reads up to three older turns
  out of that chat's own stored transcript by word overlap, names each turn's position, and says a later
  turn outweighs an earlier one, so a renamed plant stays resolvable beside its old name.
- Nothing is indexed or embedded and no second copy is written, so deleting a chat removes the only copy.
  Recall stays inside one chat, ignores filler words, excerpts each field to 300 characters, and is skipped
  when the six-exchange window already carries the answer or a snapshot answers a pickup directly.
- New offline tests cover an old fact, a later correction, a deferred question, the same name in another
  chat, an attached snapshot, restart, and deletion. They also check the three-turn bound, the excerpt
  limit, and a stopword-only question recalling nothing. The four offline suites reported 160 passed.
- [OBSERVED] A matched live pair on `gemma4:12b` shared one twelve-turn history and three probes. With the
  window alone the model denied ever hearing the fern's name; with recall it answered "You originally
  called the fern Juniper, but your niece renamed it Basil." The deferred-question probe did not separate
  the arms, because turn 8 inside the window already referred to the March trip. Neither arm invented the
  pot. Recall added about 900 characters to a 2,500-character prompt and one call per probe.
- [OBSERVED] A deterministic paraphrase probe used twelve turns outside the window and fourteen questions.
  Inflected word forms sharing a four-letter stem raised finding the right older turn from 9/14 to 11/14
  and first place from 6/14 to 8/14, with no previously found turn lost. The three misses share no word with
  the turn that holds the answer, which is the case for an embedding later.
  [Paraphrase probe](RECALL_RESULTS.md#paraphrase-probe)
- [OBSERVED] A local `nomic-embed-text` trial ranked the right turn first in 33 of 34 paraphrases, including
  both pure synonyms the stem scorer misses, at 7 ms per question. It was not adopted: on a thirty-turn
  calibration battery an absent-topic question scored 0.684 while a genuine paraphrase scored 0.508, so a
  similarity floor either keeps 2/34 paraphrases or admits most absent topics. Ranking is useful; confidence
  is not, and vectors would need a second copy beside the transcript.
  [Embedding trial](RECALL_RESULTS.md#embedding-trial)
- [OBSERVED] Rewriting the question into the transcript's words, with a single `NONE` refusal sentinel, found
  both word-stem misses and added no false evidence (34/34 paraphrases, 12/30 absent topics unchanged) at
  0.57 s per question. Without the sentinel the refusal prose itself matched turns and absent-topic evidence
  rose to 30/30, so any wiring must keep the sentinel contract.
  [Rewrite trial](RECALL_RESULTS.md#query-rewriting-trial)
- The maintainer has not read the pair yet; the recorded judgment is this session's reading.
  [Recall trial](RECALL_RESULTS.md)

### Session 16 (2026-11-27)

Wired the rewrite gate behind an opt-in flag.

- `mycelium/recall.py` gained `rewrite_prompt`, `parse_rewrite`, and a `rewrite` callback on
  `recalled_turns`. The callback can only widen the words the search accepts, and a refusal in any form, a
  raised error, or an empty reply leaves the word-stem read exactly as it was.
- `MYCELIUM_RECALL_REWRITE=1`, or `MyceliumEngine(..., recall_rewrite=True)`, sends the older turns and
  the question at temperature 0 and requires the `NONE` sentinel. It runs only when turns exist outside the
  window and the word read finds nothing, and it is off by default because it costs one model call.
- Fifteen offline tests cover a synonym the words alone miss, the sentinel, refusal prose, a failing
  rewrite that falls back, the flag both off and on, that a rewrite cannot summon a turn, that a word-read
  hit skips the call, that it receives only the turns outside the window, and the bounded prompt. The four
  offline package suites reported 180 passed.
- [OBSERVED] A live `gemma4:12b` turn through the HTTP chat path showed the gate working: the rewrite saw
  only the turn outside the window, answered "The sill faces east.", the evidence block appeared, and the
  reply said the window faces east. A question already answered inside the window returned `NONE` and was
  answered from the window with no evidence block, so the gate declines rather than guesses.
- [OBSERVED] End to end on a saved thirty-turn chat, the gate cost 0.40 s when the rewrite restated a
  question the word read already answered, and 0.03 s when it recovered a synonym that the shorter answer
  then made cheaper. A sixty-turn chat paid 0.47 s for a `NONE`, because the rewrite prompt shows only the
  newest forty older turns and the fact sat at turn 2. [Cost of the gate](RECALL_RESULTS.md#cost-of-the-gate)
- The gate now asks only after the word read comes back empty. Skipping the redundant call keeps 33 of the
  34 paraphrases the miss-only arm of the earlier trial kept, rather than 34, and spends nothing on the
  questions the word read already answers.

### Session 17 (2026-11-27)

Spread the rewrite gate's bound over the whole older history.

- Session 16's stale finding — a sixty-turn chat paying for a `NONE` because the rewrite prompt took the
  newest forty older turns — is fixed by sampling forty turns evenly across the whole history, keeping both
  ends. `REWRITE_TURNS_LIMIT` still bounds the prompt at forty turns; only which turns fill it changed, so
  the measured cost per call does not move.
- Recall's own read was never truncated, so this closes the one place a long chat could hide its oldest
  fact. Verified deterministically: on the measured chat's fifty-four older turns, turns 1, 2 and 54 all
  appear while the prompt stays at forty lines.
- Re-ran the sixty-exchange measurement: gate off 0.79 s, gate on 0.76 s, paired −0.04 s. The rewrite
  answered "The sill above the sink faces east." on 8 of 8 turns and evidence appeared every time, where
  the tail-only prompt had returned `NONE` for 0.47 s. The answer call fell from 0.79 s to 0.38 s because
  the gate-off arm wrote a denial, so this is not a general speedup — a short answer still pays the 0.37 s
  rewrite. [After the spread](RECALL_RESULTS.md#the-sixty-turn-chat-after-the-spread)
- [OBSERVED] The tax case, a landlord's phone number no turn holds: gate off 0.49 s, gate on 1.03 s, +0.50 s
  paired and slower in 8 of 8. The rewrite answered `NONE` every time at 0.22–0.25 s, and both arms denied
  the fact; the answer call was 0.30 s slower on a 116-versus-74-character reply, so about 0.23 s of the
  delta is the call itself. [The tax](RECALL_RESULTS.md#the-tax-a-question-with-no-answer-in-the-transcript)
- The offline suite reported 180 passed, with the bounded-prompt test now asserting that both ends survive
  the bound.

### Session 18 (2026-11-27)

Started milestone 5 with the Spore half, and confirmed the gate is free on a short chat.

- [OBSERVED] A three-exchange chat has nothing outside the six-exchange window, so the rewrite gate was never
  asked: zero rewrite prompts across eighteen timed turns, 0.54 s against 0.62 s end to end, paired +0.04 s
  and slower in 6 of 8 — noise, since both arms send the identical prompt.
  [Short chat](../archive/RECALL_RESULTS.md#a-chat-with-nothing-older)
- [OBSERVED] `SporeEngine` validated the whole reply against its style crimes, so a fenced sample containing
  `delve` or `symphony` was rejected as prose. `ResponseValidator` now masks complete fenced blocks and inline
  code before matching, and an unterminated fence stays prose so it cannot hide a banned phrase.
- The Spore fixtures send a fenced sample with banned identifiers and keep its indentation, and check that a
  banned phrase in the prose around the code still costs a draft. The four offline suites reported 184 passed.
- The Text Adventure half of milestone 5 (carried containers) still waits on the shared-premise replay, which
  the turn plan records as open.

### Session 19 (2026-11-27)

Verified the fenced sample in the terminal, and ran the shared-premise replay.

- [OBSERVED] Spore's real HTTP path with a fixed model reply showed the fenced sample in the terminal at
  1280 × 720 and 390 × 640: both fences, the `def delve(here_is_the_code):` line, its four-space
  `return 'symphony'`, and the prose around it arrived intact, with ATP at 98.8 after one charged turn and no
  firewall rejection. The manual check in `docs/TESTING.md` now sends the same shape.
- [OBSERVED] The sealed-letter premise was replayed in both modes on `mistral-nemo:latest`. Text Adventure
  carried the picked letter, its origin, and the room across restart, but two runs of the same premise seeded
  different rooms — one with the letter and four exits, one with neither — and a named uncharted door could not
  be crossed. Free Adventure adopted the courier relationship in both runs, then narrated the letter into the
  player's hands without recording custody, because a premise-introduced letter is stored as a fact rather than
  an addressable object.
- The replay is therefore not closed, and carried containers stay blocked. The gaps are premise-to-state
  contracts: guaranteed opening objects and exits in Text Adventure, and addressable custody for an
  introduced object in Free Adventure. [Shared premise](SHARED_PREMISE_RESULTS.md)
- The four offline suites reported 184 passed; no engine code changed in this session.

### Session 20 (2026-11-27)

Closed the two premise-to-state contracts the shared-premise replay exposed.

- A premise that hands something over now seeds it. `lichen/premise.py` reads the placement verbs
  ("sets a sealed letter between us") and the passages the premise names ("the back door"), then adds
  any missing prop as a takeable item and any missing passage as a feature with an unexplored exit.
  The Text Adventure opening shows the seeded room, so the visible reply matches what the engine accepts.
- A prop behind a lock or lid stays scenery: it becomes a point of interest and a blocked name instead of
  inventory. Scenery, body parts, and props the premise only mentions stay the opening draft's business.
- In Free Adventure the same prop becomes an addressable object at the opening scene, promoted from the note
  the draft had stored, so the GM keeps one entity and gains an `oN` reference and a custody field. A narrated
  pickup then has to carry an `object_changes` custody change or the draft is refused and corrected. The bare
  word "letter" now resolves to a seeded "Sealed letter" when no other object shares it.
- Following a named door is treated like crossing an unnamed opening, so "Follow her through the back door"
  reaches the structured crossing instead of failing after a long draft.
- [OBSERVED] Four new fixtures cover the seeded letter and door, the locked prop, and the Free Adventure
  handoff with its restart. The four offline suites reported 188 passed.
- [OBSERVED] The replay re-ran on the same model: both Text runs held the letter and a door route, following
  the back door crossed in 4.87 s with the OUT route confirmed, and Free Adventure's second run had a narrated
  pickup refused, corrected, and saved as `between us` → `player` across restart.
  [Shared premise](SHARED_PREMISE_RESULTS.md)

### Session 21 (2026-11-27)

Completed milestone 5 with the Text Adventure half, and tightened the premise seed against a wider set of openings.

- A carried item becomes a container when something is packed into it. `put <item> in <container>`,
  `take <item> from <container>`, and `unpack <container>` are native commands, so the whole flow costs no model
  call. A container holds four items; packed items leave the top-level inventory, so carrying a packed container
  spends no slots. `inventory` shows "Flask (holds Brass Key)", and `take the brass key` while it is packed names
  the container instead of claiming the item is missing.
- Item records now nest, and the checkpoint guard walks contents, so a container keeping an item no longer looks
  like a lost inventory item. Loading a save restores nested item IDs.
- [OBSERVED] Live through Uvicorn with a temporary save: preset Lantern Station, take the brass key, pack it in
  the flask, cross east to the Lower Platform, stop the server, and restart it. The room and the Flask came back,
  and `Take the brass key from the flask` returned the same item ID (`29321922-…`) to the inventory. Every turn
  was a native command.
- [OBSERVED] The premise extraction now drops path prepositions ("through the bars", "across the desk"), trims a
  placement at a second preposition ("on the table between us" → "on the table"), ignores quoted speech, and skips
  negated passages ("nobody has come through the north door"). A twelve-opening corpus and a parameterized fixture
  cover the results.
- [OBSERVED] The same day's follow-up put container contents in the read-only snapshot and a `containers`
  proposal in the structured turn; see Session 22.
- The four offline suites reported 197 passed.

### Session 22 (2026-11-27)

Added packed contents to the read-only Core Chat snapshot and let the structured narrator propose packing.

- `SnapshotItem` gained an optional `contents` tuple of nested items, and Lichen's inventory view, export
  endpoint, and transferred items all carry it. The snapshot version stays 1, so a file written before
  containers loads with empty contents. Because the projection forbids unknown fields, a reader older than this
  change refuses a file that carries contents; old files still open in the new reader.
- The structured turn gained `containers`: up to four entries with an action, item_id, and container_id. The
  engine resolves both IDs against what the player carries, applies the same refusal rules as the typed commands
  (a carried container, a carried item, room inside, a free slot to take it back out), and writes the packing
  line after the narration. Observation and social turns cannot carry a packing proposal.
- [OBSERVED] Live on `mistral-nemo:latest` through Uvicorn: take the brass key, then say "I hide the brass key
  inside the flask." The narrator proposed the pack in one call at 5.02 s, and the reply read the narration
  followed by "You pack Brass Key in Flask." The exported snapshot held Flask with a nested Brass Key, and the
  inventory read "Flask (holds Brass Key)".
- The four offline suites reported 201 passed.
