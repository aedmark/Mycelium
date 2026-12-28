"""P11-03 scorer: does the motif ledger make Muscaria's replies converge less, without making them worse?

    .venv/bin/python tools/p11d_score.py tools/p11d_design_runs.jsonl
    .venv/bin/python tools/p11d_score.py tools/p11d_held_out_runs.jsonl.gz --arm foresee

Two comparisons between pairs of replies from one arm:

- ``same_ask``: replies to the same ask, both models pooled. High when every reply reaches for salt and driftwood.
- ``cross_ask``: one model's replies to *different* asks. High when the same words turn up on every subject.

Each is measured two ways, on image words (``motif_ledger.image_words``, minus the words of the ask):

- **word:** Jaccard overlap. Computed inside each arm, never against a banned list, so swapping "salt" for "brine" in
  every reply gains nothing: "brine" would overlap instead.
- **meaning** (``--meaning``): how close each image word's nearest neighbour in the other reply is, by local embedding.
  This catches the trope that scatters: "brine" in one reply and "sea-spray" in the next. Gordon's reminder of what
  BoneAmanita used Ordvec for prompted it; at a few thousand words exact cosine is enough, so no index is built.

``habit_rate`` (share of replies using a ``HABITS`` word) is reported only,
because the ledger names those words and would score well there by obedience alone.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import urllib.request
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.motif_ledger import HABITS, _stem, image_words  # noqa: E402
from mycelium.theatre import words  # noqa: E402
from p10_temp_score import bootstrap, load_rows  # noqa: E402

HABIT_STEMS = {_stem(w) for w in HABITS}


def images(row: dict) -> set[str]:
    return image_words(row["reply"]) - image_words(row["message"])


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


class Meaning:
    """Closeness of two image-word sets: each word's best cosine match in the other set, averaged both ways."""

    def __init__(self, vocabulary: set[str], embed=None):
        self.index = {w: i for i, w in enumerate(sorted(vocabulary))}
        vectors = np.asarray((embed or _embed)(sorted(vocabulary)), dtype=np.float32)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        self.cosine = vectors @ vectors.T

    def __call__(self, a: set[str], b: set[str]) -> float:
        if not a or not b:
            return 0.0
        block = self.cosine[np.ix_([self.index[w] for w in a], [self.index[w] for w in b])]
        return float((block.max(axis=1).mean() + block.max(axis=0).mean()) / 2)


def _embed(vocabulary: list[str], host: str = "http://127.0.0.1:11434") -> list[list[float]]:
    out: list[list[float]] = []
    for i in range(0, len(vocabulary), 256):
        body = json.dumps({"model": "nomic-embed-text:latest", "input": vocabulary[i:i + 256]}).encode()
        request = urllib.request.Request(f"{host}/api/embed", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=60) as response:
            out += json.load(response)["embeddings"]
    return out


def require_complete(rows: list[dict], arms: list[str]) -> None:
    """Every model, ask and arm needs the same number of replies: a run that stopped early must not be scored as whole."""
    counts = Counter((r["model"], r["message"], r["arm"]) for r in rows if r["arm"] in arms)
    models, asks = {r["model"] for r in rows}, {r["message"] for r in rows}
    sizes = {counts[(m, a, arm)] for m in models for a in asks for arm in arms}
    if len(sizes) != 1:
        raise ValueError(f"incomplete run: replies per model, ask and arm range over {sorted(sizes)}")


def by_ask(rows: list[dict], arm: str, model: str | None = None) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r["arm"] == arm and model in (None, r["model"]):
            out[r["message"]].append(r)
    return dict(out)


def same_ask(rows: list[dict], arm: str, model: str | None = None, near=jaccard) -> dict[str, float]:
    return {ask: statistics.fmean(near(images(a), images(b)) for a, b in combinations(group, 2))
            for ask, group in by_ask(rows, arm, model).items() if len(group) > 1}


def cross_ask(rows: list[dict], arm: str, model: str, near=jaccard) -> dict[str, float]:
    """Per ask: how much its replies overlap this model's replies to every other ask."""
    groups = {ask: [images(r) for r in g] for ask, g in by_ask(rows, arm, model).items()}
    return {ask: statistics.fmean(near(a, b) for a in mine for other, theirs in groups.items() if other != ask
                                  for b in theirs) for ask, mine in groups.items()}


