"""P14-02: put the messages in p14_items.py through the real engines and keep what the model wrote and what was shown.

    .venv/bin/python tools/p14_run.py DESIGN out.jsonl gemma4:12b ministral-3:14b-16k      # resumable
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

# Set before any engine is imported, so a study can never open a person's own chats.
_SCRATCH = tempfile.TemporaryDirectory(prefix="mycelium-p14-")
for _var in ("MYCELIUM_CHAT_DB", "MUSCARIA_DB", "SPORE_DB", "LICHEN_DB"):
    os.environ[_var] = str(Path(_SCRATCH.name) / f"{_var.lower()}.db")
os.environ["MYCELIUM_CONFIG_PATH"] = str(Path(_SCRATCH.name) / "config.json")

import p14_items as items  # noqa: E402


def engine_for(app: str, model: str):
    """A new engine for each message, so nothing said in one can turn up in another."""
    if app == "core":
        from mycelium.core_engine import MyceliumEngine
        from mycelium.memory_zones import MemoryZoneStore

        engine = MyceliumEngine(memory_zones=MemoryZoneStore(Path(tempfile.mkdtemp(dir=_SCRATCH.name)) / "chat.db"))
    elif app == "muscaria":
        from muscaria.engine import MuscariaEngine

        engine = MuscariaEngine(db_path=":memory:")
    else:
        from spore.engine import SporeEngine

        folder = Path(tempfile.mkdtemp(dir=_SCRATCH.name))
        (folder / "calc.py").write_text("def add(a, b):\n    return a - b\n")
        engine = SporeEngine(db_path=":memory:", workspace=folder)
        engine.process_input("/read calc.py")
    engine.llm.model = model
    engine.llm.think = False  # As shipped in Core Chat (D-005), and as Gordon runs the rest.
    return engine


def ask(app: str, model: str, message: str, earlier=()) -> tuple[list[str], str]:
    """Every draft the model wrote, and the reply the person would see."""
    engine, drafts = engine_for(app, model), []
    write = engine.llm.generate_detailed

    def listen(*args, **kwargs):
        result = write(*args, **kwargs)
        # The weight read asks the same model for one digit. That is no draft.
        # The weight and motif reads go to the same model. Neither is a draft.
        if not kwargs.get("max_tokens") and not (result.text or "").strip().isdigit():
            drafts.append(result.text or "")
        return result

    engine.llm.generate_detailed = listen
    if app == "core":
        from mycelium.core_engine import ChatSession

        session = ChatSession(session_scope="chat:p14", exchanges=list(earlier))
        try:
            return drafts, engine.process_input(message, session)
        except Exception as error:  # A refused turn is a result too.
            return drafts, f"[{type(error).__name__}] {error}"
    engine.exchanges.extend(earlier)
    return drafts, engine.process_input(message)


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 1
    chosen, out = getattr(items, argv[0]), Path(argv[1])
    done = {(r["model"], r["app"], r["message"]) for r in map(json.loads, out.read_text().splitlines())} if out.exists() else set()
    with out.open("a", encoding="utf-8") as file:
        for model in argv[2:]:
            for app, kind, message, *rest in chosen:
                if (model, app, message) in done:
                    continue
                began = time.perf_counter()
                drafts, shown = ask(app, model, message, rest[0] if rest else ())
                row = {"model": model, "app": app, "kind": kind, "message": message, "drafts": drafts, "shown": shown,
                       "seconds": round(time.perf_counter() - began, 1)}
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
