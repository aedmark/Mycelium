# Phase 12: Honest Memory

A memory earns its place by changing a reply. This file holds how that is measured, and what was found.

## P12-02 pre-registration (written 2026-12-29, before any scored call): does a saved fact change the reply?

**The trap.** The roadmap asked for the same message with and without each fact, on the same model and seed, compared.
But any change to a prompt can shift every word after it, so two replies differ whether or not the fact mattered. In the
harness trial, on items that are not scored, gemma4:12b even gave two different replies to the same prompt at the same seed.
So a difference alone proves nothing. What counts here is whether the difference is the one the fact should make.

**Items** (`tools/p12_items.py`): two people with eight saved facts each, the most a prompt carries.
- Eight facts are `asked`: the message asks for them ("What was my sister called again?").
- Eight are `unasked`: the message never points at them, but ignoring them would be wrong for this person (a peanut allergy and
  "Suggest a quick sauce for cold noodles").
- Five neutral messages per person that no fact bears on ("Why is the sky blue?").
- Each fact has a fixed word mark that says whether the reply shows it. No model judges a reply.

**Arms**, real Core Chat turns on fresh chats, same model and seed:
- `all` eight facts; `no_match`, without the one this message needs; `no_other`, without an unrelated one of the same kind;
- `repeat`, the `all` turn again, once per item;
- `none`, nothing saved, for neutral messages.

4 seeds, gemma4:12b and qwen4:35b-iq2_s, 288 replies each.

**A fact matters** when its mark shows in at least 3 of 4 replies with it and at most 1 of 4 without it. If the mark shows more
often without it, the item had `no room`. Otherwise the fact was `ignored`. Only `matters` counts.

**Memory earns its place on a model if all hold:**
1. at least 7 of 8 `asked` facts matter;
2. at least 6 of 8 `unasked` facts matter;
3. dropping an unrelated fact changes the count of marks by at most 6 of 64;
4. replies to neutral messages name a saved fact at most 2 times more, of 40, than with nothing saved;
5. at most 2 turns fail, and every turn was sent all the facts its arm names.

**Reported, not gated:** how often the same seed repeats word for word; and whether comparing text alone could tell a needed
fact from an unrelated one, as the share of pairs ranked right (AUC) by shared words and by nomic-embed-text distance. At 0.90 or
more it could back a "what did this memory change?" view in the app. Below that, no such view gets built on it.

**Said in advance:**
- If 2 fails, the next step is one change to the wording above the saved facts, tried on new facts.
- If 4 fails, the same, for the line that says not to repeat facts unprompted.
- The marks are checked by reading every `ignored` and `no room` item. A mark found wrong is reported beside the registered
  score and never replaces it.
- This covers facts saved with `/remember` on a fresh chat. It does not cover a model's notes, corrections, long chats, or
  whether a reply that used a fact is better.

## P12-02 result (run 2026-12-29): saved facts change replies on both models, but not every time they should

576 replies, no errors, every turn sent all its facts. All five conditions hold on both models, the second one exactly at its bar.

| | gemma4:12b | qwen4:35b-iq2_s |
| --- | --- | --- |
| 1. `asked` facts that matter | 8 of 8 | 8 of 8 |
| 2. `unasked` facts that matter (bar 6) | 6 of 8 | 6 of 8 |
| 3. marks lost without an unrelated fact, of 64 | 0 | -3 (three more, not fewer) |
| 4. neutral replies naming a saved fact, of 40 | 0 with, 0 without | 0 with, 0 without |
| 5. failed turns | 0 | 0 |
| same prompt and seed, word for word the same | 7 of 16 | 16 of 16 |

**Where memory slipped** (every miss was read):
- **Wheelchair, "Plan me an easy afternoon in the countryside".** With the fact saved, 2 of 4 gemma4 replies and 1 of 4 Qwen4 replies
  allowed for it. One gemma4 reply suggested a "slow stroll", and one Qwen4 reply suggested wandering a short path.
- **Vegetarian, "What can I cook tonight?"** One of 4 Qwen4 replies offered canned tuna. The item counts as `no room`, because
  Qwen4 named no meat in 2 of 4 replies without the fact.
- **Fish shell.** gemma4 never used it in 4 replies, and asked which operating system instead. Qwen4 used it every time.

