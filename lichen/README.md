# Lichen

Lichen adapts BoneAmanita's native Adventure mechanics. It owns the map, inventory, commands, and
checkpoint. Mycelium provides language analysis, biology, and model transport.

## Play and resume

Play in plain English. Set the scene in your own words, then try “I pick up the brass key,” “I head north,” or “I check my pockets.” Slash commands are optional shortcuts.
Ask “Where am I?” or “What did I pick up in Workshop?” for answers based on recorded game state.
Moving through an exit describes the destination in the same turn. If narration is interrupted, use `look` to finish charting the room.

The server saves one active adventure in `lichen.db`. Restart Lichen from the same directory to resume,
or set `LICHEN_DB=another-adventure.db` before starting it to use a separate checkpoint. Use one Lichen
process per checkpoint. The browser restores all saved exchanges and the current world.

Use **Download chat snapshot** for a separate read-only attachment to Core Chat.
[Architecture](../docs/ARCHITECTURE.md#native-lichen-adventure) · [Core Chat handoff](../README.md#usage)

**Save adventure** downloads a resumable JSON file with the map, inventory, vitals, and dialogue.
**Open adventure** replaces the active adventure with one of these files. **New adventure** clears
the active Lichen database after confirmation. **Clear conversation** clears the terminal and keeps
its history available for recall, including after restart.

### Structured Adventure preview

Set `LICHEN_STRUCTURED_TURNS=1` when starting Lichen to try the structured turn contract.

```sh
LICHEN_STRUCTURED_TURNS=1 uvicorn lichen.api:app --host 127.0.0.1 --port 8000
```

The preview takes plain-English input and uses structured proposals for rooms, routes, and
handoffs. If a transfer is ambiguous, Lichen saves the offer and lets you answer after checking
inventory or restarting. Try a separate `LICHEN_DB` if you want a fresh playthrough.
The Characters sidebar lists the characters recorded in the current room. Names learned during
play update the existing character when the narrator supplies their known identity.
