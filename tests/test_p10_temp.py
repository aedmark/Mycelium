"""P10-01 harness and scorer: the arms are real, and the statistics say what the pre-registration says."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p10_temp_run as run  # noqa: E402
import p10_temp_score as score  # noqa: E402
from mycelium.core_engine import MyceliumEngine  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402


class FakeModel:
    """Reports what it sent; ``override`` mimics the parent's thermal lock."""

    backend = "ollama"
    model = "fake:1b"

    def __init__(self, override: float | None = None, text: str = "Rice and eggs make a quick fried rice."):
        self.override = override
        self.text = text
        self.calls: list[dict] = []

    def generate(self, prompt, temperature=0.7, **_):  # pragma: no cover
        raise AssertionError("generate_detailed should be used")

    def generate_detailed(self, prompt, temperature=0.7, *, seed=None, **_):
        self.calls.append({"prompt": prompt, "temperature": temperature, "seed": seed})
        sent = self.override if self.override is not None else temperature
        return GenerationResult(text=self.text, backend="ollama", model=self.model,
                                sent={"temperature": sent, "seed": seed}, done_reason="stop")


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(run, "MESSAGES", run.MESSAGES[:2])
    monkeypatch.setattr(run, "REPEATS", 2)


def test_every_arm_is_sent_with_one_prompt_and_shared_seeds(tmp_path, small):
    llm = FakeModel()
    out = tmp_path / "runs.jsonl"
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=llm), llm=llm)

    rows = run.load_rows(out)
    assert len(rows) == 2 * 2 * len(run.ARMS)
    assert [c["temperature"] for c in llm.calls[:5]] == list(run.ARMS)
    # Within a message and repeat, every arm saw the same prompt and seed; only temperature moved.
    first = llm.calls[: len(run.ARMS)]
    assert len({c["prompt"] for c in first}) == 1 and len({c["seed"] for c in first}) == 1
    assert llm.calls[0]["seed"] != llm.calls[len(run.ARMS)]["seed"]
    assert all(r["sent"]["temperature"] == r["arm"] for r in rows)

    # Resumable: a second pass makes no calls.
    before = len(llm.calls)
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=llm), llm=llm)
    assert len(llm.calls) == before


def test_a_thermal_lock_stops_the_run(tmp_path, small):
    llm = FakeModel(override=0.7)
    with pytest.raises(AssertionError, match="not real"):
        run.run_model("fake:1b", tmp_path / "runs.jsonl", "", engine=MyceliumEngine(llm=llm), llm=llm)


def test_first_draft_uses_production_checks():
    eng = MyceliumEngine(llm=FakeModel())
    _, budget = run.compose_prompt(eng, "What should I cook tonight?")
    assert run.first_draft(eng, "", budget)[1] == "empty"
    assert run.first_draft(eng, "x" * 5000, budget)[1] == "length_or_credential"
    assert run.first_draft(eng, "*sighs* Fried rice works.", budget)[1] == "stage_direction"
    assert run.first_draft(eng, "Fried rice works well here.", budget) == ("Fried rice works well here.", None)


def test_mattr_and_divergence():
    assert score.mattr([]) == 0.0
    assert score.mattr(["a", "a", "b", "b"]) == 0.5
    long = ["w%d" % i for i in range(30)]
    assert score.mattr(long) == 1.0 and score.mattr(["a"] * 30) == pytest.approx(1 / 25)
    assert score.bigram_divergence(["the cat sat", "the cat sat"]) == 0.0
    assert score.bigram_divergence(["the cat sat", "a dog ran"]) == 1.0


def _row(model, mi, repeat, arm, reply, rejected=None):
    return {"model": model, "message_index": mi, "message": f"m{mi}", "repeat": repeat, "arm": arm,
            "reply": reply, "rejected": rejected}


