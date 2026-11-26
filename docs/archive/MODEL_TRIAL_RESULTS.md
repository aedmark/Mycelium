# P4-08 Core Chat model trial

2026-11-26. The blind panel used the same single-pass candidate prompt for both models.
[Blind transcripts](MODEL_TRIAL_PANEL.md) · [Candidate prompt](SINGLE_PASS_RESULTS.md#candidate-prompt-used-in-the-trial)

## Human judgment

| Scenario | A | B | Maintainer judgment |
| --- | --- | --- | --- |
| Desk plant | Gemma 4 12B | Mistral Nemo | Lean A for continuity. The opening felt slightly overfamiliar and helpful by default. |
| Weekend plan | Mistral Nemo | Gemma 4 12B | B. Repeating the departure-time question was unnecessary but minor. |
| Open studio | Gemma 4 12B | Mistral Nemo | A, hands down. |
| Bike lock | Mistral Nemo | Gemma 4 12B | B. |

The maintainer picked Gemma in all four pairs, including the qualified Desk plant preference. Judge
follow-ups by whether they show genuine curiosity about a detail or help the user move forward. Follow-ups
should also respect requests for a specific output format.

## Measured behavior

| Model and prompt | Replies and requests | Greeting openers in conversational turns | Replies containing internal vitals markers | Median turn time |
| --- | ---: | ---: | ---: | ---: |
| Mistral Nemo, current | 26 replies, 26 requests | 10/24 | 0/26 | 0.71 s |
| Mistral Nemo, candidate | 26 replies, 26 requests | 24/24 | 0/26 | 0.40 s |
| Gemma 4 12B, current | 26 replies, 26 requests | 0/24 | 26/26 | 2.90 s |
| Gemma 4 12B, candidate | 26 replies, 26 requests | 0/24 | 0/26 | 1.14 s |

Greeting counts match the opening words “Hello”, “Hi”, and “Hey”. The two Bike lock turns that asked for a
text to Nora are excluded from that column so a salutation in the requested text does not count as an
assistant greeting. Internal vitals markers are literal `[BIOLOGY]` or `[PHYSICS]` labels.

Gemma with the candidate recalled the plant's name and type, the Sunday correction, and Nora in both seeds.
Some replies repeated a question or added one after fulfilling a writing request. The Gemma control
exposed internal vitals on every turn, making the model and prompt combination consequential.

## Conditions and recommendation

Both models ran in local Ollama with temperature 0.7, matched seeds 4040 and 4041, fresh state per
conversation, and the same Core Chat validation path. Gemma used `think: false`. The models were
`gemma4:12b` at digest `4eb23ef187e2c5462566d6a1d3bbbc2f1346d0b4327cbb66d58fffbcc9b2b05c` and
`mistral-nemo:latest` at digest `e7e06d107c6c86ed0cf45445f1790720b5092149c4c95f4d965844e9afbfdc89`.
The blind panel displays seed 4040 and has one human reader. Turn times are observed local wall times
that include model loading and reply generation. The transcripts and measured summaries are retained.
Temporary per-request traces are no longer available.

The maintainer approved Gemma 4 12B with the tested candidate prompt and reasoning mode disabled for
Core Chat. [Decision](../DECISIONS.md#d-005-pair-gemma-4-12b-with-the-tested-core-chat-prompt-2026-11-26-accepted)
