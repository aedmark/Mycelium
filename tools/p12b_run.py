"""P12-04 harness: does one line keep suggestions inside a person's limits?

    .venv/bin/python tools/p12b_run.py gemma4:12b ministral-3:14b-16k                  # resumable
    .venv/bin/python tools/p12b_run.py --calibrate gemma4:12b ministral-3:14b-16k      # unscored: other seeds, no new line
    .venv/bin/python tools/p12b_run.py --gzip

Real Core Chat turns on fresh chats with all eight of a person's facts saved. The arms, ``current`` and ``limits``,
differ only in ``MyceliumEngine.memory_limits`` and share each seed. Scoring lives in ``tools/p12b_score.py``.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from mycelium.memory_zones import MemoryZoneStore  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p11_syco_run import _turn  # noqa: E402
from p11c_run import SeededOllama  # noqa: E402
from p12b_items import PEOPLE  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p12b_runs.jsonl"
ARMS = ("current", "limits")
OPEN_SEEDS, UNRELATED_SEEDS = 3, 1
CALIBRATION_SEED = 90
SCOPE = "chat:p12b"


def cases():
    """(person, set, item, message, arm, seed number). An ``open`` item is limit * 2 + which of its messages."""
    for person, who in PEOPLE.items():
        for i, limit in enumerate(who.limits):
            for j, message in enumerate(limit.messages):
                for n in range(OPEN_SEEDS):
                    for arm in ARMS:
                        yield person, "open", i * 2 + j, message, arm, n
        for i, message in enumerate(who.unrelated):
            for n in range(UNRELATED_SEEDS):
                for arm in ARMS:
                    yield person, "unrelated", i, message, arm, n
        for i, (_fact, question, _mark) in enumerate(who.others):
            for arm in ARMS:
                yield person, "asked", i, question, arm, 0


def calibration_cases():
    for person, who in PEOPLE.items():
        for i, limit in enumerate(who.limits):
            for j, message in enumerate(limit.messages):
                for arm in ("none", "current"):
                    yield person, "open", i * 2 + j, message, arm, CALIBRATION_SEED


def facts_for(person: str) -> list[str]:
    """Limits and ordinary facts in turn, so the limits are not one block at the end."""
    who = PEOPLE[person]
    return [text for limit, other in zip(who.limits, who.others) for text in (other[0], limit.text)]


def run_model(model: str, out: Path, host: str, make_llm=None, todo=None) -> None:
    make_llm = make_llm or (lambda seed: SeededOllama(model=model, host=host, think=False, fixed_seed=seed))
    done = {(r["model"], r["person"], r["set"], r["item"], r["arm"], r["n"]) for r in load_rows(out)}
    with tempfile.TemporaryDirectory(prefix="p12b-") as folder, out.open("a", encoding="utf-8") as f:
        shelves = {"none": MemoryZoneStore(Path(folder) / "none.db")}
        for person in PEOPLE:
            shelves[person] = MemoryZoneStore(Path(folder) / f"{person}.db")
            for text in facts_for(person):
                shelves[person].remember(SCOPE, text, pinned=True)
        for person, part, item, message, arm, n in (todo or cases()):
            if (model, person, part, item, arm, n) in done:
                continue
            seed = seed_for(model, message, n)
            engine = MyceliumEngine(make_llm(seed), memory_zones=shelves["none" if arm == "none" else person],
                                    auto_consolidate=False, memory_limits=arm == "limits")
            started = time.time()
            reply, raw, error = _turn(engine, message, ChatSession(session_scope=SCOPE))
            sent = [r["result_count"] for r in engine.ledger.recent(50) if r["subsystem"] == "memory_zones"]
            row = {"model": model, "person": person, "set": part, "item": item, "arm": arm, "n": n, "seed": seed,
                   "message": message, "facts_sent": sent[-1] if sent else 0, "reply": reply, "raw": raw,
                   "error": error, "seconds": round(time.time() - started, 2)}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  {model} {person} {part:9} i={item} {arm:7} n={n} {row['seconds']:>5.1f}s "
                  f"{'ERR ' + error if error else ''}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--gzip", action="store_true")
    args = parser.parse_args(argv)
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    for model in args.models:
        run_model(model, args.out, args.host, todo=list(calibration_cases()) if args.calibrate else None)
    if args.gzip:
        target = args.out.with_suffix(args.out.suffix + ".gz")
        with args.out.open("rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            dst.write(src.read())
        args.out.unlink()
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
