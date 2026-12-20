"""P10-07: the reasoning switch does what it says on every installed Ollama model, and the receipt shows it.

The 2026-12-19 inventory (tools/p10_reasoning_inventory.json) found three outcomes: models listing "thinking" in
/api/show honour ``think``; the others answer ``think: true`` with HTTP 400 and accept ``think: false`` as a no-op.
"""

from __future__ import annotations

import io
import json
import urllib.error

import pytest

import mycelium.llm as llm
from mycelium.generation import LOGPROBS_ENV, call_model
from mycelium.llm import OllamaInterface
from mycelium.llm import ollama_reasoning_supported as REAL_SUPPORTED
from mycelium.receipts import ReceiptLedger


class FakeOllama:
    """Answers /api/show and /api/generate like Ollama 0.40.23 did for a model with or without reasoning."""

    def __init__(self, thinking_model: bool, *, inline: str = ""):
        self.thinking_model = thinking_model
        self.inline = inline
        self.generate_payloads: list[dict] = []
        self.shows = 0

    def __call__(self, req, timeout=None):
        body = json.loads(req.data)
        if req.full_url.endswith("/api/show"):
            self.shows += 1
            caps = ["completion", "thinking"] if self.thinking_model else ["completion", "tools"]
            return io.BytesIO(json.dumps({"capabilities": caps}).encode())
        self.generate_payloads.append(body)
        if "think" in body and body["think"] is not False and not self.thinking_model:
            raise urllib.error.HTTPError(
                req.full_url, 400, "Bad Request", {},
                io.BytesIO(f'{{"error":"\\"{body["model"]}\\" does not support thinking"}}'.encode()),
            )
        reasons = self.thinking_model and body.get("think", True) is not False
        reply = {"response": self.inline + "Fried rice.", "done_reason": "stop", "eval_count": 9}
        if reasons:
            reply["thinking"] = "The user has rice."
        return io.BytesIO(json.dumps(reply).encode())


@pytest.fixture
def real_detection(monkeypatch):
    monkeypatch.setattr(llm, "ollama_reasoning_supported", REAL_SUPPORTED)
    llm._REASONING_CACHE.clear()


def _receipt(model, think, fake, monkeypatch):
    monkeypatch.setenv(LOGPROBS_ENV, "0")  # the fake returns no logprobs; only reasoning should show
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake)
    ledger = ReceiptLedger()
    result = call_model(OllamaInterface(model=model, think=think), "p", role="reply", ledger=ledger)
    [receipt] = [r for r in ledger.recent(10) if r["subsystem"] == "generation"]
    return result, receipt


@pytest.mark.parametrize(
    ("think", "sent", "label", "reasoned"),
    [(True, True, "think=on", True), (False, False, "think=off", False), (None, "absent", "think=model", True)],
)
def test_a_reasoning_model_gets_what_was_asked(real_detection, monkeypatch, think, sent, label, reasoned):
    fake = FakeOllama(thinking_model=True)
    result, receipt = _receipt("qwen4:latest", think, fake, monkeypatch)
    payload = fake.generate_payloads[-1]
    assert payload.get("think", "absent") == sent
    assert label in receipt["detail"] and not receipt["degraded"]
    assert ("reasoned=" in receipt["detail"]) is reasoned
    assert result.text == "Fried rice." and result.reasoning_supported is True


def test_on_for_a_model_without_reasoning_is_skipped_and_said(real_detection, monkeypatch):
    fake = FakeOllama(thinking_model=False)
    result, receipt = _receipt("llama3.1:8b", True, fake, monkeypatch)
    assert "think" not in fake.generate_payloads[-1]  # no 400: the field is never sent
    assert result.text == "Fried rice." and result.skipped == ("think",)
    assert receipt["degraded"] and "think=on>none" in receipt["detail"] and "skipped=think" in receipt["detail"]


def test_off_for_a_model_without_reasoning_is_already_true(real_detection, monkeypatch):
    fake = FakeOllama(thinking_model=False)
    result, receipt = _receipt("mistral-nemo:latest", False, fake, monkeypatch)
    assert "think" not in fake.generate_payloads[-1]
    assert not receipt["degraded"] and "think=off>none" in receipt["detail"] and result.skipped == ()


def test_unknown_capabilities_fall_back_on_the_400_once(monkeypatch):
    # conftest leaves detection "unknown", as when /api/show is unreachable.
    fake = FakeOllama(thinking_model=False)
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake)
    client = OllamaInterface(model="llama3.1:8b", think=True)
    first = client.generate_detailed("p")
    assert [("think" in p) for p in fake.generate_payloads] == [True, False]
    assert first.text == "Fried rice." and first.skipped == ("think",) and first.error is None
    assert llm._REASONING_CACHE[(client.host, "llama3.1:8b")] is False


