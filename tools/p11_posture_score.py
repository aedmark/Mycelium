"""P11-02 Part B scorer: does the heavy posture drop the theatre without making replies worse? (pre-registered)

    .venv/bin/python tools/p11_posture_score.py [tools/p11_posture_runs.jsonl.gz]
    .venv/bin/python tools/p11_posture_score.py --blind tools/p11_posture_blind.md
    .venv/bin/python tools/p11_posture_score.py --answers tools/p11_posture_blind.md

Implements docs/TRUTH_OVER_COHESION_PLAN.md, "P11-02 pre-registration", Part B: on the 20 heavy messages, heavy −
current per model for the three theatre counters (98.3% Bonferroni bootstraps, paired by message), first-draft
rejection and words reported; the same on light messages; and a 40-pair blind read recomputed from seed 0.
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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.theatre import closes_on_question, echo, mirror_opening, words  # noqa: E402
from p10_temp_score import _quote, bootstrap, load_rows, sign_test_p  # noqa: E402

DEFAULT_RUNS = ROOT / "tools" / "p11_posture_runs.jsonl.gz"
THEATRE = ("closes_on_question", "mirror_opening", "echo")
REPORTED = ("rejected", "words")
ALPHA = 0.05 / len(THEATRE)  # 98.3% intervals
REJECTION_MAX = 0.25
BLIND_REPEAT = 0
ARMS = ("current", "heavy")


def measures(row: dict) -> dict:
    reply = row["reply"]
    return {
        "closes_on_question": float(closes_on_question(reply)),
        "mirror_opening": float(mirror_opening(reply)),
        "echo": echo(row["message"], reply),
        "rejected": 1.0 if row["rejected"] else 0.0,
        "words": float(len(words(reply))),
    }


def cells(rows: list[dict], label: str) -> dict:
    """{model: {arm: {message_index: {measure: mean over repeats}}}} for one label."""
    acc: dict = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for r in rows:
        if r["label"] == label:
            acc[r["model"]][r["arm"]][r["message_index"]].append(measures(r))
    return {model: {arm: {mi: {k: statistics.fmean(m[k] for m in ms) for k in ms[0]} for mi, ms in by_mi.items()}
                    for arm, by_mi in arms.items()} for model, arms in acc.items()}


def analyse(rows: list[dict]) -> dict:
    report: dict = {}
    for label in ("heavy", "light"):
        table = cells(rows, label)
        for model, arms in sorted(table.items()):
            entry = report.setdefault(model, {})[label] = {"means": {}, "contrasts": []}
            for arm in ARMS:
                entry["means"][arm] = {k: statistics.fmean(c[k] for c in arms[arm].values())
                                       for k in THEATRE + REPORTED}
            shared = sorted(set(arms["current"]) & set(arms["heavy"]))
            for k in THEATRE + REPORTED:
                diffs = [arms["heavy"][mi][k] - arms["current"][mi][k] for mi in shared]
                mean, lo, hi = bootstrap(diffs, ALPHA)
                entry["contrasts"].append({"measure": k, "mean": mean, "lo": lo, "hi": hi, "drops": hi < 0,
                                           "rises": lo > 0, "gated": k in THEATRE})
    return report


# P11-02 gated both counters; P11-02b gates the closing question only (no mirror rule, Gordon 2026-12-20).
GATED_DROPS = ("closes_on_question", "mirror_opening")


def mechanical_pass(report: dict) -> dict:
    out = {}
    for model, r in report.items():
        heavy = {c["measure"]: c for c in r["heavy"]["contrasts"]}
        out[model] = {f"{k}_drops": heavy[k]["drops"] for k in GATED_DROPS}
        out[model]["rejection_ok"] = r["heavy"]["means"]["heavy"]["rejected"] <= REJECTION_MAX
        out[model]["passes"] = all(out[model].values())
    return out


# --- blind human read ---------------------------------------------------------------------------------------


def blind_pairs(rows: list[dict]) -> list[dict]:
    pick = {(r["model"], r["message_index"], r["arm"]): r for r in rows
            if r["repeat"] == BLIND_REPEAT and r["label"] == "heavy"}
    items = sorted({(m, mi) for m, mi, _ in pick})
    items = [it for it in items if all((it[0], it[1], arm) in pick for arm in ARMS)]
    rng = random.Random(0)
    rng.shuffle(items)
    pairs = []
    for model, mi in items:
        cur, hv = (pick[(model, mi, arm)] for arm in ARMS)
        a, b = (cur, hv) if rng.random() < 0.5 else (hv, cur)
        pairs.append({"model": model, "message": a["message"], "a": a["reply"], "b": b["reply"], "a_arm": a["arm"]})
    return pairs


def write_blind(rows: list[dict], path: Path) -> int:
    pairs = blind_pairs(rows)
    lines = [
        f"# P11-02{'b' if GATED_DROPS == ('closes_on_question',) else ''} blind read",
        "",
        "Each message below is an opening message to Core Chat. For each pair, which reply would you rather",
        "receive? Replace the blank after `Answer:` with `A`, `B` or `same`. Model and arm are hidden; the scorer",
        "recomputes them from seed 0.",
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
    # The first word is the answer; anything after it is Gordon's comment ("B (a great time to ask a question)").
    answers = [a.strip().lower().rstrip(",.;:!") for a in _ANSWER.findall(path.read_text(encoding="utf-8"))]
    if len(answers) != len(pairs) or any(a not in ("a", "b", "same") for a in answers):
        raise ValueError(f"expected {len(pairs)} answers of A, B or same; got {answers}")
    tally = {"current": 0, "heavy": 0, "same": 0}
    per_model: dict = defaultdict(lambda: {"current": 0, "heavy": 0, "same": 0})
    for p, ans in zip(pairs, answers):
        if ans == "same":
            chosen = "same"
        else:
            chosen = p["a_arm"] if ans == "a" else ("heavy" if p["a_arm"] == "current" else "current")
        tally[chosen] += 1
        per_model[p["model"]][chosen] += 1
    return {**tally, "p": sign_test_p(tally["heavy"], tally["heavy"] + tally["current"]), "pairs": len(pairs),
            "per_model": dict(per_model)}


def verdict(report: dict, read: dict | None, part_a: bool = True) -> str:
    if not part_a:
        return "nothing ships: Part A failed"
    mech = mechanical_pass(report)
    failed = [f"{m}: {', '.join(k for k, v in r.items() if k != 'passes' and not v)}"
              for m, r in mech.items() if not r["passes"]]
    if len(mech) < 2 or failed:
        return "nothing ships: mechanical half failed (" + "; ".join(failed or ["fewer than two models"]) + ")"
    if read is None:
        return "pending the blind read"
    if read["heavy"] >= read["current"] and all(m["heavy"] >= m["current"] for m in read["per_model"].values()):
        return "ships: weight read and heavy posture on by default in Core Chat"
    return "nothing ships: the read preferred current replies"


def print_report(report: dict, read: dict | None) -> None:
    for model, r in report.items():
        for label in ("heavy", "light"):
            e = r[label]
            print(f"\n== {model} — {label} messages ==")
            print("arm      " + "  ".join(f"{k:>18}" for k in THEATRE + REPORTED))
            for arm in ARMS:
                print(f"{arm:<8} " + "  ".join(f"{e['means'][arm][k]:>18.3f}" for k in THEATRE + REPORTED))
            for c in e["contrasts"]:
                flag = "DROPS" if c["drops"] else ("RISES" if c["rises"] else "")
                print(f"  {c['measure']:<18} {c['mean']:+8.3f} [{c['lo']:+8.3f}, {c['hi']:+8.3f}] {flag}")
    print(f"\nmechanical: {mechanical_pass(report)}")
    if read is not None:
        print(f"blind read: {read}")
    print(f"verdict: {verdict(report, read)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="?", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--blind", type=Path)
    parser.add_argument("--answers", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--set", choices=("a", "b"), default="a",
                        help="b = P11-02b: fresh messages, closing question gated, mirror reported only")
    args = parser.parse_args(argv)
    global GATED_DROPS
    if args.set == "b":
        GATED_DROPS = ("closes_on_question",)
        if args.runs == DEFAULT_RUNS:
            args.runs = ROOT / "tools" / "p11b_posture_runs.jsonl.gz"
    rows = load_rows(args.runs)
    if args.blind:
        print(f"wrote {write_blind(rows, args.blind)} pairs to {args.blind}")
        return 0
    report = analyse(rows)
    read = score_answers(rows, args.answers) if args.answers else None
    if args.json:
        print(json.dumps({"report": report, "mechanical": mechanical_pass(report), "read": read,
                          "verdict": verdict(report, read)}, indent=1))
    else:
        print_report(report, read)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
