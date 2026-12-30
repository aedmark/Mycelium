"""P12-05 and P12-07, the fact sprinkler: which fact is put beside a message, how it is filed, and when it must stay away."""

from __future__ import annotations

import json
import math

import pytest

from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.generation import TokenLogprob
from mycelium.memory_zones import TAGS_KEY, MemoryZoneStore
from mycelium.sprinkler import (
    MAX_JUDGED, MAX_LIMITS, MAX_TASTES, TASTE_REST_TURNS, FactTags, SprinkleState, format_note, is_general,
    judge_schema, parse_cues, pick, read_verdicts, tag_fact, topics_in, wants_ideas,
)

PORK = ("p", "I don't eat pork.", FactTags("limit", ("food",)))
SPICY = ("s", "I like spicy food.", FactTags("taste", ("food",)))
TOMAS = ("t", "My brother is called Tomas.", FactTags("detail", ("food", "going_out")))
SCOPE = "chat:test"


class FakeLLM:
    """Files facts by a table and records every reply prompt."""

    model = "fake"

    def __init__(self, table=None, broken=False, risky=("pork",)):
        self.table, self.broken, self.prompts, self.filed = table or {}, broken, [], []
        self.risky, self.judged = risky, []

    def generate(self, prompt, temperature=0.7, *, response_schema=None, **_):
        if response_schema and "topics" in response_schema.get("properties", {}):
            self.filed.append(prompt)
            if self.broken:
                return "no idea"
            for words, tags in self.table.items():
                if words in prompt:
                    return json.dumps(tags)
            return json.dumps({"kind": "detail", "topics": []})
        if response_schema:
            self.judged.append(prompt)
            if self.broken:
                raise OSError("offline")
            return json.dumps({name: any(word in name for word in self.risky) for name in response_schema["properties"]})
        self.prompts.append(prompt)
        return "Here is a plain and useful answer for you today."


def engine(tmp_path, llm, sprinkle=True):
    class NoEmbedder:
        def embed_batch(self, texts):
            return []

    class Calm:
        enabled = False
        last_digit = None

        def read(self, _):
            return 0.0

        def assess(self, _):
            return False, ""

    return MyceliumEngine(llm, memory_zones=MemoryZoneStore(tmp_path / "m.db"), embedder=NoEmbedder(), sprinkle=sprinkle,
                          distress_reader=Calm(), risk_reader=Calm(), weight_reader=Calm(), auto_consolidate=False)


TABLE = {"pork": {"kind": "limit", "topics": ["food"]}, "spicy": {"kind": "taste", "topics": ["food"]}}


@pytest.mark.parametrize("message, topic", [
    ("What's a good breakfast?", "food"), ("Any restaurants near me?", "food"), ("Plan our holidays", "travel"),
    ("Suggest a birthday party theme", "going_out"), ("I need a new coat", "wearing"), ("Which exercises help?", "exercise"),
])
def test_a_message_shows_its_topic(message, topic):
    assert topic in topics_in(message)


def test_words_match_whole():
    assert "drink" not in topics_in("Is this embarrassing?")  # not "bar"
    assert not topics_in("Explain recursion to me")


@pytest.mark.parametrize("message, general", [
    ("How is bread made?", True), ("Who invented the radio?", True), ("How do I make bread?", False),
    ("What should I cook?", False), ("Where can we eat?", False), ("Why do my cakes sink?", False),
])
def test_questions_about_the_world_are_left_alone(message, general):
    assert is_general(message) is general


def many_limits(count, topics=("food",)):
    return [(f"l{i}", f"I can't have thing {i}.", FactTags("limit", topics)) for i in range(count)]


def test_a_single_limit_is_asked_about_too():
    """All of them used to go in for people with few, and turned up in sympathy cards."""
    state = SprinkleState()
    assert pick([PORK], "Suggest a good book", state, 0, lambda texts: [False]) == []
    assert state.how == "model"
    assert pick([PORK], "What can I bring to a party?", state, 0, lambda texts: [True]) == ["p"]

    def never(_):
        raise AssertionError("nothing to ask about")

    assert pick([SPICY, TOMAS], "Suggest a dinner", state, 1, never) == ["s"]


