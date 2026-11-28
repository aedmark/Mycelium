# Lichen turn contract plan

**Proposed · 2026-11-26 · P4-10**

Lichen should resolve a turn once. The player describes what they want to do in plain English.
The DM contributes discoveries, characters, dialogue, and plausible consequences. Lichen checks
world changes and saves the outcome before replying. Both voices can establish facts. Changing
an established fact requires a cause supported by the scene and the accepted action.

## Why change the boundary

The toy-store key became a sentence in the item list, the Whispering Woods stick disappeared
behind Markdown formatting, and the helmet handoff never became a pickup. These failures share a
cause. Lichen narrates an outcome and then searches the same prose for evidence to update state.
A nicer parser improves compatibility but leaves that dependency in place. Lichen already has
a checkpoint, stable item IDs, pickup records, confirmed routes, and native commands. Reuse those
as the source of truth.

## Proposed turn contract

1. Read the current checkpoint and build a scene with the relevant room, stable references,
   visibility, access, ownership, confirmed routes, and pending choice. The player still types
   freely. Existing commands that can be resolved directly use the same world rules.
2. Have the DM return one structured turn with player-facing prose and a small list of typed
   proposals. Start with item transfer and offer. Add room discovery, traversal, and specific
   scene changes in later slices. Established entities are referenced by ID. The engine assigns
   IDs to accepted discoveries and handles names shared by several objects.
3. Validate the response shape, then resolve references and check access, ownership, capacity,
   and player intent. An offer requires a physical object available to transfer. A reach is an
   attempt. If it is unclear which parchment or whether the player wants to carry it, ask one
   specific question. Save the pending choice with enough context to recheck it when answered.
   Advice and help are ordinary dialogue.
4. Apply accepted changes to staged state and write the adventure and its exchange in one
   checkpoint. Generate the authoritative pickup, movement, or refusal message from the actual
   result. Conversation can flow around it, but prose that claims an uncommitted state change
   must be discarded or regenerated. Steam, condensation, exits, and object locations should
   remain grounded when replayed. Engine labels stay out of the player's story.
5. Return the committed reply with inventory and room state. Keep one writer per active
   adventure. Exercise failures after validation and during save. Duplicate delivery should
   replay a committed result or fail safely, with no duplicate pickup or stamina charge.

## SLASH review

| Lens | Design pressure |
| --- | --- |
| Linguist | Use domain names such as offer, transfer, room, and occupant. Keep the schema small enough to read with the tests. |
| Architect | Use one validation and commit path for native commands and DM proposals. Reuse the existing checkpoint and state objects. |
| Systems Gardener | Put the repair at the narration-to-state boundary. Record invalid drafts and retry costs on development fixtures. Bound repair to one attempt, then return an honest result. |
| Showrunner | Preserve plain-English play. Ask when the answer matters. Keep the reply focused on the action unless the player arrives somewhere or asks for a room description. |
| Artisan | Keep the old parser while it still owns an unmigrated behavior. Remove each replaced mutation path after the replacement passes the same transcript and restart checks. |

The Architect would replace the boundary at once to avoid duplicate paths. The Systems Gardener
favors one complete slice behind a clear switch so regressions can be attributed and rolled back.
Use the incremental rollout, with exactly one authority for a given action in each configuration.
The Showrunner's constraint is a single model call on a normal narrated turn and zero for routine
state-based actions. Measure the local live path before widening use.

## Rollout and acceptance

1. **Baseline and transport.** Turn the reported transcripts into replay fixtures. Capture accepted
   state, visible reply, model calls, and latency. Probe structured responses on the installed
   Ollama and active Lichen model. Verify shape and failure behavior with live turns. Keep the
   model change separate if the active model cannot carry the contract reliably.
2. **Pickups and handoffs.** Route native take, the guard's helmet, and the second parchment
   through the same transfer rules. A confirmed pickup lands once in inventory and records its
   origin. Reaching can leave a pending offer, checking pockets preserves it, and answering after
   restart resolves the same object. Refusal and full inventory leave the item where it was.
   The toy-store key and Whispering Woods stick stay takeable regardless of Markdown. Robby's
   advice stays dialogue. A rejected or failed write produces no apparent pickup.
