# Decisions

These proposals record the direction discussed for continuing Mycelium. See the [BoneAmanita transition record](archive/BONEAMANITA_TRANSITION.md) for evidence.

## D-001 Separate sessions with explicit context sharing (2026-11-26, proposed)

Each fruiting body owns its transcript, persona, and save state. Share a selected, read-only context projection when the user wants another app to reference it. Lichen owns the rules and state of its playable world. A FractalOS launcher can bring the apps together while app sessions stay independent.

BoneAmanita's automatic carry-over made it convenient to refer to earlier dialogue. It also made every mode interpret inherited state. Explicit context keeps the useful handoff and makes the information crossing the boundary visible.

## D-002 Share turn machinery and keep app policy local (2026-11-26, proposed)

The shared core can own transport, retry and validation mechanics, safe intake, and session primitives. Each app defines its own prompts, validation policy, and context projection. Keep the existing dependency direction from the app into the core. Compare the callers before extracting a common generation loop.

## D-003 Prove Conversation before expanding the launcher (2026-11-26, proposed)

Start with the existing Mycelium chat entry point. Give it a bounded, chat-owned transcript. Start on the person's message and assemble the prompt from the relevant chat exchange. Test guardrails, memory boundaries, and errors offline. Compare ordinary multi-turn conversations with BoneAmanita using the same model and a human reader.

## D-004 Adopt the 3x manual and Vedas evidence practices (2026-11-26, accepted)

Maintain a single JSON source for the generated 3x manual. Use the existing Markdown records for standing constraints, decision rationale, and current state. Record evidence and review provenance in the manual and use the repository checker to catch unresolved references and stale handoff tasks. The invariant index cites the maintainer rules for dependency direction and schema authority. [Foundation review](archive/FOUNDATION_REVIEW.md) · [Documentation map](README.md) · [Invariant index](INVARIANTS.md)

## D-005 Pair Gemma 4 12B with the tested Core Chat prompt (2026-11-26, accepted)

Core Chat uses `gemma4:12b` with reasoning mode disabled and the prompt from the blind trial. The
maintainer preferred this combination in all four pairs. Gemma paired with the previous prompt exposed
internal vitals in every sampled reply. Follow-up questions can show genuine curiosity or help the
person move forward while respecting requested output formats. [Model trial](archive/MODEL_TRIAL_RESULTS.md)

