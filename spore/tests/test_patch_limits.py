"""/patch takes free prose and stops a runaway proposal (found by the P10-02 run, 2026-12-18)."""

from __future__ import annotations

import io
import json

import pytest

from mycelium.generation import GenerationResult
from mycelium.llm import OllamaInterface, OpenAIInterface
from spore.engine import SporeEngine
from spore.patches import PATCH_TOKEN_FLOOR, VERIFY_CMD_ENV, patch_token_cap

PROPOSAL = json.dumps(
    {"path": "app.py", "old_text": "    return a - b", "new_text": "    return a + b", "rationale": "fix"}
)


class PatchModel:
    backend = "ollama"
    model = "fake:1b"

    def __init__(self, text: str = PROPOSAL, done_reason: str = "stop"):
        self.text, self.done_reason = text, done_reason
        self.calls: list[dict] = []

    def generate(self, prompt, temperature=0.7, **_):  # pragma: no cover - the detailed path is used
        raise AssertionError("generate_detailed should be used")

    def generate_detailed(self, prompt, temperature=0.7, *, max_tokens=None, **kwargs):
        self.calls.append({"prompt": prompt, "max_tokens": max_tokens, **kwargs})
        sent = {"temperature": temperature}
        if max_tokens is not None:
            sent["num_predict"] = max_tokens
        return GenerationResult(text=self.text, backend=self.backend, model=self.model, sent=sent,
                                done_reason=self.done_reason)


@pytest.fixture
def eng(tmp_path, monkeypatch):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    engine = SporeEngine(db_path=":memory:", workspace=tmp_path)
    engine.process_input("/read app.py")
    return engine


def test_patch_instruction_may_contain_an_apostrophe(eng):
    eng.llm = PatchModel()
    reply = eng.process_input("/patch fix the user's add function")
    assert reply.startswith("[Patch Staged]")
    assert "INSTRUCTION: fix the user's add function" in eng.llm.calls[0]["prompt"]


def test_other_sandbox_commands_still_parse_quotes(eng):
    assert "Could not parse command arguments" in eng.process_input('/read "app.py')


def test_patch_call_carries_the_token_cap(eng):
    eng.llm = PatchModel()
    eng.process_input("/patch fix add")
    cap = eng.llm.calls[0]["max_tokens"]
    assert cap == patch_token_cap(len(eng.sandbox.format_context())) == PATCH_TOKEN_FLOOR
    receipt = [r for r in eng.ledger.recent(50) if r["subsystem"] == "generation"][-1]
    assert f"cap={cap}" in receipt["detail"]


def test_a_length_stop_is_named_and_stages_nothing(eng):
    eng.llm = PatchModel(text='{"edits": [{"path": "app.py", "old_text": "x x x x', done_reason="length")
    reply = eng.process_input("/patch fix add")
    assert reply.startswith("[Sandbox Refused]") and "token limit" in reply
    assert eng.stager.staged is None


def test_cap_grows_with_inspected_context():
    assert patch_token_cap(0) == PATCH_TOKEN_FLOOR
    assert patch_token_cap(6000) == int((2 * 6000 + 2000) / 2.5)


def _capture(monkeypatch, reply: dict) -> list[dict]:
    sent: list[dict] = []

    def fake_urlopen(req, timeout=None):
        sent.append(json.loads(req.data))
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_urlopen)
    return sent


def test_clients_send_the_cap(monkeypatch):
    sent = _capture(monkeypatch, {"response": "ok", "done_reason": "length"})
    result = OllamaInterface(model="m").generate_detailed("p", 0.0, max_tokens=99)
    assert sent[-1]["options"]["num_predict"] == 99 and result.sent["num_predict"] == 99
    assert result.done_reason == "length"
    OllamaInterface(model="m").generate_detailed("p", 0.0)
    assert "num_predict" not in sent[-1]["options"]

    sent = _capture(monkeypatch, {"choices": [{"message": {"content": "ok"}, "finish_reason": "length"}]})
    result = OpenAIInterface(model="m").generate_detailed("p", 0.0, max_tokens=99)
    assert sent[-1]["max_tokens"] == 99 and result.sent == {"temperature": 0.0, "max_tokens": 99}
    assert result.done_reason == "length"
