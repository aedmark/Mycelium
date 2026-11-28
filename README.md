# 🍄 Mycelium Network

The extracted biological core and its fruiting bodies, grown from the BoneAmanita monolith.

The [3x project manual](docs/manual.html) explains behavior, implementation, and rationale. The
[documentation map](docs/README.md) points to the detailed project records.

## Architecture
- **Mycelium**: The shared biological core library (Prompt Composer, Lexical Firewall with soft-crime salvage, SomaticBudget, StageArbiter, bounded `/checkin`, Physics with homeostasis, ReceiptLedger, Substrate Doctor, Halcyon SQLite Store).
- **Lichen**: The gamified Adventure container (MUD mechanics, Cartographer, verbatim Journal, inline narrator tags, story-aware intake, FastAPI UX).
- **Muscaria**: The elevated Creative container (Unbounded prose, exploratory/directive posture, inline steering micro-tags `[!r]`/`[!k]`/`[!l]`/`[!s]`, multi-modal vision, relaxed friction).
- **Spore**: The strict Technical container (Code generation, code-fence-safe trimming, `POINT_OF_NO_RETURN` `/confirm` gate, rigid syntax validation).

## Usage
With Ollama running locally, pull one or more models—for example `ollama pull gemma4:12b` and/or
`ollama pull mistral-nemo:latest` (plus `ollama pull nomic-embed-text` for optional `ordvec` semantic recall).
Any local Ollama model can power Core Chat or any fruiting body.
Install the Python dependencies with `pip install -r requirements.txt`.

Start the unified Hub with `uvicorn hub:app --host 127.0.0.1 --port 8000` and open
[localhost:8000](http://127.0.0.1:8000). On first run, the Hub checks Ollama, lets you assign installed
models per app (with an optional `think: false` toggle for reasoning models like Gemma 4), and saves your
choices to `~/.config/mycelium/config.json`. From the Hub dashboard you can open **Core Chat** (`/chat/`),
**Lichen** (`/lichen/`), **Muscaria** (`/muscaria/`), or **Spore** (`/spore/`), and switch models live from
each app's sidebar dropdown (or override via `MYCELIUM_MODEL`, `LICHEN_MODEL`, `MUSCARIA_MODEL`, `SPORE_MODEL`).

You can still run any single app standalone—for example:
- Core Chat: `uvicorn mycelium.api:app --host 127.0.0.1 --port 8000`
- Lichen: `uvicorn lichen.api:app --host 127.0.0.1 --port 8000`

In Core Chat, refresh or reconnect to resume the same conversation, including after a server restart.
**New chat** starts a separate conversation. Use **Saved chats** to reopen an earlier chat or delete it.
Use **Check-in** (or `/checkin [2-12]`, `/checkin end`, `/checkin keep`) for a private, bounded check-in
that stays out of SQLite unless you explicitly choose to keep it at the end.

Run `python -m mycelium.doctor` (or open **Diagnostics** in the Hub topbar) to inspect Python/package readiness,
Ollama reachability, model availability, and per-app `ReceiptLedger` scorecards (`/api/diag`).

In Lichen, choose Text Adventure or Free Adventure in the browser. Both use shared Stamina, Cortisol,
and Dopamine pacing automatically. Free Adventure records a deterministic verbatim **Journal** (documents,
key dialogue, clues, pacts) ranked semantically with `ordvec`, alongside hidden inline narrator tags and an
optional **Show tagged spans** audit toggle in the sidebar.
Lichen saves the active adventure locally after each turn that changes it. Reopen the same server
address after a restart to resume your room, inventory, confirmed routes, journal, and recent exchanges.
Use a separate `LICHEN_DB` path ending in `.db` for a separate adventure.

In **Muscaria** and **Spore**, completed turns and vitals persist locally in `muscaria.db` and `spore.db`
and resume automatically on refresh or restart (use **New Session** in the sidebar to reset). Muscaria
supports multi-modal image prompts—click **+ Image** or paste (`Ctrl+V`) up to four PNG, JPEG, WebP, or GIF
images when running a vision-capable model such as `gemma4:12b`.

To bring a Lichen playthrough into Core Chat, use **Download chat snapshot** at the top of the Lichen terminal once a room is mapped.
Open Core Chat on a separate port if Lichen is still running. Choose **Attach Lichen snapshot**,
select the downloaded JSON file, and confirm saving it to the chat. Core Chat labels the room and
capture time. The attachment survives refresh and server restart along with the conversation.
