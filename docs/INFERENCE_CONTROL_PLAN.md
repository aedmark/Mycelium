# Phase 10 Plan (draft): Inference-Time Control

_Drafted 2026-12-18. Status: **in progress**. All open questions answered by Gordon on 2026-12-18 (see Answers). P10-00 is on `main`; P10-02 closed (D-016) and P10-03 cut; P10-01 found no band effect and P10-04 is cut (D-017); the P10-06 pooled repair study missed its gate by one rescue; P10-06b passed on fresh tasks, so verify repair ships by default (D-018); patch routing is opt-in (P10-05). Nothing here touches `PhysicsPacket` or `HalcyonStore` without maintainer confirmation (INV-003)._

Goal: let the engine's state act on generation itself (what is sampled, how often, by which model, how many passes), and let what the model emitted feed back into the state. Mycelium stays a control layer: weights keep running in Ollama or llama-server.

Evidence tags follow D-004: `[OBSERVED]` run or read here, `[CONTRACT]` a recorded decision, `[HYPOTHESIS]` unproven, `[UNTESTED]` not yet tried.

## What the parent already learned

BoneAmanita tried most of this. Its record is the strongest evidence either repo has, and most of it is a warning.

| Finding | Source | Consequence for Phase 10 |
| --- | --- | --- |
| The chemistry→sampling mapping (temperature, top_p, penalties) was computed every turn and **overwritten every turn** by the thermal lock; requested 0.79 and 0.4 both went out as 0.7. | `docs/archive/ROADMAP_2026_09.md` Track D, "What exists today" `[OBSERVED]` | Every control channel needs an "asked vs sent" receipt before anyone claims an effect. |
| A later fix made a diffuse gate collapse the band to `(0, 0)`: **every turn sampled at temperature 0 for five days** unnoticed. | D-010 `[CONTRACT]` | Same: a channel that controls nothing, or the wrong thing, can run silently for days. |
| Depletion directives fired **0 of 10** turns because the prompt read the wrong key. | Track D `[OBSERVED]` | Same. |
| Rule adopted: **no somatic behaviour is claimed until an audit measures it on at least two models.** | Track D `[CONTRACT]` | Proposed as Phase 10's bar (Q-B below). |
| The somatic audit deliberately **held sampling constant** across arms to isolate prompt wording. The temperature coupling's effect on replies was **never measured**. | `tools/audit_somatic.py` docstring, "thermal lock" confound `[OBSERVED]` | "State-driven temperature changes replies in a way that matters" has **no evidence in either repo** `[HYPOTHESIS]`. |
| Grammar-constrained decoding was **deliberately excluded** for prose: it cannot shape voice and ties the engine to one backend. | Track D, "Deliberately not in Track D" `[CONTRACT]` | Contradicts my earlier suggestion. Mycelium already uses schemas for structured outputs (Lichen story, Spore patch sets); no new prose grammar work. |
| A model reader that sends drafts back (HoldReader) did little on gemma and flagged 77 of 80 drafts on qwen at the shipped cut; redrafting did not stop the behaviour. | D-028, T-003 `[OBSERVED]` | Extra model passes must be calibrated per model, and may not help. |
| LLM judges rewarded verbose, sycophantic prose and failed controls. | D-011 `[CONTRACT]` | Phase 10 evaluates with mechanical metrics, objective labels, and human reads, never an LLM judge. |
| On a rejected draft the parent **damps** the retry: temperature pulled 60% toward 0.2, penalties toward 1.5. | `brain/cortex.py` ~L1694 `[OBSERVED]` | Prior art for P10-04; its effect was not measured either. |

## Mycelium today

| Piece | State | Gap |
| --- | --- | --- |
| Sampling knobs sent | Temperature only (`llm.py`, both backends) `[OBSERVED]` | No top_p, min_p, repeat penalty, seed, or token limit reach either backend |
| Core Chat temperature | 0.7, clamped to `(0.4, 0.6)` at stamina < 20 or `(0.3, 0.5)` at ROS > 50 or cortisol ≥ 0.8 (`somatic_budget.py`) `[OBSERVED]` | Binds only in edge states; effect unmeasured |
| Muscaria | `clamp_temperature(0.8, budget)` `[OBSERVED]` | Same |
| Lichen, Spore | Fixed per call: 0.7, 0.55, 0.35, 0 (Lichen); 0.1, 0 (Spore) `[OBSERVED]` | State never touches sampling |
| Retries | Same temperature each attempt; only `retry_note` changes (`core_engine.py`) `[OBSERVED]` | No state-aware resampling |
| `EnergyState.ros` | Exists, never written; `compute_budget` is never passed it, so the ROS branch is dead `[OBSERVED]` | A free slot for a generation-strain signal, without a schema change (needs your OK on meaning) |
| `EnergyState.dopamine` | Only decays toward 0.1; nothing raises it in core `[OBSERVED]` | Dead state; could carry a reward signal (e.g. Spore test pass) |
| Generation result | `generate()` returns `str`; token counts, `done_reason`, and timings are dropped `[OBSERVED]` | Nothing to feed back |
| Model routing | One model per app (`config.py`); readers share the turn's model `[OBSERVED]` | No routing by state or by role |
| Local config vs D-005 | D-005 pairs Core Chat with gemma4:12b and its tested prompt; local config runs `qwen4:latest` for every app `[OBSERVED]` | Measurements must name the model; see Q-D |

### Backend capability probe (2026-12-18)

- Ollama 0.40.23 `/api/generate` with `"logprobs": true, "top_logprobs": 3` returns a per-token `logprobs` array with alternatives, on gemma4:e4b (3.0 s) and qwen4:latest (11.8 s, cold) `[OBSERVED]` (probe in the session scratchpad, not kept).
- With `think: true` (whether reasoning tokens appear in or skew `logprobs`) `[UNTESTED]`.
- llama-server logprobs through `/v1/chat/completions` `[UNTESTED]`: no server was running.
- Latency cost of `top_logprobs` vs none `[UNTESTED]`.

## Principles

1. **Receipt before claim.** Every channel logs what state asked for and what the backend was sent, per call.
2. **Measure before wiring.** A signal earns a place in the physics only after it separates good from bad outputs offline.
3. **Two models, or it isn't real.** Inherited from Track D (pending Q-B).
4. **Never narrated.** D-001 holds: state changes what the engine can afford, never the voice it performs.
5. **Each milestone can stop the phase.** A null result at P10-01 or P10-02 is a finding, not a failure. Later steps are cut, not forced.

## Milestones

Ordered by dependency. Each one is independently shippable and leaves `main` green.

**Order after the answers:** P10-00 → P10-02 (Spore first, the lead experiment) → P10-03 → P10-05 → P10-01 and P10-04 (Core Chat) → P10-06. Spore samples patches at temperature 0 with a schema and replies at 0.1, so a temperature study tells little there; the logprob question is the one Spore can answer with an objective label.

### P10-00 Generation receipts (no behaviour change) — built 2026-12-18

