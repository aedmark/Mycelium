"""P10-02 scorer: does a logprob score over a patch's new_text predict a failed /test? (pre-registered)

    .venv/bin/python tools/p10_score.py [tools/p10_runs.jsonl.gz]

Implements the rules in docs/INFERENCE_CONTROL_PLAN.md, "P10-02 pre-registration", without choices left to
the analyst: scores and baselines, development AUROC, automatic score choice, Youden cut capped at a 50%
flag rate, and the held-out gate with a 2,000-resample bootstrap (seed 0).
"""

from __future__ import annotations

import gzip
import json
import math
import random
import re
import sys
from pathlib import Path

DEFAULT_RUNS = Path(__file__).resolve().parent / "p10_runs.jsonl.gz"
SCORES = ("neg_mean_lp", "neg_min_lp", "surprise_rate", "entropy")
BASELINES = ("neg_mean_lp_all", "length")
SURPRISE_LP = -2.0
MAX_FLAG_RATE = 0.5
GATE_AUROC = 0.70
MIN_CLASS = 4
BOOTSTRAPS = 2000

_KEY = re.compile(r'"new_text"\s*:\s*"')


def new_text_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of every ``new_text`` string value (contents only, quotes excluded) in raw JSON."""
    spans = []
    for match in _KEY.finditer(text):
        start = i = match.end()
        while i < len(text):
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == '"':
                break
            i += 1
        spans.append((start, min(i, len(text))))
    return spans


def span_token_indices(tokens: list[str], spans: list[tuple[int, int]]) -> list[int]:
    """Tokens with more than half their characters inside a span (a token straddling the opening quote is out)."""
    picked, pos = [], 0
    for idx, tok in enumerate(tokens):
        a, b = pos, pos + len(tok)
        pos = b
        if b == a:
            continue
        inside = sum(max(0, min(b, e) - max(a, s)) for s, e in spans)
        if inside * 2 > b - a:
            picked.append(idx)
    return picked


def _entropy(top: list[list]) -> float:
    if not top:
        return 0.0
    probs = [math.exp(lp) for _, lp in top]
    total = sum(probs)
    return -sum((p / total) * math.log(p / total) for p in probs if p > 0)


def score_row(row: dict) -> dict | None:
    """Scores for one run, or None when there are no span tokens to score."""
    tokens = row.get("tokens") or []
    if not tokens:
        return None
    text = "".join(t[0] for t in tokens)
    idx = span_token_indices([t[0] for t in tokens], new_text_spans(text))
    if not idx:
        return None
    lps = [tokens[i][1] for i in idx]
    return {
        "neg_mean_lp": -sum(lps) / len(lps),
        "neg_min_lp": -min(lps),
        "surprise_rate": sum(lp < SURPRISE_LP for lp in lps) / len(lps),
        "entropy": sum(_entropy(tokens[i][2]) for i in idx) / len(idx),
        "neg_mean_lp_all": -sum(t[1] for t in tokens) / len(tokens),
        "length": float(sum(e - s for s, e in new_text_spans(text))),
        "span_tokens": len(idx),
    }


def auroc(scores: list[float], fails: list[bool]) -> float | None:
    """P(score of a random failure > score of a random pass), ties counted half. None if a class is empty."""
    pos = [s for s, f in zip(scores, fails) if f]
    neg = [s for s, f in zip(scores, fails) if not f]
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def bootstrap_ci(scores: list[float], fails: list[bool], n: int = BOOTSTRAPS, seed: int = 0) -> tuple[float, float] | None:
    rng = random.Random(seed)
    k = len(scores)
    values = []
    for _ in range(n):
        pick = [rng.randrange(k) for _ in range(k)]
        a = auroc([scores[i] for i in pick], [fails[i] for i in pick])
        if a is not None:
            values.append(a)
    if not values:
        return None
    values.sort()
    return values[int(0.025 * len(values))], values[min(len(values) - 1, int(0.975 * len(values)))]


def youden_cut(scores: list[float], fails: list[bool], max_flag: float = MAX_FLAG_RATE) -> float | None:
    """Cut (flag when score >= cut) maximising sensitivity + specificity - 1, flagging at most max_flag of rows."""
    n_pos = sum(fails)
    n_neg = len(fails) - n_pos
    if not n_pos or not n_neg:
        return None
    best, best_j = None, -2.0
    for cut in sorted(set(scores)):
        flagged = [s >= cut for s in scores]
        if sum(flagged) / len(scores) > max_flag:
            continue
        tp = sum(f and g for f, g in zip(flagged, fails))
        fp = sum(f and not g for f, g in zip(flagged, fails))
        j = tp / n_pos - fp / n_neg
        if j > best_j:
            best, best_j = cut, j
    return best


def read_rows(path: Path) -> list[dict]:
    """Rows from a .jsonl or .jsonl.gz run file."""
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load(path: Path) -> list[dict]:
    rows = read_rows(path)
    out = []
    for row in rows:
        if row.get("label") not in ("pass", "fail"):
            continue
        scored = score_row(row)
        if scored is None:
            continue
        out.append({**row, **scored, "fail": row["label"] == "fail"})
    return out


def analyse(rows: list[dict]) -> dict:
    models = sorted({r["model"] for r in rows})
    report: dict = {"models": models, "dev": {}, "heldout": {}}
    for model in models:
        dev = [r for r in rows if r["model"] == model and r["split"] == "dev"]
        report["dev"][model] = {
            "n": len(dev),
            "fails": sum(r["fail"] for r in dev),
            "auroc": {s: auroc([r[s] for r in dev], [r["fail"] for r in dev]) for s in SCORES + BASELINES},
        }

    def mean_auroc(score: str) -> float:
        vals = [report["dev"][m]["auroc"][score] for m in models]
        return sum(v for v in vals if v is not None) / len(vals) if all(v is not None for v in vals) else -1.0

    chosen = max(SCORES, key=mean_auroc)
    report["chosen"] = chosen
    verdicts = {}
    for model in models:
        dev = [r for r in rows if r["model"] == model and r["split"] == "dev"]
        held = [r for r in rows if r["model"] == model and r["split"] == "heldout"]
        cut = youden_cut([r[chosen] for r in dev], [r["fail"] for r in dev])
        fails = [r["fail"] for r in held]
        n_fail, n_pass = sum(fails), len(fails) - sum(fails)
        entry: dict = {"n": len(held), "fails": n_fail, "cut": cut}
        if n_fail < MIN_CLASS or n_pass < MIN_CLASS or cut is None:
            entry["verdict"] = "inconclusive"
        else:
            scores = [r[chosen] for r in held]
            a = auroc(scores, fails)
            ci = bootstrap_ci(scores, fails)
            base = auroc([r["length"] for r in held], fails)
            flagged = [s >= cut for s in scores]
            tp = sum(f and g for f, g in zip(flagged, fails))
            entry.update(
                auroc=a, ci=ci, length_auroc=base,
                flag_rate=sum(flagged) / len(held),
                precision=tp / sum(flagged) if any(flagged) else None,
                recall=tp / n_fail,
            )
            ok = (a >= GATE_AUROC and ci is not None and ci[0] > 0.5 and a > base
                  and entry["flag_rate"] <= MAX_FLAG_RATE)
            entry["verdict"] = "met" if ok else "not met"
        verdicts[model] = entry
    report["heldout"] = verdicts
    states = {v["verdict"] for v in verdicts.values()}
    report["gate"] = "met" if states == {"met"} else ("not met" if "not met" in states else "inconclusive")
    return report


def _f(x) -> str:
    return "  -  " if x is None else f"{x:.3f}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else DEFAULT_RUNS
    raw = read_rows(path)
    print("Outcomes by model (all rows):")
    for model in sorted({r["model"] for r in raw}):
        counts: dict[str, int] = {}
        for r in raw:
            if r["model"] == model:
                counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
        print(f"  {model}: {counts}")
    rows = load(path)
    report = analyse(rows)
    print("\nDevelopment AUROC (higher = score ranks failures above passes):")
    print("  " + "model".ljust(14) + "".join(s.rjust(16) for s in SCORES + BASELINES) + "   n  fails")
    for m in report["models"]:
        dev = report["dev"][m]
        print("  " + m.ljust(14) + "".join(_f(dev["auroc"][s]).rjust(16) for s in SCORES + BASELINES)
              + f"  {dev['n']:2d}  {dev['fails']:3d}")
    print(f"\nChosen on development data: {report['chosen']}")
    print("\nHeld-out (evaluated once):")
    for m, v in report["heldout"].items():
        extra = ""
        if "auroc" in v:
            extra = (f" auroc={_f(v['auroc'])} ci=({_f(v['ci'][0])}, {_f(v['ci'][1])}) length_auroc={_f(v['length_auroc'])}"
                     f" flag_rate={_f(v['flag_rate'])} precision={_f(v['precision'])} recall={_f(v['recall'])}")
        print(f"  {m}: n={v['n']} fails={v['fails']} cut={_f(v['cut'])}{extra} -> {v['verdict']}")
    print(f"\nGate: {report['gate']}")
    unscored = sum(1 for r in raw if r.get("label") in ("pass", "fail")) - len(rows)
    print(f"Labelled rows with no new_text tokens to score (excluded): {unscored}")
    print("\nSecondary, staged patches only (pass vs rolled back), all splits, chosen score:")
    for m in report["models"]:
        staged = [r for r in rows if r["model"] == m and r["outcome"] in ("pass", "rolled_back")]
        a = auroc([r[report["chosen"]] for r in staged], [r["fail"] for r in staged])
        print(f"  {m}: n={len(staged)} rolled_back={sum(r['fail'] for r in staged)} auroc={_f(a)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
