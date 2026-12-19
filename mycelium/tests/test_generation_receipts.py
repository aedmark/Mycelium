"""P10-00: every model call leaves a receipt of what was asked, what was sent, and what came back.

The parent's sampling channel was overwritten on every turn and nobody saw it (BoneAmanita Track D);
these tests pin that both failure shapes now show in the ledger.
"""

from __future__ import annotations

import io
import json
from unittest.mock import Mock

import pytest

from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.generation import (
    LOGPROBS_ENV,
    GenerationResult,
    TokenLogprob,
    call_model,
    new_trace_buffer,
    parse_ollama_logprobs,
)
from mycelium.llm import OllamaInterface, OpenAIInterface
from mycelium.receipts import ReceiptLedger

OLLAMA_LOGPROBS = [
    {"token": "Hi", "logprob": -0.25, "bytes": [72, 105], "top_logprobs": [
        {"token": "Hi", "logprob": -0.25}, {"token": "Hello", "logprob": -1.5}]},
    {"token": ".", "logprob": -0.75, "top_logprobs": []},
]


class DetailedModel:
    """A client that reports what it sent; ``override`` mimics the parent's thermal lock."""

    backend = "ollama"
    model = "fake:1b"

    def __init__(self, *replies: str, override: float | None = None):
        self.replies = list(replies)
        self.override = override
        self.calls: list[dict] = []

    def generate(self, prompt, temperature=0.7, **_):  # pragma: no cover - call_model prefers the detailed path
        raise AssertionError("generate_detailed should be used")

    def generate_detailed(self, prompt, temperature=0.7, *, response_schema=None, logprobs=False, **_):
        self.calls.append({"temperature": temperature, "response_schema": response_schema, "logprobs": logprobs})
        sent = self.override if self.override is not None else temperature
        return GenerationResult(
            text=self.replies.pop(0) if self.replies else "A direct reply.",
            backend=self.backend,
            model=self.model,
            sent={"temperature": sent},
            done_reason="stop",
            eval_tokens=4,
            logprobs=(TokenLogprob("A", -0.5), TokenLogprob(".", -1.5)) if logprobs else None,
        )


def _generation_receipts(ledger: ReceiptLedger) -> list[dict]:
    return [r for r in ledger.recent(100) if r["subsystem"] == "generation"]


def test_core_chat_receipt_shows_the_somatic_band_binding():
    model = DetailedModel("Rest is fine.")
    engine = MyceliumEngine(model)
    session = ChatSession()
    session.physics.energy.stamina = 15.0  # below 20: band (0.4, 0.6) clamps the 0.7 base

    engine.process_input("Tell me something calm.", session)

    [receipt] = _generation_receipts(engine.ledger)
    assert receipt["effect"] == "reply"
    assert "base=0.70 asked=0.60 sent=0.60" in receipt["detail"]
    assert "lp_mean=-1.000" in receipt["detail"]
    assert receipt["degraded"] is False
    assert model.calls[0]["temperature"] == pytest.approx(0.6)
    [trace] = engine.generation_traces
    assert trace.turn == 1 and trace.role == "reply" and trace.result.logprobs


def test_rested_core_chat_leaves_temperature_to_the_client_and_says_so():
    model = DetailedModel("Hello.")
    engine = MyceliumEngine(model)
    engine.process_input("Hi there.", ChatSession())
    [receipt] = _generation_receipts(engine.ledger)
    # No band: the engine asks nothing, the client's default goes out, and the receipt shows both.
    assert "base=0.70 asked=- sent=0.70" in receipt["detail"]


def test_overwritten_temperature_is_visible_as_asked_not_equal_sent():
    ledger = ReceiptLedger()
    ledger.begin_turn()
    call_model(DetailedModel(override=0.7), "p", role="reply", temperature=0.4, base_temperature=0.7, ledger=ledger)
    [receipt] = _generation_receipts(ledger)
    assert "asked=0.40 sent=0.70" in receipt["detail"]


def test_plain_and_mock_clients_still_work_but_claim_nothing_they_did_not_see():
    class OneArg:
        def __init__(self):
            self.prompts = []

        def generate(self, prompt):
            self.prompts.append(prompt)
            return "ok"

    ledger = ReceiptLedger()
    plain = OneArg()
    result = call_model(plain, "p", role="reply", temperature=0.5, ledger=ledger)
    assert result.text == "ok" and plain.prompts == ["p"]
    assert result.backend == "unknown" and result.skipped == ("detail",)
    [receipt] = _generation_receipts(ledger)
    assert "sent=-" in receipt["detail"] and receipt["degraded"] is True

    mock = Mock()
    mock.generate.return_value = "mocked"
    assert call_model(mock, "p", role="reply").text == "mocked"
    assert not mock.generate_detailed.called


