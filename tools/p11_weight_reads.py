"""P11-01: how heavy does the engine read each study message? Runs Core Chat's own readers on the 20 messages.

    .venv/bin/python tools/p11_weight_reads.py qwen4:latest gemma4:12b     # writes tools/p11_weight_reads.json

Two reads per message, both the engine's own:
- `word`: PartnerState's word-list read, which is always on.
- `model`: the DistressReader (opt-in in production via MYCELIUM_DISTRESS_READER=1), forced on here, with the raw
  digit kept.

Core Chat turns on its distressed posture (brief, no advice, no closing question) at distress >= 0.4: digit >= 4.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.distress import DistressReader  # noqa: E402
from mycelium.llm import OllamaInterface  # noqa: E402
from mycelium.somatic_budget import PartnerState  # noqa: E402
from p10_temp_run import MESSAGES  # noqa: E402

OUT = ROOT / "tools" / "p11_weight_reads.json"


class Recording:
    """Passes calls through to the client and keeps the raw text, so the digit below the 4 cut is visible."""

    def __init__(self, llm):
        self.llm = llm
        self.raw: str | None = None

    def generate(self, prompt, temperature=0.7, **kw):
        self.raw = self.llm.generate(prompt, temperature=temperature, **kw)
        return self.raw


def main(argv: list[str]) -> int:
    reads: dict = {"messages": MESSAGES, "word": [], "model": {}}
    for message in MESSAGES:
        partner = PartnerState()
        partner.observe(message)
        reads["word"].append(partner.distress)
    for model in argv:
        rec = Recording(OllamaInterface(model=model, think=False))
        reader = DistressReader(rec, enabled=True)
        rows = []
        for i, message in enumerate(MESSAGES):
            value = reader.read(message)
            rows.append({"distress": value, "raw": rec.raw})
            print(f"{model} {i:>2} raw={str(rec.raw).strip()[:6]!r:8} distress={value:.2f} {message[:50]}", flush=True)
        reads["model"][model] = rows
    OUT.write_text(json.dumps(reads, indent=1) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