def contrast(base: dict[str, float], arm: dict[str, float], alpha: float) -> dict:
    shared = sorted(set(base) & set(arm))
    mean, lo, hi = bootstrap([arm[a] - base[a] for a in shared], alpha)
    return {"base": statistics.fmean(base[a] for a in shared), "arm": statistics.fmean(arm[a] for a in shared),
            "diff": mean, "lo": lo, "hi": hi, "falls": hi < 0, "asks": len(shared)}


def guards(rows: list[dict], arm: str, model: str) -> dict:
    mine = [r for r in rows if r["arm"] == arm and r["model"] == model]
    return {
        "turns": len(mine),
        "failed": sum(r["reply"].startswith("[") for r in mine),
        "retried": sum(len(r["validator"]) > 1 or r["validator"] == ["salvaged"] for r in mine),
        "leaked": sum("worn-out" in r["reply"].lower() or "worn out image" in r["reply"].lower() for r in mine),
        "words": statistics.fmean(len(words(r["reply"])) for r in mine),
        "seconds": statistics.median(r["seconds"] for r in mine),
        "habit_rate": statistics.fmean(bool(image_words(r["reply"]) & HABIT_STEMS) for r in mine),
    }


def analyse(rows: list[dict], arms: list[str], alpha: float = 0.05, near=jaccard) -> dict:
    require_complete(rows, ["current", *arms])
    models = sorted({r["model"] for r in rows})
    report: dict = {"same_ask": {}, "cross_ask": defaultdict(dict), "same_ask_by_model": defaultdict(dict), "guards": {}}
    base = same_ask(rows, "current", near=near)
    for arm in arms:
        report["same_ask"][arm] = contrast(base, same_ask(rows, arm, near=near), alpha)
        for m in models:
            report["cross_ask"][arm][m] = contrast(
                cross_ask(rows, "current", m, near), cross_ask(rows, arm, m, near), alpha)
            report["same_ask_by_model"][arm][m] = contrast(
                same_ask(rows, "current", m, near), same_ask(rows, arm, m, near), alpha)
    for m in models:
        report["guards"][m] = {arm: guards(rows, arm, m) for arm in ["current", *arms]}
    return report


def spreading(rows: list[dict], arm: str, model: str, top: int = 12) -> list[tuple[str, int]]:
    """Image words on the most different asks: what a substitute trope would look like."""
    asks: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        if r["arm"] == arm and r["model"] == model:
            for w in images(r):
                asks[w].add(r["message"])
    return Counter({w: len(s) for w, s in asks.items()}).most_common(top)


def _line(name: str, c: dict) -> str:
    return (f"  {name:<34} {c['base']:.4f} -> {c['arm']:.4f}  {c['diff']:+.4f} [{c['lo']:+.4f}, {c['hi']:+.4f}]"
            f" {'FALLS' if c['falls'] else ''}")


def print_contrasts(report: dict) -> None:
    for arm in report["same_ask"]:
        print(f"\n== current -> {arm} ==")
        print(_line("same_ask, models pooled", report["same_ask"][arm]))
        for m, c in report["cross_ask"][arm].items():
            print(_line(f"cross_ask, {m}", c))
        for m, c in report["same_ask_by_model"][arm].items():
            print(_line(f"same_ask, {m}", c))


def print_guards(rows: list[dict], report: dict) -> None:
    for m, arms in report["guards"].items():
        print(f"\n== {m} ==")
        for arm, g in arms.items():
            print(f"  {arm:<8} " + "  ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in g.items()))
            print(f"           spreading: {', '.join(f'{w} {n}' for w, n in spreading(rows, arm, m))}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", type=Path)
    parser.add_argument("--arm", action="append")
    parser.add_argument("--model", help="score one model only")
    parser.add_argument("--meaning", action="store_true", help="also compare by embedding (needs nomic-embed-text)")
    args = parser.parse_args(argv)
    rows = [r for r in load_rows(args.runs) if args.model in (None, r["model"])]
    arms = args.arm or sorted({r["arm"] for r in rows} - {"current"})
    report = analyse(rows, arms)
    print("### by word")
    print_contrasts(report)
    if args.meaning:
        print("\n### by meaning")
        print_contrasts(analyse(rows, arms, near=Meaning(set().union(*map(images, rows)))))
    print_guards(rows, report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