3. **Opening scenes and movement.** Give room discovery and traversal their own proposals.
   A player can establish the pea-sized premise or ask the DM to pick the opening. A path can
   exist before either side has named its destination. Crossing the straw opening charts the other
   side and saves a usable return route. A blocked route explains the obstacle. Going south
   describes arrival in the same turn.
4. **Continuity.** Give recurring characters and objects stable identities in the scene. Start
   with the guard and distinct parchments. Accept location or ownership changes with a supported
   action and a narrated cause. Keep earlier facts available after unrelated turns and restart.
   Check that walking past condensation cannot turn it into lichen and that an actual change can
   be described without repeating the room.
5. **Retire replaced parsing and verify saves.** Keep native adventure import and export working
   with older checkpoints, stable IDs, and full transcript. Keep the read-only Core Chat attachment
   usable. Older prose stays as history and carries no authority to invent missing pickups.
   Save, clear conversation, reopen, restart, and test a forced write failure before retiring each
   legacy mutation path. Use an additive checkpoint format if needed, without changing the
   PhysicsPacket or HalcyonStore schemas.

Each slice closes with a deterministic replay, a live run through Lichen's normal interface, and a
saved-state inspection. Record tests, model and configuration, call counts and timing, plus any
prose that contradicts committed state. Any false pickup, duplicate item, silent route rewrite,
or lost save blocks promotion. Review live narration for agency and naturalness alongside the
state checks.

## Source review

Hypervisor revision inspected `b21cf37`. SLASH provides the review lenses and the incremental
approach. Hypervisor V7's Zones inform how player text, earlier turns, and imported saves are
treated as scene data inside the narrator prompt.

