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
