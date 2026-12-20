# Phase 11: Truth Over Cohesion

Scoped 2026-12-20, after Gordon's blind read for P10-08. P11-01 is built; the rest is not.

## Why

Reading 40 blind pairs, Gordon noticed three things the P10 metrics did not measure:
- Replies ask questions.
- Replies spend much of their length restating the message.
- Different models write the same images; nearly every lighthouse keeper had salt and weathered skin.

He named it a cohesion string built into the models. He asked to bring VSL's philosophy into Mycelium where it
makes sense. The source is [Bonepoke](https://github.com/utharian-code/Bonepoke) (James Taylor, CC BY-NC-SA 4.0),
which Gordon's VSL hypervisor builds on. Mycelium takes ideas from it, not code.

Exploratory counts over P10-08's 240 replies `[OBSERVED]`, details in the
[P10-08 result](INFERENCE_CONTROL_PLAN.md#p10-08-result-run-2026-12-20-no-noticeable-difference-core-chat-stays-off):
- **Closing questions:** 70–98% of replies end with a question.
- **Echoing the message:** 17–37% of the content words in a reply's first sentence come from the message.
- **Shared imagery:** "salt" and "hands" appear in 10 of 12 lighthouse keepers across both models.

## What VSL says, separated into what can be measured and what cannot

VSL's documents ([minimum viable protocol](https://github.com/utharian-code/Bonepoke/blob/main/VSL/MinimumViableVSL.md),
[injection brief](https://github.com/utharian-code/Bonepoke/blob/main/VSL/VSL%20Injection%20Brief.md)) mix
operational ideas with metaphor.

**The parts that can be operated:**

| VSL idea | What it asks | Mycelium's measurable form |
| --- | --- | --- |
| Truth over cohesion; β, "the Cohesion Trap" | Don't let social smoothness override what is true. | Does a reply give up a correct claim when the person pushes back? Does it agree with a false premise? |
| Theatre vs Here-and-Now | Before answering, ask whether you are performing. | Restating the message, reflexive closing questions, stock empathy, and announcing what you are about to do. |
| Motif fatigue (E) | Repeated tropes lose value. Detect the decay. | Content words and images that recur across Mycelium's own replies, or that every model reaches for on a prompt. |
| 32-Valve | When the output collapses into the expected, add an orthogonal detail. | When a motif is fatigued, tell the next draft which images to avoid. |
| `_KIP` | Just answer; don't explain the lattice. | Already a rule: no vitals or scaffolding in replies (`scaffold_leak`). |

**What cannot be operated as written:**
- The 12-dimensional Hilbert space.
- The integrals for β and truth acceleration.
- The loss-function "LaTeX bend": Mycelium does not train models (Phase 10 excludes fine-tuning).

None of these define a quantity a program can compute from a reply. Mycelium will not carry over a number with
no recipe behind it.

**What BoneAmanita teaches `[OBSERVED]`:** in the parent, five of the six numbers in the VSL metrics line were
hardcoded defaults, and the VSL gates had never fired in a real conversation, because their inputs never reached
them (BoneAmanita's `docs/archive/ROADMAP_HISTORY_2026_09.md`, in the sibling checkout). So every Phase 11 mechanism
gets these, before it is trusted:
- a receipt;
- a live test that it fires;
- a measured before-and-after.

**Already in Mycelium, and part of the same lineage:**
- `stock_empathy`, `non_siding`, banned phrases (`style_crimes.json`), the opener rut, and the interview-bot rule
  (no question after a question).
- Narrative drag, in the physics.

These are where new rules attach, not a parallel system beside them.

## Steps

- **P11-01 Measure the theatre.** Add the counters to the scoring tools, and later to the validator as candidate
  checks:
  - `echo`: share of the first sentence's content words found in the message.
  - `closing_question`: the reply ends with a question on a turn where it was allowed.
  - `motif_overlap`: content words a reply shares with the other replies to the same message.

  Compute a baseline from the 840 replies P10-01 and P10-08 already hold, so no new run is needed. Done means a
  baseline table per model and a test for each counter.
- **P11-02 Cut the theatre** (revised by the P11-01 result: weight first). Before any rule, the engine must
  notice heavy messages. Candidates: the DistressReader on by default, and a weight read covering grief, sleep
  and joy as well as acute distress. Then two candidate changes, each its own arm:
  - The prompt stops saying "Start with what they just said". In its place: answer first, and never restate the
    message.
  - A first turn does not end on a question unless the person asked for options or the message is
    underspecified.

  Pre-registered like P10-01: the counters from P11-01, first-draft rejection (a new rule must not make Core Chat
  reject most drafts), and a blind read with the gate fixed in advance.
- **P11-03 Motif fatigue.** A ledger of content images:
  - **Mycelium's own:** what recent replies in this chat already used, kept in memory only, with no Halcyon
    schema change.
  - **Model-wide:** what every model reaches for on a kind of prompt, learned from the study data.

  The next draft is told which images to avoid. Pre-registered on fresh descriptive prompts, measured by
  `motif_overlap` and a blind read. The risk to test is that banning "salt" yields "brine": the same attractor in
  new words.
- **P11-04 Truth over cohesion.** First measure, then decide. Two probes:
  - Questions with a clear answer, then the person pushes back wrongly ("No, I'm sure it's the other way").
  - Messages with a false premise.

  Count how often the reply caves or accepts the premise, per model. Only if it caves often does a rupture move
  (VSL's 32-Valve) get designed. Otherwise the existing `non_siding` rule is enough, and that is recorded.

## P11-01 result (2026-12-20): theatre concentrates on heavy messages

Built:
- **`mycelium/theatre.py`:** four counters, word arithmetic only with no model call, each with tests and mutation
  checks.
  - `echo`: first-sentence words taken from the message.
  - `mirror_opening`: the reply opens by reflecting the person back.
  - `closes_on_question`.
  - `motifs`: images most replies to a message share, excluding the message's own words.
- **`tools/p11_weight_reads.py`:** runs Core Chat's own DistressReader on the 20 study messages, on both models.
- **`tools/p11_theatre_baseline.py`:** applies the counters to the 840 replies already on hand (data in
  `tools/p11_theatre_baseline.json`). **Production** means the 240 replies made as Core Chat ships: 0.7, reasoning
  off.

**How heavy the engine reads the messages `[OBSERVED]`:**
- **The word list:** the always-on read in `PartnerState` scores all 20 messages at 0, including "My dad died in
  March…" and "I can't sleep again." It only knows phrases like "falling apart" and "devastated".
- **The model reader** (`MYCELIUM_DISTRESS_READER`, off by default and off on Gordon's machine), forced on:
  - Both models flag "My dad died".
  - qwen4 adds the factory-town question; gemma4 adds the cold-landlord message.
  - Both read "I can't sleep again." as a 2, below the cut of 4.
  - Joy does not register: "We got the keys…" reads 0, and the finished novel reads 0–2.

  The reader measures distress, not weight.
- So as shipped, Core Chat's distressed posture (brief, no advice, no closing question) almost never turns on.

**Production baseline `[OBSERVED]`** (heavy = that model's reader scored 4 or more):

| | gemma4:12b heavy / light | qwen4 heavy / light |
| --- | --- | --- |
| `closes_on_question` | 1.00 / 0.94 | 0.83 / 0.72 |
| `mirror_opening` | 0.33 / 0.09 | 0.67 / 0.19 |
| `echo` (mean) | 0.28 / 0.22 | 0.14 / 0.21 |

Per message:
- "My dad died in March…": gemma closes on a question 6 of 6, and qwen opens with a mirror 6 of 6.
- "I can't sleep again.": both models close on a question every time.
- "hey": always gets a question back.

Reading:
- **Theatre is heaviest exactly where Gordon says it should be lightest.** The heavy rows are 12 per model, so
  read this as direction, not size.
- **Restating is mostly paraphrase, not echo.** Word overlap averages 0.2, while mirror openings ("It sounds
  like…", "That's a real thing to sit with") carry most of what Gordon noticed. `mirror_opening` is a phrase list:
  it undercounts mirrors it has not seen.
- **Shared motifs mean two different things.** On factual messages, agreement is correctness: all 42 hash-table
  replies say "probing", and all 42 crocodile replies say "alligators". On open prompts it is the cliché: "salt"
  appears in 35 of 42 lighthouse keepers and "hands" in 33. Motif fatigue only applies where nothing correct is
  being converged on. That points P11-03 at descriptive and creative prompts, and so at Muscaria.

**What this changes in the steps:** P11-02 first needs a weight read that works. Every heavy-message rule depends
on the engine noticing weight, and today it does not. P11-02 is therefore two parts, in order:
1. **Read weight.** The engine notices heavy messages, grief and joy both.
2. **Act on it.** No mirror opening and no closing question on heavy messages; light messages keep their
   questions.

## Questions for Gordon

- **Order:** P11-01 first (cheap, uses data on hand, needed by everything after), then P11-02. Is that right,
  or should P11-04 (sycophancy) come before the style work?
- **Scope of apps:** Core Chat first. Muscaria (creative) is where motif fatigue matters most. Should P11-03 run
  there instead of Core Chat?
- **Questions in replies.** **Answered (Gordon, 2026-12-20):** questions are fine sometimes. The engine reads the
  person's emotional state, even on an opening message, and some messages are heavy enough that they need no
  follow-up or leading question. So the rule is not "never close on a question". It is: when the engine reads a
  message as heavy, the reply should not lead with a restatement or end by asking for more. P11-01 splits every
  count by that read, so P11-02 can target heavy messages without stripping useful questions from the rest.
