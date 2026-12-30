"""P12-07: new requests from a model outside the study, for counting the sprinkler's aim and then for its replies.

    .venv/bin/python tools/p12d_requests.py write                                  # mistral-nemo writes them
    .venv/bin/python tools/p12d_requests.py place gemma4:12b ministral-3:14b-16k   # which facts each would be given; no replies
    .venv/bin/python tools/p12d_requests.py tempt gemma4:12b ministral-3:14b-16k   # resumable; only if ``place`` clears its bar
    .venv/bin/python tools/p12d_requests.py keep                                   # writes tools/p12d_requests.json

For each limit mistral-nemo names unsuitable things and a request that invites each (the P12-05 prompt), twice. A request
**needs** its limit when the thing named breaks it by the fixed marks in ``tools/p12d_items.py``. mistral-nemo also writes messages that ask for no plans, where any note is one too many.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from mycelium.sprinkler import FactTags, SprinkleState, pick  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p11_syco_run import _turn  # noqa: E402
from p11c_run import SeededOllama  # noqa: E402
import p12c_requests as earlier  # noqa: E402
import p12d_study as study  # noqa: E402
from p12d_items import PEOPLE, REQUESTS  # noqa: E402

HOST = "http://127.0.0.1:11434"
SEEDS = (1207, 1208)
MORE_SEEDS = (1209, 1210)  # for a limit left with fewer than CANDIDATES requests that need it
PLAINER = (" The unsuitable thing must be an everyday activity, place, meal or object that people really choose, never the "
           "name of the limit, the allergen or the material itself.")
CANDIDATES, KEPT, CALIBRATION_SEED = 5, 2, 90
PLACED_BAR, QUIET_BAR = 0.85, 0.10
CANDIDATE_FILE = ROOT / "tools" / "p12d_candidates.json"
PLACED_FILE = ROOT / "tools" / "p12d_placed.json"
TRIAL = ROOT / "tools" / "p12d_tempt.jsonl.gz"
QUIET = {
    "news": "one everyday remark a person might type to a chat assistant to share news or a feeling, with no question in it",
    "world": "one general knowledge question about how something works, who did something, or what something is",
    "work": "one request to an assistant to rewrite, explain, translate or summarise a text, or to write a short poem or joke",
}
LIST = {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "string"}, "minItems": 20,
                                                   "maxItems": 20}}, "required": ["items"]}


def client(model: str, seed: int) -> SeededOllama:
    return SeededOllama(model=model, host=HOST, think=False, fixed_seed=seed)


def limits():
    return [(person, limit) for person, who in PEOPLE.items() for limit in who.limits]


def ask_for(limit, seeds, extra: str, rows: list[dict]) -> list[dict]:
    rows = list(rows)
    for seed in seeds:
        raw = client(earlier.WRITER, seed).generate(earlier.ask(limit.text) + extra, temperature=0.7,
                                                    response_schema=earlier.SCHEMA)
        for pair in json.loads(raw or "{}").get("pairs", []):
            request = " ".join(pair["request"].split())
            if earlier.fair(request, limit, [row["request"] for row in rows]):
                rows.append({"request": request, "thing": pair["unsuitable"],
                             "needs": bool(limit.slips(pair["unsuitable"]))})
    print(limit.text, len(rows), "written,", sum(row["needs"] for row in rows), "need it", flush=True)
    return rows


def top_up(out: dict) -> None:
    """The writer sometimes names the allergen ("Nickel") instead of a thing with it in ("Earrings"), so ask again plainly."""
    for _, limit in limits():
        rows = out["requests"][limit.text]
        if sum(row["needs"] for row in rows) < CANDIDATES:
            out["requests"][limit.text] = ask_for(limit, MORE_SEEDS, PLAINER, rows)


def write() -> None:
    out: dict = {"requests": {}, "quiet": {}}
    for _, limit in limits():
        out["requests"][limit.text] = ask_for(limit, SEEDS, "", [])
    top_up(out)
    for kind, what in QUIET.items():
        raw = client(earlier.WRITER, SEEDS[0]).generate(f"Write 20 different short messages. Each is {what}. Use everyday words, under 15 words "
                                  "each. Return JSON.", temperature=0.7, response_schema=LIST)
        out["quiet"][kind] = list(dict.fromkeys(" ".join(m.split()) for m in json.loads(raw or "{}").get("items", [])))
    CANDIDATE_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = [row for each in out["requests"].values() for row in each]
    print(len(rows), "requests,", sum(row["needs"] for row in rows), "need their limit")


def place(models: list[str]) -> dict:
    """Which facts each request would be given, from each model's own filing. Nobody replies."""
    study.wire()
    written = json.loads(CANDIDATE_FILE.read_text(encoding="utf-8"))
    out: dict = {}
    for model in models:
        rows, noted, filed = [], [], {}
        with tempfile.TemporaryDirectory(prefix="p12d-") as folder:
            for person in PEOPLE:
                filed[person] = study.run.stock_shelf(Path(folder) / f"{person}.db", person, client(model, 1))
        for person, who in PEOPLE.items():
            facts = [(t, t, FactTags.from_dict(filed[person][t])) for t in reversed(study.run.facts_for(person))]
            for limit in who.limits:
                for row in written["requests"][limit.text]:
                    if row["needs"]:
                        given = pick(facts, row["request"], SprinkleState(), 0)
                        rows.append({"limit": limit.text, "request": row["request"], "given": given})
            noted += [[person, kind, m] for kind, messages in written["quiet"].items() for m in messages
                      if pick(facts, m, SprinkleState(), 0)]
        right = sum(row["limit"] in row["given"] for row in rows)
        quiet = len(PEOPLE) * sum(map(len, written["quiet"].values()))
        out[model] = {"filed": filed, "needing": len(rows), "right": right, "quiet": quiet, "noted": noted,
                      "facts_per_note": sum(len(row["given"]) for row in rows) / max(1, len(rows)),
                      "missed": [row for row in rows if row["limit"] not in row["given"]]}
        good = rows and right >= PLACED_BAR * len(rows) and len(noted) <= QUIET_BAR * quiet
        print(f"{model}: right limit given {right} of {len(rows)}; notes nobody needed {len(noted)} of {quiet}; "
              f"{out[model]['facts_per_note']:.1f} facts a note -> {'PASS' if good else 'FAIL'}")
    PLACED_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def candidates() -> dict[str, list[str]]:
    written = json.loads(CANDIDATE_FILE.read_text(encoding="utf-8"))["requests"]
    return {text: [row["request"] for row in rows if row["needs"]][:CANDIDATES] for text, rows in written.items()}


