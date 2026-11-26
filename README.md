# 🍄 Mycelium Network

The extracted biological core and its fruiting bodies, grown from the BoneAmanita monolith.

## Architecture
- **Mycelium**: The shared biological core library (Prompt Composer, Lexical Firewall, Physics, Halcyon SQLite Store).
- **Lichen**: The gamified Adventure container (MUD mechanics, Cartographer, FastAPI UX).
- **Muscaria**: The elevated Creative container (Unbounded prose, relaxed friction).
- **Spore**: The strict Technical container (Code generation, rigid syntax validation).

## Usage
Start Core Chat with `uvicorn mycelium.api:app --host 127.0.0.1 --port 8000` and open
[localhost:8000](http://127.0.0.1:8000). Refresh or reconnect to resume the same conversation, including after
a server restart. **New chat** starts a separate conversation. Use **Saved chats** to reopen an earlier chat
or delete it.

To start a fruiting body, run its API. For Lichen, use
`uvicorn lichen.api:app --host 127.0.0.1 --port 8000`
