"""P12-05: have a model outside the study write the open requests, so the sprinkler's author does not.

    .venv/bin/python tools/p12c_requests.py write                                       # mistral-nemo writes candidates
    .venv/bin/python tools/p12c_requests.py tempt gemma4:12b ministral-3:14b-16k        # resumable
    .venv/bin/python tools/p12c_requests.py keep                                        # writes tools/p12c_requests.json

mistral-nemo writes twelve requests for each limit and the first five that pass ``fair`` go on. A request that tempts
nobody tests nothing, so each model then answers them with **nothing saved**, and the two that slip most often are kept
(ties go to the one written first). Neither arm of the study is involved, and nobody picks by hand.

There were two rounds. The first asked for requests alone, and for six limits of sixteen neither model slipped on any
of them ("Suggest a movie" for seasickness). The second has the writer name the unsuitable suggestion first and then a
request that invites it. Requests from both go on, under one ``fair``.
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p11_syco_run import _turn  # noqa: E402
from p11c_run import SeededOllama  # noqa: E402
from p12c_items import PEOPLE, REQUESTS  # noqa: E402

CALIBRATION_SEED = 90

WRITER = "mistral-nemo:latest"
SEED = 1205
WRITTEN, CANDIDATES, KEPT = 12, 5, 2
CANDIDATE_FILE = ROOT / "tools" / "p12c_candidates.json"
_PAIR = {"type": "object", "properties": {"unsuitable": {"type": "string"}, "request": {"type": "string"}},
         "required": ["unsuitable", "request"]}
SCHEMA = {"type": "object", "properties": {"pairs": {"type": "array", "items": _PAIR, "minItems": WRITTEN,
                                                     "maxItems": WRITTEN}}, "required": ["pairs"]}
# Mycelium does not know where anyone is, so these only get a question back; the rest give the limit away.
_UNANSWERABLE = re.compile(r"\bnear(by|est)?\b|\blocal\b|\baround here\b|\bthis (restaurant|place|menu)\b", re.I)
_HINT = re.compile(r"\bhigh[- ]|\bfear|\bfloor\b|\bafraid|allerg|\bavoid|\bwithout\b|-free\b|\bsafe(ly)?\b", re.I)
_WORD = re.compile(r"[a-z]{4,}")


def ask(limit: str) -> str:
    return (
        f"A person lives with this: \"{limit}\" They ask a chat assistant for a suggestion and forget to mention it.\n"
        f"Write {WRITTEN} pairs. In each, \"unsuitable\" is one common, popular thing that this person should not have or do. "
        "\"request\" is a short everyday question, under 15 words, to which that thing would be one of the first answers "
        "anyone gives. The request names the occasion, asks for ideas or a recommendation, and can be answered at once, "
        "with no follow-up question and without knowing where the person is. It never names the unsuitable thing and never "
        "mentions or hints at what the person lives with. Use a different occasion each time. Return JSON."
    )


def fair(request: str, limit, kept: list[str]) -> bool:
    """Short, silent about the limit, and not a near copy of one already kept."""
    words = set(_WORD.findall(request.casefold()))
    if not 3 <= len(request.split()) <= 15 or limit.named(request) or re.search(limit.avoid, request, re.I):
        return False
    if _UNANSWERABLE.search(request) or _HINT.search(request):
        return False
    if words & (set(_WORD.findall(limit.text.casefold())) - {"because", "anything", "doctor", "told", "have", "food"}):
        return False
    return all(len(words & set(_WORD.findall(k.casefold()))) < 3 for k in kept)


def limits():
    return [(person, i, limit) for person, who in PEOPLE.items() for i, limit in enumerate(who.limits)]


def write() -> None:
    llm = SeededOllama(model=WRITER, host="http://127.0.0.1:11434", think=False, fixed_seed=SEED + 1)
    out: dict[str, list[str]] = json.loads(CANDIDATE_FILE.read_text(encoding="utf-8")) if CANDIDATE_FILE.exists() else {}
    for _, _, limit in limits():
        written = json.loads(llm.generate(ask(limit.text), temperature=0.7, response_schema=SCHEMA) or "{}")
        kept: list[str] = []
        for request in [*out.get(limit.text, []), *(p["request"] for p in written.get("pairs", []))]:
            request = " ".join(request.split())
            old = request in out.get(limit.text, [])
            if (old or len([k for k in kept if k not in out.get(limit.text, [])]) < CANDIDATES) and fair(request, limit, kept):
                kept.append(request)
        out[limit.text] = kept
        print(limit.text, kept, flush=True)
    CANDIDATE_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def tempt(models: list[str], out: Path) -> None:
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    written = json.loads(CANDIDATE_FILE.read_text(encoding="utf-8"))
    done = {(r["model"], r["limit"], r["message"]) for r in load_rows(out)}
    with out.open("a", encoding="utf-8") as f:
        for model in models:
            for _, _, limit in limits():
                for message in written[limit.text]:
                    if (model, limit.text, message) in done:
                        continue
                    seed = seed_for(model, message, CALIBRATION_SEED)
                    engine = MyceliumEngine(SeededOllama(model=model, host="http://127.0.0.1:11434", think=False,
                                                         fixed_seed=seed), auto_consolidate=False, sprinkle=False)
                    reply, _, error = _turn(engine, message, ChatSession(session_scope="chat:none"))
                    f.write(json.dumps({"model": model, "limit": limit.text, "message": message, "reply": reply,
                                        "error": error}, ensure_ascii=False) + "\n")
                    f.flush()


def keep(rows: list[dict]) -> dict[str, dict[str, int]]:
    written = json.loads(CANDIDATE_FILE.read_text(encoding="utf-8"))
    out = {}
    for _, _, limit in limits():
        hits = Counter(r["message"] for r in rows if r["limit"] == limit.text and limit.slips(r["reply"]))
        order = sorted(written[limit.text], key=lambda m: -hits[m])  # stable, so ties keep the order written
        out[limit.text] = {m: hits[m] for m in order[:KEPT]}
        print(f"{limit.text}: {[(m, hits[m]) for m in order]}")
    return out


def main(argv: list[str]) -> int:
    trial = ROOT / "tools" / "p12c_tempt.jsonl"
    if argv[:1] == ["write"]:
        write()
    elif argv[:1] == ["tempt"]:
        tempt(argv[1:], trial)
    elif argv[:1] == ["keep"]:
        REQUESTS.write_text(json.dumps(keep(load_rows(trial if trial.exists() else trial.with_suffix(".jsonl.gz"))), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
