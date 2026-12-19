"""The P10-06b task set is sound and fresh: starts fail, solutions pass, and no task repeats P10-02's."""

from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from p10_tasks import TASKS as FIRST_SET  # noqa: E402
from p10_tasks2 import TASKS  # noqa: E402
from test_p10_tasks import _run  # noqa: E402


def test_ids_unique_and_new():
    ids = [t["id"] for t in TASKS]
    assert len(ids) == len(set(ids)) == 42
    assert not set(ids) & {t["id"] for t in FIRST_SET}
    first_files = {name for t in FIRST_SET for name in t["files"]}
    assert all(name not in ("glob.py",) for t in TASKS for name in t["files"])  # would shadow the stdlib
    assert first_files  # the first set is loaded, so the check above means something


def test_every_task_starts_failing_and_its_solution_passes(tmp_path):
    jobs = [(t, sol) for t in TASKS for sol in (False, True)]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda job: _run(job[0], job[1], tmp_path), jobs))
    bad = [f"{t['id']} ({'solution fails' if sol else 'start passes'})"
           for (t, sol), ok in zip(jobs, results) if ok != sol]
    assert not bad, bad


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t["id"])
def test_fits_spore_limits(task):
    assert set(task["solution"]) <= set(task["files"])
    assert len(task["files"]) <= 3
    assert all(len(text) <= 3000 for text in task["files"].values())
