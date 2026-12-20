"""P10-07 inventory: what does each installed Ollama chat model do with reasoning unset, on and off?

    .venv/bin/python tools/p10_reasoning_probe.py            # writes tools/p10_reasoning_inventory.json

For every chat model (embedding models are skipped), reads the capabilities Ollama reports in /api/show, then
sends one short prompt with ``think`` unset, ``true``, ``false`` and the level ``"low"``. Records the HTTP status
and error, whether a separate ``thinking`` field came back, token counts, and any reasoning that leaked into the
reply (inline ``<think>`` tags or planning prose). Temperature 0 and a fixed seed keep runs comparable.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HOST = "http://127.0.0.1:11434"
OUT = Path(__file__).resolve().parent / "p10_reasoning_inventory.json"
PROMPT = "In one sentence, what is a good way to use leftover rice?"
SETTINGS = {"unset": None, "true": True, "false": False, "level_low": "low"}
_LEAK = re.compile(r"<think>|</think>|^\s*(okay, (so )?the user|let me think|i need to|thinking\.\.\.)", re.I | re.M)


def _post(path: str, payload: dict, timeout: float = 300) -> tuple[int, dict]:
    req = urllib.request.Request(f"{HOST}{path}", json.dumps(payload).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, {"error": body}


def chat_models() -> list[str]:
    with urllib.request.urlopen(f"{HOST}/api/tags", timeout=10) as resp:
        tags = json.loads(resp.read())
    return sorted(m["name"] for m in tags["models"] if "embed" not in m["name"] and m["details"].get("family") != "nomic-bert")


def probe(model: str) -> dict:
    _, show = _post("/api/show", {"model": model})
    row: dict = {"model": model, "capabilities": show.get("capabilities"), "settings": {}}
    for label, value in SETTINGS.items():
        payload = {"model": model, "prompt": PROMPT, "stream": False,
                   "options": {"temperature": 0, "seed": 1, "num_predict": 600}}
        if value is not None:
            payload["think"] = value
        started = time.time()
        status, body = _post("/api/generate", payload)
        text = body.get("response", "") or ""
        thinking = body.get("thinking", "") or ""
        row["settings"][label] = {
            "status": status,
            "error": body.get("error"),
            "seconds": round(time.time() - started, 2),
            "thinking_chars": len(thinking),
            "eval_tokens": body.get("eval_count"),
            "reply_chars": len(text),
            "leak": bool(_LEAK.search(text)),
            "reply_start": text[:120],
        }
    return row


def main() -> int:
    rows = []
    for model in chat_models():
        print(f"probing {model} ...", flush=True)
        row = probe(model)
        rows.append(row)
        for label, r in row["settings"].items():
            print(f"  {label:9} {r['status']} think={r['thinking_chars']:>5} eval={r['eval_tokens']} "
                  f"leak={r['leak']} {r['seconds']:>5.1f}s {('ERR ' + r['error'][:80]) if r['error'] else ''}", flush=True)
    OUT.write_text(json.dumps({"ollama": json.loads(urllib.request.urlopen(f"{HOST}/api/version").read()),
                               "prompt": PROMPT, "models": rows}, indent=1) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
