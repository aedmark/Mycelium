# Archived Mycelium session logs

### Session 1 (2026-10-01)

Gordon and the agent extracted four packages from BoneAmanita, wired their Uvicorn entry points to local
Ollama with retry firewalls, and adopted the Hypervisor Agent Template. The local package suites reported
12/12 core tests and 3/3 tests in each fruiting body.

### Session 2 (2026-11-26)

Captured the BoneAmanita transition. Recorded predecessor evidence and proposed successor boundaries.
Documentation-only handoff.

### Session 3 (2026-11-26)

Implemented P4-03 on the existing core chat path. Offline API tests cover startup, recall, bounded history,
session isolation, reset on app restart, credential rejection, and structured failures.
The four offline package suites passed (29 tests). A live two-turn smoke test with `mistral-nemo:latest`
recalled `Fern` on the second turn. The first reply added a mycelial aside to the requested brief acknowledgement.

The retention decision was then revised to save completed exchanges and vitals through refresh, disconnect,
and server restart, with explicit controls to start, reopen, and delete conversations.
The revised offline suites passed (31 tests). An actual Uvicorn restart preserved the transcript and vitals,
and the follow-up with local Ollama returned `Fern` from the recovered context.

### Session 4 (2026-11-26)

Adopted the 3x manual and selected Vedas evidence practices. Reviewed Hypervisor v7.0 against the running
architecture and fixed the approved stamina threshold gap. The [foundation review](FOUNDATION_REVIEW.md)
records the exact inputs and remaining transfer work. Live conversation quality remains to be measured in P4-04.

### Session 5 (2026-11-26)

Completed P4-06. All three fruiting bodies send measured drag, and Lichen and Muscaria recompose with updated
vitals after a rejection. Muscaria validates its first draft and uses one call if it passes. New offline
regressions reproduced the drag and draft-handling defects before the fix. The full offline run reported
48 passed.
