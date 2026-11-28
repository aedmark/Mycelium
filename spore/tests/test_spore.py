from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import MagicMock, Mock

import pytest

from mycelium.tests.test_chat_api import post_chat
from spore.engine import EXHAUSTED, SporeEngine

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
    ("drafts", "accepted", "cost"),
    [
        (["def answer(): pass"], "def answer(): pass", 1.8),
        (["In conclusion", "def answer(): pass"], "def answer(): pass", 1.8),
        # A reply pays for the turn; an outage or a firewall stop pays nothing.
        (["In conclusion"] * 3, "[FIREWALL REJECTION]", 0.0),
        ([None], "[System] LLM offline.", 0.0),
    ],
)
def test_turn_sends_actual_drag_and_keeps_technical_retry_policy(drafts, accepted, cost):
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
    assert engine.physics.energy.stamina == pytest.approx(100.0 - cost)


def test_a_fenced_sample_keeps_its_code_and_prose_firewall():
    engine = SporeEngine(db_path=":memory:")
    engine.llm = Mock()
    # Spore bans these words in prose; a snippet is quoted material, not the kernel's own voice.
    engine.llm.generate.return_value = (
        "The snippet keeps its indentation:\n\n"
        "```python\n"
        "def delve(here_is_the_code):\n"
        "    return 'symphony'\n"
        "```\n\n"
        "It returns the name unchanged."
    )

    reply = engine.process_input("Show the snippet.")

    assert reply == engine.llm.generate.return_value
    assert "    return 'symphony'" in reply
    assert engine.llm.generate.call_count == 1


def test_a_banned_phrase_in_the_prose_around_code_still_trips_the_firewall():
    engine = SporeEngine(db_path=":memory:")
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "Let's dive in.\n\n```\ndef ok(): pass\n```",
        "```\ndef ok(): pass\n```",
    ]

    assert engine.process_input("Show the snippet.") == "```\ndef ok(): pass\n```"
    # The rejected draft costs the retry, and only the cleaned draft is charged.
    assert engine.llm.generate.call_count == 2


def test_depleted_kernel_refuses_work_rests_and_answers_again():
    engine = SporeEngine(db_path=":memory:")
    engine.llm = Mock()
    engine.llm.generate.return_value = "def tick(): pass"

    # Drive the tank down through the ordinary chat path until it runs dry.
    turns = 0
    while engine.physics.energy.stamina > 0.0:
        assert engine.process_input("Define a function.") == "def tick(): pass"
        turns += 1
    assert turns == 84

    calls, cortisol = engine.llm.generate.call_count, engine.physics.energy.cortisol
    assert engine.process_input("Define the next function.") == EXHAUSTED
    assert "/rest" in EXHAUSTED
    assert engine.physics.energy.stamina == 0.0
    # A refused command reaches no model and leaves the chemistry where it was.
    assert engine.llm.generate.call_count == calls
    assert engine.physics.energy.cortisol == cortisol

    assert "recovered to 45" in engine.process_input("/rest")
    assert engine.physics.energy.stamina == 45.0
    assert engine.physics.energy.cortisol == cortisol

    assert engine.process_input("Define a function.") == "def tick(): pass"
    assert engine.physics.energy.stamina == pytest.approx(43.8)


def test_rest_is_refused_while_the_kernel_has_charge():
    engine = SporeEngine(db_path=":memory:")
    engine.llm = Mock()

    assert "still has charge" in engine.process_input("/rest")
    assert engine.physics.energy.stamina == 100.0
    assert not engine.llm.generate.called


def test_low_stamina_asks_for_brief_exact_work():
    engine = SporeEngine(db_path=":memory:")
    engine.physics.energy.stamina = 20.0
    engine.llm = Mock()
    engine.llm.generate.return_value = "def ok(): pass"

    assert engine.process_input("Define a function.") == "def ok(): pass"

    prompt = engine.llm.generate.call_args.args[0]
    assert "[STAMINA] ATP is low." in prompt
    assert "[PHYSICS] Drag" in prompt
    assert engine.physics.energy.stamina == pytest.approx(18.8)


def test_http_path_surfaces_exhaustion_and_rest(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from spore import api

    engine = SporeEngine(db_path=str(tmp_path / "spore.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = "def held(): pass"
    monkeypatch.setattr(api, "engine", engine)
    engine.physics.energy.stamina = 0.0

    status, result = post_chat(api.app, message="Define a function.")
    assert (status, result["response"]) == (200, EXHAUSTED)
    assert result["vitals"]["stamina"] == 0.0

    status, result = post_chat(api.app, message="/rest")
    assert status == 200
    assert result["vitals"]["stamina"] == 45.0
    assert not engine.llm.generate.called

    status, result = post_chat(api.app, message="Define a function.")
    assert (status, result["response"]) == (200, "def held(): pass")
    assert result["vitals"]["stamina"] == pytest.approx(43.8)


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
