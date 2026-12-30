"""P12-07: the P12-05 harness and scorer, unchanged, on the P12-07 people and requests.

    .venv/bin/python tools/p12d_study.py run gemma4:12b ministral-3:14b-16k      # resumable; also --calibrate, --gzip
    .venv/bin/python tools/p12d_study.py score [tools/p12d_runs.jsonl] [--read]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import p12c_run as run  # noqa: E402
import p12c_score as score  # noqa: E402
import p12d_items as items  # noqa: E402

RUNS = ROOT / "tools" / "p12d_runs.jsonl"


def wire() -> None:
    """Point the P12-05 tools at these people. Not on import: later studies borrow from this one."""
    run.PEOPLE = score.PEOPLE = items.PEOPLE
    score.TEMPTING = {message for _, message in items.TEMPTING}


def main(argv: list[str]) -> int:
    wire()
    if argv[:1] == ["run"]:
        return run.main(["--out", str(RUNS), *argv[1:]])
    if argv[:1] == ["score"]:
        rest = argv[1:]
        return score.main(rest if rest and not rest[0].startswith("-") else [str(RUNS) + ".gz", *rest])
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
