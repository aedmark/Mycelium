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