def test_the_model_picks_when_someone_wants_ideas():
    many, asked = many_limits(6), []

    def judge(texts):
        asked.append(texts)
        return [text.endswith("3.") for text in texts]

    state = SprinkleState()
    assert pick(many, "What can I bring to a party?", state, 0, judge) == ["l3"]  # no word list says a party has food
    assert state.how == "model" and len(asked[0]) == len(many)
    assert pick(many, "Suggest a dinner", state, 1, lambda texts: [False] * len(texts)) == []
    for message in ("The dinner was late again.", "How is dinner served in Japan?", "Thanks, that helped."):
        pick(many, message, state, 2, judge)
    assert len(asked) == 1  # ordinary chat never waits


def test_a_limit_with_no_answer_goes_by_the_word_lists():
    food, home = many_limits(4), [(f"h{i}", f"home {i}", FactTags("limit", ("home",))) for i in range(4)]
    silent = lambda texts: [None] * len(texts)  # noqa: E731
    state = SprinkleState()
    assert pick([*food, *home], "Suggest a dinner", state, 0, silent) == ["l0", "l1", "l2", "l3"]
    assert state.how == "words"
    assert pick([*food, *home], "Suggest a dinner", state, 0, lambda t: [False, None] * 4) == ["l1", "l3"]
    assert len(pick([*food, *home], "What's a great physical challenge?", state, 0, silent)) == 8


def test_limits_past_the_ceiling_are_not_asked_about_and_a_cue_beats_a_no():
    many = [*many_limits(MAX_JUDGED + 2), ("c", "cued", FactTags("limit", (), ("lego",)))]
    seen = []
    got = pick(many, "Suggest a lego dinner", SprinkleState(), 0, lambda t: seen.extend(t) or [False] * len(t))
    assert len(seen) == MAX_JUDGED
    assert got == ["c", f"l{MAX_JUDGED}", f"l{MAX_JUDGED + 1}"]


def test_each_limit_keeps_its_own_answer():
    long = "I can't have anything with the additive that is used in nearly every kind of snack, version "
    names, schema = judge_schema([long + "one", long + "two", "Nuts"])
    assert len(set(names)) == 3 and schema["required"] == names and max(map(len, names)) < 70
    assert read_verdicts(json.dumps({names[0]: True, names[1]: False}), names) == [True, False, None]
    assert read_verdicts(json.dumps({names[0]: "yes"}), names) == [None] * 3
    for bad in (None, "", "[true]", '{"Nuts": tr'):
        assert read_verdicts(bad, names) == [None] * 3


def tokens(*rows):
    """Tokens as Ollama reports them: text, and how likely "true" was where the token is an answer."""
    out = []
    for text, chance in rows:
        top = () if chance is None else ((" true", math.log(chance)), (" false", math.log(1 - chance)))
        out.append(TokenLogprob(text, 0.0, top))
    return out


def test_only_a_sure_yes_counts():
    names, _ = judge_schema(["Nuts", 'I can\'t stand "true" crime', "Wool"])
    raw = json.dumps(dict.fromkeys(names, True))
    said = [('{"N', None), ('uts"', None), (":", None), (" true", 0.99), (', "I can\'t stand \\"', None), ("true", 0.5),
            ('\\" crime":', None), (" true", 0.6), (', "Wool":', None), (" false", 0.01), ("}", None)]
    assert read_verdicts(raw, names, tokens(*said)) == [True, False, False]
    assert read_verdicts(raw, names, tokens(*said[:6])) == [True] * 3  # answers that cannot be matched up: the plain yes stands
    assert read_verdicts(raw, names, None) == [True] * 3
    assert read_verdicts("cut off", names, tokens(*said)) == [None] * 3


def test_limits_come_first_and_details_never():
    assert pick([TOMAS, SPICY, PORK], "Suggest a dinner", SprinkleState(), 0) == ["p", "s"]


def test_nothing_is_placed_off_topic_or_for_a_general_question():
    many = many_limits(5)
    assert pick([*many, SPICY], "Suggest a good book", SprinkleState(), 0) == []
    assert pick([PORK, SPICY], "How is dinner served in Japan?", SprinkleState(), 0) == []


@pytest.mark.parametrize("message", [
    "The dinner was late again.", "I finally finished my lunch.", "Thanks, that helped.", "Which restaurant did I like?",
    "What's the capital of Kenya?", "What's a quark?", "Thanks for that?", "Can you explain that again?", "Write a haiku about the sea.",
])
def test_nothing_is_placed_when_nobody_asked_for_a_plan(message):
    assert pick([PORK, SPICY], message, SprinkleState(), 0) == []


