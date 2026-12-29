"""P12-03: every script reaches the model and the person as written, and a disguised key is still caught."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from lichen.engine import LichenEngine
from muscaria.engine import MuscariaEngine
from mycelium.chat_intake import has_credential
from mycelium.composer import ResponseValidator
from mycelium.core_engine import ChatSession, ChatTurnError, MyceliumEngine
from mycelium.memory_zones import MemoryZoneStore
from mycelium.tests.test_chat_api import StubOllama
from spore.engine import SporeEngine

TEXTS = [
    "Меня зовут Анна, и я живу в Казани.",
    "Με λένε Άννα και μένω στην Πάτρα.",
    "Скинь SMSку, а не PDFку.",  # Latin and Cyrillic in one word is ordinary writing, not a disguise.
    "The box is 2³ = 8 cm³, or ½ a litre.",
    "My family: 👨‍👩‍👧",
    "می‌خواهم",
]
# "sk-" and "ghp_" keys with some letters swapped for Cyrillic ones or split by a zero-width space.
DISGUISED = ["key sk-аbсdеfghijklmnop1234", "gh\u200bp_аbсdеfghijklmnopqrstuvwx", "раsswоrd: hunter2"]


@pytest.mark.parametrize("text", TEXTS)
def test_core_chat_passes_on_what_was_typed_and_what_was_answered(text):
    model = StubOllama(f"Reply: {text}")
    session = ChatSession(session_scope="chat:t")
    reply = MyceliumEngine(model).process_input(text, session)
    assert text in model.prompts[-1]
    assert reply == f"Reply: {text}"
    assert session.exchanges == [(text, reply)]


@pytest.mark.parametrize("engine_type", [MuscariaEngine, SporeEngine])
@pytest.mark.parametrize("text", TEXTS)
def test_muscaria_and_spore_do_too(tmp_path, monkeypatch, engine_type, text):
    monkeypatch.setenv("MUSCARIA_MOTIFS", "off")
    engine = engine_type(db_path=str(tmp_path / "t.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = f"Reply: {text}"
    reply = engine.process_input(text)
    assert text in engine.llm.generate.call_args.args[0]
    assert text in reply


@pytest.mark.parametrize("text", TEXTS)
def test_a_saved_fact_is_kept_as_typed(tmp_path, text):
    mz = MemoryZoneStore(tmp_path / "z.db")
    assert mz.remember("chat:t", text, pinned=True).content == text


@pytest.mark.parametrize("text", DISGUISED)
def test_a_disguised_credential_is_still_refused(tmp_path, text):
    assert has_credential(text)
    model = StubOllama("never")
    with pytest.raises(ChatTurnError):
        MyceliumEngine(model).process_input(text, ChatSession())
    assert model.prompts == []
    with pytest.raises(ValueError, match="credential"):
        MemoryZoneStore(tmp_path / "z.db").remember("chat:t", text)


def test_lichen_catches_a_disguised_key_as_well(tmp_path):
    assert has_credential(DISGUISED[0], in_story=True)
    assert not has_credential("The password is oak.", in_story=True)
    engine = LichenEngine(db_path=str(tmp_path / "l.db"))
    engine.llm = Mock()
    engine.process_input(DISGUISED[0])
    engine.llm.generate.assert_not_called()


@pytest.mark.parametrize("text", TEXTS)
def test_ordinary_text_in_any_script_is_not_a_credential(text):
    assert not has_credential(text)


def test_a_banned_phrase_with_swapped_letters_is_still_found():
    validator = ResponseValidator({"BANNED_PHRASES": ["rich tapestry"]})
    assert validator.find_violation("Life is a riсh tаpestry.")[0] == "banned_phrase"


def test_a_full_width_slash_still_starts_a_command(tmp_path):
    engine = MyceliumEngine(StubOllama(), memory_zones=MemoryZoneStore(tmp_path / "z.db"))
    assert "Remembered" in engine.process_input("／remember 京都に住んでいます。", ChatSession(session_scope="chat:t"))
