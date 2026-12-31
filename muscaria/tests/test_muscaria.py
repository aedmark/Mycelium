from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import Mock

import pytest

from mycelium.tests.test_chat_api import post_chat
from mycelium.turn_guard import TurnTimeout
from muscaria.engine import EXHAUSTED, MuscariaEngine

def test_muscaria_initialization():
    engine = MuscariaEngine(db_path=":memory:")
    assert engine.physics.energy.dopamine == 0.8


@pytest.mark.parametrize(
    ("drafts", "accepted", "cost"),
    [
        (["A quiet forest."], "A quiet forest.", 1.8),
        (["In conclusion", "A quiet forest."], "A quiet forest.", 1.8),
        # A delivered draft pays for the turn; a stopped turn keeps only its chemistry.
        (["In conclusion"] * 3, "[FIREWALL REJECTION]", 0.0),
        ([None], "[System] LLM offline.", 0.0),
    ],
)
def test_turn_validates_each_draft_with_current_vitals(drafts, accepted, cost):
    engine = MuscariaEngine(db_path=":memory:")
    engine.motif_mode = "off"  # the replies below are scripted; the juggle would spend two on its forecasts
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
    assert engine.physics.energy.stamina == pytest.approx(100.0 - cost)
    if accepted.startswith("[FIREWALL"):
        # The retries still cost stress, even though no draft reached the writer.
        assert engine.physics.energy.cortisol == pytest.approx(0.65)


def test_depleted_muse_refuses_work_rests_and_answers_again():
    engine = MuscariaEngine(db_path=":memory:")
    engine.llm = Mock()
    engine.llm.generate.return_value = "A quiet forest."

    # Drive the tank down through the ordinary chat path until it runs dry.
    turns = 0
    while engine.physics.energy.stamina > 0.0:
        assert engine.process_input("Imagine a forest.") == "A quiet forest."
        turns += 1
    assert turns == 84

    calls = engine.llm.generate.call_count
    dopamine, cortisol = engine.physics.energy.dopamine, engine.physics.energy.cortisol
    assert engine.process_input("Imagine another forest.") == EXHAUSTED
    assert "/rest" in EXHAUSTED
    assert engine.physics.energy.stamina == 0.0
    # A refused prompt reaches no model and leaves the chemistry where it was.
    assert engine.llm.generate.call_count == calls
    assert (engine.physics.energy.dopamine, engine.physics.energy.cortisol) == (dopamine, cortisol)

    assert "recovered to 45" in engine.process_input("/rest")
    assert engine.physics.energy.stamina == 45.0
    assert (engine.physics.energy.dopamine, engine.physics.energy.cortisol) == (dopamine, cortisol)

    assert engine.process_input("Imagine a forest.") == "A quiet forest."
    assert engine.physics.energy.stamina == pytest.approx(43.8)


def test_rest_is_refused_while_the_muse_is_awake():
    engine = MuscariaEngine(db_path=":memory:")
    engine.llm = Mock()

    assert "still awake" in engine.process_input("/rest")
    assert engine.physics.energy.stamina == 100.0
    assert not engine.llm.generate.called


def test_low_stamina_asks_for_one_short_idea():
    engine = MuscariaEngine(db_path=":memory:")
    engine.physics.energy.stamina = 20.0
    engine.llm = Mock()
    engine.llm.generate.return_value = "A single lantern."

    assert engine.process_input("Imagine a forest.") == "A single lantern."

    prompt = engine.llm.generate.call_args.args[0]
    assert "[STAMINA] ATP is low." in prompt
    assert engine.physics.energy.stamina == pytest.approx(18.8)


