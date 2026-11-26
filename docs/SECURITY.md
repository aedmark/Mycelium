# Local trust boundaries

Core Chat runs on a loopback address in the documented setup. It uses opaque chat IDs to retrieve, continue, or delete conversations. Anyone with an ID and access to the running API can use it. Browser storage holds those IDs. Treat them as private and keep the development server on loopback. [Setup](../README.md) · [Chat API](../mycelium/api.py)

The Core Chat database stores completed messages and vitals as local SQLite data. It is excluded from Git. Core Chat screens common credential formats before passing input to Ollama. Detection is heuristic. The Core Chat transcript renderer uses text nodes for model and user content. [Architecture](ARCHITECTURE.md) · [Intake](../mycelium/chat_intake.py) · [Browser UI](../mycelium/static/index.html)

The fruiting bodies have their own entry points and turn handling. The Core Chat intake and recovery checks cover the Core Chat path. [Verification](TESTING.md)