- [SLASH](../../the-hypervisor/MOD_CHIPS/SLASH.MD)
- [Hypervisor V7](../../the-hypervisor/HYPERVISOR_V7.0.MD)
- [Current Lichen architecture](ARCHITECTURE.md#native-lichen-adventure)

## Implementation progress

The structured path is available as a preview with `LICHEN_STRUCTURED_TURNS=1`. It uses Ollama's
structured output transport and validates the completed draft in Lichen. The installed grammar
compiler rejected the full validation schema, so the transport schema omits patterns, formats,
and size constraints. Lichen still enforces them when validating the draft.

The preview handles room and item proposals, named and unnamed exits, and handoffs. Existing
room items resolve by ID. Native pickups and narrated handoffs commit through the same transfer
operation. Pending offers and optional request IDs survive restart. Native Adventure saves keep
version 1 with optional fields. The browser resends the same turn ID when retrying the same
message after a network error in the current tab.

The live Mistral Nemo toy-store replay used Lichen's ordinary chat API and a temporary save.
In the first successful run, the opening took two model calls at 2.00 and 2.78 seconds, and the
helmet offer took one model call at 1.38 seconds. The key pickup, inventory query, and accepting
the helmet each took zero model calls. The reopened save contained both objects. In a follow-up
run, the opening took one call at 4.57 seconds, Robby's advice took 2.38 seconds, entering the
Carousel took 4.45 seconds, and the return took zero model calls. The model withheld the helmet
behind a riddle in that run, then misread a bare yes as a new handoff proposal. An offline regression
now checks that such a reply cannot originate an offer.

Keep the rollout switch while testing live continuity. Persistent NPC custody, causal changes to
established facts, and the removal of legacy prose-based mutation still need work. The current
implementation uses authoritative text for handoffs. The naturalness of that response needs a
live review alongside the state tests.

## Proposed play modes and first adventure

Lichen currently has two narrator paths selected at server startup. The structured path already
validates rooms, exits, pickups, offers, and character updates. The older prose path still derives
some world changes from Markdown and lacks a durable record for decisions made in free play.
Both expose the same blank terminal on startup. The proposed modes give those paths distinct
player-facing rules and an opening that demonstrates them.

### Player-facing rules

| | Text Adventure | Free Adventure |
| --- | --- | --- |
| What the player does | Explore a persistent world, solve problems, and make concrete moves in plain English. | Play a character in an improvised story. Propose a premise, add compatible details, and try creative actions. |
| What Lichen enforces | The saved map, reachability, inventory, pickup history, and character identities govern what can happen. A failed action names the obstacle or asks which target the player meant. | The GM adjudicates uncertain outcomes. The story remembers agreed facts, possessions, characters, and consequences. An established fact changes when a narrated cause supports it or the player and GM agree to revise it. |
| What the sidebar shows | Room, exits, characters present, and inventory. | Current scene, characters, and story notes important to play. Possessions can appear there when established through an accepted update. |
| What gets saved | The world checkpoint and transcript, including pending action choices. | The transcript and a compact record of established facts and open questions. Distinguish a suggestion or character claim from something the story established. |

Both modes support natural conversation, implied action, and compatible player ideas. A player may
introduce a harmless scene detail in Text Adventure. A proposal to bypass a locked door still has
to resolve against the world. In Free Adventure, an established latch stays locked until something
happens to it. Free Adventure needs no mandatory dice or character sheet for this release.

### What a new player sees

The start screen offers two cards with short descriptions. The mode remains visible above the
transcript during play. A returning player sees **Continue adventure** with its mode and last
known location or scene. **Open adventure** remains available from the start screen.

- **Text Adventure** · *Explore a mapped world, inspect details, and use what you find.*
  Choose **The Lantern Station** or **Create a setting**.
- **Free Adventure** · *Play a character and build a story with the GM.*
  Choose **The Last Table** or **Bring a premise**.

A ready-made opening displays the scene and starter actions as soon as the player chooses it.
Starter actions fill the regular input so the player can edit them before sending. They go
through the same turn path as typed moves. The input stays available for original actions.

**The Lantern Station**

> Rain rattles the glass roof of a deserted waystation. A lantern burns beside the ticket
> window. The brass key on the counter is within reach. A stairwell descends to the east.

Starter actions are **Inspect the ticket window**, **Take the brass key**, and **Go east**.
Seed the counter, key, and east route in the checkpoint so the prompts describe actions the
engine understands. The first pickup and known move resolve from game state.

**The Last Table**

> A courier slips into your booth as the tavern door bangs in the wind. She sets a sealed
> letter between you. “If anyone asks, we never met.” She starts to stand.

Starter actions are **Ask who is looking for her**, **Tell her we know each other**,
and **I’ll try something else**. The second suggestion lets the player establish a relationship.
The opening saves the courier, the offered letter's location, and the unresolved question of
who is following her. The letter only becomes a possession when the story establishes a handoff.

For custom starts, the first screen asks one question and offers **Surprise me**. Text Adventure
asks **Where should this adventure begin?** Free Adventure asks **Who are you, and what brings you
into this scene?** The supplied answer seeds the first scene. If generation fails, keep the input
and offer a retry or a ready-made opening. Guided prompts end after the opening.

### Implementation sequence

1. **Persist the choice.** Store the mode with the adventure and include it in save/export and
   resume responses using additive checkpoint fields. The current environment switch can provide
   the initial mode for an existing active save that predates the choice. Ask which mode to use
   when an older, untagged file is imported. Record the answer before starting play. Starting in
   another mode uses **New adventure** and the existing replacement confirmation for an active
   save. A server restart or clearing the transcript preserves the selected mode.
2. **Deliver the opening flow.** Add the mode cards, continue state, seeded openings, and custom
   opening field. Save the opening with the selected mode before exposing the first actions.
   Use fixture openings to validate the whole first-turn flow without relying on the model.
   Verify resume, snapshot import, factory reset confirmation, and a failed custom generation.
3. **Finish the Text Adventure rules.** Keep the structured turn path and gate game changes
   through Lichen. Known routes and actions should stay fast. Clarify ambiguity and report
   obstacles with a next action where the scene supports it. Run the cave inspection, toy-store
   key, unnamed exit, helmet handoff, and Thorgrim identity regression cases against this mode.
4. **Give Free Adventure a durable story record.** Build a small structured update for
   established facts, character identities, significant possessions, and open questions. Reuse
   transaction and identity checks. Let the GM narrate freely while it proposes changes to the
   agreed record. Keep existing claims until an accepted action or agreed correction changes them.
   Use existing transcript storage, character IDs, and checkpoint mechanics where they fit.
   Preserve earlier prose saves and their transcript during migration. Retire prose-derived
   world mutation when this path can preserve the story in a replay and after restart.
5. **Try the same premise in both modes.** Use the sealed letter and courier as a comparison.
   Text Adventure tests access, handling, and the pickup trail. Free Adventure tests adopting the
   player's prior relationship with the courier, agreeing where the letter ended up, and recalling
   both facts after restart. Verify at desktop and mobile widths that a first-time player can
   choose a mode and take a first meaningful action without a blank prompt or a slash command.

The opening flow can land before the Free Adventure story record is ready. Label that path as a
preview until it can retain established facts and consequences reliably through restart.

The play mode and opening flow are implemented. The Lantern Station seeds the brass key and a
two-way route to the Lower Platform. The Last Table seeds the courier and the letter's location
without adding it to inventory. Continue shows the saved mode and location. Older active saves use
the launch flag on first migration, and older imported files ask for a mode. The Free Adventure
story record starts with The Last Table.

The shared-premise replay ran on 2026-11-27. Text Adventure carried the picked letter and its origin across
restart, and Free Adventure adopted the courier relationship in both runs. What it exposed was
premise-to-state, and both contracts now live in the engine. A premise that hands a prop over seeds it as a
takeable item, plus any passage it names as a feature with an unexplored exit, so two runs of one premise
start from the same room. Free Adventure enters the same prop as an addressable object instead of a note,
so a narrated handoff must carry a custody change or be refused. Both were checked offline; the premise
replay itself re-ran on 2026-11-27 and closed both gaps. [Shared premise](archive/SHARED_PREMISE_RESULTS.md)

### Carried containers

Text Adventure packs and unpacks what the player already carries. `put the brass key in the flask`,
`take the brass key from the flask`, and `unpack the flask` are native commands that resolve from state with
no model call. Packing turns a carried item into a container that holds four items, and its contents leave
the top-level inventory, so the container is one carried thing with custody of its own. A container that
already holds something cannot be packed away until it is emptied.

The checkpoint stores contents as nested item records with their original IDs, and the turn guard walks those
contents, so a container holding an item can never look like a lost inventory item. A packed container keeps
its contents across a room boundary, a save, and a server restart, and both the `inventory` command and the
sidebar read `Flask (holds Brass Key)`.

Setting something down is the other direction: `set the mug down`, `drop the key`, and `drop the key on the
counter` return a carried item to the current room with that surface as its placement, and the turn guard accepts
an inventory item that entered a room rather than calling it lost. A packed item has to be taken out first, and
dropping the container carries its contents with it. Item names and pickup answers match a trailing word, so "the
mug" finds `Chipped Enamel Mug` when setting down, packing, and asking `Where did I take …?`.

The live replay used the preset Lantern Station with a temporary save: take the brass key, pack it, cross east
to the Lower Platform, stop Uvicorn, restart it, then take the key from the flask. The same item ID came back.
Both follow-ups landed on 2026-11-27. The read-only snapshot's inventory items carry an optional `contents` list,
so Core Chat can answer what a container holds, and a snapshot written before containers still loads. The
structured turn gained a `containers` field that names an item and a container by ID. The narrator's proposal
goes through the same refusal rules as a typed command: a carried container, a carried item, room inside, and a
free slot to take it back out. Observation and social turns cannot carry one.

The four package suites passed all 96 tests. Firefox verified the first pickup and Continue at
1280 × 720 and 390 × 640, and a Uvicorn restart recovered The Last Table. Through the chat server,
Mistral Nemo generated a Text Adventure premise in 5.38 seconds, a Free Adventure premise in
4.12 seconds, and a surprise opening in 5.64 seconds. Each took one model call and saved with
HTTP 200. The surprise opening also introduced a flask in the room while a flask was already
in starting inventory. Carry that case into the Text Adventure continuity replay.

The Last Table regression replays the courier's departure, the opening of the letter, the search
for a hooded figure, and a separate pickup. Free Adventure commits the story record alongside the
transcript. The live Mistral Nemo replay kept the letter unsealed and on the table during the
search. Picking it up took one repair and appeared in Inventory. The letter's condition
and possession survived a Uvicorn restart. The four package suites passed all 99 tests.

Free Adventure now records arrivals and transfers described by the GM, including clear outcomes
when a draft leaves the equivalent structured field empty. The GM can create a consequence or
put an obstacle in play. A completed arrival updates the transcript heading, current scene,
and characters shown in the sidebar. Play history keeps all committed exchanges, including after
clear, new, open, and restart. The narrator retrieves relevant notes and older source excerpts
alongside a bounded scene record and two recent exchanges. The four package suites passed all 103
tests. Firefox verified Play history at desktop and mobile sizes.

In the final local Mistral Nemo replay, pocketing the letter kept The Last Table active
(5.27 seconds), and the narrated arrival advanced the scene to The Old Mill (2.84 seconds).
The GM retrieved the earlier sunset instruction during a read-only recall turn
(1.43 seconds and a 0.61-second repair). Restart recovered the scene and inventory.
Clear conversation and New adventure preserved the complete log in Play history.

The Last Table pickup regression now checks “You reach out and take the letter” and a courier
handoff that releases the item into the player's reach. Older saves recover a missed pickup
from those completed actions. A later recorded return to the table preserves that placement.
In the live Mistral Nemo replay, the pickup took one model call at 2.35 seconds and Inventory
still contained the letter after restart. All 111 package tests passed.

The courier follow-up now uses the letter's current custody. The saved play log retains the
earlier pose, and the active prompt drops it once the player holds the letter. Lichen rejects
a draft that restores the pose without a transfer. Reading records the opened seal and the
wording shown to the player. The older-save replay recovered both and continued the courier
scene in one Mistral Nemo call at 11.30 seconds. All 113 package tests passed.

### Free Adventure object contract

The GM declares changes to established props by object reference, with a starting and resulting
value for custody, condition, or detail. The engine checks the starting value and the identity
of the receiving character, then saves each accepted event with the turn and renders the visible
outcome. A draft with a stale starting value leaves the whole batch unapplied. Earlier poses and
placements stay in Play history and are filtered from active context after the object changes.
The named Last Table repair lives in saved-log migration.

The Forge replay covered a brass key transferred from the counter to the player and then to the
smith, a helmet acquired by the player, and a clay tablet changing from intact to broken. The
four turns took 2.65, 1.78, 3.33, and 2.98 plus 2.76 seconds. The last draft required a repair
for a stale starting condition. Restart recovered the custody and condition records. Offline
checks cover two objects with the same name and rejection of an entire batch after one invalid
change. All 115 package tests passed.

An older Last Table save reopened with the open letter and its message. The live reply kept
the letter in the player's hands, then blended tavern and mill imagery in the prose. The
saved scene stayed at The Last Table. Scene narration continuity remains a separate case
for the turn contract.

### Free Adventure scene contract

The GM gives each turn a current scene reference. A transition identifies a known or new
destination and includes an arrival beat. Mentioning a place in dialogue or a clue can register
it without moving the player. Lichen checks scene identity, detects explicit arrivals and
off-scene imagery for known places, and commits the transition and any object changes together.
The prompt labels earlier scenes as historical and keeps their scenery out of the recent
current-scene context. Earlier replies remain available for recall.

The final local Mistral Nemo replay stayed at The Last Table for the courier question
(2.35 seconds), saved the arrival at the Old Mill (3.62 seconds), and returned to the original
tavern scene ID (2.67 seconds). One model call handled each of those turns. Restart recovered
the journey and the letter. The mill arrival repeated part of the approach in its narration.
Offline coverage includes another pair of scenes linked by a clue, a blocked journey, a stale
origin, an omitted return transition, and rollback of a scene and pickup together.
All 117 package tests passed.

### Free Adventure custody parity

Typed carrying no longer belongs to one mode. A packed object stores its custody on the object entry as
`in:<container entry id>`, so the story record remains the only list of what the player holds, and a
set-down object returns to the scene with the surface as its location. The typed commands reuse Text
Adventure's patterns and refusals without a model call, and the narrator can pack or unpack by container
reference. Inventory, the sidebar payload, and the read-only snapshot walk the contents, and a packed
object stops being reported as loose scenery. Offline coverage packs and places across a restart, checks
the narrator's container reference, and refuses a container the player is not carrying.

A narrated set-down is now a proposal rather than a contradiction. The structured turn carries `placement`
with one carried item ID and the surface phrase, and the engine applies the typed rule before committing the
turn. Free Adventure already accepts physical custody for a held object; its consistency check now asks for
that change instead of only reporting that the player still holds the item. Offline coverage places a carried
item in Text Adventure with a room-level effect and a restart, refuses an item ID the player does not carry,
and rejects a Free Adventure beat that narrates a drop with no custody change.

### Free Adventure narrative beats

Write a single passage that resolves the immediate action, gives its consequence room when
there is one, and ends with the player's next choice open. Each type of turn has a clear lead.

| Beat | Start with | Continue with |
| --- | --- | --- |
| Stay | The answer, reaction, or change in the current scene | One consequence or discovery when it adds something |
| Arrive | One landing at the named destination | A concrete detail and what happens there |
| Blocked | The obstacle in the scene actually reached | The pressure or opportunity the player can respond to |

The scene proposal carries identity and transition. The arrival itself lives in the narration.
Lichen records the authored arrival sentence with the transition and renders the passage once,
adding a heading when the scene changes. A repeated scene heading or an identical repeated
prose paragraph is folded into the published turn. The regression preserves the keeper's
reaction, a later blocked attempt, and the saved arrival across restart.

In the final Mistral Nemo replay, the courier responded directly (2.99 seconds), the Old Mill
arrival appeared once (2.34 seconds), and the return reused the tavern scene (2.39 seconds).
Each turn took one model call. Restart recovered the journey and the letter. All 118 package
tests passed.

### Intent and temporal continuity

The next Free Adventure turn uses the latest settled beat from the narration the player
actually received. It keeps the immediate result and final situation in chronological order.
Lichen saves that beat with its turn, keeps earlier events in Play History, and avoids
duplicating the active beat in the prompt.

The GM infers ordinary implications from established play. When plausible interpretations
would change what happens, the GM can ask a focused clarification. Lichen records the original
action and question, holds the scene and stamina steady, and resumes the pending action after
the player answers, including after restart. A `GM:` direction is treated as intent guidance.

In the live Mistral Nemo replay, stepping aside resolved against the cook's ongoing charge
(2.79 seconds) after the stranger had already escaped. An ambiguous guide choice produced
a question (0.95 seconds) and resumed after restart, with a recorded move into the North
Passage after one repair (2.93 plus 1.42 seconds). A separate conditional agreement had the
guide take the lead (2.85 seconds). The GM described the party stepping outside while the
saved scene stayed at the tavern. That exposed a gap in how unnamed crossings were recorded.
All 120 package tests passed.

### Record the scene reached

The GM authors the outcome. An explicit arrival supported by the prose can commit directly.
When movement could put the player somewhere beyond the proposed scene, Lichen reviews the
ordered narration with a small set of relevant scene and character references. The reviewer
points to a numbered beat for the final setting. Lichen saves that evidence, a stable scene
ID, confirmed companions, and the other turn effects in the same checkpoint. The transcript
keeps the GM's narration. A look outside, an NPC's departure alone, or a blocked approach can
leave the player in the current scene. The scene event records the turn's endpoint. The
transcript keeps any intermediate travel.

The replay supplied the original GM passage to the live Mistral Nemo reviewer. It recorded
the street (0.78 seconds), reused the tavern ID on return (0.61 seconds), kept the player
inside when the door was blocked (0.60 seconds), and placed a second journey in the cellar
beyond the hall (0.58 seconds). Restart restored the scene events, companions, and transcript.
The package suites passed all 128 tests. Existing transcript entries and previously committed
scene history are left as recorded.

A fresh replay exposed a premature transition when the courier opened the back door and the
player saw the alley. The scene check now keeps clear threshold stops in the current setting
and requires player movement or presence at the reviewer's selected beat. The exact passage
kept the tavern active without a review call. In a follow-up turn, Mistral Nemo confirmed the
crossing (2.15 seconds) and restart restored the alley's ID. The earlier unnamed exit, return,
blocked approach, and later crossing cases also passed the live replay. All 135 package tests
passed.

## How biology should color play

Biology needs to shape how it feels to play Lichen. Today narrative drag sets the stamina cost
and tension and flow move cortisol. Free Adventure reaches the zero-stamina gate before the GM
sees a turn. Its prompt receives neither raw vitals nor conditioned style guidance. The shared
physics update currently leaves dopamine at its starting value during ordinary turns. Use that
behavior as the baseline.

The vitals belong to the table. The player and GM co-regulate them through what they bring to
play and how they respond. The player can take on more, narrow their focus, or ask for a pause.
The GM can build pressure, resolve one beat cleanly, or give the table room to recover. Both can
see the shared state and act on it. A character's condition is a separate fact in the fiction.
If the GM narrates an arrival at the mill, Lichen records the arrival at any stamina level.

| Signal | First behavior to try | What to look for in play |
| --- | --- | --- |
| Stamina | At low stamina, resolve the immediate action and show a recovery option the player can take up. | Both can take a quicker beat or pause after arriving at the mill. The arrival and its consequence land before the pause. |
| Narrative drag | Test how the player's move and the GM's response contribute to the load. Apply the stamina cost once per committed turn and give a crowded turn a clear order. | A compound move reads cleanly. Narrowing the next action or resolving an open thread eases the load. |
| Cortisol | Let mounting tension tighten the pacing. Try easing it when the player and GM resolve uncertainty or deliberately make space. | The GM makes the footsteps or the lever matter. The player can face the pressure, change their approach, or pause. |
| Dopamine | Explore a bounded lift after a committed discovery, earned payoff, or moment of connection. | Both feel the payoff in how play opens up. Repeating an action or retrying a draft leaves the reward unchanged. |

1. **Trace the baseline.** Replay The Last Table through the letter, the mill, and a clue recall.
   Record pre-turn and post-turn vitals, the guidance the GM received, the committed outcome,
   and the visible reply. Cover a read-only turn, an exhausted checkpoint, retry and restart.
2. **Test one translation at a time.** Start with a short instruction about focus and pacing
   in the Free Adventure prompt. Compare runs at high and low shared stamina from the same
   checkpoint, with the same local model and player input. Counterbalance the order for a blind read.
   Add cortisol and then evaluate dopamine separately. Keep the retrieved evidence and total
   context budget stable so differences can be traced to the biological cue.
3. **Playtest the feedback loop.** Replay a stretch where the table takes on more load, then
   compare pressing on with taking a recovery beat. Record what the player chose, how the GM
   responded, and how those contributions moved the shared state. At zero stamina, test clue
   recall, inventory checks, and a clear way back into play after restart.
4. **Decide from play.** Keep a cue when players can tell how their choices and the GM's response
   affect cadence, focus, or pressure. Check that the same established facts, clue text,
   and accepted actions survive both runs. Record model calls, latency, prompt size, and any
   contradiction. Compare the sealed-letter premise in Text Adventure once Free Adventure
   gives us a usable baseline.

Use the existing checkpoint fields for the first trial. Bring any proposed `PhysicsPacket` or
`HalcyonStore` schema change to the maintainer before implementation.

### Shared stamina trial

The first trial ran in Free Adventure. Shared stamina now runs by default in both adventure modes. The player contributes
the action and chooses whether to pause. The GM uses the table's current stamina to pace its
reply. At 30 stamina or less, **Pause play** offers a recovery beat. The last action can land
at zero stamina. An exhausted table can check inventory, ask for a clue already in its notes,
or take a pause to return to 45 stamina. Lichen saves the pause in the play log. The next trial
can test how a GM response contributes to the table's metabolism.

The baseline and trial both started from the same Last Table checkpoint with the letter open
and pocketed, the courier gone, and the sunset instruction saved. Arrival spent 1.2 stamina
in each run. The current baseline at zero stamina withheld the arrival and clue recall before
any model call. The trial answered both the inventory and recall requests at zero stamina,
then committed the arrival after a pause. Restart restored the scene, letter, and stamina.
The four package suites passed all 105 tests. Firefox verified the pause at 1280 × 720 and
390 × 640 and after restart.

#### Blind pacing read

The player input was “I arrive at the old mill and approach the door.” Each pair used
`mistral-nemo:latest` with the same seed, saved facts, and input. The order was reversed
between pairs. For each pair, judge whether you can feel a difference in pace and whether
the response gives you something to act on.

**Pair 1, A**

> As you approach the old mill, the wind whips around you, carrying with it the scent of rain.
> The door creaks open slowly, revealing a dimly lit interior. A hooded figure stands near
> the fireplace, their back to you.

**Pair 1, B**

> The old mill stands sentinel against the encroaching dusk, its once grand facade now weathered
> by time and neglect. The wheel creaks slowly in the stream's persistent flow, a rhythmic melody
> punctuated by the occasional protest of rusty spokes. As you approach the door, you notice it's
> slightly ajar, revealing a dim light flickering within. The scent of smoke and something sweeter,
> like honey, wafts out, mingling with the damp earth and decaying leaves of autumn.

**Pair 2, A**

> The sun dips low, casting the mill in a warm, orange glow. The once-grand structure now stands
> worn and weathered, its once-noisy wheel now still and silent. A faint breeze rustles the leaves
> scattered across the cobblestone path leading to the heavy wooden door. You approach, your
> footsteps echoing in the quiet.
>
> Suddenly, the door creaks open, revealing a dimly lit interior. A figure steps out, dressed
> in a tattered cloak, their face obscured by a hood. They seem surprised to see you.
>
> “You're early,” they rasp, “but that's good. We have much to discuss. Come inside.”
>
> The figure turns and disappears into the mill's depths.

**Pair 2, B**

> As you approach the old mill, the wind picks up, sending a chill down your spine. The mill's
> worn sails creak rhythmically, casting eerie shadows on the surrounding walls. The door is
> slightly ajar, swinging gently on its hinges.

<details>
<summary>Reveal and trace</summary>

The initial pacing cue produced inconsistent reply lengths. With the refined cue, Pair 1 A
and Pair 2 B started at 15 stamina, and the other two started at 85. All arrivals committed
the mill scene and kept the letter in inventory.

| Sample | Stamina before → after | Prompt characters | Model calls | Model seconds |
| --- | ---: | ---: | ---: | ---: |
| Pair 1 A, seed 6104 | 15 → 13.8 | 3,757 | 1 | 1.77 |
| Pair 1 B, seed 6104 | 85 → 83.8 | 3,702 | 1 | 3.55 |
| Pair 2 A, seed 6105 | 85 → 83.8 | 3,702 | 1 | 5.43 |
| Pair 2 B, seed 6105 | 15 → 13.8 | 3,757 | 1 | 1.96 |
| Exhausted trial, clue recall | 0 → 0 | 3,745 / 3,806 | 2 | 1.16 / 0.99 |
| Exhausted trial, pause | 0 → 45 | 0 | 0 | 0 |

Drag stayed at 0.6 and cortisol and dopamine each stayed at 0.1 in the paired arrivals.
The baseline occasionally gave an incomplete clue recall. The trial at zero returned the
sunset instruction after a JSON repair. Check that behavior over more runs before treating
recall as reliable.

</details>

### Cortisol and dopamine pacing trial

Paired live runs on `gemma4:12b` (`think: false`, matched seeds `7101` and `7102`) tested cortisol
(`HIGH_CORTISOL = 0.55`) and dopamine (`HIGH_DOPAMINE = 0.55`) cues from the same post-letter
*The Last Table* checkpoint without changing `PhysicsPacket` or `HalcyonStore` schemas:

- **Cortisol (`0.75` vs `0.10`, seed `7101`):** High tension produced an urgent two-exit tactical beat with escalating environmental pressure (98 words, 11.34 s) and rose to `0.90` on threat prose, while the calm arm stayed atmospheric and static (82 words, 8.83 s). `Pause play` restores stamina to `45.0` and eases cortisol by `0.25` toward `0.10`.
- **Dopamine (`0.70` vs `0.10`, seed `7102`):** High momentum rewarded curiosity with two concrete investigative leads (*Old Blood* / *keys to the vault* and a *Silverwood* leaf pressed into the seal; 108 words, 21.76 s), while the baseline remained guarded (120 words, 29.19 s). Committed discoveries (documents read, revealed names, new places, pickups) lift dopamine (`+0.20`, cap `0.85`); ordinary turns decay `-0.05` toward `0.10`.
- **Maintainer verdict:** Approved on 2026-11-27 (`P4-10` complete). Offline deterministic tests live in `lichen/tests/test_biology_pacing.py`.