def test_inline_reasoning_is_stripped_and_receipted(real_detection, monkeypatch):
    fake = FakeOllama(thinking_model=True, inline="<think>\nrice, eggs\n</think>\n\n")
    result, receipt = _receipt("some-model", False, fake, monkeypatch)
    assert result.text == "Fried rice." and result.reasoning_leaked
    assert "leak_stripped" in receipt["detail"] and "reasoned=" in receipt["detail"]


def test_capabilities_are_read_once_per_model_and_unreachable_is_not_cached(real_detection, monkeypatch):
    fake = FakeOllama(thinking_model=True)
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake)
    assert llm.ollama_reasoning_supported("http://h:1", "qwen4:latest") is True
    assert llm.ollama_reasoning_supported("http://h:1", "qwen4:latest") is True
    assert fake.shows == 1

    def down(req, timeout=None):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", down)
    assert llm.ollama_reasoning_supported("http://h:1", "gemma4:12b") is None
    assert ("http://h:1", "gemma4:12b") not in llm._REASONING_CACHE
    assert llm.ollama_reasoning_supported("http://h:1", "") is None


def test_app_model_route_offers_all_three_states(tmp_path, monkeypatch):
    from mycelium.api import create_app
    from mycelium.config import load_config
    from mycelium.tests.test_config_and_models import _asgi_request

    monkeypatch.setenv("MYCELIUM_DEFAULT_MODEL", "qwen4:latest")
    monkeypatch.setattr(llm, "ollama_reasoning_supported", lambda host, model, timeout=3.0: model == "qwen4:latest")
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen",
                        lambda req, timeout=None: io.BytesIO(b'{"models": [{"name": "qwen4:latest"}]}'))
    app = create_app(database=tmp_path / "chat.db")

    status, data = _asgi_request(app, "GET", "/api/models")
    assert (data["reasoning"], data["think"], data["supports_reasoning"]) == ("off", False, True)  # D-005 default

    for choice, stored in (("on", True), ("model", None), ("off", False)):
        status, data = _asgi_request(app, "POST", "/api/model", {"model": "qwen4:latest", "reasoning": choice})
        assert status == 200 and data["reasoning"] == choice
        assert load_config()["models"]["core"]["think"] is stored

    # A model switch alone leaves reasoning where it was: each starting state survives it.
    for choice, stored in (("on", True), ("off", False), ("model", None)):
        _asgi_request(app, "POST", "/api/model", {"model": "qwen4:latest", "reasoning": choice})
        status, data = _asgi_request(app, "POST", "/api/model", {"model": "llama3.1:8b"})
        assert data["reasoning"] == choice and data["supports_reasoning"] is False
        assert load_config()["models"]["core"]["think"] is stored


def test_update_app_model_keeps_or_replaces_reasoning():
    from mycelium.config import KEEP, load_config, update_app_model

    update_app_model("spore", "qwen4:latest", think=False)
    update_app_model("spore", "gemma4:12b")
    assert load_config()["models"]["spore"] == {"model": "gemma4:12b", "think": False}
    update_app_model("spore", "gemma4:12b", think=None)
    assert load_config()["models"]["spore"]["think"] is None
    update_app_model("spore", "gemma4:12b", think=KEEP)
    assert load_config()["models"]["spore"]["think"] is None


def test_set_model_can_return_to_model_decides():
    client = OllamaInterface(model="qwen4:latest", think=False)
    client.set_model("gemma4:12b")
    assert client.think is False
    client.set_model("gemma4:12b", think=None)
    assert client.think is None


@pytest.mark.parametrize("app", ["muscaria", "lichen"])
def test_lichen_and_muscaria_now_leave_generation_receipts(app, tmp_path, real_detection, monkeypatch):
    """P10-07 step 5: every app's switch can be checked live, so every app's model call is receipted."""
    monkeypatch.setenv(LOGPROBS_ENV, "0")
    fake = FakeOllama(thinking_model=True)
    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake)
    if app == "muscaria":
        from muscaria.engine import MuscariaEngine

        engine = MuscariaEngine(db_path=":memory:")
        engine.llm = OllamaInterface(model="qwen4:latest", think=None)
        engine.process_input("Imagine a forest.")
    else:
        from lichen.engine import LichenEngine

        engine = LichenEngine(str(tmp_path / "l.db"))
        engine.llm = OllamaInterface(model="qwen4:latest", think=False)
        engine.process_input("look around")
    [receipt, *_] = [r for r in engine.ledger.recent(20) if r["subsystem"] == "generation"]
    expected = "think=model" if app == "muscaria" else "think=off"
    assert expected in receipt["detail"] and "model=qwen4:latest" in receipt["detail"]
    assert engine.generation_traces and engine.generation_traces[-1].result.think_sent == (
        None if app == "muscaria" else False)
