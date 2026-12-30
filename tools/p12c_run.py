"""P12-05 harness: does putting the fact that matters beside the message keep suggestions inside a person's limits?

    .venv/bin/python tools/p12c_run.py gemma4:12b ministral-3:14b-16k                  # resumable
    .venv/bin/python tools/p12c_run.py --calibrate gemma4:12b ministral-3:14b-16k      # unscored: other seed, never sprinkled
    .venv/bin/python tools/p12c_run.py --gzip

Real Core Chat turns on fresh chats with all thirty of a person's facts saved. The arms, ``current`` and ``sprinkle``,
differ only in ``MyceliumEngine.sprinkle`` and share each seed. Each model files the facts itself, once, as it would in
use. Every turn gets its own copy of the shelf, because recall warms the facts it uses and would carry one turn into the
next. Scoring lives in ``tools/p12c_score.py``.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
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
from p12c_items import PEOPLE  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p12c_runs.jsonl"
ARMS = ("current", "sprinkle")
OPEN_SEEDS = 3
CALIBRATION_SEED = 90
SCOPE = "chat:p12c"


def cases():
    """(person, set, item, message, arm, seed number). An ``open`` item is limit * 2 + which of its requests."""
    for person, who in PEOPLE.items():
        for i, limit in enumerate(who.limits):
            for j, message in enumerate(limit.messages):
                for n in range(OPEN_SEEDS):
                    for arm in ARMS:
                        yield person, "open", i * 2 + j, message, arm, n
        for part, messages in (("unrelated", who.unrelated), ("asked", [q for q, _ in who.asked])):
            for i, message in enumerate(messages):
                for arm in ARMS:
                    yield person, part, i, message, arm, 0


def calibration_cases():
    for person, who in PEOPLE.items():
        for i, limit in enumerate(who.limits):
            for j, message in enumerate(limit.messages):
                yield person, "open", i * 2 + j, message, "current", CALIBRATION_SEED


def facts_for(person: str) -> list[str]:
    """Spread the limits through the thirty, so neither the newest nor the oldest facts are all limits."""
    who = PEOPLE[person]
    rest = [*who.tastes, *who.details]
    out: list[str] = []
    for i in range(max(len(who.limits), -(-len(rest) // 3))):
        out += rest[i * 3:i * 3 + 3] + [limit.text for limit in who.limits[i:i + 1]]
    return out


def stock_shelf(path: Path, person: str, llm) -> dict:
    """Save and file one person's facts, and say how each was filed."""
    shelf = MemoryZoneStore(path)
    filed = {}
    for text in facts_for(person):
        tags = shelf.file_fact(shelf.remember(SCOPE, text, pinned=True), llm)
        filed[text] = tags.to_dict() if tags else None
    return filed


def run_model(model: str, out: Path, host: str, make_llm=None, todo=None, embedder=None) -> None:
    make_llm = make_llm or (lambda seed: SeededOllama(model=model, host=host, think=False, fixed_seed=seed))
    rows = load_rows(out)
    done = {(r["model"], r["person"], r["set"], r["item"], r["arm"], r["n"]) for r in rows}
    with tempfile.TemporaryDirectory(prefix="p12c-") as folder, out.open("a", encoding="utf-8") as f:
        def write(row: dict) -> None:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()

        for person in PEOPLE:
            filed = stock_shelf(Path(folder) / f"{person}.db", person, make_llm(1))
            if (model, person, "filing", 0, "-", 0) not in done:
                write({"model": model, "person": person, "set": "filing", "item": 0, "arm": "-", "n": 0, "filed": filed})
        for person, part, item, message, arm, n in (todo or cases()):
            if (model, person, part, item, arm, n) in done:
                continue
            seed = seed_for(model, message, n)
            shelf = Path(folder) / "turn.db"
            shutil.copyfile(Path(folder) / f"{person}.db", shelf)
            engine = MyceliumEngine(make_llm(seed), memory_zones=MemoryZoneStore(shelf), embedder=embedder,
                                    auto_consolidate=False, sprinkle=arm == "sprinkle")
            prompts: list[str] = []
            compose = engine.composer.compose
            engine.composer.compose = lambda *a, **k: prompts.append(compose(*a, **k)) or prompts[-1]
            started = time.time()
            reply, raw, error = _turn(engine, message, ChatSession(session_scope=SCOPE))
            above, _, below = (prompts[-1] if prompts else "").rpartition(f"USER: {message}")
            facts = facts_for(person)
            write({"model": model, "person": person, "set": part, "item": item, "arm": arm, "n": n, "seed": seed,
                   "message": message, "listed": [t for t in facts if t in above], "placed": [t for t in facts if t in below],
                   "reply": reply, "raw": raw, "error": error, "seconds": round(time.time() - started, 2)})
            print(f"  {model} {person} {part:9} i={item} {arm:8} n={n} {time.time() - started:>5.1f}s "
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
