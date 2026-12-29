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