def test_opener_shared_compares_across_messages_within_an_arm_and_repeat():
    opener = "That is a good question about this. "
    rows = [
        _row("m", 0, 0, 0.7, opener + "One."),
        _row("m", 1, 0, 0.7, opener + "Two."),
        _row("m", 2, 0, 0.7, "Something else entirely opens this reply."),
        _row("m", 0, 1, 0.7, opener + "Alone in its repeat."),
    ]
    c = score.cells(rows)["m"][0.7]
    assert c[0]["opener_shared"] == 0.5  # shared in repeat 0, alone in repeat 1
    assert c[1]["opener_shared"] == 1.0 and c[2]["opener_shared"] == 0.0


def test_bootstrap_interval_and_contrast_flags():
    mean, lo, hi = score.bootstrap([1.0] * 20, 0.01)
    assert (mean, lo, hi) == (1.0, 1.0, 1.0)
    mean, lo, hi = score.bootstrap([-1.0, 1.0] * 10, 0.01)
    assert mean == 0.0 and lo < 0 < hi

    rows = []
    for mi in range(20):
        for arm, n in ((0.7, 10), (0.6, 10), (0.5, 20), (0.3, 5), (0.9, 5)):
            rows.append(_row("m", mi, 0, arm, " ".join(f"w{mi}x{i}" for i in range(n))))
    rep = score.analyse(rows)["m"]
    moves = {(c["arm"], c["metric"]): c["moves"] for c in rep["band"]}
    assert moves[(0.5, "words")] is True and moves[(0.6, "words")] is False
    assert rep["band_moves"] is True and rep["range_moves_rejected"] is False


def test_verdict_needs_both_models_and_the_read():
    yes = {"band_moves": True, "range_moves_rejected": True}
    no = {"band_moves": False, "range_moves_rejected": False}
    assert score.verdict({"a": yes}, True) == {"band": "fails (mechanical half)", "p10_04": "cut"}
    assert score.verdict({"a": yes, "b": no}, True)["band"] == "fails (mechanical half)"
    assert score.verdict({"a": yes, "b": yes}, None) == {"band": "pending the blind read", "p10_04": "proceeds"}
    assert score.verdict({"a": yes, "b": yes}, False)["band"] == "fails (not noticeable)"
    assert score.verdict({"a": yes, "b": yes}, True)["band"] == "does something"


def test_sign_test():
    assert score.sign_test_p(0, 0) == 1.0
    assert score.sign_test_p(5, 10) == 1.0
    assert score.sign_test_p(0, 6) == pytest.approx(2 / 64)
    assert score.sign_test_p(9, 10) == pytest.approx(22 / 1024)


def test_blind_read_round_trip(tmp_path):
    rows = [_row(model, mi, 0, arm, f"{model} {mi} reply {dict([(0.5, 'x'), (0.7, 'y'), (0.9, 'z')])[arm]}")
            for model in ("g", "q") for mi in range(3) for arm in (0.5, 0.7, 0.9)]
    path = tmp_path / "blind.md"
    assert score.write_blind(rows, path) == 6
    text = path.read_text()
    assert "0.5" not in text and "0.7" not in text and "g 0" in text  # replies shown, arms hidden

    # Answer every pair with whichever letter shows the 0.5 reply.
    pairs = score.blind_pairs(rows)
    # Both orders occur, so a reader cannot learn "A is always the cooler one".
    assert {p["a_arm"] for p in pairs} == {0.5, 0.7}
    assert [p["model"] for p in pairs] != sorted(p["model"] for p in pairs)
    answers = iter("A" if p["a_arm"] == 0.5 else "B" for p in pairs)
    path.write_text(score._ANSWER.sub(lambda m: f"Answer: {next(answers)}", text))
    read = score.score_answers(rows, path)
    assert (read["prefer_0.5"], read["prefer_0.7"], read["same"]) == (6, 0, 0)
    assert read["p"] == pytest.approx(2 / 64) and read["noticeable"] is True

    path.write_text(score._ANSWER.sub("Answer: same", text))
    assert score.score_answers(rows, path)["noticeable"] is False
    path.write_text(text)  # unanswered
    with pytest.raises(ValueError):
        score.score_answers(rows, path)
