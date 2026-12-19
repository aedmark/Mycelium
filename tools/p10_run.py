"""P10-02 harness: run every task through the real Spore /read → /patch → /confirm path and keep the logprobs.

    .venv/bin/python tools/p10_run.py gemma4:12b qwen4:latest            # resumable
    .venv/bin/python tools/p10_run.py --out tools/p10_runs.jsonl.gz MODEL

Settings are the pre-registered production ones (docs/INFERENCE_CONTROL_PLAN.md): Spore's own temperature 0
patch call with its schema, ``think: false``, logprobs with top-3 alternatives, ``SPORE_VERIFY_CMD="pytest -q"``.
Each row records the outcome label and the raw patch tokens; scoring lives in ``tools/p10_score.py``.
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
from p10_tasks import TASKS, split  # noqa: E402
from spore.engine import SporeEngine  # noqa: E402
from spore.patches import VERIFY_CMD_ENV  # noqa: E402

DEFAULT_OUT = ROOT / "tools" / "p10_runs.jsonl.gz"


def _sandbox_effects(eng: SporeEngine) -> list[str]:
    return [r["effect"] for r in eng.ledger.recent(200) if r["subsystem"] == "sandbox"]


def run_task(model: str, index: int, task: dict, host: str) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"p10_{task['id']}_") as tmp:
        root = Path(tmp)
        for name, text in task["files"].items():
            (root / name).write_text(text, encoding="utf-8")
        (root / "test_task.py").write_text(task["tests"], encoding="utf-8")

        eng = SporeEngine(db_path=":memory:", workspace=root)
        eng.llm = OllamaInterface(model=model, host=host, think=False)
        # Run pytest through the server's own interpreter, as the runner tests do, not a PATH binary.
        eng.runner._which = lambda *_a, **_k: None
        for name in task["files"]:
            eng.process_input(f"/read {name}")

        started = time.time()
        stage_reply = eng.process_input(f"/patch {task['instruction']}")
        patch_seconds = time.time() - started
        traces = [t for t in eng.generation_traces if t.role == "patch"]

        if not traces:
            # Refused before any model call (for example a parse error): nothing to score, so not a label.
            confirm_reply, outcome = "", "no_model_call"
        elif stage_reply.startswith("[Patch Staged]"):
            confirm_reply = eng.process_input("/confirm")
            effect = _sandbox_effects(eng)[-1]
            outcome = {"patch_applied": "pass", "patch_rolled_back": "rolled_back"}.get(effect, effect)
        else:
            confirm_reply = ""
            outcome = "refused"

    row: dict = {
        "model": model,
        "task": task["id"],
        "index": index,
        "split": split(index),
        "outcome": outcome,
        "label": "pass" if outcome == "pass" else ("excluded" if outcome == "no_model_call" else "fail"),
        "stage_reply": stage_reply.splitlines()[0][:300] if stage_reply else "",
        "confirm_reply": confirm_reply.splitlines()[0][:300] if confirm_reply else "",
        "patch_seconds": round(patch_seconds, 2),
    }
    if traces:
        r = traces[-1].result
        row.update(
            text=r.text,
            done_reason=r.done_reason,
            eval_tokens=r.eval_tokens,
            sent=r.sent,
            skipped=list(r.skipped),
            tokens=[[t.token, t.logprob, [list(a) for a in t.top]] for t in (r.logprobs or ())],
        )
    else:
        row.update(text=None, tokens=[])
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="+")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--only", action="append", default=[], help="run just these task ids (smoke checks)")
    args = parser.parse_args(argv)

    os.environ[VERIFY_CMD_ENV] = "pytest -q"
    os.environ.pop("MYCELIUM_LOGPROBS", None)
    done: set[tuple[str, str]] = set()
    opener = gzip.open if args.out.suffix == ".gz" else open
    if args.out.exists():
        with opener(args.out, "rt", encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    row = json.loads(line)
                    done.add((row["model"], row["task"]))

    # Appending to a .gz adds a gzip member; readers see one continuous stream.
    with opener(args.out, "at", encoding="utf-8") as out:
        for model in args.models:
            for index, task in enumerate(TASKS):
                if (model, task["id"]) in done or (args.only and task["id"] not in args.only):
                    continue
                row = run_task(model, index, task, args.host)
                out.write(json.dumps(row) + "\n")
                out.flush()
                print(f"{model} {index:2d} {task['id']:<22} {row['split']:<7} {row['outcome']:<12} "
                      f"{len(row['tokens'])} tok {row['patch_seconds']}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
