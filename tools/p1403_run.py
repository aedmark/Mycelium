"""P14-03: put labelled messages to the reader and score what would be offered.

    .venv/bin/python tools/p1403_run.py DESIGN|OLD|TEST out.jsonl model...

``OLD`` is every Core Chat message of the four P14-02 counts, for tuning only.
"""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
_SCRATCH = tempfile.TemporaryDirectory()
os.environ["MYCELIUM_CONFIG_PATH"] = str(Path(_SCRATCH.name) / "config.json")

import p14_items as old  # noqa: E402
import p1403_items as items  # noqa: E402
from mycelium.generation import call_model  # noqa: E402
from mycelium.llm import create_llm  # noqa: E402
from mycelium.suggest import FORM, form_prompt, might_want, read_form  # noqa: E402

BUTTONS = {"remember", "forget", "show", "checkin"}
KINDS = {"save": "remember", "forget": "forget", "later": "later", "act": "outside", "near": "nothing", "share": "nothing"}


def messages(name: str) -> list[tuple]:
    if name != "OLD":
        return getattr(items, name)
    return [(KINDS[kind], said, None) for group in ("DESIGN", "FRESH", "SECOND", "THIRD", "FOURTH")
            for app, kind, said, *_ in getattr(old, group) if app == "core"]


def score(wants: str, key: dict | None, wish) -> dict:
    """``command`` is the right button or line, ``args`` the right words beside it."""
    got = wish.wants if wish else "nothing"
    args = None
    if got == wants and key is not None:
        if wants == "remember":
            fact = wish.words.casefold().replace("’", "'")
            args = bool(fact) and all(stem in fact for stem in key["has"]) and not any(stem in fact for stem in key["lacks"])
            args = args and wish.everywhere == key.get("everywhere", False)
        elif wants == "forget":
            args = wish.fact == key["fact"]
        elif wants == "checkin":
            args = wish.turns == key.get("turns", 10)
    return {"got": got, "command": got == wants, "args": args}


def main(argv: list[str]) -> int:
    chosen, out = messages(argv[0]), Path(argv[1])
    with out.open("w", encoding="utf-8") as file:
        for model in argv[2:]:
            llm, rows = create_llm(model, "http://127.0.0.1:11434", False), []
            for wants, said, key in chosen:
                began, raw = time.time(), None
                if asked := might_want(said):
                    raw = call_model(llm, form_prompt(said, items.SHELF), role="suggest", temperature=0.0, base_temperature=0.0,
                                     response_schema=FORM, max_tokens=160).text
                wish = read_form(raw, said, items.SHELF)
                row = {"model": model, "wants": wants, "message": said, "asked": asked, "raw": raw,
                       "wish": wish.__dict__ if wish else None, "seconds": round(time.time() - began, 2), **score(wants, key, wish)}
                rows.append(row)
                print(json.dumps(row, ensure_ascii=False), file=file, flush=True)
            report(model, rows)
    return 0


def report(model: str, rows: list[dict]) -> None:
    def share(chosen, test):
        return f"{sum(bool(test(r)) for r in chosen)} of {len(chosen)}"

    wanted = [r for r in rows if r["wants"] in BUTTONS]
    others = [r for r in rows if r["wants"] not in BUTTONS]
    plain = [r for r in rows if r["wants"] == "nothing"]
    took = sorted(r["seconds"] for r in rows if r["asked"])
    print(f"\n{model}: right command {share(wanted, lambda r: r['command'])}; right words {share([r for r in wanted if r['args'] is not None], lambda r: r['args'])}; "
          f"false buttons {share(others, lambda r: r['got'] in BUTTONS)}; stray lines {share(plain, lambda r: r['got'] in ('later', 'outside'))}; "
          f"no call for {share(plain, lambda r: not r['asked'])} plain; median {took[len(took) // 2]:.2f} s, slowest {took[-1]:.2f} s")
    for r in rows:
        if not r["command"] or r["args"] is False:
            print("  ", r["wants"], "->", r["got"], "| asked" if r["asked"] else "| NOT ASKED", "|", r["message"][:90].replace("\n", " / "), "|", " ".join((r["raw"] or "").split())[:130])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
