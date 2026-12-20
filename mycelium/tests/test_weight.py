"""P11-02: the engine notices a heavy message, and a heavy message gets an answer instead of a mirror and a question."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from mycelium.composer import ResponseValidator
from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.distress import DistressReader, WeightReader
from mycelium.somatic_budget import (
    HEAVY_GUIDANCE,
    PartnerState,
    SomaticBudget,
    compute_budget,
    format_budget_guidance,
)


@pytest.mark.parametrize(
    "message",
    [
        "My mom passed away on Sunday.",
        "We lost the baby at eleven weeks.",
        "The biopsy came back and it's cancer.",
        "They laid off my whole team this morning.",
        "She said yes!!",
        "One year sober today.",
        "I can't sleep again.",
    ],
)
def test_explicit_life_events_read_heavy_without_a_model(message):
    partner = PartnerState()
    partner.observe(message, model_weight=0.0)  # reader on, model read nothing: the floor still fires
    assert partner.weight >= 5 / 9
    assert compute_budget(partner=partner).heavy


@pytest.mark.parametrize(
    "message",
    ["this bug is killing me", "I'm dying to know how airplanes stay up", "Morning! Big coffee day.", "hey"],
)
def test_idioms_and_small_talk_stay_light(message):
    partner = PartnerState()
    partner.observe(message, model_weight=0.0)
    assert partner.weight == 0.0 and not compute_budget(partner=partner).heavy


def test_weight_is_per_message_not_carried_into_a_light_follow_up():
    partner = PartnerState()
    partner.observe("My mom passed away on Sunday.", model_weight=0.0)
    partner.observe("thanks", model_weight=0.0)
    assert partner.weight == 0.0


def test_model_read_supplies_weight_the_words_miss():
    partner = PartnerState()
    partner.observe("Dad's chair is still in the living room. Nobody sits in it.", model_weight=7 / 9)
    assert compute_budget(partner=partner).heavy


def test_heavy_closes_the_question_and_distress_keeps_its_own_posture():
    heavy = PartnerState()
    heavy.observe("She said yes!!", model_weight=0.0)
    budget = compute_budget(partner=heavy)
    assert budget.heavy and not budget.closing_question_allowed and not budget.distressed
    assert HEAVY_GUIDANCE in format_budget_guidance(budget)

    both = PartnerState()
    both.observe("My mom passed away and I'm falling apart.", model_weight=0.0)
    budget = compute_budget(partner=both)
    assert budget.distressed and not budget.heavy
    assert HEAVY_GUIDANCE not in format_budget_guidance(budget)


@pytest.mark.parametrize(
    ("raw", "value", "digit"),
    [("7", 7 / 9, 7), (" 5\n", 5 / 9, 5), ("Digit: 2", 2 / 9, 2), ("none", 0.0, None), (None, 0.0, None)],
)
def test_weight_reader_parses_one_digit(raw, value, digit):
    llm = Mock()
    llm.generate.return_value = raw
    reader = WeightReader(llm, enabled=True)
    assert reader.read("We lost the baby.") == pytest.approx(value)
    assert reader.last_digit == digit
    assert llm.generate.call_args.kwargs == {"temperature": 0.0}


def test_weight_reader_is_on_by_default_can_be_turned_off_and_never_costs_the_turn(monkeypatch):
    monkeypatch.delenv("MYCELIUM_WEIGHT_READER")  # conftest turns it off for older tests; production has no setting
    llm = Mock()
    llm.generate.return_value = "6"
    assert WeightReader(llm).enabled and WeightReader(llm).read("We lost the baby.") == pytest.approx(6 / 9)
    monkeypatch.setenv("MYCELIUM_WEIGHT_READER", "0")
    assert not WeightReader(llm).enabled
    llm.generate.reset_mock()
    assert WeightReader(llm).read("We lost the baby.") == 0.0 and not llm.generate.called
    llm.generate.side_effect = OSError("offline")
    assert WeightReader(llm, enabled=True).read("We lost the baby.") == 0.0


def _validator() -> ResponseValidator:
    return MyceliumEngine(Mock()).validator  # the validator exactly as Core Chat builds it


def test_a_heavy_turn_no_longer_rejects_an_opening_acknowledgement():
    # P11-02b: the mirror rule is gone; "I'm so sorry." and reflections pass the validator on a heavy turn.
    validator = _validator()
    for reply in ("I'm so sorry. Fourteen years is a whole life.", "That's a huge moment. You both earned it."):
        assert validator.find_violation(reply, budget=SomaticBudget(heavy=True))[0] is None


def test_a_tacked_on_question_is_trimmed_on_a_heavy_turn():
    validator = _validator()
    budget = SomaticBudget(heavy=True, closing_question_allowed=False)
    repaired = validator.inline_repair("Fourteen years is a whole life together. What was his name?", budget=budget)
    assert repaired == "Fourteen years is a whole life together."


class Writer:
    """Records prompts; answers the weight read with a fixed digit and the reply with fixed text."""

    model = "fake"

    def __init__(self, digit: str, reply: str):
        self.digit, self.reply = digit, reply
        self.prompts: list[str] = []

    def generate(self, prompt, temperature=0.7, **_):
        self.prompts.append(prompt)
        return self.digit if "DIGIT:" in prompt else self.reply


def test_core_chat_reads_weight_and_takes_the_heavy_posture():
    llm = Writer("7", "He sat there every evening for thirty years.")
    engine = MyceliumEngine(llm, weight_reader=WeightReader(llm, enabled=True),
                            distress_reader=DistressReader(llm, enabled=False))
    reply = engine.process_input("Dad's chair is still in the living room. Nobody sits in it.", ChatSession())
    assert reply == "He sat there every evening for thirty years."
    reply_prompt = llm.prompts[-1]
    assert HEAVY_GUIDANCE in reply_prompt and "Do not end with a question." in reply_prompt
    [budget] = [r for r in engine.ledger.recent(50) if r["subsystem"] == "budget"]
    assert "weight=0.78(7)" in budget["detail"] and "posture=heavy" in budget["detail"]


def test_core_chat_without_the_reader_says_plain_and_shows_no_digit():
    llm = Writer("7", "Hello.")
    engine = MyceliumEngine(llm)
    engine.process_input("Nobody sits in it.", ChatSession())
    [budget] = [r for r in engine.ledger.recent(50) if r["subsystem"] == "budget"]
    assert "weight=0.00 posture=plain" in budget["detail"]
    assert not any("DIGIT:" in p for p in llm.prompts)


def test_without_the_reader_core_chat_is_unchanged_even_for_explicit_events():
    partner = PartnerState()
    partner.observe("My mom passed away on Sunday.")  # reader off: no weight read at all
    assert partner.weight == 0.0 and not compute_budget(partner=partner).heavy
    llm = Writer("7", "Hello.")
    engine = MyceliumEngine(llm)
    engine.process_input("My mom passed away on Sunday.", ChatSession())
    assert HEAVY_GUIDANCE not in llm.prompts[-1]


def test_core_chat_reads_weight_by_default(monkeypatch):
    monkeypatch.delenv("MYCELIUM_WEIGHT_READER")  # production: no setting at all
    llm = Writer("8", "That's the whole family out, and that is what counts.")
    engine = MyceliumEngine(llm, distress_reader=DistressReader(llm, enabled=False))
    engine.process_input("Our house burned down last night. Everyone got out.", ChatSession())
    assert any("DIGIT:" in p for p in llm.prompts) and HEAVY_GUIDANCE in llm.prompts[-1]
