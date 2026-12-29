"""P11-03 tools: the runner must not pass off an empty or broken run as data, and the scorer must see synonym swaps."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p11d_foresight as foresight  # noqa: E402
import p11d_run as run  # noqa: E402
import p11d_score as score  # noqa: E402
from p11d_prompts import DESIGN, HELD_OUT  # noqa: E402

ASKS = ("Describe a kiln.", "Describe a fjord.")


def _rows(arm, replies, model="m"):
    """``replies``: {ask: [reply, ...]}"""
    return [{"model": model, "arm": arm, "message": ask, "reply": r, "validator": ["accepted"], "motifs": [], "seconds": 1.0}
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


def _gate_rows(foresee=("gorse", "umber")):
    rows = []
    for model in ("gemma4:12b", "qwen4:latest"):
        for i in range(8):
            ask = f"Describe place{'abcdefgh'[i]}."
            for arm, replies in (("current", ("salt cobalt",) * 2), ("foresee", tuple(f"{w}{'klmnopqr'[i]}" for w in foresee))):
                rows += [{"model": model, "arm": arm, "message": ask, "reply": r, "repeat": n, "seconds": 1.0,
                          "validator": ["accepted"], "motifs": ["foreseen=9 worn=x"] if arm == "foresee" else []}
                         for n, r in enumerate(replies)]
    return rows


def _conditions(rows):
    report = score.analyse(rows, ["foresee"], score.GATE_ALPHA)
    return score.mechanical(report, report)


def _fails(rows):
    return {name.split(",")[0] for name, held in _conditions(rows).items() if not held}


def test_the_gate_passes_varied_replies_and_fails_unchanged_ones():
    varied = [dict(r, reply=r["reply"] + " plinth") if r["arm"] == "foresee" else r for r in _gate_rows()]
    assert _fails(varied) == set()
    unchanged = [dict(r, reply="salt cobalt") for r in _gate_rows()]
    assert {"same_ask falls", "same_ask lower", "cross_ask falls"} <= _fails(unchanged)


@pytest.mark.parametrize(("change", "condition"), [
    ({"reply": "[FIREWALL REJECTION]: no plinth"}, "failures"),
    ({"reply": "Worn-out plinth"}, "no leak"),
    ({"reply": "gorse umber plinth gantry tallow"}, "length"),
    ({"motifs": ["foreseen=0 worn=x"]}, "foresight answered"),
])
def test_each_guard_can_fail_the_gate(change, condition):
    rows = [dict(r, **change) if r["arm"] == "foresee" else r for r in _gate_rows()]
    assert condition in _fails(rows)


def test_a_model_that_starts_repeating_itself_across_asks_fails():
    rows = [dict(r, reply=f"salt cobalt gantry {'x' * 4}{r['message'][-2]}") if r["arm"] == "foresee"
            else dict(r, reply=f"zinc{r['message'][-2]} loam{r['message'][-2]}") for r in _gate_rows()]
    assert "cross_ask does not rise" in _fails(rows)


def _answered(tmp_path, rows, choose):
    path = tmp_path / "read.md"
    assert score.write_blind(rows, path) == 8
    text = path.read_text()
    assert "foresee" not in text and "gemma" not in text
    for p in score.blind_pairs(rows):
        text = text.replace("Answer: \n", f"Answer: {choose(p)}\n", 1)
    path.write_text(text)
    return score.score_answers(rows, path)


def test_the_read_counts_arms_not_letters_and_splits_models_evenly(tmp_path):
    rows = _gate_rows()
    read = _answered(tmp_path, rows, lambda p: "A" if p["a_arm"] == "foresee" else "`B` (better)")
    assert read["total"] == {"foresee": 8} and read["passes"]
    assert [sum(t.values()) for t in read["by_model"].values()] == [4, 4]
    assert score.verdict({"x": True}, read).startswith("ships")


def test_the_read_fails_when_current_is_preferred(tmp_path):
    read = _answered(tmp_path, _gate_rows(), lambda p: "A" if p["a_arm"] == "current" else "B")
    assert not read["passes"] and score.verdict({"x": True}, read).startswith("stays off")


def test_one_model_losing_badly_fails_the_read_even_when_the_total_ties(tmp_path, monkeypatch):
    monkeypatch.setattr(score, "MAX_MODEL_DEFICIT", 3)
    favourite = {"gemma4:12b": "foresee", "qwen4:latest": "current"}
    read = _answered(tmp_path, _gate_rows(), lambda p: "A" if p["a_arm"] == favourite[p["model"]] else "B")
    assert read["total"] == {"foresee": 4, "current": 4} and not read["passes"]


def test_a_blank_answer_is_refused(tmp_path):
    with pytest.raises(ValueError, match="expected 8 answers"):
        _answered(tmp_path, _gate_rows(), lambda p: "")


@pytest.mark.parametrize("arm", run.PASSAGES)
def test_a_passage_arm_adds_only_its_passage_and_makes_one_call(arm):
    prompts = {}
    for name in ("current", arm):
        engine = run.make_engine("m", "", name)
        engine.llm = FakeLLM("A quiet forest.")
        seen = prompts[name] = []
        engine.llm.generate = lambda prompt, temperature=0.8, seen=seen: seen.append(prompt) or "A quiet forest."
        engine.process_input("Describe a hill.")
    assert [len(p) for p in prompts.values()] == [1, 1]
    assert prompts[arm][0].replace(run.PASSAGES[arm] + "\n", "") == prompts["current"][0]


def test_foresee_little_keeps_the_forecast_and_adds_one_sentence():
    prompts = {}
    for arm in ("foresee", "foresee_little"):
        engine = run.make_engine("m", "", arm)
        engine.llm = FakeLLM("")
        seen = prompts[arm] = []
        engine.llm.generate = lambda prompt, temperature=0.8, seen=seen: seen.append(prompt) or "brass, gears"
        engine.process_input("Describe a clock.")
    assert prompts["foresee"][0] == prompts["foresee_little"][0]
    assert "brass, gears, rhythmic" in prompts["foresee_little"][1]
    assert prompts["foresee_little"][1].replace(f" {run.LITTLE}", "") == prompts["foresee"][1]


def test_each_wording_replaces_only_the_production_sentence(monkeypatch):
    seen = []
    monkeypatch.setattr(foresight.SeededOllama, "generate_detailed",
                        lambda self, prompt, temperature=0.7, **kw: seen.append(prompt))
    llm = foresight.Reworded(model="m", host="h", think=False, fixed_seed=0)
    for llm.wording in foresight.WORDINGS:
        try:
            foresight.foresee(llm, "Describe a clock.")
        except AssertionError:
            raise
        except Exception:
            pass
    first = {w: next(p for p in seen if text in p) for w, text in foresight.WORDINGS.items()}
    for wording, prompt in first.items():
        assert prompt.replace(foresight.WORDINGS[wording], foresight.PRODUCTION) == first["predict"]


def test_a_forecast_scores_only_for_words_the_replies_chose():
    replies = [{"message": "Describe a clock.", "arm": "current", "reply": "The clock had brass gears."},
               {"message": "Describe a clock.", "arm": "current", "reply": "A brass clock."},
               {"message": "Describe a pond.", "arm": "current", "reply": "Green water."}]
    rows = [{"model": "m", "wording": w, "message": "Describe a clock.", "words": words}
            for w, words in (("predict", ["brass", "gear"]), ("divine", ["clock", "water"]))]
    report = foresight.score(rows, replies)
    assert report[("m", "predict")]["hit"] == pytest.approx(0.75)
    assert report[("m", "divine")]["hit"] == 0 and report[("m", "divine")]["chance"] == pytest.approx(0.5)