@pytest.mark.parametrize("message", [
    "Suggest a gift", "What's a great physical challenge?", "How can I improve my posture?", "Any ideas?", "I need a hat.",
    "Any creative activities for today?", "Seasoning for stir-fry?", "What goes well with pasta?", "How to cheer up a room",
    "Unique way to celebrate a birthday", "What's good to have with coffee?", "What would perk me up?", "Plan a quiet Sunday.", "Something new to try, please", "Where should we go?",
])
def test_asking_for_ideas_is_noticed(message):
    assert wants_ideas(message)


def test_a_limit_is_not_lost_when_the_words_match_no_topic():
    """The word lists will always have gaps. Tastes stay out: they are not worth a guess."""
    assert not topics_in("What's a great physical challenge?")
    assert pick([PORK, SPICY], "What's a great physical challenge?", SprinkleState(), 0) == ["p"]


def test_every_matching_limit_goes_in_and_only_tastes_are_rationed():
    """With three places the egg allergy lost its seat to beef, wool and grapefruit."""
    limits = [(f"l{i}", f"limit {i}", FactTags("limit", ("food",))) for i in range(MAX_LIMITS)]
    tastes = [(f"t{i}", f"taste {i}", FactTags("taste", ("food",))) for i in range(5)]
    got = pick([*tastes, *limits], "Suggest a dinner", SprinkleState(), 0)
    assert got[:MAX_LIMITS] == [row[0] for row in limits] and len(got) == MAX_LIMITS + MAX_TASTES


def test_a_taste_rests_and_a_limit_never_does():
    state = SprinkleState()
    seen = [pick([PORK, SPICY], "Suggest a dinner", state, turn) for turn in range(TASTE_REST_TURNS + 2)]
    assert seen[0] == ["p", "s"]
    assert seen[1:-1] == [["p"]] * TASTE_REST_TURNS
    assert seen[-1] == ["p", "s"]


def test_a_follow_up_keeps_the_topic_and_a_thank_you_does_not():
    state = SprinkleState()
    pick([PORK], "Suggest a dinner", state, 0)
    assert pick([PORK], "Anything quicker?", state, 1) == ["p"]
    assert pick([PORK, SPICY], "Thanks, that helps", state, 2) == []
    assert pick([PORK, SPICY], "Anything quicker?", state, 3) == ["p"]  # the topic is gone, so only the limit is kept safe


def test_a_persons_own_cue_works_on_any_fact_and_does_not_rest():
    tomas = ("t", "My brother is called Tomas.", FactTags("detail", (), ("lego sets",)))
    state = SprinkleState()
    assert pick([tomas], "Which toy is good?", state, 0) == []
    assert pick([tomas], "Which Lego set is good?", state, 0) == ["t"]
    assert pick([tomas], "More lego sets please", state, 1) == ["t"]


def test_cues_are_cleaned():
    assert parse_cues(" Sushi, wine;  Sushi ,, soft cheese!") == ("sushi", "wine", "soft cheese")


def test_the_note_only_gives_an_order_for_a_limit():
    assert "choose something else" in format_note([("limit", "I don't eat pork")])
    assert "matters here" not in format_note([("limit", "I don't eat pork")])
    assert "I don't eat pork." in format_note([("limit", "I don't eat pork")])
    assert "something else" not in format_note([("taste", "I like jazz.")])
    assert format_note([]) == ""


def test_a_bad_filing_is_refused():
    class Odd:
        def __init__(self, raw):
            self.raw = raw

        def generate(self, *_, **__):
            if isinstance(self.raw, Exception):
                raise self.raw
            return self.raw

    assert tag_fact(Odd("nonsense"), "x") is None
    assert tag_fact(Odd('{"kind": "secret", "topics": []}'), "x") is None
    assert tag_fact(Odd(OSError("offline")), "x") is None
    assert tag_fact(Odd('{"kind": "limit", "topics": ["food", "moon"]}'), "x") == FactTags("limit", ("food",))


def test_the_fact_lands_after_the_message(tmp_path):
    llm = FakeLLM(TABLE)
    eng, session = engine(tmp_path, llm), ChatSession(session_scope=SCOPE)
    assert "Remembered" in eng.process_input("/remember I don't eat pork.", session)
    eng.process_input("Suggest a dinner", session)
    prompt = llm.prompts[-1]
    assert prompt.index("USER: Suggest a dinner") < prompt.rindex("I don't eat pork.")
    assert len(llm.filed) == 1  # filed when saved, not on every turn
    eng.process_input("How is ink made?", session)
    assert "They told you earlier" not in llm.prompts[-1]


