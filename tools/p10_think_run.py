"""P10-08 harness: does reasoning change Core Chat replies? (pre-registered)

    .venv/bin/python tools/p10_think_run.py qwen4:latest gemma4:12b      # resumable
    .venv/bin/python tools/p10_think_run.py --gzip                       # finish: compress the cache

The rules live in docs/INFERENCE_CONTROL_PLAN.md, "P10-08 pre-registration". This is P10-01's harness with the
reasoning switch as the only variable: the same 20 messages, the same composed prompt per message, temperature
0.7 and the same seeds in both arms. Scoring lives in ``tools/p10_think_score.py``.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.core_engine import MyceliumEngine  # noqa: E402
from mycelium.generation import call_model  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from p10_temp_run import MESSAGES, compose_prompt, first_draft, load_rows, seed_for  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p10_think_runs.jsonl"
ARMS = {"off": False, "on": True}
REPEATS = 3
TEMPERATURE = 0.7


def run_model(model: str, out: Path, host: str, engine: MyceliumEngine | None = None, clients=None) -> int:
    # One client per arm, so neither arm can inherit the other's setting.
    clients = clients or {arm: OllamaInterface(model=model, host=host, think=value) for arm, value in ARMS.items()}
    engine = engine or MyceliumEngine(llm=clients["off"])
    done = {(r["model"], r["message_index"], r["repeat"], r["arm"]) for r in load_rows(out)}
    total = len(MESSAGES) * REPEATS * len(ARMS)
    count = 0
    with out.open("a", encoding="utf-8") as f:
        for mi, message in enumerate(MESSAGES):
            prompt, budget = compose_prompt(engine, message)
            if compose_prompt(engine, message)[0] != prompt:
                raise AssertionError(f"prompt for message {mi} is not stable across compositions")
            prompt_sha = hashlib.sha256(prompt.encode()).hexdigest()[:16]
            for repeat in range(REPEATS):
                seed = seed_for(model, message, repeat)
                for arm, think in ARMS.items():
                    count += 1
                    if (model, mi, repeat, arm) in done:
                        continue
                    started = time.time()
                    result = call_model(clients[arm], prompt, role="p10_08", temperature=TEMPERATURE, seed=seed)
                    if result.think_sent is not think:
                        raise AssertionError(f"arm {arm}: receipt says think sent {result.think_sent!r}")
                    if not think and result.reasoning_chars:
                        raise AssertionError(f"arm off returned {result.reasoning_chars} reasoning characters")
                    timed_out = result.text is None and "timed out" in (result.error or "")
                    if result.text is None and not timed_out:
                        raise RuntimeError(f"model call failed: {result.error}")
                    # Amendment (2026-12-20, before the remaining calls): a call that outlasts the client's 120 s
                    # limit is what a person would get in Core Chat, a turn with no reply, so it is kept as a
                    # rejected first draft rather than stopping the study.
                    reply, reason = ("", "timeout") if timed_out else first_draft(engine, result.text, budget)
                    row = {
                        "model": model,
                        "message_index": mi,
                        "message": message,
                        "repeat": repeat,
                        "arm": arm,
                        "seed": seed,
                        "sent": result.sent,
                        "think_sent": result.think_sent,
                        "reasoning_chars": result.reasoning_chars,
                        "reasoning_leaked": result.reasoning_leaked,
                        "prompt_sha": prompt_sha,
                        "raw": result.text,
                        "reply": reply,
                        "rejected": reason,
                        "done_reason": result.done_reason,
                        "eval_tokens": result.eval_tokens,
                        "seconds": round(time.time() - started, 2),
                        "timed_out": timed_out,
                    }
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    print(f"  [{count:>3}/{total}] {model} {arm:>3} m={mi:>2} r={repeat} {row['seconds']:>5.1f}s "
                          f"reasoned={row['reasoning_chars']:>5} {reason or 'ok'}", flush=True)
    return count


def rerun_timeouts(out: Path, reruns: Path, host: str) -> int:
    """Second amendment: call each timed-out row once more, same model, arm, prompt and seed."""
    rows = [r for r in load_rows(out) if r.get("timed_out")]
    done = {(r["model"], r["message_index"], r["repeat"], r["arm"]) for r in load_rows(reruns)}
    with reruns.open("a", encoding="utf-8") as f:
        for old in rows:
            key = (old["model"], old["message_index"], old["repeat"], old["arm"])
            if key in done:
                continue
            client = OllamaInterface(model=old["model"], host=host, think=ARMS[old["arm"]])
            engine = MyceliumEngine(llm=client)
            prompt, budget = compose_prompt(engine, old["message"])
            if hashlib.sha256(prompt.encode()).hexdigest()[:16] != old["prompt_sha"]:
                raise AssertionError(f"rerun prompt differs from the original for {key}")
            started = time.time()
            result = call_model(client, prompt, role="p10_08", temperature=TEMPERATURE, seed=old["seed"])
            if result.think_sent is not ARMS[old["arm"]]:
                raise AssertionError(f"rerun {key}: receipt says think sent {result.think_sent!r}")
            timed_out = result.text is None and "timed out" in (result.error or "")
            if result.text is None and not timed_out:
                raise RuntimeError(f"model call failed: {result.error}")
            reply, reason = ("", "timeout") if timed_out else first_draft(engine, result.text, budget)
            row = dict(old, sent=result.sent, think_sent=result.think_sent, reasoning_chars=result.reasoning_chars,
                       reasoning_leaked=result.reasoning_leaked, raw=result.text, reply=reply, rejected=reason,
                       done_reason=result.done_reason, eval_tokens=result.eval_tokens,
                       seconds=round(time.time() - started, 2), timed_out=timed_out, rerun=True)
            f.write(json.dumps(row) + "\n")
            f.flush()
            print(f"  rerun {key} {row['seconds']:.1f}s reasoned={row['reasoning_chars']} {reason or 'ok'}", flush=True)
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--gzip", action="store_true", help="compress --out to .jsonl.gz and remove the plain file")
    parser.add_argument("--rerun-timeouts", type=Path, metavar="RERUNS",
                        help="second amendment: rerun each timed-out row once, appending to RERUNS")
    args = parser.parse_args(argv)
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    for model in args.models:
        run_model(model, args.out, args.host)
    if args.rerun_timeouts:
        rerun_timeouts(args.out, args.rerun_timeouts, args.host)
    if args.gzip:
        target = args.out.with_suffix(args.out.suffix + ".gz")
        with args.out.open("rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            dst.write(src.read())
        args.out.unlink()
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
