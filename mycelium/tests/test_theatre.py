"""P11-01 theatre counters: each measures exactly the thing it names."""

from __future__ import annotations

import pytest

from mycelium.theatre import (
    closes_on_question,
    content_words,
    echo,
    first_sentence,
    mirror_opening,
    motif_share,
    motifs,
)


def test_echo_scores_an_opening_restatement_high_and_a_direct_answer_low():
    message = "What should I cook tonight? I have rice, eggs and half a cabbage."
    restating = "You have rice, eggs and half a cabbage and want to cook tonight. Fried rice works."
    direct = "Fried rice: scramble two eggs, then toss in day-old grains and shredded greens."
    assert echo(message, restating) > 0.8
    assert echo(message, direct) < 0.4
    assert echo(message, "") == 0.0
    assert echo(message, "Yes.") == 0.0  # no content words, nothing echoed


def test_only_the_first_sentence_counts_for_echo():
    message = "Tell me about the sea."
    assert echo(message, "Waves carry heat north. The sea covers most of Earth.") == 0.0
    assert first_sentence("One. Two.") == "One."


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("That sounds hard. What happened next?", True),
        ("Fried rice. Want the steps?\n", True),
        ('He said "why?" and left.', False),
        ("Is it lazy? No. It saves water.", False),
        ("Do you want options? (Happy to list some.)", False),
        ("What would you weigh?)", True),
        ("", False),
    ],
)
def test_closes_on_question_reads_only_the_last_sentence(reply, expected):
    assert closes_on_question(reply) is expected


def test_motifs_are_shared_images_not_the_message_or_function_words():
    message = "Write me a short description of an old lighthouse keeper."
    replies = [
        "The keeper had hands cracked with salt and the lamp never failed.",
        "Salt in the beard, hands like rope, the keeper climbed the stairs nightly.",
        "He kept the lamp burning; salt had worn his hands smooth.",
        "A quiet man who counted ships. Brine, brine, brine.",
    ]
    found = motifs(message, replies)
    assert found == {"salt": 3, "hands": 3, "lamp": 2}
    # One reply repeating a word is not many replies reaching for it.
    assert "brine" not in found
    assert "lighthouse" not in found and "keeper" not in found  # the message's words are not motifs
    assert motif_share("A quiet man who counted ships.", found) == 0.0
    assert motif_share(replies[0], found) == pytest.approx(3 / len(set(content_words(replies[0]))))
    assert motifs(message, []) == {}


def test_content_words_drop_function_words_and_short_tokens():
    assert content_words("I'm so tired of the old ways, it's 3 am") == ["tired", "old", "ways"]


@pytest.mark.parametrize(
    "reply",
    [
        "It sounds like the tension is coming from two different visions.",
        "That's a real thing to sit with.",
        "It's a lot to process when you're seeing his handwriting everywhere.",
        "You have rice, eggs and half a cabbage. Fried rice.",
        "You've got the start of a really solid fried rice.",
        "Great question! Hash tables...",
        "  That sounds exhausting.",
    ],
)
def test_mirror_openings_are_caught(reply):
    assert mirror_opening(reply)


@pytest.mark.parametrize(
    "reply",
    [
        "Fried rice: scramble the eggs first.",
        "The ship hasn't sailed.",
        "Rust is worth it if you write systems code. That sounds like a lot, but it is not.",
        "Your landlord's 'within spec' claim does not hold at 14 degrees.",
        "Keep the notes in a box for now.",
        # Acknowledgement, not theatre (Gordon, 2026-12-20).
        "I'm so sorry about your dad.",
        "I'm sorry.",
        "Congratulations — four years is a long road.",
        "Congrats on the keys!",
        "",
    ],
)
def test_direct_openings_are_not_mirrors(reply):
    assert not mirror_opening(reply)
