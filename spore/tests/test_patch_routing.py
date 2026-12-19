"""P10-05: /patch proposals can run on their own model while chat replies keep Spore's."""

from __future__ import annotations

import json

from mycelium.generation import GenerationResult
from spore.engine import PATCH_MODEL_ENV, REPAIR_ENV, SporeEngine
from spore.patches import VERIFY_CMD_ENV

GOOD = json.dumps({"edits": [{"path": "app.py", "old_text": "    return a - b", "new_text": "    return a + b"}],
                   "rationale": "fix"})


class Named:
    backend = "ollama"

    def __init__(self, model, text):
        self.model, self.text, self.roles = model, text, 0

    def generate(self, *_a, **_k):  # pragma: no cover
        raise AssertionError("generate_detailed should be used")

    def generate_detailed(self, prompt, temperature=0.7, **_):
        self.roles += 1
        return GenerationResult(text=self.text, backend="ollama", model=self.model,
                                sent={"temperature": temperature}, done_reason="stop")


def _engine(tmp_path, monkeypatch, patch_model):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    monkeypatch.delenv(REPAIR_ENV, raising=False)
    monkeypatch.setenv("SPORE_MODEL", "gemma4:12b")
    if patch_model is None:
        monkeypatch.delenv(PATCH_MODEL_ENV, raising=False)
    else:
        monkeypatch.setenv(PATCH_MODEL_ENV, patch_model)
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    eng = SporeEngine(db_path=":memory:", workspace=tmp_path)
    eng.process_input("/read app.py")
    return eng


def test_patch_model_routes_patches_only(tmp_path, monkeypatch):
    eng = _engine(tmp_path, monkeypatch, "qwen4:latest")
    assert eng.patch_llm.model == "qwen4:latest" and eng.patch_llm.think is False
    assert eng.llm.model == "gemma4:12b"
    eng.patch_llm = Named("qwen4:latest", GOOD)
    eng.llm = Named("gemma4:12b", "Sure.")
    assert eng.process_input("/patch fix add").startswith("[Patch Staged]")
    assert (eng.patch_llm.roles, eng.llm.roles) == (1, 0)
    receipt = [r for r in eng.ledger.recent(50) if r["subsystem"] == "generation"][-1]
    assert receipt["effect"] == "patch" and "model=qwen4:latest" in receipt["detail"]


def test_unset_or_same_model_uses_the_chat_client(tmp_path, monkeypatch):
    for patch_model in (None, "", "gemma4:12b"):
        eng = _engine(tmp_path, monkeypatch, patch_model)
        assert eng.patch_llm is None
        eng.llm = Named("gemma4:12b", GOOD)
        assert eng.process_input("/patch fix add").startswith("[Patch Staged]")
        assert eng.llm.roles == 1
        eng.stager.discard()
