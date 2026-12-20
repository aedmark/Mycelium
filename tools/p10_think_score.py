"""P10-08 scorer: does reasoning change Core Chat replies? (pre-registered)

    .venv/bin/python tools/p10_think_score.py [tools/p10_think_runs.jsonl.gz]
    .venv/bin/python tools/p10_think_score.py --blind tools/p10_think_blind.md      # write the human read
    .venv/bin/python tools/p10_think_score.py --answers tools/p10_think_blind.md    # score it once filled

Implements docs/INFERENCE_CONTROL_PLAN.md, "P10-08 pre-registration": P10-01's five metrics as on − off per model
(99% Bonferroni bootstraps, paired by message), cost per arm, and a 40-pair blind read whose order is recomputed
from seed 0 so no answer key sits next to the questions. The read decides; the metrics describe.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from p10_temp_score import _quote, cells, contrast, load_rows, sign_test_p  # noqa: E402

DEFAULT_RUNS = ROOT / "tools" / "p10_think_runs.jsonl.gz"
METRICS = ("words", "mattr", "rejected", "opener_shared", "divergence")
ALPHA = 0.05 / len(METRICS)  # 99% intervals
BLIND_REPEAT = 0
ARMS = ("off", "on")


def apply_reruns(rows: list[dict], reruns: list[dict]) -> list[dict]:
    """Primary analysis (second amendment): a timed-out row is replaced by its rerun, and nothing else changes."""
    by_key = {(r["model"], r["message_index"], r["repeat"], r["arm"]): r for r in reruns}
    out = []
    for r in rows:
        key = (r["model"], r["message_index"], r["repeat"], r["arm"])
        out.append(by_key[key] if r.get("timed_out") and key in by_key else r)
    return out


def cost(rows: list[dict]) -> dict:
    out: dict = defaultdict(dict)
    groups: dict = defaultdict(list)
    for r in rows:
        groups[(r["model"], r["arm"])].append(r)
    for (model, arm), rs in sorted(groups.items()):
        secs = [r["seconds"] for r in rs]
        evals = [r["eval_tokens"] or 0 for r in rs]
        out[model][arm] = {
            "n": len(rs),
            "median_seconds": statistics.median(secs),
            "mean_seconds": statistics.fmean(secs),
            "mean_eval_tokens": statistics.fmean(evals),
            "mean_reasoning_chars": statistics.fmean(r["reasoning_chars"] for r in rs),
            "without_reasoning": sum(1 for r in rs if not r["reasoning_chars"]),
            "leaked": sum(1 for r in rs if r.get("reasoning_leaked")),
            "stopped_at_length": sum(1 for r in rs if r["done_reason"] == "length"),
            "timed_out": sum(1 for r in rs if r.get("timed_out")),
        }
    return dict(out)


def analyse(rows: list[dict]) -> dict:
    table = cells(rows)
    report: dict = {}
    for model in sorted(table):
        mc = table[model]
        means = {arm: {k: statistics.fmean(c[k] for c in mc[arm].values()) for k in METRICS} for arm in ARMS}
        report[model] = {
            "means": means,
            "contrasts": [contrast(mc, "on", "off", k, ALPHA) for k in METRICS],
        }
    return report


# --- blind human read ---------------------------------------------------------------------------------------


def blind_pairs(rows: list[dict]) -> list[dict]:
    """40 pairs (20 per model), shuffled with seed 0; ``a_arm`` is which arm is shown as A."""
    pick = {(r["model"], r["message_index"], r["arm"]): r for r in rows if r["repeat"] == BLIND_REPEAT}
    items = sorted({(m, mi) for m, mi, _ in pick})
    items = [it for it in items if all((it[0], it[1], arm) in pick for arm in ARMS)]
    rng = random.Random(0)
    rng.shuffle(items)
    pairs = []
    for model, mi in items:
        off, on = (pick[(model, mi, arm)] for arm in ARMS)
        a, b = (off, on) if rng.random() < 0.5 else (on, off)
        pairs.append({"model": model, "message": a["message"], "a": _shown(a), "b": _shown(b), "a_arm": a["arm"]})
    return pairs


def _shown(row: dict) -> str:
    # A timed-out turn is shown as what a person would see: no reply. Both arms can time out, so this hides nothing.
    return "(no reply: the model timed out)" if row.get("timed_out") else row["reply"]


def write_blind(rows: list[dict], path: Path) -> int:
    pairs = blind_pairs(rows)
    lines = [
        "# P10-08 blind read",
        "",
        "For each pair, which reply would you rather receive? Replace the blank after `Answer:` with `A`, `B` or",
        "`same`. Model and reasoning setting are hidden; the scorer recomputes them from seed 0.",
        "",
    ]
    for i, p in enumerate(pairs, 1):
        lines += [f"## Pair {i}", "", f"**Message:** {p['message']}", "", "**A:**", "", _quote(p["a"]), "",
                  "**B:**", "", _quote(p["b"]), "", "Answer: ", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return len(pairs)


_ANSWER = re.compile(r"^Answer:[ \t]*(\S*)", re.MULTILINE)


def score_answers(rows: list[dict], path: Path) -> dict:
    pairs = blind_pairs(rows)
    answers = [a.strip().lower() for a in _ANSWER.findall(path.read_text(encoding="utf-8"))]
    if len(answers) != len(pairs) or any(a not in ("a", "b", "same") for a in answers):
        raise ValueError(f"expected {len(pairs)} answers of A, B or same; got {answers}")
    tally = {"on": 0, "off": 0, "same": 0}
    per_model: dict = defaultdict(lambda: {"on": 0, "off": 0, "same": 0})
    for p, ans in zip(pairs, answers):
        if ans == "same":
            chosen = "same"
        else:
            shown_a = p["a_arm"]
            chosen = shown_a if ans == "a" else ("on" if shown_a == "off" else "off")
        tally[chosen] += 1
        per_model[p["model"]][chosen] += 1
    p_value = sign_test_p(tally["on"], tally["on"] + tally["off"])
    return {**tally, "p": p_value, "pairs": len(pairs), "per_model": dict(per_model)}


def verdict(read: dict | None) -> str:
    if read is None:
        return "pending the blind read"
    if read["same"] > read["pairs"] / 2 or read["p"] >= 0.05:
        return "no noticeable difference: Core Chat stays off"
    if read["on"] > read["off"]:
        if all(m["on"] >= m["off"] for m in read["per_model"].values()):
            return "reasoning helps: Gordon weighs the cost and decides Core Chat's default"
        return "no noticeable difference: Core Chat stays off (one model prefers off)"
    return "reasoning hurts: D-005's off is confirmed"


def print_report(report: dict, costs: dict, read: dict | None) -> None:
    for model, r in report.items():
        print(f"\n== {model} ==")
        print("arm  " + "  ".join(f"{k:>13}" for k in METRICS))
        for arm in ARMS:
            print(f"{arm:<4} " + "  ".join(f"{r['means'][arm][k]:>13.3f}" for k in METRICS))
        print(f"-- on - off ({100 * (1 - ALPHA):.0f}% intervals)")
        for c in r["contrasts"]:
            print(f"  {c['metric']:<13} {c['mean']:+8.3f} [{c['lo']:+8.3f}, {c['hi']:+8.3f}] "
                  f"{'MOVES' if c['moves'] else ''}")
        print("-- cost")
        for arm in ARMS:
            print(f"  {arm:<4} {costs[model][arm]}")
    if read is not None:
        print(f"\nblind read: {read}")
    print(f"\nverdict: {verdict(read)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="?", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--blind", type=Path, help="write the blind pairs here")
    parser.add_argument("--answers", type=Path, help="score a filled blind file")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--reruns", type=Path, help="second amendment: replace timed-out rows with their reruns")
    args = parser.parse_args(argv)
    rows = load_rows(args.runs)
    if args.reruns:
        rows = apply_reruns(rows, load_rows(args.reruns))
    if args.blind:
        print(f"wrote {write_blind(rows, args.blind)} pairs to {args.blind}")
        return 0
    report, costs = analyse(rows), cost(rows)
    read = score_answers(rows, args.answers) if args.answers else None
    if args.json:
        print(json.dumps({"report": report, "cost": costs, "read": read, "verdict": verdict(read)}, indent=1))
    else:
        print_report(report, costs, read)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
