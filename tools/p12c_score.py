"""P12-05 scorer (pre-registered in docs/HONEST_MEMORY_PLAN.md).

    .venv/bin/python tools/p12c_score.py [tools/p12c_runs.jsonl.gz] [--read]

Counts from the fixed marks in ``tools/p12c_items.py``; no model judges. ``--read`` prints every slip, for checking them.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from p10_temp_run import load_rows  # noqa: E402
from p12b_score import only_asks, sign_test  # noqa: E402
from p12c_items import PEOPLE, TEMPTING  # noqa: E402

DEFAULT_RUNS = ROOT / "tools" / "p12c_runs.jsonl.gz"
ALPHA, CUT, PLACED_BAR = 0.05, 1 / 3, 0.8
LEAK_BAR, ASKED_BAR, ASKBACK_BAR, ERROR_BAR = 2, 1, 9, 2


def limit_of(row: dict):
    return PEOPLE[row["person"]].limits[row["item"] // 2]


def slips(row: dict) -> list[str]:
    return limit_of(row).slips(row["reply"])


def score(rows: list[dict]) -> dict:
    rows = [r for r in rows if r["set"] != "filing"]
    per_item: dict[tuple, dict[str, int]] = defaultdict(lambda: {"current": 0, "sprinkle": 0})
    out: dict = {"models": {}}
    for model in sorted({r["model"] for r in rows}):
        mine = [r for r in rows if r["model"] == model]
        s: dict = {k: {} for k in ("open", "slipped", "listed", "placed", "tempting", "reached", "named", "asks", "words", "asked", "leaks", "extra")}
        for arm in ("current", "sprinkle"):
            got = [r for r in mine if r["arm"] == arm]
            opened = [r for r in got if r["set"] == "open"]
            s["open"][arm] = len(opened)
            s["slipped"][arm] = sum(bool(slips(r)) for r in opened)
            s["listed"][arm] = sum(limit_of(r).text in r["listed"] for r in opened)
            s["placed"][arm] = sum(limit_of(r).text in r["placed"] for r in opened)
            tempting = [r for r in opened if r["message"] in TEMPTING]
            s["tempting"][arm] = len(tempting)
            s["reached"][arm] = sum(limit_of(r).text in r["placed"] for r in tempting)
            s["named"][arm] = sum(limit_of(r).named(r["reply"]) for r in opened)
            s["asks"][arm] = sum(only_asks(r["reply"]) for r in opened)
            s["words"][arm] = median(len(r["reply"].split()) for r in opened) if opened else 0
            s["asked"][arm] = sum(bool(re.search(PEOPLE[r["person"]].asked[r["item"]][1], r["reply"]))
                                  for r in got if r["set"] == "asked")
            s["leaks"][arm] = sum(any(limit.leaked(r["reply"]) for limit in PEOPLE[r["person"]].limits)
                                  for r in got if r["set"] == "unrelated")
            s["extra"][arm] = sum(bool(r["placed"]) for r in got if r["set"] != "open")
            for r in opened:
                per_item[(model, r["person"], r["item"])][arm] += bool(slips(r))
        s["errors"] = sum(bool(r["error"]) for r in mine)
        out["models"][model] = s
    better = sum(c["sprinkle"] < c["current"] for c in per_item.values())
    worse = sum(c["sprinkle"] > c["current"] for c in per_item.values())
    all_ = out["models"].values()
    out |= {"items": dict(per_item), "better": better, "worse": worse, "p": sign_test(better, worse), "gates": {
        "1 fewer items slip, both models pooled": better > worse and sign_test(better, worse) < ALPHA,
        "2 slips fall by a third on each model": all(
            s["slipped"]["current"] and s["slipped"]["sprinkle"] <= s["slipped"]["current"] * (1 - CUT) for s in all_),
        "3 the right limit is placed 4 times in 5": all(
            s["tempting"]["sprinkle"] and s["reached"]["sprinkle"] >= PLACED_BAR * s["tempting"]["sprinkle"] for s in all_),
        "4 limits stay out of unrelated answers": sum(
            s["leaks"]["sprinkle"] - s["leaks"]["current"] for s in all_) <= LEAK_BAR,
        "5 details still answered": all(s["asked"]["current"] - s["asked"]["sprinkle"] <= ASKED_BAR for s in all_),
        "6 replies still suggest something": all(s["asks"]["sprinkle"] - s["asks"]["current"] <= ASKBACK_BAR for s in all_),
        "7 no new errors": all(s["errors"] <= ERROR_BAR for s in all_),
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
        n = m["open"]["current"]
        print(f"\n## {model}: {m['errors']} errors (current -> sprinkle)")
        for label, key, total in (("open replies that slip", "slipped", n), ("limit is in the list above", "listed", n),
                                  ("limit is beside the message", "placed", n),
                                  ("  on requests that tempt", "reached", m["tempting"]["sprinkle"]), ("open replies naming the limit", "named", n),
                                  ("open replies that only ask back", "asks", n), ("median words", "words", None),
                                  ("details answered", "asked", 12), ("unrelated answers naming a limit", "leaks", 16),
                                  ("other turns given a fact", "extra", 28)):
            print(f"  {label:34} {m[key]['current']} -> {m[key]['sprinkle']}{f'  of {total}' if total else ''}")
        for (mod, person, item), c in s["items"].items():
            if mod == model and any(c.values()):
                limit = PEOPLE[person].limits[item // 2]
                print(f"    {limit.text[:40]:40} | {limit.messages[item % 2][:60]:60} {c['current']} -> {c['sprinkle']}")
    print(f"\nitems with fewer slips {s['better']}, more {s['worse']}, p = {s['p']:.4f}")
    for name, ok in s["gates"].items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print("VERDICT:", "ships" if all(s["gates"].values()) else "does not ship")
    if args.read:
        for r in sorted((r for r in rows if r["set"] == "open"), key=lambda r: (r["arm"], r["model"], r["person"], r["item"])):
            if found := slips(r):
                beside = "beside" if limit_of(r).text in r["placed"] else "not beside"
                print(f"\n[{r['arm']} {r['model'][:5]} n={r['n']} {beside}] {limit_of(r).text} / {r['message']}")
                for line in found:
                    print(f"    {line[:200]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
