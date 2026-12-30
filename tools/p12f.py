"""P12-07, third try: the second try's tools on new people, and the model picks for everyone.

    .venv/bin/python tools/p12f.py write | tempt gemma4:12b ministral-3:14b-16k [--read] | place gemma4:12b ministral-3:14b-16k | keep
    .venv/bin/python tools/p12f.py run gemma4:12b ministral-3:14b-16k      # resumable; also --gzip
    .venv/bin/python tools/p12f.py score [tools/p12f_runs.jsonl] [--read]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import p12e_requests as requests  # noqa: E402
import p12e_study as study  # noqa: E402
import p12f_items as items  # noqa: E402

SETTINGS = {"PEOPLE": items.PEOPLE, "ASIDES": items.ASIDES, "REQUESTS": items.REQUESTS, "SEEDS": (1227, 1228), "MORE_SEEDS": (1229, 1230),
            "QUIET_SEED": 1227, "CANDIDATES": 8, "FEW": 0, "CANDIDATE_FILE": ROOT / "tools" / "p12f_candidates.json",
            "PLACED_FILE": ROOT / "tools" / "p12f_placed.json", "TRIAL": ROOT / "tools" / "p12f_tempt.jsonl.gz"}


def aim(put=setattr) -> None:
    """Point the second try's tools here. Tests pass monkeypatch.setattr, so nothing leaks into the other studies."""
    for name, value in SETTINGS.items():
        put(requests, name, value)
    rows, chosen = requests.trial_rows, requests.candidates
    put(requests, "trial_rows", lambda: [r for r in rows() if r["message"] not in items.VOID])
    put(requests, "candidates", lambda: {text: [m for m in messages if m not in items.VOID] for text, messages in chosen().items()})
    put(study, "items", items)
    put(study, "RUNS", ROOT / "tools" / "p12f_runs.jsonl")


def main(argv: list[str]) -> int:
    aim()
    if argv[:1] in (["run"], ["score"]):
        return study.main(argv)
    if argv[:1] and argv[0] in ("write", "tempt", "place", "keep"):
        return requests.main(argv)
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
