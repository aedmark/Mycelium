"""P11-02 Part A: does the engine notice weight? (pre-registered)

    .venv/bin/python tools/p11_weight_eval.py qwen4:latest gemma4:12b     # writes tools/p11_weight_eval.json
    .venv/bin/python tools/p11_weight_eval.py --score                     # re-score the stored reads

Runs the WeightReader (heavy = digit >= 5) and, for comparison, the DistressReader (its own cut of 4) on the 40
labelled messages in tools/p11_messages.py, plus the always-on word floor. Gate per model: at least 16 of 20 heavy
flagged and at most 3 of 20 light. Labels are read from tools/p11_messages.py at scoring time.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.distress import HEAVY_DIGIT, DistressReader, WeightReader  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from mycelium.somatic_budget import WEIGHT_SIGNS  # noqa: E402
import p11_messages  # noqa: E402
import p11_messages2  # noqa: E402

SETS = {"a": (p11_messages.MESSAGES, ROOT / "tools" / "p11_weight_eval.json"),
        "b": (p11_messages2.MESSAGES, ROOT / "tools" / "p11b_weight_eval.json")}
MESSAGES, OUT = SETS["a"]
HIT_MIN, FALSE_MAX = 16, 3
DISTRESS_DIGIT = 4


class Recording:
    def __init__(self, llm):
        self.llm, self.raw = llm, None

    def generate(self, prompt, temperature=0.7, **kw):
        self.raw = self.llm.generate(prompt, temperature=temperature, **kw)
        return self.raw


def _digit(raw) -> int | None:
    for ch in str(raw or ""):
        if ch.isdigit():
            return int(ch)
    return None


def run(models: list[str]) -> dict:
    data: dict = {"messages": [m for m, _ in MESSAGES], "word_floor": [bool(WEIGHT_SIGNS.search(m)) for m, _ in MESSAGES],
                  "models": {}}
    for model in models:
        rec = Recording(OllamaInterface(model=model, think=False))
        weight, distress = WeightReader(rec, enabled=True), DistressReader(rec, enabled=True)
        rows = []
        for message, _ in MESSAGES:
            started = time.time()
            weight.read(message)
            w_raw, w_secs = rec.raw, round(time.time() - started, 2)
            distress.read(message)
            rows.append({"weight_raw": w_raw, "weight_digit": _digit(w_raw), "weight_seconds": w_secs,
                         "distress_digit": _digit(rec.raw)})
            print(f"{model:14} w={rows[-1]['weight_digit']} d={rows[-1]['distress_digit']} {w_secs:>5.2f}s "
                  f"{message[:60]}", flush=True)
        data["models"][model] = rows
    return data


def score(data: dict) -> dict:
    labels = [label for _, label in MESSAGES]
    if [m for m, _ in MESSAGES] != data["messages"]:
        raise ValueError("tools/p11_messages.py changed its messages since the reads were taken")

    def tally(flags: list[bool]) -> dict:
        hits = sum(f for f, lab in zip(flags, labels) if lab == "heavy")
        false = sum(f for f, lab in zip(flags, labels) if lab == "light")
        return {"heavy_flagged": hits, "light_flagged": false, "passes": hits >= HIT_MIN and false <= FALSE_MAX,
                "missed": [m for (m, lab), f in zip(MESSAGES, flags) if lab == "heavy" and not f],
                "false": [m for (m, lab), f in zip(MESSAGES, flags) if lab == "light" and f]}

    out = {"word_floor": tally(data["word_floor"]), "models": {}}
    for model, rows in data["models"].items():
        weight = [(r["weight_digit"] or 0) >= HEAVY_DIGIT for r in rows]
        # What Core Chat would actually act on: the word floor or the model read.
        combined = [w or f for w, f in zip(weight, data["word_floor"])]
        secs = sorted(r["weight_seconds"] for r in rows)
        out["models"][model] = {
            "weight_read": tally(weight),
            "weight_read_or_floor": tally(combined),
            "distress_read": tally([(r["distress_digit"] or 0) >= DISTRESS_DIGIT for r in rows]),
            "median_seconds": secs[len(secs) // 2],
        }
    out["part_a_passes"] = bool(out["models"]) and len(out["models"]) >= 2 and all(
        m["weight_read_or_floor"]["passes"] for m in out["models"].values())
    return out


def main(argv: list[str]) -> int:
    global MESSAGES, OUT
    if argv[:1] == ["--set"]:
        MESSAGES, OUT = SETS[argv[1]]
        argv = argv[2:]
    if argv and argv[0] == "--score":
        data = json.loads(OUT.read_text())
    else:
        data = run(argv)
        OUT.write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(score(data), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
