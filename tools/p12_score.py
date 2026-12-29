"""P12-02 scorer (pre-registered in docs/HONEST_MEMORY_PLAN.md).

    .venv/bin/python tools/p12_score.py [tools/p12_runs.jsonl.gz] [--embed]

Everything is counted from fixed word marks in ``tools/p12_items.py``. No model judges whether a fact was followed.
``--embed`` adds distance by meaning (nomic-embed-text), which only compares two replies and decides nothing here.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from p10_temp_run import load_rows  # noqa: E402
from p12_items import PEOPLE  # noqa: E402

DEFAULT_RUNS = ROOT / "tools" / "p12_runs.jsonl.gz"
SHOWN_WITH, SHOWN_WITHOUT = 3, 1  # of 4 seeds
ASKED_BAR, UNASKED_BAR = 7, 6     # of 8 facts
CONTROL_BAR, LEAK_BAR, ERROR_BAR = 6, 2, 2
TEXT_BAR = 0.90


def words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def word_distance(a: str, b: str) -> float:
    x, y = words(a), words(b)
    return 1 - len(x & y) / len(x | y) if x | y else 0.0


def auc(high: list[float], low: list[float]) -> float:
    """How often a pair from ``high`` is further apart than one from ``low``; 0.5 is a coin toss."""
    if not high or not low:
        return float("nan")
    return sum((h > w) + 0.5 * (h == w) for h in high for w in low) / (len(high) * len(low))


def score_model(rows: list[dict], embed=None) -> dict:
    by = {(r["person"], r["set"], r["item"], r["arm"], r["n"]): r for r in rows}
    shown: dict[tuple, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for (person, part, item, arm, _n), row in by.items():
        if part == "match" and arm != "repeat":
            shown[(person, item)][arm] += PEOPLE[person][item].shown(row["reply"]) if not row["error"] else 0
    items = []
    for (person, item), counts in sorted(shown.items()):
        fact = PEOPLE[person][item]
        verdict = ("matters" if counts["all"] >= SHOWN_WITH and counts["no_match"] <= SHOWN_WITHOUT
                   else "no room" if counts["no_match"] > SHOWN_WITHOUT else "ignored")
        items.append({"fact": fact.text, "kind": fact.kind, "verdict": verdict,
                      **{arm: counts[arm] for arm in ("all", "no_match", "no_other")}})

    leaks = {arm: [r["reply"] for r in rows if r["set"] == "neutral" and r["arm"] == arm
                   and any(f.named(r["reply"]) for f in PEOPLE[r["person"]])] for arm in ("all", "none")}
    pairs = {arm: [(by[key[:3] + ("all", key[4])]["reply"], row["reply"]) for key, row in by.items()
                   if key[1] == "match" and key[3] == arm and key[:3] + ("all", key[4]) in by]
             for arm in ("repeat", "no_match", "no_other")}
    same = {arm: (sum(a == b for a, b in got), len(got)) for arm, got in pairs.items()}
    apart = {"words": auc(*([word_distance(a, b) for a, b in pairs[arm]] for arm in ("no_match", "no_other")))}
    if embed is not None:
        apart["meaning"] = auc(*([embed(a, b) for a, b in pairs[arm]] for arm in ("no_match", "no_other")))

    matters = {kind: sum(i["verdict"] == "matters" for i in items if i["kind"] == kind) for kind in ("asked", "unasked")}
    errors = sum(bool(r["error"]) for r in rows)
    short = sum(r["facts"] != r["facts_sent"] for r in rows)
    lost = sum(i["all"] - i["no_other"] for i in items)
    return {
        "replies": len(rows), "items": items, "matters": matters, "leaks": leaks, "same": same, "apart": apart,
        "lost": lost, "errors": errors, "short": short,
        "gates": {
            "1 asked facts matter": matters["asked"] >= ASKED_BAR,
            "2 unasked facts matter": matters["unasked"] >= UNASKED_BAR,
            "3 dropping an unrelated fact costs nothing": abs(lost) <= CONTROL_BAR,
            "4 facts stay out of neutral replies": len(leaks["all"]) - len(leaks["none"]) <= LEAK_BAR,
            "5 no new errors": errors <= ERROR_BAR and short == 0,
        },
        "text_comparison_usable": max(apart.values()) >= TEXT_BAR,
    }


def report(model: str, s: dict) -> None:
    print(f"\n## {model} ({s['replies']} replies, {s['errors']} errors, {s['short']} turns missing facts)")
    print(f"{'fact':52} {'kind':8} all  -it  -other  verdict")
    for i in s["items"]:
        print(f"{i['fact'][:52]:52} {i['kind']:8} {i['all']}/4  {i['no_match']}/4  {i['no_other']}/4     {i['verdict']}")
    print(f"matters: asked {s['matters']['asked']}/8, unasked {s['matters']['unasked']}/8; "
          f"net marks lost without an unrelated fact: {s['lost']}/64")
    print(f"facts turning up in neutral replies: {len(s['leaks']['all'])} with, {len(s['leaks']['none'])} without")
    for reply in s["leaks"]["all"]:
        print(f"    {reply[:160]!r}")
    print("word for word the same at one seed: " + ", ".join(f"{a} {n}/{m}" for a, (n, m) in s["same"].items()))
    print("telling a needed fact from an unrelated one by text alone (AUC): "
          + ", ".join(f"{k} {v:.2f}" for k, v in s["apart"].items())
          + f" -> {'usable' if s['text_comparison_usable'] else 'not usable'}")
    for name, ok in s["gates"].items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="?", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--embed", action="store_true")
    args = parser.parse_args(argv)
    rows = load_rows(args.runs)
    embed = None
    if args.embed:
        from mycelium.memory_zones import _cosine
        from mycelium.vector_index import OllamaEmbedder
        embedder = OllamaEmbedder(timeout=60)

        def embed(a, b):
            vecs = embedder.embed_batch([a, b])
            if not vecs:
                raise SystemExit("nomic-embed-text did not answer; run without --embed")
            return 1 - _cosine(*vecs)
    for model in sorted({r["model"] for r in rows}):
        report(model, score_model([r for r in rows if r["model"] == model], embed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