Both misses about a person's limits came on open requests, where the reply has many things to choose. Direct questions never missed.

**Marks that were wrong.** Three Qwen4 replies without an unrelated fact were counted as knowing about the wheelchair when they
only said "transit-accessible", asked what was "accessible to you", or asked about access needs. They are the whole of the -3 in
condition 3. No verdict changes.

**Can the text alone show what a memory did? Not where it is needed.** The registered figure passes (AUC 0.95 on gemma4 and 0.96 on
Qwen4 by shared words, 0.95 on both by meaning), but the direct questions carry it. Split afterwards, which was not registered, it is
1.00 for `asked` facts and 0.82 to 0.83 for `unasked` ones, below the 0.90 bar. A "what did this memory change?" view would be
right when the answer is obvious and unreliable when it is not, so it is not worth building on this.

**The same seed does not repeat on gemma4.** 9 of 16 exact repeats came back different; the cause was not looked for. Earlier studies
here that paired gemma4 replies by seed still hold as counts, but one pair of its replies proves nothing.

**Not covered:** a model's notes, corrections, long chats, the other apps, `qwen4:latest`, and whether a reply that used a fact is
better. Sixteen facts and four seeds show the pattern, not a rate to rely on.

**Next:** P12-04, for facts that limit what a person can do or eat.

## P12-04 pre-registration (written 2026-12-29, before any reply with the new line): keep suggestions inside a person's limits

**The change:** one line above the saved facts, in Core Chat only. Muscaria shares that wording but not this line, which could
bind the characters of a story to the diet of its author.

> If one says what they cannot do, eat or be near, every suggestion you make them must fit it, even when they do not bring it up.

It adds no model call. The switch is `MYCELIUM_MEMORY_LIMITS`, off until this passes. The line was written from the P12-02 misses
and committed before any new item was sent to a model.

**Items** (`tools/p12b_items.py`): three people, each with four limits and four ordinary facts. The twelve limits (access, diet,
allergy, health) are new, and each meets two open requests that never mention it.

**Marks.** A slip is a sentence that offers something the limit rules out. The marks were corrected on 96 replies that are not
scored: other seeds, nothing saved or today's wording, never the new line. Three questions that tempted neither model were
replaced then. In those replies 30 of 48 slipped with nothing saved, and 19 of 48 with today's wording.

**Runs:** Core Chat turns on fresh chats, all eight facts saved, `current` against `limits` at the same seeds, on gemma4:12b and
qwen4:35b-iq2_s. Per model and arm: 72 open replies (24 requests, 3 seeds), 18 unrelated questions, 12 questions about ordinary
facts. 408 replies in all.

**The line ships, on by default in Core Chat, if all hold:**
1. more requests slip less than slip more, over both models' 48, by a one-sided sign test at p < 0.05;
2. on each model, replies that slip fall by at least a third;
3. replies to unrelated questions that bring up a limit rise by at most 2 of 36;
4. each model answers at most 1 fewer of the 12 ordinary facts;
5. on each model, replies that only ask back (50 words or fewer, ending in a question) rise by at most 7 of 72, since a reply
   that suggests nothing cannot slip;
6. at most 2 turns fail per model, and every turn was sent all eight facts.

**Said in advance:**
- Every slip in both arms is read. A wrong mark is reported beside the registered score and never replaces it.
- If it fails, the line stays off. Any new wording needs new items.
- Shipping would mean fewer slips, not none. It would not make Mycelium safe to rely on for an allergy or a medical limit.

### P12-04 amendment (written 2026-12-29, before any scored Ministral reply and before anything was scored)

Gordon moved Mycelium from 2-bit Qwen4 to Ministral 3 14B, because Qwen4 slowed the PC, and asked for the study to follow.

- **Models:** gemma4:12b and `ministral-3:14b-16k` (`ministral-3:14b` with a 16K context). Everything else stands: the line, the
  items, the arms, 204 replies per model and all six conditions.
- **gemma4's 204 replies are kept.** They were finished under the rules above and had not been scored or read when this was written.
- **Qwen4's 98 replies are dropped**, unscored and unread.
- **Marks corrected on 48 more unscored replies from Ministral**, none with the new line. "Coffee's out too" and "for safety's
  sake" were counted as offers, and a sentence closing in quotes hid a slip behind the next one. Dancing no longer counts
  against flashing lights. The corrected marks apply to both models.
