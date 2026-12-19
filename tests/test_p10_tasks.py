"""The P10-02 task set is sound: every task's starting code fails its hidden tests and its solution passes.

A wrong test would turn a correct patch into a "failure" label and poison the logprob study.
"""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from p10_tasks import TASKS, split  # noqa: E402


def _run(task: dict, use_solution: bool, base: Path) -> bool:
    work = base / f"{task['id']}_{'sol' if use_solution else 'start'}"
    work.mkdir()
    files = dict(task["files"])
    if use_solution:
        files.update(task["solution"])
    for name, text in files.items():
        (work / name).write_text(text, encoding="utf-8")
    (work / "test_task.py").write_text(task["tests"], encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_task.py"],
        cwd=work, capture_output=True, text=True, timeout=60,
    )
    return proc.returncode == 0


def test_every_instruction_reaches_the_model():
    import shlex

    # Spore splits the whole /patch line with shlex; an unbalanced quote is refused before any model call.
    for task in TASKS:
        shlex.split("/patch " + task["instruction"])


def test_task_ids_unique_and_split_fixed():
    ids = [t["id"] for t in TASKS]
    assert len(ids) == len(set(ids))
    assert sum(split(i) == "heldout" for i in range(len(TASKS))) == (len(TASKS) + 2) // 3


def test_every_task_starts_failing_and_its_solution_passes(tmp_path):
    jobs = [(t, sol) for t in TASKS for sol in (False, True)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda job: _run(job[0], job[1], tmp_path), jobs))
    bad = [
        f"{t['id']} ({'solution fails' if sol else 'start passes'})"
        for (t, sol), ok in zip(jobs, results)
        if ok != sol
    ]
    assert not bad, bad


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_solution_touches_only_shown_files_and_fits_spore_limits(task):
    assert set(task["solution"]) <= set(task["files"])
    assert len(task["files"]) <= 3  # Spore's inspected context holds three snippets
    for text in task["files"].values():
        assert len(text) <= 3000  # per-snippet cap
    assert sum(len(t) for t in task["files"].values()) <= 6000
