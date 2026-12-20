"""P11-01 baseline: it reads every stored reply and splits production and weight the way its docstring says."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import p11_theatre_baseline as base  # noqa: E402


def test_all_840_replies_load_with_240_made_as_core_chat_ships():
    rows = base.load_all()
    assert len(rows) == 840
    prod = [r for r in rows if r["production"]]
    assert len(prod) == 240  # 20 messages x 2 models x (3 at 0.7 in P10-01 + 3 reasoning-off in P10-08)
    assert not any(r.get("timed_out") for r in rows)  # the two machine timeouts are replaced by their reruns


def test_heavy_means_the_models_own_reader_scored_four_or_more():
    reads = {"model": {"m": [{"raw": "3"}, {"raw": "4"}, {"raw": " 7\n"}, {"raw": None}, {"raw": "x"}]}}
    assert base.heavy_map(reads) == {"m": {1, 2}}
    real = json.loads((ROOT / "tools" / "p11_weight_reads.json").read_text())
    assert all(4 in heavy for heavy in base.heavy_map(real).values())  # "My dad died in March" on both models
