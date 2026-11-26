# Decisions

These proposals record the direction discussed for continuing Mycelium. See the [BoneAmanita transition record](archive/BONEAMANITA_TRANSITION.md) for evidence.

## D-001 Separate sessions with explicit context sharing (2026-11-26, proposed)

Each fruiting body owns its transcript, persona, and save state. Share a selected, read-only context projection when the user wants another app to reference it. Lichen owns the rules and state of its playable world. A FractalOS launcher can bring the apps together while app sessions stay independent.

BoneAmanita's automatic carry-over made it convenient to refer to earlier dialogue. It also made every mode interpret inherited state. Explicit context keeps the useful handoff and makes the information crossing the boundary visible.

## D-002 Share turn machinery and keep app policy local (2026-11-26, proposed)

The shared core can own transport, retry and validation mechanics, safe intake, and session primitives. Each app defines its own prompts, validation policy, and context projection. Keep the existing dependency direction from the app into the core. Compare the callers before extracting a common generation loop.

## D-003 Prove Conversation before expanding the launcher (2026-11-26, proposed)

Start with the existing Mycelium chat entry point. Give it a bounded, chat-owned transcript. Start on the person's message and assemble the prompt from the relevant chat exchange. Test guardrails, memory boundaries, and errors offline. Compare ordinary multi-turn conversations with BoneAmanita using the same model and a human reader.

## Q-001 Conversation retention and credential handling (2026-11-26, decided for P4-03)

Conversation stores its transcript and vitals locally so the user can resume after a browser refresh, a
lost connection, or a server restart. **New chat** preserves the prior saved conversation. **Delete**
removes a selected conversation. A message with a detected credential is rejected in full before Ollama
receives it, with an explanation in the chat UI.

## Open questions

- **Q-002** What is the smallest user-authorized Lichen context projection that supports the demonstrated Adventure-to-chat handoff?
- **Q-003** Which BoneAmanita behaviors should be carried over after the first Conversation comparison, and which saves or exports need migration?
