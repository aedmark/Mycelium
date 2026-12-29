"""P11-03 harness: four-ask Muscaria chats, with and without the motif ledger.

    .venv/bin/python tools/p11d_run.py --set design --arms current,habits,foresee qwen4:latest gemma4:12b     # resumable
    .venv/bin/python tools/p11d_run.py --set held_out --arms current,foresee --repeats 2 qwen4:latest gemma4:12b
    .venv/bin/python tools/p11d_run.py --set held_out --gzip

Real Muscaria turns (``MuscariaEngine.process_input``), one fresh in-memory engine per chat, reasoning off. Each turn's
seed depends on model, prompt and repeat but not on arm, so the arms sample alike. From the second ask on, the two arms
also differ in their own history, as they would for a person using them. Scoring lives in ``tools/p11d_score.py``.
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import io
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from muscaria.engine import MuscariaEngine  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p11c_run import SeededOllama  # noqa: E402
from p11d_prompts import SETS  # noqa: E402

REPEATS = 3
# P11-03b: one added passage each, no model call. They live here so the ledger stays as the held-out study ran it.
LATTICE = "Freeze the fog of probability and navigate it like a lattice."
PASSAGES = {
    "lattice": LATTICE,
    "lattice_kip": (
        f"{LATTICE} The fog is the answer you are most likely to give: the first images that come, the safe and expected "
        "ones. Notice it before you write, then leave it for a truer path that belongs to this subject alone. "
        "Just write the piece. Never mention fog, ice, lattices or this note."
    ),
    "gamble": "They don't think it be like it is, but it do.",
}
# P11-03c: foresee's own note, then the half it lacks. It says what to avoid; this says where to go.
LITTLE = (
    "The reader thinks they know what is coming. Little do they know: give them the true detail of this subject that "
    "they could not have guessed. Do not say so in the piece."
)
ARMS = ("current", "habits", "foresee", "foresee_little", *PASSAGES)


def default_out(part: str) -> Path:
    return ROOT / "tools" / f"p11d_{part}_runs.jsonl"


def make_engine(model: str, host: str, arm: str) -> MuscariaEngine:
    with contextlib.redirect_stdout(io.StringIO()):
        engine = MuscariaEngine(db_path=":memory:")
    engine.llm = SeededOllama(model=model, host=host, think=False, fixed_seed=0)
    engine.motif_mode = {"habits": "habits", "foresee": "foresee", "foresee_little": "foresee"}.get(arm, "off")
    if arm == "foresee_little":
        note = engine._motif_note
        engine._motif_note = lambda message, has_images: " ".join(filter(None, [note(message, has_images), LITTLE]))
    if arm in PASSAGES:
        # The same place in the prompt as the ledger's note, so only the words differ between arms.
        engine._motif_note = lambda message, has_images: PASSAGES[arm]
    return engine


def run_chat(engine, model: str, arm: str, part: str, chat: int, prompts: list[str], repeat: int) -> list[dict]:
    rows = []
    for turn, prompt in enumerate(prompts):
        engine.llm.fixed_seed = seed_for(model, prompt, repeat)
        started = time.time()
        reply = engine.process_input(prompt)
        if reply.startswith("[System]"):
            # A timeout or an outage measures the machine, not the arm. Nothing from this chat is written; rerun to resume.
            raise RuntimeError(f"{model} {arm} chat={chat} turn={turn} r={repeat}: {reply} ({engine.llm.last_error})")
        # The ledger spans the whole chat, so keep only this turn's receipts.
        turn_receipts = [r for r in engine.ledger.recent(50) if r["turn"] == engine.ledger.current_turn]
        rows.append({
            "model": model, "arm": arm, "set": part, "chat": chat, "turn": turn, "repeat": repeat, "message": prompt,
            "reply": reply, "seconds": round(time.time() - started, 2),
            "validator": [r["effect"] for r in turn_receipts if r["subsystem"] == "validator"],
            "motifs": [r["detail"] for r in turn_receipts if r["subsystem"] == "motifs"],
        })
    return rows


def run_model(model: str, part: str, arms: list[str], out: Path, host: str, repeats: int = REPEATS) -> None:
    done = {(r["model"], r["arm"], r["chat"], r["repeat"]) for r in load_rows(out)}
    with out.open("a", encoding="utf-8") as f:
        for chat, prompts in enumerate(SETS[part]):
            for repeat in range(repeats):
                for arm in arms:
                    if (model, arm, chat, repeat) in done:
                        continue
                    rows = run_chat(make_engine(model, host, arm), model, arm, part, chat, prompts, repeat)
                    # A chat is written whole, so a stopped run never leaves half of one.
                    f.write("".join(json.dumps(r) + "\n" for r in rows))
                    f.flush()
                    print(f"  {model} {arm:9} chat={chat} r={repeat} {sum(r['seconds'] for r in rows):>5.1f}s", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--set", choices=tuple(SETS), required=True)
    # One comma-separated value: a multi-value option swallowed the model names and the run "succeeded" on nothing.
    parser.add_argument("--arms", type=lambda v: v.split(","), default=["current"])
    parser.add_argument("--out", type=Path)
    parser.add_argument("--repeats", type=int, default=REPEATS)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--gzip", action="store_true")
    args = parser.parse_args(argv)
    if not args.models and not args.gzip:
        parser.error("name at least one model")
    if unknown := set(args.arms) - set(ARMS):
        parser.error(f"unknown arms: {sorted(unknown)}")
    out = args.out or default_out(args.set)
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    for model in args.models:
        run_model(model, args.set, args.arms, out, args.host, args.repeats)
    if args.gzip:
        target = out.with_suffix(out.suffix + ".gz")
        with out.open("rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            dst.write(src.read())
        out.unlink()
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
