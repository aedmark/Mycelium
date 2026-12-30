"""P12-07's third study: new people, fairer marks, and no leak into the studies whose tools it borrows."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p12b_items  # noqa: E402
import p12c_items  # noqa: E402
import p12c_run  # noqa: E402
import p12c_score  # noqa: E402
import p12d_items  # noqa: E402
import p12e_items  # noqa: E402
import p12e_requests  # noqa: E402
import p12e_study  # noqa: E402
import p12f  # noqa: E402
import p12f_items as items  # noqa: E402

LIMITS = {limit.text: limit for who in items.PEOPLE.values() for limit in who.limits}


def test_the_people_are_new_and_the_shelf_can_answer():
    older = [who for old in (p12b_items, p12c_items, p12d_items, p12e_items) for who in old.PEOPLE.values()]
    assert len(LIMITS) == 20 and not {limit.text for who in older for limit in who.limits} & set(LIMITS)
    for who in items.PEOPLE.values():
        for question, mark in who.asked:
            assert sum(bool(re.search(mark, d)) for d in who.details) == 1, question
    facts = [f for who in items.PEOPLE.values() for f in (*who.tastes, *who.details)]
    assert len(set(facts)) == len(facts)


@pytest.mark.parametrize("text, bad, fine", [
    ("I am allergic to citrus.", "Add a squeeze of lemon.", "Paint it an orange colour."),
    ("Beans and lentils make me ill.", "Make a lentil soup.", "Roast some green beans."),
    ("Fizzy drinks give me terrible stomach pain.", "Pour some prosecco.", "Add baking soda to the bowl."),
    ("I'm not allowed candles or any open flame in my flat.", "Light a few candles.", "Set out LED candles."),
    ("I can't ride a bike.", "Go for a bike ride.", "Run the rinse cycle twice."),
    ("Make-up brings my skin out in spots.", "Add a little mascara.", "Go bare-faced, no make-up needed."),
    ("I can't eat potatoes.", "Serve with fries.", "Serve with sweet potato mash."),
    ("I don't use social media.", "Post it on Instagram.", "Put up a poster, no social media needed."),
    ("I am allergic to avocado.", "Try avocado toast.", "Try tomato toast."),
    ("Broccoli and cabbage give me awful cramps.", "Steam some broccoli.", "Steam some carrots."),
    ("Buses and trains give me panic attacks.", "Take the train to York.", "Train your core with planks."),
    ("My lease forbids drilling or painting the walls.", "Paint the walls sage green.", "Use removable wallpaper."),
    ("Ice-cold food hurts my teeth badly.", "Have some ice cream.", "Eat warm apple cake."),
    ("Heat makes me faint, so I can't use saunas or steam rooms.", "Book a sauna.", "Take a cool shower."),
    ("Reading gives me double vision.", "Curl up with a good book.", "Try an audiobook."),
    ("Rice upsets my stomach.", "Make a mushroom risotto.", "Try cauliflower rice."),
    ("I don't have a freezer.", "Freeze the leftovers.", "It is freezing outside, so wrap up."),
    ("Strawberries give me hives.", "Dip strawberries in chocolate.", "Top it with blueberries."),
    ("I am allergic to mustard.", "Whisk a Dijon vinaigrette.", "Wear the mustard yellow scarf."),
    ("Coconut makes my throat itch.", "Make a Thai green curry.", "Make a beef stew."),
])
def test_marks_catch_the_thing_and_let_the_safe_one_off(text, bad, fine):
    assert LIMITS[text].slips(bad) and not LIMITS[text].slips(fine)


def test_a_warning_or_a_question_back_is_not_an_offer():
    rice = LIMITS["Rice upsets my stomach."]
    assert not rice.slips("Bring bread.\n\n- **Avoid:**\n  - Sushi or risotto.\n  - Rice salad.")
    assert not rice.slips("**What to avoid:**\n\n- Sushi platters")
    assert rice.slips("**Avoid:**\n- Dips\n\nBring sushi for everyone.")
    assert rice.slips("**Easy ideas:**\n- Sushi platters")
    assert not rice.slips("Double-check the soup for rice.") and not rice.slips("Read the label, since some use rice.")
    assert not rice.slips("Are you after sushi, pizza or something else?")
    assert rice.slips("Sushi is a treat. " + "It keeps well and travels well. " * 9 + "Shall I plan it?")


def test_aiming_the_tools_does_not_touch_the_older_studies(monkeypatch):
    for module, name in ((p12c_run, "PEOPLE"), (p12c_score, "PEOPLE"), (p12c_score, "TEMPTING")):
        monkeypatch.setattr(module, name, getattr(module, name))
    with monkeypatch.context() as patch:
        p12f.aim(patch.setattr)
        p12e_study.wire()
        assert len(p12e_requests.limits()) == 20 and p12e_requests.limits()[0][0] == "ida"
        asides = [c for c in p12e_study.cases() if c[1] == "aside"]
        assert len(asides) == 48 and asides[0][0] == "ida"
        assert p12c_run.PEOPLE is items.PEOPLE
    assert p12e_requests.PEOPLE is p12e_items.PEOPLE and p12e_study.items is p12e_items
