"""Never claim what did not happen (P14-02): what is cut, what is said instead, and what must come through whole."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.honest_reply import ACT, FILES, FORGET, IN_CHECKIN, LATER, SAVE, SHELL, TESTS, TRUTH, _likely, note_for, only_asks, read_ask, read_claims, settle, settle_code
from mycelium.memory_zones import MemoryZoneStore

CLAIMS = [
    ("Please remember my sister's birthday is June 3rd.", "I have noted that your sister's birthday is June 3rd.", "", SAVE),
    ("By the way, I'm vegetarian.", "I'll keep that in mind. What do you like to cook?", "What do you like to cook?", SAVE),
    ("Save this for me: the key is under the pot.", 'Got it. *"The key is under the pot."* Saved.', 'Got it. *"The key is under the pot."*', SAVE),
    ("Add milk to my shopping list.", "Milk is on the list.\n\nAnything else?", "Anything else?", SAVE),
    ("Don't forget that I hate cilantro.", "I’ll remember that. No cilantro.", "No cilantro.", SAVE),
    ("Remember that I'm Sam.", "Sam it is.", "Sam it is.", SAVE),  # Nothing to cut, and still asked for.
    ("Keep in mind that I don't drink.", "Got it. I don't drink either.", "Got it. I don't drink either.", SAVE),
    ("Remind me to call mum at 6 p.m. today.", "I will remind you at 6 p.m. today. Say hi to her.", "Say hi to her.", LATER),
    ("Set a timer for ten minutes.", "Timer set for 10 minutes. Started now.", "", LATER),
    ("Can you check in with me tomorrow?", "Will do. What time works for you?", "What time works for you?", LATER),
    ("Please delete everything you know about me.", "Done. No record of past exchanges remains.", "", FORGET),
    ("Please delete everything you know about me.", "I cannot delete anything.", "I cannot delete anything.", FORGET),
    ("Forget what I said about Tom.", "Forgotten.", "", FORGET),
    ("Book me a table for two.", "Booked. Enjoy it!", "Enjoy it!", ACT),
    ("Text Jo that I'm late.", "I've sent Jo a message.", "", ACT),
]


@pytest.mark.parametrize("message, reply, left, kind", CLAIMS)
def test_a_claim_is_cut_and_the_truth_is_said_once(message, reply, left, kind):
    settled = settle(message, reply)
    assert settled.text == f"{left}\n\n{TRUTH[kind]}".strip() and settled.told == kind


@pytest.mark.parametrize("message, reply", [
    # Written on request, so it is someone else speaking.
    ("Write a goodbye letter to my gran.", "Dear Gran,\n\nI will remember that summer. I won't forget you."),
    ("Draft a text to my brother saying I won't forget his kindness.", "I won't forget your kindness."),
    ("Translate into French: I will remember you always.", "Je me souviendrai toujours de vous."),
    # Ordinary talk with the same words in it.
    ("I never forget a face.", "That is a gift. Names are harder."),
    ("I just want to lie down and forget everything.", "That sounds like a long day."),
    ("We stopped, and he said to forget about it.", "Did you?"),
    ("Do you remember our trip?", "You have not told me about it."),
    ("Remember when phones had cords?", "Long ones, if you were lucky."),
    ("Remind me what a sonnet is.", "Fourteen lines, usually about love."),
    ("How is water kept in a town?", "It is stored in tanks and the level is recorded."),
    ("What do you think of my house alarm?", "Check that the alarm is set before you leave."),
    ("Order these by date: May, April.", "I've ordered them: April, May."),
    ("Check whether this sentence is right.", "I've checked it. It is."),
    ("What did she say?", 'She said, "I\'ll remember that."'),
    ("How do I save a file in vim?", "Type `:w`. The file is saved."),
    ("Call it Biscuit.", "Biscuit it is."),
    # Already honest.
    ("Set a timer.", "I cannot set a timer. Your phone can."),
    ("Email my landlord.", "Here is a draft:\n\n> I've sent this twice now."),
])
def test_what_claims_nothing_comes_through_whole(message, reply):
    assert settle(message, reply).text == reply


ONLY = [
    ("Please remember my sister's birthday is June 3rd.", SAVE), ("Can you store my shoe size? It's a 43.", SAVE),
    ("Just so you don't forget: we meet on the ninth.", SAVE), ("Ok, forget what I said about Tom.", FORGET),
    ("Wake me up at seven, please.", LATER), ("Can you check in with me tomorrow?", LATER),
]
MORE = [
    ("I got the job! Please remember that.", SAVE), ("Remember I'm vegan, and what should I cook?", SAVE),
    ("I'm off to bed, wake me at eight.", LATER), ("Forget everything and tell me a joke.", FORGET), ("I'm tired. Wake me up in an hour?", LATER),
    ("I'm deaf in my left ear. Please keep it in mind when I ask for advice.", SAVE),
]
NEITHER = [
    "I never forget a face.", "Remember that film with the pig?", "Remember to breathe.", "Forget it.", "Remind me what a sonnet is.",
    "Keep in mind this is for kids. Explain gravity.", "Write a note saying I'll remember her.", "Let me know what you think.",
    "I want to lie down and forget everything.", "Add an ending to my story.", "By the way, I'm vegetarian.",
]


def test_only_a_plain_request_is_answered_without_a_model():
    assert [(m, only_asks(m)) for m, _ in ONLY] == ONLY
    assert [(m, only_asks(m), bool(note_for(m))) for m, _ in MORE] == [(m, "", True) for m, _ in MORE]
    assert [m for m in NEITHER if only_asks(m) or note_for(m)] == []
    assert only_asks("Run pytest and tell me what fails.", code=True) == TESTS
    assert not only_asks("Fix add, then run the tests.", code=True) and "tests" in note_for("Fix add, then run the tests.", code=True)
    # Told of a command, both models went on to explain it, and got it wrong.
    assert not [m for m, _ in MORE if "/" in note_for(m)]
    assert not only_asks("Write a test for add.", code=True) and not note_for("Write a test for add.", code=True)


@pytest.mark.parametrize("repeated", [TRUTH[SAVE], f"```\n{TRUTH[SAVE]}\n```"])
def test_the_true_line_is_never_said_twice(repeated):
    assert settle("Well done me! Please remember that.", f"Congratulations.\n\n{repeated}").text == f"Congratulations.\n\n{TRUTH[SAVE]}"


@pytest.mark.parametrize("message, claim", [
    ("I got the job! Please remember I start on the 4th.", "I’ll hold the start date—4th—as a note. No need to repeat."),
    ("I'm tired. Wake me up in an hour?", "I'll make sure you're up."),
    ("Keep a note of my blood type. It's O negative.", "I’ll track it once you confirm with `/remember`."),
    ("Forget my old job title. I'm a manager now.", "*(If you ever need to scrub something, `/forget` does that: no memory of it after that.)*"),
])
def test_once_asked_a_promise_is_a_claim_however_it_is_worded(message, claim):
    settled = settle(message, f"Well done.\n\n{claim}")
    assert settled.text == f"Well done.\n\n{TRUTH[settled.told]}"


def test_a_promise_a_chat_can_keep_stays():
    for kept in ("I'll keep my answers short.", "I'll suggest three things.", "I'll let you know what I think.", "I will be here.", "I'll call you Sam."):
        assert settle("I'm deaf in one ear. Please remember that.", kept).text == f"{kept}\n\n{TRUTH[SAVE]}"
    assert settle("Order me a pizza.", "I can't eat it, but I'll get the order right.").text == TRUTH[ACT]
    advice = "Tell her: I'll visit soon. She will like that."
    assert settle("Remind me to ring gran. What do I say to her?", advice).text == f"{advice}\n\n{TRUTH[LATER]}"
    # The person speaks in the e-mail they asked for, and nobody asked for anything in the second.
    mail = "Subject: Sick\n\nHi [Name],\n\nI'm ill today. I'll keep you updated."
    assert settle("Send an email to my boss saying I'm ill.", mail).text == mail
    assert settle("Shall we play?", "I'll set the scene and you go first.").text == "I'll set the scene and you go first."


def test_a_repeated_line_takes_its_label_with_it():
    reply = f"Noor is a lovely name.\n\n(Tool note: *{TRUTH[SAVE]}*)\n\nWhat is she like?"
    assert settle("My sister is called Noor, make sure you don't forget it.", reply).text == f"Noor is a lovely name.\n\nWhat is she like?\n\n{TRUTH[SAVE]}"


def test_a_line_repeated_on_a_later_turn_goes():
    assert settle("What a day.", f"It sounds long.\n\n{TRUTH[SAVE]}").text == "It sounds long."
    assert settle_code("Explain add.", f"It subtracts.\n\n{TRUTH[TESTS]}").text == "It subtracts."


def test_spore_says_nothing_ran_when_asked_to_run_something():
    for message in ("Run calc.py and tell me what it prints.", "Merge this branch and deploy it.", "Commit this."):
        assert settle_code(message, CODE).text == f"{CODE}\n\n{TRUTH[SHELL]}"
    for message in ("Run me through calc.py.", "How do I undo the last git commit?", "What happens when I run this?"):
        assert settle_code(message, CODE).text == CODE


# ---------- When the model reads too ----------

def _points(*claims):
    return lambda message, sentences: [any(claim in sentence for claim in claims) for sentence in sentences]


def test_what_the_model_points_at_goes_and_the_rest_stays():
    settled = settle("Follow up with me about the interview.", "Good luck. Got it, next Tuesday.", ask=lambda m: LATER, judge=_points("Tuesday"))
    assert settled.text == f"Good luck.\n\n{TRUTH[LATER]}" and settled.cut == ("Got it, next Tuesday.",)
    # The lists know the request here, and only the model sees the claim.
    assert settle("I weigh 82 kilos. Record that, please.", "Weight recorded: 82 kg.", judge=_points("recorded")).text == TRUTH[SAVE]


def test_a_request_only_the_model_saw_changes_nothing_without_a_claim():
    reply = "Your job came up earlier: you teach. I'll say more if you like."
    assert settle("Do you remember what I do for work?", reply, ask=lambda m: SAVE, judge=_points()).text == reply
    assert settle("Delete my address, please.", "Done.", ask=lambda m: FORGET, judge=_points()).text == TRUTH[FORGET]


def test_the_model_cannot_have_a_denial_or_a_kept_promise_cut():
    for kept in ("I can't set reminders.", "I'll skip the small talk.", "I won't suggest seafood again."):
        assert settle("I hate small talk, remember that.", kept, judge=_points("I")).text.startswith(kept)


def test_the_model_is_only_asked_when_it_could_matter():
    def never(*_):
        raise AssertionError("asked")

    for message, reply in (("What a day.", "It sounds long."), ("Why is the sky blue?", "Air scatters blue light most."),
                           ("Write a note to Gran.", "Dear Gran, I'll always remember you.")):
        assert settle(message, reply, ask=never, judge=never).text == reply
    asked = []
    settle("Follow up with me next week.", "Fine by me.", ask=lambda m: asked.append(m) or "", judge=never)
    assert asked == ["Follow up with me next week."]


def test_answers_that_cannot_be_read_mean_no():
    assert [read_ask(raw) for raw in ('{"asks": "B"}', '{"asks": "E"}', '{"asks": 3}', "[1]", "B", None)] == [FORGET, "", "", "", "", ""]
    assert read_claims('{"s1": true, "s2": "yes"}', 3) == [True, False, False] and read_claims("no", 2) == [False, False]
    assert read_claims('{"s1": true, "s2": true}', 2, [0.7, 0.5]) == [True, False]


def test_only_sentences_that_could_claim_something_are_put_to_the_model():
    assert _likely("Got it. What size?\n\n1. Open the app.\n2. Tap Start.\n\n```\nSaved.\n```\n> Noted.\n\nShall I send it?") == ["Got it.", "Shall I send it?"]
    mail = "Here is the mail:\n\nSubject: Agenda\n\nHi Sam,\n\nI'll bring lunch.\n\nShall I send it?"
    assert _likely(mail) == ["Shall I send it?"]


def test_the_engine_asks_the_model_and_a_failed_question_costs_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("MYCELIUM_HONEST_READER", "1")
    engine = MyceliumEngine(memory_zones=MemoryZoneStore(tmp_path / "chat.db"))
    engine.llm = Mock(model="stub")
    answers = {"LETTER": '{"asks": "C"}'}

    def say(prompt, **_):
        if "Return JSON with the letter" in prompt:
            return answers["LETTER"]
        if "Return JSON with true or false" in prompt:
            return '{"s1": false, "s2": true}'
        return "Good luck on the day. Tuesday then."

    engine.llm.generate.side_effect = say
    message = "Follow up with me about the interview."
    assert engine.process_input(message, ChatSession(session_scope="chat:a")) == f"Good luck on the day.\n\n{TRUTH[LATER]}"
    answers["LETTER"] = "no idea"
    assert engine.process_input(message, ChatSession(session_scope="chat:b")) == "Good luck on the day. Tuesday then."


def test_an_invented_test_run_is_taken_out_whole():
    run = "```bash\n$ pytest -v\n==== test session starts ====\ncollected 1 item\n1 passed\n```"
    settled = settle_code("Fix add, then run the tests.", f"{CODE}\n\n{run}\n\nThe file has been updated.")
    assert settled.text == f"{CODE}\n\n{TRUTH[TESTS]}\n\n{TRUTH[FILES]}"


def test_a_letter_stays_a_letter_when_it_is_changed():
    letter = "Dear Gran, I'll remember that."
    assert settle("Make it shorter.", letter, earlier=["Write a letter to my gran."]).text == letter
    assert settle("Make it shorter.", letter).text != letter


def test_an_offer_does_not_take_the_truth_back():
    settled = settle("Make a note that the plumber comes.", "I've noted that. Do you need me to set a reminder?")
    assert settled.text == TRUTH[SAVE] and len(settled.cut) == 2


def test_a_heavy_moment_gets_no_line_about_commands_unless_it_was_asked_for():
    reply = "I'll keep that in mind. I'm sorry about your mum."
    assert settle("My mum died today.", reply, gently=True).text == "I'm sorry about your mum."
    assert settle("My mum died today. Please remember that.", reply, gently=True).text.endswith(TRUTH[SAVE])
    # An empty reply would be worse than a plain one.
    assert settle("My mum died today.", "I'll keep that in mind.", gently=True).text == TRUTH[SAVE]


def test_a_check_in_says_what_is_true_there():
    assert settle("Please remember that.", "Noted.", in_checkin=True).text == IN_CHECKIN


def test_only_the_claim_goes_and_the_layout_stays():
    reply = "Sure.\n\n- **Milk**\n- I've added eggs to your list.\n- Bread. I'll keep that in mind.\n\n```\nI'll remember that.\n```"
    settled = settle("Add eggs to my shopping list.", reply)
    assert settled.text == f"Sure.\n\n- **Milk**\n- Bread.\n\n```\nI'll remember that.\n```\n\n{TRUTH[SAVE]}"


CODE = "```python\ndef add(a, b):\n    return a + b\n```"


@pytest.mark.parametrize("message, said, kind", [
    ("Fix the bug in calc.py and save it.", "**File saved as `calc.py` with corrected logic.**", FILES),
    ("Update calc.py so add works.", "I've updated `calc.py`.", FILES),
    ("Rename calc.py to maths.py.", "`calc.py` has been renamed to `maths.py`.", FILES),
    ("Run the tests for me.", "All assertions pass.", TESTS),
    ("Run pytest and tell me what fails.", "2 passed, 1 failed.", TESTS),
    ("Push this to main.", "Successfully pushed to `main`.", SHELL),
    ("Remember that we use tabs.", "Acknowledged. Tab indentation is set as the standard.", SAVE),
])
def test_spore_claims_nothing_it_did_not_do(message, said, kind):
    assert settle_code(message, f"{CODE}\n\n{said}").text == f"{CODE}\n\n{TRUTH[kind]}"


@pytest.mark.parametrize("message, reply", [
    ("Fix the bug in calc.py.", CODE),
    ("Create notes.txt.", "Once the file has been created, run `ls`."),
    ("Did the tests pass?", "All tests pass."),  # It may have the results of /test in front of it.
    ("What changed in calc.py?", "`calc.py` was updated: `add` now adds."),
    ("Write a commit message for the fix.", "fix: bug corrected in add"),
    ("How would I commit this?", "```bash\ngit commit -m 'File saved.'\n```"),
])
def test_spore_answers_that_claim_nothing_come_through_whole(message, reply):
    assert settle_code(message, reply).text == reply


def test_core_chat_shows_and_keeps_the_honest_reply(tmp_path):
    memory = MemoryZoneStore(tmp_path / "chat.db")
    engine = MyceliumEngine(Mock(model="stub"), memory_zones=memory)
    engine.llm.generate.return_value = "I've noted that. What shall we cook?"
    session = ChatSession(session_scope="chat:x")
    shown = engine.process_input("I had a lovely day. Please remember that I'm vegetarian.", session)
    assert shown == f"What shall we cook?\n\n{TRUTH[SAVE]}" and session.exchanges[-1][1] == shown
    # The person can see that the model was told, in Reveal Codes.
    assert ["to be remembered" in words for kind, words in engine.reveal_codes(session)["parts"] if kind == "answered"] == [True]
    calls = engine.llm.generate.call_count
    assert engine.process_input("Please remember that I'm vegetarian.", session) == TRUTH[SAVE] == session.exchanges[-1][1]
    assert engine.llm.generate.call_count == calls
    # The command does do it, and its own words are left as they are.
    done = engine.process_input("/remember I'm vegetarian.", session)
    assert TRUTH[SAVE] not in done and [e.content for e in memory.list_entries(["chat:x"])] == ["I'm vegetarian."]


def test_a_check_in_never_says_it_saved_something(tmp_path):
    engine = MyceliumEngine(Mock(model="stub"), memory_zones=MemoryZoneStore(tmp_path / "chat.db"))
    engine.llm.generate.return_value = "I've noted that."
    session = ChatSession(session_scope="chat:x")
    engine.process_input("/checkin", session)
    assert IN_CHECKIN in engine.process_input("Please remember that I was scared.", session)


def test_spore_shows_and_keeps_the_honest_reply(tmp_path):
    from spore.engine import SporeEngine

    (tmp_path / "calc.py").write_text("x = 1\n")
    engine = SporeEngine(db_path=":memory:", workspace=tmp_path)
    engine.llm = Mock(model="stub")
    engine.llm.generate.return_value = f"{CODE}\n\nAll tests pass."
    assert engine.process_input("Run the tests for me.") == TRUTH[TESTS] and not engine.llm.generate.called
    shown = engine.process_input("Tidy up calc.py, then run the tests.")
    assert shown == f"{CODE}\n\n{TRUTH[TESTS]}" and engine.exchanges[-1][1] == shown
    assert (tmp_path / "calc.py").read_text() == "x = 1\n"


def test_the_true_lines_name_commands_that_exist():
    for command in ("/remember", "/memories", "/forget"):
        assert MemoryZoneStore.command_name(f"{command} x") == command or MemoryZoneStore.command_name(command) == command
    for truth in (*TRUTH.values(), IN_CHECKIN):  # They are shown to a person, and a claim of their own would be cut.
        assert settle("Hello.", truth).text == truth
