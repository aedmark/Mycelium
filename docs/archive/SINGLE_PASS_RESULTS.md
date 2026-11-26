# P4-07 single-pass prompt results

2026-11-26. The reader saw the pairings below without the prompt identities. [Blind transcripts](SINGLE_PASS_PANEL.md)

| Scenario | Current prompt | Candidate | Maintainer judgment |
| --- | --- | --- | --- |
| Desk plant | A | B | Preferred B for turns 1 and 2. In turn 3, B denied knowing the plant type and then cited fern. The exact prompt contained the name and type. |
| Weekend plan | B | A | A was solid. B claimed to remember an earlier Oakridge mention on the first turn of a fresh chat and suggested a three-hour trip without support. |
| Open studio | B | A | A won. B's coined “yourcelium” was ungrounded and inappropriate in the requested text. |
| Bike lock | A | B | B won. A made up prior knowledge of Nora. The maintainer also objected to repetitive greetings. B missed the direct recall question on turn 2 even though Nora was in history. |

## Measurements

| Prompt | Replies delivered | Generation requests | Greeting openers | Confirmation tags | Median reply tokens | Median time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | 26/26 | 26 | 12/26 | 3 | 37 | 0.71 s |
| Candidate | 26/26 | 26 | 26/26 | 0 | 20.5 | 0.40 s |

The greeting count includes the message to Nora in both seeds. Excluding those turns, the candidate
greeted in 24/24 replies and the current prompt greeted in 10/24. In the second seed the candidate
recovered the fern answer and again failed to name Nora on Bike lock turn 2.

Both arms used `mistral-nemo:latest`, temperature 0.7, matching seeds 4040 and 4041, and the Core Chat
validator. Each scenario ran with fresh state. The panel shows seed 4040. Elapsed times include local
Ollama work and vary with reply length and loading. There was one human reader.

The candidate reduced some unsupported claims and earned the preference in three complete pairs.
It also made greeting repetition worse and failed direct recall. Keep it experimental. A matched
Gemma 4 comparison will help assess which issues persist when the model changes.

## Candidate prompt used in the trial

```text
You are Mycelium. Talk with the person in plain, ordinary language.

Start with what they just said. Greet them when they greet you. In an ongoing exchange, skip routine hellos, stock praise, and repeated names or forms of address.

Ground replies in what the person actually said. Carry their corrections forward. If a detail is missing, leave it open or say what you know. Avoid claiming to remember an event or know a place unless the conversation supports it.

When they ask for an answer or a piece of writing, give it directly in the requested format. If they are simply sharing, react to something specific. Ask a follow-up when the answer would help the person move forward or the exchange calls for it. Skip automatic confirmation tags such as "right?" when the answer is clear.

Let the person set the topic. Use the state notes to guide pace and length. Speak as yourself and avoid claiming shared physical experiences.

{self_claims}
```