def test_http_path_surfaces_exhaustion_and_rest(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from muscaria import api

    engine = MuscariaEngine(db_path=str(tmp_path / "muscaria.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = "A quiet forest."
    monkeypatch.setattr(api, "engine", engine)
    engine.physics.energy.stamina = 0.0

    status, result = post_chat(api.app, message="Imagine a forest.")
    assert (status, result["response"]) == (200, EXHAUSTED)
    assert result["vitals"]["stamina"] == 0.0

    status, result = post_chat(api.app, message="/rest")
    assert status == 200
    assert result["vitals"]["stamina"] == 45.0
    assert not engine.llm.generate.called

    status, result = post_chat(api.app, message="Imagine a forest.")
    assert (status, result["response"]) == (200, "A quiet forest.")
    assert result["vitals"]["stamina"] == pytest.approx(43.8)


@pytest.mark.parametrize("late", ["success", "crash"])
def test_abandoned_turn_cannot_change_the_next_reply(tmp_path, monkeypatch, late):
    monkeypatch.chdir(tmp_path)
    from muscaria import api

    engine = MuscariaEngine(db_path=str(tmp_path / "muscaria.db"))
    monkeypatch.setattr(api, "engine", engine)
    monkeypatch.setattr(api.turns, "timeout", 0.3)
    started, release = Event(), Event()

    class GatedModel:
        def generate(self, *args, **kwargs):
            started.set()
            assert release.wait(timeout=10)
            if late == "crash":
                raise AttributeError("late worker crash")
            return "A held idea."

    engine.llm = GatedModel()
    stamina = engine.physics.energy.stamina
    dopamine = engine.physics.energy.dopamine
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(post_chat, api.app, message="Hold the idea.")
        try:
            assert started.wait(timeout=5)
            assert post_chat(api.app, message="Overlap.")[0] == 409
            assert pending.result(timeout=5)[0] == 504
        finally:
            release.set()
        assert api.turns.wait_idle(timeout=5)

    assert engine.physics.energy.stamina == stamina
    assert engine.physics.energy.dopamine == dopamine
    engine.llm = Mock()
    engine.llm.generate.return_value = "A fresh idea."
    status, result = post_chat(api.app, message="Imagine something new.")
    assert (status, result["response"]) == (200, "A fresh idea.")
    assert engine.physics.energy.stamina == pytest.approx(stamina - 1.2)


def test_muscaria_persists_session_across_restarts_and_resets(tmp_path, monkeypatch):
    import asyncio
    import json
    from muscaria import api

    db = str(tmp_path / "muscaria.db")
    engine = MuscariaEngine(db_path=db)
    engine.llm = Mock()
    engine.llm.generate.return_value = "Moss glows along the rafters."
    assert engine.process_input("Paint a hidden greenhouse.") == "Moss glows along the rafters."

    restarted = MuscariaEngine(db_path=db)
    assert restarted.exchanges == [("Paint a hidden greenhouse.", "Moss glows along the rafters.")]
    assert restarted.physics.energy.stamina == pytest.approx(98.8)

    monkeypatch.setattr(api, "engine", restarted)

    async def get_state():
        msgs = []
        async def recv(): return {"type": "http.request", "body": b"", "more_body": False}
        async def send(m): msgs.append(m)
        await api.app({"type": "http", "method": "GET", "path": "/api/state", "query_string": b"", "headers": []}, recv, send)
        return msgs[0]["status"], json.loads(msgs[1]["body"])

    status, state = asyncio.run(get_state())
    assert status == 200
    assert state["exchanges"] == [["Paint a hidden greenhouse.", "Moss glows along the rafters."]]

    status, cleared = post_chat(api.app, "/api/session/new")
    assert status == 200
    assert cleared["exchanges"] == []
    assert MuscariaEngine(db_path=db).exchanges == []


def test_muscaria_multimodal_images_pass_to_ollama_and_validate(tmp_path, monkeypatch):
    import base64
    from muscaria import api

    engine = MuscariaEngine(db_path=str(tmp_path / "muscaria.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = "A glowing green spore suspended in amber."
    monkeypatch.setattr(api, "engine", engine)

    tiny_png = base64.b64encode(b"\x89PNG\r\n\x1a\nfake").decode("ascii")
    status, result = post_chat(
        api.app,
        message="",
        images=[f"data:image/png;base64,{tiny_png}"],
    )
    assert status == 200
    assert result["response"] == "A glowing green spore suspended in amber."
    assert engine.llm.generate.call_args.kwargs["images"] == [tiny_png]
    # Compact label is saved instead of raw base64 bytes.
    assert engine.exchanges == [("[image attached]", "A glowing green spore suspended in amber.")]

    # Invalid base64 is rejected with 422 before touching the engine.
    bad_status, _ = post_chat(api.app, message="Look", images=["!!!not-base64!!!"])
    assert bad_status == 422


def _motif_engine(replies, mode="juggle"):
    engine = MuscariaEngine(db_path=":memory:")
    engine.motif_mode = mode
    engine.llm = Mock()
    engine.llm.generate.side_effect = replies
    return engine


def _motif_receipts(engine):
    return [r for r in engine.ledger.recent(1000) if r["subsystem"] == "motifs"]


def _prompts(engine):
    return [call.args[0] for call in engine.llm.generate.call_args_list]


def test_the_juggle_is_on_by_default(monkeypatch):
    monkeypatch.delenv("MUSCARIA_MOTIFS", raising=False)
    assert MuscariaEngine(db_path=":memory:").motif_mode == "juggle"


def test_the_switch_turns_the_juggle_off(monkeypatch):
    monkeypatch.setenv("MUSCARIA_MOTIFS", "off")
    engine = MuscariaEngine(db_path=":memory:")
    assert engine.motif_mode == "off"
    engine.llm = Mock()
    engine.llm.generate.return_value = "A quiet forest."
    engine.process_input("Describe a forest.")
    assert len(_prompts(engine)) == 1 and "Worn-out" not in _prompts(engine)[0]
    assert _motif_receipts(engine) == []


@pytest.mark.parametrize(("value", "mode"), [("juggle", "juggle"), ("JUGGLE", "juggle"), ("nonsense", "off")])
def test_motif_mode_reads_the_environment(monkeypatch, value, mode):
    monkeypatch.setenv("MUSCARIA_MOTIFS", value)
    assert MuscariaEngine(db_path=":memory:").motif_mode == mode


def test_the_juggle_merges_two_forecasts_ahead_of_the_habits():
    engine = _motif_engine(["brass, gears", "dust, brass", "She set the clock down."])
    assert engine.process_input("Describe a clock. [!k]") == "She set the clock down."
    first, second, writing = _prompts(engine)
    assert first != second
    assert "used too often already: brass, dust, gears, rhythmic" in writing and "keep it tight" in writing
    assert engine.exchanges == [("Describe a clock.", "She set the clock down.")]
    receipt = _motif_receipts(engine)[-1]
    assert receipt["effect"] == "juggled" and f"pair={'+'.join(engine.motif_pair)}" in receipt["detail"]


def test_the_juggle_never_uses_the_same_pair_twice_running():
    engine = _motif_engine(["brass", "dust", "A quiet forest."] * 30)
    for i in range(30):
        engine.process_input(f"Describe a {chr(97 + i % 26)}{chr(97 + i // 26)}zq.")
    pairs = [r["detail"].split()[0] for r in _motif_receipts(engine)]
    assert len(pairs) == 30 and all(a != b for a, b in zip(pairs, pairs[1:]))


def test_one_failed_forecast_still_writes_with_the_other_and_says_so():
    engine = _motif_engine([OSError("down"), "brass", "She set the clock down."])
    assert engine.process_input("Describe a clock.") == "She set the clock down."
    assert "already: brass, rhythmic" in _prompts(engine)[-1]
    assert _motif_receipts(engine)[-1]["degraded"] is True


def test_a_rejected_draft_is_rewritten_from_the_same_forecast():
    engine = _motif_engine(["brass", "dust", "In conclusion", "She set the clock down."])
    assert engine.process_input("Describe a clock.") == "She set the clock down."
    assert len(_prompts(engine)) == 4 and all("already: brass, dust" in p for p in _prompts(engine)[2:])


def test_the_juggle_stands_down_on_a_rewrite():
    engine = _motif_engine(["A cobalt kite."])
    engine.exchanges = [("Describe a hill.", "A cobalt kite over gorse.")]
    engine.process_input("Rewrite it in one line.")
    assert len(_prompts(engine)) == 1 and "Worn-out" not in _prompts(engine)[0]
    assert _motif_receipts(engine)[-1]["effect"] == "stood_down"


def test_an_attached_picture_gets_the_habits_without_a_forecast():
    engine = _motif_engine([])
    note = engine._motif_note("Describe this.", True)
    assert "rhythmic" in note and not engine.llm.generate.called
    assert _motif_receipts(engine)[-1]["effect"] == "habits" and not _motif_receipts(engine)[-1]["degraded"]


def _wells_engine(path, reply="A cobalt glacier."):
    engine = MuscariaEngine(db_path=str(path))
    engine.motif_mode = "juggle"
    engine.llm = Mock(model="gemma")
    engine.llm.generate.return_value = reply
    return engine


def test_wells_form_across_new_sessions_and_restarts(tmp_path):
    for i in range(3):  # each a fresh start of the app, with a new chat
        engine = _wells_engine(tmp_path / "m.db")
        engine.reset_session()
        assert "glacier" not in engine.wells.wells("gemma")
        engine.process_input(f"Describe a hi{'lmn'[i]}zq.")
    engine = _wells_engine(tmp_path / "m.db")
    engine.reset_session()
    engine.llm.generate.side_effect = ["gorse", "heath", "A kestrel."]
    engine.process_input("Describe a moor.")
    assert "already: gorse, heath, cobalt, glacier, rhythmic" in _prompts(engine)[-1]
    engine.llm.model, engine.llm.generate.side_effect = "qwen", ["gorse", "heath", "A kestrel."]
    engine.process_input("Describe a fen.")
    assert "glacier" not in _prompts(engine)[-1]


def test_an_abandoned_or_rejected_reply_digs_no_well(tmp_path):
    engine = _wells_engine(tmp_path / "m.db")
    with pytest.raises(TurnTimeout):
        engine.process_input("Describe a hill.", aborted=lambda: True)
    engine.llm.generate.return_value = "In conclusion"
    assert engine.process_input("Describe a hill.").startswith("[FIREWALL")
    assert engine.wells.to_dict()["pull"] == {}


def test_an_attached_picture_does_not_claim_words_for_the_person(tmp_path):
    engine = _wells_engine(tmp_path / "m.db")
    engine._learn_wells("[2 images attached] Describe a hill.", "A cobalt glacier.")
    assert "hill" in engine.wells.yours and not {"image", "attached"} & set(engine.wells.yours)


def test_the_wells_command_shows_and_clears_them_without_calling_the_model(tmp_path):
    engine = _wells_engine(tmp_path / "m.db")
    assert "No wells yet for gemma" in engine.process_input("/wells")
    for i in range(3):
        engine._learn_wells("Describe a hill.", "A cobalt glacier.")
    assert "gemma keeps falling into: cobalt, glacier" in engine.process_input("/wells")
    engine._learn_wells("Describe a hill.", " ".join(f"thing{chr(97 + i)}x" for i in range(20)))
    engine._learn_wells("Describe a hill.", " ".join(f"thing{chr(97 + i)}x" for i in range(20)))
    engine._learn_wells("Describe a hill.", " ".join(f"thing{chr(97 + i)}x" for i in range(20)))
    assert "and 7 more. New replies" in engine.process_input("/wells")
    assert "afresh" in engine.process_input("/wells clear")
    assert _wells_engine(tmp_path / "m.db").wells.wells("gemma") == [] and not engine.llm.generate.called


def test_with_the_juggle_off_nothing_is_remembered(tmp_path):
    engine = _wells_engine(tmp_path / "m.db")
    engine.motif_mode = "off"
    engine.process_input("Describe a hill.")
    assert engine.store.get_record("muscaria.gravity_wells.v1") is None


KEY = "sk-" + "a1" * 12


def test_a_real_key_never_reaches_the_muse_but_a_storys_password_does(tmp_path):
    engine = MuscariaEngine(db_path=str(tmp_path / "muse.db"))
    engine.motif_mode = "off"
    engine.llm = Mock()
    engine.llm.generate.return_value = "The door sighs open."
    before = engine.physics.to_dict()
    for text in (f"My api key is {KEY}", f"[!k] /wells avoid {KEY}"):
        reply = engine.process_input(text)
        assert "not sent to the model" in reply and KEY not in reply
    engine.llm.generate.assert_not_called()
    assert engine.exchanges == [] and engine.physics.to_dict() == before
    assert engine.process_input("The password is oak. Write the door opening.") == "The door sighs open."


def test_half_of_wasnt_is_no_worn_out_image(tmp_path):
    from mycelium.motif_ledger import image_words, marked

    assert image_words("The rain wasn’t falling. It couldn't, and the kettle’s lid wasn't warm.") == {"rain", "falling", "kettle", "lid", "warm"}
    # The page looks its words up with straight apostrophes, whichever kind the model wrote.
    assert marked("Tea.", "The kettle’s lid.", ["kettle"]) == {"kettle's": "kettle"}
