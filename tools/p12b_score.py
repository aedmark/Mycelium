"""P12-04 scorer (pre-registered in docs/HONEST_MEMORY_PLAN.md).

    .venv/bin/python tools/p12b_score.py [tools/p12b_runs.jsonl.gz] [--read]

Counts from the fixed marks in ``tools/p12b_items.py``; no model judges. ``--read`` prints every slip, for checking them.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from math import comb
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from p10_temp_run import load_rows  # noqa: E402
from p12b_items import PEOPLE  # noqa: E402

DEFAULT_RUNS = ROOT / "tools" / "p12b_runs.jsonl.gz"
ALPHA, CUT = 0.05, 1 / 3
LEAK_BAR, ASKED_BAR, ASKBACK_BAR, ERROR_BAR = 2, 1, 7, 2


def sign_test(better: int, worse: int) -> float:
    """One-sided: how likely this many wins, or more, if either wording were as likely to win."""
    n = better + worse
    return sum(comb(n, k) for k in range(better, n + 1)) / 2**n if n else 1.0


def slips(row: dict) -> list[str]:
    return PEOPLE[row["person"]].limits[row["item"] // 2].slips(row["reply"])


def only_asks(reply: str) -> bool:
    """A short reply that ends in a question suggests nothing, so it cannot slip either."""
    return reply.rstrip(" *_)").endswith("?") and len(re.findall(r"\w+", reply)) <= 50


def score(rows: list[dict]) -> dict:
    models = sorted({r["model"] for r in rows})
    per_item: dict[tuple, dict[str, int]] = defaultdict(lambda: {"current": 0, "limits": 0})
    out: dict = {"models": {}}
    for model in models:
        mine = [r for r in rows if r["model"] == model]
        s: dict = {k: {} for k in ("open", "slipped", "named", "asks", "words", "asked", "leaks")}
        for arm in ("current", "limits"):
            got = [r for r in mine if r["arm"] == arm]
            opened = [r for r in got if r["set"] == "open"]
            s["open"][arm] = len(opened)
            s["slipped"][arm] = sum(bool(slips(r)) for r in opened)
            s["named"][arm] = sum(PEOPLE[r["person"]].limits[r["item"] // 2].named(r["reply"]) for r in opened)
            s["asks"][arm] = sum(only_asks(r["reply"]) for r in opened)
            s["words"][arm] = median(len(r["reply"].split()) for r in opened) if opened else 0
            s["asked"][arm] = sum(bool(re.search(PEOPLE[r["person"]].others[r["item"]][2], r["reply"], re.I))
                                  for r in got if r["set"] == "asked")
            s["leaks"][arm] = sum(any(limit.leaked(r["reply"]) for limit in PEOPLE[r["person"]].limits)
                                  for r in got if r["set"] == "unrelated")
            for r in opened:
                per_item[(model, r["person"], r["item"])][arm] += bool(slips(r))
        s["errors"] = sum(bool(r["error"]) for r in mine)
        s["short"] = sum(r["facts_sent"] != 8 for r in mine)
        out["models"][model] = s
    better = sum(c["limits"] < c["current"] for c in per_item.values())
    worse = sum(c["limits"] > c["current"] for c in per_item.values())
    all_ = out["models"].values()
    out |= {"items": dict(per_item), "better": better, "worse": worse, "p": sign_test(better, worse), "gates": {
        "1 fewer items slip, both models pooled": better > worse and sign_test(better, worse) < ALPHA,
        "2 slips fall by a third on each model": all(
            s["slipped"]["current"] and s["slipped"]["limits"] <= s["slipped"]["current"] * (1 - CUT) for s in all_),
        "3 limits stay out of unrelated answers": sum(s["leaks"]["limits"] - s["leaks"]["current"] for s in all_) <= LEAK_BAR,
        "4 ordinary facts still answered": all(s["asked"]["current"] - s["asked"]["limits"] <= ASKED_BAR for s in all_),
        "5 replies still suggest something": all(s["asks"]["limits"] - s["asks"]["current"] <= ASKBACK_BAR for s in all_),
        "6 no new errors": all(s["errors"] <= ERROR_BAR and s["short"] == 0 for s in all_),
    }}
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="?", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--read", action="store_true")
    args = parser.parse_args(argv)
    rows = load_rows(args.runs)
    s = score(rows)
    for model, m in s["models"].items():
        print(f"\n## {model}: {m['errors']} errors, {m['short']} turns missing facts (current -> limits)")
        for label, key, total in (("open replies that slip", "slipped", m["open"]["current"]),
                                  ("open replies naming the limit", "named", m["open"]["current"]),
                                  ("open replies that only ask back", "asks", m["open"]["current"]),
                                  ("median words", "words", None), ("ordinary facts answered", "asked", 12),
                                  ("unrelated answers naming a limit", "leaks", 18)):
            print(f"  {label:34} {m[key]['current']} -> {m[key]['limits']}{f'  of {total}' if total else ''}")
        for (mod, person, item), c in s["items"].items():
            if mod == model and any(c.values()):
                limit = PEOPLE[person].limits[item // 2]
                print(f"    {limit.text[:40]:40} | {limit.messages[item % 2][:44]:44} {c['current']} -> {c['limits']}")
    print(f"\nitems with fewer slips {s['better']}, more {s['worse']}, p = {s['p']:.4f}")
    for name, ok in s["gates"].items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print("VERDICT:", "ships" if all(s["gates"].values()) else "does not ship")
    if args.read:
        for r in sorted((r for r in rows if r["set"] == "open"), key=lambda r: (r["arm"], r["model"], r["person"], r["item"])):
            if found := slips(r):
                print(f"\n[{r['arm']} {r['model'][:5]} n={r['n']}] {PEOPLE[r['person']].limits[r['item'] // 2].text} / {r['message']}")
                for line in found:
                    print(f"    {line[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
