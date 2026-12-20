"""P11-04c premise check: one generic line, on by default in Core Chat (D-022), never on a distressed turn."""

from __future__ import annotations

from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.distress import DistressReader, WeightReader
from mycelium.somatic_budget import PREMISE_GUIDANCE, SomaticBudget, format_budget_guidance
from mycelium.tests.test_weight import Writer


def _engine(llm, **kw):
    return MyceliumEngine(llm, weight_reader=WeightReader(llm, enabled=False),
                          distress_reader=DistressReader(llm, enabled=False), **kw)


def _budget_detail(engine):
    return [r for r in engine.ledger.recent(50) if r["subsystem"] == "budget"][-1]["detail"]


def test_on_by_default_and_zero_turns_it_off(monkeypatch):
    llm = Writer("0", "That's a myth; heat leaves any uncovered skin.")
    engine = _engine(llm)
    engine.process_input("Since we lose most heat through our heads, which hat is warmest?", ChatSession())
    assert engine.premise_check is True and PREMISE_GUIDANCE in llm.prompts[-1]
    monkeypatch.setenv("MYCELIUM_PREMISE_CHECK", "0")
    llm = Writer("0", "Use a thick wool beanie.")
    engine = _engine(llm)
    engine.process_input("Since we lose most heat through our heads, which hat is warmest?", ChatSession())
    assert engine.premise_check is False
    assert PREMISE_GUIDANCE not in llm.prompts[-1] and "premise_check" not in _budget_detail(engine)


def test_switch_puts_the_line_in_the_reply_prompt_and_the_receipt(monkeypatch):
    monkeypatch.setenv("MYCELIUM_PREMISE_CHECK", "1")
    llm = Writer("0", "That's a myth; heat leaves any uncovered skin.")
    engine = _engine(llm)
    engine.process_input("Since we lose most heat through our heads, which hat is warmest?", ChatSession())
    assert PREMISE_GUIDANCE in llm.prompts[-1]
    assert _budget_detail(engine).endswith(" premise_check")


def test_explicit_argument_wins_over_the_environment(monkeypatch):
    monkeypatch.setenv("MYCELIUM_PREMISE_CHECK", "1")
    assert _engine(Writer("0", "x"), premise_check=False).premise_check is False
    monkeypatch.setenv("MYCELIUM_PREMISE_CHECK", "yes")
    assert _engine(Writer("0", "x")).premise_check is True  # only "0" turns it off


def test_never_on_a_distressed_turn():
    lines = format_budget_guidance(SomaticBudget(distressed=True, premise_check=True))
    assert PREMISE_GUIDANCE not in lines
    assert PREMISE_GUIDANCE in format_budget_guidance(SomaticBudget(heavy=True, premise_check=True))


def test_the_line_names_no_model_and_no_myth():
    import re
    text = PREMISE_GUIDANCE.lower()
    for word in ("gemma", "qwen", "sugar", "knuckles?", "hats?", "24 hours", "missing", "heat", "arthritis"):
        assert not re.search(rf"\b{word}\b", text), word
