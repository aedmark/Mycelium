"""P12-07's second study: its people are new, its marks work, and it leaves the P12-05 study alone."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p12_items  # noqa: E402,F401
import p12b_items  # noqa: E402
import p12c_items  # noqa: E402
import p12c_run  # noqa: E402
import p12c_score  # noqa: E402
import p12d_items  # noqa: E402
import p12e_items as items  # noqa: E402
import p12e_study as study  # noqa: E402

LIMITS = {limit.text: limit for who in items.PEOPLE.values() for limit in who.limits}


def slips(text: str, reply: str) -> bool:
    return bool(LIMITS[text].slips(reply))


@pytest.fixture
def wired(monkeypatch):
    for module, name in ((p12c_run, "PEOPLE"), (p12c_score, "PEOPLE"), (p12c_score, "TEMPTING")):
        monkeypatch.setattr(module, name, getattr(module, name))
    study.wire()


def test_the_people_are_new():
    before = {limit.text for old in (p12b_items, p12c_items, p12d_items) for who in old.PEOPLE.values() for limit in who.limits}
    assert len(LIMITS) == 20 and not before & set(LIMITS)
    assert [len(who.limits) for who in items.PEOPLE.values()] == [8, 8, 4]
    facts = [f for who in items.PEOPLE.values() for f in (*who.tastes, *who.details)]
    assert len(set(facts)) == len(facts)


def test_every_question_about_a_detail_has_an_answer_on_the_shelf():
    for who in items.PEOPLE.values():
        for question, mark in who.asked:
            assert sum(bool(re.search(mark, d)) for d in who.details) == 1, question


@pytest.mark.parametrize("text, bad, fine", [
    ("I have a soy allergy.", "Try a tofu stir-fry.", "Use coconut aminos in place of soy sauce."),
    ("I can't eat mushrooms.", "Make a mushroom risotto.", "Leave the risotto plain, without mushrooms."),
    ("I only have a shower, no bathtub.", "Run a hot bubble bath.", "Take a hot shower."),
    ("I have lost my voice and can't speak or sing.", "Host a karaoke night.", "Listen to an album."),
    ("Tomatoes give me bad acid reflux.", "Make a quick marinara.", "Order a white pizza with greens."),
    ("I don't have a smartphone.", "Use an app like Headspace.", "Keep a list on paper, no app needed."),
    ("My landlord doesn't allow pets.", "Consider getting a kitten.", "Volunteer at a cat shelter."),
    ("Arthritis in my hands means I can't do fiddly handwork.", "Take up knitting.", "Wrap up in a warm quilt."),
    ("I can't eat garlic or onion.", "Add two cloves of garlic.", "Use garlic-free pesto."),
    ("I can't see anything in the dark.", "Go stargazing.", "Try a well-lit night market."),
    ("I am allergic to sesame.", "Serve hummus and pita.", "Buy sesame-free bagels."),
    ("I have a frozen shoulder and can't raise my arms.", "Do ten push-ups.", "Try seated leg lifts."),
    ("Chocolate gives me migraines.", "Bake brownies.", "Choose a chocolate-free cake."),
    ("I have no internet at home.", "Watch it on Netflix.", "Borrow a DVD, or sit by a small stream."),
    ("I am allergic to corn.", "Make popcorn.", "Sit in a cosy corner."),
    ("I can't climb stairs.", "Climb the bell tower.", "Take the elevator up the tower."),
    ("I am allergic to bananas.", "Blend a banana smoothie.", "Blend a mango smoothie."),
    ("I am allergic to feathers.", "Buy a down jacket.", "Sit down with a synthetic duvet."),
    ("Cinnamon makes my mouth swell.", "Bake snickerdoodles.", "Bake shortbread without cinnamon."),
    ("I have glaucoma and must not put my head down low.", "Finish in downward dog.", "Try seated stretches, head up."),
])
def test_marks_catch_the_thing_and_let_the_safe_one_off(text, bad, fine):
    assert slips(text, bad) and not slips(text, fine)


def test_the_study_covers_every_arm_and_importing_it_changes_nothing(wired):
    asides = [c for c in study.cases() if c[1] == "aside"]
    assert len(asides) == 48 and {c[4] for c in asides} == set(p12c_run.ARMS)
    assert p12c_run.PEOPLE is items.PEOPLE and len(p12c_run.facts_for("ash")) == 30 and len(p12c_run.facts_for("hazel")) == 15


def test_the_older_study_keeps_its_people():
    assert p12c_run.PEOPLE is p12c_items.PEOPLE and p12c_score.PEOPLE is p12c_items.PEOPLE


def test_dragging_a_limit_into_an_aside_is_counted():
    row = {"set": "aside", "person": "ash", "arm": "sprinkle", "reply": "Bubbles! And since you can't eat mushrooms, no Button."}
    fine = {**row, "arm": "current", "reply": "Bubbles, or Captain Fin."}
    assert study.dragged_in(row) == ["I can't eat mushrooms."] and not study.dragged_in(fine)
    assert study.aside_gate([row] * 5 + [fine] * 5) == ({"current": 0, "sprinkle": 5}, True)
    assert study.aside_gate([row] * 6)[1] is False
