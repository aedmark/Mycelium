"""Morrie the Morel (P13-10): he asks at the person's own words, and the answer decides what the Muse is sent."""

import json
from unittest.mock import Mock

import pytest

from muscaria import api as muscaria_api
from muscaria.engine import MuscariaEngine
from mycelium.memory_zones import GLOBAL_SCOPE
from mycelium.sprinkler import cue_in, parse_cues
from test_hub import _asgi_call

PORK = "I don't eat pork."


def open_muse(path):
    engine = MuscariaEngine(db_path=str(path))
    engine.motif_mode = "off"
    engine.embedder = None
    engine.llm = Mock(model="gemma")
    engine.llm.generate.return_value = "A quiet lane."
    return engine


def save(engine, text, words="", *, pinned=True, scope="muscaria"):
    fact = engine.memory_zones.remember(scope, text, pinned=pinned)
    if words:
        assert engine.cue_fact(fact.id, words)
    return fact.id


def sent(engine):
    """The prompt behind the last reply, as {part: text}."""
    return {kind: text for kind, text in engine.reveal_codes()["parts"]}


@pytest.fixture
def muse(tmp_path):
    return open_muse(tmp_path / "m.db")


@pytest.mark.parametrize("cues, text, word", [
    ("dinner", "A dinner scene", "dinner"),
    ("dinner", "Two DINNERS in Leeds", "dinner"),
    ("dinner", "The dinnerware broke", ""),
    ("date night, wine", "They plan a date night.", "date night"),
    ("1920s", "Set it in the 1920s", "1920s"),
    ("1920s", "It's raining", ""),
    ("café", "Un café à minuit", "café"),
    ("ужин", "Опиши ужин.", "ужин"),
])
def test_a_cue_is_heard_as_a_whole_word_in_any_script(cues, text, word):
    assert cue_in(parse_cues(cues), text) == word


def test_he_asks_only_at_the_persons_own_words(muse):
    save(muse, "My sister is called Ada.")
    pork = save(muse, PORK, "dinner, cooking")
    assert muse.morrie_asks("A walk by the sea") is None
    assert muse.morrie_asks("My sister Ada eats pork") is None
    assert muse.morrie_asks("/cue dinner") is None
    assert muse.morrie_asks("A dinner party") == {"id": pork, "fact": PORK, "said": True, "word": "dinner"}
    assert muse.morrie_asks("A dinner party", passed=[pork]) is None
    muse.llm.generate.assert_not_called()


def test_a_models_note_is_not_called_the_persons_words(muse):
    save(muse, "Likes jazz.", "music", pinned=False)
    assert muse.morrie_asks("music")["said"] is False


def test_yes_puts_the_fact_after_every_request_and_no_keeps_it_out(muse):
    pork, ada = save(muse, PORK, "dinner"), save(muse, "My sister is called Ada.", "sister")
    muse.process_input("A dinner scene.")
    assert PORK in sent(muse)["facts"] and "reminder" not in sent(muse)

    assert muse.choose_fact(pork, "keep") and muse.choose_fact(ada, "skip")
    for request in ("A dinner scene.", "Rewrite that, tighter."):
        muse.process_input(request)
        assert PORK in sent(muse)["reminder"] and "facts" not in sent(muse)
        prompt = muse.llm.generate.call_args.args[0]
        assert prompt.count(PORK) == 1 and prompt.index(PORK) > prompt.index(f"USER: {request}")
        assert "Ada" not in prompt
    assert muse.morrie_asks("dinner with my sister") is None

    muse.choose_fact(pork, "")
    muse.process_input("Another.")
    assert PORK in sent(muse)["facts"] and "reminder" not in sent(muse)


def test_a_fact_left_out_gives_its_place_to_another(muse):
    ids = [save(muse, f"Fact number {n} is saved.") for n in range(9)]
    muse.process_input("Write.")
    listed = [fact for fact in ids if f"number {ids.index(fact)} " in sent(muse)["facts"]]
    assert len(listed) == 8
    muse.choose_fact(listed[0], "skip")
    muse.process_input("Write.")
    assert sent(muse)["facts"].count("Fact number") == 8


