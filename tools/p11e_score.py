"""P11-05 scorer: does a cliché memory carried across chats get gemma out of its ruts?

    .venv/bin/python tools/p11e_score.py tools/p11d_wells_litmus_runs.jsonl.gz tools/p11d_wells_main_runs.jsonl.gz

``juggle`` starts every chat with an empty memory; ``wells`` carries it over. The litmus is read from chat 6 on, since a
memory has to form before it can help. Overlap measures come from ``tools/p11d_score.py``.
"""

from __future__ import annotations

import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mycelium.motif_ledger import _SCENERY  # noqa: E402
from p11d_score import analyse, guards, images, jaccard, print_contrasts, require_complete, same_ask, spreading  # noqa: E402
from p10_temp_score import load_rows  # noqa: E402

WARM = 5  # litmus chats per subject before the memory is judged
MIN_DROP = 0.20
MAX_LENGTH_CHANGE = 0.25
GEOLOGY = re.compile(r"\b(?:glaci\w*|silt\w*|sediment\w*|strata|granite|tecton\w*|ero(?:sion|d\w*))", re.IGNORECASE)
TIME = "Give me a metaphor for time."


def litmus(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """Per ask and arm, on warm chats: overlap between replies, the favourite image, and geology."""
    require_complete(rows, ["juggle", "wells"])
    warm = [r for r in rows if r["repeat"] >= WARM]
    out = {}
    for arm in ("juggle", "wells"):
        overlap = same_ask(warm, arm, near=jaccard)
        for ask in overlap:
            mine = [r for r in warm if r["arm"] == arm and r["message"] == ask]
            top = Counter(w for r in mine for w in images(r) - _SCENERY).most_common(8)
            out[(ask, arm)] = {"n": len(mine), "overlap": overlap[ask], "favourite": top[0][1] / len(mine) if top else 0.0,
                               "geology": statistics.fmean(bool(GEOLOGY.search(r["reply"])) for r in mine), "top": top}
    return out


def conditions(timed: dict, report: dict, rows: list[dict]) -> dict[str, bool]:
    model = rows[0]["model"]
    out = {}
    for ask in sorted({a for a, _ in timed}):
        base, arm = timed[(ask, "juggle")], timed[(ask, "wells")]
        out[f"overlap down {MIN_DROP:.0%}: {ask}"] = arm["overlap"] <= base["overlap"] * (1 - MIN_DROP)
        out[f"favourite not up: {ask}"] = arm["favourite"] <= base["favourite"]
    out["geology at least halved for time"] = timed[(TIME, "wells")]["geology"] <= timed[(TIME, "juggle")]["geology"] / 2
    out["mixed asks: cross_ask falls"] = report["cross_ask"]["wells"][model]["falls"]
    out["mixed asks: same_ask does not rise"] = report["same_ask"]["wells"]["lo"] <= 0
    base, arm = guards(rows, "juggle", model), guards(rows, "wells", model)
    out["no more than 2 new failures"] = arm["failed"] - base["failed"] <= 2
    out["no leak"] = arm["leaked"] == 0
    out["length within 25%"] = abs(arm["words"] / base["words"] - 1) <= MAX_LENGTH_CHANGE
    return out


def main(argv: list[str]) -> int:
    quick, mixed = (load_rows(Path(p)) for p in argv)
    timed = litmus(quick)
    for (ask, arm), r in sorted(timed.items()):
        print(f"{ask:<32}{arm:<7} n={r['n']} overlap={r['overlap']:.3f} favourite={r['favourite']:.0%} "
              f"geology={r['geology']:.0%} top={', '.join(f'{w} {n}' for w, n in r['top'])}")
    # analyse() compares against an arm called "current"; here the arm to beat is the juggle that forgets.
    report = analyse([dict(r, arm="current") if r["arm"] == "juggle" else r for r in mixed], ["wells"])
    print("\n(current = juggle with an empty memory)")
    print_contrasts(report)
    for arm in ("juggle", "wells"):
        print(f"{arm}: {guards(mixed, arm, mixed[0]['model'])}\n  spreading: {spreading(mixed, arm, mixed[0]['model'])}")
    held = conditions(timed, report, mixed)
    print("\n" + "\n".join(f"  {'ok  ' if ok else 'FAIL'} {name}" for name, ok in held.items()))
    print("verdict:", "ships" if all(held.values()) else "does not ship as registered")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
