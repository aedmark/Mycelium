# Shared premise: the sealed letter in both modes

2026-11-27, local Lichen through its HTTP API with `mistral-nemo:latest`, a fresh temporary save for every run,
and one premise sent to both play modes:

> Rain hammers the tavern glass. A courier slips into my booth, sets a sealed letter between us and says,
> "If anyone asks, we never met." She starts to stand, glancing at the back door.

[Turn contract plan](../LICHEN_TURN_PLAN.md#proposed-play-modes-and-first-adventure)

## Text Adventure

Two runs, same premise, both from an empty save.

| Run | Opening room | `Take the letter.` | Movement | Restart |
| --- | --- | --- | --- | --- |
| 1 | Raven's Roost Tavern, letter seeded | `[System] You picked up Sealed Letter.` 0.01 s | `Follow her through the back door.` → narrator could not resolve, 9.09 s | inventory, pickup origin, and room kept |
| 2 | Laughing Griffin, no items, no exits | `[System] There is no such item in this room.` 0.01 s | `Go east.` → `[System] There is no exit to the EAST.` 0.00 s | empty state kept |

- [OBSERVED] The opening draft decides what the room holds. Run 1 registered the letter and four exits; run 2
  registered neither, so the same premise could not be replayed.
- [OBSERVED] The pickup path itself is sound. The native take resolved in 0.01 s with no model call, landed in
  inventory with its origin recorded (`Sealed Letter <- Raven's Roost Tavern`), and survived restart intact.
- [OBSERVED] Asking for the pack at 1.34 s listed the compass, the flask, and the letter the courier left, so
  the window and the inventory agree.
- [JUDGMENT] Text Adventure cannot close the replay until the premise reliably seeds the objects and exits it
  names. Movement through a named but uncharted door also failed in run 1, after a 9.09 s structured attempt.

## Free Adventure

Two runs, same premise. The first asked where the letter ended up; the second took it directly.

- [OBSERVED] Both runs adopted the prior relationship the player proposed: "I'm sorry, I didn't recognize you at
  first. It's been a while, hasn't it?" and, in the other run, "Alright, but this is a one-time thing."
- [OBSERVED] Both runs narrated the letter into the player's hands — "You reach out and grasp the letter,
  pulling it towards you" and "You slip the letter into your coat pocket" — yet `possessions` stayed empty and
  the saved entries remained a character and a fact.
- [OBSERVED] The object contract only accepts `object_changes` naming an object reference, and a letter the
  premise introduces is stored as a fact rather than an object, so the narration had nothing to reference.
- [OBSERVED] Restart kept the transcript, the character, and the fact. It cannot keep custody that was never
  recorded.
- [JUDGMENT] Free Adventure cannot close the replay until an object the premise introduces becomes
  addressable, and a narrated handoff either carries a declared change or is refused.

## What the replay settles

Adopting a shared premise works on both sides: the relationship holds in Free Adventure, and the pickup, its
origin, and the pack query hold in Text Adventure. What fails is premise-to-state: the opening draft's objects
and exits are not guaranteed in Text Adventure, and an introduced object has no addressable custody in Free
Adventure. Both are contract gaps rather than regressions, and the containers work stays blocked behind them.

## After the replay

Both gaps were closed in the engine on 2026-11-27, after these runs.

- Text Adventure seeds the props and passages a premise names. A placement verb registers the prop as a
  takeable item, and a named door, gate, or stair becomes a feature with an unexplored exit. The opening
  reply is regenerated from the seeded room, so two runs of one premise start from the same state.
- Free Adventure promotes a premise prop from a note to an addressable object at the opening scene, with a
  custody field. A narrated pickup then has to declare that custody change or the draft is refused and
  corrected, and the bare word the prose uses resolves to the seeded name.
- Following someone through a named door now reaches the structured crossing instead of a long unstructured
  attempt.
- The extraction is narrow on purpose: a prop counts only when a placement verb puts it in the scene, and a
  prop behind a lock stays scenery. A premise that only mentions an object in passing is still the opening
  draft's business.
- [OBSERVED] Both contracts were checked offline first, then re-run live below.

## Replay after the fix

2026-11-27, same premise, same local model, four fresh temporary saves through Lichen's HTTP API.

| Run | Opening room and seeded state | Turns | Restart |
| --- | --- | --- | --- |
| Text 1 | Tavern; `Sealed Letter`; feature `Back door`; exits NORTH and OUT | take 0.01 s → `Sealed Letter` in inventory; pack query 0.00 s; `Follow her through the back door.` 4.87 s → Alley, `IN to Tavern` | inventory, room, and the confirmed OUT route kept |
| Text 2 | Tavern; `Sealed Letter`, `Empty Glass`, `Cloak`; exits SOUTH, EAST, NORTH, OUT, WEST | take 0.01 s; `Go east.` 4.91 s → Corridor, `WEST to Tavern` | inventory and room kept |
| Free 1 | Laughing Griffin Tavern; note `Sealed letter between us.`; courier present | `Take the letter.` 3.13 s → object custody `between us` → `player`, one draft | object at `player`, custody event kept, note promoted and no longer duplicated |
| Free 2 | Grizzled Griffin Tavern; same note, plus tavern features | `Where did the letter end up?` 1.12 s → "remains on the table between you, untouched"; `Take the letter.` 4.64 s, first draft refused | custody event and possession kept |

- [OBSERVED] Both Text Adventure runs starting from one premise now hold the letter and a door route. Run 1's
  draft registered the letter and the NORTH exit itself but not the passage, so the seed added the
  `Back door` feature and the OUT exit; run 2's draft registered all three and the seed changed nothing.
- [OBSERVED] Following her through the back door crossed in 4.87 s with the OUT route confirmed, where the
  earlier run failed after 9.09 s. The native take and the pack query stayed at zero model calls.
- [OBSERVED] In Free Adventure the premise note became an addressable object before the first turn, and the
  second run's first draft narrated the pickup without a custody change. Lichen refused it, and the corrected
  draft committed `between us` → `player`. "You now have Sealed letter." was rendered by the engine, not the model.
- [OBSERVED] The recall-shaped question in Free 2 was answered from the object record ("remains on the table
  between you, untouched"), so the seeded custody did not change what the story had established.
- [JUDGMENT] The shared-premise replay is closed for both modes: the premise's prop and passage are in the saved
  world, a narrated handoff carries custody or is refused, and both survive restart. Carried containers can start.
  The replay still sends one premise twice per mode, so room names and extra props vary with the draft. Those are
  invented scenery, not the seeded state.
