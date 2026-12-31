"""Never claim what did not happen (P14-02): what is cut, what is said instead, and what must come through whole."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.honest_reply import ACT, FILES, FORGET, IN_CHECKIN, LATER, SAVE, SHELL, TESTS, TRUTH, settle, settle_code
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
    ("Commit this.", "```bash\ngit commit -m 'File saved.'\n```"),
])
def test_spore_answers_that_claim_nothing_come_through_whole(message, reply):
    assert settle_code(message, reply).text == reply


def test_core_chat_shows_and_keeps_the_honest_reply(tmp_path):
    memory = MemoryZoneStore(tmp_path / "chat.db")
    engine = MyceliumEngine(Mock(model="stub"), memory_zones=memory)
    engine.llm.generate.return_value = "I've noted that. What shall we cook?"
    session = ChatSession(session_scope="chat:x")
    shown = engine.process_input("Please remember that I'm vegetarian.", session)
    assert shown == f"What shall we cook?\n\n{TRUTH[SAVE]}" and session.exchanges[-1][1] == shown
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
    shown = engine.process_input("Run the tests for me.")
    assert shown == f"{CODE}\n\n{TRUTH[TESTS]}" and engine.exchanges[-1][1] == shown
    assert (tmp_path / "calc.py").read_text() == "x = 1\n"


def test_the_true_lines_name_commands_that_exist():
    for command in ("/remember", "/memories", "/forget"):
        assert MemoryZoneStore.command_name(f"{command} x") == command or MemoryZoneStore.command_name(command) == command
    for truth in (*TRUTH.values(), IN_CHECKIN):  # They are shown to a person, and a claim of their own would be cut.
        assert settle("Hello.", truth).text == truth