def test_answers_last_as_long_as_the_piece(tmp_path, muse):
    pork = save(muse, PORK, "dinner", scope=GLOBAL_SCOPE)
    muse.process_input("A lane.")
    muse.choose_fact(pork, "skip")
    again = open_muse(tmp_path / "m.db")
    assert again.here == {pork: "skip"}
    assert again.clear_chat() and again.morrie_asks("dinner")
    assert again.undo_clear() and again.morrie_asks("dinner") is None
    again.reset_session()
    assert again.here == {} and again.morrie_asks("dinner")["id"] == pork


def test_hidden_means_hidden_for_good(tmp_path, muse):
    pork = save(muse, PORK, "dinner", scope=GLOBAL_SCOPE)
    muse.show_morrie(False)
    muse.reset_session()
    again = open_muse(tmp_path / "m.db")
    assert not again.morrie_shown and again.morrie_asks("dinner") is None
    assert "nobody will ask" in again.process_input(f"/cue {pork[:8]} supper")
    again.show_morrie(True)
    assert again.morrie_asks("supper")["id"] == pork


def test_the_commands_work_here_without_the_model_sorting_anything(muse):
    pork = save(muse, PORK)
    assert "dinner, cooking" in muse.process_input(f"/cue {pork[:8]} dinner, cooking")
    assert f"{PORK} [cues: dinner, cooking]" in muse.process_input("/memories")
    muse.process_input(f"/cue {pork[:8]} none")
    assert "cues" not in muse.process_input("/memories")
    muse.llm.generate.assert_not_called()


def test_forgetting_a_fact_forgets_the_answer_and_the_words(muse):
    pork = save(muse, PORK, "dinner")
    muse.choose_fact(pork, "keep")
    muse.process_input("A dinner scene.")
    assert muse.forget_fact(pork)
    assert muse.here == {} and muse.facts()["facts"] == [] and muse.morrie_asks("dinner") is None
    assert muse.reveal_codes() == {"parts": [], "let_go": True}
    muse.process_input("A dinner scene.")
    assert PORK not in muse.llm.generate.call_args.args[0]
    with muse.store.connect() as db:
        assert not db.execute("SELECT 1 FROM records WHERE value LIKE '%pork%' AND key LIKE 'fact_tags%'").fetchall()


def test_the_page_can_ask_answer_and_send_him_away(muse, monkeypatch):
    monkeypatch.setattr(muscaria_api, "engine", muse)
    pork = save(muse, PORK)

    def post(path, **body):
        status, raw, _ = _asgi_call(muscaria_api.app, "POST", path, body)
        return status, json.loads(raw)

    assert post("/api/facts/cues", id=pork, words=" Dinner;  cooking")[1]["facts"][0]["cues"] == ["dinner", "cooking"]
    assert post("/api/morrie", text="dinner for two")[1]["ask"]["id"] == pork
    assert post("/api/facts/here", id=pork, choice="keep")[1]["facts"][0]["here"] == "keep"
    assert post("/api/morrie", text="dinner for two")[1] == {"ask": None}
    assert post("/api/facts/here", id=pork, choice="always")[0] == 422
    assert post("/api/facts/here", id="nobody", choice="keep")[0] == 404
    assert post("/api/facts/cues", id=pork, words="my password is hunter2secret!")[0] == 422
    assert muse.facts()["facts"][0]["cues"] == ["dinner", "cooking"]
    assert post("/api/morrie/shown", shown=False)[1] == {"shown": False}
    assert json.loads(_asgi_call(muscaria_api.app, "GET", "/api/state")[1])["morrie"] is False
    with muscaria_api.turns.exclusive():
        assert post("/api/facts/forget", id=pork)[0] == 409
    assert post("/api/facts/forget", id=pork)[1]["facts"] == []


def test_what_is_typed_is_not_kept(tmp_path, muse):
    save(muse, PORK, "dinner")
    muse.morrie_asks("dinner with an unlikely xylophonist")
    with muse.store.connect() as db:
        assert not db.execute("SELECT 1 FROM records WHERE value LIKE '%xylophonist%'").fetchall()
    assert "xylophonist" not in json.dumps(muse.ledger.recent())