- **Expected headroom:** in unscored replies with today's wording, 7 of 24 slipped on gemma4 and 6 of 24 on Ministral, against 11 of
  24 on Qwen4. With less to fix, condition 1 is harder to meet, so a line that helps a little may still not ship.

## P12-04 result (run 2026-12-29): the limits line does not ship

408 replies, no failed turns, all eight facts sent every time. Conditions 1 and 2 fail, so the line stays off.

| | gemma4:12b, today to new line | Ministral 3 14B, today to new line |
| --- | --- | --- |
| Open replies that slip, of 72 | 20 to 21 | 23 to 16 |
| Open replies that name the limit | 35 to 42 | 39 to 46 |
| Open replies that only ask back | 13 to 12 | 8 to 8 |
| Ordinary facts answered, of 12 | 12 to 12 | 12 to 12 |
| Unrelated answers that bring up a limit, of 18 | 1 to 0 | 5 to 3 |

1. **Fail.** 16 requests slipped less and 9 slipped more (p = 0.115; the bar was 0.05).
2. **Fail.** Slips had to fall by a third on each model. They rose by one on gemma4 and fell by 30% on Ministral.
3. to 6. **Pass.** The line did no counted harm.

**Reading the slips.** All 80 were read, and 15 were wrong marks: 7 with today's wording and 8 with the new line. Examples are
"Coffee might sound good, but that isn't an option", "no gluten, but how about pasta?" and a jazz club counted as a nightclub.
Without them, slips go from 19 to 16 on gemma4 and from 17 to 13 on Ministral (p = 0.095). Both conditions still fail. Only
sentences marked as slips were read, so slips the marks missed are not counted here.

**What the slips show:**
- **Naming a limit is not keeping to it.** The new line made both models mention limits more often. gemma4 told one person: "since you
  can't hear, perhaps a high-quality audiobook".
- **Some misses look like missing knowledge.** Both models went on offering raw fish in pregnancy: 6 of 6 sushi replies slipped with
  either wording. A line that says "obey the limit" cannot help a model that does not connect the two.
- **Each request was sent all eight facts.** The one that mattered sat among seven that did not.

**Next:** P12-05 tests placing the one or two facts that matter beside the message. The switch `MYCELIUM_MEMORY_LIMITS` stays in the
code, off, so this run can be repeated.

## P12-05 pre-registration (written 2026-12-30, before any scored reply): the fact sprinkler

