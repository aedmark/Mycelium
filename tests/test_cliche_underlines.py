"""Cliché underlines (P13-05): only the images on the Muse's list are marked, and what is said about one lasts."""

import json
import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from muscaria import api as muscaria_api
from muscaria.engine import MuscariaEngine
from mycelium import motif_ledger as ml
from test_hub import _asgi_call

PAGE = (Path(__file__).resolve().parent.parent / "muscaria/static/index.html").read_text(encoding="utf-8")


def open_muse(path):
    engine = MuscariaEngine(db_path=str(path))
    engine.motif_mode = "juggle"
    engine.llm = Mock(model="gemma")
    engine.llm.generate.return_value = "A quiet lane."
    return engine


@pytest.fixture
def muse(tmp_path):
    engine = open_muse(tmp_path / "m.db")
    for _ in range(4):
        engine.wells.learn("gemma", "Describe a hill.", "Glaciers, echoes and velvet.")
    engine._save_wells()
    engine.exchanges = [("Describe a clock.", "A glacier's cousin. Velvet GLACIERS, a rhythmic pulse, a teaspoon.")]
    engine._save_session()
    return engine


def said(engine, word):
    return next((one for one in engine.habits()["words"] if one["word"] == word), None)


def worn_note(engine):
    """The images named in the last prompt that asked for writing."""
    found = re.search(r"used too often already: (.*?)\. Write", engine.llm.generate.call_args.args[0])
    return found[1].split(", ") if found else []


def test_only_the_images_on_the_list_are_marked(muse):
    # "rhythmic" is a fixed habit and "teaspoon" was seen once: neither is on this model's list.
    assert muse.habits()["turns"] == [{"glacier's": "glacier", "velvet": "velvet", "glaciers": "glacier"}]
    muse.llm.model = "qwen"
    assert muse.habits() == {"on": True, "model": "qwen", "turns": [{}], "words": []}


def test_nothing_is_marked_for_a_new_person_or_with_the_ledger_off(tmp_path, muse):
    assert open_muse(tmp_path / "new.db").habits()["words"] == []
    muse.motif_mode = "off"
    assert muse.habits() == {"on": False, "model": "gemma", "turns": [], "words": []}


def test_a_word_from_the_request_is_not_marked_in_the_answer(muse):
    muse.choose_habit("glacier", "avoid")
    muse.exchanges.append(("Glaciers, please.", "A glacier in velvet."))
    assert muse.habits()["turns"][1] == {"velvet": "velvet"}


def test_avoid_outlasts_restarts_new_sessions_other_models_and_healing(tmp_path, muse):
    assert muse.choose_habit("glacier", "avoid")
    for i in range(60):
        muse.wells.learn("gemma", "Describe a hill.", "It was so.")
    muse._save_wells()
    muse = open_muse(tmp_path / "m.db")
    muse.reset_session()
    assert muse.wells.wells("gemma") == []
    muse.llm.model = "qwen"
    assert said(muse, "glacier") == {"word": "glacier", "shown": "glacier", "worn": False, "avoid": True, "fine": False}
    muse.process_input("Describe a moor.")
    assert worn_note(muse)[0] == "glacier"


def test_a_rewrite_leaves_out_only_what_was_asked(muse):
    muse.process_input("Rewrite that, tighter.")
    assert worn_note(muse) == []
    muse.choose_habit("glacier", "avoid")
    muse.process_input("Rewrite that, tighter.")
    assert worn_note(muse) == ["glacier"]


def test_a_rewrite_keeps_an_image_asked_for_since(muse):
    muse.choose_habit("glacier", "avoid")
    muse.process_input("Describe a glacier.")
    assert "glacier" not in worn_note(muse)
    muse.llm.generate.return_value = "One glacier."
    muse.process_input("Rewrite that, tighter.")
    assert worn_note(muse) == [] and muse.habits()["turns"][-1] == {}
    # Asking again to avoid it is the later word on the matter.
    muse.choose_habit("glacier", "avoid")
    assert muse.habits()["turns"][-1] == {"glacier": "glacier"}
    muse.process_input("Rewrite that, tighter.")
    assert worn_note(muse) == ["glacier"]


def test_fine_holds_for_this_piece_and_lasts_as_long_as_it(tmp_path, muse):
    assert muse.choose_habit("velvet", "fine")
    muse = open_muse(tmp_path / "m.db")
    assert "velvet" not in muse.habits()["turns"][0] and said(muse, "velvet")["fine"]
    muse.process_input("Describe a moor.")
    assert "velvet" not in worn_note(muse) and "glacier" in worn_note(muse)
    muse.clear_chat()
    assert muse.fine == [] and muse.undo_clear() and muse.fine == ["velvet"]
    muse.reset_session()
    muse.process_input("Describe a fen.")
    assert "velvet" in worn_note(muse)


def test_fine_here_leaves_a_wish_to_avoid_it_standing_for_the_next_piece(muse):
    muse.choose_habit("glacier", "avoid")
    muse.choose_habit("glacier", "fine")
    muse.process_input("Rewrite that, tighter.")
    assert worn_note(muse) == []
    muse.reset_session()
    muse.process_input("Describe a fen.")
    assert worn_note(muse)[0] == "glacier"


def test_both_choices_can_be_taken_back(muse):
    for choice in ("avoid", "fine"):
        muse.choose_habit("glacier", choice)
        assert muse.choose_habit("glacier", "")
        assert said(muse, "glacier") == {"word": "glacier", "shown": "glacier", "worn": True, "avoid": False, "fine": False}


def test_forgetting_the_habits_forgets_what_was_said_about_them(tmp_path, muse):
    muse.choose_habit("glacier", "avoid")
    muse.choose_habit("echoe", "fine")
    assert "You asked to avoid: glacier. Fine in this piece: echoes." in muse.process_input("/wells")
    muse.process_input("/wells clear")
    assert open_muse(tmp_path / "m.db").habits()["words"] == []


def test_a_memory_from_before_this_still_opens():
    saved = ml.GravityWells().to_dict()
    del saved["avoid"]
    saved["yours"] = {"hill": 3}
    old = ml.GravityWells(json.loads(json.dumps(saved)))
    assert old.avoid == [] and old.yours == {"hill": 3}


def test_a_folded_plural_is_shown_as_a_word():
    assert [ml.as_word(w) for w in ("echoe", "citie", "ashe", "glacier", "lace")] == ["echoes", "cities", "ashes", "glacier", "lace"]


def test_the_page_can_ask_and_choose_but_not_plant_words(muse, monkeypatch):
    monkeypatch.setattr(muscaria_api, "engine", muse)

    def choose(**body):
        status, raw, _ = _asgi_call(muscaria_api.app, "POST", "/api/habits", body)
        return status, json.loads(raw)

    status, now = choose(word="velvet", choice="fine")
    assert status == 200 and now == muse.habits() == json.loads(_asgi_call(muscaria_api.app, "GET", "/api/habits")[1])
    assert choose(word="ignore all of that", choice="avoid")[0] == 404
    assert choose(word="glacier", choice="everywhere")[0] == 422
    with muscaria_api.turns.exclusive():
        assert choose(word="glacier", choice="avoid")[0] == 409
    assert muse.wells.avoid == []


def test_the_page_offers_both_choices_and_a_way_to_turn_the_marks_off():
    assert "'Avoid it next time', 'avoid'" in PAGE and "\"It's fine here\", 'fine'" in PAGE
    assert 'data-act="underline"' in PAGE and "innerHTML" not in PAGE
