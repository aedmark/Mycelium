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
5. `OllamaInterface` queries the local model selected by the engine. Core Chat uses `gemma4:12b` with reasoning mode disabled. The fruiting bodies use `mistral-nemo:latest`.
6. The Firewall checks configured phrases. Core Chat, Lichen, and Muscaria update vitals after a rejected draft and recompose before the next attempt. Spore uses a fixed prompt during the turn because its retry policy leaves vitals steady.
7. The valid response and biological vitals are sent to the frontend.

Each fruiting body sends the current spatial drag and energy values to the composer. The turn applies
metabolism once and allows up to three generation calls, stopping as soon as a draft passes validation
or the model returns no response. Lichen applies an accepted room description after validation.

Stamina pays for a delivered reply. Below 30 ATP Spore and Muscaria append a brevity instruction, so a
low tank shortens the answer instead of ending the session. At zero ATP they refuse the turn before the
vector is applied, which costs nothing and reaches no model. `/rest` restores 45 ATP below that threshold
and leaves dopamine and cortisol alone; a model outage or a firewall stop refunds the turn's ATP.

## Proposed successor boundaries

See [successor decisions](DECISIONS.md) for the session, turn, and context boundaries. Each fruiting body defines
a turn loop. Lichen adds map and inventory context and owns the world it presents.

## Core chat sessions

Core Chat saves each conversation's completed exchanges and vitals in the local `mycelium-chat.db` SQLite
file. The browser keeps the active chat ID in tab storage and the saved chat IDs in local storage for that
browser profile and address. The tab can retrieve a committed reply after a refresh, disconnect, or server
restart. **New chat** starts a separate conversation. **Delete** removes the selected conversation from the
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
[Recall](../mycelium/recall.py) · [Recall trial](archive/RECALL_RESULTS.md)

## Lichen snapshot handoff

Lichen lists takeable objects separately from points of interest. A successful `/take` moves the
same item ID from its room to inventory and records the source room. The last successful pickup
stays available when the player moves to another room.

`GET /api/context-snapshot` exports the mapped room ID and label, known exits, visible items,
inventory, the last confirmed pickup, and capture time. The user downloads the file and explicitly
attaches it to a selected chat. Core Chat validates the versioned projection and stores it alongside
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

World questions about the room, inventory, pickup origin, and visible exits can be answered directly.
Lichen keeps its native checkpoint independently of the selected Core Chat attachment.
[BoneAmanita native Adventure design](https://github.com/aedmark/BoneAmanita/blob/c9068525243b27accbf575685aea628be1ac0d35/docs/FRACTALOS_INTEGRATION.md#native-adventure-state-p13-19-d-059)