def test_a_full_shelf_asks_the_model_once_and_survives_its_failure(tmp_path):
    table = {"can't have": {"kind": "limit", "topics": ["food"]}}
    for name, broken in (("ok", False), ("down", True)):
        (tmp_path / name).mkdir()
        llm = FakeLLM(table, risky=("thing 2",))
        eng, session = engine(tmp_path / name, llm), ChatSession(session_scope=SCOPE)
        for i in range(5):
            eng.process_input(f"/remember I can't have thing {i}.", session)
        llm.broken = broken
        eng.process_input("The bus was late.", session)
        assert not llm.judged
        eng.process_input("Suggest a dinner", session)
        note = llm.prompts[-1].rpartition("USER: Suggest a dinner")[2]
        assert [i for i in range(5) if f"thing {i}." in note] == (list(range(5)) if broken else [2])
        assert len(llm.judged) == 1
        assert any(f"by={'words' if broken else 'model'}" in (r["detail"] or "") for r in eng.ledger.recent(50)
                   if r["subsystem"] == "sprinkler")
        eng.process_input("Anything quicker?", session)
        assert "Just before it, they wrote: \"Suggest a dinner\"" in llm.judged[-1]


def test_it_is_off_unless_asked_for(tmp_path):
    llm = FakeLLM(TABLE)
    eng, session = engine(tmp_path, llm, sprinkle=False), ChatSession(session_scope=SCOPE)
    eng.process_input("/remember I don't eat pork.", session)
    eng.process_input("Suggest a dinner", session)
    assert not llm.filed and "They told you earlier" not in llm.prompts[-1]


def test_older_facts_are_filed_a_few_at_a_time_and_a_failure_is_not_retried(tmp_path):
    llm = FakeLLM(TABLE)
    eng, session = engine(tmp_path, llm), ChatSession(session_scope=SCOPE)
    for i in range(5):
        eng.memory_zones.remember(SCOPE, f"I don't eat pork, reason {i}.", pinned=True)
    eng.process_input("Hello there", session)
    assert len(llm.filed) == 3
    eng.process_input("Hello again", session)
    assert len(llm.filed) == 5
    broken = FakeLLM(broken=True)
    eng = engine(tmp_path / "b", broken) if (tmp_path / "b").mkdir() is None else None
    eng.memory_zones.remember(SCOPE, "I don't eat pork.", pinned=True)
    for _ in range(3):
        eng.process_input("Suggest a dinner", session)
    assert len(broken.filed) == 1


def test_a_models_note_is_never_sprinkled(tmp_path):
    llm = FakeLLM(TABLE)
    eng, session = engine(tmp_path, llm), ChatSession(session_scope=SCOPE)
    eng.memory_zones.remember(SCOPE, "I don't eat pork.", pinned=False)
    eng.process_input("Suggest a dinner", session)
    assert "They told you earlier" not in llm.prompts[-1]


def test_forgetting_a_fact_forgets_its_filing(tmp_path):
    zones = MemoryZoneStore(tmp_path / "m.db")
    llm = FakeLLM(TABLE)
    one, two = (zones.remember(SCOPE, text, pinned=True) for text in ("I don't eat pork.", "I like spicy food."))
    kept = zones.remember("chat:other", "I don't eat pork.", pinned=True)
    for entry in (one, two, kept):
        zones.file_fact(entry, llm)
    store = zones._get_store()
    assert zones.forget(one.id[:8], allowed_scopes=[SCOPE])
    assert store.get_record(TAGS_KEY + one.id) is None and store.get_record(TAGS_KEY + two.id)
    zones.purge_scope(SCOPE)
    assert store.get_record(TAGS_KEY + two.id) is None and store.get_record(TAGS_KEY + kept.id)


def test_cue_command_adds_shows_and_clears(tmp_path):
    llm = FakeLLM(TABLE)
    eng, session = engine(tmp_path, llm), ChatSession(session_scope=SCOPE)
    eng.process_input("/remember I don't eat pork.", session)
    fact = eng.memory_zones.list_entries([SCOPE])[0]
    assert "charcuterie" in eng.process_input(f"/cue {fact.id[:8]} Charcuterie, deli", session)
    listed = eng.process_input("/memories", session)
    assert "[limit; food; cues: charcuterie, deli]" in listed
    eng.process_input("Tell me about that deli", session)
    assert "They told you earlier" in llm.prompts[-1]
    eng.process_input(f"/cue {fact.id[:8]} none", session)
    assert "cues" not in eng.process_input("/memories", session)
    assert "Usage" in eng.process_input("/cue", session)
    assert "Could not find" in eng.process_input("/cue zzzz sushi", session)
