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
