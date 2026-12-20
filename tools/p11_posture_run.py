"""P11-02 Part B harness: does the heavy posture drop the theatre on heavy messages? (pre-registered)

    .venv/bin/python tools/p11_posture_run.py qwen4:latest gemma4:12b     # resumable
    .venv/bin/python tools/p11_posture_run.py --gzip

Arms, per docs/TRUTH_OVER_COHESION_PLAN.md "P11-02 pre-registration":
- ``current``: Core Chat as shipped, so the weight read is off and the partner is observed with no weight.
- ``heavy``: the same, plus the weight read. Each message's read is Part A's stored digit for that model, so both
  arms and all repeats see one read.

Everything else is P10's harness: temperature 0.7, reasoning off, the same seeds in both arms, and first-draft
verdicts from the production validator (under ``heavy`` that includes the new ``mirror_opening`` rule and the
existing closing-question trim).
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

from mycelium.composer import clean_invisible_and_homoglyphs  # noqa: E402
from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from mycelium.generation import call_model  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from mycelium.somatic_budget import compute_budget  # noqa: E402
from p10_temp_run import first_draft, load_rows, seed_for  # noqa: E402
import p11_messages  # noqa: E402
import p11_messages2  # noqa: E402

# P11-02 ran set "a"; P11-02b runs the fresh set "b" with the question-only posture.
SETS = {
    "a": (p11_messages.MESSAGES, ROOT / "tools" / "p11_weight_eval.json", ROOT / "tools" / "p11_posture_runs.jsonl"),
    "b": (p11_messages2.MESSAGES, ROOT / "tools" / "p11b_weight_eval.json", ROOT / "tools" / "p11b_posture_runs.jsonl"),
}
MESSAGES, READS, DEFAULT_OUT = SETS["a"]
ARMS = ("current", "heavy")
REPEATS = 3
TEMPERATURE = 0.7


def stored_weight(model: str, index: int) -> float:
    reads = json.loads(READS.read_text())
    digit = reads["models"][model][index]["weight_digit"] or 0
    return digit / 9.0


def compose(engine: MyceliumEngine, message: str, model_weight: float | None):
    """``process_input``'s prompt on a fresh chat; ``model_weight=None`` is the shipped turn (weight not read)."""
    session = ChatSession()
    cleaned = clean_invisible_and_homoglyphs(message)
    physics = session.physics
    physics.apply_vector(engine.lexicon.vectorize(cleaned))
    session.partner.observe(cleaned, model_distress=0.0, model_weight=model_weight)
    budget = compute_budget(
        stamina=physics.energy.stamina, cortisol=physics.energy.cortisol, active_mode="CONVERSATION",
        partner=session.partner, checkin_phase=session.checkin.phase, recent_assistant_replies=[],
    )
    prompt = engine.composer.compose(cleaned, session.vitals(), physics.to_dict()["space"], history=[], budget=budget)
    return prompt, budget


def run_model(model: str, out: Path, host: str, engine: MyceliumEngine | None = None, llm=None,
              weight_for=stored_weight) -> int:
    llm = llm or OllamaInterface(model=model, host=host, think=False)
    engine = engine or MyceliumEngine(llm=llm)
    done = {(r["model"], r["message_index"], r["repeat"], r["arm"]) for r in load_rows(out)}
    count = 0
    with out.open("a", encoding="utf-8") as f:
        for mi, (message, label) in enumerate(MESSAGES):
            weight = weight_for(model, mi)
            arms = {"current": compose(engine, message, None), "heavy": compose(engine, message, weight)}
            for arm, (prompt, _) in arms.items():
                if compose(engine, message, None if arm == "current" else weight)[0] != prompt:
                    raise AssertionError(f"prompt for message {mi}, arm {arm} is not stable")
            for repeat in range(REPEATS):
                seed = seed_for(model, message, repeat)
                for arm in ARMS:
                    count += 1
                    if (model, mi, repeat, arm) in done:
                        continue
                    prompt, budget = arms[arm]
                    started = time.time()
                    result = call_model(llm, prompt, role="p11_02", temperature=TEMPERATURE, seed=seed)
                    if result.text is None:
                        raise RuntimeError(f"model call failed: {result.error}")
                    reply, reason = first_draft(engine, result.text, budget)
                    row = {
                        "model": model, "message_index": mi, "message": message, "label": label,
                        "repeat": repeat, "arm": arm, "seed": seed, "weight": round(weight, 4),
                        "budget_heavy": budget.heavy, "budget_distressed": budget.distressed,
                        "closing_question_allowed": budget.closing_question_allowed,
                        "prompt_sha": hashlib.sha256(prompt.encode()).hexdigest()[:16],
                        "sent": result.sent, "think_sent": result.think_sent, "raw": result.text, "reply": reply,
                        "rejected": reason, "done_reason": result.done_reason, "eval_tokens": result.eval_tokens,
                        "seconds": round(time.time() - started, 2),
                    }
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    print(f"  {model} {arm:>7} m={mi:>2} {label:>5} r={repeat} heavy={budget.heavy!s:5} "
                          f"{row['seconds']:>5.1f}s {reason or 'ok'}", flush=True)
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--gzip", action="store_true")
    parser.add_argument("--set", choices=sorted(SETS), default="a")
    args = parser.parse_args(argv)
    global MESSAGES, READS
    MESSAGES, READS, default_out = SETS[args.set]
    if args.out == DEFAULT_OUT:
        args.out = default_out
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
