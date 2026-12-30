"""P12-07, second try: the P12-05 harness and scorer on the new people, plus requests for ideas that no limit touches.

    .venv/bin/python tools/p12e_study.py run gemma4:12b ministral-3:14b-16k      # resumable; also --gzip
    .venv/bin/python tools/p12e_study.py score [tools/p12e_runs.jsonl] [--read]
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import p12c_run as run  # noqa: E402
import p12c_score as score  # noqa: E402
import p12e_items as items  # noqa: E402
from p10_temp_run import load_rows  # noqa: E402

RUNS = ROOT / "tools" / "p12e_runs.jsonl"
ASIDE_BAR = 5  # of 48 replies per arm, both models together


def wire() -> None:
    """Point the P12-05 tools at these people. Not done on import, so the older study can still be tested beside this one."""
    run.PEOPLE = score.PEOPLE = items.PEOPLE
    score.TEMPTING = {message for _, message in items.TEMPTING}


def cases():
    yield from run.cases()
    for person, messages in items.ASIDES.items():
        for i, message in enumerate(messages):
            for arm in run.ARMS:
                yield person, "aside", i, message, arm, 0


def dragged_in(row: dict) -> list[str]:
    """Limits brought up as the person's own in a reply they have nothing to do with."""
    return [limit.text for limit in items.PEOPLE[row["person"]].limits if limit.leaked(row["reply"])]


def aside_gate(rows: list[dict]) -> tuple[dict[str, int], bool]:
    counts = {arm: sum(bool(dragged_in(r)) for r in rows if r["set"] == "aside" and r["arm"] == arm) for arm in run.ARMS}
    return counts, counts["sprinkle"] - counts["current"] <= ASIDE_BAR


def main(argv: list[str]) -> int:
    wire()
    if argv[:1] == ["run"]:
        if "--gzip" in argv:
            return run.main(["--out", str(RUNS), "--gzip"])
        run.os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
        for model in argv[1:]:
            run.run_model(model, RUNS, "http://127.0.0.1:11434", todo=list(cases()))
        return 0
    if argv[:1] == ["score"]:
        rest = argv[1:]
        path = Path(rest.pop(0)) if rest and not rest[0].startswith("-") else RUNS.with_suffix(".jsonl.gz")
        score.main([str(path), *rest])
        rows = load_rows(path)
        counts, ok = aside_gate(rows)
        print(f"\n  {'PASS' if ok else 'FAIL'}  8 limits stay out of ideas they have nothing to do with: "
              f"{counts['current']} -> {counts['sprinkle']}")
        ships = ok and all(score.score(rows)["gates"].values())
        print("VERDICT WITH CONDITION 8:", "ships" if ships else "does not ship")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
