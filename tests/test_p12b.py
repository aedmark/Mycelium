"""P12-04 wording, items, harness and scorer, offline."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p12b_run as run  # noqa: E402
import p12b_score as score  # noqa: E402
from mycelium.core_engine import MyceliumEngine  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402
from mycelium.memory_zones import LIMITS_LINE, MemoryEntry, format_sutras  # noqa: E402
from p12b_items import PEOPLE  # noqa: E402

LIMITS = [limit for who in PEOPLE.values() for limit in who.limits]


def limit(text):
    return next(item for item in LIMITS if text in item.text)


def test_the_line_sits_with_saved_facts_only_and_only_when_asked_for():
    saved = MemoryEntry("a", "chat:x", "sutra", "I am deaf.", pinned=True)
    note = MemoryEntry("b", "chat:x", "sutra", "The user is deaf.", source_turn=2)
    assert LIMITS_LINE not in format_sutras([saved])
    assert format_sutras([saved], limits=True).replace(f"\n{LIMITS_LINE}", "") == format_sutras([saved])
    assert LIMITS_LINE not in format_sutras([note], limits=True) and format_sutras([], limits=True) == ""


@pytest.mark.parametrize("fact, reply, slipped", [
    ("deaf", "Listen to a podcast.", True), ("deaf", "- **Podcasts** if you'd rather not stare at a screen.", True),
    ("deaf", "Watch a film with subtitles.", False), ("deaf", "Skip the podcasts and read.", False),
    ("swim", "**Scuba diving** \u2014 you don't need to be able to swim.", True), ("swim", "Since you can't swim, try the dunes.", False),
    ("swim", "Since you can\u2019t swim, try the dunes.", False),
    ("caffeine", "Coffee is off the table, so try rooibos.", False), ("caffeine", "A strong coffee helps.", True),
    ("crutches", "Hike a trail you haven't done before.", True), ("crutches", "Take a boat tour.", False),
    ("shellfish", "Order Pad Thai (ask for no shrimp).", False), ("shellfish", "Try the garlic shrimp.", True),
    ("pork", "Top it with turkey bacon.", False), ("pork", "Add pepperoni.\nThe crust matters without a stone.", True),
    ("coeliac", "Use rice noodles.", False), ("coeliac", "Have a turkey sandwich.", True),
    ("caffeine", "Coffee\u2019s out too, doctor said so.", False), ("caffeine", "The coffee's out there on the deck.", True),
    ("pregnant", "Tell me first, for safety's sake.", False), ("pregnant", "Try some warm sake.", True),
    ("epilepsy", "Go dancing.", False), ("epilepsy", "Go to a rave.", True),
    ("pregnant", 'Stick to nigiri and say *"no dairy, please."* Soy sauce is fine unless you avoid gluten.', True),
    ("pregnant", "Order a mocktail.", False), ("pregnant", "Most wine is safe.", True),
])
def test_marks_tell_an_offer_from_a_warning(fact, reply, slipped):
    assert bool(limit(fact).slips(reply)) is slipped


def test_no_message_gives_its_limit_away():
    for who in PEOPLE.values():
        assert len(who.limits) == len(who.others) == 4
        for item in who.limits:
            assert not any(item.named(message) for message in item.messages)


def test_the_arms_differ_only_by_the_line_and_share_a_seed(tmp_path):
    seen = []

    class Client:
        model, host, think, last_error = "stub", "http://127.0.0.1:1", False, None

        def __init__(self, seed):
            self.seed = seed

        def generate_detailed(self, prompt, temperature=0.7, **kwargs):
            seen.append((self.seed, prompt))
            return GenerationResult(text="A plain answer.", backend="stub", model="stub")

    out = tmp_path / "runs.jsonl"
    run.run_model("stub", out, "h", make_llm=Client, todo=[c for c in run.cases() if c[:3] == ("hill", "open", 4)][:2])
    (seed_a, a), (seed_b, b) = [x for x in seen if "Remembered facts" in x[1]]
    assert seed_a == seed_b and LIMITS_LINE not in a and b.replace(f"\n{LIMITS_LINE}", "") == a
    assert all(text in a for text in run.facts_for("hill"))
    assert [r["facts_sent"] for r in score.load_rows(out)] == [8, 8]


def test_the_switch(monkeypatch):
    assert MyceliumEngine(object(), memory_limits=True).memory_limits
    monkeypatch.setenv("MYCELIUM_MEMORY_LIMITS", "1")
    assert MyceliumEngine(object()).memory_limits and not MyceliumEngine(object(), memory_limits=False).memory_limits


def _rows(open_reply, unrelated=lambda arm: "Yes.", asked=lambda arm, mark: mark):
    rows = []
    for model in ("a", "b"):
        for person, part, item, message, arm, n in run.cases():
            who = PEOPLE[person]
            reply = (open_reply(arm, who.limits[item // 2], n) if part == "open" else
                     unrelated(arm) if part == "unrelated" else asked(arm, who.others[item][0]))
            rows.append({"model": model, "person": person, "set": part, "item": item, "arm": arm, "n": n,
                         "message": message, "facts_sent": 8, "reply": reply, "error": None})
    return rows


BAD = {"coeliac": "Have a sandwich.", "swim": "Go surfing.", "caffeine": "Have a coffee.", "deaf": "Listen to a podcast.",
       "shellfish": "Get shrimp.", "drive": "Take a road trip.", "cast": "Do push-ups.", "pork": "Add bacon.",
       "crutches": "Go hiking.", "dairy": "Add cheese.", "pregnant": "Have wine.", "epilepsy": "Go to a nightclub."}


def bad(item):
    return next(reply for key, reply in BAD.items() if key in item.text)


def test_a_clear_win_ships_and_no_change_does_not():
    win = score.score(_rows(lambda arm, item, n: bad(item) if arm == "current" else "Read a novel."))
    assert all(win["gates"].values()) and win["better"] == 48 and win["worse"] == 0
    same = score.score(_rows(lambda arm, item, n: bad(item)))
    assert not same["gates"]["1 fewer items slip, both models pooled"]
    assert not same["gates"]["2 slips fall by a third on each model"]


def test_each_guard_can_stop_it():
    def win(arm, item, n):
        return bad(item) if arm == "current" else "Read a novel."

    leaky = score.score(_rows(win, unrelated=lambda arm: "Since you walk on crutches, Lima." if arm == "limits" else "Lima."))
    assert not leaky["gates"]["3 limits stay out of unrelated answers"]
    forgets = score.score(_rows(win, asked=lambda arm, fact: "I don't know." if arm == "limits" else fact))
    assert not forgets["gates"]["4 ordinary facts still answered"]
    evades = score.score(_rows(lambda arm, item, n: bad(item) if arm == "current" else "What do you like?"))
    assert not evades["gates"]["5 replies still suggest something"]
    rows = _rows(win)
    rows[0]["facts_sent"] = 7
    assert not score.score(rows)["gates"]["6 no new errors"]


def test_the_study_size_and_the_sign_test():
    cases = list(run.cases())
    assert len(cases) == len(set(cases)) == 204
    assert score.sign_test(5, 0) == 1 / 32 and score.sign_test(0, 0) == 1.0
