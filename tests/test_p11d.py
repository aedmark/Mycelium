"""P11-03 tools: the runner must not pass off an empty or broken run as data, and the scorer must see synonym swaps."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p11d_run as run  # noqa: E402
import p11d_score as score  # noqa: E402
from p11d_prompts import DESIGN, HELD_OUT  # noqa: E402

ASKS = ("Describe a kiln.", "Describe a fjord.")


def _rows(arm, replies, model="m"):
    """``replies``: {ask: [reply, ...]}"""
    return [{"model": model, "arm": arm, "message": ask, "reply": r, "validator": ["accepted"], "seconds": 1.0}
            for ask, group in replies.items() for r in group]


CURRENT = _rows("current", {a: ["salt cobalt"] * 3 for a in ASKS})


class FakeLLM:
    last_error = "timed out"

    def __init__(self, reply):
        self.reply, self.fixed_seed = reply, 0

    def generate(self, prompt, temperature=0.8):
        return self.reply


def test_design_and_held_out_asks_never_overlap():
    design, held_out = ({p for chat in part for p in chat} for part in (DESIGN, HELD_OUT))
    assert not design & held_out
    assert (len(design), len(held_out)) == (12, 32)


@pytest.mark.parametrize("argv", [["--set", "design"], ["--set", "design", "--arms", "qwen4:latest", "gemma4:12b"]])
def test_a_run_with_no_models_or_a_misread_arm_is_refused(argv):
    with pytest.raises(SystemExit) as stop:
        run.main(argv)
    assert stop.value.code == 2


def test_an_outage_stops_the_chat_instead_of_becoming_a_reply():
    engine = run.make_engine("m", "http://127.0.0.1:1", "current")
    engine.llm = FakeLLM(None)
    with pytest.raises(RuntimeError, match="timed out"):
        run.run_chat(engine, "m", "current", "design", 0, ["Describe a hill."], 0)


def test_each_row_keeps_only_its_own_receipts_and_a_stopped_run_resumes(tmp_path, monkeypatch):
    monkeypatch.setitem(run.SETS, "design", [["Describe a hill.", "Describe a pond."]])
    real = run.make_engine

    def fake(model, host, arm):
        engine = real(model, host, arm)
        engine.llm = FakeLLM("A quiet forest.")
        return engine

    monkeypatch.setattr(run, "make_engine", fake)
    out = tmp_path / "runs.jsonl"
    for _ in range(2):  # the second pass finds every chat already done
        run.run_model("m", "design", ["current", "habits"], out, "")
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(rows) == 2 * run.REPEATS * 2
    assert all(r["validator"] == ["accepted"] for r in rows)
    assert all(len(r["motifs"]) == (r["arm"] == "habits") for r in rows)


def test_swapping_one_trope_for_another_everywhere_gains_nothing():
    rows = CURRENT + _rows("swap", {a: ["brine cobalt"] * 3 for a in ASKS})
    report = score.analyse(rows, ["swap"])
    assert report["same_ask"]["swap"]["diff"] == 0 and not report["same_ask"]["swap"]["falls"]
    assert not report["cross_ask"]["swap"]["m"]["falls"]


def test_varied_images_fall_on_both_comparisons():
    rows = CURRENT + _rows("vary", {ASKS[0]: ["gorse", "umber", "plinth"], ASKS[1]: ["kestrel", "gantry", "tallow"]})
    report = score.analyse(rows, ["vary"])
    assert report["same_ask"]["vary"]["falls"] and report["cross_ask"]["vary"]["m"]["falls"]


def test_meaning_catches_a_trope_scattered_over_synonyms():
    vectors = {"salt": [1, 0, 0], "brine": [0.95, 0.31, 0], "seaspray": [0.95, 0, 0.31], "gantry": [0, 1, 0]}
    near = score.Meaning(set(vectors), embed=lambda vocabulary: [vectors[w] for w in vocabulary])
    assert score.jaccard({"brine"}, {"seaspray"}) == 0
    assert near({"brine"}, {"seaspray"}) > 0.85
    assert near({"salt"}, {"gantry"}) == pytest.approx(0, abs=1e-6)


def test_an_incomplete_run_is_not_scored_as_whole():
    with pytest.raises(ValueError, match="incomplete run"):
        score.analyse(CURRENT + _rows("vary", {ASKS[0]: ["gorse"] * 3, ASKS[1]: ["gorse"] * 2}), ["vary"])


def test_words_of_the_ask_are_not_shared_images():
    assert score.images({"message": "Describe a kiln.", "reply": "The kiln glowed cobalt."}) == {"glowed", "cobalt"}
