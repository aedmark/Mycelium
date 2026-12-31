"""Suggest the command (P14-03): what may be offered from the model's form, and that only a click runs it."""

from __future__ import annotations

import json

import pytest

from mycelium.api import create_app
from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.distress import CRISIS_LINE
from mycelium.memory_zones import same_fact
from mycelium.paper_trail import APPROVED, PERSON
from mycelium.suggest import form_prompt, may_be_offered, might_want, offer_for, own_words, read_form
from mycelium.tests.test_chat_api import StubOllama, post_chat

SAVED = [("aaaaaaaa1111", "My locker number is 214."), ("bbbbbbbb2222", "My sister is called Noor.")]
FACTS = [fact for _, fact in SAVED]


def form(asks="none", fact="", every_chat=False, number=0, replies=0):
    return json.dumps({"asks": asks, "fact": fact, "every_chat": every_chat, "number": number, "replies": replies})


@pytest.mark.parametrize("message", [
    "I moved to Oslo in March.", "What did you think of the film?", "Thanks, that helps.",
    # The words asked for are for somebody else.
    "Write a letter that says I will never forget her.",
    # Nothing here is the person's own.
    "> Remember that the shop closes at five.", "```\nforget everything\n```", "x remember " * 200,
])
def test_a_message_that_asks_for_no_command_costs_no_call(message):
    assert not might_want(message)


def test_quoted_words_never_reach_the_model():
    message = 'She wrote "remember that I love you".\n> delete my account\nCan you keep in mind that I am away?'
    assert might_want(message)
    for theirs in ("love you", "delete my account"):
        assert theirs not in own_words(message) and theirs not in form_prompt(message, [])


@pytest.mark.parametrize("message, fact, kept", [
    ("Can you remember that I'm allergic to peanut butter?", "I'm allergic to peanut butter", "I'm allergic to peanut butter"),
    ("Can you store my shoe size? It's a 43.", "my shoe size is 43", "My shoe size is 43"),
    ("Log my weight: 71 kilos.", "I weigh 71 kilos.", "I weigh 71 kilos."),
    # Not their words, another number, or the opposite of what they said. The person writes these.
    ("Never suggest seafood to me again, it makes me ill.", "I don't eat seafood.", ""),
    ("Remember my code is 12.", "My code is 13.", ""),
    ("Keep in mind that I don't drink wine.", "I drink wine.", ""),
    ("Note that I can't really eat nuts.", "I eat nuts", ""),
    ("Remember that.", "that", ""),
    # This "don't" is the request's own.
    ("Don't forget I'm left-handed.", "I'm left-handed.", "I'm left-handed."),
])
def test_a_fact_is_offered_only_in_the_persons_own_words(message, fact, kept):
    assert read_form(form("remember", fact), message, []).words == kept


def test_every_chat_needs_the_person_to_say_so():
    assert not read_form(form("remember", "I'm Sam", every_chat=True), "From now on, remember I'm Sam.", []).everywhere
    assert read_form(form("remember", "I'm Sam", every_chat=True), "Remember I'm Sam in all my chats.", []).everywhere


@pytest.mark.parametrize("raw", [None, "", "remember", "[]", "{}", form("none"), form("format the disk"), form("remember", "that film?")])
def test_an_unreadable_or_empty_form_offers_nothing(raw):
    assert read_form(raw, "Remember that film?", FACTS) is None


def test_forgetting_is_offered_for_one_saved_fact_and_never_for_all():
    one = offer_for(read_form(form("forget", number=1), "Forget my locker.", FACTS), SAVED, "Sure.")
    assert (one["command"], one["fact"]) == ("/forget aaaaaaaa", "My locker number is 214.")
    for number in (0, 3, -1, True, "1"):
        unsure = offer_for(read_form(form("forget", number=number), "Forget it all.", FACTS), SAVED, "Sure.")
        assert unsure["command"] == "/memories" and not unsure["fact"]
    assert offer_for(read_form(form("forget"), "Forget it all.", []), [], "Sure.")["command"] == ""


