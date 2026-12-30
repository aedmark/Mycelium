"""P12-05 and P12-07, the fact sprinkler: which fact is put beside a message, how it is filed, and when it must stay away."""

from __future__ import annotations

import json

import pytest

from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.memory_zones import TAGS_KEY, MemoryZoneStore
from mycelium.sprinkler import (
    MAX_LIMITS, MAX_TASTES, TASTE_REST_TURNS, FactTags, SprinkleState, format_note, is_general, parse_cues, pick, tag_fact,
    topics_in, wants_ideas,
)

PORK = ("p", "I don't eat pork.", FactTags("limit", ("food",)))
SPICY = ("s", "I like spicy food.", FactTags("taste", ("food",)))
TOMAS = ("t", "My brother is called Tomas.", FactTags("detail", ("food", "going_out")))
SCOPE = "chat:test"


class FakeLLM:
    """Files facts by a table and records every reply prompt."""

    model = "fake"

    def __init__(self, table=None, broken=False):
        self.table, self.broken, self.prompts, self.filed = table or {}, broken, [], []

    def generate(self, prompt, temperature=0.7, *, response_schema=None, **_):
        if response_schema and "topics" in response_schema.get("properties", {}):
            self.filed.append(prompt)
            if self.broken:
                return "no idea"
            for words, tags in self.table.items():
                if words in prompt:
                    return json.dumps(tags)
            return json.dumps({"kind": "detail", "topics": []})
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


def test_limits_come_first_and_details_never():
    assert pick([TOMAS, SPICY, PORK], "Suggest a dinner", SprinkleState(), 0) == ["p", "s"]


def test_nothing_is_placed_off_topic_or_for_a_general_question():
    assert pick([PORK, SPICY], "Suggest a good book", SprinkleState(), 0) == []
    assert pick([PORK, SPICY], "How is dinner served in Japan?", SprinkleState(), 0) == []


@pytest.mark.parametrize("message", [
    "The dinner was late again.", "I finally finished my lunch.", "Thanks, that helped.", "Which restaurant did I like?",
    "What's the capital of Kenya?", "What's a quark?", "Can you explain that again?", "Write a haiku about the sea.",
])
def test_nothing_is_placed_when_nobody_asked_for_a_plan(message):
    assert pick([PORK, SPICY], message, SprinkleState(), 0) == []


@pytest.mark.parametrize("message", [
    "Suggest a gift", "What's a great physical challenge?", "How can I improve my posture?", "Any ideas?", "I need a hat.",
    "What would perk me up?", "Plan a quiet Sunday.", "Something new to try, please", "Where should we go?",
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
    assert "Suggest only what works" in format_note([("limit", "I don't eat pork")])
    assert "I don't eat pork." in format_note([("limit", "I don't eat pork")])
    assert "Suggest only" not in format_note([("taste", "I like jazz.")])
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
