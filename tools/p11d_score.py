"""P11-03 scorer: does the motif ledger make Muscaria's replies converge less, without making them worse?

    .venv/bin/python tools/p11d_score.py tools/p11d_main_runs.jsonl.gz --litmus tools/p11d_litmus_runs.jsonl.gz --gate \\
        [--blind FILE | --answers FILE]

Two comparisons between pairs of replies from one arm:

- ``same_ask``: replies to the same ask, both models pooled. High when every reply reaches for salt and driftwood.
- ``cross_ask``: one model's replies to *different* asks. High when the same words turn up on every subject.

Each is measured two ways, on image words (``motif_ledger.image_words``, minus the words of the ask):

- **word:** Jaccard overlap. Computed inside each arm, never against a banned list, so swapping "salt" for "brine" in
  every reply gains nothing: "brine" would overlap instead.
- **meaning** (``--meaning``): how close each image word's nearest neighbour in the other reply is, by local embedding.
  This catches the trope that scatters: "brine" in one reply and "sea-spray" in the next. Gordon's reminder of what
  BoneAmanita used Ordvec for prompted it; at a few thousand words exact cosine is enough, so no index is built.

The litmus is Gordon's: "Give me a metaphor for time", where a vanilla model reaches for a river. Fewer rivers is not
enough, since every reply could move to the same second-best image, so its most common image is counted too.

``habit_rate`` (share of replies using a ``HABITS`` word) is reported only,
because the ledger names those words and would score well there by obedience alone.
"""

from __future__ import annotations

import argparse
import json
import random
import re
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
from p10_temp_score import _quote, bootstrap, load_rows  # noqa: E402

# The registered gate (docs/TRUTH_OVER_COHESION_PLAN.md, "P11-03 pre-registration").
GATE_ARM = "juggle"
GATE_ALPHA = 0.05 / 2  # by word and by meaning
HABITUAL_MODEL = "gemma4:12b"  # the one whose cross_ask fell in the pilot
MAX_NEW_FAILURES = 2
MAX_LENGTH_CHANGE = 0.25
MAX_EMPTY_FORESIGHT = 0.05
BLIND_PAIRS = 12
MAX_MODEL_DEFICIT = 2
MIN_RIVERS = 0.2  # of current's litmus replies; below this there is no river to remove and the litmus says nothing
RIVER = re.compile(r"\brivers?\b", re.IGNORECASE)
WATER = re.compile(r"\b(?:rivers?|streams?|currents?|tides?|oceans?|seas?|waves?|waters?|flow\w*|rapids|deltas?)\b", re.IGNORECASE)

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
        "empty_foresight": statistics.fmean(any("foreseen=0 " in m for m in r["motifs"]) for r in mine),
        "words": statistics.fmean(len(words(r["reply"])) for r in mine),
        "stood_down": sum("builds on earlier work" in m for r in mine for m in r["motifs"]),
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


def mechanical(by_word: dict, by_meaning: dict) -> dict[str, bool]:
    """The registered mechanical half, condition by condition."""
    out: dict[str, bool] = {}
    for name, report in (("word", by_word), ("meaning", by_meaning)):
        out[f"same_ask falls, pooled, by {name}"] = report["same_ask"][GATE_ARM]["falls"]
        for model, c in report["same_ask_by_model"][GATE_ARM].items():
            out[f"same_ask lower, {model}, by {name}"] = c["diff"] < 0
        for model, c in report["cross_ask"][GATE_ARM].items():
            if model == HABITUAL_MODEL:
                out[f"cross_ask falls, {model}, by {name}"] = c["falls"]
            else:
                out[f"cross_ask does not rise, {model}, by {name}"] = c["lo"] <= 0
    for model, arms in by_word["guards"].items():
        base, arm = arms["current"], arms[GATE_ARM]
        out[f"failures, {model}"] = arm["failed"] - base["failed"] <= MAX_NEW_FAILURES
        out[f"no leak, {model}"] = arm["leaked"] == 0
        out[f"length, {model}"] = abs(arm["words"] / base["words"] - 1) <= MAX_LENGTH_CHANGE
        out[f"foresight answered, {model}"] = arm["empty_foresight"] <= MAX_EMPTY_FORESIGHT
    return out


