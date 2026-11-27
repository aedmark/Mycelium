# Changelog

## Unreleased

- Core Chat saves conversations locally and resumes them after refresh, connection loss, or server restart.
- **New chat** preserves earlier conversations in **Saved chats**. **Delete** removes the selected chat.
- Core Chat rejects messages with detected credentials before sending them to Ollama and displays turn failures in the chat UI.
- Core Chat and Muscaria now apply the configured stamina thresholds when composing claims about fatigue or alertness.
- Lichen, Muscaria, and Spore now send the actual turn drag to Ollama. Lichen and Muscaria include updated vitals in retries. Muscaria uses the first draft when it passes validation.
- Core Chat defaults to Gemma 4 12B with reasoning mode disabled and the conversation prompt preferred in the blind trial.
- Lichen can pick up room items and download a read-only snapshot. Attach it in Core Chat to preserve the room, inventory, and last confirmed pickup across restarts.
- Lichen terminal output scrolls within the terminal. The snapshot download is in the terminal header.
- Lichen keeps recent narrated replies and command outcomes in the active game's model context so follow-up questions can refer to clues and actions.
- Lichen maps a bold room title without brackets when the draft includes structured room sections.
- Lichen resumes its native adventure after restart, keeps confirmed return routes and pickup origins, and answers common world questions from saved state.
- Core Chat recalls up to three older turns from the same saved chat when a question reaches past the six-exchange window, matching inflected forms of a stored word. No memory crosses chats, and deleting the chat withdraws it.
- Spore and Muscaria ask for a briefer answer below 30 ATP, refuse new work at zero ATP until `/rest`, and charge ATP only for a delivered reply.
