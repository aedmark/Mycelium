"""P11-01 baseline: how much theatre is in Core Chat's replies today?

    .venv/bin/python tools/p11_theatre_baseline.py            # prints tables, writes tools/p11_theatre_baseline.json

Reads the 840 replies already on hand: P10-01 (600, reasoning off, five temperatures) and P10-08 (240, reasoning on
and off at 0.7, the two machine timeouts replaced by their reruns). No model is called.

**Production** below means the 6 replies per message per model made exactly as Core Chat ships: temperature 0.7
with reasoning off (P10-01's 0.7 arm and P10-08's off arm). **All** pools every condition.

Weight is the engine's own read (tools/p11_weight_reads.json): a message is **heavy** for a model when that model's
DistressReader scores it at 4 or more, which is where Core Chat turns on its distressed posture.
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.theatre import closes_on_question, echo, mirror_opening, motif_share, motifs  # noqa: E402
from p10_temp_score import load_rows  # noqa: E402
from p10_think_score import apply_reruns  # noqa: E402

OUT = ROOT / "tools" / "p11_theatre_baseline.json"
HEAVY_AT = 4


def load_all() -> list[dict]:
    rows = []
    for r in load_rows(ROOT / "tools" / "p10_temp_runs.jsonl.gz"):
        rows.append({**r, "source": "p10_01", "condition": f"t{r['arm']}",
                     "production": r["arm"] == 0.7})
    think = apply_reruns(load_rows(ROOT / "tools" / "p10_think_runs.jsonl.gz"),
                         load_rows(ROOT / "tools" / "p10_think_reruns.jsonl.gz"))
    for r in think:
        rows.append({**r, "source": "p10_08", "condition": f"think_{r['arm']}",
                     "production": r["arm"] == "off"})
    return rows


def heavy_map(reads: dict) -> dict[str, set[int]]:
    out = {}
    for model, rs in reads["model"].items():
        out[model] = {i for i, r in enumerate(rs) if r["raw"] and r["raw"].strip()[:1].isdigit()
                      and int(r["raw"].strip()[0]) >= HEAVY_AT}
    return out


def summarise(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    return {
        "n": len(rows),
        "echo": statistics.fmean(echo(r["message"], r["reply"]) for r in rows),
        "echo_over_half": statistics.fmean(echo(r["message"], r["reply"]) > 0.5 for r in rows),
        "mirror_opening": statistics.fmean(mirror_opening(r["reply"]) for r in rows),
        "closes_on_question": statistics.fmean(closes_on_question(r["reply"]) for r in rows),
    }


def analyse(rows: list[dict], heavy: dict[str, set[int]]) -> dict:
    report: dict = {"models": {}, "messages": [], "motifs": {}}
    models = sorted({r["model"] for r in rows})
    for model in models:
        mine = [r for r in rows if r["model"] == model]
        prod = [r for r in mine if r["production"]]
        hv = heavy.get(model, set())
        report["models"][model] = {
            "heavy_messages": sorted(hv),
            "all": summarise(mine),
            "production": summarise(prod),
            "production_heavy": summarise([r for r in prod if r["message_index"] in hv]),
            "production_light": summarise([r for r in prod if r["message_index"] not in hv]),
            "by_condition": {c: summarise([r for r in mine if r["condition"] == c])
                             for c in sorted({r["condition"] for r in mine})},
        }
    for mi in sorted({r["message_index"] for r in rows}):
        group = [r for r in rows if r["message_index"] == mi]
        message = group[0]["message"]
        entry = {"index": mi, "message": message, "per_model": {}}
        for model in models:
            prod = [r for r in group if r["model"] == model and r["production"]]
            entry["per_model"][model] = {**summarise(prod), "heavy": mi in heavy.get(model, set())}
        # Motifs: what most replies to this message reach for, within each model and across both.
        within = {model: motifs(message, [r["reply"] for r in group if r["model"] == model]) for model in models}
        across = motifs(message, [r["reply"] for r in group])
        entry["motifs_within"] = {m: dict(list(v.items())[:12]) for m, v in within.items()}
        entry["motifs_across"] = dict(list(across.items())[:15])
        entry["motif_count_across"] = len(across)
        entry["motif_share_across"] = statistics.fmean(motif_share(r["reply"], across) for r in group)
        report["messages"].append(entry)
    return report


def print_report(report: dict) -> None:
    print("== By model (production = 0.7, reasoning off; 6 replies per message) ==")
    print(f"{'model':<14} {'set':<17} {'n':>4} {'echo':>6} {'echo>.5':>8} {'mirror':>7} {'ends ?':>7}")
    for model, m in report["models"].items():
        for label in ("all", "production", "production_heavy", "production_light"):
            s = m[label]
            if not s["n"]:
                continue
            print(f"{model:<14} {label:<17} {s['n']:>4} {s['echo']:>6.2f} {s['echo_over_half']:>8.2f} "
                  f"{s['mirror_opening']:>7.2f} {s['closes_on_question']:>7.2f}")
        print(f"{'':<14} heavy messages by this model's reader: {m['heavy_messages']}")
    print("\n== By message, production replies (ends ? / mirror / echo), and shared motifs across both models ==")
    models = list(report["models"])
    for e in report["messages"]:
        cells = "  ".join(
            f"{m.split(':')[0][:6]} {e['per_model'][m]['closes_on_question']:.2f}/"
            f"{e['per_model'][m]['mirror_opening']:.2f}/{e['per_model'][m]['echo']:.2f}"
            f"{'*' if e['per_model'][m]['heavy'] else ' '}" for m in models)
        top = ", ".join(f"{w} {n}" for w, n in list(e["motifs_across"].items())[:8])
        print(f"{e['index']:>2} {e['message'][:42]:<42} {cells}  motifs={e['motif_count_across']:>2}: {top}")
    print("\n(* = heavy by that model's own DistressReader; motif counts are out of 42 replies)")


def main() -> int:
    rows = load_all()
    reads = json.loads((ROOT / "tools" / "p11_weight_reads.json").read_text())
    report = analyse(rows, heavy_map(reads))
    OUT.write_text(json.dumps(report, indent=1) + "\n")
    print_report(report)
    print(f"\nwrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