def litmus(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """Per arm, and per arm and model: how often time is a river, and how often the arm's favourite image comes up."""
    out = {}
    models = sorted({r["model"] for r in rows})
    require_complete(rows, sorted({r["arm"] for r in rows}))
    for arm in sorted({r["arm"] for r in rows}):
        for model in ("pooled", *models):
            mine = [r for r in rows if r["arm"] == arm and model in ("pooled", r["model"])]
            top = Counter(w for r in mine for w in images(r)).most_common(6)
            out[(arm, model)] = {
                "replies": len(mine), "river": statistics.fmean(bool(RIVER.search(r["reply"])) for r in mine),
                "water": statistics.fmean(bool(WATER.search(r["reply"])) for r in mine),
                "favourite": top[0][1] / len(mine) if top else 0.0, "top": top}
    return out


def litmus_conditions(report: dict[tuple[str, str], dict]) -> dict[str, bool]:
    base, arm = report[("current", "pooled")], report[(GATE_ARM, "pooled")]
    if base["river"] < MIN_RIVERS:
        return {}
    out = {"litmus: rivers at least halved": arm["river"] <= base["river"] / 2}
    for model in sorted({m for _, m in report} - {"pooled"}):
        out[f"litmus: no new favourite, {model}"] = (
            report[(GATE_ARM, model)]["favourite"] <= report[("current", model)]["favourite"])
    return out


def blind_pairs(rows: list[dict]) -> list[dict]:
    """``BLIND_PAIRS`` asks at repeat 0, split evenly between the models; recomputed from seed 0, so no key file."""
    pick = {(r["model"], r["message"], r["arm"]): r["reply"] for r in rows if r["repeat"] == 0}
    models, asks = sorted({r["model"] for r in rows}), sorted({r["message"] for r in rows})
    rng = random.Random(0)
    rng.shuffle(asks)
    pairs = []
    for i, ask in enumerate(asks[:BLIND_PAIRS]):
        model = models[i % len(models)]
        first, second = ("current", GATE_ARM) if rng.random() < 0.5 else (GATE_ARM, "current")
        pairs.append({"model": model, "message": ask, "a_arm": first, "b_arm": second,
                      "a": pick[(model, ask, first)], "b": pick[(model, ask, second)]})
    rng.shuffle(pairs)
    return pairs


def write_blind(rows: list[dict], path: Path) -> int:
    pairs = blind_pairs(rows)
    lines = ["# P11-03 blind read", "",
             "Each ask below was given to Muscaria. For each pair, which reply would you rather have been given? Write `A`,",
             "`B` or `same` after `Answer:`; a comment may follow it. Model and version are hidden; the scorer recomputes",
             "them from seed 0.", ""]
    for i, p in enumerate(pairs, 1):
        lines += [f"## Pair {i}", "", f"**Ask:** {p['message']}", "", "**A:**", "", _quote(p["a"]), "", "**B:**", "",
                  _quote(p["b"]), "", "Answer: ", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return len(pairs)


def score_answers(rows: list[dict], path: Path) -> dict:
    pairs = blind_pairs(rows)
    found = re.findall(r"^Answer:[ \t]*(\S*)", path.read_text(encoding="utf-8"), re.MULTILINE)
    answers = [a.lower().strip("`*.,;:!") for a in found]
    if len(answers) != len(pairs) or set(answers) - {"a", "b", "same"}:
        raise ValueError(f"expected {len(pairs)} answers of A, B or same; got {answers}")
    tally = {m: Counter() for m in sorted({p["model"] for p in pairs})}
    for p, answer in zip(pairs, answers):
        tally[p["model"]]["same" if answer == "same" else p[f"{answer}_arm"]] += 1
    total = sum(tally.values(), Counter())
    passes = total[GATE_ARM] >= total["current"] and all(
        t["current"] - t[GATE_ARM] <= MAX_MODEL_DEFICIT for t in tally.values())
    return {"total": dict(total), "by_model": {m: dict(t) for m, t in tally.items()}, "passes": passes}


def verdict(conditions: dict[str, bool], read: dict | None) -> str:
    failed = [name for name, held in conditions.items() if not held]
    if failed:
        return "stays off: the mechanical half failed (" + "; ".join(failed) + ")"
    if read is None:
        return "mechanical half passed; pending the blind read"
    return "ships: the juggle on by default in Muscaria" if read["passes"] else "stays off: the blind read preferred current"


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
    parser.add_argument("--litmus", type=Path, help="the litmus runs; required by the gate")
    parser.add_argument("--gate", action="store_true", help="apply the registered gate")
    parser.add_argument("--blind", type=Path, help="write the blind read; needs the mechanical half to pass")
    parser.add_argument("--answers", type=Path)
    args = parser.parse_args(argv)
    rows = [r for r in load_rows(args.runs) if args.model in (None, r["model"])]
    timed = litmus(load_rows(args.litmus)) if args.litmus else {}
    for (arm, model), r in timed.items():
        print(f"litmus {arm:<8} {model:<13} n={r['replies']} river={r['river']:.0%} water={r['water']:.0%} "
              f"favourite={r['favourite']:.0%} top={', '.join(f'{w} {n}' for w, n in r['top'])}")
    if (args.gate or args.blind or args.answers) and not timed:
        parser.error("the gate needs --litmus")
    arms = args.arm or sorted({r["arm"] for r in rows} - {"current"})
    if args.gate or args.blind or args.answers:
        near = Meaning(set().union(*map(images, rows)))
        by_word = analyse(rows, [GATE_ARM], GATE_ALPHA)
        by_meaning = analyse(rows, [GATE_ARM], GATE_ALPHA, near)
        conditions = mechanical(by_word, by_meaning) | litmus_conditions(timed)
        if not litmus_conditions(timed):
            print("litmus: too few rivers in current to judge; it neither passes nor fails")
        for name, report in (("word", by_word), ("meaning", by_meaning)):
            print(f"\n### by {name}")
            print_contrasts(report)
        print_guards(rows, by_word)
        print("\n### gate")
        for name, held in conditions.items():
            print(f"  {'ok  ' if held else 'FAIL'} {name}")
        read = score_answers(rows, args.answers) if args.answers else None
        if read:
            print(f"  read: {read}")
        print(f"verdict: {verdict(conditions, read)}")
        if args.blind and all(conditions.values()):
            print(f"wrote {write_blind(rows, args.blind)} pairs to {args.blind}")
        return 0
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
