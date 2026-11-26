from unittest.mock import Mock

import pytest

from muscaria.engine import MuscariaEngine

def test_muscaria_initialization():
    engine = MuscariaEngine(db_path=":memory:")
    assert engine.physics.energy.dopamine == 0.8


@pytest.mark.parametrize(
    ("drafts", "accepted"),
    [
        (["A quiet forest."], "A quiet forest."),
        (["In conclusion", "A quiet forest."], "A quiet forest."),
        (["In conclusion"] * 3, "[FIREWALL REJECTION]"),
        ([None], "[System] LLM offline."),
    ],
)
def test_turn_validates_each_draft_with_current_vitals(drafts, accepted):
    engine = MuscariaEngine(db_path=":memory:")
    engine.lexicon.vectorize = Mock(return_value={"narrative_drag": 0.9})
    engine.physics.energy.dopamine = 0.65
    engine.llm = Mock()
    engine.llm.generate.side_effect = drafts

    assert engine.process_input("Imagine a forest.").startswith(accepted)

    calls = engine.llm.generate.call_args_list
    assert len(calls) == len(drafts)
    for call in calls:
        assert "[PHYSICS] Drag: 0.90" in call.args[0]
        assert call.kwargs == {"temperature": 0.8}
    if len(calls) > 1:
        assert "Cortisol: 0.05" in calls[0].args[0]
        assert "profoundly inspired" in calls[0].args[0]
        assert "Cortisol: 0.25" in calls[1].args[0]
        assert "profoundly inspired" not in calls[1].args[0]
    assert engine.physics.energy.stamina == pytest.approx(98.2)