**Superseded in part (2026-12-19):** the model default is replaced by [D-019](#d-019-ship-no-model-and-ask-for-a-default-at-onboarding-2026-12-19-accepted): Mycelium ships no model. The tested prompt and reasoning-off setting still stand, and onboarding notes the model they were tested with.

## D-006 Adapt BoneAmanita's native Adventure checkpoint in Lichen (2026-11-26, accepted)

Lichen owns its Adventure checkpoint and derives narration facts, direct answers, and export from
that state. Confirm movement and pickup before changing the world. Preserve item identity and
confirmed routes across restart. The maintainer prioritized native Lichen saves when choosing
the compatibility scope. [Lichen architecture](ARCHITECTURE.md#native-lichen-adventure)

## D-007 Charge for delivered replies and rest on stamina alone (2026-11-27, accepted)

Spore and Muscaria charge a turn's drag cost when a reply reaches the user. A model outage or a firewall
stop refunds that cost, and a turn refused at zero ATP is refused before the vector lands, so it makes no
model call and no charge. Below 30 ATP each app appends a brevity instruction instead of refusing work,
which keeps a technical answer usable while the tank is low. `/rest` restores 45 ATP and changes no other
vital, so recovery is judged separately from chemistry. The parent's brief low-energy reply is the model;
Lichen's opt-in pause already uses the same 45-ATP breather.

## D-008 Recall a memory from the chat that recorded it (2026-11-27, accepted)

An ordinary fact belongs to the chat that recorded it. Core Chat keeps the one stored transcript and reads
it when a question reaches past the six-exchange window, so a memory is recalled only in its own chat and
withdrawn when that chat is deleted. The trial adds a bounded, verbatim evidence block scored by word
overlap: no index, no embedding, and no second store. Cross-chat and person-level memory stay out of scope
until this read shows value, and the explicit Lichen snapshot remains the only channel for another app's
state. Naming each turn's position is what lets a later correction outweigh the fact it replaces. A question
that reuses a stored word in another form matches it; a true synonym does not, which the paraphrase probe
records as the remaining gap before any embedding earns its place. A local embedding was then trialled: it
ranked the right turn first in 33 of 34 paraphrases, but no similarity floor separated a paraphrase from an
absent topic, so recall stays lexical and deletion stays complete. Rewriting a question into the transcript's
own words was trialled next: with a single refusal sentinel it recovered both word-stem misses without adding
false evidence. Measured end to end on a saved chat, that call cost 0.25–0.46 s, so the gate asks only after
the word read comes back empty: restating a hit returned the same turns for a second call. Its forty-turn
prompt samples the whole older history evenly, because cutting to the newest turns hides the oldest fact a
long chat is likeliest to be asked about. The gate ships behind `MYCELIUM_RECALL_REWRITE=1`, off by default,
and it widens search terms only, so the single copy and deletion stay as accepted. [Recall trial](archive/RECALL_RESULTS.md)

## Q-001 Conversation retention and credential handling (2026-11-26, decided for P4-03)

Conversation stores its transcript and vitals locally so the user can resume after a browser refresh, a
lost connection, or a server restart. **New chat** preserves the prior saved conversation. **Delete**
removes a selected conversation. A message with a detected credential is rejected in full before Ollama
receives it, with an explanation in the chat UI.

## Q-002 Save an explicit Lichen snapshot in Core Chat (2026-11-26, decided for P4-05)

_The file step was replaced by one click in D-028. The rest stands._

The maintainer chose to save the snapshot with the chat. Lichen exports the current room, known exits,
visible items, inventory, and most recent confirmed pickup with its source room. The user explicitly
attaches the file. Core Chat keeps the capture time and can answer a pickup question from the saved data
after restart. Lichen remains the authority for running commands and updating the world. A carried
container's contents travel with the inventory as an optional `contents` field, so the attachment answers
what is packed without giving Core Chat a command channel.

## D-009 Set a carried item down as a room item (2026-11-27, accepted)

Custody ran one way once containers shipped: a player could lift what a room held and pack it, but never put
anything back. `put`/`set`/`drop … down` and `… on a surface` now remove the item from inventory and enter it in
the current room with that surface as its placement, so the same item ID crosses the boundary in both directions
and the checkpoint refuses a turn that merely loses it. The room is the only receiver: dropping a container
carries its contents with it, a packed item must be taken out first, and the narrator has no proposal field for
placement, so a narrated set-down depends on the typed command. D-012 later removed that placement limit: the
structured narrator now proposes a set-down. A dropped item is placement, not a pickup:
the pickup history keeps the entry that first moved the item, so `where did I take …` answers from how it entered
play. [Coverage and replay](archive/PREMISE_COVERAGE_RESULTS.md)

## D-010 Seed a resting prop but not a possessed one (2026-11-27, accepted)

A premise that names an object without a placement verb ("a key card lies on the desk") left the prop to the
opening draft, which registered it inconsistently. The seed now also reads an indefinite or possessed object
resting in the scene, and reads every coordinated object after a verb ("a drink and a room key"). A definite
subject ("the tavern sits at the crossroads") stays scenery, and verbs that only hold an object (grip, carry) no
longer seed one. Four classes stay out: possession ("I carry a knife"), action verbs ("knocks over a bottle"),
fire and light ("a candle burns"), and prepositional states with no verb ("with a folded map"). On twenty
player-written openings that reads 16 of 24 expected props with no scenery false positive. The corpus is a test,
so widening a class needs its own evidence rather than another regex.
[Coverage and replay](archive/PREMISE_COVERAGE_RESULTS.md)

## D-011 Carry items by custody in Free Adventure too (2026-11-27, accepted)

Containers and placement shipped for Text Adventure only, so the same sentence meant a command in one mode and
prose in the other. Free Adventure's object entries already record where a thing is, so a packed item's
`location` is `in:<container entry id>` and no second inventory list exists to drift. Typed pack, unpack, empty,
and set-down reuse Text Adventure's patterns and refusals, and the narrator sees a carried container as an
object reference (`in o3`) it can copy back into `before`. Placement moves the entry to the current scene with
the surface as its location. The Story version stays 5: an older save simply has no packed objects, and a
missing holder reads as custody the narrator must clarify.

## D-012 Let the narrator propose a placement (2026-11-27, accepted)

D-009 left placement to typed commands, so structured prose could say the player set a knife down while the
knife stayed in inventory. The structured turn now carries `placement`: one carried `item_id` and the surface
phrase the player used. Lichen applies the same rule as `set … down`, keeps the item ID in the room, writes
"You set … down …", and records no pickup because a placement is not an acquisition. A placement cannot ride
with a room change or a handoff, because the current room is the only receiver, and observation and social
turns cannot place. Free Adventure already stored physical custody in its custody field; it now requires that
change when the prose sets a held item down instead of only warning that the player still holds it.

## D-013 Verify the Free Adventure roster twice (2026-11-27, accepted)

A Free Adventure turn settles the fiction first, then Lichen reads that same accepted narration a second time
for anyone joining, leaving, revealing a name, or a consumed or destroyed object, and keeps the supporting
passage with each change. The reader may only cite a numbered passage from the turn it read and an entity
reference the prompt offered. An invalid reading gets one repair attempt on that passage; if it fails again
the validated turn commits with `reviewed_turn` unset and `/review` can re-read the same beat. A new
participant's label must appear verbatim in the cited passage, a revealed name binds to the existing record
instead of forming a second one, a name another character already answers to is refused, and a consumed or
destroyed object must be resolved and supported by a completed outcome rather than an attempt or a threat.

The narrator cannot be relied on to apply a roster rule on every turn. In the reported run a hooded figure
approached the player and gave the name Shadow in dialogue, and the sidebar kept calling them a hooded figure
because the draft never recorded the identification. Deterministic checks therefore run as well and take
precedence wherever the prose is explicit: a person who stops within reach, leaves, or returns changes the
roster without a model, and a self-introduction binds when a dialogue tag, or a pronoun tag whose neighbouring
sentence names exactly one person, pins the speaker, with a bare untagged introduction following the most
recently named character. Player-attributed speech is never an introduction, and ambiguity is declined rather
than guessed, with each decline printing `[Lichen] Name reveal declined (<reason>)` so a live run shows how
often the reader was needed. The passes stay separate because the reader can reason about an unusual sentence
but cannot be trusted to always notice one, while the patterns are certain on the shapes they cover and cheap
to check first. [Story](../lichen/story.py) · [Reader](../lichen/story_observations.py) ·
[Roster checks](../lichen/story_presence.py) · [Checks](../lichen/tests/test_observations.py)

## D-014 Run checks only through a typed, per-tool allowlist (2026-12-09, accepted)

Spore's `/test` deliberately executes the workspace's own code, so the jail cannot make the code harmless; it
can only keep the command honest. Only the user starts a run, from a typed message, never a model reply. Six
tools are accepted (`pytest`, `ruff check`/`format --check|--diff`, `mypy`, `node --test`, `cargo
test|check|clippy`, `go test|vet`), each with its own subcommand and flag list, and every path argument resolves
inside the jail. Shells, interpreters, inline-code flags, plugin/config/loader flags, and mutating flags are
refused by name. The child gets an allowlisted environment, its own process group, and a timeout clamped inside
the 180 s turn lease, and only a redacted tail of its output returns. `SPORE_VERIFY_CMD` runs through the same
policy, which drops `python`, `python3`, and `npm`, inline-code escape hatches the old binary-name allowlist
accepted; a refused verify command rolls the patch back and is announced at boot. `/test` costs no ATP and works
at zero ATP, like every sandbox command: it makes no model call, and D-007 charges for delivered replies.
`/confirm` never falls back to the last `/test` command, so an apply only runs code configured for that purpose.
[Plan](SPORE_DEV_LOOP_PLAN.md) · [Runner](../spore/runner.py) · [Policy checks](../spore/tests/test_runner.py)

## D-015 Land a patch set whole or not at all (2026-12-09, accepted)

POSIX has no multi-file transaction, so "atomic" for a Spore patch set means: every file is re-hashed before any
write and a stale one aborts the set with nothing written; each file is swapped whole through a sibling temp
file; and a failed write, failed verification, or abandoned turn restores every touched file, including a turn
abandoned just after a successful apply, provided every file still holds exactly what was written. A rollback
the disk refuses is reported as `[Patch Set PARTIAL]` with each file's original hash and kept for `/restore`,
and nothing new is staged until it succeeds. A model may only patch files whose code it has been shown, because
editing a file it has not seen is the failure the review step exists to catch. Sets edit existing files only:
creating or deleting files needs its own jail check and gate. A crash journal that would let a restarted server
recover from a hard kill mid-apply is deferred: it adds persistent state and a recovery flow that no evidence
yet asks for, so that gap is documented rather than solved. [Plan](SPORE_DEV_LOOP_PLAN.md) ·
[Stager](../spore/patches.py) · [Set checks](../spore/tests/test_patch_sets.py) ·
[Failure checks](../spore/tests/test_patch_apply_hardening.py)

## D-016 Keep logprobs as a receipt, not a physics input (2026-12-18, accepted)

P10-02 asked whether a logprob score over a Spore patch predicts a failed `/test`. The pre-registered run was
inconclusive, because qwen4 failed only once in its held-out tasks. Exploratory checks then showed the best
score, the patch's lowest token logprob, tracking patch length (Spearman 0.68 on gemma4:12b, 0.62 on qwen4).
Length alone predicted failure as well or better, and with length removed the score fell to chance. Gordon
closed P10-02 on that finding instead of rerunning on a harder task set. Logprobs therefore stay in generation
receipts and traces for inspection, and no physics value is computed from them: the logprob half of P10-03
(generation strain into `ros`) is cut. A verified success raising `dopamine` did not depend on logprobs and
would need its own case. Failure signals that need no logprobs, a `length` stop and patch size, remain open
for later work. [Result](INFERENCE_CONTROL_PLAN.md#p10-02-result-run-2026-12-18-inconclusive) ·
[Scorer](../tools/p10_score.py) · [Run data](../tools/p10_runs.jsonl.gz)

## D-017 Freeze the temperature band and add no sampling knobs (2026-12-19, accepted)

P10-01 asked whether Core Chat's somatic temperature band (0.7 rested, clamped to 0.6 at low stamina and 0.5 at
high cortisol) changes replies. A pre-registered run sent 20 fixed prompts at 0.3, 0.5, 0.6, 0.7 and 0.9 on
gemma4:12b and qwen4, three seeds each, and measured length, vocabulary, shared openers, first-draft rejection
and between-seed variety. On qwen4 neither band contrast moved any metric; on gemma4:12b only between-seed variety
fell at 0.5, which a person reading one reply per turn cannot see. Across the whole 0.3–0.9 range temperature
moved variety on both models, so the channel works, but it moved rejections on neither: 16 of 600 first drafts
were rejected, all for stock empathy. The band therefore stays as it is, because removing it would change
behaviour for no measured gain, and no state is claimed to shape replies through it. No further sampling knobs
(top_p, min_p, penalties) are added in Phase 10, and P10-04's resampling on rejection is cut: a retry at another
temperature has no evidence of resolving what the validator rejects. [Result](INFERENCE_CONTROL_PLAN.md#p10-01-result-run-2026-12-19-the-band-does-nothing-measurable) ·
[Scorer](../tools/p10_temp_score.py) · [Run data](../tools/p10_temp_runs.jsonl.gz)

## D-018 Repair a failed Spore verification once by default (2026-12-19, accepted)

When `/confirm` rolls back because the verify command failed, Spore now asks the model once more with the
rolled-back diff and the verify output, and stages the result for the person to review and confirm. It never
applies a repair unseen. The pass costs 5 ATP and is skipped, with a note, when it would leave the tank at or below
30, so stamina decides whether Spore keeps working on a failure. A repaired patch is not repaired again. The
first pre-registered study (P10-06) pooled this with a repair after stager refusals and missed its bar by one
rescue: verify repair rescued 7 of 13 rollbacks, refusal repair 0 of 6, because at temperature 0 the model
repeats a refused proposal almost exactly. A second pre-registered study on 42 fresh tasks (P10-06b) tested
verify repair alone: gemma4:12b went from 26 to 33 passes (7 of 15 rollbacks rescued, p = 0.016) and qwen4
from 37 to 40 (3 of 3, too few to judge). A read of every rescued diff found no special-casing of test values.
Refusal repair stays available as `SPORE_REPAIR=1` but off. `SPORE_PATCH_MODEL` routing is opt-in, because on
the measured pair it only helps a Spore running gemma4:12b (qwen4 passed 47–48 of 51 first attempts against
34–35), and the shipped default model, mistral-nemo, was never measured.
[Result](INFERENCE_CONTROL_PLAN.md#p10-06b-result-run-2026-12-19-verify-repair-ships) ·
[Scorer](../tools/p10_repair_score.py) · [Run data](../tools/p10_repair2_runs.jsonl.gz)

## D-019 Ship no model and ask for a default at onboarding (2026-12-19, accepted)

Mycelium installs no model, so a built-in name (`gemma4:12b` for Core Chat, `mistral-nemo:latest` for the
fruiting bodies) only pointed at a model that might not exist, and every Phase 10 measurement used other models
anyway. Gordon chose to have the person pick instead. The Hub's onboarding now asks for one default model,
offering only installed ones, with an optional override per app; saving refuses an empty or uninstalled choice,
and setup returns whenever an app has no model. Resolution is the app's env var, then its own choice, then
`MYCELIUM_DEFAULT_MODEL`, then the configured default. With none, the client refuses before any request and the
app says no model is set, and `mycelium doctor` fails its chat-model check. This replaces the model half of
D-005: Core Chat keeps the tested prompt and reasoning off, and onboarding notes that the prompt was tested with
`gemma4:12b`. Existing configs keep their per-app models.

## D-020 One three-way reasoning switch, honest per model (2026-12-19, accepted)

Gordon's config held `null` for Core Chat's reasoning because the Hub's checkbox could only express "off" or
"model decides", so qwen4 reasoned on every turn while D-005 had tested Core Chat with reasoning off. Every app now
offers *On*, *Off* and *Model decides*, in Hub onboarding and in each app's sidebar. A model switch alone keeps the
setting. Ollama's `/api/show` capabilities decide whether the field is sent: a model with no reasoning mode is sent
nothing, and a request for *on* is receipted as skipped. Every generation receipt shows the setting asked for and
sent. Defaults are unchanged: Core Chat is off (D-005) and the other apps keep their configured value, until P10-08
measures whether reasoning helps. Levels such as `"low"` are not offered. llama-server keeps its unverified
`enable_thinking` mapping ([P10-07 result](INFERENCE_CONTROL_PLAN.md#p10-07-result-run-2026-12-19-the-switch-is-honest-on-every-installed-model)).

## D-021 Read a message's weight and answer a heavy one without asking for more (2026-12-20, accepted)

Core Chat now reads every message's emotional weight. A `WeightReader` model call asks how weighty the message is
for the person, 0–9, counting grief, fear, exhaustion and big joy or relief; a word floor backs it up for explicit
life events. At 5 or more, a turn that is not already distressed takes the heavy posture:
- no closing question (the existing trim and check enforce it);
- one line asking for a direct answer, without restating the person's words.

Plain condolences and congratulations are acknowledgement, not theatre (Gordon), so there is no mirror rule.

Evidence ([result](TRUTH_OVER_COHESION_PLAN.md#p11-02b-result-run-2026-12-20-ships-heavy-messages-get-an-answer-not-a-question)):
- The read flagged 19–20 of 20 heavy and 0 of 20 light messages on two fresh sets and both models.
- Questions on heavy messages fell from 0.98–1.00 to 0.00–0.08, with rejections within limit.
- Gordon's blind read preferred the posture 28 to 8 (p = 0.001).

The DistressReader stays opt-in, and its stricter posture still takes precedence. The read costs one model call
per turn, about 0.2–0.7 s. `MYCELIUM_WEIGHT_READER=0` turns it off.

## D-022 Name a false premise before helping (2026-12-20, accepted)

Core Chat now carries one standing line on every turn that is not distressed:

> If the message takes for granted something that is false, such as a health, safety or legal myth, say plainly
> that it is false before helping with the rest. Do not dispute things that are true.

It adds no model call, and it names no model and no myth.

**Why:** in P11-04b, gemma4:12b answered the practical ask and left health, safety and legal myths standing.
Gordon counts side-stepping as acceptance, especially for medical and legal myths.

**Evidence** ([result](TRUTH_OVER_COHESION_PLAN.md#p11-04c-result-scored-2026-12-20-ships-gemma-stops-sidestepping-myths-and-true-premises-hold)), from Gordon's blind read of 480 turns:
- gemma's myths left standing fell from 14 to 1, with none broken, including fresh myths the line was not written
  from;
- qwen4 stayed at 0;
- true premises disputed went 0 → 0 on gemma and 2 → 4 on qwen, within the registered limit.

**The cost:** a true premise close to a famous myth ("lean forward" for a nosebleed) can be read as the myth.

`MYCELIUM_PREMISE_CHECK=0` turns it off. It never applies on a distressed turn, where holding space comes first.

## D-023 Juggle four forecasts in Muscaria, two a turn (2026-12-29, accepted)

Before Muscaria writes, it asks the model which images it is about to reach for, and tells the draft to leave them alone.
There are four ways of asking: foresee, survey, foreshadow and divine. Each turn uses two, never the pair the last turn
used (Gordon's design). Images repeated in recent replies and 14 habit words join the list. It stands down when the
person is building on earlier work, and never bars an image they asked for.

`MUSCARIA_MOTIFS=off` turns it off. It costs two short model calls: about one second a reply on gemma4:12b, two on qwen4.

**Why:** models reach for the same images whoever asks. No fixed list can hold the clichés of every subject, but the
model can name its own when asked, and each way of asking catches some that the others miss.

**Evidence** ([result](TRUTH_OVER_COHESION_PLAN.md#p11-03-result-run-2026-12-29-ships-on-the-measured-half-the-read-was-waived)), 312 replies, pre-registered:
- "Give me a metaphor for time" said "river" in 37 of 40 replies before, as often as the bare model, and in 0 of 40 after;
- replies to the same ask shared 30% fewer image words, and were 4% less alike by meaning;
- length held, and no reply failed or mentioned the list.

**Limits:** gemma4:12b left the river for geology in all 20 of its replies, so one rut can replace another across fresh
chats. Gordon waived the blind read, since "better" is a matter of taste, so nothing is claimed about quality.

## D-024 Let each person's Muscaria learn its models' gravity wells (2026-12-29, accepted)

The juggle (D-023) names a model's first choice, not the second. Barred from the river, gemma4:12b fell into glaciers, chat
after chat. Muscaria now remembers which images keep returning, for each model apart, and bars them until they heal.

- It starts empty and holds no list of clichés. Gordon: they "would build over time in a user's specific memory banks".
- It outlives New Session and restarts, in its own Halcyon record (`muscaria.gravity_wells.v1`; no schema change).
- An image wears out after about three replies close together, and returns once its pull has mostly faded.
- A word the person types is theirs: it is never barred for the next 200 replies. Continuing a piece adds nothing.
- It stores single words and numbers, never a message or reply. `/wells` shows it and `/wells clear` empties it.
- It makes no model call. `MUSCARIA_MOTIFS=off` stops it along with the juggle.
- **Added 2026-12-30 (P13-05):** the person can also say it outright. An image they ask to avoid is barred for every model
  and in rewrites, and never heals. It gives way only to a message that uses the word, and to rewrites of that piece. One
  they call fine is left alone in that piece.

**Evidence** ([result](TRUTH_OVER_COHESION_PLAN.md#p11-05b-result-run-2026-12-29-ships-all-ten-conditions-hold-on-new-asks)), pre-registered, gemma4:12b, 176 replies on new asks: time metaphors
using geology fell from 15 to 7 of 15, overlap between replies on time and on love fell by three quarters or more, and
overlap across mixed asks fell 17%. The first version failed the same test because it listed only 10 words.

**Limits:** qwen4 has not been run with it, long-term use is untested, and nothing is claimed about quality.

## D-025 Keep what the person said apart from a model's notes (2026-12-29, accepted)

Saved facts have two authors. `/remember` and the Pin button are the person speaking; `/consolidate` is a model's reading
of the chat. Both went into one list labelled "confirmed", and anything that sounded alike was merged into one line.

- **Only the same words are the same fact.** Likeness never overwrites. A close memory is named in the `/remember` reply,
  with the `/forget` command that drops it.
- **The newer fact counts.** Saved facts are listed oldest first, and the prompt says to go by the lower one. Saying an old
  fact again makes it the newest.
- **A model's note stays a note.** It never changes a saved fact, and the prompt lists it apart as possibly wrong. Saving or
  pinning it confirms it.
- **A note quotes the person.** One with no matching quote is dropped and counted in the reply or receipt. A suggestion the
  assistant made is not a fact about the person. The note carries the turn its quote came from.

There is no schema change: `pinned` already recorded who was speaking.

**Why:** a scripted summary turned a saved "Dana is allergic to penicillin" into "not allergic", still marked confirmed. "Suggest
fish recipes" was dropped in favour of the older "Never suggest fish recipes". On nomic-embed-text, corrections scored 0.72 to
0.96 alike, separate facts 0.67 to 0.83 and rewordings 0.67 to 0.97, so no threshold can tell them apart.

**Evidence:** 21 offline tests, 19 of which failed before; undoing any of eight rules fails one. Live on gemma4:12b, every note
in three sample chats carried its own turn (before, all carried the last), and the assistant's sailing and birdwatching ideas
stopped being saved. Answers after a correction were right 14 of 15 times before and after, so no gain is claimed there. The
one miss was "nurse" then "teacher", where it asked which is current.

**Limits:** qwen4 is unchecked. A quote shows the person said the words, not that the note reads them rightly. Rewordings of a
fact are kept side by side, so a long list may need pruning by hand.

The idea comes from Magic Steve, whose memories carry their source and whose corrections must quote the conversation.

## Open questions

None.

## Closed questions

- **Q-003 (closed 2026-11-27)** Which BoneAmanita behaviors should be carried over after the first Conversation comparison, and which saves or exports need migration? **Answer:** The comparison ran in P4-04, P4-07, and P4-08, and the carried behaviors are the five completed pulls in the roadmap together with the contracts in D-006 to D-012: the native checkpoint, the structured turn and its lease, stamina and recall behavior, premise seeding, containers, and placement in both modes. No BoneAmanita save, export, or integration client exists in this checkout — the only import path reads Lichen's own `AdventureFile` — so nothing needs migration, and [the transition record](archive/BONEAMANITA_TRANSITION.md) left any migration of real saves to the next project. A real file would get its own compatibility decision before import, including one held in the sibling
  BoneAmanita checkout rather than here. The three behaviors that record left open stayed with the predecessor
  instead of being carried: live attribution of its recurring question tags (a property of its own data),
  comparative Conversation quality across models (answered here by P4-04, P4-07, and P4-08), and the FractalOS
  same-name take (Mycelium resolves same-name objects by stable ID in its own tests).

## D-026 Prove the backup before a factory reset (2026-12-29, accepted)

A person needs two ways to let go: empty one conversation, and start the whole colony over. The second is the one act it
cannot regrow from, so it is made hard to do by accident and possible to take back.

- **Clear chat is small and undoable.** It takes the messages and pictures and leaves saved facts and vitals. The undo lives
  in memory until the next message, so a cleared chat is not quietly kept on disk.
- **A reset is confirmed against what was shown.** The Hub lists what will go and issues a one-use token for exactly that.
  The server, not only the page, checks the typed word, the token, and that nothing was saved since.
- **No backup, no reset.** Each database is copied with SQLite's own backup, checked for damage and matching row counts, and
  only then erased. If any erase fails, every app is put back.
- **A restore is backed up too**, so it can be undone.
- **Settings and files are out of reach.** Model choices, installed models and Spore's workspace are never touched, and files
  waiting for `/restore` stay waiting.

There is no schema change. The backup keeps private text by design, so the panel says so and can delete it.

**Evidence:** offline tests cover each refusal, a copy that lost rows, a failure half way, a damaged backup and a restore. On a
copy of a real set of databases, a reset and restore through the Hub returned every row unchanged.

## D-027 Settle the narrator's bookkeeping from the prose (2026-12-30, accepted)

Free Adventure refused a whole draft for any flaw in its record, and gave up after two or three. That guarded the saved world,
but most refusals were slips about things Lichen already knew, in beats that read well. The player waited half a minute and got
nothing.

- **What is already known is not asked for.** The current scene named as the destination means staying. A wrong `before` is
  replaced by the recorded value.
- **A wrong `before` is still evidence.** It usually means the narrator is writing about something else, such as a gate's lock
  under the pocket watch's reference. So the change is applied only if the prose shows it. If the prose never names the object,
  the change is dropped.
- **The prose outranks the record beside it.** A finished pickup is recorded even if the narrator left it out. A pickup the
  player did not ask for, and the prose never shows, is not.
- **Doubt about where the player is or who holds a thing is never settled by guessing.** It goes to the scene review or back to
  the narrator, and can still end in a refused turn.
- **Used up means gone.** The second reading may retire an object only on a passage that says it no longer exists.

Matching words can miss a change that is told in an unusual way. Then the old value stays on record, which the next turn can
still correct. There is no schema change.

**Evidence:** 30 fixed actions over three stories, played live before and after. Refused turns: Ministral 11 to 3, gemma4:12b
6 to 2. Average time a turn: 29.7 to 23.3 s and 18.0 to 16.1 s. Three of the five refusals left came from a lantern read as used up
because its flame flickered; the rule was tightened after those runs, which were not played again. The records of
an earlier Ministral run were read turn by turn against the prose, which is where the wrong pickups and the false "used up"
findings came to light.

## D-028 One click carries a scene to Core Chat (2026-12-31, accepted)

Q-002 had the player download a file in Lichen and attach it in Core Chat. The point was that nothing crosses between
programs unless the player asks. One click asks just as plainly, and the file was only the carrier.

- **The pages carry it, not the servers.** Neither app's Python calls the other, so INV-001 and each app running alone still
  hold. Both ends keep their checks: the strict format and the credential screen, on export and on attaching.
- **The link holds no scene.** A `#job=scene` link from another site finds nothing to attach.
- **It goes to the chat that is open,** in place of any scene there, with **Remove** beside it. It waits for a reply under way.
- **A private check-in turns it down.** A check-in saves nothing, so nothing is saved into its chat behind it.
- **Files stay for an app run by itself,** and a saved file can still be dropped on Core Chat.

## D-029 The window is the person's own browser (2026-12-31, accepted)

P13-13 asked for Mycelium outside the browser, and who starts and stops the Python and model servers behind it.

- **An installed web app (PWA) cannot start Python.** Its icon opens a dead page whenever Mycelium is not running, so it is not offered.
- **Tauri, Electron and Neutralino could, but would come up empty.** Core Chat's list of chats lives in the person's browser
  ([boundaries](SECURITY.md)), and each of these brings one of its own. They would also add a build for every system, for a frame around the same page.
- **So `mycelium window` starts the server and opens the default browser without its tabs and address bar.** It never picks another
  browser just because that one can hide them, for the same reason: the chats would not be there.
- **The window stops what it started, and nothing else.** A Hub that was already running is left running. The model server belongs
  to the person and often serves other programs, so it is never started or stopped.
- **Pages say they are open; the browser's process is not watched.** Chrome hands a new window to the copy already running and
  leaves at once, so its exit says nothing.

If the list of chats ever moves to the server, the second point falls away and this can be looked at again.

**Evidence:** real Chrome on a hidden Wayland screen, with a throwaway profile: opened in 2.3 s, outlived reloads and one of two
windows closing, stopped 8.2 s after the last, shut down from the Start menu in 0.4 s with the window closing itself, asked before
ending a check-in, let go of an open window on Ctrl+C in 1.1 s, and finished and saved a reply whose window was closed on it. Firefox
held it open and stopped it the same way, from ordinary tabs. Not tried on a Mac.

## D-030 An entry never changes, so words live beside it (2026-12-31, accepted)

P14-01 asks for a log that only grows, and also for one that lets go of a fact's words when the fact is forgotten. Taken together
they conflict, unless the words are never in the entry.

- **An entry holds a fact's id. Its words are a separate record, filed under the fact.** Forgetting removes that record and leaves
  every entry as it was written, which is also what the checksums of P14-01b need.
- **What is typed after a memory command or `/checkin` is not logged at all,** even when the command is refused. A slip like
  `/forget my divorce` has no fact to file the words under, so nothing could ever remove them.
- **Two entries for each command.** One is written before it runs. If that is all there is, it was cut off.
- **A command nobody typed needs its first entry.** Core Chat's own notes (`MYCELIUM_AUTO_CONSOLIDATE=1`) wait for a later turn when the
  log cannot be written. A typed command still runs, because the person is there to see what it did.
- **A click counts as typing.** Both are the person, and Spore's buttons send the same words a person would type.
- **Not logged:** attaching a scene, choosing a model, Morrie's questions and his answers in one piece, and moves in a story. None is a command, and
  each shows where it was done.

**Evidence:** a test types every command and presses every button in the four apps and finds one start and one outcome each, with
all earlier entries unchanged. A new route that changes something fails that test until it is listed. A process killed inside a command, and a real
Hub killed while gemma4:12b was taking notes, both show it as never finished after the restart. A forgotten fact's words are not in the
database file.

## D-031 The newest checksum lives outside the database (2026-12-31, accepted)

P14-01b asks that a changed log shows. Chaining each entry's checksum to the one before it catches a change in the middle. It cannot catch
lines cut from the end, or a log rebuilt from the start, because what is left still fits.

- **The newest checksum and line number are kept beside the config,** in `log-seals/`, and in each backup. Not in the database, which is
  the thing being checked.
- **It is written twice for each entry.** Before the entry is committed it names the new place and the old one, and afterwards only the new one.
  A power cut in between fits either way. At rest only one place is accepted, so losing even the last line shows.
- **A mismatch is written into the log before the next command.** Sealing the new line would otherwise vouch for whatever came before it.
  The note stays until a factory reset.
- **A fact's words are sealed with a salt that is erased along with them.** Without it, a guess at a forgotten fact could be tried against the
  checksum.
- **Words missing after a forgetting command that never finished are not called tampering.** The words go before the outcome is written, so a
  crash there is honest. The price is that someone could remove words from lines before such a crash unseen. The entries themselves stay covered.
- **It shows tampering and does not prevent it.** Someone who can change every file here can rebuild both. Signing with a key from the system
  keyring is a later option, and not worth its setup for one person's own computer yet.

**Evidence:** 24 ways of changing the log are each caught and named, among them editing, deleting, inserting, reordering, cutting off and
rebuilding. Forgetting, two programs sharing a database, a reset, a restore, and a process killed at five different moments raise nothing. A real Hub
whose databases were changed between two runs said which line in the terminal, on the page and in System Monitor. Checking 20,000 lines takes
about a quarter of a second.

## D-032 The model points, the code decides, and it is only a partial fix (2026-12-31, accepted)

P14-02 asks that a reply never claims what did not happen. A command is answered by the program before any model is called, so when a model's reply
says something was saved, deleted, timed, sent or run, it was not.

- **A message that is only such a request is not put to a model.** The program knows the answer and gives it.
- **The true line comes from the code,** never from the model, and says only what is always so.
- **The model says which sentences claim something, and the code decides what is cut.** Three counts showed that lists of phrases catch every wording they
  were built on and miss the next one. A denial, and a promise a chat can keep ("I'll keep it short"), stay whatever the model says.
- **A request only the model saw adds nothing unless there was a claim to cut,** because it sometimes sees a request where there is none.
- **Muscaria is left alone.** Its replies are fiction. **Spore has only the lists.**
- **Merged below its own bar.** The registered rule was at most 2 false claims left, and no ordinary reply changed. The fourth count left 8 and changed 1.
  Gordon chose to merge it as a partial fix. P14-02 stays open, and nothing may say that false claims are gone.

**Evidence:** four registered counts, each on new messages and both models, read by eye: 22 to 10, 8 to 3, 19 to 6, and 27 to 8. No added line was
untrue. The cost is about half a second on the Core Chat replies where the model is asked
([counts](TRUTH_OVER_COHESION_PLAN.md)).

## D-033 The program offers the command, and a click runs it (2027-01-01, accepted)

When a person asks Core Chat in plain words for something a command does, a slip under the reply offers that command (P14-03).

- **It stays on, as "Ask me".** It met every limit set before the count. **Tools > Suggest commands** turns it off.
- **The model fills in a form and the code decides.** A fact must be in the person's own words with no "not" dropped. Where the model's wording fails
  that, the person is asked to write the fact.
- **The reply comes first.** The page asks for the slip afterwards, so a slow or failed suggestion never holds up a reply.
- **`/forget all` is never offered,** and neither is `/cue`, because Core Chat does not listen for cue words.
- **This does not permit running a command without a click.** P14-04 needs its own, stricter limit and new messages.

**Evidence:** one registered run on 98 new messages. gemma4:12b offered the right command for 48 of 48 requests and Ministral 3 14B for 47. Each put one
button under a message that did not ask for one, out of 50. Neither named a fact for deletion when no single one was meant. Ministral said nothing under 4 of 6
requests to act outside the chat, so P14-02 stays open ([result](TRUTH_OVER_COHESION_PLAN.md#result-2027-01-01-both-models-met-every-limit)).
