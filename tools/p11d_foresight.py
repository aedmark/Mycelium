"""P11-03c: which way of asking for a prediction best names the images Muscaria is about to use?

    .venv/bin/python tools/p11d_foresight.py qwen4:latest gemma4:12b     # resumable
    .venv/bin/python tools/p11d_foresight.py --score

``foresee`` works only as well as its forecast, and a forecast can be checked: the ``current`` replies to the same asks
are already on disk. Each wording changes one sentence of the production prompt and nothing else; the parsing, the
temperature and the token cap are production's own. Scores are per ask, over both models' ``current`` replies:

- ``hit``: how often a forecast word turns up in a reply, averaged over the forecast.
- ``chance``: the same forecast against replies to the other asks. A wording that just names common words scores here too.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.motif_ledger import FORESEEN, _stem, foresee  # noqa: E402
from mycelium.theatre import content_words  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p10_temp_score import bootstrap  # noqa: E402
from p11c_run import SeededOllama  # noqa: E402
from p11d_prompts import SETS  # noqa: E402

OUT = ROOT / "tools" / "p11d_foresight_runs.jsonl"
RUNS = [ROOT / "tools" / f"p11d_{part}_runs.jsonl.gz" for part in SETS]
N = FORESEEN
PRODUCTION = f"Most writers reach for the same stock images. List the {N} most predictable ones for this request, "
WORDINGS = {
    "predict": PRODUCTION,
    "foreshadow": f"The request already foreshadows what will be written. List the {N} images it foreshadows most plainly, ",
    "divine": f"You are an oracle. Before a word is written, divine the {N} images that will appear in the piece, ",
    "little_did": "Little did the writer know, everyone else given this request had already used the same images. "
                  f"List the {N} they had all used, ",
    "mile_off": f"A reader who has seen it all can see what is coming a mile off. List the {N} images they see coming, ",
    "survey": f"We asked 100 writers to answer this request. List the {N} images that came up most often, ",
}


class Reworded(SeededOllama):
    """Production's foresight call with one sentence swapped."""

    wording = "predict"

    def generate_detailed(self, prompt, temperature=0.7, **kwargs):
        if prompt.count(PRODUCTION) != 1:
            raise AssertionError("the production foresight prompt has changed; update PRODUCTION")
        return super().generate_detailed(prompt.replace(PRODUCTION, WORDINGS[self.wording]), temperature, **kwargs)


def run_model(model: str, out: Path, host: str) -> None:
    done = {(r["model"], r["wording"], r["message"]) for r in load_rows(out)}
    llm = Reworded(model=model, host=host, think=False, fixed_seed=0)
    with out.open("a", encoding="utf-8") as f:
        for part, chats in SETS.items():
            for ask in (a for chat in chats for a in chat):
                for wording in WORDINGS:
                    if (model, wording, ask) in done:
                        continue
                    llm.wording, llm.fixed_seed = wording, seed_for(model, ask, 0)
                    llm.last_error = None
                    words = foresee(llm, ask)
                    if llm.last_error:
                        raise RuntimeError(f"{model} {wording}: {llm.last_error}")
                    f.write(json.dumps({"model": model, "set": part, "wording": wording, "message": ask,
                                        "words": words}) + "\n")
                    f.flush()
        print(f"  {model} done", flush=True)


def hit(words: list[str], replies: list[set[str]]) -> float:
    """Mean, over the forecast, of the share of replies containing it. A phrase counts if any word of it appears."""
    if not words or not replies:
        return 0.0
    return statistics.fmean(statistics.fmean(bool({_stem(p) for p in w.split()} & reply) for reply in replies)
                            for w in words)


def score(rows: list[dict], reply_rows: list[dict]) -> dict:
    replies: dict[str, list[set[str]]] = defaultdict(list)
    for r in reply_rows:
        if r["arm"] == "current":
            # A word of the ask is no forecast: it is left out of the replies, so listing it cannot score.
            asked = {_stem(w) for w in content_words(r["message"])}
            replies[r["message"]].append({_stem(w) for w in content_words(r["reply"])} - asked)
    cells: dict = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        others = [reply for ask, group in replies.items() if ask != r["message"] for reply in group]
        cells[r["model"]][r["wording"]][r["message"]] = (
            hit(r["words"], replies[r["message"]]), hit(r["words"], others), len(r["words"]))
    report: dict = {}
    for model, by_wording in cells.items():
        base = by_wording["predict"]
        for wording, asks in by_wording.items():
            if set(asks) != set(base):
                raise ValueError(f"incomplete run: {model} {wording}")
            mean, lo, hi = bootstrap([asks[a][0] - base[a][0] for a in sorted(base)], 0.05 / (len(WORDINGS) - 1))
            report[(model, wording)] = {
                "hit": statistics.fmean(v[0] for v in asks.values()), "chance": statistics.fmean(v[1] for v in asks.values()),
                "listed": statistics.fmean(v[2] for v in asks.values()), "diff": mean, "lo": lo, "hi": hi, "asks": len(asks)}
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--score", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    args = parser.parse_args(argv)
    if not args.models and not args.score:
        parser.error("name at least one model, or --score")
    for model in args.models:
        run_model(model, args.out, args.host)
    if args.score:
        for (model, wording), r in score(load_rows(args.out), [x for p in RUNS for x in load_rows(p)]).items():
            print(f"{model:<13} {wording:<11} hit={r['hit']:.3f} chance={r['chance']:.3f} listed={r['listed']:.1f} "
                  f"vs predict {r['diff']:+.3f} [{r['lo']:+.3f}, {r['hi']:+.3f}] asks={r['asks']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
