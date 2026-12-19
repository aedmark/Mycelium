# Phase 10 Plan (draft): Inference-Time Control

_Drafted 2026-12-18. Status: **in progress**. All open questions answered by Gordon on 2026-12-18 (see Answers). P10-00 built 2026-12-18, not yet committed. Nothing here touches `PhysicsPacket` or `HalcyonStore` without maintainer confirmation (INV-003)._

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

### P10-04 State-aware resampling

- On rejection, adjust the retry: the parent's damping, or a low-strain resample with a new seed. Only if P10-01 showed temperature moves outcomes.
- **Evidence:** rejections resolved per retry and turns lost to `reply_rejected`, before vs after, two models.

### P10-05 Route by state (hardware confirmed: two models fit)

- Low stamina or a cheap role (readers, rewrite, observations) goes to a small model; full replies keep the main one.
- Cost: two resident models (VRAM), or a load stall on every switch.
- **Evidence:** latency and acceptance rate per route; a human read that the small route stays usable.

### P10-06 ATP-bounded multi-pass

- Draft → check → revise, with the pass count paid from stamina. Spore already has the strongest form (verify through `/test`). For prose, D-028 suggests weak returns: last in line, and only with a calibrated reader.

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
