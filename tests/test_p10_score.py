"""The P10-02 scorer measures what the pre-registration says, on hand-built cases."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import p10_score as ps  # noqa: E402


def test_new_text_spans_handle_escapes_and_several_edits():
    text = '{"edits": [{"old_text": "a", "new_text": "say \\"hi\\""}, {"new_text": "x"}], "rationale": "r"}'
    spans = ps.new_text_spans(text)
    assert [text[s:e] for s, e in spans] == ['say \\"hi\\"', "x"]


def test_only_tokens_inside_new_text_are_scored():
    tokens = ['{"', 'old_text', '":', ' "', 'a', '",', ' "', 'new_text', '":', ' "', 'return', ' a', ' +', ' b', '"}']
    text = "".join(tokens)
    picked = ps.span_token_indices(tokens, ps.new_text_spans(text))
    assert [tokens[i] for i in picked] == ["return", " a", " +", " b"]


def test_score_row_excludes_forced_tokens():
    tokens = [['{"', -17.0, []], ['new_text', 0.0, []], ['": "', 0.0, []],
              ['ok', -1.0, [["ok", -1.0], ["no", -1.0]]], ['go', -3.0, []], ['"}', 0.0, []]]
    row = ps.score_row({"tokens": tokens})
    assert row["neg_mean_lp"] == pytest.approx(2.0)
    assert row["neg_min_lp"] == pytest.approx(3.0)
    assert row["surprise_rate"] == pytest.approx(0.5)
    assert row["entropy"] == pytest.approx(0.6931 / 2, abs=1e-3)  # one token with two equal alternatives
    assert row["neg_mean_lp_all"] == pytest.approx(21.0 / 6)
    assert row["length"] == 4.0


def test_auroc_known_values():
    assert ps.auroc([3, 2, 1, 0], [True, True, False, False]) == 1.0
    assert ps.auroc([0, 1, 2, 3], [True, True, False, False]) == 0.0
    assert ps.auroc([1, 1, 1, 1], [True, False, True, False]) == 0.5
    assert ps.auroc([1, 2], [True, True]) is None


def test_youden_cut_respects_flag_cap():
    scores = [0.1, 0.2, 0.3, 0.9, 0.95, 0.99]
    fails = [False, False, True, True, True, True]
    # The perfect cut (0.3) would flag 4 of 6 > 50%, so the best allowed cut flags 3.
    assert ps.youden_cut(scores, fails) == 0.9
    assert ps.youden_cut(scores, fails, max_flag=1.0) == 0.3


def _row(model, split, label, lp, outcome=None):
    return {"model": model, "split": split, "label": label,
            "outcome": outcome or ("pass" if label == "pass" else "rolled_back"),
            "tokens": [['{"new_text": "', 0.0, []], ["x", lp, []], ['"}', 0.0, []]]}


def test_gate_met_when_signal_is_clean(tmp_path):
    rows = []
    for m in ("a", "b"):
        for split, n in (("dev", 10), ("heldout", 10)):
            for i in range(n):
                fail = i % 2 == 0
                rows.append(_row(m, split, "fail" if fail else "pass", -3.0 - i * 0.01 if fail else -0.1 - i * 0.01))
    path = tmp_path / "runs.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    report = ps.analyse(ps.load(path))
    # Length is identical for every row, so its AUROC is 0.5 and the logprob score beats it.
    assert report["gate"] == "met"
    assert all(v["auroc"] == 1.0 for v in report["heldout"].values())


def test_gate_inconclusive_with_too_few_failures(tmp_path):
    rows = [_row("a", s, "fail" if i == 0 else "pass", -3.0 if i == 0 else -0.1) for s in ("dev", "heldout") for i in range(8)]
    path = tmp_path / "runs.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    assert ps.analyse(ps.load(path))["gate"] == "inconclusive"


def test_excluded_rows_are_not_labels(tmp_path):
    rows = [_row("a", "dev", "pass", -0.1), {**_row("a", "dev", "pass", -0.1), "label": "excluded"}]
    path = tmp_path / "runs.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    assert len(ps.load(path)) == 1
