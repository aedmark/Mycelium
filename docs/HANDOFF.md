# Current state

_Last updated: 2026-11-26, session 3. Core chat sessions implemented._

## Current state

Mycelium has a shared biological core and separate web entry points for core chat, Lichen, Muscaria, and Spore.
Core Chat opens on user input and saves each conversation and its vitals locally. It resumes after refresh,
connection loss, or server restart. **New chat** preserves earlier saved conversations. A detected credential
is rejected before Ollama receives the message.
The [transition record](archive/BONEAMANITA_TRANSITION.md) captures the evidence from BoneAmanita and
FractalOS. The [decisions](DECISIONS.md) propose app-owned sessions, explicit context sharing, and a
Conversation-first milestone.

**Original extraction, 2026-10-01:**
- Built 4 separate packages (`mycelium`, `lichen`, `muscaria`, `spore`).
- Wired all 4 to local `uvicorn` FastAPI servers.
- Wired all 4 to a live Ollama node with Anti-RLHF retry firewalls.
- Verified test suites pass completely.
- Adopted the Hypervisor Agent Template.

**Historical verification** (recorded 2026-10-01, local Linux shell)

| Verification | Result |
| --- | --- |
| `pytest mycelium/tests/` | **12/12** |
| `pytest lichen/tests/` | **3/3** |
| `pytest muscaria/tests/` | **3/3** |
| `pytest spore/tests/` | **3/3** |

## Next steps

1. Run the P4-04 human comparison. Use the same model for each implementation.
2. Specify the P4-05 Lichen-to-chat context handoff after the comparison. The launcher stays downstream of the Conversation milestone.

## Session logs

- **2026-10-01** (Gordon / Agent): Extracted the engine from BoneAmanita, built parallel FastAPI apps for the fruiting bodies, integrated Ollama, and populated the Agent Template documentation.

### Session 2: 2026-11-26: Capture the BoneAmanita transition

Recorded predecessor evidence and proposed successor boundaries. Documentation-only handoff.

### Session 3 (2026-11-26)

Implemented P4-03 on the existing core chat path. Offline API tests cover startup, recall, bounded history,
session isolation, reset on app restart, credential rejection, and structured failures.
The four offline package suites passed (29 tests). A live two-turn smoke test with `mistral-nemo:latest`
recalled `Fern` on the second turn. The first reply added a mycelial aside to the requested brief acknowledgement.

The retention decision was then revised to save completed exchanges and vitals through refresh, disconnect,
and server restart, with explicit controls to start, reopen, and delete conversations.
The revised offline suites passed (31 tests). An actual Uvicorn restart preserved the transcript and vitals,
and the follow-up with local Ollama returned `Fern` from the recovered context.
