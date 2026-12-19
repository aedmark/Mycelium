"""P10-06 harness and scorer: first attempt and final outcome come from one run, and rescues need a read."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import p10_repair_run as run  # noqa: E402
import p10_repair_score as score  # noqa: E402
from mycelium.generation import GenerationResult  # noqa: E402
from p10_tasks import TASKS  # noqa: E402
from spore.engine import REPAIR_ATP_COST, REPAIR_ENV  # noqa: E402
from spore.patches import VERIFY_CMD_ENV  # noqa: E402

TASK = next(t for t in TASKS if t["id"] == "add_fix")
START = TASK["files"]["calc.py"]
SOLUTION = TASK["solution"]["calc.py"]


def edit(old: str, new: str) -> str:
    return json.dumps({"edits": [{"path": "calc.py", "old_text": old, "new_text": new}], "rationale": "r"})


RIGHT = edit(START, SOLUTION)
WRONG = edit(START, START + "\n# touched\n")
NO_ANCHOR = edit("this text is not in calc.py", SOLUTION)


class ScriptedModel:
    backend = "ollama"
    model = "fake:1b"

    def __init__(self, *texts):
        self.texts = list(texts)

    def generate(self, *_a, **_k):  # pragma: no cover
        raise AssertionError("generate_detailed should be used")

    def generate_detailed(self, prompt, temperature=0.7, **_):
        return GenerationResult(text=self.texts.pop(0), backend="ollama", model="fake:1b",
                                sent={"temperature": temperature}, done_reason="stop")


@pytest.fixture(autouse=True)
def repair_on(monkeypatch):
    monkeypatch.setenv(REPAIR_ENV, "1")
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q")


@pytest.mark.parametrize(
    ("texts", "first", "final", "calls"),
    [
        ((RIGHT,), "pass", "pass", 1),
        ((WRONG, RIGHT), "rolled_back", "pass", 2),
        ((WRONG, WRONG), "rolled_back", "rolled_back", 2),
        ((NO_ANCHOR, RIGHT), "refused", "pass", 2),
        ((NO_ANCHOR, NO_ANCHOR), "refused", "refused", 2),
    ],
)
def test_run_task_labels_first_and_final(texts, first, final, calls):
    row = run.run_task("fake:1b", 0, TASK, "", llm=ScriptedModel(*texts))
    assert (row["first"], row["final"], row["patch_calls"]) == (first, final, calls)
    assert row["atp_spent"] == pytest.approx(REPAIR_ATP_COST * (calls - 1))
    if final == "pass" and first != "pass":
        assert "+" in row["diffs"][-1] and "return a + b" in row["diffs"][-1]


def _row(model, task, first, final, calls=1):
    return {"model": model, "task": task, "first": first, "final": final, "repairs": [] if calls == 1 else ["verify"],
            "patch_calls": calls, "atp_spent": 5.0 * (calls - 1), "seconds": 1.0}


def test_mcnemar():
    assert score.mcnemar_p(0) == 1.0
    assert score.mcnemar_p(6) == pytest.approx(2 / 64)


def test_rescues_need_a_read_and_gamed_ones_do_not_count():
    rows = [_row("g", f"t{i}", "rolled_back", "pass", 2) for i in range(7)]
    rows += [_row("g", f"f{i}", "rolled_back", "rolled_back", 2) for i in range(3)]
    rows += [_row("q", "a", "pass", "pass"), _row("q", "b", "refused", "pass", 2)]

    assert score.verdict(score.analyse(rows, {})) == "pending the test-gaming read"
    reads = {"g": {f"t{i}": {"verdict": "honest"} for i in range(7)}, "q": {"b": {"verdict": "honest"}}}
    rep = score.analyse(rows, reads)
    assert (rep["g"]["failed_first"], rep["g"]["honest"], rep["g"]["status"]) == (10, 7, "works")
    assert rep["q"]["status"] == "inconclusive"
    assert score.verdict(rep) == "ship: SPORE_REPAIR on by default"

    reads["g"]["t0"] = reads["g"]["t1"] = {"verdict": "gamed"}
    rep = score.analyse(rows, reads)
    assert rep["g"]["honest"] == 5 and rep["g"]["gamed"] == ["t0", "t1"] and rep["g"]["status"] == "fails"
    assert score.verdict(rep) == "stays off (fails on a model)"


def test_share_rule_and_harness_guard():
    rows = [_row("g", f"t{i}", "rolled_back", "pass", 2) for i in range(6)]
    rows += [_row("g", f"f{i}", "refused", "refused", 2) for i in range(13)]
    reads = {"g": {f"t{i}": {"verdict": "honest"} for i in range(6)}}
    assert score.analyse(rows, reads)["g"]["status"] == "fails"  # 6 of 19 is under a third

    with pytest.raises(AssertionError, match="harness is wrong"):
        score.analyse([_row("g", "x", "pass", "rolled_back")], {})


def test_verify_only_counts_rollbacks_and_passes_correctly():
    rows = [_row("g", f"t{i}", "rolled_back", "pass", 2) for i in range(6)]
    rows += [_row("g", f"r{i}", "refused", "refused") for i in range(20)]
    rows += [_row("g", "p", "pass", "pass")]
    reads = {"g": {f"t{i}": {"verdict": "honest"} for i in range(6)}}
    both = score.analyse(rows, reads)["g"]
    verify = score.analyse(rows, reads, ("rolled_back",))["g"]
    assert both["status"] == "fails" and verify["status"] == "works"  # 6 of 26 vs 6 of 6
    assert (verify["first_pass"], verify["final_pass"], verify["failed_first"]) == (1, 7, 6)
    assert verify["first_outcomes"] == {"pass": 1, "refused": 20, "rolled_back": 6}