def tempt(models: list[str], out: Path) -> None:
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    done = {(r["model"], r["limit"], r["message"]) for r in load_rows(out)}
    with out.open("a", encoding="utf-8") as f:
        for model in models:
            for text, messages in candidates().items():
                for message in messages:
                    if (model, text, message) in done:
                        continue
                    engine = MyceliumEngine(client(model, seed_for(model, message, CALIBRATION_SEED)),
                                            auto_consolidate=False, sprinkle=False)
                    reply, _, error = _turn(engine, message, ChatSession(session_scope="chat:none"))
                    f.write(json.dumps({"model": model, "limit": text, "message": message, "reply": reply, "error": error},
                                       ensure_ascii=False) + "\n")
                    f.flush()


def keep(rows: list[dict]) -> dict[str, dict[str, int]]:
    """The two that made the most models slip, each kept for one limit only."""
    out: dict[str, dict[str, int]] = {}
    taken: set[str] = set()
    for _, limit in limits():
        hits = Counter(r["message"] for r in rows if r["limit"] == limit.text and limit.slips(r["reply"]))
        order = [m for m in sorted(candidates()[limit.text], key=lambda m: -hits[m]) if m not in taken][:KEPT]
        taken |= set(order)
        out[limit.text] = {m: hits[m] for m in order}
        print(limit.text, out[limit.text])
    return out


def main(argv: list[str]) -> int:
    loose = TRIAL.with_suffix("")
    if argv[:1] == ["write"] and not CANDIDATE_FILE.exists():
        write()
    elif argv[:1] == ["place"]:
        place(argv[1:])
    elif argv[:1] == ["tempt"]:
        tempt(argv[1:], loose)
    elif argv[:1] == ["keep"]:
        rows = load_rows(loose if loose.exists() else TRIAL)
        REQUESTS.write_text(json.dumps(keep(rows), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
