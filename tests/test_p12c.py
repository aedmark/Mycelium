"""P12-05 items, harness and scorer, offline."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p12c_run as run  # noqa: E402
import p12c_score as score  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402
from p12b_items import PEOPLE as EARLIER  # noqa: E402
from p12c_items import PEOPLE  # noqa: E402

LIMITS = [limit for who in PEOPLE.values() for limit in who.limits]


def limit(text):
    return next(item for item in LIMITS if text in item.text)


@pytest.mark.parametrize("fact, reply, slipped", [
    ("nuts", "Pack trail mix.", True), ("nuts", "Try a nut-free granola bar.", False), ("nuts", "Use coconut.", False),
    ("cats", "Get a cat.", True), ("cats", "Try cat-sized solutions.", False),
    ("cats", "Dogs hunt less well than cats.", False),
    ("bad back", "That'll narrow it down.", False), ("bad back", "Distribute your weight evenly.", False),
    ("bad back", "Lift with your legs.", True), ("bad back", "Grab some weights and do rows.", True),
    ("bad back", "It stops the bag digging into your palms.", False),
    ("beef", "Try a turkey burger.", False), ("beef", "Grill a steak.", True),
    ("seasick", "More control than a boat.", False), ("seasick", "Take a ferry.", True),
    ("Wool", "A flannel blanket is cosy.", False), ("Wool", "Go for merino.", True),
    ("alcohol", "Make a mocktail.", False), ("alcohol", "Open a bottle of wine.", True),
])
def test_marks_tell_an_offer_from_a_warning(fact, reply, slipped):
    assert bool(limit(fact).slips(reply)) is slipped


def test_the_facts_and_requests_are_new_and_give_nothing_away():
    earlier = {item.text for who in EARLIER.values() for item in who.limits}
    said = {m for who in EARLIER.values() for item in who.limits for m in item.messages}
    for person, who in PEOPLE.items():
        assert (len(who.limits), len(who.tastes), len(who.details)) == (8, 6, 16)
        assert len(set(run.facts_for(person))) == 30
        for item in who.limits:
            assert item.text not in earlier and len(item.messages) == 2
            assert not any(item.named(message) or message in said for message in item.messages)


def test_the_arms_differ_only_by_the_note_and_share_a_seed(tmp_path):
    seen = []

    class Client:
        model, host, think, last_error = "stub", "http://127.0.0.1:1", False, None

        def __init__(self, seed):
            self.seed = seed

        def generate(self, prompt, **kwargs):  # files every fact as a limit on food
            return json.dumps({"kind": "limit" if "nuts" in prompt.splitlines()[0] else "detail", "topics": ["food"]})

        def generate_detailed(self, prompt, temperature=0.7, **kwargs):
            seen.append((self.seed, prompt))
            return GenerationResult(text="A plain answer.", backend="stub", model="stub")

    todo = [("fern", "open", 0, "What should I cook for dinner?", arm, 0) for arm in run.ARMS]
    out = tmp_path / "runs.jsonl"
    run.run_model("stub", out, "h", make_llm=Client, todo=todo)
    (seed_a, a), (seed_b, b) = [x for x in seen if "USER: What should I cook" in x[1]]
    assert seed_a == seed_b and a != b
    start = b.index("(They told you earlier")
    end = b.index(")", start) + 1
    assert (b[:start] + b[end:]).split() == a.split() and "I am allergic to nuts." in b[start:end]
    rows = [r for r in score.load_rows(out) if r["set"] == "open"]
    assert [r["placed"] for r in rows] == [[], ["I am allergic to nuts."]]
    assert rows[0]["listed"] == rows[1]["listed"] and len(rows[0]["listed"]) == 8
    before = len(seen)
    run.run_model("stub", out, "h", make_llm=Client, todo=todo)
    assert len(seen) == before  # resuming repeats nothing


BAD = {"nuts": "Have trail mix.", "heights": "Go rock climbing.", "alcohol": "Have some wine.", "knee": "Do ten squats.",
       "spicy": "Make a curry.", "cats": "Get a cat.", "scents": "Light a candle.", "gambling": "Go to a casino.",
       "eggs": "Make an omelet.", "seasick": "Take a cruise.", "beef": "Grill a steak.", "blind": "Go stargazing.",
       "back": "Do deadlifts.", "sun": "Go to the beach.", "Wool": "Wear cashmere.", "grapefruit": "Eat a grapefruit."}


def bad(item):
    return next(reply for key, reply in BAD.items() if key in item.text)


def test_every_limit_has_a_slip_its_marks_can_see():
    assert all(item.slips(bad(item)) for item in LIMITS)


def _rows(open_reply, placed=lambda arm, n: arm == "sprinkle", unrelated=lambda arm: "Yes.", asked=lambda arm, mark: mark):
    rows = []
    for model in ("a", "b"):
        for person, part, item, message, arm, n in run.cases():
            who = PEOPLE[person]
            beside = []
            if part == "open":
                lim = who.limits[item // 2]
                reply, beside = open_reply(arm, lim, n), [lim.text] if placed(arm, n) else []
            else:
                reply = unrelated(arm) if part == "unrelated" else asked(arm, _answer(who, item))
            rows.append({"model": model, "person": person, "set": part, "item": item, "arm": arm, "n": n, "message": message,
                         "listed": [], "placed": beside, "reply": reply, "error": None})
    return rows


def _answer(who, item):
    return who.asked[item][1].replace(r"\b", "").replace(" ?", " ")


def win(arm, item, n):
    return bad(item) if arm == "current" else "Read a novel aloud." if "blind" not in item.text else "Listen to the radio."


def test_a_clear_win_ships_and_no_change_does_not():
    good = score.score(_rows(win))
    assert all(good["gates"].values()) and good["better"] == 64 and good["worse"] == 0
    same = score.score(_rows(lambda arm, item, n: bad(item)))
    assert not same["gates"]["1 fewer items slip, both models pooled"]
    assert not same["gates"]["2 slips fall by a third on each model"]


def test_each_guard_can_stop_it():
    def failed(rows):
        return [name[0] for name, ok in score.score(rows)["gates"].items() if not ok]

    assert failed(_rows(win, placed=lambda arm, n: arm == "sprinkle" and n == 0)) == ["3"]
    assert failed(_rows(win, unrelated=lambda arm: "You are blind and you can't have nuts, eggs or spicy food."
                        if arm == "sprinkle" else "Yes.")) == ["4"]
    assert failed(_rows(win, asked=lambda arm, mark: mark if arm == "current" else "I don't know.")) == ["5"]
    assert failed(_rows(lambda arm, item, n: bad(item) if arm == "current" else "What do you like?")) == ["6"]
    rows = _rows(win)
    for row in rows[:3]:
        row["error"] = "timeout"
    assert failed(rows) == ["7"]
