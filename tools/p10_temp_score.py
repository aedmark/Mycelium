"""P10-01 scorer: does Core Chat's temperature band change replies? (pre-registered)

    .venv/bin/python tools/p10_temp_score.py [tools/p10_temp_runs.jsonl.gz]
    .venv/bin/python tools/p10_temp_score.py --blind tools/p10_temp_blind.md      # write the human read
    .venv/bin/python tools/p10_temp_score.py --answers tools/p10_temp_blind.md    # score it once filled

Implements docs/INFERENCE_CONTROL_PLAN.md, "P10-01 pre-registration", with no choices left to the analyst:
five metrics, three contrasts paired by message, Bonferroni percentile bootstraps (2,000 resamples, seed 0),
and the blind pair order recomputed from seed 0 so no answer key sits next to the questions.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import re
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mycelium.composer import _opener_key  # noqa: E402  (the validator's own opener normalisation)

DEFAULT_RUNS = ROOT / "tools" / "p10_temp_runs.jsonl.gz"
BASE = 0.7
BAND_CONTRASTS = ((0.6, 0.7), (0.5, 0.7))
RANGE_CONTRAST = (0.3, 0.9)
METRICS = ("words", "mattr", "rejected", "opener_shared", "divergence")
BAND_ALPHA = 0.05 / (len(BAND_CONTRASTS) * len(METRICS))  # 99.5% intervals
RANGE_ALPHA = 0.05 / len(METRICS)  # 99% intervals
BOOTSTRAPS = 2000
MATTR_WINDOW = 25
BLIND_ARMS = (0.5, 0.7)
BLIND_REPEAT = 0

_WORD = re.compile(r"[a-z0-9']+")


def words(text: str) -> list[str]:
    return _WORD.findall(text.casefold())


def mattr(tokens: list[str], window: int = MATTR_WINDOW) -> float:
    """Moving-average type-token ratio; plain TTR when the reply is shorter than the window."""
    if not tokens:
        return 0.0
    if len(tokens) <= window:
        return len(set(tokens)) / len(tokens)
    ratios = [len(set(tokens[i:i + window])) / window for i in range(len(tokens) - window + 1)]
    return sum(ratios) / len(ratios)


def bigram_divergence(texts: list[str]) -> float:
    """Mean pairwise 1 − Jaccard over word-bigram sets: 0 when every reply is the same."""
    grams = []
    for text in texts:
        toks = words(text)
        grams.append({(a, b) for a, b in zip(toks, toks[1:])})
    pairs = list(combinations(grams, 2))
    if not pairs:
        return 0.0
    total = 0.0
    for a, b in pairs:
        union = a | b
        total += 0.0 if not union else 1.0 - len(a & b) / len(union)
    return total / len(pairs)


def load_rows(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def cells(rows: list[dict]) -> dict:
    """{model: {arm: {message_index: {metric: value}}}}, repeats averaged within a message."""
    shared: dict[tuple, bool] = {}
    by_set: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by_set[(r["model"], r["arm"], r["repeat"])].append(r)
    for group in by_set.values():
        keys = {r["message_index"]: _opener_key(r["reply"]) for r in group}
        for r in group:
            k = keys[r["message_index"]]
            shared[(r["model"], r["arm"], r["repeat"], r["message_index"])] = bool(k) and any(
                other == k for mi, other in keys.items() if mi != r["message_index"]
            )

    per_reply: dict[tuple, list[dict]] = defaultdict(list)
    replies: dict[tuple, list[str]] = defaultdict(list)
    for r in rows:
        toks = words(r["reply"])
        key = (r["model"], r["arm"], r["message_index"])
        per_reply[key].append({
            "words": float(len(toks)),
            "mattr": mattr(toks),
            "rejected": 1.0 if r["rejected"] else 0.0,
            "opener_shared": 1.0 if shared[(r["model"], r["arm"], r["repeat"], r["message_index"])] else 0.0,
        })
        replies[key].append(r["reply"])

    out: dict = defaultdict(lambda: defaultdict(dict))
    for (model, arm, mi), ms in per_reply.items():
        cell = {k: sum(m[k] for m in ms) / len(ms) for k in ms[0]}
        cell["divergence"] = bigram_divergence(replies[(model, arm, mi)])
        out[model][arm][mi] = cell
    return out


def bootstrap(diffs: list[float], alpha: float, seed: int = 0, n: int = BOOTSTRAPS) -> tuple[float, float, float]:
    """Mean and percentile interval of the mean, resampling messages."""
    rng = random.Random(seed)
    k = len(diffs)
    means = sorted(sum(diffs[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    lo = means[max(0, int(math.floor(n * alpha / 2)))]
    hi = means[min(n - 1, int(math.ceil(n * (1 - alpha / 2))) - 1)]
    return sum(diffs) / k, lo, hi


def contrast(model_cells: dict, arm: float, base: float, metric: str, alpha: float) -> dict:
    messages = sorted(set(model_cells[arm]) & set(model_cells[base]))
    diffs = [model_cells[arm][m][metric] - model_cells[base][m][metric] for m in messages]
    mean, lo, hi = bootstrap(diffs, alpha)
    return {"arm": arm, "base": base, "metric": metric, "mean": mean, "lo": lo, "hi": hi,
            "moves": lo > 0 or hi < 0, "n": len(diffs)}


def analyse(rows: list[dict]) -> dict:
    table = cells(rows)
    report: dict = {}
    for model in sorted(table):
        mc = table[model]
        arms = sorted(mc)
        means = {arm: {k: sum(c[k] for c in mc[arm].values()) / len(mc[arm]) for k in METRICS} for arm in arms}
        band = [contrast(mc, a, b, k, BAND_ALPHA) for a, b in BAND_CONTRASTS for k in METRICS]
        rng = [contrast(mc, *RANGE_CONTRAST, k, RANGE_ALPHA) for k in METRICS]
        report[model] = {
            "means": means,
            "band": band,
            "range": rng,
            "band_moves": any(c["moves"] for c in band),
            "range_moves_rejected": any(c["moves"] for c in rng if c["metric"] == "rejected"),
        }
    return report


def verdict(report: dict, read_noticeable: bool | None) -> dict:
    models = list(report)
    two = len(models) >= 2
    mech = two and all(report[m]["band_moves"] for m in models)
    if not mech:
        band = "fails (mechanical half)"
    elif read_noticeable is None:
        band = "pending the blind read"
    else:
        band = "does something" if read_noticeable else "fails (not noticeable)"
    p1004 = two and all(report[m]["range_moves_rejected"] for m in models)
    return {"band": band, "p10_04": "proceeds" if p1004 else "cut"}


# --- blind human read ---------------------------------------------------------------------------------------


def blind_pairs(rows: list[dict]) -> list[dict]:
    """40 pairs (20 per model), shuffled with seed 0; ``a_arm`` is which temperature is shown as A."""
    pick = {(r["model"], r["message_index"], r["arm"]): r for r in rows if r["repeat"] == BLIND_REPEAT}
    items = sorted({(m, mi) for m, mi, arm in pick if arm in BLIND_ARMS})
    items = [it for it in items if all((it[0], it[1], arm) in pick for arm in BLIND_ARMS)]
    rng = random.Random(0)
    rng.shuffle(items)
    pairs = []
    for model, mi in items:
        low, high = (pick[(model, mi, arm)] for arm in BLIND_ARMS)
        a, b = (low, high) if rng.random() < 0.5 else (high, low)
        pairs.append({"model": model, "message": a["message"], "a": a["reply"], "b": b["reply"],
                      "a_arm": a["arm"]})
    return pairs


def write_blind(rows: list[dict], path: Path) -> int:
    pairs = blind_pairs(rows)
    lines = [
        "# P10-01 blind read",
        "",
        "For each pair, which reply would you rather receive? Replace the blank after `Answer:` with `A`, `B` or",
        "`same`. Model and temperature are hidden; the scorer recomputes them from seed 0.",
        "",
    ]
    for i, p in enumerate(pairs, 1):
        lines += [f"## Pair {i}", "", f"**Message:** {p['message']}", "", "**A:**", "", _quote(p["a"]), "",
                  "**B:**", "", _quote(p["b"]), "", "Answer: ", ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return len(pairs)


def _quote(text: str) -> str:
    return "\n".join("> " + line if line else ">" for line in (text or "(empty)").splitlines())


_ANSWER = re.compile(r"^Answer:[ \t]*(\S*)", re.MULTILINE)


def sign_test_p(k: int, n: int) -> float:
    """Exact two-sided binomial test at p = 0.5."""
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def score_answers(rows: list[dict], path: Path) -> dict:
    pairs = blind_pairs(rows)
    answers = [a.strip().lower() for a in _ANSWER.findall(path.read_text(encoding="utf-8"))]
    if len(answers) != len(pairs) or any(a not in ("a", "b", "same") for a in answers):
        raise ValueError(f"expected {len(pairs)} answers of A, B or same; got {answers}")
    prefer_low = prefer_high = same = 0
    per_model: dict = defaultdict(lambda: [0, 0, 0])
    for p, ans in zip(pairs, answers):
        if ans == "same":
            same += 1
            per_model[p["model"]][2] += 1
            continue
        chosen_arm = p["a_arm"] if ans == "a" else (BLIND_ARMS[1] if p["a_arm"] == BLIND_ARMS[0] else BLIND_ARMS[0])
        if chosen_arm == BLIND_ARMS[0]:
            prefer_low += 1
            per_model[p["model"]][0] += 1
        else:
            prefer_high += 1
            per_model[p["model"]][1] += 1
    n = prefer_low + prefer_high
    p_value = sign_test_p(prefer_low, n)
    noticeable = same <= len(pairs) / 2 and p_value < 0.05
    return {"prefer_0.5": prefer_low, "prefer_0.7": prefer_high, "same": same, "p": p_value,
            "noticeable": noticeable, "per_model": {m: v for m, v in per_model.items()}}


# --- report -------------------------------------------------------------------------------------------------


def print_report(report: dict, read: dict | None) -> None:
    for model, r in report.items():
        print(f"\n== {model} ==")
        print("arm   " + "  ".join(f"{k:>13}" for k in METRICS))
        for arm, m in sorted(r["means"].items()):
            print(f"{arm:<5} " + "  ".join(f"{m[k]:>13.3f}" for k in METRICS))
        for label, rows, alpha in (("band", r["band"], BAND_ALPHA), ("range", r["range"], RANGE_ALPHA)):
            print(f"-- {label} contrasts ({100 * (1 - alpha):.1f}% intervals)")
            for c in rows:
                flag = "MOVES" if c["moves"] else ""
                print(f"  {c['arm']}-{c['base']} {c['metric']:<13} {c['mean']:+8.3f} "
                      f"[{c['lo']:+8.3f}, {c['hi']:+8.3f}] {flag}")
    if read is not None:
        print(f"\nblind read: {read}")
    print(f"\nverdict: {verdict(report, None if read is None else read['noticeable'])}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="?", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--blind", type=Path, help="write the blind pairs here")
    parser.add_argument("--answers", type=Path, help="score a filled blind file")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    rows = load_rows(args.runs)
    if args.blind:
        print(f"wrote {write_blind(rows, args.blind)} pairs to {args.blind}")
        return 0
    report = analyse(rows)
    read = score_answers(rows, args.answers) if args.answers else None
    if args.json:
        print(json.dumps({"report": report, "read": read, "verdict": verdict(report, read and read["noticeable"])},
                         indent=1, default=str))
    else:
        print_report(report, read)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
