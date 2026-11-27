# Handoff

_Last updated: 2026-11-27. The depletion milestone from the BoneAmanita pull list is complete._

## Current state

Core Chat uses Gemma 4 12B with reasoning disabled and resumes saved conversations locally. Lichen can
attach a read-only world snapshot to a Core Chat conversation and also saves its own resumable adventure.

Lichen's Text Adventure uses structured turns with Mistral Nemo. It validates room
discovery, routes, identity, and handoffs. It saves the full transcript and checks state before committing
a turn. The UI renders rich narration and lists characters and inventory. New adventures save the
selected play mode and opening. Free Adventure saves story notes, character presence, and significant
possessions through the turn checkpoint. The Last Table recovers the courier's departure and the
letter's opening from matching action and outcome pairs in older saves. Play history includes the
full active log and archived adventures. The GM receives relevant older notes and turns within a
fixed context budget.
The launch flag supplies the mode for an older active checkpoint during its first upgrade.

All three fruiting bodies run generation off the event loop. A shared turn guard leases the world to one
turn at a time: overlapping requests are refused, a turn that outlives its lease cannot commit, and a
late success or crash restores the world it found. Lichen answers a repeated turn ID with the committed
reply without charging stamina or replaying the action.

Spore and Muscaria now spend ATP for a delivered reply. Below 30 ATP they append a brevity instruction,
at zero ATP they refuse new work before charging or calling the model, and `/rest` restores 45 ATP
without touching dopamine or cortisol. A model outage or a firewall stop refunds the turn's ATP.

GitHub's default branch is `master`. Gordon confirmed the intentional removal of
`lichen/The Compass Engine.pdf` during the session wrap-up.

## What works

- [OBSERVED] The four package suites passed 92 tests. They cover the structured turn contract,
  reconciliation of bold mentions, and close-up inspection that saves discoveries without repeating
  the room. [Turn tests](../lichen/tests/test_turn.py) · [Core Chat tests](../mycelium/tests/test_chat_api.py)
- [OBSERVED] In the two-server snapshot check, Lichen exported Hall as the current room. Core Chat restarted
  and answered that the Brass Key was picked up in Workshop.
- [OBSERVED] A Lichen HTTP restart recovered Hall, recent dialogue, the Workshop pickup, and the south
  return route. The Power Pack was still in Workshop.
- [OBSERVED] A live run through the default Core Chat API delivered three HTTP 200 replies and recalled Juniper and fern after a subject change.
- [OBSERVED] The 3x manual validates its structure and local evidence and has zero strict review findings. [Documentation map](README.md#3x-manual)
- [CONTRACT] The core dependency, database, schema, and chat retention constraints have stable references. [Invariant index](INVARIANTS.md)
- [OBSERVED] Both systems delivered replies on all ten matched turns in P4-04. The maintainer preferred BoneAmanita in all three blind pairs and flagged its repeated greeting. [Results and trace](archive/CONVERSATION_RESULTS.md)
- [OBSERVED] Both Mycelium prompts delivered all 26 turns per arm in P4-07 with one model request per turn. The candidate earned three complete pair preferences and remains experimental due to greetings and recall misses. [Prompt trial results](archive/SINGLE_PASS_RESULTS.md)
- [OBSERVED] The maintainer preferred Gemma 4 12B in all four blind model pairs. With the current prompt, Gemma echoed internal vitals on 26/26 turns. With the candidate, it echoed them on 0/26. [Model trial results](archive/MODEL_TRIAL_RESULTS.md)

## Next steps

1. Start milestone 4 of the [proposed BoneAmanita pulls](../ROADMAP.md#proposed-boneamanita-pulls):
   agree on who owns a memory, then retrieve evidence from an existing saved conversation.
2. Read the new low-ATP behavior beside the parent's brief low-energy reply in the sibling
   BoneAmanita checkout.
3. Resume P4-10 at the Text Adventure rule and live replay work in the
   [play modes and onboarding plan](LICHEN_TURN_PLAN.md#proposed-play-modes-and-first-adventure).
4. Keep Free Adventure in preview until a shared premise can survive restart in both modes.

## Session logs

[Earlier sessions](archive/SESSION_LOGS.md)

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
in Open studio. [Results](archive/CONVERSATION_RESULTS.md) records the grades, unblinded mapping, request
counts, and what changed at each traced stage.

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
The [results](archive/SINGLE_PASS_RESULTS.md) preserve the prompt text, mapping, judgments, and measurements.

Ran Gemma 4 12B on both prompts with the same inputs, seeds, and temperature. Reasoning mode was disabled
for the Gemma run. All 52 replies arrived in one call each. The blind model panel uses the candidate
prompt for both models and the first declared seed. The [results](archive/MODEL_TRIAL_RESULTS.md) record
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
