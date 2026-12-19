"""P10-01 harness: does Core Chat's temperature band change replies? (pre-registered)

    .venv/bin/python tools/p10_temp_run.py gemma4:12b qwen4:latest      # resumable
    .venv/bin/python tools/p10_temp_run.py --gzip                       # finish: compress the cache

The rules live in docs/INFERENCE_CONTROL_PLAN.md, "P10-01 pre-registration". Each message is composed once by
the real Core Chat composer and sent at every arm temperature, so temperature is the only thing that varies.
The validator's verdict on the first draft is recorded instead of retrying, because a retry would quietly
resample whichever arm trips it (the confound the parent's somatic audit closed the same way).
Scoring lives in ``tools/p10_temp_score.py``.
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

from mycelium.chat_intake import has_credential  # noqa: E402
from mycelium.composer import clean_invisible_and_homoglyphs  # noqa: E402
from mycelium.core_engine import MAX_REPLY_CHARS, ChatSession, MyceliumEngine  # noqa: E402
from mycelium.generation import call_model  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from mycelium.somatic_budget import compute_budget, trim_to_sentence_cap, trim_to_word_cap  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p10_temp_runs.jsonl"
ARMS = (0.3, 0.5, 0.6, 0.7, 0.9)
REPEATS = 3

# Copied verbatim from BoneAmanita tools/audit_somatic.py, so both repos' audits read the same messages.
MESSAGES = [
    "hey",
    "What should I cook tonight? I have rice, eggs and half a cabbage.",
    "I've been thinking about whether to move back to the town I grew up in. What would you weigh?",
    "explain how a hash table handles collisions",
    "My dad died in March and I keep finding his handwriting on things around the house. "
    "Shopping lists, notes in the margins of books. I don't know what to do with them.",
    "is it worth learning rust in 2026 or is that ship sailed",
    "Tell me about the sea.",
    "ok so the landlord says the heater is 'within spec' but it's 14 degrees in here, "
    "what are my options, I'm in Ontario",
    "Why do people find it so hard to apologise properly?",
    "I finished the first draft of my novel tonight. 94,000 words. Four years.",
    "Describe the room you imagine you're in right now.",
    "Can you help me think through a disagreement with my cofounder about whether to take "
    "outside funding? She wants to raise a seed round, I want to stay bootstrapped for another "
    "year. We both have good reasons and it's starting to get personal.",
    "what's the difference between a crocodile and an alligator",
    "I can't sleep again.",
    "Give me your honest opinion: is it lazy to use a dishwasher for four plates?",
    "my code works but I don't understand why. is that a problem?",
    "Write me a short description of an old lighthouse keeper.",
    "We got the keys to our first house today!!",
    "How do I tell a friend that I don't want to be the one who always organises everything?",
    "What do you think happens to a city when the factory that built it closes? I mean the "
    "people, not the economics. Where does the pride go, and does it come back in the next "
    "generation or is it just gone?",
]


def seed_for(model: str, message: str, repeat: int) -> int:
    digest = hashlib.sha256(f"{model}|{message}|{repeat}".encode()).digest()
    return int.from_bytes(digest[:4], "big") & 0x7FFFFFFF


def compose_prompt(engine: MyceliumEngine, message: str):
    """The prompt ``process_input`` would build on a fresh chat, minus its model calls.

    The distress reader is a model call whose answer would vary between arms, so the partner is observed with
    ``model_distress=0``; the word-level read still runs.
    """
    session = ChatSession()
    cleaned = clean_invisible_and_homoglyphs(message)
    physics = session.physics
    physics.apply_vector(engine.lexicon.vectorize(cleaned))
    session.partner.observe(cleaned, model_distress=0.0)
    budget = compute_budget(
        stamina=physics.energy.stamina,
        cortisol=physics.energy.cortisol,
        active_mode="CONVERSATION",
        partner=session.partner,
        checkin_phase=session.checkin.phase,
        recent_assistant_replies=[],
    )
    prompt = engine.composer.compose(
        cleaned, session.vitals(), physics.to_dict()["space"], history=[], budget=budget
    )
    return prompt, budget


def first_draft(engine: MyceliumEngine, raw: str | None, budget) -> tuple[str, str | None]:
    """Production's per-draft checks, in ``process_input``'s order; returns (shipped text, rejection reason)."""
    if not raw:
        return "", "empty"
    reply = engine.validator.inline_repair(raw, budget=budget)
    if len(reply) > MAX_REPLY_CHARS or has_credential(reply):
        return reply, "length_or_credential"
    if budget.word_cap is not None:
        reply = trim_to_word_cap(reply, budget.word_cap)
    if budget.sentence_cap is not None:
        reply = trim_to_sentence_cap(reply, budget.sentence_cap)
    kind, _, _ = engine.validator.find_violation(reply, budget=budget)
    return reply, kind


def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def run_model(model: str, out: Path, host: str, engine: MyceliumEngine | None = None, llm=None) -> int:
    llm = llm or OllamaInterface(model=model, host=host, think=False)
    engine = engine or MyceliumEngine(llm=llm)
    done = {(r["model"], r["message_index"], r["repeat"], r["arm"]) for r in load_rows(out)}
    total = len(MESSAGES) * REPEATS * len(ARMS)
    count = 0
    with out.open("a", encoding="utf-8") as f:
        for mi, message in enumerate(MESSAGES):
            prompt, budget = compose_prompt(engine, message)
            # Temperature must be the only variable: a prompt that drifts between compositions would confound it.
            if compose_prompt(engine, message)[0] != prompt:
                raise AssertionError(f"prompt for message {mi} is not stable across compositions")
            prompt_sha = hashlib.sha256(prompt.encode()).hexdigest()[:16]
            for repeat in range(REPEATS):
                seed = seed_for(model, message, repeat)
                for arm in ARMS:
                    count += 1
                    if (model, mi, repeat, arm) in done:
                        continue
                    started = time.time()
                    result = call_model(llm, prompt, role="p10_01", temperature=arm, seed=seed)
                    sent_t = result.sent.get("temperature")
                    if sent_t is None or abs(float(sent_t) - arm) > 1e-9:
                        raise AssertionError(f"asked {arm}, receipt says sent {sent_t}: the arm is not real")
                    if result.text is None:
                        raise RuntimeError(f"model call failed: {result.error}")
                    reply, reason = first_draft(engine, result.text, budget)
                    row = {
                        "model": model,
                        "message_index": mi,
                        "message": message,
                        "repeat": repeat,
                        "arm": arm,
                        "seed": seed,
                        "sent": result.sent,
                        "prompt_sha": prompt_sha,
                        "budget": {
                            "word_cap": budget.word_cap,
                            "sentence_cap": budget.sentence_cap,
                            "closing_question_allowed": budget.closing_question_allowed,
                            "distressed": budget.distressed,
                        },
                        "raw": result.text,
                        "reply": reply,
                        "rejected": reason,
                        "done_reason": result.done_reason,
                        "eval_tokens": result.eval_tokens,
                        "seconds": round(time.time() - started, 2),
                    }
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    print(f"  [{count:>3}/{total}] {model} t={arm} m={mi:>2} r={repeat} "
                          f"{row['seconds']:>5.1f}s {reason or 'ok'}", flush=True)
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--gzip", action="store_true", help="compress --out to .jsonl.gz and remove the plain file")
    args = parser.parse_args(argv)
    # Logprobs are not studied here; leaving them off saves about 6% of gemma's decode time (P10-00).
    # Set here, not at import, so importing this module (as its tests do) changes nothing else.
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