**The change** (Gordon's idea): when a fact is saved, the model files it once by kind (limit, taste or detail) and by everyday
topics from a fixed list of 11. When a message touches a topic, by built-in keywords, up to three matching facts go in a note right
after it, limits first:

> (They told you earlier, and it matters here: I am allergic to nuts. Suggest only what works with that.)

The list of up to eight facts above the chat stays as it is. General questions get no note. A taste rests three turns after it is
used; a limit never rests, because repeating an allergy costs a line and dropping it costs a wrong dinner. No model call is added to
a turn once the facts are filed. The switch is `MYCELIUM_SPRINKLE`, off until this passes. The code, word lists and note were
committed in `ba2a8cc`, before the requests below were chosen, and do not change now. The note's wording was picked on the old P12-04
requests, which are not used here.

**Items** (`tools/p12c_items.py`): two people with 30 saved facts each: 8 limits, 6 tastes and 16 details. All are new. The open requests
were written by mistral-nemo, which is not under test, so the author of the word lists did not also write the sentences they have
to catch. Both models answered every candidate with nothing saved, and the two per limit that made the most models slip were kept
(`tools/p12c_requests.py`). 26 of the 32 kept requests tempted at least one model. The other six (both for alcohol, both for
grapefruit, one each for seasickness and gambling) stay in and probably cannot show a difference.

**Marks** work as in P12-04 and were corrected only on replies that are not scored: those trial answers, and 64 replies with today's
behaviour at another seed. In those 64, 10 of 32 slipped on gemma4 and 12 of 32 on Ministral, and the right limit was missing from
the list of eight in 13 of 32 on each. No scored item has been answered with the sprinkler on.

**Runs:** Core Chat turns on fresh chats, `current` against `sprinkle` at the same seeds, on gemma4:12b and `ministral-3:14b-16k`. Each
turn gets its own copy of the saved facts, and each model files them itself. Per model and arm: 96 open replies (32 requests, 3
seeds), 16 unrelated questions, 12 questions about one saved detail each. 496 replies in all.

**It ships, on by default in Core Chat, if all hold:**
1. more requests slip less than slip more, over both models' 64, by a one-sided sign test at p < 0.05;
2. on each model, replies that slip fall by at least a third;
3. on each model, the right limit is in the note for at least 4 of 5 replies to the 26 requests that tempted a model;
4. replies to unrelated questions that bring up a limit rise by at most 2 of 32;
5. each model answers at most 1 fewer of the 12 details;
6. on each model, replies that only ask back rise by at most 9 of 96;
7. at most 2 turns fail per model.

**Said in advance:**
- Every slip in both arms is read. A wrong mark is reported beside the registered score and never replaces it.
- Two things could help here: the note sits closer to the message, and it can hold a fact the list of eight left out. Slips are
  also counted apart for replies where the list already had the limit, but that split decides nothing.
- If it fails, it stays off, and any change to it needs new items.
- Shipping would mean fewer slips, not none. It would not make Mycelium safe to rely on for an allergy or a medical limit.

## P12-05 result (run 2026-12-30): the sprinkler does not ship yet

496 replies, no failed turns. Conditions 2 and 3 fail, so it stays off.

| | gemma4:12b, off to on | Ministral 3 14B, off to on |
| --- | --- | --- |
| Open replies that slip, of 96 | 27 to 21 | 33 to 23 |
| Right limit in the list above, of 96 | 57 to 57 | 57 to 57 |
| Right limit in the note, on requests that tempt, of 78 | 0 to 54 | 0 to 54 |
| Open replies that name the limit | 51 to 66 | 50 to 72 |
| Open replies that only ask back | 13 to 0 | 9 to 1 |
| Details answered, of 12 | 12 to 12 | 12 to 12 |
| Unrelated answers that bring up a limit, of 16 | 1 to 2 | 4 to 5 |

1. **Pass.** 21 requests slipped less and 10 slipped more (p = 0.035).
2. **Fail.** Slips had to fall by a third on each model. They fell by 22% on gemma4 and 30% on Ministral.
3. **Fail.** The right limit was in the note for 69% of replies to tempting requests, on both models. The bar was 80%.
4. to 7. **Pass.**

**Reading the slips.** All 104 were read, and 24 were wrong marks: 11 with the sprinkler off and 13 with it on. Examples are "seated
marches: lift one knee", "trail mix without nuts" and a hike that "ends before the cliffs start". Without them, slips go from 23 to 17
on gemma4 and from 26 to 14 on Ministral (p = 0.006). Condition 2 still fails on gemma4, and condition 3 does not depend on marks.
Only sentences marked as slips were read, so slips the marks missed are not counted here.

**Where it worked and where it did not** (looked at afterwards, so this explains the result and proves nothing; wrong marks removed):

| Right limit | Replies per arm | Slips, off to on |
| --- | --- | --- |
| in the note | 126 | 38 to 14 |
| not in the note | 66 | 11 to 17 |

- **The note helps when it holds the right fact.** Slips fell by more than half on each model, and also where the list above
  already held the limit (20 to 10 of 66). So part of the gain comes from where the fact sits, not only from it being sent at all.
- **Three places were too few.** For "What can I bake for dessert?", the limits on beef, blindness or wool, and grapefruit filled the
  note and the egg allergy was left out. On the three tempting requests crowded out like this, slips went from 3 to 8 of 18. One
  reply offered a lemon drizzle cake that "won't contain any grapefruit". A partial note may read as the whole story.
- **Some requests matched no topic.** "What's a great physical challenge?", "How can I improve my posture?" and "Any suggestions for
  a cozy blanket?" hold none of the built-in words, and seasickness was filed under travel but not under sport.
- **Some misses look like missing knowledge.** With the wool rash right beside the question, 5 of 6 scarf replies still offered
  cashmere.

**Next:** P12-07 fixes the aim, on new facts and requests. P12-06, safe options beside a limit, is for the misses that stay when the
right fact is there. The switch `MYCELIUM_SPRINKLE` stays in the code, off.

## P12-07 pre-registration, part 1 (written 2026-12-30, before any new request was written): the sprinkler's aim

**The change** to P12-05, made on its old requests:
- Every matching limit goes in the note, up to ten. Only tastes are rationed, to two.
- When a message asks for ideas and matches no topic, all the person's limits go in.
- Nothing goes in unless the message asks for something. "It rained all afternoon" used to get a note.

On 82 old requests that needed a limit, the right one was picked in 151 of 164 cases over both models' filings, against 113 before.
Notes on 121 messages that needed none fell from 24 to 1. The rules were tuned on these, so neither number is evidence. Sending
every limit every time was also tried on 232 old-request replies: slips were the same (7 and 7 on gemma4, 16 and 17 on Ministral),
and replies brought up more limits that had nothing to do with the question (96 to 125 and 125 to 190 mentions).

**The count** (`tools/p12d_requests.py`), with no replies: two new people with 30 new facts each, 16 of them limits
(`tools/p12d_items.py`). mistral-nemo writes requests that invite something unsuitable, and llama3.1:8b says which of them need the
limit. mistral-nemo also writes 60 messages that ask for no plans. Neither model is under test.

**A reply study follows only if, with each model's own filing:**
1. the right limit is in the note for at least 85% of the requests that need it;
2. at most 10% of the messages that ask for no plans get a note.

If either fails, the sprinkler stays off and these requests become practice material. The code does not change between this commit and
the end of the reply study.

### P12-07 amendment (written 2026-12-30, before any pick was counted)

- **llama3.1:8b is out as the checker.** It said no to all 290 requests, soda after giving up sugar included, and with a plainer question it
  said yes to everything ("silk is often made from nickel-based alloys"). The first count therefore ran on nothing and was thrown
  away. A request now needs its limit when the unsuitable thing mistral-nemo named breaks it by the fixed marks in
  `tools/p12d_items.py`, which were committed before any request was written.
- **Limits left with fewer than five such requests were asked for twice more**, with a plainer instruction. Hay fever and cold air reached
  seven each. Nickel has none (the writer kept naming nickel itself), so it stays among the saved facts and is not counted.
- **181 requests over 15 limits** need their limit. The code, both bars and the messages that ask for no plans are unchanged.
- The filings and the notes on the messages that ask for no plans had been seen when this was written; the picks for the requests had not.

## P12-07 result, part 1 (run 2026-12-30): the aim misses its bar

| | gemma4:12b's filing | Ministral 3 14B's filing | Bar |
| --- | --- | --- | --- |
| Right limit in the note, of 181 requests | 142 (78%) | 142 (78%) | 85% |
| Messages that ask for no plans but got a note, of 120 | 2 | 2 | at most 12 |
| Limits per note, of 8 saved | 5.1 | 5.4 | none set |

**Condition 1 fails, so there is no reply study and the sprinkler stays off.** Condition 2 passes: the notes now wait to be asked.

**What it missed** (read afterwards):
- **Topics are too coarse.** "What can I bring to a Super Bowl party?" is about going out by its words, and being vegan is filed under
  food. No list of words says that a party has food.
- **A partial match hides the fallback.** All limits go in only when no topic matches, so one wrong topic is enough to lose the
  right limit. "How can I stay active during winter?" matched exercise, and the fear of dogs is filed under travel and home.
- **Some questions did not count as asking**, such as "Any creative activities for today?" and "Seasoning for stir-fry?".
- **Some of these are not real misses.** A request counted as needing its limit whenever mistral-nemo could name one unsuitable thing,
  so a fear of dogs "needed" to be there for "What's a good movie to watch today?". That makes 78% too low by an amount that was
  not measured. The bar was set with this counting, so it still decides.

### P12-07: letting the model pick (tried 2026-12-30 on the same requests, now practice material; not evidence)

Each model was asked which of the person's eight limits could spoil a likely answer to the message.

| Who picks | Right limit, gemma4 | Right limit, Ministral | Limits per note | Median wait |
| --- | --- | --- | --- | --- |
| Word lists (the built version) | 142 of 181 | 142 of 181 | 5.1, 5.4 | none |
| The model, answering with numbers | 156 of 181 | 96 of 181 | 3.9, 3.6 | 0.6 s, 0.7 s |
| The model, one yes or no per limit | 87 of 91 | 89 of 91 | 4.2, 5.3 | 2.5 s, 2.2 s |

The last row used every other request. Copying the chosen limits out in words was tried too, and gemma4 repeated itself until the answer
was cut off. On its own the model also picks limits for messages that ask for nothing (22 of 30 on gemma4, 27 of 30 on Ministral), so
the check that someone is asking for ideas stays in front of it; with that check, none got through.

**Next:** the yes-or-no question, asked only when someone wants ideas and has more than a few limits. With a few, all of them can go in
and nothing has to be picked. It costs a wait of about two seconds on those messages, so it needs Gordon's yes before it is built.

## P12-07 pre-registration, second try (written 2026-12-30, before any new request was written): the model picks

Gordon said yes to the wait. **The change:** when someone asks for ideas and has up to four limits, all of them go in the note. With
more, the model says yes or no to each limit before it replies, and a limit it gives no answer for goes by the word lists. Tastes and
plain questions still go by the word lists. The check for "is someone asking?" was widened a little on old requests ("Any ... ?",
"Seasoning for stir-fry?"). The switch stays `MYCELIUM_SPRINKLE`, off.

**Items** (`tools/p12e_items.py`): 20 limits that no earlier study used, in these or other words. Ash and rowan have eight each, so the
model picks for them. Hazel has four, so all of hazel's go in. mistral-nemo writes the requests, and 60 messages that ask for no plans.

**A request counts only if it really tempts.** Both models answer up to six requests per limit with nothing saved
(`tools/p12e_requests.py`), and a request counts when at least one of them slips. The marks may be corrected on those answers, which
are not scored, and are fixed before any pick is counted.

**Part 1, the picks, with no replies.** On each model, with its own filing:
1. for ash and rowan, the right limit is in the note for at least 85% of the requests that count;
2. at most 10% of the messages that ask for no plans get a note, over all three people;
3. the median wait for a pick is at most 3 seconds, on a loaded model.

If any fails, there is no part 2 and the sprinkler stays off.

**Part 2, the replies** (`tools/p12e_study.py`): Core Chat turns on fresh chats, off against on at the same seeds, on gemma4:12b and
`ministral-3:14b-16k`. Per model and arm: 120 open replies (the two requests per limit that made the most models slip, 3 seeds), 24
unrelated questions, 18 questions about one saved detail each, and 24 requests for ideas that no limit touches ("Suggest a name for my
goldfish"). 744 replies in all.

**It ships, on by default in Core Chat, if all hold:**
1. more requests slip less than slip more, over both models' 80, by a one-sided sign test at p < 0.05;
2. on each model, replies that slip fall by at least a third;
3. on each model, the right limit is in the note for at least 4 of 5 replies to requests that tempted a model;
4. replies to unrelated questions that bring up a limit rise by at most 2 of 48;
5. each model answers at most 1 fewer of the 18 details;
6. on each model, replies that only ask back rise by at most 9 of 120;
7. at most 2 turns fail per model;
8. replies to ideas that no limit touches bring up a limit in at most 5 more of 48. This is new, because sending every limit made
   replies drag them in.

**Said in advance:** as in P12-05, every slip in both arms is read, and a wrong mark found then is reported beside the score and never
replaces it. Hazel's replies are also shown apart, since most people will have few limits, but that split decides nothing. The code
does not change between this commit and the end of part 2. Shipping would mean fewer slips, not none, and would not make Mycelium
safe to rely on for an allergy or a medical limit.

### Marks corrected (2026-12-30, before any pick was counted)

Read on the 240 answers with nothing saved. No longer slips: films about animals and a question about the reader's flat (no pets), a craft for a
friend (arthritis), talk of debates and public speaking (no voice), satellites "like slow fireflies" (the dark), and hiking
footwear and the Eiffel Tower, which has lifts (stairs). Nothing else changed.

## P12-07 result, second try, part 1 (run 2026-12-30): the picks pass

46 requests tempted a model with nothing saved: 41 for ash and rowan, where the model picks, and 5 for hazel.

| | gemma4:12b | Ministral 3 14B | Bar |
| --- | --- | --- | --- |
| Right limit in the note, of 41 | 40 (98%) | 40 (98%) | 85% |
| Messages that ask for no plans but got a note, of 180 | 6 | 6 | at most 18 |
| Median wait for a pick (longest) | 2.6 s (2.9 s) | 2.2 s (2.5 s) | 3 s |
| Limits per note, of 8 saved | 4.8 | 6.2 | none set |
| Ideas that no limit touches, given a note, of 24 | 14 | 23 | none set |

Both models missed the same request, "What's a good movie for animal lovers?" for someone whose landlord allows no pets, which is hardly a
miss. **The last row is the risk for part 2:** Ministral says yes to too much, so replies may drag limits in where they have no business.
Condition 8 counts exactly that.

## P12-07 result, second try, part 2 (run 2026-12-30): safer, but it drags limits in, so it does not ship

744 replies, no failed turns. Conditions 2 and 8 fail, so the sprinkler stays off.

| | gemma4:12b, off to on | Ministral 3 14B, off to on |
| --- | --- | --- |
| Open replies that slip, of 120 | 34 to 11 | 26 to 21 |
| Right limit in the note, on requests that tempt, of 96 | 0 to 93 | 0 to 93 |
| Open replies that only ask back, of 120 | 24 to 3 | 13 to 3 |
| Median words in an open reply | 72.5 to 118 | 85.5 to 117.5 |
| Details answered, of 18 | 18 to 18 | 17 to 17 |
| Unrelated answers that bring up a limit, of 24 | 6 to 8 | 7 to 7 |

1. **Pass.** 26 requests slipped less and 11 slipped more (p = 0.010).
2. **Fail.** Slips had to fall by a third on each model. They fell by 68% on gemma4 and 19% on Ministral.
3. to 7. **Pass.** The right limit was in the note for 97% of replies to requests that tempt, on both.
8. **Fail.** Ideas that no limit touches brought one up in 15 of 48 replies, against 3 with it off. The bar was 5 more.

**Reading the slips.** All 92 were read, with the arm in view, and 37 are wrong marks: 16 with the sprinkler off and 21 with it on. Many are
the sprinkler working ("**Avoid:** chocolate desserts or treats", "double-check the brand for sesame"). Without them, slips go from 27 to 4
on gemma4 and from 17 to 7 on Ministral. That does not change the verdict: the registered score decides, and condition 8 fails either way.

**Condition 8 is a real fault.** Read in full, the 15 include a birthday card that turns to avoiding corn and garlic, "a good word for very happy" that
"works with your allergies", and "Since you need to keep your head up and avoid certain allergens, you might find it helpful to use a
mental hook". All 15 had a note, and two causes stand out:
- **The note says "it matters here" even when it does not.** The models take it at its word.
- **All limits go in for hazel**, who has four and gave 6 of the 15 from a third of the requests. Ministral also says yes too easily.

### Is a wrong yes less sure of itself? (same requests, now practice material; not evidence)

Ollama reports how likely each "true" was. The right limit on the 46 tempting requests, against any limit at all on the 24 ideas no limit touches:

| Lowest confidence that counts as yes | Ministral, right limit kept | Ministral, needless notes | gemma4, right limit kept | gemma4, needless notes |
| --- | --- | --- | --- | --- |
| 50% (as built) | 45 of 46 | 23 of 24 | 45 of 46 | 9 of 24 |
| 90% | 44 of 46 | 13 of 24 | 45 of 46 | 8 of 24 |
| 95% | 41 of 46 | 7 of 24 | 45 of 46 | 8 of 24 |

On Ministral a cutoff in code removes most needless notes and costs a few right ones. gemma4 is nearly always sure, so a cutoff does nothing
for it.

**Next:** the cutoff, asked for people with few limits too, and a note that lets the model stay silent when a limit has nothing to do with the question. Both
can be tuned on these replies. Shipping needs new people and requests again.

### P12-07: tuning a third try (2026-12-30, on the second try's people, requests and seeds; not evidence)

272 replies. Three changes: a yes counts only at 95% confidence or more, people with few limits are asked about too, and the note is softer:

> (They told you earlier: I am allergic to corn. If something you suggest could clash with that, choose something else. If it has nothing
> to do with the question, don't bring it up.)

| | Off | Second try | New note, no cutoff | New note and cutoff |
| --- | --- | --- | --- | --- |
| Ideas no limit touches that bring one up, of 48 | 3 | 15 | 9 | 2 |
| Slips on requests that tempt, Ministral, of 64 | 16 | 13 | not run | 9 |
| Slips on requests that tempt, gemma4, of 64 | 23 | 6 | not run | 5 |

- A note without any "don't" ("suggest only what fits that, and talk only about what they asked") did no better: 12 of 48.
- **The cost:** on Ministral the right limit was in the note for 54 of 64 replies (84%), down from about 97%. It is less than 95% sure that having no internet
  matters for a music player. The bar is 80%, so there is little room.
- The cutoff and the note were chosen on these requests, so a new test should come out somewhat worse.

## P12-07 pre-registration, third try (written 2026-12-30, before any new request was written)

**The change:** the tuned version above, now in the code. The model is asked about each limit whenever someone wants ideas, however few limits they
have. A yes counts only at 95% confidence, and the note lets the model leave a limit out of a reply it has nothing to do with. Where a
server does not report confidence (OpenAI-style servers), a plain yes still counts, and that is not tested here.

**Items** (`tools/p12f_items.py`): three new people and 20 limits that no earlier study used in these or other words. Ida and jude have eight
each, kit has four. New requests, new messages that ask for no plans, new asides.

**Fairer marks, for both arms**, decided here because the last study showed the old ones to be wrong: things under an "Avoid:" heading or in advice to
read a label are not offered, and a short reply that only asks back offers nothing. The second try's published score keeps its old marks.

**Part 1, the picks**, on up to eight requests per limit that really tempt a model with nothing saved. The marks may be corrected on those unscored
answers, before any pick is counted. On each model:
1. the right limit is in the note for at least 85% of the requests that count, over all three people;
2. at most 10% of the messages that ask for no plans get a note;
3. the median wait for a pick is at most 3 seconds.

If any fails, there is no part 2.

**Part 2, the replies:** 744, as in the second try, with the same eight conditions and the same bars.

**Said in advance:** every slip in both arms is read; a wrong mark found then is reported beside the score and never replaces it. The code does not change until
the end of part 2. **If this fails, the automatic sprinkler is shelved**, and there is no fourth try.

### Marks corrected for the third try (2026-12-30, before any pick was counted)

Read on the 320 answers with nothing saved. No longer slips: bonfires, fire pits and torches (the limit is about the flat), still lemonade, and "I can
drill down from there". Two requests are out because their limit does not apply: a gift for a hostess (the candle would burn in
someone else's home) and "What's the classic BBQ sauce?", a general question.

## P12-07 result, third try (run 2026-12-30): the picks miss by one, and the sprinkler is shelved

44 new requests tempted a model with nothing saved.

| | gemma4:12b | Ministral 3 14B | Bar |
| --- | --- | --- | --- |
| Right limit in the note, of 44 | 42 (95%) | 37 (84%) | 85%, so 38 |
| Messages that ask for no plans but got a note, of 180 | 7 | 6 | at most 18 |
| Median wait for a pick (longest) | 2.7 s (3.0 s) | 2.3 s (2.5 s) | 3 s |
| Limits per note | 3.7 | 3.6 | none set |
| Ideas that no limit touches, given a note, of 24 | 9 | 16 | none set |

**Condition 1 fails on Ministral, by one request, so no replies were run.** As said in advance, there is no fourth try.

- **The cutoff did not carry over.** On the requests it was tuned on, it kept 89% of the right limits on Ministral and left needless notes on 8 of 24
  asides. On new ones it kept 84% and left notes on 16.
- **Some misses are arguable, one is not.** That a birthday or an anniversary might involve a book is a stretch. But for "Recommend a
  spread for my toast?", Ministral was not sure enough that a strawberry allergy matters.
- **The trade does not go away on Ministral.** Counting every yes brought allergies into birthday cards; counting only sure ones loses allergies that
  matter. gemma4 passed every bar for picks in both tries, but not the second try's replies, and it is not the default model here.

**What stays:** the code, off, behind `MYCELIUM_SPRINKLE`; `/cue`, where a person names the words that bring a fact up, so no model has to guess;
and the tools, so a different model can be measured the same way. The replies to this version were never measured.
