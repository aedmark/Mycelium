"""P10-07 live check: one real turn in every app on every installed Ollama chat model, receipt read back.

    .venv/bin/python tools/p10_reasoning_live.py      # writes tools/p10_reasoning_live.json

Each app runs with a different switch state so all three, and the skip for models without reasoning, are seen
live: Core Chat off (its D-005 default), Lichen on, Muscaria model decides, Spore on. Databases and config are
throwaway files in a temp folder; the real config is never read or written.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="p10-live-"))
os.environ["MYCELIUM_CONFIG_PATH"] = str(TMP / "config.json")
os.environ["MYCELIUM_LOGPROBS"] = "0"
for var, name in (("MYCELIUM_CHAT_DB", "chat.db"), ("LICHEN_DB", "lichen.db"),
                  ("MUSCARIA_DB", "muscaria.db"), ("SPORE_DB", "spore.db")):
    os.environ[var] = str(TMP / name)

from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from mycelium.llm import OllamaInterface, list_ollama_models  # noqa: E402

OUT = Path(__file__).resolve().parent / "p10_reasoning_live.json"
STATES = {"core": False, "lichen": True, "muscaria": None, "spore": True}
MESSAGES = {
    "core": "What is one good way to use leftover rice?",
    "lichen": "look around",
    "muscaria": "Give me a two-line image of a harbour at dawn.",
    "spore": "In one sentence, what does Python's enumerate do?",
}


def build(app: str):
    if app == "core":
        return MyceliumEngine(OllamaInterface(model="x"), recall_rewrite=False)
    if app == "lichen":
        from lichen.engine import LichenEngine

        engine = LichenEngine(str(TMP / f"lichen-{time.time_ns()}.db"))
        return engine
    if app == "muscaria":
        from muscaria.engine import MuscariaEngine

        return MuscariaEngine(db_path=str(TMP / f"muscaria-{time.time_ns()}.db"))
    from spore.engine import SporeEngine

    (TMP / "ws").mkdir(exist_ok=True)
    return SporeEngine(db_path=str(TMP / f"spore-{time.time_ns()}.db"), workspace=TMP / "ws")


def one_turn(app: str, model: str) -> dict:
    engine = build(app)
    engine.llm = OllamaInterface(model=model, think=STATES[app])
    if app == "lichen":
        engine.start_adventure("text", None)
    started = time.time()
    try:
        if app == "core":
            reply = engine.process_input(MESSAGES[app], ChatSession())
        else:
            reply = engine.process_input(MESSAGES[app])
        error = None
    except Exception as exc:  # noqa: BLE001 - a live check records every failure
        reply, error = "", f"{type(exc).__name__}: {exc}"
    seconds = round(time.time() - started, 1)
    traces = list(getattr(engine, "generation_traces", []) or [])
    receipts = [r for r in engine.ledger.recent(50) if r["subsystem"] == "generation"]
    calls = [
        {"role": t.role, "asked": t.result.think_asked, "sent": t.result.think_sent,
         "supported": t.result.reasoning_supported, "reasoning_chars": t.result.reasoning_chars,
         "leak_stripped": t.result.reasoning_leaked, "skipped": list(t.result.skipped),
         "eval": t.result.eval_tokens, "error": t.result.error}
        for t in traces
    ]
    reply_text = reply if isinstance(reply, str) else str(reply)
    return {
        "app": app, "model": model, "asked": STATES[app], "seconds": seconds, "error": error,
        "reply_chars": len(reply_text), "reply_start": reply_text[:100],
        "think_tag_in_reply": "<think>" in reply_text or "</think>" in reply_text,
        "receipts": [r["detail"] for r in receipts], "calls": calls,
    }


def main() -> int:
    ok, models, err = list_ollama_models()
    if not ok:
        print(f"Ollama unreachable: {err}")
        return 1
    models = [m for m in models if "embed" not in m]
    rows = []
    for model in models:
        for app in STATES:
            row = one_turn(app, model)
            rows.append(row)
            last = row["calls"][-1] if row["calls"] else {}
            print(f"{model:40} {app:9} {row['seconds']:>6}s calls={len(row['calls'])} "
                  f"sent={last.get('sent')!s:5} sup={last.get('supported')!s:5} reasoned={last.get('reasoning_chars')} "
                  f"skip={last.get('skipped')} err={row['error'] or last.get('error')}", flush=True)
    OUT.write_text(json.dumps({"states": {k: v for k, v in STATES.items()}, "rows": rows}, indent=1) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
