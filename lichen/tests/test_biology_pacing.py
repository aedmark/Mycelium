import json
from unittest.mock import Mock

import pytest

from lichen.engine import BASELINE_CORTISOL, BASELINE_DOPAMINE, HIGH_CORTISOL, HIGH_DOPAMINE, LichenEngine
from lichen.tests.test_story import draft


def test_high_cortisol_tightens_pacing_and_pause_eases_tension(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    engine.physics.energy.cortisol = HIGH_CORTISOL + 0.15
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("A chair overturns as boots thunder toward your booth."),
        json.dumps({"identifications": [], "findings": [], "journal": []}),
    ]

    engine.process_input("I check the doorway")
    prompt = engine.llm.generate.call_args_list[0].args[0]
    assert "Tension at the table is high. Tighten the pace" in prompt
    # No engine jargon leaks into the GM prompt.
    assert "cortisol" not in prompt.casefold()
    # Threat prose nudged cortisol higher.
    assert engine.physics.energy.cortisol > HIGH_CORTISOL + 0.15

    # Pausing at low stamina recovers stamina and eases accumulated tension.
    engine.physics.energy.stamina = 20.0
    before_pause = engine.physics.energy.cortisol
    assert "breather" in engine.process_input("Pause play")
    assert engine.physics.energy.stamina == 45.0
    assert engine.physics.energy.cortisol == pytest.approx(max(BASELINE_CORTISOL, round(before_pause - 0.25, 2)))


def test_committed_discovery_lifts_dopamine_and_unlocks_momentum_cue(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    assert engine.physics.energy.dopamine == pytest.approx(BASELINE_DOPAMINE)
    engine.llm = Mock()
    # Reading the letter produces a document discovery (and mentions a new place).
    engine.llm.generate.side_effect = [
        draft(
            "You break the seal. Written inside: [[doc:Letter|Find the roots beneath [[place:the old mill]].]]",
            object_changes=[{"target": "o1", "field": "condition", "before": "sealed", "after": "open"}],
        ),
        json.dumps({"identifications": [], "findings": [], "journal": []}),
        draft("The tavern sits quiet for a moment as the fire crackles."),
        json.dumps({"identifications": [], "findings": [], "journal": []}),
    ]

    engine.process_input("I open the letter and read it")
    assert engine.physics.energy.dopamine == pytest.approx(0.30)

    # Set dopamine above threshold to verify momentum cue reaches the next prompt without leaking jargon.
    engine.physics.energy.dopamine = HIGH_DOPAMINE + 0.10
    engine.process_input("I watch the tavern room")
    second_prompt = engine.llm.generate.call_args_list[2].args[0]
    assert "Momentum is high after a real discovery" in second_prompt
    assert "dopamine" not in second_prompt.casefold()
    # A calm non-discovery turn gently decays dopamine back toward baseline.
    assert engine.physics.energy.dopamine == pytest.approx(round(HIGH_DOPAMINE + 0.05, 2))


def test_high_cortisol_overrides_expansive_dopamine_during_crisis(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    engine.physics.energy.cortisol = 0.75
    engine.physics.energy.dopamine = 0.75
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("The door slams open."),
        json.dumps({"identifications": [], "findings": [], "journal": []}),
    ]

    engine.process_input("I brace for trouble")
    prompt = engine.llm.generate.call_args_list[0].args[0]
    assert "Tension at the table is high" in prompt
    assert "Momentum is high" not in prompt
