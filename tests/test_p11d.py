"""P11-03 tools: the runner must not pass off an empty or broken run as data, and the scorer must see synonym swaps."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p11d_run as run  # noqa: E402
import p11d_score as score  # noqa: E402
from p11d_prompts import MAIN  # noqa: E402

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


def test_the_main_set_is_24_different_asks():
    assert len({a for chat in MAIN for a in chat}) == 24 and all(len(chat) == 4 for chat in MAIN)


@pytest.mark.parametrize("argv", [["--set", "main"], ["--set", "main", "--arms", "qwen4:latest", "gemma4:12b"]])
def test_a_run_with_no_models_or_a_misread_arm_is_refused(argv):
    with pytest.raises(SystemExit) as stop:
        run.main(argv)
    assert stop.value.code == 2


def test_an_outage_stops_the_chat_instead_of_becoming_a_reply():
    engine = run.make_engine("m", "http://127.0.0.1:1", "current")
    engine.llm = FakeLLM(None)
    with pytest.raises(RuntimeError, match="timed out"):
        run.run_chat(engine, "m", "current", "main", 0, ["Describe a hill."], 0)


def test_each_row_keeps_only_its_own_receipts_and_a_stopped_run_resumes(tmp_path, monkeypatch):
    monkeypatch.setitem(run.SETS, "main", [["Describe a hill.", "Describe a pond."]])
    real = run.make_engine

    def fake(model, host, arm):
        engine = real(model, host, arm)
        engine.llm = FakeLLM("A quiet forest.")
        return engine

    monkeypatch.setattr(run, "make_engine", fake)
    out = tmp_path / "runs.jsonl"
    for _ in range(2):  # the second pass finds every chat already done
        run.run_model("m", "main", ["current", "juggle"], out, "")
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(rows) == 2 * run.REPEATS * 2
    assert all(r["validator"] == ["accepted"] for r in rows)
    assert all(len(r["motifs"]) == (r["arm"] == "juggle") for r in rows)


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


def _gate_rows(juggle=("gorse", "umber")):
    rows = []
    for model in ("gemma4:12b", "qwen4:latest"):
        for i in range(8):
            ask = f"Describe place{'abcdefgh'[i]}."
            for arm, replies in (("current", ("salt cobalt",) * 2), ("juggle", tuple(f"{w}{'klmnopqr'[i]}" for w in juggle))):
                rows += [{"model": model, "arm": arm, "message": ask, "reply": r, "repeat": n, "seconds": 1.0,
                          "validator": ["accepted"], "motifs": ["pair=a+b foreseen=9 worn=x"] if arm == "juggle" else []}
                         for n, r in enumerate(replies)]
    return rows


def _conditions(rows):
    report = score.analyse(rows, ["juggle"], score.GATE_ALPHA)
    return score.mechanical(report, report)


def _fails(rows):
    return {name.split(",")[0] for name, held in _conditions(rows).items() if not held}


def test_the_gate_passes_varied_replies_and_fails_unchanged_ones():
    varied = [dict(r, reply=r["reply"] + " plinth") if r["arm"] == "juggle" else r for r in _gate_rows()]
    assert _fails(varied) == set()
    unchanged = [dict(r, reply="salt cobalt") for r in _gate_rows()]
    assert {"same_ask falls", "same_ask lower", "cross_ask falls"} <= _fails(unchanged)


@pytest.mark.parametrize(("change", "condition"), [
    ({"reply": "[FIREWALL REJECTION]: no plinth"}, "failures"),
    ({"reply": "Worn-out plinth"}, "no leak"),
    ({"reply": "gorse umber plinth gantry tallow"}, "length"),
    ({"motifs": ["pair=a+b foreseen=0 worn=x"]}, "foresight answered"),
])
def test_each_guard_can_fail_the_gate(change, condition):
    rows = [dict(r, **change) if r["arm"] == "juggle" else r for r in _gate_rows()]
    assert condition in _fails(rows)


def test_a_model_that_starts_repeating_itself_across_asks_fails():
    rows = [dict(r, reply=f"salt cobalt gantry {'x' * 4}{r['message'][-2]}") if r["arm"] == "juggle"
            else dict(r, reply=f"zinc{r['message'][-2]} loam{r['message'][-2]}") for r in _gate_rows()]
    assert "cross_ask does not rise" in _fails(rows)


def _answered(tmp_path, rows, choose):
    path = tmp_path / "read.md"
    assert score.write_blind(rows, path) == 8
    text = path.read_text()
    assert "juggle" not in text and "gemma" not in text
    for p in score.blind_pairs(rows):
        text = text.replace("Answer: \n", f"Answer: {choose(p)}\n", 1)
    path.write_text(text)
    return score.score_answers(rows, path)


def test_the_read_counts_arms_not_letters_and_splits_models_evenly(tmp_path):
    rows = _gate_rows()
    read = _answered(tmp_path, rows, lambda p: "A" if p["a_arm"] == "juggle" else "`B` (better)")
    assert read["total"] == {"juggle": 8} and read["passes"]
    assert [sum(t.values()) for t in read["by_model"].values()] == [4, 4]
    assert score.verdict({"x": True}, read).startswith("ships")


def test_the_read_fails_when_current_is_preferred(tmp_path):
    read = _answered(tmp_path, _gate_rows(), lambda p: "A" if p["a_arm"] == "current" else "B")
    assert not read["passes"] and score.verdict({"x": True}, read).startswith("stays off")


def test_one_model_losing_badly_fails_the_read_even_when_the_total_ties(tmp_path, monkeypatch):
    monkeypatch.setattr(score, "MAX_MODEL_DEFICIT", 3)
    favourite = {"gemma4:12b": "juggle", "qwen4:latest": "current"}
    read = _answered(tmp_path, _gate_rows(), lambda p: "A" if p["a_arm"] == favourite[p["model"]] else "B")
    assert read["total"] == {"juggle": 4, "current": 4} and not read["passes"]


def test_a_blank_answer_is_refused(tmp_path):
    with pytest.raises(ValueError, match="expected 8 answers"):
        _answered(tmp_path, _gate_rows(), lambda p: "")


def test_vanilla_sends_the_ask_alone():
    engine = run.make_engine("m", "", "vanilla")
    engine.llm = FakeLLM("")
    seen = []
    engine.llm.generate = lambda prompt: seen.append(prompt) or "A river."
    rows = run.run_chat(engine, "m", "vanilla", "litmus", 0, ["Give me a metaphor for time."], 0)
    assert seen == ["Give me a metaphor for time."] and rows[0]["reply"] == "A river." and rows[0]["motifs"] == []


def test_a_shell_setting_cannot_change_an_arm(monkeypatch):
    monkeypatch.setenv("MUSCARIA_MOTIFS", "juggle")
    assert [run.make_engine("m", "", arm).motif_mode for arm in ("current", "juggle")] == ["off", "juggle"]


def test_a_rerun_of_a_chat_juggles_the_same_pairs():
    def pairs():
        engine = run.make_engine("m", "", "juggle")
        engine.llm = FakeLLM("brass")
        rows = run.run_chat(engine, "m", "juggle", "main", 0, MAIN[0], 1)
        return [r["motifs"][0].split()[0] for r in rows]
    first = pairs()
    assert first == pairs() and all(p.startswith("pair=") for p in first)
    assert all(a != b for a, b in zip(first, first[1:]))


def _litmus(current, juggle):
    ask = "Give me a metaphor for time."
    return score.litmus_conditions(score.litmus(_rows("current", {ask: current}) + _rows("juggle", {ask: juggle})))


def test_the_litmus_wants_fewer_rivers_and_no_new_favourite():
    rivers = ["Time is a river."] * 4
    assert all(_litmus(rivers, ["A moth.", "A kiln.", "A debt.", "A river."]).values())
    assert not _litmus(rivers, rivers)["litmus: rivers at least halved"]
    mixed = ["Time is a river.", "A river.", "A moth.", "A debt."]
    assert _litmus(mixed, ["A sculptor."] * 4) == {
        "litmus: rivers at least halved": True, "litmus: no new favourite, m": False}


def test_a_litmus_without_rivers_judges_nothing():
    assert _litmus(["A moth.", "A kiln.", "A debt.", "A driver."], ["A river."] * 4) == {}


def test_the_wells_arm_carries_its_memory_and_a_resumed_run_rebuilds_it(tmp_path, monkeypatch):
    monkeypatch.setitem(run.SETS, "main", [["Describe a hill."], ["Describe a pond."]])
    real, met = run.make_engine, []

    def fake(model, host, arm):
        engine = real(model, host, arm)
        engine.llm = FakeLLM("A cobalt glacier.")
        engine.llm.model = model
        note = engine._motif_note
        engine._motif_note = lambda *a: met.append((arm, "glacier" in engine.wells.wells(model))) or note(*a)
        return engine

    monkeypatch.setattr(run, "make_engine", fake)
    whole, halves = tmp_path / "whole.jsonl", tmp_path / "halves.jsonl"
    run.run_model("m", "main", ["juggle", "wells"], whole, "", repeats=3)
    assert [w for arm, w in met if arm == "wells"] == [False] * 3 + [True] * 3
    assert not any(w for arm, w in met if arm == "juggle")
    for repeats in (1, 3):
        run.run_model("m", "main", ["juggle", "wells"], halves, "", repeats=repeats)
    motifs = [[json.loads(line)["motifs"] for line in f.read_text().splitlines()] for f in (whole, halves)]
    assert motifs[0] == motifs[1]
