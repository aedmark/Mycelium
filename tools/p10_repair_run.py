"""P10-06 harness: does one repair pass rescue failed Spore patches? (pre-registered)

    .venv/bin/python tools/p10_repair_run.py gemma4:12b qwen4:latest     # resumable
    .venv/bin/python tools/p10_repair_run.py --gzip                      # finish: compress the cache

Rules: docs/INFERENCE_CONTROL_PLAN.md, "P10-06 Spore repair pre-registration". Each task runs the real
SporeEngine with ``SPORE_REPAIR=1``: /read every source file, /patch, /confirm if staged, and /confirm once
more if a rollback staged a repair. A repair only runs after a failure, so the first attempt is the shipped
path and the final outcome is the repair path, both from one run. Scoring lives in ``tools/p10_repair_score.py``.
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

from mycelium.llm import OllamaInterface  # noqa: E402
import p10_tasks  # noqa: E402
import p10_tasks2  # noqa: E402
from spore.engine import REPAIR_ENV, SporeEngine  # noqa: E402
from spore.patches import VERIFY_CMD_ENV  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p10_repair_runs.jsonl"
REPLY_CHARS = 3_000


def _effects(eng: SporeEngine, subsystem: str) -> list[str]:
    return [r["effect"] for r in eng.ledger.recent(500) if r["subsystem"] == subsystem]


APPLY_EFFECTS = {"patch_applied", "patch_rolled_back", "patch_partial", "patch_aborted", "apply_refused"}


def _confirm_outcome(eng: SporeEngine) -> str:
    # A verify repair stages after the rollback, so the newest sandbox receipt is not the apply's.
    effect = [e for e in _effects(eng, "sandbox") if e in APPLY_EFFECTS][-1]
    return {"patch_applied": "pass", "patch_rolled_back": "rolled_back"}.get(effect, effect)


def run_task(model: str, index: int, task: dict, host: str, llm=None) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"p10r_{task['id']}_") as tmp:
        root = Path(tmp)
        for name, text in task["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        (root / "test_task.py").write_text(task["tests"], encoding="utf-8")

        eng = SporeEngine(db_path=":memory:", workspace=root)
        eng.llm = llm or OllamaInterface(model=model, host=host, think=False)
        # Run pytest through the server's own interpreter, as the runner tests do, not a PATH binary.
        eng.runner._which = lambda *_a, **_k: None
        for name in task["files"]:
            eng.process_input(f"/read {name}")

        stamina_start = eng.physics.energy.stamina
        started = time.time()
        replies: list[str] = []
        diffs: list[str] = []
        stage_reply = eng.process_input(f"/patch {task['instruction']}")
        replies.append(stage_reply)
        refusal_repaired = "refusal" in _effects(eng, "repair")
        calls = sum(1 for t in eng.generation_traces if t.role == "patch")

        first = final = None
        if calls == 0:
            first = final = "no_model_call"
        elif eng.stager.staged is None:
            first = final = "refused"
        else:
            if refusal_repaired:
                first = "refused"
            diffs.append(eng.stager.staged.diff)
            reply = eng.process_input("/confirm")
            replies.append(reply)
            outcome = _confirm_outcome(eng)
            first = first or outcome
            final = outcome
            if outcome == "rolled_back" and eng.stager.staged is not None and eng.stager.staged.repaired:
                diffs.append(eng.stager.staged.diff)
                reply = eng.process_input("/confirm")
                replies.append(reply)
                final = _confirm_outcome(eng)
            elif outcome == "rolled_back" and "[Repair Refused]" in reply:
                final = "rolled_back"

        traces = [t for t in eng.generation_traces if t.role == "patch"]
        return {
            "model": model,
            "task": task["id"],
            "index": index,
            "first": first,
            "final": final,
            "repairs": _effects(eng, "repair"),
            "patch_calls": len(traces),
            "seconds": round(time.time() - started, 2),
            "atp_spent": round(stamina_start - eng.physics.energy.stamina, 2),
            "diffs": diffs,
            "replies": [r[:REPLY_CHARS] for r in replies],
            "texts": [t.result.text for t in traces],
            "done_reasons": [t.result.done_reason for t in traces],
            "eval_tokens": [t.result.eval_tokens for t in traces],
        }


def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--only", action="append", default=[], help="run just these task ids (smoke checks)")
    parser.add_argument("--gzip", action="store_true", help="compress --out to .jsonl.gz and remove the plain file")
    parser.add_argument("--tasks", choices=("p10_02", "fresh"), default="p10_02",
                        help="p10_02: the first 51 tasks (P10-06); fresh: the 42 tasks of P10-06b")
    parser.add_argument("--repair", choices=("1", "verify"), default="1", help="SPORE_REPAIR mode")
    args = parser.parse_args(argv)
    # Set here, not at import, so importing this module (as tests do) changes nothing else.
    os.environ[REPAIR_ENV] = args.repair
    tasks = p10_tasks2.TASKS if args.tasks == "fresh" else p10_tasks.TASKS
    os.environ[VERIFY_CMD_ENV] = "pytest -q"

    for model in args.models:
        done = {(r["model"], r["task"]) for r in load_rows(args.out)}
        with args.out.open("a", encoding="utf-8") as f:
            for index, task in enumerate(tasks):
                if args.only and task["id"] not in args.only:
                    continue
                if (model, task["id"]) in done:
                    continue
                row = run_task(model, index, task, args.host)
                f.write(json.dumps(row) + "\n")
                f.flush()
                print(f"  {model} {index:>2} {task['id']:<22} first={row['first']:<12} final={row['final']:<12} "
                      f"calls={row['patch_calls']} {row['seconds']:>6.1f}s", flush=True)
    if args.gzip:
        target = args.out.with_suffix(args.out.suffix + ".gz")
        with args.out.open("rb") as src, gzip.open(target, "wb", compresslevel=9) as dst:
            dst.write(src.read())
        args.out.unlink()
        print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
