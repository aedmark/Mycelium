# Premise coverage and a second premise in both modes

2026-11-27, local Lichen with `mistral-nemo:latest`, a fresh temporary save for each run.

[Turn contract plan](../LICHEN_TURN_PLAN.md#proposed-play-modes-and-first-adventure)

## What the seed reads

`lichen/premise.py` seeds a prop when a placement verb puts it in the scene ("sets a sealed letter") or when an
indefinite or possessed object rests there ("a key card lies on the desk"). Twenty player-written openings were
read against that rule: sixteen of the twenty-four props a player would expect were seeded (67%), no scenery
became a takeable item, and one seeded name ran longer than the phrase a player would type ("Sealed envelope
marked urgent").

| Opening | Expected props | Seeded |
| --- | --- | --- |
| A market at dawn, a fishmonger hands me a wrapped parcel | 1 | 1 |
| A guard slides a bowl of water, leaves a rusted key on the floor | 2 | 2 |
| My brother sets a rifle on the table between us | 1 | 1 |
| Someone has left a lantern on the pier | 1 | 1 |
| A sealed letter sits on the table in front of me | 1 | 1 |
| My case of tools is under the bunk | 1 | 1 |
| A stranger offers me a drink and a room key | 2 | 2 |
| My mentor hands me a sealed envelope marked urgent | 1 | 1 |
| A sailor hands me a manifest | 1 | 1 |
| The conductor sets my suitcase beside me | 1 | 1 |
| A key card lies on the desk | 1 | 1 |
| Someone has put a crowbar on the workbench | 1 | 1 |
| The keeper hands me a brass telescope and a logbook | 2 | 2 |
| A rooftop: I grip the ledge and pull myself up | 0 | 0 |
| I stand in a rain-soaked street with a folded map | 1 | 0 |
| A cat knocks over a milk bottle | 1 | 0 |
| A candle burns on the altar | 1 | 0 |
| The tavern sits at the crossroads | 0 | 0 |
| I carry a long knife and a coil of rope | 2 | 0 |

Four classes stay out on purpose:

- **Possession.** "I carry a long knife" puts the prop on the player. Seeding it into the room would place it
  somewhere the premise never says, and starting inventory is a separate decision.
- **Action verbs.** "A cat knocks over a milk bottle" moves something without placing it.
- **Fire and light.** "A candle burns on the altar" is scenery as often as it is a loose object.
- **Prepositional state.** "with a folded map" has no verb for the seed to read.

`[CONTRACT]` The corpus is frozen in `test_premise_corpus_seeds_the_named_props`, so a grammar change shows up as
a diff rather than a silent shift. Widening any of the four classes needs its own evidence.

## The ferry: a second premise

The sealed-letter premise had already been replayed in both modes. This premise is new to both:

> The ferry is late. A dockhand sets a chipped enamel mug on the crate beside me, then glances at a side gate.
> A coiled rope lies by the bollard. "Keep the mug," he says. "The tide turns at dawn."

The mug is seeded by a placement verb and the rope by a resting verb, so the run tests the newer half of the rule.

### Text Adventure

| Turn | Reply | Time |
| --- | --- | --- |
| Opening | Port Peril Docks, `Chipped Enamel Mug` and `Coiled Rope`, exits EAST and OUT | — |
| `Take the mug.` | `[System] You picked up Chipped Enamel Mug.` | 0.01 s |
| `Take the rope.` | `[System] You picked up Coiled Rope.` | 0.00 s |
| `Set the mug down on the crate.` | `[System] You aren't carrying the mug.` (first attempt) | 0.00 s |
| `Set the mug down on the crate.` | `[System] You set Chipped Enamel Mug down on the crate.` | 0.01 s |
| `Take the mug.` | `[System] You picked up Chipped Enamel Mug.` | 0.00 s |
| `Where did I take the mug?` | `There is no confirmed pickup recorded for that item.` (first attempt) | 0.00 s |

- [OBSERVED] Both seeded props entered the opening room and could be taken. The room survived two server
  restarts with the mug carried, then held the mug again once it was set down: placement is a saved room item,
  not a discarded one.
- [OBSERVED] The first live run exposed two name-resolution gaps. `Set … down` and `Where did I take …?` both
  matched carried names exactly, so "the mug" missed "Chipped Enamel Mug" while `take` already matched trailing
  words. Both now use the same trailing-word rule as `take`, covered by
  `test_a_short_name_answers_where_a_long_named_item_was_taken`.

### Free Adventure

| Turn | Reply | Time |
| --- | --- | --- |
| Opening | Dockside; the narration places the mug on the crate beside the dockhand | 7.43 s |
| `Take the mug.` | Custody granted, "You now have Chipped enamel mug." | 3.98 s |
| `Take the rope.` | The dockhand refuses ("That's not yours to take"); inventory unchanged | 2.54 s |
| `Where did I get the mug?` | "You picked up the chipped enamel mug from the crate beside you." | 2.45 s |
| Restart, `Where did I get the mug?` | Same answer | 1.41 s |
| `What am I carrying?` | "You're carrying Chipped enamel mug." | 0.00 s |

- [OBSERVED] The premise reached the Free Adventure opening as prose, and the narrator granted the pickup it had
  itself narrated. The refused rope changed nothing, which is the custody rule working in the mode that has no
  typed `take`.
- [OBSERVED] Free Adventure has no containers and no typed placement. Setting a mug down there is narration, and
  the narrator's own object contract records it.

Two premises have now been played in both modes, which is the evidence the preview gate asked for. The gate still
stands until a premise the narrator has not already described behaves the same way.
