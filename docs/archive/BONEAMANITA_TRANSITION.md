# Lessons from BoneAmanita

Recorded 2026-11-26 for the continuation in Mycelium. These observations describe BoneAmanita and its FractalOS integration. See [decisions](../DECISIONS.md) for proposed successor choices and the [handoff](../HANDOFF.md) for the starting point.

## Conversation and mode switching

- BoneAmanita switched prompts, tuning, and active agents while carrying a dialogue buffer, person model, and some world state. This let a user reference an exchange after switching modes. It also made each mode responsible for interpreting state written under another mode's rules.
- Gordon's Conversation transcript opened with an underwater cathedral and soon treated a rider as a shared physical scene. Source review found a seeded startup instruction that presented a scenario as a thought the user had supplied. It also supplied a fake conversation about static in the wires. BoneAmanita now waits for a human turn and hides marked boot exchanges from Conversation on resume and mode switches. It preserves the user's actual exchanges, including conversations about an adventure.
- A two-turn mock probe started with a plain draft. The friend-voice rewrite added a habitual question tag, the user-facing reply retained it, and the next primary prompt included it in history. This establishes a feedback path. The live transcript alone could not identify which pass produced the tag or establish a difference between models.
- A useful ordinary-chat baseline starts on the person's topic, answers directly, and leaves room for the person to decide where the exchange goes. Keep genuine questions available. Inspect the draft, any rewrite, and the retained reply before adding a filter or another model call. State such as stamina and cortisol can shape brevity and pacing. The model should speak as itself and avoid claims of shared physical experience.

## Adventure and FractalOS

- Gordon verified the browser playthrough with the brass key, old lantern, exit hint, and later pickup recall in Samwise Chat. FractalOS owned commands and playable state. BoneAmanita provided dialogue and pushback through an authenticated local companion. This demonstrated continuity through a bounded context handoff.
- Use one authoritative world state. Pass a read-only projection of the current room, exits, visible objects, relevant inventory, and latest confirmed action to the narrator and companion. Derive exported snapshots from that state. Keep loaded or generated prose separate from evidence that an object exists or an action succeeded.
- Record both directions of a confirmed traversal when both directions are valid. Preserve object IDs through inspection, pickup, save, resume, and export. A focused inspection preserves other objects. Taking an item removes its room placement. Same-name objects need distinct IDs, and a take resolves among eligible room objects. A container's contents retain their ownership when it moves.
- Answer direct room, inventory, and pickup questions from verified state. Separate current inventory, the last successful pickup, pickup history, and pickup location. Use visible exits and actions for hints. Lead narration with the action's result or obstacle. A charted fictional action and a real-world concern need distinct handling.
- A fixture is evidence about the engine when it exercises real commands, persistence, and import. Review scripts should cover return paths, same-name objects, retained room objects, packed contents, and a mismatched or blocked move. A valid export can still expose a parser defect. One tested import accepted two distinct lanterns, while the FractalOS take command selected the carried namesake first.
- Pair through an explicit local connection. Keep command execution with FractalOS and render companion replies as text. Use per-turn IDs for retry and distinguish an in-flight result from an unknown outcome after restart. In the browser, pairing fields disappear after success and command input remains usable during companion delay or disconnect.

## Reliability and measurement

| Finding in BoneAmanita | Acceptance evidence to carry forward |
| --- | --- |
| Terminal input bypassed credential withholding used by the companion. | A synthetic credential reaches zero model calls or new persisted records from either entry point, including history restored from older saves. |
| Active check-in dialogue leaked into resume state. A risk exit also enabled the keeper after clearing the active flag. | Start-of-turn privacy covers the exchange, checkpoint, explicit save, and death continuity. Resume restores earlier dialogue. Explicit keep still works after an ordinary close. |
| Terminal displayed the fixed risk response while the companion returned a generic error. | Mock one positive reading and compare the delivered text across terminal and an actual browser endpoint. |
| A rolled-back first SQLite write left a cached conversation ID pointing at a missing row. | Inject a failure and retry on the same store. Publish committed state after commit. |
| A timed-out worker's late crash could replace the next turn's reply. | Match every worker result to its originating ticket and test delayed crashes and retries. |
| A first companion reply took 30.22 seconds with two retries. A later direct lookup took 1.56 seconds with zero retries in the same trace. | Trace model calls and retries before assigning latency to cold startup. Keep optional critic timeouts bounded and test cooldown offline. Measure cold and warm turns separately if latency is the question. |
| MINIMAL UI printed technical chatter. | Keep replies, command results, and actionable errors in the minimal UI. Keep optional diagnostics available at deeper levels. |

BoneAmanita's last offline verification reported 1,331 passes, zero failures, and five opt-in skips. All five embedding checks passed in a separate run against local Ollama and `nomic-embed-text`. The explicit live run failed setup when the backend was unavailable. The offline baseline exposed stale style fixtures, a tight-window assumption, a socket-dependent timeout test, a missing receipt registration, and refusal tests inspecting the wrong model call. Fix the fixtures at the layer they intend to test and keep the behavioral assertions.

Use deterministic checks for state, routing, privacy, guards, and failure recovery. Read matched transcripts by hand to judge whether Conversation sounds better. Mark mock and live evidence separately.

## Source trail and outstanding work

The source is the BoneAmanita sibling repository. Its `docs/HANDOFF.md` sessions 22 through 48 and `docs/FRACTALOS_INTEGRATION.md` hold detailed evidence. The integrated Adventure milestone was committed through `c906852`. The later stabilization and Conversation startup results came from a working tree at the time of this handoff.

Still open are live attribution of the recurring question tags, comparative Conversation quality across models, and the FractalOS same-name take behavior. The successor's session model, explicit Adventure-to-chat context format, and any migration of existing saves are design decisions for the next project.
