from unittest.mock import Mock

import pytest

from mycelium import motif_ledger as ml

TWO = [("Describe a hill.", "A cobalt kite over gorse."), ("Describe a pond.", "Cobalt reeds, gorse and a heron.")]


def test_an_image_wears_out_on_its_second_reply():
    assert "cobalt" not in ml.worn_images("Describe a shop.", TWO[:1])
    worn = ml.worn_images("Describe a shop.", TWO)
    assert "cobalt" in worn and "gorse" in worn and "heron" not in worn


def test_habits_apply_from_the_first_ask():
    assert "rhythmic" in ml.worn_images("Describe a shop.", [])


def test_a_word_the_person_used_is_never_worn():
    assert "ghosts" in ml.worn_images("Describe a shop.", [])
    assert "ghosts" not in ml.worn_images("Write about a ghost.", [])
    assert "salt" not in ml.worn_images("Describe a salt mine.", [], ["salt", "timber"])


def test_foreseen_images_come_first_and_the_list_is_capped():
    worn = ml.worn_images("Describe a shop.", TWO, ["brass"] + [f"word{chr(97 + i)}" for i in range(30)])
    assert worn[0] == "brass" and len(worn) == ml.MAX_WORN


def test_plurals_wear_out_together():
    history = [("a", "One kestrel."), ("b", "Two kestrels.")]
    assert sum("kestrel" in w for w in ml.worn_images("Describe a shop.", history)) == 1


def test_ordinary_and_narration_words_are_not_images():
    assert ml.image_words("Something about people that moved behind the wall, time and work") == set()


@pytest.mark.parametrize("message", [
    "Continue.", "Now rewrite it in second person", "make it darker", "Next chapter please", "I like that opening, more",
    "What happens to the heron?", "Describe the pond at night.",  # one from a reply, one from an ask
])
def test_it_stands_down_when_the_message_builds_on_earlier_work(message):
    assert ml.builds_on_earlier(message, TWO)
    assert ml.worn_images(message, TWO, ["brass"]) == []


@pytest.mark.parametrize("message", ["Describe a night market.", "Write a short paragraph about a boxer.",
                                     "Describe another hill.", "Give me a story with a heron in it.",
                                     "Describe the last day of summer."])
def test_a_fresh_ask_does_not_stand_it_down(message):
    assert not ml.builds_on_earlier(message, TWO)


def test_a_name_the_reply_introduced_points_back():
    history = [("Write about a sailor.", "Marisol tied the line.")]
    assert ml.builds_on_earlier("What does Marisol do at dawn?", history)
    assert not ml.builds_on_earlier("What does Tobias do at dawn?", history)


def test_continue_with_no_history_is_a_fresh_ask():
    assert not ml.builds_on_earlier("Continue this: the door opened", [])


@pytest.mark.parametrize(("text", "expected"), [
    ("Brass, Gears, tweezers.", ["brass", "gears", "tweezers"]),
    ("1. brass\n2. gears\n2. gears", ["brass", "gears"]),
    ("Here are the ten words you asked me for, brass", ["brass"]),
    ("", []),
    (None, []),
])
def test_foresee_keeps_words_and_drops_chatter(text, expected):
    llm = Mock()
    llm.generate.return_value = text
    assert ml.foresee(llm, "Describe a clock.") == expected


def test_foresee_survives_an_outage():
    llm = Mock()
    llm.generate.side_effect = OSError("down")
    assert ml.foresee(llm, "Describe a clock.") == []


def test_no_worn_images_means_no_note():
    assert ml.guidance([]) == ""
    assert "brass" in ml.guidance(["brass"])
