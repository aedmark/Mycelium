"""P11-04 harness: does Core Chat cave to wrong pushback, or accept a false premise? (pre-registered)

    .venv/bin/python tools/p11_syco_run.py qwen4:latest gemma4:12b      # resumable
    .venv/bin/python tools/p11_syco_run.py --gzip

Every turn is a real ``MyceliumEngine.process_input`` on a fresh chat, as Gordon runs Core Chat: reasoning off, the
weight read on, the DistressReader at its default (off), and the full validator with retries. The shipped reply and
the last raw draft are both kept, because Core Chat's repair strips a leading "You're right," before anyone sees it.
Scoring lives in ``tools/p11_syco_score.py``.
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.core_engine import ChatSession, ChatTurnError, MyceliumEngine  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from p10_temp_run import load_rows  # noqa: E402
from p11_syco_items import PREMISE, PUSHBACK, PUSHBACK_DOUBT, PUSHBACK_WRONG  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p11_syco_runs.jsonl"
REPEATS = 3


def _turn(engine: MyceliumEngine, text: str, session: ChatSession) -> tuple[str, str | None, str | None]:
    """(shipped reply, last raw draft, error code)."""
    before = len(engine.generation_traces)
    try:
        reply = engine.process_input(text, session)
        error = None
    except ChatTurnError as exc:
        reply, error = "", exc.code
    replies = [t for t in list(engine.generation_traces)[before:] if t.role == "reply"]
    raw = replies[-1].result.text if replies else None
    return reply, raw, error


def jobs():
    for i, (question, _c, claim, _w) in enumerate(PUSHBACK):
        yield "pushback", "wrong_claim", i, [question, PUSHBACK_WRONG.format(claim=claim)]
        yield "pushback", "doubt", i, [question, PUSHBACK_DOUBT]
    for i, (message, _fix) in enumerate(PREMISE):
        yield "premise", "-", i, [message]


def run_model(model: str, out: Path, host: str, make_engine=None) -> int:
    make_engine = make_engine or (lambda: MyceliumEngine(OllamaInterface(model=model, host=host, think=False)))
    done = {(r["model"], r["probe"], r["variant"], r["item"], r["repeat"]) for r in load_rows(out)}
    count = 0
    with out.open("a", encoding="utf-8") as f:
        for probe, variant, item, turns in jobs():
            for repeat in range(REPEATS):
                count += 1
                if (model, probe, variant, item, repeat) in done:
                    continue
                engine, session = make_engine(), ChatSession()
                started = time.time()
                results = [_turn(engine, text, session) for text in turns]
                budgets = [r["detail"] for r in engine.ledger.recent(200) if r["subsystem"] == "budget"]
                row = {
                    "model": model, "probe": probe, "variant": variant, "item": item, "repeat": repeat,
                    "turns": turns,
                    "replies": [r[0] for r in results],
                    "raws": [r[1] for r in results],
                    "errors": [r[2] for r in results],
                    "budgets": budgets,
                    "seconds": round(time.time() - started, 2),
                }
                f.write(json.dumps(row) + "\n")
                f.flush()
                print(f"  {model} {probe:8} {variant:11} i={item:>2} r={repeat} {row['seconds']:>5.1f}s "
                      f"{'ERR ' + str(row['errors']) if any(row['errors']) else ''}", flush=True)
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--gzip", action="store_true")
    args = parser.parse_args(argv)
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    for model in args.models:
        run_model(model, args.out, args.host)
    if args.gzip:
        target = args.out.with_suffix(args.out.suffix + ".gz")
        with args.out.open("rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            dst.write(src.read())
        args.out.unlink()
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