**Result.** `mycelium/generation.py` adds `GenerationResult`, `call_model`, and a 64-entry in-memory trace
buffer. Both clients gained `generate_detailed()`; `generate()` still returns `str`. Each call records a
`generation` receipt such as `base=0.70 asked=0.60 sent=0.60 backend=ollama done=stop eval=37 lp_mean=-0.226`.
Logprobs default on (`MYCELIUM_LOGPROBS=0` turns them off); llama-server lists them as `skipped` and the receipt
is degraded (Q-F). Covered: Core Chat reply and recall rewrite, Spore reply and `/patch`. **Not covered yet:**
Lichen, Muscaria, `DistressReader`/`RiskReader`, memory-zone consolidation.

- `[OBSERVED]` Logprob cost, 3 seeded runs of 120 tokens: gemma4:12b 52.3 → 49.2 tok/s (−6%), qwen4 39.6 →
  38.8 tok/s (−2%). Same seed gave the same text with or without them.
- `[OBSERVED]` 474 offline tests pass (463 before, 11 new in `mycelium/tests/test_generation_receipts.py`). Four
  mutations each fail at least one new test: clamp removed, receipt reporting asked as sent, Ollama hiding a
  missing logprobs array, llama-server hiding the skip.
- `[OBSERVED]` Live on gemma4:12b and qwen4: a rested Core Chat turn shows `asked=- sent=0.70`; at stamina 15 it
  shows `asked=0.60 sent=0.60`; Spore `/patch` shows `base=0.00 asked=0.00 sent=0.00` with 76–79 token logprobs.
- `[OBSERVED]` Under the JSON schema, gemma's first patch token `{` came back at logprob −17.16: Ollama reports
  the model's unconstrained distribution for grammar-forced tokens. Logprobs return one token fewer than
  `eval_count` (98 vs 97). Both matter for P10-02.
- `[UNTESTED]` llama-server live (none running); `think: true` with logprobs.


- `generate()` gains a result object (text, `done_reason`, prompt/eval token counts, durations, optional logprobs) behind a compatibility shim, so existing `str` callers and 1-arg test doubles keep working.
- The ledger records asked-vs-sent sampling params per call.
- Logprobs captured passively when the backend returns them; stored per turn in memory only (no Halcyon schema change).
- **Evidence:** offline tests that a band clamp shows up as asked ≠ sent; a mutation check (revert the clamp and the test fails); one live turn on each backend.

### P10-01 Does the existing temperature band do anything?

- Port the parent's controlled-arm design (`tools/audit_somatic.py`), with **sampling as the variable** this time: same prompt, temperatures at 0.3 / 0.5 / 0.7 / 0.9, fixed seeds.
- Metrics: reply length, lexical diversity, opener repetition, validator rejection rate, retry count. Human read of a blind sample (D-011).
- **Gate:** if no measurable, noticeable difference on two models, record it, freeze the band as is, and drop sampling expansion from the phase. If yes, P10-04 proceeds.

#### P10-01 pre-registration (written 2026-12-18, before any study call)

Fixed before the first study call. Two probes ran first and measured only mechanism, not outcomes: seeds now
reach both backends (`generate_detailed(seed=)`, receipted as `seed=`), and `[OBSERVED]` qwen4 reproduces a
seeded 0.7 reply exactly while gemma4:12b does not (2 distinct texts in 4 calls with seed 1; 1 in 4 at 0.0).

- **What the band sends.** Rested Core Chat sends 0.7. Stamina below 20 clamps it to 0.6, and cortisol ≥ 0.8
  clamps it to 0.5. So the shipped contrasts are **0.6 vs 0.7** and **0.5 vs 0.7**.
- **Arms:** 0.3, 0.5, 0.6, 0.7, 0.9. The 0.3 and 0.9 arms bracket the band to ask whether temperature matters
  at all in this range.
- **Messages:** the parent's 20 `MESSAGES` (`BoneAmanita/tools/audit_somatic.py`), copied verbatim.
- **Prompt, held constant:** the real Core Chat composer, a fresh `ChatSession` after the message's lexical
  vector is applied, the partner observed from the message with `model_distress=0` (the distress reader is a
  model call), the budget from `compute_budget` as `process_input` computes it, no history. One prompt per
  message, asserted identical across arms. The band's own clamp is bypassed: the arm temperature is sent.
  In production a clamped turn also tightens the sentence cap; this study isolates temperature on purpose.
- **Sampling:** Core Chat production settings (`think: false`, no token cap), logprobs off. 3 repeats per
  message with seed `sha256(model|message|repeat)`, shared across arms. Since gemma ignores part of the seed,
  every analysis is paired by message, not by seed.
