"""A new picture is answered from what it shows now, and the page keeps showing the ones already sent."""

from __future__ import annotations

import base64
import json
from unittest.mock import Mock

import pytest

from muscaria import api
from muscaria.engine import NEW_PICTURE, PAST_PICTURE, MuscariaEngine

CORRIDOR = "A vaulted brick corridor under jaundiced light."
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\none").decode()
JPEG = base64.b64encode(b"\xff\xd8\xfftwo").decode()


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSCARIA_MOTIFS", "off")
    engine = MuscariaEngine(db_path=str(tmp_path / "m.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = "A pale blue diamond."
    monkeypatch.setattr(api, "engine", engine)
    return engine


def sent(engine):
    return engine.llm.generate.call_args


def test_a_new_picture_is_not_sent_with_the_last_ones_description(engine):
    engine.exchanges = [("[image attached] Describe this image", CORRIDOR), ("Make it a poem", "Rust sings.")]
    engine.process_input("Describe this image", images=[PNG])
    prompt = sent(engine).args[0]
    assert CORRIDOR not in prompt
    assert "Rust sings." in prompt
    assert prompt.index(PAST_PICTURE) < prompt.index(NEW_PICTURE) < prompt.index("USER: Describe this image")
    assert "[image attached]" not in prompt
    assert sent(engine).kwargs["images"] == [PNG]


def test_nor_is_a_description_recalled_from_further_back(engine):
    engine.exchanges = [("[2 images attached] Describe the corridor image", CORRIDOR)] + [("Hi", "Hello.")] * 8
    engine.process_input("Describe the corridor image", images=[PNG])
    assert CORRIDOR not in sent(engine).args[0]


def test_a_question_about_the_last_picture_still_has_its_description(engine):
    engine.exchanges = [("[image attached] Describe this image", CORRIDOR)]
    engine.process_input("What colour was the light?")
    prompt = sent(engine).args[0]
    assert CORRIDOR in prompt and PAST_PICTURE in prompt and NEW_PICTURE not in prompt
    assert "images" not in sent(engine).kwargs


def test_pictures_come_back_after_a_restart_and_go_with_the_session(engine, monkeypatch):
    engine.process_input("Hello")
    engine.process_input("Describe these", images=[PNG, JPEG])
    again = MuscariaEngine(db_path=engine.db_path)
    monkeypatch.setattr(api, "engine", again)
    assert json.loads(api.state().body)["pictures"] == {"1": 2}
    first, second = api.picture(1, 0), api.picture(1, 1)
    assert (first.media_type, second.media_type) == ("image/png", "image/jpeg")
    assert first.body == base64.b64decode(PNG)
    assert [api.picture(*at).status_code for at in ((0, 0), (1, 2), (1, -1), (-1, 0), (9, 0))] == [404] * 5
    again.reset_session()
    for _ in range(2):
        again.exchanges.append(("[image attached] Hi", "Hello."))
    assert again.pictures(1) == []


def test_only_pictures_are_served(engine):
    engine.process_input("Look", images=[base64.b64encode(b"<svg onload=alert(1)>").decode()])
    assert api.picture(0, 0).status_code == 404


def test_a_failed_turn_keeps_no_picture(engine):
    engine.llm.generate.side_effect = OSError("offline")
    engine.process_input("Look", images=[PNG])
    assert engine.exchanges == [] and engine.store.get_record("muscaria.pictures.v1.0") is None


def test_clearing_records_needs_a_prefix(engine):
    engine.store.put_record("muscaria.pictures.v1.0", [PNG])
    engine.store.put_record("muscariaXpictures", 1)
    with pytest.raises(ValueError):
        engine.store.delete_records("")
    engine.store.delete_records("muscaria.pictures.v1.")
    assert engine.store.get_record("muscaria.pictures.v1.0") is None
    assert engine.store.get_record("muscariaXpictures") == 1


def test_styles_are_kept_beside_the_chat_and_never_in_it(engine):
    engine.process_input("[!k][!L] Shorter [!k]")
    engine.process_input("Plain")
    assert engine.exchanges[0][0] == "Shorter" and engine.styles == {0: "kl"}
    again = MuscariaEngine(db_path=engine.db_path)
    assert again.styles == {0: "kl"}
    assert engine.clear_chat() and engine.styles == {}
    assert MuscariaEngine(db_path=engine.db_path).styles == {}
    assert engine.can_undo_clear and engine.undo_clear() and engine.styles == {0: "kl"}
    assert not engine.can_undo_clear
    engine.reset_session()
    assert engine.styles == {} and not engine.can_undo_clear


def test_a_chat_saved_before_styles_still_opens(engine):
    engine.process_input("Hello")
    saved = engine.store.get_record("muscaria.session.v1")
    del saved["styles"]
    engine.store.put_record("muscaria.session.v1", saved)
    again = MuscariaEngine(db_path=engine.db_path)
    assert again.styles == {} and len(again.exchanges) == 1


def test_a_failed_turn_keeps_no_style(engine):
    engine.llm.generate.side_effect = OSError("offline")
    engine.process_input("[!r] Look")
    assert engine.styles == {}


def test_the_page_is_told_what_joined_the_piece_and_what_can_be_undone(engine):
    def ask(text):
        return api.chat(api.ChatRequest(message=text))

    def state():
        return json.loads(api.state().body)

    assert ask("[!s] A pale thing")["saved"] is True
    assert state()["styles"] == {"0": "s"} and state()["can_undo"] is False
    assert ask("/wells")["saved"] is False
    engine.llm.generate.side_effect = OSError("offline")
    assert ask("Another")["saved"] is False
    api.clear_chat()
    assert state()["can_undo"] is True
    api.new_session()
    assert state()["can_undo"] is False
    assert api.undo_clear().status_code == 409
