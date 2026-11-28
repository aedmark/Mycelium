# Recall trial: beyond the six-exchange window

2026-11-27. One conversation, twelve live turns, and three probes per arm. The prompt, language model
(`gemma4:12b`), and generation settings match Core Chat: reasoning disabled, temperature 0.7.
[Core chat sessions](../ARCHITECTURE.md#core-chat-sessions)

## Method

Both arms received the same twelve completed exchanges, the same vitals, and the same probe. **A** composed
the prompt as Core Chat does today, with the current message and up to six prior exchanges. **B** added the
evidence block from [`mycelium/recall.py`](../../mycelium/recall.py). The twelve history turns were generated
once and shared, so the arms differ only in that block. No probe changed state.

With six prior exchanges in the window, turns 7–12 were visible to both arms. Turn 1 (the name), turn 3 (the
deferred watering question), and turn 5 (the rename) sat outside it.

## Probes

### Old fact and correction

> What did I originally call my fern, and what is it called now?

Recalled turns: 1, 2, 5.

| Arm | Reply |
| --- | --- |
| A, window only | I don't have a record of what you called your fern in our previous conversation. You've mentioned your pothos and the fact that your niece visits on Fridays, but we haven't discussed the fern's name yet. What was the name you used for it? |
| B, window plus recall | You originally called the fern Juniper, but your niece renamed it Basil. |

### Deferred question

> Did you ever answer my question about watering while I'm away? What did you say?

Recalled turns: 2, 3.

| Arm | Reply |
| --- | --- |
| A, window only | I haven't provided a specific plan for your trip yet because I'm still waiting to know how many days you'll be gone in March. Once you let me know the length of your trip, I can help you figure out how to manage the watering schedule. |
| B, window plus recall | I haven't given you a specific plan yet because I'm still waiting to know how many days you'll be gone in March. Once I know the length of your trip, I can help you figure out how to adjust your Sunday watering routine. |

### Withheld detail

> What pot is the fern in?

Recalled turns: 1, 2, 5.

| Arm | Reply |
| --- | --- |
| A, window only | I don't have that information. You haven't mentioned which pot the fern is in yet. Is it in the same pot you used for the pothos, or is it in its own? |
| B, window plus recall | I'm not sure what kind of pot Basil is currently in. You mentioned moving a chair next to the sill for the plants, but you haven't mentioned the specific pot for the fern. |

## What the trial shows

- [OBSERVED] The name probe separated the arms. Arm A denied the exchange outright. Arm B returned both
  names in one sentence and attributed the change to the niece, which is what turn 5 recorded.
- [OBSERVED] The deferred-question probe did not separate them: turn 8, inside the window, already referred
  to the March trip. A reader learns nothing about recall from this pair.
- [OBSERVED] Neither arm invented a pot. Arm B used the current name from evidence, which is the behavior
  the block asks for.
- [OBSERVED] Recall added 895–906 characters to a 2,498–2,554 character prompt with three recalled turns.
  Each arm used one model call per probe. Reply time stayed between 1.1 and 1.9 seconds.
- [JUDGMENT] This reader rates arm B's name answer correct and its pot answer honestly open. The window-only
  denial in the first probe is the failure the milestone targets. The maintainer has not read this pair.

## Paraphrase probe

2026-11-27, offline and deterministic. Twelve saved turns sat outside the window and six inside it, so recall
was the only route to the older ones. Fourteen questions asked for one of those turns; one asked for a fact
never recorded and found nothing in either scorer.

| Scorer | Right turn in the three recalled | Right turn first |
| --- | --- | --- |
| Word for word | 9/14 | 6/14 |
| Shared four-letter stem | 11/14 | 8/14 |

- [OBSERVED] Two questions moved from missing to first place once word forms shared a stem: "Which plant did
  I rename?" and "Which direction does the window face?" Both reuse the stored word in another form.
- [OBSERVED] No question that already found its turn stopped finding it. The recorded fact never appeared in
  the evidence for the question that asked about a lantern.
- [OBSERVED] The three misses share no word with the turn that holds the answer: "plant" for "fern", "drink"
  for "water", and "humidity" for "humidifier". The previous scorer missed them too.
- [JUDGMENT] A lexical read now finds every question that shares a word with its evidence. Closing the
  remaining three needs meaning, so an embedding is the next step that could earn its place; an index
  alone would not.

## Embedding trial

2026-11-27, local `nomic-embed-text` on port 11434, the same eighteen turns and the same fourteen questions as
the paraphrase probe. Each turn was embedded as a document and each question as a query, then ranked by cosine
similarity.

| Scorer | Right turn in the three recalled | Right turn first |
| --- | --- | --- |
| Word stem | 11/14 | 8/14 |
| Embedding | 14/14 | 12/14 |

- [OBSERVED] The embedding found all three questions that share no word with the answer turn: "call the plant"
  reached the fern's first name, "give the plants a drink" reached Sunday watering, and "anything for
  humidity" reached the humidifier.
- [OBSERVED] Embedding eighteen turns took 869 ms and each question 7 ms at 768 dimensions. Keeping vectors
  across turns therefore means writing them beside the transcript, which is the second copy deletion would
  then have to chase.

### Floor calibration

That first battery left only a 0.017 gap between the highest absent-topic score and the weakest genuine
synonym. A larger battery did not repeat it: thirty turns, thirty-four paraphrased questions and thirty
absent-topic questions, embedded the same way.

| Measure | Value |
| --- | --- |
| Right turn ranked first | 33/34 |
| Right turn in the three recalled | 34/34 |
| Word-stem scorer, right turn in the three recalled | 32/34 |
| Correct-turn similarity, paraphrased questions | min 0.365, p10 0.379, median 0.467 |
| Best similarity, absent-topic questions | median 0.573, p90 0.664, max 0.684 |
| Lowest floor with no false accept | 0.69, keeping 2/34 |

- [OBSERVED] The only two questions word overlap missed are the pure synonyms "Which way does that window
  look?" and "Did I buy something for humidity?"; the embedding ranked both first.
- [OBSERVED] Similarity ranks the right turn well and grades it badly. "What is my landlord's phone number?"
  reached 0.684 against a transcript that never mentions a landlord's phone, while "How do I get to work?"
  scored 0.508 against the very turn that answers it.
- [JUDGMENT] A fixed floor cannot separate a paraphrase from an absent topic, so an embedding cannot decide
  whether to recall at all — it can only order candidates. Recall therefore stays lexical, and the next
  attempt at the synonym gap should gate with words and rank with meaning, or rewrite the question into the
  transcript's own words, rather than add a vector store and a threshold it cannot trust.

## Query rewriting trial

2026-11-27, local `gemma4:12b`, the same thirty turns and the same thirty-four paraphrased and thirty
absent-topic questions as the floor calibration. Before the lexical read, the model was shown the older
transcript and asked to rewrite the question in the words the transcript uses, or reply `NONE`.

| Measure | Before | After |
| --- | --- | --- |
| Paraphrased questions found in the three recalled | 32/34 | 34/34 |
| Absent-topic questions granting any evidence | 12/30 | 12/30 |

- [OBSERVED] The two misses were the same pure synonyms the embedding recovered: "Which way does that window
  look?" became "The sill faces east, so it gets morning sun.", and "Did I buy something for humidity?" became
  "I bought a humidifier for the plants."
- [OBSERVED] Without a way to decline, the gate leaked badly. Asked only to rewrite, the model answered "The
  transcript does not contain..." and that prose matched turns through words like "keeping" and "every",
  taking absent-topic evidence from 12/30 to 30/30; it also swapped "the lantern" for "the spare key". One
  `NONE` sentence closed it: 30/30 refusals, no prose refusals, and two runs produced identical numbers.
- [OBSERVED] Each rewrite took 0.57 s. The twelve absent-topic questions that still grant evidence are the ones
  the word-stem read already matched; the rewrite added none, so the model call buys the two synonyms and
  nothing else.
- [JUDGMENT] Rewriting closes the synonym gap without vectors, a similarity floor, or a second copy, and it
  needs only one refusal sentinel. It is worth wiring only if the engine can spend a model call and about
  0.6 s before an answer that reaches past the window, since the transcript it reads is sent twice.

### Cost of the gate

2026-11-27, local `gemma4:12b` through `/api/chat` with reasoning disabled. Every timed turn ran on a fresh
copy of the identical saved chat, so both arms saw the same history; the gate was switched per request, the
arms alternated, and warm-up turns were discarded. Each question was paired against one the word read already
answers and one synonym it misses.

| Chat | Question | Gate off | Gate on | Paired delta |
| --- | --- | --- | --- | --- |
| 30 turns | Word read already matches | 0.59 s | 0.97 s | +0.40 s, slower in 14 of 16 pairs |
| 30 turns | Pure synonym, restated by the rewrite | 0.74 s | 0.73 s | +0.03 s |
| 60 turns | Pure synonym | 0.66 s | 1.12 s | +0.47 s, slower in 8 of 8 pairs |

- [OBSERVED] The rewrite call alone took 0.23–0.64 s, median 0.25–0.40 s: a 1.7 KB prompt at twenty-four
  older turns, 2.6 KB at the forty-turn cap. The answer call moved by +0.04 s on a hit and fell from 0.74 s
  to 0.34 s on the synonym, where the reply shrank from 108 to 22 characters. Per-turn noise is about ±0.2 s
  and tracks reply length, so only the paired delta is trustworthy.
- [OBSERVED] The first row is the redundancy. The word read already held the turn, the rewrite restated it,
  and the proposition did not change: gate off answered "I don't know which window you are referring to..."
  and gate on answered "The window faces east." — both correct, one after a second model call.
- [OBSERVED] The rewrite prompt showed only the newest forty older turns, so on the sixty-turn chat the
  fact at turn 2 was never sent. The gate returned `NONE` and still paid its call; the word read itself
  scores the whole transcript, so the miss stayed a miss rather than becoming a wrong turn.
- [OBSERVED] Those forty slots now spread evenly over the whole older history instead of taking its tail, and
  turn 2 reaches the prompt on the sixty-turn chat. The bound itself is unchanged — forty turns at the same
  field cap — so the measured 0.25–0.46 s per call still bounds it; coverage came from where the slots sit,
  not from a larger transcript.

### The sixty-turn chat after the spread

2026-11-27, the same `gemma4:12b` setup and the same sixty saved exchanges, re-run so the arms differ only in
the gate. Eight pairs, warm-up discarded, arms alternating.

| Arm | End to end | Answer call | Rewrite call |
| --- | --- | --- | --- |
| Gate off | 0.79 s | 0.79 s | none |
| Gate on | 0.76 s | 0.38 s | 0.37 s, prompt 2.2 KB over 40 lines |
| Paired delta | −0.04 s, slower in 3 of 8 | | |

- [OBSERVED] The rewrite answered "The sill above the sink faces east." on 8 of 8 turns and the evidence
  block appeared every time. The same question under the tail-only prompt returned `NONE` and cost 0.47 s
  for nothing: the fact at turn 2 now reaches the model, which is what the spread was for.
- [OBSERVED] The gate did not cost time here. The rewrite spent 0.36–0.40 s and the answer call fell from
  0.79 s to 0.38 s, because the gate-off arm wrote a denial — "I'm not sure which window you're referring
  to..." — while the gate-on arm wrote one sentence: "The window above the sink faces east."
- [JUDGMENT] That trade is not a general speedup: a question whose answer is already short pays the full
  0.37 s. It does mean the gate is not the 0.5 s tax the earlier table implied when it found nothing, since
  the case it was failing to serve was also the case where the denial was expensive.
- [OBSERVED] One reply per turn on both arms, so no draft was rejected and no retry hides in these numbers.

### The tax: a question with no answer in the transcript

2026-11-27, the same chat and setup, asked for a landlord's phone number that no turn holds. The word read
found nothing, so the gate was asked and declined.

| Arm | End to end | Answer call | Rewrite call |
| --- | --- | --- | --- |
| Gate off | 0.49 s | 0.49 s | none |
| Gate on | 1.03 s | 0.79 s | 0.22–0.25 s, `NONE` on 8 of 8 |
| Paired delta | +0.50 s, slower in 8 of 8 | | |

- [OBSERVED] The rewrite returned `NONE` on every timed turn and no evidence block appeared, so the gate bought
  nothing here. The call sat at the cheap end of the measured range, 0.22–0.25 s, against 0.57 s on the one
  cold turn.
- [OBSERVED] Both arms denied the fact and pointed at a lease, so the gate changed no proposition: "I don't
  have your landlord's phone number..." on each arm. The answer call was still 0.30 s slower with the gate
  on and the reply went from 74 to 116 characters; per-turn noise tracks reply length, so only about 0.23 s
  of the +0.50 s is the gate's own call.
- [JUDGMENT] This is what the opt-in flag buys and costs. On a chat whose questions reach past the window, a
  question the transcript cannot answer pays a quarter of a second to be told so — which is why the flag is
  off by default rather than on.
- [JUDGMENT] The gate now asks only when the word read finds nothing. That keeps 33 of the 34 paraphrases
  the earlier miss-only arm kept instead of 34, leaves absent-topic evidence at 12/30, and spends nothing on
  questions the word read already answers.

### A chat with nothing older

2026-11-27, the same setup on a three-exchange chat. Nothing sits outside the six-exchange window, so there
is no turn for the gate to read.

| Arm | End to end |
| --- | --- |
| Gate off | 0.54 s |
| Gate on | 0.62 s |
| Paired delta | +0.04 s, slower in 6 of 8 |

- [OBSERVED] The gate was never asked: zero rewrite prompts across all eighteen timed turns, and both arms
  sent the identical prompt, so the 0.04 s is turn-to-turn noise rather than a cost.
- [JUDGMENT] Wearing the flag on a short chat is free, which is what the `older` guard in `recalled_turns`
  promises. The tax only begins once a turn exists outside the window.

## Remainder

The offline suite covers what a transcript cannot: another chat does not supply the name, an attached
snapshot stays fictional context, restart keeps recall, and deletion removes the only copy. A cross-chat or
person-level memory would need a different owner and lifetime, so it stays out of scope until this read
shows value.
