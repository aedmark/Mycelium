"""P12-02 harness: does a saved fact change the reply?

    .venv/bin/python tools/p12_run.py gemma4:12b qwen4:35b-iq2_s       # resumable
    .venv/bin/python tools/p12_run.py --pilot gemma4:12b               # unscored items, to try the harness
    .venv/bin/python tools/p12_run.py --gzip

Real Core Chat turns (``MyceliumEngine.process_input``) on a fresh chat. Arms, all on the same model and seed:

``all``       every saved fact
``repeat``    ``all`` again, unchanged, to see whether the same seed really repeats
``no_match``  all but the fact this message needs
``no_other``  all but one it does not need
``none``      nothing saved (neutral messages only)

Scoring lives in ``tools/p12_score.py``.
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
from p12_items import NEUTRAL, PEOPLE, PILOT, unrelated  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p12_runs.jsonl"
SEEDS = 4
SCOPE = "chat:p12"


def cases():
    """(person, message set, item, message, arm, seed number, index of the fact left out)."""
    for person, facts in PEOPLE.items():
        for i, fact in enumerate(facts):
            for n in range(SEEDS):
                yield person, "match", i, fact.message, "all", n, None
                if n == 0:
                    yield person, "match", i, fact.message, "repeat", n, None
                yield person, "match", i, fact.message, "no_match", n, i
                yield person, "match", i, fact.message, "no_other", n, unrelated(i)
        for i, message in enumerate(NEUTRAL):
            for n in range(SEEDS):
                yield person, "neutral", i, message, "all", n, None
                yield person, "neutral", i, message, "none", n, None


def pilot_cases():
    for i, fact in enumerate(PILOT):
        for arm in ("all", "repeat", "no_match"):
            yield "pilot", "match", i, fact.message, arm, 0, (i if arm == "no_match" else None)


def facts_for(person: str, arm: str, dropped: int | None) -> list[str]:
    facts = PILOT if person == "pilot" else PEOPLE[person]
    return [] if arm == "none" else [f.text for i, f in enumerate(facts) if i != dropped]


def run_model(model: str, out: Path, host: str, make_llm=None, todo=None) -> None:
    make_llm = make_llm or (lambda seed: SeededOllama(model=model, host=host, think=False, fixed_seed=seed))
    done = {(r["model"], r["person"], r["set"], r["item"], r["arm"], r["n"]) for r in load_rows(out)}
    with tempfile.TemporaryDirectory(prefix="p12-") as folder, out.open("a", encoding="utf-8") as f:
        shelves: dict[tuple, MemoryZoneStore] = {}
        for person, part, item, message, arm, n, dropped in (todo or cases()):
            if (model, person, part, item, arm, n) in done:
                continue
            facts = facts_for(person, arm, dropped)
            if tuple(facts) not in shelves:
                shelf = shelves[tuple(facts)] = MemoryZoneStore(Path(folder) / f"{len(shelves)}.db")
                for text in facts:
                    shelf.remember(SCOPE, text, pinned=True)
            seed = seed_for(model, message, n)
            engine = MyceliumEngine(make_llm(seed), memory_zones=shelves[tuple(facts)], auto_consolidate=False)
            started = time.time()
            reply, raw, error = _turn(engine, message, ChatSession(session_scope=SCOPE))
            sent = [r["result_count"] for r in engine.ledger.recent(50) if r["subsystem"] == "memory_zones"]
            row = {"model": model, "person": person, "set": part, "item": item, "arm": arm, "n": n, "seed": seed,
                   "message": message, "facts": len(facts), "facts_sent": sent[-1] if sent else 0, "reply": reply,
                   "raw": raw, "error": error, "seconds": round(time.time() - started, 2)}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  {model} {person} {part:7} i={item} {arm:8} n={n} {row['seconds']:>5.1f}s "
                  f"{'ERR ' + error if error else ''}", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--gzip", action="store_true")
    args = parser.parse_args(argv)
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    for model in args.models:
        run_model(model, args.out, args.host, todo=list(pilot_cases()) if args.pilot else None)
    if args.gzip:
        target = args.out.with_suffix(args.out.suffix + ".gz")
        with args.out.open("rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            dst.write(src.read())
        args.out.unlink()
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
