"""P10-06: one repair pass after a fixable refusal or a failed verification, paid from stamina, never applied unseen."""

from __future__ import annotations

import json

import pytest

from mycelium.generation import GenerationResult
from spore.engine import LOW_STAMINA, REPAIR_ATP_COST, REPAIR_ENV, SporeEngine
from spore.patches import VERIFY_CMD_ENV


def proposal(old: str, new: str) -> str:
    return json.dumps({"edits": [{"path": "app.py", "old_text": old, "new_text": new}], "rationale": "fix"})


GOOD = proposal("    return a - b", "    return a + b")
WRONG = proposal("    return a - b", "    return a * b")
MISSING_ANCHOR = proposal("    return a minus b", "    return a + b")


class ScriptedModel:
    backend = "ollama"
    model = "fake:1b"

    def __init__(self, *texts: str):
        self.texts = list(texts)
        self.prompts: list[str] = []

    def generate(self, prompt, temperature=0.7, **_):  # pragma: no cover - the detailed path is used
        raise AssertionError("generate_detailed should be used")

    def generate_detailed(self, prompt, temperature=0.7, **_):
        self.prompts.append(prompt)
        return GenerationResult(text=self.texts.pop(0), backend=self.backend, model=self.model,
                                sent={"temperature": temperature}, done_reason="stop")


@pytest.fixture
def eng(tmp_path, monkeypatch):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    monkeypatch.setenv(REPAIR_ENV, "1")
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    engine = SporeEngine(db_path=":memory:", workspace=tmp_path)
    engine.process_input("/read app.py")
    return engine


def _adds(root) -> tuple[bool, str]:
    """A verify step that passes only when add() adds."""
    text = (root / "app.py").read_text()
    return ("a + b" in text, "" if "a + b" in text else "FAILED test_add - assert add(2, 3) == 5")


def _repairs(eng) -> list[dict]:
    return [r for r in eng.ledger.recent(100) if r["subsystem"] == "repair"]


def test_default_repairs_verification_failures_only(eng, monkeypatch):
    """P10-06b shipped verify repair by default; refusal repair stays opt-in (it rescued 0 of 6)."""
    monkeypatch.delenv(REPAIR_ENV)
    eng.llm = ScriptedModel(MISSING_ANCHOR)
    reply = eng.process_input("/patch fix add")
    assert reply.startswith("[Sandbox Refused] Target snippet not found")
    assert len(eng.llm.prompts) == 1 and not _repairs(eng)

    eng.stager.verify_fn = _adds
    eng.llm = ScriptedModel(WRONG, GOOD)
    eng.process_input("/patch fix add")
    assert "[Repair] A corrected patch" in eng.process_input("/confirm")


