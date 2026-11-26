# Changelog

## Unreleased

- Core Chat saves conversations locally and resumes them after refresh, connection loss, or server restart.
- **New chat** preserves earlier conversations in **Saved chats**. **Delete** removes the selected chat.
- Core Chat rejects messages with detected credentials before sending them to Ollama and displays turn failures in the chat UI.
- Core Chat and Muscaria now apply the configured stamina thresholds when composing claims about fatigue or alertness.
- Lichen, Muscaria, and Spore now send the actual turn drag to Ollama. Lichen and Muscaria include updated vitals in retries. Muscaria uses the first draft when it passes validation.
- Core Chat defaults to Gemma 4 12B with reasoning mode disabled and the conversation prompt preferred in the blind trial.
