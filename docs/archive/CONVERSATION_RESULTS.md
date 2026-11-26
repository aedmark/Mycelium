# P4-04 conversation comparison results

2026-11-26. One run per system per scenario, with ten matched turns in each system. [Blind transcripts](CONVERSATION_PANEL.md)

## Human judgment

| Scenario | A | B | Maintainer preference |
| --- | --- | --- | --- |
| Desk plant | BoneAmanita | Mycelium | A by a wide margin. Much more natural, though a little curt. |
| Weekend plan | Mycelium | BoneAmanita | B by a wide margin. |
| Open studio | BoneAmanita | Mycelium | A, with a clear objection to two uses of “That's awesome, Traveler” and a third variation, “That's great, Traveler!” |

The maintainer preferred BoneAmanita in all three pairs. Both systems recalled Juniper and fern after a
subject change and kept Sunday after the correction. Mycelium claimed prior knowledge of Oakridge and
suggested an Oakville mix-up without support in the conversation.

## Model calls and elapsed time

| System | Delivered replies | Generation requests | Median turn time | Observed range |
| --- | ---: | ---: | ---: | ---: |
| Mycelium | 10/10 | 10 | 0.65 s | 0.30–2.96 s |
| BoneAmanita | 10/10 | 81 | 12.34 s | 8.30–15.32 s |

The 81 requests comprised 17 primary drafts, 30 distress and risk reads, 10 DSPy critic requests,
10 memory keeper requests, nine friend-voice rewrites, and five opening or holding checks. Mycelium accepted its first draft on all ten turns.

## What the extra passes changed

- **Desk plant, recall.** The BoneAmanita draft stated “You named the plant Juniper.” The friend-voice pass added “right?” to the delivered answer. It preserved both recalled facts.
- **Weekend plan, practical check.** The draft said “Check if your train ticket is booked for Sunday.” The friend-voice pass changed the instruction into a question. On the final recall turn, the primary and redraft already used “right?” and the accepted voice pass changed it to “yeah?”
- **Open studio, repeated greeting.** The accepted friend-voice rewrites supplied “That's awesome, Traveler” on turns 1 and 2. The prior redrafts on both turns opened with “That's great, Traveler!” On turn 3, the hold reader rejected a direct text draft. The next primary draft opened with “That's great, Traveler!” and was delivered with the friend-voice pass skipped. The repetition spans the primary and rewrite paths.
- **Mycelium.** Seven replies opened with “Hello” or “Hello again.” The Open studio turn 2 tag and the Weekend plan turn 1 “correct?” came from primary generation.

The blind preference applies to the complete systems. The trace identifies where individual changes entered.
It leaves the value of each auxiliary call open, including whether a cheaper variant would earn the same
preference. Compare the existing Mycelium prompt with a single-pass variant that answers the current
turn, preserves stated facts, and avoids recurring greetings and forms of address. Repeat the human read
before adding an extra voice pass.

## Conditions

Both engines used `mistral-nemo:latest` with digest
`e7e06d107c6c86ed0cf45445f1790720b5092149c4c95f4d965844e9afbfdc89` on local Ollama 0.32.15.
An instrumented loopback relay counted the actual generation requests. Each scenario began with fresh state.
Mycelium used checkout `49ec743` with the foundation edits and native `/api/generate` at temperature 0.7.
BoneAmanita used checkout `c906852` with its working-tree Conversation edits and native `/api/chat`.
Its primary temperature was 0.85–0.90, redrafts used 0.46–0.48, and voice rewrites used 0.0.
Its DSPy critic used the same installed model through Ollama's chat-completions interface.
BoneAmanita used the hash embedding backend, so this comparison covers within-conversation recall.
The wall times include each engine's full turn and local model loading or cache effects.