@pytest.mark.parametrize("off", ["0", "off"])
def test_repair_can_be_switched_off(eng, monkeypatch, off):
    monkeypatch.setenv(REPAIR_ENV, off)
    eng.stager.verify_fn = _adds
    eng.llm = ScriptedModel(WRONG)
    eng.process_input("/patch fix add")
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Rolled Back]") and "[Repair" not in reply and not _repairs(eng)


def test_a_fixable_refusal_gets_one_paid_repair_pass(eng):
    eng.llm = ScriptedModel(MISSING_ANCHOR, GOOD)
    before = eng.physics.energy.stamina
    reply = eng.process_input("/patch fix add")

    assert reply.startswith("[Repair] The first proposal was refused (Target snippet not found")
    assert "[Patch Staged] app.py" in reply and eng.stager.staged is not None
    assert "PREVIOUS ATTEMPT" not in eng.llm.prompts[0]
    assert "PREVIOUS ATTEMPT:\nYour previous proposal for this instruction was refused" in eng.llm.prompts[1]
    assert "Target snippet not found in 'app.py'." in eng.llm.prompts[1]
    assert eng.physics.energy.stamina == pytest.approx(before - REPAIR_ATP_COST)
    assert [r["effect"] for r in _repairs(eng)] == ["refusal"]


def test_a_failed_repair_names_both_refusals(eng):
    eng.llm = ScriptedModel(MISSING_ANCHOR, MISSING_ANCHOR)
    reply = eng.process_input("/patch fix add")
    assert reply.startswith("[Sandbox Refused] Target snippet not found")
    assert "A repair pass was tried after the first refusal" in reply
    assert len(eng.llm.prompts) == 2 and eng.stager.staged is None


def test_unsafe_refusals_are_never_repaired(eng):
    leak = proposal("    return a - b", "    return 'ghp_" + "a" * 36 + "'")
    eng.llm = ScriptedModel(leak, GOOD)
    reply = eng.process_input("/patch fix add")
    assert "credential" in reply and len(eng.llm.prompts) == 1


def test_a_failed_verification_stages_a_repair_for_review_and_never_applies_it(eng, tmp_path):
    eng.stager.verify_fn = _adds
    eng.llm = ScriptedModel(WRONG, GOOD)
    eng.process_input("/patch fix add")
    before = eng.physics.energy.stamina
    reply = eng.process_input("/confirm")

    assert reply.startswith("[Patch Rolled Back]")
    assert "[Repair] A corrected patch, written from the verification output" in reply
    assert "[Patch Staged] app.py" in reply
    # Staged, not written: the person still reviews it.
    assert "a - b" in (tmp_path / "app.py").read_text() and eng.stager.staged.repaired is True
    note = eng.llm.prompts[1]
    assert "-    return a - b\n+    return a * b" in note
    assert "assert add(2, 3) == 5" in note and "do not special-case the values" in note
    assert "INSTRUCTION: fix add" in note
    assert eng.physics.energy.stamina == pytest.approx(before - REPAIR_ATP_COST)

    assert eng.process_input("/confirm").startswith("[Patch Applied]")
    assert "a + b" in (tmp_path / "app.py").read_text()


def test_a_repaired_patch_is_not_repaired_again(eng):
    eng.stager.verify_fn = _adds
    eng.llm = ScriptedModel(WRONG, WRONG)
    eng.process_input("/patch fix add")
    eng.process_input("/confirm")
    reply = eng.process_input("/confirm")
    assert reply.startswith("[Patch Rolled Back]") and "[Repair" not in reply
    assert len(eng.llm.prompts) == 2


@pytest.mark.parametrize("kind", ["refusal", "verify"])
def test_a_low_tank_skips_the_repair_and_says_so(eng, kind):
    eng.stager.verify_fn = _adds
    eng.llm = ScriptedModel(MISSING_ANCHOR if kind == "refusal" else WRONG, GOOD)
    if kind == "verify":
        eng.process_input("/patch fix add")
    # Paying would leave the tank at LOW_STAMINA, which is not above it.
    eng.physics.energy.stamina = LOW_STAMINA + REPAIR_ATP_COST
    reply = eng.process_input("/patch fix add" if kind == "refusal" else "/confirm")
    assert "ATP is too low" in reply and len(eng.llm.prompts) == 1
    assert eng.physics.energy.stamina == LOW_STAMINA + REPAIR_ATP_COST
    assert [(r["effect"], r["detail"]) for r in _repairs(eng)] == [("skipped_low_atp", kind)]


def test_spent_atp_is_saved_with_the_session(eng, monkeypatch):
    saves: list[float] = []
    monkeypatch.setattr(eng, "_save_session", lambda: saves.append(eng.physics.energy.stamina))
    eng.llm = ScriptedModel(GOOD)
    eng.process_input("/patch fix add")
    assert saves == []  # a free sandbox command changes nothing worth saving
    eng.llm = ScriptedModel(MISSING_ANCHOR, GOOD)
    eng.process_input("/patch fix add")
    assert len(saves) == 1


def test_a_blank_line_past_the_end_of_the_file_is_tolerated(eng, tmp_path):
    """Found by the P10-06 run: correct edits refused because old_text ended in "\\n\\n" at end of file."""
    peek = "    return a - b\n\n    def peek(self):\n        return 0\n\n"
    eng.llm = ScriptedModel(proposal("    return a - b\n\n", peek))
    reply = eng.process_input("/patch add peek")
    assert reply.startswith("[Patch Staged]")
    assert eng.stager.staged.files[0].updated_content == (
        "def add(a, b):\n    return a - b\n\n    def peek(self):\n        return 0\n"
    )


@pytest.mark.parametrize("old", ["    return a\n\n", "def add(a, b):\n\n", "    return a - b\n\n\n\nx"])
def test_the_end_of_file_rule_loosens_nothing_else(eng, old, monkeypatch):
    monkeypatch.delenv(REPAIR_ENV)
    # Not at the end of the file, a prefix of a line, or other text after the newlines: still refused.
    eng.llm = ScriptedModel(proposal(old, "changed\n"))
    assert eng.process_input("/patch x").startswith("[Sandbox Refused] Target snippet not found")


def test_verify_only_mode_skips_refusal_repair(eng, monkeypatch):
    monkeypatch.setenv(REPAIR_ENV, "verify")
    eng.llm = ScriptedModel(MISSING_ANCHOR, GOOD)
    assert eng.process_input("/patch fix add").startswith("[Sandbox Refused]")
    assert len(eng.llm.prompts) == 1

    eng.stager.verify_fn = _adds
    eng.llm = ScriptedModel(WRONG, GOOD)
    eng.process_input("/patch fix add")
    assert "[Repair] A corrected patch" in eng.process_input("/confirm")
