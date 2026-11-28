# 🍄 Mycelium Network

The extracted biological core and its fruiting bodies, grown from the BoneAmanita monolith.

The [3x project manual](docs/manual.html) explains behavior, implementation, and rationale. The
[documentation map](docs/README.md) points to the detailed project records.

## Architecture
- **Mycelium**: The shared biological core library (Prompt Composer, Lexical Firewall, Physics, Halcyon SQLite Store).
- **Lichen**: The gamified Adventure container (MUD mechanics, Cartographer, FastAPI UX).
- **Muscaria**: The elevated Creative container (Unbounded prose, relaxed friction).
- **Spore**: The strict Technical container (Code generation, rigid syntax validation).

## Usage
With Ollama running locally, download the Core Chat model using `ollama pull gemma4:12b`.
Install the Python dependencies with `pip install -r requirements.txt`.

Start Core Chat with `uvicorn mycelium.api:app --host 127.0.0.1 --port 8000` and open
[localhost:8000](http://127.0.0.1:8000). Refresh or reconnect to resume the same conversation, including after
a server restart. **New chat** starts a separate conversation. Use **Saved chats** to reopen an earlier chat
or delete it.

The fruiting bodies use `mistral-nemo:latest`. Make it available with `ollama pull mistral-nemo:latest`
and run the intended API. For Lichen, use
`uvicorn lichen.api:app --host 127.0.0.1 --port 8000`

Choose Text Adventure or Free Adventure in the browser. Both use shared stamina pacing automatically.
Lichen saves the active adventure locally after each turn that changes it. Reopen the same server
address after a restart to resume your room, inventory, confirmed routes, and recent exchanges.
Use a separate `LICHEN_DB` path ending in `.db` for a separate adventure.

To bring a Lichen playthrough into Core Chat, use **Download chat snapshot** at the top of the Lichen terminal once a room is mapped.
Open Core Chat on a separate port if Lichen is still running. Choose **Attach Lichen snapshot**,
select the downloaded JSON file, and confirm saving it to the chat. Core Chat labels the room and
capture time. The attachment survives refresh and server restart along with the conversation.
