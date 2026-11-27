from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import MagicMock, Mock

import pytest

from mycelium.tests.test_chat_api import post_chat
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


@pytest.mark.parametrize("late", ["success", "crash"])
def test_abandoned_turn_cannot_change_the_next_reply(tmp_path, monkeypatch, late):
    monkeypatch.chdir(tmp_path)
    from spore import api

    engine = SporeEngine(db_path=str(tmp_path / "spore.db"))
    monkeypatch.setattr(api, "engine", engine)
    monkeypatch.setattr(api.turns, "timeout", 0.3)
    started, release = Event(), Event()

    class GatedModel:
        def generate(self, *args, **kwargs):
            started.set()
            assert release.wait(timeout=10)
            if late == "crash":
                raise AttributeError("late worker crash")
            return "def held(): pass"

    engine.llm = GatedModel()
    stamina = engine.physics.energy.stamina
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(post_chat, api.app, message="Hold the kernel.")
        try:
            assert started.wait(timeout=5)
            assert post_chat(api.app, message="Overlap.")[0] == 409
            assert pending.result(timeout=5)[0] == 504
        finally:
            release.set()
        assert api.turns.wait_idle(timeout=5)

    assert engine.physics.energy.stamina == stamina
    engine.llm = Mock()
    engine.llm.generate.return_value = "def next(): pass"
    status, result = post_chat(api.app, message="Write the next function.")
    assert (status, result["response"]) == (200, "def next(): pass")
    assert engine.physics.energy.stamina == pytest.approx(stamina - 1.2)
