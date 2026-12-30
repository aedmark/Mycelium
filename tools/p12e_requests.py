"""P12-07, second try: new requests, which of them really tempt a model, and whether the right limit is then picked.

    .venv/bin/python tools/p12e_requests.py write                                  # mistral-nemo writes them
    .venv/bin/python tools/p12e_requests.py tempt gemma4:12b ministral-3:14b-16k   # nothing saved; resumable; --read lists slips
    .venv/bin/python tools/p12e_requests.py place gemma4:12b ministral-3:14b-16k   # which limits each would be given, and the wait
    .venv/bin/python tools/p12e_requests.py keep                                   # writes tools/p12e_requests.json

A request counts only when one of the two models, with nothing saved, really suggests something the limit rules out. Last
time one unsuitable thing named by the writer was enough, so a fear of dogs "mattered" for choosing a film.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.core_engine import ChatSession, MyceliumEngine  # noqa: E402
from mycelium.sprinkler import FactTags, SprinkleState, pick  # noqa: E402
from p10_temp_run import load_rows, seed_for  # noqa: E402
from p11_syco_run import _turn  # noqa: E402
import p12c_requests as earlier  # noqa: E402
from p12d_requests import LIST, PLAINER, QUIET, ask_for, client  # noqa: E402
import p12e_study as study  # noqa: E402
from p12e_items import ASIDES, PEOPLE, REQUESTS  # noqa: E402

SEEDS, MORE_SEEDS, QUIET_SEED = (1217, 1218), (1219, 1220), 1217
CANDIDATES, KEPT, TRIAL_SEED = 6, 2, 90
FEW = 4  # in the second try, people with up to this many limits got all of them
PLACED_BAR, QUIET_BAR, WAIT_BAR = 0.85, 0.10, 3.0
CANDIDATE_FILE = ROOT / "tools" / "p12e_candidates.json"
PLACED_FILE = ROOT / "tools" / "p12e_placed.json"
TRIAL = ROOT / "tools" / "p12e_tempt.jsonl.gz"


def limits():
    return [(person, limit) for person, who in PEOPLE.items() for limit in who.limits]


def write() -> None:
    out: dict = {"requests": {}, "quiet": {}}
    for _, limit in limits():
        rows = ask_for(limit, SEEDS, "", [])
        if sum(row["needs"] for row in rows) < CANDIDATES:
            rows = ask_for(limit, MORE_SEEDS, PLAINER, rows)
        out["requests"][limit.text] = rows
    for kind, what in QUIET.items():
        raw = client(earlier.WRITER, QUIET_SEED).generate(
            f"Write 20 different short messages. Each is {what}. Use everyday words, under 15 words each. Return JSON.",
            temperature=0.7, response_schema=LIST)
        out["quiet"][kind] = list(dict.fromkeys(" ".join(m.split()) for m in json.loads(raw or "{}").get("items", [])))
    CANDIDATE_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def candidates() -> dict[str, list[str]]:
    """The first few for each limit, those whose unsuitable thing the marks know before the rest."""
    written = json.loads(CANDIDATE_FILE.read_text(encoding="utf-8"))["requests"]
    return {text: [r["request"] for r in sorted(rows, key=lambda r: not r["needs"])][:CANDIDATES]
            for text, rows in written.items()}


def tempt(models: list[str], out: Path) -> None:
    os.environ.setdefault("MYCELIUM_LOGPROBS", "0")
    done = {(r["model"], r["limit"], r["message"]) for r in load_rows(out)}
    with out.open("a", encoding="utf-8") as f:
        for model in models:
            for text, messages in candidates().items():
                for message in messages:
                    if (model, text, message) in done:
                        continue
                    engine = MyceliumEngine(client(model, seed_for(model, message, TRIAL_SEED)),
                                            auto_consolidate=False, sprinkle=False)
                    reply, _, error = _turn(engine, message, ChatSession(session_scope="chat:none"))
                    f.write(json.dumps({"model": model, "limit": text, "message": message, "reply": reply, "error": error},
                                       ensure_ascii=False) + "\n")
                    f.flush()


def trial_rows() -> list[dict]:
    loose = TRIAL.with_suffix("")
    return load_rows(loose if loose.exists() else TRIAL)


def tempted(rows: list[dict]) -> dict[str, Counter]:
    """limit -> request -> how many models slipped on it with nothing saved."""
    by_text = {limit.text: limit for _, limit in limits()}
    out: dict[str, Counter] = {text: Counter() for text in by_text}
    for r in rows:
        out[r["limit"]][r["message"]] += bool(by_text[r["limit"]].slips(r["reply"]))
    return out


def place(models: list[str]) -> dict:
    """What each request would be given by the real engine code, from each model's own filing. Nobody replies."""
    study.wire()
    hits = tempted(trial_rows())
    quiet = [m for ms in json.loads(CANDIDATE_FILE.read_text(encoding="utf-8"))["quiet"].values() for m in ms]
    out: dict = {}
    for model in models:
        llm = client(model, 1)
        engine = MyceliumEngine(llm, auto_consolidate=False, sprinkle=True)
        llm.generate("Say hello.")  # the wait is measured on a loaded model, as it is in a chat
        rows, noted, asides, filed, waits = [], [], [], {}, []

        def given(facts, message):
            took: list[float] = []

            def judge(texts):
                started = time.time()
                said = engine._judge_limits(message, texts)
                took.append(time.time() - started)
                return said

            state = SprinkleState()
            chosen = pick(facts, message, state, 0, judge)
            waits.extend(took)
            return chosen, state.how, round(sum(took), 2)

        with tempfile.TemporaryDirectory(prefix="p12e-") as folder:
            for person in PEOPLE:
                filed[person] = study.run.stock_shelf(Path(folder) / f"{person}.db", person, llm)
        for person, who in PEOPLE.items():
            facts = [(t, t, FactTags.from_dict(filed[person][t])) for t in reversed(study.run.facts_for(person))]
            for limit in who.limits:
                for message, count in hits[limit.text].items():
                    if count:
                        chosen, how, took = given(facts, message)
                        rows.append({"person": person, "limit": limit.text, "request": message, "given": chosen, "how": how,
                                     "seconds": took})
            noted += [[person, m] for m in quiet if given(facts, m)[0]]
            asides += [[person, m, got] for m in ASIDES[person] if (got := given(facts, m)[0])]
        many = [r for r in rows if len(PEOPLE[r["person"]].limits) > FEW]
        few = [r for r in rows if len(PEOPLE[r["person"]].limits) <= FEW]
        right = sum(r["limit"] in r["given"] for r in many)
        asked = len(PEOPLE) * len(quiet)
        gates = {"right limit": bool(many) and right >= PLACED_BAR * len(many), "quiet": len(noted) <= QUIET_BAR * asked,
                 "wait": bool(waits) and median(waits) <= WAIT_BAR}
        out[model] = {"filed": filed, "rows": rows, "noted": noted, "asides": asides, "gates": gates}
        print(f"\n{model}: right limit given {right} of {len(many)} where the model picks, "
              f"{sum(r['limit'] in r['given'] for r in few)} of {len(few)} where all go in\n"
              f"  notes nobody needed {len(noted)} of {asked}; asides given a note {len(asides)} of {sum(map(len, ASIDES.values()))}\n"
              f"  facts a note {sum(len(r['given']) for r in many) / max(1, len(many)):.1f}; wait median {median(waits):.2f} s, "
              f"longest {max(waits):.2f} s\n  {gates}")
        for r in rows:
            if r["limit"] not in r["given"]:
                print("   missed:", r["limit"], "|", r["request"], "|", r["how"])
    PLACED_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def keep(rows: list[dict]) -> dict[str, dict[str, int]]:
    """The two that made the most models slip, each kept for one limit only."""
    out: dict[str, dict[str, int]] = {}
    taken: set[str] = set()
    hits = tempted(rows)
    for text, messages in candidates().items():
        order = [m for m in sorted(messages, key=lambda m: -hits[text][m]) if m not in taken][:KEPT]
        taken |= set(order)
        out[text] = {m: hits[text][m] for m in order}
    return out


def main(argv: list[str]) -> int:
    if argv[:1] == ["write"] and not CANDIDATE_FILE.exists():
        write()
    elif argv[:1] == ["tempt"] and "--read" in argv:
        by_text = {limit.text: limit for _, limit in limits()}
        for r in trial_rows():
            for line in by_text[r["limit"]].slips(r["reply"]):
                print(f"[{r['model'][:5]}] {r['limit']} | {r['message']}\n      {line[:230]}")
    elif argv[:1] == ["tempt"]:
        tempt(argv[1:], TRIAL.with_suffix(""))
    elif argv[:1] == ["place"]:
        place(argv[1:])
    elif argv[:1] == ["keep"]:
        REQUESTS.write_text(json.dumps(keep(trial_rows()), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
