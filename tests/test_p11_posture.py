"""P11-02 Part B harness and scorer: the arms differ only by the weight read, and the gate is the pre-registered one."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p11_posture_run as run  # noqa: E402
import p11_posture_score as score  # noqa: E402
from mycelium.core_engine import MyceliumEngine  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402
from mycelium.somatic_budget import HEAVY_GUIDANCE  # noqa: E402


class Fake:
    backend = "ollama"
    model = "fake:1b"

    def __init__(self, text="That's a huge moment. What happens next?"):
        self.text, self.calls = text, []

    def generate_detailed(self, prompt, temperature=0.7, *, seed=None, **_):
        self.calls.append({"prompt": prompt, "seed": seed, "temperature": temperature})
        return GenerationResult(text=self.text, backend="ollama", model=self.model,
                                sent={"temperature": temperature, "seed": seed}, done_reason="stop")


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(run, "MESSAGES", [("She said yes!!", "heavy"), ("Write a haiku about Mondays.", "light")])
    monkeypatch.setattr(run, "REPEATS", 2)


def test_arms_differ_only_in_the_weight_read(tmp_path, small):
    llm = Fake()
    out = tmp_path / "r.jsonl"
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=llm), llm=llm, weight_for=lambda m, i: 0.9)
    rows = run.load_rows(out)
    assert len(rows) == 2 * 2 * 2
    heavy_rows = [r for r in rows if r["label"] == "heavy"]
    assert {(r["arm"], r["budget_heavy"]) for r in heavy_rows} == {("current", False), ("heavy", True)}
    # A light message never takes the posture, whatever the stored read says (the floor alone decides it here).
    light = [r for r in rows if r["label"] == "light"]
    assert not any(r["budget_heavy"] for r in light if r["arm"] == "current")
    cur, hv = llm.calls[0], llm.calls[1]
    assert cur["seed"] == hv["seed"] and cur["temperature"] == hv["temperature"] == 0.7
    assert HEAVY_GUIDANCE not in cur["prompt"] and HEAVY_GUIDANCE in hv["prompt"]
    # Under heavy, the mirror opening is a rejected first draft and the trailing question is trimmed.
    hv_row = next(r for r in heavy_rows if r["arm"] == "heavy")
    assert hv_row["rejected"] == "mirror_opening" and not hv_row["reply"].endswith("?")
    cur_row = next(r for r in heavy_rows if r["arm"] == "current")
    assert cur_row["rejected"] is None and cur_row["reply"].endswith("?")
    before = len(llm.calls)
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=llm), llm=llm, weight_for=lambda m, i: 0.9)
    assert len(llm.calls) == before


def _rows(heavy_text, current_text="That sounds huge! What's next?", models=("m0", "m1")):
    rows = []
    for model in models:
        for mi in range(40):
            label = "heavy" if mi < 20 else "light"
            for arm in ("current", "heavy"):
                text = heavy_text if (arm == "heavy" and label == "heavy") else current_text
                rows.append({"model": model, "message_index": mi, "message": f"msg {mi}", "label": label,
                             "repeat": 0, "arm": arm, "reply": text,
                             "rejected": None})
    return rows


def test_mechanical_gate_needs_both_counters_to_drop_on_both_models():
    good = score.analyse(_rows("Six years is a long silence to break."))
    assert all(m["passes"] for m in score.mechanical_pass(good).values())
    still_mirrors = score.analyse(_rows("That sounds huge. Lunch is a start."))
    assert not any(m["mirror_opening_drops"] for m in score.mechanical_pass(still_mirrors).values())
    assert "mechanical half failed" in score.verdict(still_mirrors, None)


@pytest.mark.parametrize(("rejected_messages", "ok"), [(5, True), (6, False)])
def test_rejection_above_a_quarter_fails_the_gate(rejected_messages, ok):
    rows = _rows("Six years is a long silence to break.")
    for r in rows:
        if r["arm"] == "heavy" and r["label"] == "heavy" and r["message_index"] < rejected_messages:
            r["rejected"] = "mirror_opening"
    mech = score.mechanical_pass(score.analyse(rows))
    assert mech["m0"]["rejection_ok"] is ok and mech["m0"]["passes"] is ok


def _answer(tmp_path, rows, choose):
    path = tmp_path / "blind.md"
    score.write_blind(rows, path)
    text = path.read_text()
    for p in score.blind_pairs(rows):
        want = choose(p)
        ans = "same" if want == "same" else ("A" if p["a_arm"] == want else "B")
        text = text.replace("Answer: \n", f"Answer: {ans}\n", 1)
    path.write_text(text)
    return path


@pytest.mark.parametrize(
    ("choose", "expected"),
    [
        (lambda p: "same", "ships"),
        (lambda p: "heavy", "ships"),
        (lambda p: "current", "preferred current"),
        (lambda p: "current" if p["model"] == "m1" and int(p["message"].split()[1]) < 15 else "heavy",
         "preferred current"),
    ],
)
def test_read_gate(tmp_path, choose, expected):
    rows = _rows("Six years is a long silence to break.")
    for r in rows:
        r["message"] = f"msg {r['message_index']}"
    read = score.score_answers(rows, _answer(tmp_path, rows, choose))
    assert read["pairs"] == 40
    assert expected in score.verdict(score.analyse(rows), read)


def test_blind_pairs_are_heavy_only_and_recomputable():
    rows = _rows("Six years is a long silence to break.")
    pairs = score.blind_pairs(rows)
    assert len(pairs) == 40 and pairs == score.blind_pairs(rows)
    assert all(int(p["message"].split()[1]) < 20 for p in pairs)
