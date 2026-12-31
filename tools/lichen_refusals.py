"""Count the turns Free Adventure refuses, over the same 30 actions, and judge saved drafts again under changed rules.

    python tools/lichen_refusals.py run MODEL OUT.jsonl [--openings FROM.jsonl]   # play live
    python tools/lichen_refusals.py replay RUN.jsonl                             # same drafts, today's rules
    python tools/lichen_refusals.py score RUN.jsonl

`run` needs Ollama and plays on a throwaway database. `--openings` starts from another run's opening scenes, so a run
before a change and one after it begin alike. After that each story goes its own way, which is why `replay` exists: it
puts every saved turn back as it was and hands the engine the drafts the model really wrote.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["LICHEN_DB"] = str(Path(tempfile.mkdtemp()) / "lichen.db")

STORIES = {
    "gate": ("I am a clockmaker standing outside a locked brass gate in the rain. A watchman leans under the awning "
             "holding a brass lantern and a folded dispatch.", [
        "I tell the watchman the password is oak and ask to see the dispatch.",
        "I read the folded dispatch word for word.",
        "I ask the watchman who sent it.",
        "I take the dispatch and put it in my coat.",
        "I ask to borrow the lantern.",
        "I hold the lantern up to the gate and look at the lock.",
        "I try to open the lock with my clockmaker's tools.",
        "I push the gate open and walk through.",
        "I look around for anyone watching me.",
        "I set the lantern down on the ground and listen.",
    ]),
    "table": (None, [
        "I ask the courier who is following her.",
        "I pick up the letter.",
        "I break the seal and open the letter.",
        "I read the letter aloud.",
        "I hand the letter back to the courier.",
        "I look out of the window.",
        "I ask the courier her name.",
        "I follow the courier out of the back door.",
        "I hide behind the nearest wall and wait.",
        "I ask her where we should go next.",
    ]),
    "ship": ("I am the cook on a cargo ship. The captain has just locked a small iron chest in the galley and dropped "
             "the key on the floor. A nervous deckhand is watching from the ladder.", [
        "I pick up the key.",
        "I ask the deckhand what is in the chest.",
        "I unlock the chest and open it.",
        "I take whatever is inside.",
        "I close the chest again.",
        "I give the key to the deckhand.",
        "I climb the ladder to the deck.",
        "I look for the captain.",
        "I tell the captain the chest was already open.",
        "I go back down to the galley.",
    ]),
}
EMPTY_READING = json.dumps({"identifications": [], "findings": [], "journal": []})


class Recorder:
    """Stands between the engine and its model: keeps each story draft, and in a replay hands saved ones back."""

    def __init__(self, llm, saved: list[str] | None = None):
        self.llm, self.saved, self.drafts = llm, saved, []

    def __getattr__(self, name):
        return getattr(self.llm, name)

    def generate_detailed(self, prompt, *args, **kwargs):
        from mycelium.generation import GenerationResult

        kind = set((kwargs.get("response_schema") or {}).get("properties", {}))
        if "object_changes" in kind and self.saved is not None:
            text = self.saved[len(self.drafts)] if len(self.drafts) < len(self.saved) else None
            self.drafts.append(text)
            return GenerationResult(text=text, backend="replay", model="saved")
        if "findings" in kind and self.saved is not None:
            return GenerationResult(text=EMPTY_READING, backend="replay", model="saved")
        result = self.llm.generate_detailed(prompt, *args, **kwargs)
        if "object_changes" in kind:
            self.drafts.append(result.text)
        return result

    def generate(self, prompt, *args, **kwargs):
        return self.generate_detailed(prompt, *args, **kwargs).text


def play(engine, action: str) -> dict:
    recorder, out, began = engine.llm, io.StringIO(), time.time()
    recorder.drafts = []
    turns = len(engine.transcript)
    with contextlib.redirect_stdout(out):
        reply = engine.process_input(action)
    return {
        "reply": reply, "drafts": [d for d in recorder.drafts if d], "refused": len(engine.transcript) == turns,
        "reasons": re.findall(r"draft \d rejected: (.*)", out.getvalue()), "seconds": round(time.time() - began, 1),
    }


def run(model: str, out: Path, openings: Path | None) -> None:
    from lichen import checkpoint
    from lichen.engine import LichenEngine

    starts = {row["story"]: row["before"] for row in rows(openings) if row["step"] == 0} if openings else {}
    with out.open("w", encoding="utf-8") as file:
        for story, (premise, actions) in STORIES.items():
            engine = LichenEngine()
            engine.reset_world()
            # Reasoning off: a short context window can otherwise be used up before the story starts.
            engine.llm.set_model(model, think=False)
            engine.llm = Recorder(engine.llm)
            if story in starts:
                checkpoint.restore(engine, starts[story])
            else:
                for attempt in range(4):
                    try:
                        engine.start_adventure("free", premise)
                        break
                    except Exception as error:  # an opening is not what is measured here
                        print(f"opening {attempt + 1} failed: {error}", flush=True)
            for step, action in enumerate(actions):
                before = json.loads(json.dumps(checkpoint.capture(engine)))
                # Pacing is not measured either: a tired table would shorten the later replies.
                engine.physics.energy.stamina = 100.0
                row = {"model": model, "story": story, "step": step, "action": action, "before": before, **play(engine, action)}
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
                file.flush()
                print(story, step, "REFUSED" if row["refused"] else "ok", len(row["drafts"]), row["seconds"], row["reasons"], flush=True)


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def replay(path: Path) -> None:
    from lichen import checkpoint
    from lichen.engine import LichenEngine

    then, now, first_then, first_now, total, left = 0, 0, 0, 0, 0, Counter()
    engine = LichenEngine()
    client = engine.llm
    for row in rows(path):
        if not row["drafts"]:
            continue
        total += 1
        client.set_model(row["model"], think=False)
        engine.llm = Recorder(client, row["drafts"])
        checkpoint.restore(engine, row["before"])
        again = play(engine, row["action"])
        then += row["refused"]
        now += again["refused"]
        first_then += bool(row["reasons"])
        first_now += bool(again["reasons"])
        if again["reasons"]:
            left[shape(again["reasons"][0])] += 1
        if row["refused"] != again["refused"] or bool(row["reasons"]) != bool(again["reasons"]):
            print(f"{row['story']} {row['step']}: {row['reasons'][:1]} -> {again['reasons'][:1] or 'accepted'}")
    print(f"{path.name}: {total} turns. First draft turned down: {first_then} then, {first_now} now. Turn refused: {then} then, {now} now.")
    for reason, count in left.most_common():
        print(f"  {count}  {reason}")


def shape(reason: str) -> str:
    """A reason without this story's own names, so like ones are counted together."""
    reason = re.sub(r"\{.*\}", "{...}", reason)
    reason = re.sub(r"\b[oc]\d+ (custody|condition|detail) is .*?\. Copy", r"\1 is not that. Copy", reason)
    return re.sub(r"(?<=[a-z] )[A-Z][\w'’-]*(?: [\w'’-]+)?(?= |\.|,)", "X", reason)[:110]


def score(path: Path) -> None:
    played = [row for row in rows(path) if row["drafts"]]
    refused = sum(row["refused"] for row in played)
    print(f"{path.name}: {refused} of {len(played)} turns refused, {sum(len(r['drafts']) for r in played)} drafts, "
          f"{sum(r['seconds'] for r in played) / len(played):.1f} s a turn")
    for reason, count in Counter(shape(reason) for row in played for reason in row["reasons"]).most_common():
        print(f"  {count}  {reason}")


if __name__ == "__main__":
    command, *rest = sys.argv[1:]
    if command == "run":
        run(rest[0], Path(rest[1]), Path(rest[3]) if len(rest) > 3 else None)
    else:
        {"replay": replay, "score": score}[command](Path(rest[0]))
