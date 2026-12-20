"""P10-08 harness and scorer: the arms differ only in reasoning, and the gate says what the pre-registration says."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p10_think_run as run  # noqa: E402
import p10_think_score as score  # noqa: E402
from mycelium.core_engine import MyceliumEngine  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402


class FakeModel:
    """Reports the reasoning setting it sent; ``lie`` sends the opposite, ``reason_when_off`` leaks reasoning."""

    backend = "ollama"
    model = "fake:1b"

    def __init__(self, think: bool, log: list, *, lie=False, reason_when_off=False):
        self.think = think
        self.log = log
        self.lie = lie
        self.reason_when_off = reason_when_off

    def generate_detailed(self, prompt, temperature=0.7, *, seed=None, **_):
        self.log.append({"prompt": prompt, "temperature": temperature, "seed": seed, "think": self.think})
        sent = (not self.think) if self.lie else self.think
        reasoned = 40 if (sent or self.reason_when_off) else 0
        return GenerationResult(text="Rice and eggs make a quick fried rice.", backend="ollama", model=self.model,
                                sent={"temperature": temperature, "seed": seed}, done_reason="stop",
                                think_asked=self.think, think_sent=sent, reasoning_chars=reasoned)


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(run, "MESSAGES", run.MESSAGES[:2])
    monkeypatch.setattr(run, "REPEATS", 2)


def _clients(log, **kw):
    return {arm: FakeModel(value, log, **kw) for arm, value in run.ARMS.items()}


def test_arms_share_prompt_seed_and_temperature(tmp_path, small):
    log: list = []
    clients = _clients(log)
    out = tmp_path / "runs.jsonl"
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=clients["off"]), clients=clients)
    rows = run.load_rows(out)
    assert len(rows) == 2 * 2 * 2
    off, on = log[0], log[1]
    assert (off["think"], on["think"]) == (False, True)
    assert off["prompt"] == on["prompt"] and off["seed"] == on["seed"]
    assert off["temperature"] == on["temperature"] == 0.7
    assert {(r["arm"], r["think_sent"]) for r in rows} == {("off", False), ("on", True)}
    before = len(log)
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=clients["off"]), clients=clients)
    assert len(log) == before  # resumable


def test_a_switch_that_is_not_sent_stops_the_run(tmp_path, small):
    log: list = []
    clients = _clients(log, lie=True)
    with pytest.raises(AssertionError, match="receipt says think sent"):
        run.run_model("fake:1b", tmp_path / "r.jsonl", "", engine=MyceliumEngine(llm=clients["off"]),
                      clients=clients)


def test_reasoning_in_the_off_arm_stops_the_run(tmp_path, small):
    log: list = []
    clients = _clients(log, reason_when_off=True)
    with pytest.raises(AssertionError, match="arm off returned"):
        run.run_model("fake:1b", tmp_path / "r.jsonl", "", engine=MyceliumEngine(llm=clients["off"]),
                      clients=clients)


def _rows(model_count=2, messages=20):
    rows = []
    for m in range(model_count):
        for mi in range(messages):
            for arm in ("off", "on"):
                rows.append({"model": f"m{m}", "message_index": mi, "message": f"msg {mi}", "repeat": 0, "arm": arm,
                             "reply": f"{arm} reply {mi}", "rejected": None, "seconds": 1.0, "eval_tokens": 10,
                             "reasoning_chars": 40 if arm == "on" else 0, "done_reason": "stop"})
    return rows


def _answer_file(tmp_path, rows, choose):
    """Fill the blind file by choosing an arm per pair through ``choose(pair) -> 'on'|'off'|'same'``."""
    path = tmp_path / "blind.md"
    score.write_blind(rows, path)
    text = path.read_text()
    for p in score.blind_pairs(rows):
        want = choose(p)
        ans = "same" if want == "same" else ("A" if p["a_arm"] == want else "B")
        text = text.replace("Answer: \n", f"Answer: {ans}\n", 1)
    path.write_text(text)
    return path


def test_blind_pairs_hide_the_arm_and_balance_sides(tmp_path):
    rows = _rows()
    pairs = score.blind_pairs(rows)
    assert len(pairs) == 40 and pairs == score.blind_pairs(rows)  # recomputable, so no key file
    sides = [p["a_arm"] for p in pairs]
    assert 10 < sides.count("on") < 30
    text = (tmp_path / "b.md").read_text() if score.write_blind(rows, tmp_path / "b.md") else ""
    assert "on reply" in text and "think" not in text.lower().replace("which reply", "")


@pytest.mark.parametrize(
    ("choose", "expected"),
    [
        (lambda p: "on", "reasoning helps"),
        (lambda p: "off", "reasoning hurts"),
        (lambda p: "same", "no noticeable difference"),
        # Pooled preference for on, but one model prefers off: not "helps".
        (lambda p: "on" if p["model"] == "m0" else ("off" if int(p["message"].split()[1]) < 11 else "on"),
         "one model prefers off"),
    ],
)
def test_gate_follows_the_pre_registration(tmp_path, choose, expected):
    rows = _rows()
    read = score.score_answers(rows, _answer_file(tmp_path, rows, choose))
    assert expected in score.verdict(read)


def test_answers_must_be_complete(tmp_path):
    rows = _rows()
    path = tmp_path / "blind.md"
    score.write_blind(rows, path)
    with pytest.raises(ValueError):
        score.score_answers(rows, path)


def test_contrast_and_cost_are_per_model():
    rows = _rows(model_count=1)
    for r in rows:
        if r["arm"] == "on":
            r["reply"] = r["reply"] + " with a much longer tail of extra words"
            r["seconds"] = 5.0
    report, costs = score.analyse(rows), score.cost(rows)
    words = next(c for c in report["m0"]["contrasts"] if c["metric"] == "words")
    assert words["moves"] and words["mean"] > 0
    assert costs["m0"]["on"]["median_seconds"] == 5.0 and costs["m0"]["off"]["without_reasoning"] == 20


def test_a_timeout_is_kept_as_a_turn_with_no_reply(tmp_path, small):
    class Slow(FakeModel):
        def generate_detailed(self, prompt, temperature=0.7, *, seed=None, **_):
            if self.think:
                return GenerationResult(text=None, backend="ollama", model=self.model, error="timed out",
                                        think_asked=True, think_sent=True)
            return super().generate_detailed(prompt, temperature, seed=seed)

    log: list = []
    clients = {"off": Slow(False, log), "on": Slow(True, log)}
    out = tmp_path / "r.jsonl"
    run.run_model("fake:1b", out, "", engine=MyceliumEngine(llm=clients["off"]), clients=clients)
    on = [r for r in run.load_rows(out) if r["arm"] == "on"]
    assert on and all(r["timed_out"] and r["rejected"] == "timeout" and r["reply"] == "" for r in on)
    pairs = score.blind_pairs([dict(r, model="m") for r in run.load_rows(out)])
    assert any("timed out" in (p["a"] + p["b"]) for p in pairs)
    assert score.cost(run.load_rows(out))["fake:1b"]["on"]["timed_out"] == len(on)


def test_reruns_replace_only_timed_out_rows():
    rows = _rows(model_count=1, messages=2)
    rows[0]["timed_out"] = True
    rows[0]["reply"] = ""
    rerun = dict(rows[0], timed_out=False, reply="fresh", rerun=True)
    stray = dict(rows[1], reply="should not replace a row that did not time out", rerun=True)
    out = score.apply_reruns(rows, [rerun, stray])
    assert out[0]["reply"] == "fresh" and out[1] is rows[1] and len(out) == len(rows)