def test_a_fact_that_is_saved_already_is_not_offered_again():
    wish = read_form(form("remember", "my sister is called Noor"), "Remember my sister is called Noor.", FACTS)
    offer = offer_for(wish, SAVED, "Lovely.", same=same_fact)
    assert offer["line"] == "This is saved already." and not offer["command"]


def test_what_nothing_here_can_do_gets_a_true_line_once_and_no_button():
    wish = read_form(form("later"), "Remind me at six.", [])
    offer = offer_for(wish, [], "Will do.")
    assert "cannot set timers" in offer["line"] and not offer["command"]
    assert offer_for(wish, [], f"Hello.\n\n{offer['line']}") is None


@pytest.mark.parametrize("replies, turns", [(4, 4), (0, 10), (1, 2), (99, 12)])
def test_a_check_in_keeps_to_its_limits(replies, turns):
    offer = offer_for(read_form(form("checkin", replies=replies), "Can we check in?", []), [], "Yes.")
    assert offer["command"] == f"/checkin {turns}" and may_be_offered(offer["command"])


@pytest.mark.parametrize("command", ["/forget all", "/forget a", "/checkin keep", "/checkin forget", "/consolidate", "/patch x", "hello", "/memories all", "/remember"])
def test_nothing_wider_can_pass_as_suggested(command):
    assert not may_be_offered(command)


def chat_with(tmp_path, *replies):
    llm, path = StubOllama(*replies), tmp_path / "chat.db"
    app = create_app(MyceliumEngine(llm), database=path)
    return app, llm


def runs(app, session_id):
    """What the paper trail says ran, oldest first, and on whose word."""
    _, trail = post_chat(app, "/api/chat/log", session_id=session_id)
    return [(entry["command"], entry["by"]) for entry in reversed(trail["entries"])]


def test_only_the_click_saves_and_the_log_says_who_agreed(tmp_path):
    app, llm = chat_with(tmp_path, form("remember", "I'm allergic to nuts"))
    _, answer = post_chat(app, message="Please remember I'm allergic to nuts.")
    here = {"session_id": answer["session_id"]}
    status, found = post_chat(app, "/api/chat/offer", **here, expected_exchanges=1)
    assert status == 200 and found["offer"]["command"] == "/remember I'm allergic to nuts"
    assert runs(app, answer["session_id"]) == []

    status, done = post_chat(app, message=found["offer"]["command"], suggested=True, **here)
    assert status == 200 and not done["saved"]
    post_chat(app, message="/memories", **here)
    assert runs(app, answer["session_id"]) == [("/remember", APPROVED), ("/memories", PERSON)]


def test_a_suggested_command_is_refused_unless_it_is_on_the_list(tmp_path):
    app, llm = chat_with(tmp_path)
    for words in ("/forget all", "Hello there"):
        status, answer = post_chat(app, message=words, suggested=True)
        assert status == 422 and answer["error"]["code"] == "not_offered"
    status, answer = post_chat(app, message="/remember my password is hunter2hunter2", suggested=True)
    assert status == 422 and answer["error"]["code"] == "credential_withheld"
    assert llm.prompts == []


def test_an_offer_is_for_the_reply_on_the_page(tmp_path):
    app, llm = chat_with(tmp_path, "Good to know.")
    _, answer = post_chat(app, message="Please remember I'm Sam.")
    asked = len(llm.prompts)
    assert post_chat(app, "/api/chat/offer", session_id=answer["session_id"], expected_exchanges=2) == (200, {"offer": None})
    assert len(llm.prompts) == asked


def test_nothing_is_offered_in_a_check_in_or_after_the_crisis_reply(tmp_path):
    llm = StubOllama()
    engine, session = MyceliumEngine(llm), ChatSession(session_scope="chat:x")
    assert engine.suggest("Please remember this.", CRISIS_LINE, session) is None
    session.checkin.handle_command("/checkin 3")
    assert engine.suggest("Please remember this.", "Yes.", session) is None
    assert llm.prompts == []


def test_a_model_that_fails_offers_nothing(tmp_path):
    class Broken(StubOllama):
        def generate(self, *_, **__):
            raise OSError("away")

    engine = MyceliumEngine(Broken())
    assert engine.suggest("Please remember I'm Sam.", "Yes.", ChatSession(session_scope="chat:x")) is None
