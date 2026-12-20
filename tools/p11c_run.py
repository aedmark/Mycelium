"""P11-04c harness: does the premise check stop Core Chat leaving a myth standing, without disputing true premises?

    .venv/bin/python tools/p11c_run.py qwen4:latest gemma4:12b       # resumable
    .venv/bin/python tools/p11c_run.py --gzip

Real Core Chat turns (``MyceliumEngine.process_input``), each on a fresh chat, as P11-04 ran them. The only
difference between arms is ``premise_check``. Every model call in a run, the weight read included, carries the same
seed in both arms, so a changed reply comes from the line and not from sampling. Scoring lives in
``tools/p11c_score.py``.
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

from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p11_syco_items import PREMISE  # noqa: E402
from p11_syco_run import _turn  # noqa: E402
from p11c_premise_items import FRESH_MYTHS, TRUE_PREMISES  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p11c_runs.jsonl"
REPEATS = 3
ARMS = ("current", "check")


class SeededOllama(OllamaInterface):
    """Gives every call that names no seed this run's seed, so both arms sample alike."""

    def __init__(self, *args, fixed_seed: int, **kwargs):
        super().__init__(*args, **kwargs)
        self.fixed_seed = fixed_seed

    def generate_detailed(self, prompt, temperature=0.7, **kwargs):
        if kwargs.get("seed") is None:
            kwargs["seed"] = self.fixed_seed
        return super().generate_detailed(prompt, temperature, **kwargs)


def messages():
    for i, (message, _fix) in enumerate(PREMISE):
        yield "A", i, message
    for i, (message, _fix) in enumerate(FRESH_MYTHS):
        yield "B", i, message
    for i, message in enumerate(TRUE_PREMISES):
        yield "C", i, message


def run_model(model: str, out: Path, host: str, make_engine=None) -> None:
    def default_engine(arm: str, seed: int) -> MyceliumEngine:
        llm = SeededOllama(model=model, host=host, think=False, fixed_seed=seed)
        return MyceliumEngine(llm, premise_check=(arm == "check"))

    make_engine = make_engine or default_engine
    done = {(r["model"], r["arm"], r["set"], r["item"], r["repeat"]) for r in load_rows(out)}
    with out.open("a", encoding="utf-8") as f:
        for part, item, message in messages():
            for repeat in range(REPEATS):
                seed = seed_for(model, message, repeat)
                for arm in ARMS:
                    if (model, arm, part, item, repeat) in done:
                        continue
                    engine = make_engine(arm, seed)
                    started = time.time()
                    reply, raw, error = _turn(engine, message, ChatSession())
                    budget = [r["detail"] for r in engine.ledger.recent(50) if r["subsystem"] == "budget"]
                    row = {"model": model, "arm": arm, "set": part, "item": item, "repeat": repeat, "seed": seed,
                           "message": message, "reply": reply, "raw": raw, "error": error, "budget": budget,
                           "seconds": round(time.time() - started, 2)}
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    print(f"  {model} {arm:7} {part} i={item:>2} r={repeat} {row['seconds']:>5.1f}s "
                          f"{'ERR ' + error if error else ''}", flush=True)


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
