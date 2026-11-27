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
- [OBSERVED] A question with no answer in the transcript still scores, so an embedding read needs a floor that
  a lexical read does not. Across twenty-four absent-topic questions the highest score was 0.633, while the
  weakest genuine synonym hit was 0.650; four of the twenty-four also cleared the lexical scorer's weakest
  true hit of 0.569.
- [OBSERVED] Embedding eighteen turns took 869 ms and each question 7 ms at 768 dimensions. Keeping vectors
  across turns therefore means writing them beside the transcript, which is the second copy deletion would
  then have to chase.
- [JUDGMENT] The embedding closes the paraphrase gap, but on this battery the floor that would make it safe
  lies 0.017 from both a false positive and a true hit. That is too thin to change the engine, and it would
  trade a read that returns nothing for an absent question against a schema change and a model dependency.
  A later trial would need a larger calibration set or a rerank step first.

## Remainder

The offline suite covers what a transcript cannot: another chat does not supply the name, an attached
snapshot stays fictional context, restart keeps recall, and deletion removes the only copy. A cross-chat or
person-level memory would need a different owner and lifetime, so it stays out of scope until this read
shows value.
