from unittest.mock import MagicMock

import pytest

from spore.engine import SporeEngine

def test_spore_initialization():
    engine = SporeEngine(db_path=":memory:")
    assert engine.physics.energy.dopamine == 0.1
    
def test_spore_code_friction():
    engine = SporeEngine(db_path=":memory:")
    engine.llm = MagicMock()
    engine.llm.generate.return_value = "def foo(): pass"
    
    code_input = "def my_func():\n    return True"
    engine.process_input(code_input)
    assert engine.physics.energy.stamina > 95.0


@pytest.mark.parametrize(
    ("drafts", "accepted"),
    [
        (["def answer(): pass"], "def answer(): pass"),
        (["In conclusion", "def answer(): pass"], "def answer(): pass"),
        (["In conclusion"] * 3, "[FIREWALL REJECTION]"),
        ([None], "[System] LLM offline."),
    ],
)
def test_turn_sends_actual_drag_and_keeps_technical_retry_policy(drafts, accepted):
    engine = SporeEngine(db_path=":memory:")
    engine.lexicon.vectorize = MagicMock(return_value={"narrative_drag": 0.9})
    engine.llm = MagicMock()
    engine.llm.generate.side_effect = drafts

    assert engine.process_input("Define a function.").startswith(accepted)

    calls = engine.llm.generate.call_args_list
    assert len(calls) == len(drafts)
    for call in calls:
        assert "[PHYSICS] Drag: 0.90" in call.args[0]
        assert "Cortisol: 0.10" in call.args[0]
        assert call.kwargs == {"temperature": 0.1}
    assert engine.physics.energy.stamina == pytest.approx(98.2)
