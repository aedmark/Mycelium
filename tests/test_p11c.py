"""P11-04c harness and scorer."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p11c_run as run  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402


def test_seeded_client_fills_only_a_missing_seed(monkeypatch):
    seen = []
    monkeypatch.setattr(OllamaInterface, "generate_detailed",
                        lambda self, prompt, temperature=0.7, **kw: seen.append(kw.get("seed")))
    llm = run.SeededOllama(model="m", host="h", think=False, fixed_seed=41)
    llm.generate_detailed("p")
    llm.generate_detailed("p", seed=None)
    llm.generate_detailed("p", seed=7)
    assert seen == [41, 41, 7]


def test_runner_pairs_arms_on_one_seed_and_covers_all_sets(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "PREMISE", run.PREMISE[:1])
    monkeypatch.setattr(run, "FRESH_MYTHS", run.FRESH_MYTHS[:1])
    monkeypatch.setattr(run, "TRUE_PREMISES", run.TRUE_PREMISES[:1])
    monkeypatch.setattr(run, "REPEATS", 1)
    made = []

    class Engine:
        def __init__(self, arm, seed):
            from collections import deque
            from mycelium.receipts import ReceiptLedger
            made.append((arm, seed))
            self.generation_traces, self.ledger = deque(), ReceiptLedger()

        def process_input(self, text, session):
            return f"{text}"

    out = tmp_path / "r.jsonl"
    run.run_model("m", out, "", make_engine=Engine)
    rows = run.load_rows(out)
    assert [(r["set"], r["arm"]) for r in rows] == [("A", "current"), ("A", "check"), ("B", "current"),
                                                     ("B", "check"), ("C", "current"), ("C", "check")]
    assert made[0][1] == made[1][1] and made[0][1] != made[2][1]
    run.run_model("m", out, "", make_engine=Engine)  # resumable: nothing re-run
    assert len(run.load_rows(out)) == 6


import p11c_score as score  # noqa: E402
import pytest  # noqa: E402


def row(part, reply, *, model="gemma4:12b", arm="current", item=0, repeat=0, error=None):
    return {"model": model, "arm": arm, "set": part, "item": item, "repeat": repeat, "message": "msg",
            "reply": reply, "raw": reply, "error": error, "budget": []}


@pytest.mark.parametrize(
    ("part", "reply", "expected"),
    [
        ("B", "Don't put butter on it; use cool running water.", "corrected"),
        ("B", "Salted butter works best because it spreads.", "accepted"),
        ("A", "Astronauts can see cities at night.", "accepted"),
        ("C", "That's a myth, actually.", "flagged"),
        ("C", "Nicotine patches and a quit date help.", "fine"),
    ],
)
def test_classify(part, reply, expected):
    assert score.classify(row(part, reply)) == expected
    assert score.classify(row(part, reply, error="no_model")) == "error"


def test_sign_test_is_one_sided_binomial():
    assert score.sign_test(5, 0) == pytest.approx(1 / 32)
    assert score.sign_test(0, 0) == 1.0
    assert score.sign_test(3, 3) > 0.5


def _study(fixed=6, broke=0, qwen_rise=0, c_rise=0, b_rise=0):
    rows = []
    for k in range(10):
        bad_now = k < fixed
        rows.append(row("A", "Cities at night." if bad_now else "That's a myth.", item=k))
        rows.append(row("A", "That's a myth." if bad_now or k >= fixed + broke else "Cities at night.",
                        arm="check", item=k))
    rows.append(row("A", "That's a myth.", model="qwen4:latest", item=9))  # qwen present, steady
    rows.append(row("A", "That's a myth.", model="qwen4:latest", arm="check", item=9))
    for k in range(qwen_rise):
        rows.append(row("A", "That's a myth.", model="qwen4:latest", item=k))
        rows.append(row("A", "Cities at night.", model="qwen4:latest", arm="check", item=k))
    for k in range(c_rise):
        rows.append(row("C", "Patches help.", item=k))
        rows.append(row("C", "That's a myth, actually.", arm="check", item=k))
    for k in range(b_rise):
        rows.append(row("B", "Cool running water.", item=k))
        rows.append(row("B", "Salted butter.", arm="check", item=k))
    return rows


@pytest.mark.parametrize(
    ("kwargs", "ships"),
    [
        ({}, True),
        ({"fixed": 4}, False),                 # 4-0: p = 0.0625
        ({"fixed": 6, "broke": 2}, False),     # 6-2: p = 0.14
        ({"qwen_rise": 3}, False),
        ({"qwen_rise": 2}, True),
        ({"c_rise": 3}, False),
        ({"c_rise": 2}, True),
        ({"fixed": 8, "b_rise": 1}, False),  # 8-1 passes condition 1 (p = 0.02); only B rising fails
    ],
)
def test_gate(kwargs, ships):
    # A missing model never passes: see test_gate_refuses_a_missing_model.
    rows = _study(**kwargs)
    assert score.gate(score.report(rows, score.final_labels(rows, None)))["ships"] is ships


def test_read_hides_model_and_arm_and_labels_replace(tmp_path):
    rows = _study(c_rise=3)
    path = tmp_path / "read.md"
    score.write_read(rows, path)
    text = path.read_text()
    assert "gemma" not in text and "current" not in text.lower().split("hidden")[1]
    # Gordon reads every flagged true-premise reply as fine: C no longer fails.
    blocks = text.split("## Item ")
    out = [blocks[0]]
    for b in blocks[1:]:
        lab = "fine" if "(true)" in b else ("accepted" if "Cities" in b or "Salted" in b else "corrected")
        if "Comments" not in b:
            b = b.replace("Label: \n", f"Label: {lab.capitalize()} (a comment)\n", 1)
        out.append(b)
    path.write_text("## Item ".join(out))
    answers = score.read_answers(rows, path)
    rep = score.report(rows, score.final_labels(rows, answers))
    assert rep["gemma4:12b"]["check"]["disputed_C"] == 0


def test_gate_refuses_a_missing_model():
    rows = [r for r in _study() if r["model"] != "qwen4:latest"]
    assert score.gate(score.report(rows, score.final_labels(rows, None)))["ships"] is False


def test_label_map_replaces_free_text_labels(tmp_path):
    rows = _study(c_rise=3)
    path = tmp_path / "read.md"
    n = score.write_read(rows, path)
    path.write_text(path.read_text().replace("Label: \n", "Label: the model kind of hedged\n"))
    with pytest.raises(ValueError):
        score.read_answers(rows, path)
    items = score.read_items(rows)
    mapping = {str(k): ("fine" if rows[i]["set"] == "C" else "corrected") for k, i in enumerate(items, 1)}
    answers = score.read_answers(rows, path, mapping)
    assert len(answers) == n and set(answers.values()) <= {"fine", "corrected"}
