# Lichen

Lichen adapts BoneAmanita's native Adventure mechanics. It owns the map, inventory, commands, and
checkpoint. Mycelium provides language analysis, biology, and model transport.

## Run Lichen

From the repository root with the project environment active, run:

```sh
uvicorn lichen.api:app --host 127.0.0.1 --port 42069
```

Open [Lichen](http://127.0.0.1:42069) and choose a play mode. Shared biology is active in both modes.

## Play and resume

Choose **Text Adventure** to explore a mapped world or **Free Adventure (Preview)** to improvise
a story with the GM. Start at The Lantern Station or The Last Table, write a premise, or choose
**Surprise me**. Click what is in the picture, a button under it, a place on the map or a thing in your pockets, or
type in plain English. A click sends the same words you could have typed. The picture shows only what the story has recorded. Slash commands are optional shortcuts. Move what you find with `take`, `put … in …`,
`take … from …`, and `set … down on …`; the last one returns an item to the room with that placement.
Ask “Where am I?” or “What did I pick up in Workshop?” for answers based on recorded game state.
Moving through an exit describes the destination in the same turn. If narration is interrupted, use `look` to finish charting the room.

The server saves one active adventure in `lichen.db`. Restart Lichen from the same directory to resume,
or set `LICHEN_DB=another-adventure.db` before starting it to use a separate checkpoint. Use one Lichen
process per checkpoint. Opening Lichen brings back the mode, visible exchanges, and current world.

**Send to Core Chat** attaches a read-only copy of the scene to the chat open there. Run by itself, Lichen saves it as a file instead.
[Architecture](../docs/ARCHITECTURE.md#native-lichen-adventure) · [Core Chat handoff](../README.md#usage)

**Save adventure to a file** downloads a resumable JSON file with the mode, map, inventory, vitals, and dialogue.
**Open adventure file** loads one of these files and asks for a mode for older files that predate the
choice. **New adventure** and **Open adventure file** archive the outgoing play log and checkpoint.
**Play history** shows the entire active log and earlier adventures. **View > Clear the page** hides
earlier turns while keeping them in Play history and available for GM recall.

### Turn rules

Text Adventure uses structured proposals for rooms, routes,
handoffs, packing, and placements. If a transfer is ambiguous, Lichen saves the offer and lets you answer
after checking inventory or restarting. A narrated set-down names the carried item and its surface, and
Lichen moves it into the room with the typed rule. Try a separate `LICHEN_DB` if you want a fresh playthrough.
**This place**, beside the Journal, lists the characters recorded in the current room. Names learned during
play update the existing character when the narrator supplies their known identity. The Pockets
window names what each carried container holds, so a packed key stays visible without a command.

Free Adventure saves the scene, characters, clues, and significant inventory with the transcript.
The narrator records local participants, including unnamed speakers. Lichen also checks clear
approaches and departures in the narration for missed roster changes. Older saves replay the
recorded turns in the current scene when opened or resumed.

A draft whose record has a slip in it is put right where the story itself settles it: naming the room you are already in as
the destination, misquoting an old value, or leaving out something you plainly picked up. A draft that contradicts the
saved world goes back to the narrator, and only when every draft does so do you see that the turn could not continue.

After each new narrated Free Adventure turn, a separate local model call reads the accepted
prose for arrivals, departures, revealed names, and objects consumed or destroyed. Lichen saves
the supporting passage and turn with the entity. The reader selects numbered passages from the
accepted narration. If the reading fails twice, the adventure keeps the validated turn and offers
`/review` alongside the input. A revealed name follows the existing character;
a used-up object remains in history and leaves inventory and the scene. In an older save, type
`/review` immediately after the last narrated turn to apply the same reading to it.
Its carrying rules match Text Adventure: `put … in …`, `take … from …`, `unpack …`, and
`set … down on …` apply to the objects the story records, so a packed flask lists what it holds in
**Pockets** and can be set down in the scene again.
The GM resolves travel and other attempts. A narrated arrival changes the active scene, and a
completed pickup appears in **Inventory**. The narrator uses a bounded view of the scene, two
recent exchanges, and relevant notes and earlier exchanges retrieved from the saved adventure.
The GM declares custody, condition, and clue changes for established objects by reference.
Lichen checks the starting value and saves accepted changes with their turn. Item locations and
inventory come from that record, and a handoff to a character follows that character's scene.
Scenes have saved identities. The GM declares an arrival when play moves, and Lichen commits it
with the other outcomes. Places mentioned in clues can be recorded independently of travel.
When movement in the prose leaves the final scene unclear, Lichen reviews that passage with a
short list of relevant places and characters. An unnamed destination can get its own saved
identity, and returning can reuse an existing scene. Earlier settings remain available for recall
through Play history.

Free Adventure replies start at the action's result and stop where the player can respond.
On arrival, the GM lands the player once and continues with what happens there. A blocked
journey opens on the obstacle. Lichen adds a scene heading when the place changes.
On first startup with an older active save,
`LICHEN_STRUCTURED_TURNS=1` selects Text Adventure and the default selects Free Adventure.

### Shared stamina

At 30 stamina or less, the GM gets a prompt for a shorter beat, and **Pause play** appears
alongside the input. Sending it restores shared stamina to 45 and saves the pause with the
play log. The current scene stays active while the table pauses. At zero stamina, inventory
checks remain available in both modes. In Free Adventure, requests such as “Remind me what the letter said” remain available.