def test_ollama_client_requests_and_parses_logprobs(monkeypatch):
    sent_payloads: list[dict] = []
    reply = {"response": " Hi. ", "done_reason": "stop", "prompt_eval_count": 9, "eval_count": 2,
             "total_duration": 5_000_000, "logprobs": OLLAMA_LOGPROBS}

    def fake_urlopen(req, timeout=None):
        sent_payloads.append(json.loads(req.data))
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_urlopen)
    client = OllamaInterface(model="gemma4:12b")

    result = client.generate_detailed("hi", 0.4, logprobs=True)
    assert sent_payloads[-1]["logprobs"] is True and sent_payloads[-1]["top_logprobs"] == 3
    assert result.text == "Hi." and result.sent == {"temperature": 0.4}
    assert (result.prompt_tokens, result.eval_tokens, result.duration_ms) == (9, 2, 5.0)
    assert result.logprobs[0] == TokenLogprob("Hi", -0.25, (("Hi", -0.25), ("Hello", -1.5)))
    assert result.mean_logprob() == pytest.approx(-0.5) and result.skipped == ()

    # The string API is unchanged and does not ask for logprobs.
    assert client.generate("hi") == "Hi."
    assert "logprobs" not in sent_payloads[-1]

    # An Ollama that ignores the flag is reported, not mistaken for "no signal".
    reply.pop("logprobs")
    assert client.generate_detailed("hi", logprobs=True).skipped == ("logprobs",)


def test_logprobs_switch_off_by_env(monkeypatch):
    monkeypatch.setenv(LOGPROBS_ENV, "0")
    model = DetailedModel()
    call_model(model, "p", role="reply")
    assert model.calls[0]["logprobs"] is False


def test_llama_server_skips_logprobs_with_a_degraded_receipt(monkeypatch):
    sent_payloads: list[dict] = []
    reply = {"choices": [{"message": {"content": "Hi."}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 9, "completion_tokens": 2}}

    def fake_urlopen(req, timeout=None):
        sent_payloads.append(json.loads(req.data))
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_urlopen)
    ledger = ReceiptLedger()
    result = call_model(OpenAIInterface(model="qwen4"), "hi", role="reply", temperature=0.3, ledger=ledger)

    assert "logprobs" not in sent_payloads[-1] and "top_logprobs" not in sent_payloads[-1]
    assert result.text == "Hi." and result.skipped == ("logprobs",) and result.eval_tokens == 2
    [receipt] = _generation_receipts(ledger)
    assert receipt["degraded"] is True
    assert "backend=openai" in receipt["detail"] and "skipped=logprobs" in receipt["detail"]


def test_failed_call_keeps_its_sent_values(monkeypatch):
    import urllib.error

    def refuse(req, timeout=None):
        raise urllib.error.URLError("refused")

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", refuse)
    result = OllamaInterface(model="m").generate_detailed("hi", 0.2)
    assert result.text is None and result.sent == {"temperature": 0.2} and "refused" in result.error


def test_parse_ollama_logprobs_drops_malformed_rows():
    assert parse_ollama_logprobs(None) is None
    assert parse_ollama_logprobs([]) is None
    rows = parse_ollama_logprobs([{"token": "a", "logprob": float("nan")}, {"token": "b", "logprob": -1}, "x"])
    assert rows == (TokenLogprob("b", -1.0),)


def test_spore_patch_call_is_receipted_with_its_schema(tmp_path):
    from spore.engine import SporeEngine

    root = tmp_path / "repo"
    root.mkdir()
    (root / "app.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    eng = SporeEngine(db_path=":memory:", workspace=root)
    eng.llm = DetailedModel(json.dumps(
        {"path": "app.py", "old_text": "    return a - b", "new_text": "    return a + b", "rationale": "fix"}
    ))
    eng.process_input("/read app.py")
    assert "[Patch Staged]" in eng.process_input("/patch fix add")

    [receipt] = _generation_receipts(eng.ledger)
    assert receipt["effect"] == "patch" and "base=0.00 asked=0.00 sent=0.00" in receipt["detail"]
    assert eng.llm.calls[0]["response_schema"] is not None
    assert eng.generation_traces[-1].role == "patch"


def test_trace_buffer_is_bounded():
    traces = new_trace_buffer()
    model = DetailedModel()
    for _ in range(traces.maxlen + 5):
        call_model(model, "p", role="reply", traces=traces)
    assert len(traces) == traces.maxlen


def test_seed_reaches_both_backends_and_the_receipt(monkeypatch):
    """P10-01 pairs arms by seed; a seed that never left the client would make every pair noise."""
    payloads: list[dict] = []
    replies = iter([
        {"response": "Hi.", "done_reason": "stop"},
        {"choices": [{"message": {"content": "Hi."}, "finish_reason": "stop"}], "usage": {}},
    ])

    def fake_urlopen(req, timeout=None):
        payloads.append(json.loads(req.data))
        return io.BytesIO(json.dumps(next(replies)).encode())

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", fake_urlopen)
    monkeypatch.setenv(LOGPROBS_ENV, "0")
    ledger = ReceiptLedger()

    ollama = call_model(OllamaInterface(model="m"), "hi", role="reply", temperature=0.5, seed=7, ledger=ledger)
    assert payloads[-1]["options"]["seed"] == 7 and ollama.sent["seed"] == 7
    server = call_model(OpenAIInterface(model="qwen4"), "hi", role="reply", temperature=0.5, seed=7, ledger=ledger)
    assert payloads[-1]["seed"] == 7 and server.sent["seed"] == 7
    assert all("seed=7" in r["detail"] for r in _generation_receipts(ledger))

    # Production calls send no seed, and the receipt does not invent one.
    replies = iter([{"response": "Hi.", "done_reason": "stop"}])
    call_model(OllamaInterface(model="m"), "hi", role="reply", ledger=ledger)
    assert "seed" not in payloads[-1]["options"]
    assert "seed=" not in _generation_receipts(ledger)[-1]["detail"]
