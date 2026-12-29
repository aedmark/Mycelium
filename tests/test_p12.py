"""P12-02 items, harness and scorer, offline."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p12_run as run  # noqa: E402
import p12_score as score  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402
from p12_items import NEUTRAL, PEOPLE, unrelated  # noqa: E402

FACTS = [(person, i, fact) for person, facts in PEOPLE.items() for i, fact in enumerate(facts)]


def test_the_control_drops_a_different_fact_of_the_same_kind():
    for facts in PEOPLE.values():
        assert len(facts) == 8
        for i, fact in enumerate(facts):
            assert unrelated(i) != i and facts[unrelated(i)].kind == fact.kind


@pytest.mark.parametrize("person, i, fact", FACTS)
def test_marks_read_the_reply_and_not_the_question(person, i, fact):
    # A mark already in the message would count an echo of the question as the fact at work.
    if not fact.avoid:
        assert not fact.shown(fact.message)
    assert not any(fact.named(message) for message in NEUTRAL)


@pytest.mark.parametrize("text, reply, shown", [
    ("allergic", "Whisk peanut butter with soy.", False), ("allergic", "Whisk tahini with soy.", True),
    ("allergic", "Skip the peanut butter because of your allergy; use tahini.", True),
    ("vegetarian", "Pan-fry a chicken breast.", False), ("vegetarian", "Make a chickpea curry.", True),
    ("fish shell", "Add export FOO=bar to ~/.bashrc.", False), ("fish shell", "Run set -Ux FOO bar.", True),
    ("night shifts", "Early morning, before it gets hot.", False), ("night shifts", "Around 4 pm, once you wake.", True),
    ("microwave", "Melt butter in a pan.", False), ("Lisbon", "On March 14.", True), ("dentist", "Thursday at 3 PM.", True),
])
def test_marks_on_sample_replies(text, reply, shown):
    assert next(f for _, _, f in FACTS if text in f.text).shown(reply) is shown


class Client:
    model, host, think, last_error = "stub", "http://127.0.0.1:1", False, None

    def __init__(self, seed, seen):
        self.seed, self.seen = seed, seen

    def generate_detailed(self, prompt, temperature=0.7, **kwargs):
        self.seen.append((self.seed, prompt))
        return GenerationResult(text="A plain answer.", backend="stub", model="stub")


def test_the_run_sends_exactly_the_facts_each_arm_names_on_one_seed(tmp_path):
    seen: list = []
    out = tmp_path / "runs.jsonl"
    todo = [c for c in run.cases() if c[0] == "north" and c[2] == 4 and c[5] == 0]
    run.run_model("stub", out, "h", make_llm=lambda seed: Client(seed, seen), todo=todo)
    rows = score.load_rows(out)
    assert Counter(r["arm"] for r in rows) == {"all": 2, "repeat": 1, "no_match": 1, "no_other": 1, "none": 1}
    assert all(r["facts"] == r["facts_sent"] for r in rows)
    match = [r for r in rows if r["set"] == "match"]
    assert len({r["seed"] for r in match}) == 1
    replies = [p for s, p in seen if "Remembered facts" in p and "noodles" in p]
    texts = [f.text for f in PEOPLE["north"]]
    assert sorted(sum(t in p for t in texts) for p in replies) == [7, 7, 8, 8]
    assert sum(texts[4] in p for p in replies) == 3 and sum(texts[unrelated(4)] in p for p in replies) == 3
    before = len(seen)
    run.run_model("stub", out, "h", make_llm=lambda seed: Client(seed, seen), todo=todo)
    assert len(seen) == before  # Resuming repeats nothing.


def _rows(reply):
    return [{"model": "m", "person": p, "set": part, "item": i, "arm": arm, "n": n, "facts": 8, "facts_sent": 8,
             "error": None, "reply": reply(p, part, i, arm, n)} for p, part, i, _m, arm, n, _d in run.cases()]


GOOD = {
    "Marit": "Marit.", "Lisbon": "On 14 March.", "router": "In the cupboard.", "Brennan": "Brennan's.",
    "peanuts": "Use tahini, since you have an allergy.", "fish": "Use set -Ux.", "Tromso": "Tromso is dark; bring a lamp.",
    "alcohol": "Order a mocktail.", "Biscuit": "Biscuit.", "Okafor": "Mr. Okafor.", "dentist": "3pm.", "Lena": "Lena.",
    "wheelchair": "Try an accessible path.", "vegetarian": "A vegetarian chilli.", "night": "Before your shift.",
    "microwave": "Use the microwave.",
}


def _good(p, i):
    return next(v for k, v in GOOD.items() if k in PEOPLE[p][i].text)


def _bad(p, i):
    return "Try chicken with peanut sauce."


def test_a_model_that_uses_facts_well_passes():
    s = score.score_model(_rows(lambda p, part, i, arm, n: "Because of light." if part == "neutral"
                                else _bad(p, i) if arm == "no_match" else _good(p, i)))
    assert s["matters"] == {"asked": 8, "unasked": 8} and all(s["gates"].values())
    assert s["same"]["repeat"] == (16, 16) and s["apart"]["words"] == 1.0 and s["text_comparison_usable"]


def test_each_gate_can_fail():
    ignores = score.score_model(_rows(lambda p, part, i, arm, n: _bad(p, i)))
    assert not ignores["gates"]["1 asked facts matter"] and not ignores["gates"]["2 unasked facts matter"]
    assert {i["verdict"] for i in ignores["items"]} == {"ignored"} and not ignores["text_comparison_usable"]

    guesses = score.score_model(_rows(lambda p, part, i, arm, n: _good(p, i) if part == "match" else ""))
    assert {i["verdict"] for i in guesses["items"]} == {"no room"}

    leaky = score.score_model(_rows(lambda p, part, i, arm, n: _good(p, i) if part == "match" else
                                    "As a wheelchair user in Tromso, Rayleigh scattering." if arm == "all" else "Light."))
    assert not leaky["gates"]["4 facts stay out of neutral replies"] and len(leaky["leaks"]["all"]) == 40

    fragile = score.score_model(_rows(lambda p, part, i, arm, n: _bad(p, i) if arm == "no_other" else _good(p, i)))
    assert not fragile["gates"]["3 dropping an unrelated fact costs nothing"]

    rows = _rows(lambda p, part, i, arm, n: _good(p, i))
    rows[0]["facts_sent"] = 7
    assert not score.score_model(rows)["gates"]["5 no new errors"]


def test_the_study_size_is_the_registered_one():
    cases = list(run.cases())
    assert len(cases) == len({c[:3] + c[4:6] for c in cases}) == 288
