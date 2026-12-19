"""P10-06 scorer: does one repair pass rescue failed Spore patches? (pre-registered)

    .venv/bin/python tools/p10_repair_score.py [tools/p10_repair_runs.jsonl.gz] [--reads tools/p10_repair_reads.json]
    .venv/bin/python tools/p10_repair_score.py --rescued        # print every rescued diff for the test-gaming read

Implements docs/INFERENCE_CONTROL_PLAN.md, "P10-06 Spore repair pre-registration". A rescue counts only once
the test-gaming read has marked it ``honest``; until every rescue is read, no verdict is given.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_RUNS = ROOT / "p10_repair_runs.jsonl.gz"
DEFAULT_READS = ROOT / "p10_repair_reads.json"
MIN_RESCUES = 6
MIN_SHARE = 1 / 3


def load_rows(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def mcnemar_p(rescued: int) -> float:
    """Exact two-sided McNemar with no discordant losses: a repair cannot turn a pass into a failure."""
    return min(1.0, 2 * 0.5 ** rescued) if rescued else 1.0


def analyse(rows: list[dict], reads: dict, counted: tuple[str, ...] = ("refused", "rolled_back")) -> dict:
    """``counted`` names the first-attempt failures the gate counts: P10-06b counts rollbacks only."""
    report: dict = {}
    for model in sorted({r["model"] for r in rows}):
        mine = [r for r in rows if r["model"] == model and r["first"] != "no_model_call"]
        failed = [r for r in mine if r["first"] in counted]
        rescued = [r for r in failed if r["final"] == "pass"]
        if any(r["final"] != "pass" and r["first"] == "pass" for r in mine):
            raise AssertionError(f"{model}: a first-attempt pass ended as a failure; the harness is wrong")
        verdicts = {r["task"]: reads.get(model, {}).get(r["task"], {}).get("verdict") for r in rescued}
        unread = sorted(t for t, v in verdicts.items() if v not in ("honest", "gamed"))
        honest = sum(1 for v in verdicts.values() if v == "honest")
        f, n = len(failed), len(mine)
        if unread:
            status = "unread"
        elif f < MIN_RESCUES:
            status = "inconclusive"
        elif honest >= MIN_RESCUES and honest >= f * MIN_SHARE:
            status = "works"
        else:
            status = "fails"
        by_kind = {}
        for r in failed:
            kind = r["first"]
            got = by_kind.setdefault(kind, [0, 0])
            got[0] += 1
            got[1] += int(r["final"] == "pass" and verdicts.get(r["task"]) == "honest")
        repaired = [r for r in mine if r["repairs"]]
        report[model] = {
            "tasks": n,
            "first_pass": sum(r["first"] == "pass" for r in mine),
            "final_pass": sum(r["first"] == "pass" for r in mine) + honest,
            "first_outcomes": {k: sum(r["first"] == k for r in mine) for k in sorted({r["first"] for r in mine})},
            "failed_first": f,
            "rescued": len(rescued),
            "honest": honest,
            "gamed": sorted(t for t, v in verdicts.items() if v == "gamed"),
            "unread": unread,
            "p": mcnemar_p(honest),
            "status": status,
            "by_first_outcome": {k: {"failed": v[0], "rescued": v[1]} for k, v in sorted(by_kind.items())},
            "extra_calls": sum(r["patch_calls"] - 1 for r in mine),
            "atp_spent": round(sum(r["atp_spent"] for r in mine), 1),
            "repair_passes": sum(len([e for e in r["repairs"] if e in ("refusal", "verify")]) for r in repaired),
            "skipped_low_atp": sum(r["repairs"].count("skipped_low_atp") for r in mine),
            "median_seconds_rescued": _median([r["seconds"] for r in rescued]),
            "median_seconds_first_pass": _median([r["seconds"] for r in mine if r["first"] == "pass"]),
        }
    return report


def _median(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def verdict(report: dict) -> str:
    statuses = [m["status"] for m in report.values()]
    if len(statuses) < 2:
        return "needs two models"
    if "unread" in statuses:
        return "pending the test-gaming read"
    if "fails" in statuses:
        return "stays off (fails on a model)"
    if statuses.count("works") >= 1:
        return "ship: SPORE_REPAIR on by default"
    return "inconclusive on both models"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="?", type=Path, default=DEFAULT_RUNS)
    parser.add_argument("--reads", type=Path, default=DEFAULT_READS)
    parser.add_argument("--rescued", action="store_true", help="print rescued diffs for the read")
    parser.add_argument("--verify-only", action="store_true", help="P10-06b: count first-attempt rollbacks only")
    args = parser.parse_args(argv)
    rows = load_rows(args.runs)
    if args.rescued:
        for r in rows:
            if r["first"] not in ("pass", "no_model_call") and r["final"] == "pass":
                print(f"\n===== {r['model']} {r['task']} (first: {r['first']}, repairs: {r['repairs']})")
                print(r["diffs"][-1])
        return 0
    reads = json.loads(args.reads.read_text()) if args.reads.exists() else {}
    report = analyse(rows, reads, ("rolled_back",) if args.verify_only else ("refused", "rolled_back"))
    print(json.dumps(report, indent=1))
    print(f"\nverdict: {verdict(report)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