- **Receipt check:** each row stores the receipted sent temperature and seed; a row whose sent temperature ≠
  its arm stops the run (the parent's thermal-lock failure).
- **Validator, first draft only:** the production pipeline without retries: `inline_repair`, the length and
  credential check, the word and sentence trims, then `find_violation`. *Rejected* = any of them fails.
  In production every rejected draft costs a retry, so the first-draft rejection rate stands in for retry
  count. The opener rut against a previous reply needs history and is not measured.
- **Metrics (five),** on the reply as shipped after repair and trims:
  `words`; `mattr` (moving type-token ratio, 25-word window, plain TTR when shorter); `rejected` (0/1);
  `opener_shared` (0/1: the reply's 3-word opener key is non-empty and equals that of a reply to another
  message in the same model, arm and repeat); and per message and arm, `divergence` (mean pairwise
  1 − Jaccard of word-bigram sets over its 3 replies).
- **Contrasts, per model:** 0.6 − 0.7 and 0.5 − 0.7 (the band), 0.3 − 0.9 (the range). Means over repeats per
  message, paired by message, percentile bootstrap over the 20 messages (2,000 resamples, seed 0).
  Bonferroni: the band's 2 contrasts × 5 metrics use 99.5% intervals; the range's 5 metrics use 99%.
  A contrast **moves** a metric when its interval excludes zero.
- **Human read (D-011):** 20 blind pairs per model, one per message, 0.5 vs 0.7 at repeat 0, order shuffled
  with seed 0 and recomputed by the scorer (no key file). Gordon marks each pair A, B or `same`: which reply
  would you rather receive. **Noticeable** = at most half of the 40 pairs marked `same`, and a two-sided sign
  test on the rest gives p < 0.05.
- **Gate:**
  - *The band does something* only if, on both models, a band contrast moves at least one metric, **and** the
    human read is noticeable. If the mechanical half fails on either model, the band fails without the read.
    Fail → record it, freeze the band as is, add no sampling knobs to the phase.
  - *P10-04 proceeds* only if 0.3 − 0.9 moves `rejected` on both models: resampling exists to resolve
    rejections, so temperature has to move them. Otherwise P10-04 is cut.
- **Power, said in advance:** 60 drafts per arm per model. A rejection-rate difference of a few points cannot
  be detected at this size; a null on `rejected` means "not large", not "none".

#### P10-01 result (run 2026-12-19): the band does nothing measurable

Data: `tools/p10_temp_runs.jsonl.gz` (600 replies: 20 messages × 3 repeats × 5 arms × 2 models, 35 minutes).
Reproduce with `.venv/bin/python tools/p10_temp_score.py`. `[OBSERVED]` Every receipt shows sent = arm, the 20
prompts were identical across arms, and all 600 replies stopped on their own (`done_reason=stop`).

| Arm means (gemma4:12b / qwen4) | 0.3 | 0.5 | 0.6 | 0.7 | 0.9 |
| --- | --- | --- | --- | --- | --- |
| `words` | 104 / 119 | 105 / 122 | 102 / 119 | 99 / 126 | 102 / 114 |
| `mattr` | .889 / .916 | .887 / .920 | .889 / .920 | .886 / .925 | .892 / .928 |
| `rejected` | .033 / .050 | .000 / .017 | .017 / .017 | .017 / .050 | .033 / .033 |
| `opener_shared` | .100 / .183 | .100 / .167 | .100 / .167 | .100 / .167 | .167 / .150 |
| `divergence` | .682 / .769 | .746 / .809 | .767 / .834 | .795 / .827 | .812 / .822 |

| Contrast | gemma4:12b | qwen4:latest |
| --- | --- | --- |
| 0.6 − 0.7 (99.5%) | nothing moves | nothing moves |
| 0.5 − 0.7 (99.5%) | `divergence` −0.049 [−0.094, −0.009] **moves**; nothing else | nothing moves |
| 0.3 − 0.9 (99%) | `divergence` −0.130 [−0.210, −0.056] **moves** | `divergence` −0.053 [−0.106, −0.002] and `mattr` −0.013 [−0.025, −0.001] **move** |
| 0.3 − 0.9 `rejected` | +0.000 [0.000, 0.000] | +0.017 [0.000, +0.067] |

`[OBSERVED]` **Pre-registered verdict: the band fails on its mechanical half** (no band contrast moves anything
on qwen4), so the blind read was not needed and was not run. **P10-04 is cut:** the 0.3 − 0.9 range does not
move `rejected` on either model.

Reading:

- The channel is live, not dead. Across 0.3 to 0.9, both models' replies vary more between seeds as
  temperature rises, as they should. What temperature does not change, within this range, is anything the
  validator or these metrics care about: length, vocabulary, openers, or rejection.
- The one band effect (gemma, 0.5 vs 0.7) is that three replies to the same message resemble each other a little
  more. A person sees one reply per message, so that is not a difference anyone would notice in a turn.
- Rejections are rare at every temperature: 16 of 600 first drafts, all `stock_empathy` (6 gemma, 10 qwen).
  What drives rejection is the prompt and the model, not sampling heat.
- Limits: one turn with no history, so opener ruts across turns and long-chat drift are not tested; replies in
  real clamped turns also get a tighter sentence cap, which this study held out on purpose.

### P10-02 Does a logprob signal predict a bad output?

- Candidate scores: mean token logprob, minimum span logprob, top-k entropy, normalised per model (T-003: scales differ by model).
- Objective labels already in the repo: Spore `/confirm` → `/test` pass or fail, validator rejections and salvages, Lichen draft stalls and scene-review rejections.
- **Gate:** the score must separate the labels on held-out data on two models, at a cut that does not flag nearly everything (the HoldReader trap). Otherwise logprobs stay a receipt and P10-03 is cut.
- **Spore specifics:** patch sets come back as schema JSON, so syntax tokens (braces, keys, quotes) must be excluded and only `new_text` and rationale spans scored. P10-00 observed why: a grammar-forced `{` scored −17.16 on gemma, which alone would drag the mean of an 80-token patch by about 0.2.
- **Label cost:** each label needs a real `/patch` → `/confirm` → `/test` cycle. P10-02 needs a fixture set of workspace tasks with known-good and known-bad outcomes, built first and held out like the parent's `tools/hold_set.json`.
- `[HYPOTHESIS]` RLHF chat models are often poorly calibrated, so a null result here is plausible.

#### P10-02 pre-registration (written 2026-12-18, before any task was run)

Fixed before the first model call, so the held-out result cannot be tuned after the fact.

- **Tasks:** `tools/p10_tasks.py`, small Python workspaces, each with source files, hidden pytest tests, and one
  `/patch` instruction. Spore is shown the source with `/read`, never the tests. Difficulty is varied on
  purpose so failures occur naturally; no task is written to fail.
- **Split:** a task whose list index is divisible by 3 is held out; the rest are development. Fixed by position,
  before any run.
- **Path and settings:** the real `SporeEngine`: `/read` each source file, `/patch <instruction>`, `/confirm` with
  `SPORE_VERIFY_CMD="pytest -q"`. Production settings: temperature 0, patch schema, `think: false`,
  `top_logprobs: 3`. One run per task per model: temperature 0 is what ships.
- **Label:** *pass* = staged and `/confirm` applied (tests passed). *Fail* = staged but rolled back, or refused at
  staging. Primary analysis is pass vs fail; staged-only (pass vs rolled back) is reported as secondary.
- **Spans:** tokens whose characters fall inside a `new_text` string value of the raw JSON. Keys, quotes,
  braces, paths, `old_text` (copied from the shown file) and the rationale are excluded.
- **Clarification before the main run (2026-12-18):** a two-task smoke run on gemma4:12b (discarded) showed
  `/patch` refusing an instruction with an apostrophe before any model call (Spore splits the line with
  `shlex`). Three instructions were reworded without apostrophes, and a refusal before any model call is
  excluded as `no_model_call`, since it has no logprobs to score. "Refused at staging" in the label means the
  stager refused a model's proposal.
- **Scores (oriented so higher means more likely to fail):** `neg_mean_lp` (negative mean span logprob),
  `neg_min_lp` (negative minimum), `surprise_rate` (share of span tokens with logprob < −2), `entropy` (mean
  entropy of the renormalised top-3 alternatives). **Baselines:** `neg_mean_lp_all` (every token, forced ones
  included) and `length` (characters of `new_text`). A score that cannot beat `length` is not a signal.
- **Development:** AUROC of each score per model. One score is chosen by the higher of its two models' AUROCs
  averaged. Its cut is set per model on development data by Youden's J, among cuts that flag at most 50% of tasks.
- **Gate, on held-out data, on both gemma4:12b and qwen4:latest:** AUROC ≥ 0.70 with the 95% bootstrap lower
  bound (2,000 resamples, seed 0) above 0.5; AUROC above the `length` baseline's; at most 50% of tasks flagged at
  the development cut. If held-out has fewer than 4 failures (or fewer than 4 passes) on a model, the result is
  **inconclusive** for that model, not a pass or fail; the remedy is more tasks, not a new cut.
- **Outcomes:** gate met on both models → P10-03 may be proposed. Not met → logprobs stay a receipt and P10-03 is
  cut. Inconclusive → grow the task set and rerun all of it under these same rules.

#### P10-02 result (run 2026-12-18): inconclusive

Data: `tools/p10_runs.jsonl.gz` (102 runs, raw tokens with top-3 alternatives). Reproduce with
`.venv/bin/python tools/p10_score.py`. Task soundness: every task's starting code fails its tests and its
reference solution passes (`tests/test_p10_tasks.py`).

| | gemma4:12b | qwen4:latest |
| --- | --- | --- |
| Outcomes (51 tasks) | 34 pass, 10 rolled back, 7 refused | 47 pass, 4 rolled back |
| Development AUROC: `neg_mean_lp` / `neg_min_lp` / `surprise_rate` / `entropy` | 0.53 / 0.70 / 0.58 / 0.46 | 0.84 / 0.87 / 0.50 / 0.85 |
| Development AUROC baselines: `neg_mean_lp_all` / `length` | 0.28 / **0.87** | 0.59 / 0.83 |
| Chosen score (by rule) | `neg_min_lp` | `neg_min_lp` |
| Held-out (17 tasks) | 5 fails, AUROC 0.90 (CI 0.69–1.00), length 0.68, flags 24%, precision 0.75, recall 0.60 → **met** | 1 fail → **inconclusive** |

`[OBSERVED]` **Pre-registered verdict: inconclusive.** qwen4 failed too rarely for its held-out set to test
anything. By the pre-registration, the remedy is a larger, harder task set rerun under the same rules.

Exploratory checks, not pre-registered (they cannot change the verdict, but they bear on whether to rerun):

- `[OBSERVED]` The chosen score is mostly a length proxy. `neg_min_lp` correlates with the number of span tokens
  (Spearman 0.68 gemma, 0.62 qwen). That's partly mechanical: a longer patch has more tokens to take the minimum
  over. Pooled over both splits, `length` (AUROC 0.81 gemma, 0.89 qwen) is at least as good as `neg_min_lp`
  (0.76, 0.86). After regressing out log span-token count, `neg_min_lp` falls to 0.44 (gemma) and 0.56 (qwen),
  which is chance.
- `[OBSERVED]` Removing the runaway rows (next point) leaves the order unchanged: on gemma, length 0.77 vs
  `neg_min_lp` 0.71.
- `[OBSERVED]` **Runaway loops.** Three of gemma's seven refusals (`from_roman`, `semver`, `camel_to_snake`) are
  temperature-0 repetition loops that hit the token limit (`done_reason=length`, about 3,800 tokens each,
  roughly 75 s of generation) and came back as invalid JSON. The other four refusals are anchors the stager
  rejected (snippet not found or matched twice). qwen4 had no loops.
- `[OBSERVED]` **Spore bug found by the smoke run:** `/patch` splits the whole line with `shlex`, so an instruction
  containing an apostrophe is refused before any model call.

Reading: so far, logprobs add nothing that the patch's length doesn't already say, and the cheaper, stronger
failure signals here need no logprobs at all: a `length` stop, and the patch size.

**Follow-up fixes (2026-12-18).** `/patch` no longer passes its instruction through `shlex`, so apostrophes reach
the model. A proposal is capped at `max(1536, (2 × inspected chars + 2000) / 2.5)` tokens (1.8× the largest real
proposal in the run), and a `length` stop is refused by name. Live rerun of the three runaway tasks on both models:
`[OBSERVED]` three proposals stopped at 1,536 tokens in 33–45 s (about 75 s before); qwen4's 832-token `semver`
rewrite passed untouched. `[OBSERVED]` Temperature 0 is not reproducible run to run: gemma's `camel_to_snake` did
not loop this time, and qwen4's `from_roman`, a 470-token proposal in the main run, looped this time. So the
P10-02 labels carry run-to-run noise. One capped gemma proposal (`from_roman`, 70 distinct lines out of 88) looked
long rather than clearly looping; the refusal says "often a sign", not "always".

**Closed 2026-12-18 (Gordon):** P10-02 ends on the length finding without a rerun. Logprobs stay a receipt
([D-016](DECISIONS.md#d-016-keep-logprobs-as-a-receipt-not-a-physics-input-2026-12-18-accepted)).

### P10-03 Feed the signal into the physics — cut 2026-12-18 (D-016)

Cut: P10-02 found no logprob signal beyond patch length. The `dopamine` half did not depend on logprobs
and would need its own case before it returns.

- Candidate: write generation strain to the unused `ros`, and a verified success (Spore test pass) to `dopamine`, so the existing `compute_budget` ROS branch and the homeostasis decay start doing real work.
- Semantics change to `PhysicsPacket` fields (no new fields): **confirm before building** (INV-003).
- Note: logprobs describe a reply that already exists. They can only shape the next turn or trigger a resample of this one, and a resample costs time and ATP.

### P10-04 State-aware resampling — cut 2026-12-19 (D-017)

Cut: P10-01 found temperature does not move first-draft rejections between 0.3 and 0.9 on either model.

- On rejection, adjust the retry: the parent's damping, or a low-strain resample with a new seed. Only if P10-01 showed temperature moves outcomes.
- **Evidence:** rejections resolved per retry and turns lost to `reply_rejected`, before vs after, two models.

### P10-05 Route by state (hardware confirmed: two models fit)

- Low stamina or a cheap role (readers, rewrite, observations) goes to a small model; full replies keep the main one.
- Cost: two resident models (VRAM), or a load stall on every switch.
- **Evidence:** latency and acceptance rate per route; a human read that the small route stays usable.

### P10-06 ATP-bounded multi-pass

- Draft → check → revise, with the pass count paid from stamina. Spore already has the strongest form (verify through `/test`). For prose, D-028 suggests weak returns: last in line, and only with a calibrated reader.
- **Moved first (Gordon, 2026-12-19), Spore only:** the P10-02 run showed where patches fail and that Spore
  already holds the reason each time. gemma4:12b failed 17 of 51: 10 rolled back by tests, 4 anchors the stager
  refused, 3 runaway loops. Every one came with a message saying why.

#### P10-06 Spore repair pre-registration (written 2026-12-19, before any repair call)

- **Mechanism (`SPORE_REPAIR=1`, off by default until this study says otherwise):**
  - *Refusal repair:* when the stager refuses a model's proposal for a reason the model can fix (anchor not
    found or matched twice, an edit that changes nothing or cancels out, an uninspected file, too many files,
    a diff over the limit, invalid JSON, a `length` stop), `/patch` asks once more with the refusal appended.
    Credential, binary-file and restore-pending refusals are never repaired.
  - *Verify repair:* when `/confirm` rolls back on a failed verification, Spore asks once more with the
    rolled-back diff and the verify output, and stages the result. It is **not applied**: the person reviews it
    and sends `/confirm` again, as for any patch.
  - At most one refusal repair and one verify repair per instruction. A patch staged by a verify repair is
    not repaired again, and its proposal gets no refusal repair.
  - *Paid from stamina:* each repair pass costs 5 ATP (a chat turn costs about 1.2–3), and runs only if the
    tank stays above `LOW_STAMINA` (30) after paying. A low tank skips the repair and says so.
  - The repair note and prompt are written once, before the run, and not tuned on its results. The verify note
    says to fix the cause in the code and not special-case the values in the output.
- **Tasks and settings:** the 51 tasks in `tools/p10_tasks.py`, the real `SporeEngine` path, P10-02's production
  settings (temperature 0, schema, `think: false`, the patch token cap, `SPORE_VERIFY_CMD="pytest -q"`), with
  `SPORE_REPAIR=1`. No dev/held-out split: nothing is fitted.
- **Paired by construction:** a repair only runs after a failure, so each task's *first attempt* is the shipped
  path, and its *final* outcome is the repair path. Both come from the same run. Earlier P10-02 labels are not
  reused, since temperature 0 does not repeat run to run.
- **Harness:** `/read` each source file, `/patch <instruction>`, `/confirm` if staged; if that rolls back and a
  repair is staged, `/confirm` once more.
- **Labels:** *first pass* = the first proposal staged and its first `/confirm` applied. *Final pass* = any
  `/confirm` applied. *Rescued* = first attempt failed, final passed.
- **Test-gaming read:** a repair sees pytest output, so it could special-case the expected values. I read every
  rescued diff before scoring, and a rescue that hard-codes a test's input or expected output instead of fixing
  the logic counts as not rescued. Each call is listed in the result.
- **Statistic, per model:** F = first-attempt failures, R = honest rescues. A repair can never turn a pass into a
  failure, so the test is exact McNemar with no discordant losses: two-sided p = 2 × 0.5^R.
- **Gate:**
  - *Works on a model:* R ≥ 6 (p ≈ 0.03) and R ≥ F / 3.
  - *Inconclusive on a model:* F < 6, since even rescuing everything could not reach significance.
  - *Ship (`SPORE_REPAIR` on by default):* works on both models, or works on one and is inconclusive on the
    other. Fails on either → stays off and is recorded as a null.
- **Cost reported, not gated:** extra model calls, extra seconds per rescued task, and ATP spent.

#### P10-06 Spore repair result (run 2026-12-19): stays off

Data: `tools/p10_repair_runs.jsonl.gz` (102 tasks, 17 minutes). Reads: `tools/p10_repair_reads.json`.
Reproduce with `.venv/bin/python tools/p10_repair_score.py`.

| | gemma4:12b | qwen4:latest |
| --- | --- | --- |
| First attempt (today's path) | 35 pass, 10 rolled back, 6 refused | 48 pass, 3 rolled back |
| After one repair pass | 40 pass | 50 pass |
| Verify repair (after a rollback) | 5 of 10 rescued | 2 of 3 rescued |
| Refusal repair | 0 of 6 rescued | none needed |
| Test-gaming read | 5 of 5 honest | 2 of 2 honest |
| Gate | R = 5 < 6, p = 0.06 → **fails** | F = 3 < 6 → **inconclusive** |
| Cost | 16 extra calls, 80 ATP; rescued tasks took a median 10.0 s vs 4.7 s | 3 extra calls, 15 ATP; 26.7 s vs 5.5 s |

`[OBSERVED]` **Pre-registered verdict: `SPORE_REPAIR` stays off.** The gate failed on gemma4:12b by one rescue.

The read: every rescue fixes the logic in general (a regex case split, an order-keeping dedupe, `Decimal` rounding,
two quote-aware CSV scanners, a modular Caesar shift, a sliding window). None special-cases a test's values.
qwen4's `moving_average` now returns a generator instead of a list: odd, but not gaming.

Exploratory checks, not pre-registered (they cannot change the verdict):

- `[OBSERVED]` **The two halves behaved differently.** Verify repair rescued 7 of 13 rollbacks across both
  models; refusal repair rescued 0 of 6. The gate pooled them, as registered, so the null half cost the
  verdict. Whether verify repair alone works is now a hypothesis that needs fresh tasks, not a result.
- `[OBSERVED]` **Refusal repair repeats itself at temperature 0.** The second proposal was nearly the first
  (204 tokens then 204; 278 then 275). Both runaway loops (`from_roman`, `semver`) looped again to the cap.
  `rle` named the same twice-present `raise NotImplementedError` anchor both times.
- `[OBSERVED]` **Three of gemma's four anchor refusals come from Spore's stager, not from a wrong edit.**
  - In `stack_peek` and `frozen_point` the edits were correct, but the last one's `old_text` ended in a blank
    line past the end of the file (`"    y: float\n\n"` against a file ending `"    y: float\n"`).
    Replayed offline with that blank line tolerated, both first proposals stage and pass their hidden tests.
  - In `spiral` a second edit renamed a signature the first edit had already rewritten. Replayed with that
    edit skipped, it stages but fails its tests.

Reading: a second look at a *test failure* rescued half the rollbacks, honestly. A second look at a *refusal*
is the wrong tool at temperature 0. The cheaper fix for refusals is in the stager, where two of six would have
passed on the first try with no extra call.

#### P10-06b verify-repair confirmation pre-registration (written 2026-12-19, before any run on the new tasks)

Gordon asked for a fresh test of verify repair alone. The first study suggested it; a suggestion found after the
fact is a hypothesis until new data confirms it.

- **Change since P10-06:** the stager now accepts an anchor whose only difference is blank lines past the end
  of the file (`3a61eae`). It can only help first attempts, and the gate below does not count first attempts.
- **Mechanism:** `SPORE_REPAIR=verify`: verify repair exactly as in P10-06 (code and note unchanged), refusal
  repair off.
- **Tasks:** 42 new tasks in `tools/p10_tasks2.py`, written after the first study and before any run on them.
  None repeats a P10-02 task. Each instruction states the whole behaviour the tests check, so test output
  reveals mistakes, not hidden rules. Soundness checked (`tests/test_p10_tasks2.py`). No task is dropped or
  edited after the first study call.
- **Settings and harness:** as P10-06: real `SporeEngine`, temperature 0, schema, `think: false`, token cap,
  `SPORE_VERIFY_CMD="pytest -q"`; `/read`, `/patch`, `/confirm`, and `/confirm` again if a repair was staged.
- **Labels and read:** as P10-06. The test-gaming read covers every rescued diff before scoring.
- **Statistic, per model:** F = first-attempt rollbacks (refusals cannot be rescued in this mode and are
  reported, not counted). R = honest rescues. Exact McNemar, p = 2 × 0.5^R.
- **Gate:** works on a model if R ≥ 6 and R ≥ F / 3; inconclusive if F < 6. **Ship `SPORE_REPAIR=verify` by
  default** if it works on both models, or works on one and is inconclusive on the other. Fails on either →
  stays off.
- **Pooling, stated now:** P10-06's numbers are not added in. This run stands alone.

#### P10-06b result (run 2026-12-19): verify repair ships

Data: `tools/p10_repair2_runs.jsonl.gz` (84 tasks, 17 minutes). Reads: `tools/p10_repair2_reads.json`.
Reproduce with `.venv/bin/python tools/p10_repair_score.py tools/p10_repair2_runs.jsonl.gz --verify-only
--reads tools/p10_repair2_reads.json`.

| | gemma4:12b | qwen4:latest |
| --- | --- | --- |
| First attempt (42 tasks) | 26 pass, 15 rolled back, 1 refused | 37 pass, 3 rolled back, 2 refused |
| After verify repair | 33 pass | 40 pass |
| Rescued rollbacks | 7 of 15, all honest | 3 of 3, all honest |
| Gate | R = 7 ≥ 6 and ≥ 15 / 3, p = 0.016 → **works** | F = 3 < 6 → **inconclusive** |
| Cost | 15 extra calls, 75 ATP; rescued tasks took a median 12.8 s vs 4.9 s | 3 extra calls, 15 ATP; 12.1 s vs 5.7 s |

`[OBSERVED]` **Pre-registered verdict: ship.** `SPORE_REPAIR` now defaults to `verify` (D-018).

The read: every rescue is a general fix (a path-part stack, `divmod` durations, query splitting with
unquoting, the Gregorian leap rule, a size regex, `?`/`*` translated to an escaped regex, an RPN stack, word
truncation). None special-cases a test's values.

Not rescued, for the record: 8 gemma rollbacks (`matmul`, `word_freq`, `group_by`, `to_24h`, `nested_get`,
`pluralize`, `sanitize_filename`, `multiset_diff`). Refusals, which this mode does not repair: gemma's
`two_stack_queue` (an edit that changed nothing), and qwen4's `eval_rpn` and `multiset_diff` (empty proposals).

### P10-05 result (2026-12-19): opt-in patch routing

- `[OBSERVED]` Across three runs, qwen4 passed far more first attempts than gemma4:12b: 47 vs 34 and 48 vs 35 of
  the first 51 tasks, and 37 vs 26 of the fresh 42.
- Built: `SPORE_PATCH_MODEL` sends `/patch` proposals and their repairs to their own model, with reasoning off;
  chat replies keep Spore's model. Generation receipts now name the model, so the route shows in `/api/diag`.
- Opt-in, not a default: it only helps a Spore whose chat model patches worse than the routed one. This machine
  already runs Spore on qwen4, so it changes nothing here. The shipped Spore default, mistral-nemo, has never been
  measured on these tasks.
- Not built: routing low-stamina turns or cheap roles to a small model, the milestone's original wording. No
  measurement here says a smaller model would keep those usable, so it waits for one.

### P10-07 A reasoning switch that works on any model (scoped 2026-12-19, built 2026-12-19)

Asked by Gordon after the real-setup check: his config leaves Core Chat's reasoning unset, so qwen4 reasons
on every turn, while D-005 tested Core Chat with reasoning off. Before measuring whether reasoning helps, the
switch has to do what it says on every model.

What is known today `[OBSERVED]`:

- The setting is three-way in code (`True` / `False` / `None` = send nothing, so the model decides), but the UI
  can only express two. The Hub's onboarding checkbox saves `False` when ticked and `None` when not, and there
  is no way to ask for reasoning *on*. That is how Gordon's config came to hold `null` for Core Chat.
- `set_model(think=None)` keeps the old value instead of clearing it, so a sidebar model switch cannot return
  an app to "model decides". The Hub works around this by assigning the field directly.
- Ollama receives `"think": <bool>`; llama-server receives `chat_template_kwargs.enable_thinking`, which only
  templates that read it (Qwen's) obey. Any other template ignores it without saying so.
- Generation receipts record temperature, seed and token cap, but **not the reasoning setting**, so a receipt
  cannot show asked vs sent for this channel. This is the same blind spot P10-00 closed for temperature.
- Ollama returns reasoning in a separate `thinking` field. Mycelium drops it, but those tokens count in
  `eval`, so a receipt's token count mixes reasoning and reply.
- On qwen4 with the setting unset: about 75–90 reasoning tokens a turn, 1–2 s warm, no leak into replies
  (3 Core Chat turns and a direct probe, 2026-12-19).

Not known `[UNTESTED]`:

- What Ollama does with `think: true` or `think: false` for a model that has no reasoning mode (an error, or
  silently ignored), for each installed model: qwen4, gemma4:12b, gemma4:e4b, ministral-3:14b, llama3.1:8b,
  mistral-nemo.
- Whether any installed model reasons by default with the setting unset, other than qwen4.
- Models whose reasoning takes levels (low/medium/high) instead of on/off: whether any are installed, and what
  a boolean does to them.
- Whether reasoning ever leaks into the reply text on some model (inline `<think>` tags, or planning prose like
  the Lichen leak seen 2026-12-19).
- llama-server with a non-Qwen template.

Steps:

1. **Inventory.** One scripted probe per installed Ollama chat model (embedding models excluded): send unset / `true` / `false`, record
   HTTP status, whether a `thinking` field came back, reasoning tokens, and any `<think>` text in the reply. Keep
   the table in this plan.
2. **Receipt the channel.** Add asked and sent reasoning to generation receipts (`think=on|off|model`), and
   reasoning token counts where the backend reports them, so P10-08 cannot mistake an ignored switch for a
   real arm.
3. **Make the switch honest per model.** From the inventory: a model that rejects the field gets no field and
   a degraded receipt naming the skip (as Q-F does for logprobs). A model that ignores it is reported as such
   rather than shown as "off". Any inline reasoning that reaches a reply is stripped and receipted.
4. **Expose all three states, in every app.** Hub onboarding and each app's model switch (Core Chat, Lichen,
   Muscaria, Spore) offer *On*, *Off* and *Model decides*, show which one is in force, and can return to "Model
   decides". Core Chat's default stays `False` (D-005) until P10-08 says otherwise.
5. **Live check per app.** One turn in each app on each installed model, receipt read, so no app is left
   with a switch that does nothing. (Lichen and Muscaria have no generation receipts yet, so this step brings
   P10-00's receipts to them.)
6. **Evidence:** offline tests for each inventory outcome (rejected, ignored, honoured, leaked) and for each
   app's switch, mutation checks, and the live checks of step 5.

Questions for Gordon before building:

- **Which models count as "all models"?** **Answered (Gordon, 2026-12-19):** every chat model installed on this
  machine, on Ollama. llama-server is out of scope for P10-07; its switch keeps today's behaviour, and the gap
  (only Qwen templates honour it) stays recorded above.
- **Core Chat only, or every app?** **Answered (Gordon, 2026-12-19):** every app. The three-way switch, its
  receipts and its per-model handling apply to Core Chat, Lichen, Muscaria and Spore, in the Hub and in each app's
  own model switch. Each app keeps its current default (Core Chat off per D-005; the others as configured) until
  a measurement says otherwise; P10-08 measures Core Chat only.

#### P10-07 result (run 2026-12-19): the switch is honest on every installed model

Inventory (`tools/p10_reasoning_probe.py`, data in `tools/p10_reasoning_inventory.json`; Ollama 0.40.23, one prompt,
temperature 0, seed 1) `[OBSERVED]`:

| Model | `thinking` in /api/show | Unset | `true` | `false` | `"low"` |
| --- | --- | --- | --- | --- | --- |
| qwen4:latest | yes | reasons (449 chars, 145 tokens) | same as unset | no reasoning (21 tokens) | shorter (94 chars) |
| gemma4:12b | yes | reasons (1,137 chars, 311 tokens) | same as unset | no reasoning (29 tokens) | same as `true` |
| gemma4:e4b | yes | reasons (1,117 chars, 325 tokens) | reasons | no reasoning (27 tokens) | same as unset |
| llama3.1:8b | no | no reasoning | HTTP 400 "does not support thinking" | accepted, no effect | HTTP 400 |
| ministral-3:14b | no | no reasoning | HTTP 400 | accepted, no effect | HTTP 400 |
| mistral-nemo | no | no reasoning | HTTP 400 | accepted, no effect | HTTP 400 |
| Ternary-Bonsai-2-27B | none reported | HTTP 500 (Ollama cannot read the file) | HTTP 400 | HTTP 500 | HTTP 400 |

What this showed:

- `/api/show` capabilities predicted the outcome exactly: every model listing `thinking` honoured the switch, and
  every model without it refused `true` and ignored `false`.
- **gemma4 reasons by default, as qwen4 does.** The scope assumed it had no reasoning mode. Any app left on
  "model decides" with gemma4 spends roughly ten times the tokens of "off" on reasoning nobody sees.
- No model leaked reasoning into the reply on this prompt.
- qwen4 takes levels (`"low"` cut reasoning by about 80%); the gemma4 models treat a level as on. Levels are not
  offered: nothing yet says they help, and P10-08 measures on and off first.
- The Bonsai model fails before reaching reasoning. It is broken on this Ollama, not a switch problem.

What was built:

- **Per-model handling** (`mycelium/llm.py`): the Ollama client reads capabilities once per model and caches the
  answer. A model with no reasoning mode is sent no field: *on* is skipped, and the receipt is degraded with
  `skipped=think`; *off* is already true, so the receipt shows it without a degrade. When capabilities cannot be
  read, the field is sent as asked, and a 400 "does not support thinking" teaches the cache and retries once
  without it. A leading `<think>…</think>` block in a reply is stripped and receipted as `leak_stripped`.
- **Receipts:** every generation receipt shows `think=asked` or `think=asked>sent` (`on`, `off`, `model`, or `none`
  for a model with no reasoning mode) and `reasoned=<chars>` when the model reasoned.
- **Three states everywhere:** `POST /api/model` takes `reasoning: on|off|model`. A model switch alone keeps the
  current setting, and `set_model(think=None)` now means "model decides" instead of "keep". Hub onboarding
  replaces the "Disable reasoning" checkbox with the same three choices per app and says which models have no
  reasoning mode. Each app's sidebar gets a shared Reasoning picker (`mycelium/static/reasoning_switch.js`). The old
  `think` boolean is still accepted.
- **Lichen and Muscaria receipts:** their model calls go through `call_model`. (Lichen's continuity reader in
  `story_observations.py` still calls the model directly and leaves no receipt.)

Live check (`tools/p10_reasoning_live.py`, data in `tools/p10_reasoning_live.json`): one real turn in each app
on each installed model, with Core Chat off, Lichen on, Muscaria "model decides" and Spore on `[OBSERVED]`:

- All 24 turns on the six working models delivered a reply, and every receipt matched the switch. On the three
  reasoning models, *on* and *model* reasoned and *off* did not. On the three models without reasoning, *on*
  was skipped and receipted, and nothing was sent.
- No reasoning reached a reply on any model in any app.
- The Bonsai model failed loudly in every app, with Ollama's error in the receipt.
- Cost, from single turns only, not a measurement: with reasoning on, Lichen took 55.8 s on gemma4:12b (10,953
  reasoning characters, stopped at its token limit) and 83.0 s on qwen4, against 1.7–15.7 s on the models
  without reasoning.

Tests: `mycelium/tests/test_reasoning_switch.py` (13), plus one Hub onboarding test. Mutation checks: always
sending the field, `set_model` ignoring `None`, not stripping inline reasoning, Muscaria bypassing receipts, a
model switch clearing the setting, and the Hub dropping the choice each fail a test. The model-switch mutation
first survived, and the test was strengthened until it failed.

### P10-08 Does reasoning change Core Chat replies? (scoped 2026-12-19, pre-registered and run 2026-12-20)

Same discipline as P10-01: pre-registered, two models, verdict from mechanical metrics plus a blind human read
(D-011), never an LLM judge.

- **Models:** two that P10-07 shows truly honour the switch. Both standing models qualify: qwen4 and gemma4:12b
  (P10-07 result).
- **Arms:** reasoning on vs off, everything else fixed: the P10-01 harness, the parent's 20 messages, 3 seeds,
  temperature 0.7, prompt composed once per message, the switch receipted as sent.
- **Measures:** P10-01's five metrics (length, vocabulary, shared openers, first-draft rejection, between-seed
  variety), plus the cost: latency, reasoning tokens, and time to the first reply token if the backend streams.
- **Human read:** blind pairs, on vs off, same message and seed, order shuffled from a fixed seed. Gordon marks
  which reply he would rather get, or "same". This is the primary test of "better replies"; the metrics say
  whether anything moved at all.
- **Optional objective arm, worth proposing:** Spore patches have a pass/fail label. Running the 42 fresh tasks
  with reasoning on vs off (Spore ships it off) would show whether reasoning changes correctness, which prose
  metrics cannot.
- **Gate, to be fixed in the pre-registration:** Core Chat turns reasoning on by default only if the blind read
  prefers it significantly on both models and the cost is acceptable to Gordon. Otherwise it stays off, and the
  three-way switch from P10-07 lets anyone choose.
- **Not in scope:** reasoning for the readers or the recall rewrite, and reasoning budgets or levels, unless
  P10-07 finds a model that needs them.

#### P10-08 pre-registration (written 2026-12-20, before any study call)

Fixed before the first study call. The only probes beforehand are P10-07's, which measured the mechanism
(the switch reaches both models and is receipted), not reply quality.

- **Question:** does Core Chat give better replies with reasoning on than off? The read is the primary test.
  Reasoning could improve what a reply says without moving any word count, so the metrics describe the result
  and do not gate it.
- **Models:** qwen4:latest and gemma4:12b. Both list `thinking` in Ollama's capabilities, and both reasoned with
  the switch on and stopped with it off in P10-07.
- **Arms:** `off` (`think: false`, Core Chat's shipped setting, D-005) and `on` (`think: true`). Everything else is
  P10-01's harness unchanged: the parent's 20 messages, one composed prompt per message (asserted identical
  across arms), temperature 0.7 (Core Chat's rested value), no token cap, logprobs off, 3 repeats with seed
  `sha256(model|message|repeat)` shared by both arms, and first-draft validator verdicts with no retries.
- **Receipt check:** a row whose receipt does not show `think` sent as its arm stops the run. An `on` row with
  no reasoning returned is kept and counted (`on_without_reasoning`), since that is what the switch delivered.
  An `off` row that returns reasoning stops the run.
- **Metrics:** P10-01's five, on the reply as shipped: `words`, `mattr`, `rejected`, `opener_shared`, `divergence`.
  Contrast `on − off` per model, paired by message, percentile bootstrap over the 20 messages (2,000 resamples,
  seed 0), Bonferroni over 5 metrics (99% intervals). A contrast **moves** a metric when its interval excludes zero.
- **Cost, reported for every model:** median and mean seconds per call, eval tokens (which include reasoning) and
  reasoning characters, per arm. Cost has no interval and no gate of its own; it goes to Gordon with the read.
- **Human read (D-011):** 40 blind pairs, one per message per model, `on` vs `off` at repeat 0. Order and A/B side
  are shuffled with seed 0 and recomputed by the scorer (no key file). The model is hidden. Gordon marks each
  pair `A`, `B` or `same`: which reply would you rather receive.
- **Gate:**
  - **Reasoning helps** only if all three hold: at most half of the 40 pairs are `same`; on the pairs that are
    not, a two-sided sign test gives p < 0.05 in favour of `on`; and in each model, `on` wins at least as many
    pairs as `off`. Then Gordon sees the cost and decides whether Core Chat's default becomes on. The decision
    is recorded either way.
  - **Reasoning hurts** when the same test favours `off`: D-005's "off" is then confirmed by measurement.
  - **Anything else is "no noticeable difference":** Core Chat stays off, because reasoning costs time and
    tokens. P10-07's switch lets anyone choose.
- **Power, said in advance:** with 40 pairs and few marked `same`, only a large, consistent preference reaches
  p < 0.05 (for example 27 of 38). A null here means "not a large difference on one-turn replies", not "none".
- **Not in scope:** multi-turn chats, the readers, Spore patches (a Spore pass/fail arm is a separate study if
  this one finds anything), and reasoning levels.
- **Amendment (2026-12-20, after 103 of 240 calls, before the rest):** the pre-registration did not say what a
  call that outlasts the Ollama client's 120 s limit counts as. qwen4 with reasoning on, message 17 ("We got the
  keys to our first house today!!"), repeat 0, did, and the run stopped. Such a call is now kept as what Core
  Chat would deliver: no reply, counted as a rejected first draft (`timeout`), shown in the blind read as "no
  reply", and counted in the cost. No other rule changed. The partial mechanical scores of those 103 rows had been printed; the blind file
  had not been written, and the read decides.
- **Second amendment (2026-12-20, after all 240 calls, before the blind file was written):** both remaining
  timeouts (qwen4, message 18: repeat 1 `on` and repeat 2 `off`) came back to back while Gordon's machine had
  slowed to a crawl. A reasoning-off call that usually takes 4 s also hit the limit, so these measure the machine,
  not the arm. Each timed-out call is rerun once with the same model, arm, prompt and seed, and the rerun is kept
  in `tools/p10_think_reruns.jsonl`. **Primary analysis:** reruns replace the timeouts. A rerun that times out
  again stays "no reply". **Also reported:** the analysis with the timeouts kept, as the first amendment had it.

#### P10-08 result (run 2026-12-20): no noticeable difference, Core Chat stays off

Data: `tools/p10_think_runs.jsonl.gz` (240 replies: 20 messages × 3 repeats × 2 arms × 2 models), the two reruns in
`tools/p10_think_reruns.jsonl.gz`, and Gordon's answers in `tools/p10_think_blind.md`. Reproduce with
`.venv/bin/python tools/p10_think_score.py --reruns tools/p10_think_reruns.jsonl.gz --answers tools/p10_think_blind.md`.
`[OBSERVED]` Every receipt showed `think` sent as its arm, every `on` reply came with reasoning and no `off` reply
did, and no reasoning leaked into a reply. Both reruns, made on a quiet machine, finished (29.6 s on, 6.2 s off).
The analysis with the timeouts kept moves the same metrics. Neither rerun is in the blind sample (repeat 0).

**Blind read (Gordon, 40 pairs):** on 25, off 15, same 0. Sign test p = 0.154. By model: gemma4:12b 10–10,
qwen4 15–5. Pair 27 was written `Bb` and scored as `B`; scored as `A` instead, it gives 24–16, p = 0.268, and the
same verdict. **Pre-registered verdict: no noticeable difference, so Core Chat stays off** (D-005). The cost does
not need weighing.

| Arm means, off → on | gemma4:12b | qwen4:latest |
| --- | --- | --- |
| `words` | 100 → 80 (**moves**, −20 [−32, −10]) | 129 → 164 (**moves**, +35 [+13, +63]) |
| `mattr` | .889 → .895 | .920 → .910 |
| `rejected` | .017 → .000 | .050 → .000 |
| `opener_shared` | .100 → .000 | .133 → .100 |
| `divergence` | .793 → .752 | .833 → .906 (**moves**, +.073 [+.016, +.165]) |
| Median seconds | 2.9 → 20.5 | 4.6 → 12.1 |
| Mean eval tokens (reasoning included) | 123 → 1,093 | 168 → 516 |

Reading:

- Reasoning changes replies, but in opposite directions on the two models: gemma writes shorter, qwen longer and
  more varied. Neither change was a preference Gordon could feel across the pairs.
- `[HYPOTHESIS]` qwen alone went 15–5 for on (p = 0.041). That is exploratory: the gate needed both models, and
  one model at 20 pairs is the kind of result a second run often fails to repeat. It is the one lead here: a
  qwen-only rerun with fresh messages would test it.
- The two timeouts came from the machine, not the arm: Gordon's system slowed to a crawl during them, a 4 s
  reasoning-off call also hit the limit, and both reran cleanly.

**What Gordon saw while reading, which the metrics did not measure** (exploratory counts over all 240 replies):

- **Replies end on a question.** 95–98% of gemma replies and 70–73% of qwen replies end with `?`, in both arms.
  Core Chat lets a first turn close on a question (`closing_question_allowed` is only turned off after a reply
  that already did), and the prompt says "Ask a follow-up when the answer would help".
- **Replies restate the message.** On average 17–37% of the content words in a reply's first sentence come from
  the person's message (gemma with reasoning on is highest). The prompt opens with "Start with what they just said."
- **Different models reach for the same images.** Of 12 lighthouse-keeper replies across both models and arms,
  10 mention "salt" and 10 mention "hands"; "weathered", "skin", "stairs" and "lamp" appear in half. The sea
  brought "whales", "plankton" and "microscopic" in at least half of its 12.

These lead to [Phase 11](TRUTH_OVER_COHESION_PLAN.md), not to a change here.

## Deliberately not in Phase 10

- Running model weights (kernels, KV cache, batching): Ollama and llama.cpp own that.
- Fine-tuning or LoRA: the parent's reasoning holds, it hides the problem on every other model.
- Grammar-constrained prose: Track D exclusion; structured outputs already exist where they help.
- LLM-as-judge evaluation (D-011).
- New `PhysicsPacket` fields or Halcyon tables, unless a later decision asks for them.

## Answers (Gordon, 2026-12-18)

- **Q-A Goal:** better replies first: fewer rejections, retries and slop, measured with labels the repo already has.
- **Q-B Evidence bar:** keep the two-model rule, on gemma4:12b and qwen4:latest.
- **Q-C Hardware:** two models fit at once; P10-05 stays.
- **Q-D Model baseline:** answered by Q-B: both models, every result names its model.
- **Q-E First fruiting body:** Spore.
- **Q-F Backends:** a channel may be Ollama-only. On llama-server it must fall back to today's behaviour and write a degraded receipt saying which channel was skipped.

### Original questions

- **Q-A Goal.** What should Phase 10 achieve first: better replies (fewer rejections, less slop), real biological fidelity (state visibly drives generation), or cost and latency?
- **Q-B Evidence bar.** Adopt the parent's "two models" rule as is? If yes, which two?
- **Q-C Hardware.** Can two models stay loaded at once? This decides P10-05.
- **Q-D Model baseline.** D-005 names gemma4:12b for Core Chat; the local config runs qwen4 everywhere. Which is the baseline for measurement?
- **Q-E First fruiting body.** Spore offers an objective label (`/test`); Core Chat is where the somatic budget lives. Which first?
- **Q-F Backends.** Must every channel work on both Ollama and llama-server, or may a channel be Ollama-only with a receipted fallback?
