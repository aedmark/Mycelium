"""Generation receipts: what the engine asked the model for, what it sent, and what came back (P10-00).

BoneAmanita's chemistry-to-sampling mapping was computed every turn and overwritten before it reached
the model, and a later bug sampled at temperature 0 for five days unnoticed (parent Track D, D-010).
Every model call therefore leaves a receipt that separates three values:

- ``base``: what the caller would use with no somatic state (for example Core Chat's 0.7).
- ``asked``: what the caller passed after somatic clamping (the band at work).
- ``sent``: what the backend client actually put on the wire.

``base != asked`` shows a band binding; ``asked != sent`` shows a channel being overwritten.
A channel the backend cannot honour (logprobs on llama-server, Q-F) is listed in ``skipped`` and
the receipt is degraded, so a missing signal is visible instead of silent.
"""

from __future__ import annotations

import math
import os
from collections import deque
from dataclasses import dataclass, field
from typing import Any

LOGPROBS_ENV = "MYCELIUM_LOGPROBS"
DEFAULT_TOP_LOGPROBS = 3
TRACE_CAPACITY = 64


@dataclass(frozen=True)
class TokenLogprob:
    token: str
    logprob: float
    top: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True)
class GenerationResult:
    """One model call as the backend client saw it."""

    text: str | None
    backend: str
    model: str
    sent: dict[str, Any] = field(default_factory=dict)
    done_reason: str | None = None
    prompt_tokens: int | None = None
    eval_tokens: int | None = None
    duration_ms: float | None = None
    logprobs: tuple[TokenLogprob, ...] | None = None
    skipped: tuple[str, ...] = ()
    error: str | None = None
    # Reasoning (P10-07): what the app asked for and what went on the wire. ``None`` means the field was not
    # sent, so the model decided; a rejected or ignored request shows up as asked != sent.
    think_asked: Any = None
    think_sent: Any = None
    reasoning_chars: int = 0
    # Whether the model has a reasoning mode at all (Ollama capabilities); None when the backend cannot say.
    reasoning_supported: bool | None = None
    # Reasoning arrived inline in the reply and was stripped before anyone saw it.
    reasoning_leaked: bool = False

    def mean_logprob(self) -> float | None:
        if not self.logprobs:
            return None
        return sum(t.logprob for t in self.logprobs) / len(self.logprobs)

    def min_logprob(self) -> float | None:
        if not self.logprobs:
            return None
        return min(t.logprob for t in self.logprobs)


@dataclass(frozen=True)
class GenerationTrace:
    """A ``GenerationResult`` placed in its turn, with the caller's side of the temperature story."""

    turn: int
    role: str
    attempt: int
    base_temperature: float | None
    asked_temperature: float | None
    result: GenerationResult


def logprobs_enabled() -> bool:
    """Capture logprobs unless ``MYCELIUM_LOGPROBS=0``: measured cost was ~6% decode speed on gemma4:12b, ~2% on qwen4."""
    return os.environ.get(LOGPROBS_ENV, "1").strip() not in {"0", "false", "no", "off"}


def parse_ollama_logprobs(raw: Any) -> tuple[TokenLogprob, ...] | None:
    """Turn Ollama's ``logprobs`` array into ``TokenLogprob`` rows; ``None`` when absent or malformed."""
    if not isinstance(raw, list):
        return None
    rows: list[TokenLogprob] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        token, value = item.get("token"), item.get("logprob")
        if not isinstance(token, str) or not isinstance(value, (int, float)) or not math.isfinite(value):
            continue
        top: list[tuple[str, float]] = []
        for alt in item.get("top_logprobs") or ():
            if isinstance(alt, dict) and isinstance(alt.get("token"), str) and isinstance(alt.get("logprob"), (int, float)):
                top.append((alt["token"], float(alt["logprob"])))
        rows.append(TokenLogprob(token=token, logprob=float(value), top=tuple(top)))
    return tuple(rows) if rows else None


def _fmt(value: float | None) -> str:
    return "-" if value is None else f"{value:.2f}"


def think_label(value: Any) -> str:
    if value is None:
        return "model"
    if value is True:
        return "on"
    if value is False:
        return "off"
    return str(value)


def receipt_detail(trace: GenerationTrace) -> str:
    """Compact one-line receipt (the ledger caps details at 240 characters)."""
    r = trace.result
    sent_t = r.sent.get("temperature")
    parts = [
        f"base={_fmt(trace.base_temperature)}",
        f"asked={_fmt(trace.asked_temperature)}",
        f"sent={_fmt(sent_t if isinstance(sent_t, (int, float)) else None)}",
        f"backend={r.backend}",
        f"model={r.model or '-'}",
        f"done={r.done_reason or '-'}",
        f"eval={r.eval_tokens if r.eval_tokens is not None else '-'}",
    ]
    cap = r.sent.get("num_predict", r.sent.get("max_tokens"))
    if cap is not None:
        parts.append(f"cap={cap}")
    asked = think_label(r.think_asked)
    # A model with no reasoning mode was sent nothing because it has nothing to switch: say "none".
    sent = "none" if r.think_sent is None and r.reasoning_supported is False else think_label(r.think_sent)
    parts.append(f"think={asked}" if asked == sent else f"think={asked}>{sent}")
    if r.reasoning_chars:
        parts.append(f"reasoned={r.reasoning_chars}c")
    if r.reasoning_leaked:
        parts.append("leak_stripped")
    if r.sent.get("seed") is not None:
        parts.append(f"seed={r.sent['seed']}")
    mean = r.mean_logprob()
    parts.append(f"lp_mean={mean:.3f}" if mean is not None else "lp=none")
    if r.skipped:
        parts.append("skipped=" + ",".join(r.skipped))
    if trace.attempt:
        parts.append(f"attempt={trace.attempt}")
    return " ".join(parts)


def call_model(
    llm: Any,
    prompt: str,
    *,
    role: str,
    temperature: float | None = None,
    base_temperature: float | None = None,
    response_schema: dict | None = None,
    ledger: Any = None,
    traces: deque | None = None,
    attempt: int = 0,
    max_tokens: int | None = None,
    seed: int | None = None,
    images: Any = None,
    want_logprobs: bool | None = None,
) -> GenerationResult:
    """Call ``llm`` and leave a ``generation`` receipt.

    Clients with ``generate_detailed`` report what they sent. Older clients and test doubles that only
    have ``generate`` still work; their result says ``backend="unknown"`` and lists ``detail`` as
    skipped, so a receipt never claims a ``sent`` value nobody observed.
    ``want_logprobs`` overrides the setting, for a caller that needs to know how sure the model was.
    Exceptions from the client propagate unchanged, so callers keep their existing outage handling.
    """
    if want_logprobs is None:
        want_logprobs = logprobs_enabled()
    # Look on the class, not the instance: a bare ``Mock()`` answers every attribute name.
    result: Any = None
    if callable(getattr(type(llm), "generate_detailed", None)):
        kwargs: dict[str, Any] = {"logprobs": want_logprobs}
        if temperature is not None:
            kwargs["temperature"] = temperature
        if response_schema is not None:
            kwargs["response_schema"] = response_schema
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if seed is not None:
            kwargs["seed"] = seed
        if images:
            kwargs["images"] = images
        result = llm.generate_detailed(prompt, **kwargs)
    if not isinstance(result, GenerationResult):
        result = _call_plain(llm, prompt, temperature, response_schema, images)

    trace = GenerationTrace(
        turn=ledger.current_turn if ledger is not None else 0,
        role=role,
        attempt=attempt,
        base_temperature=base_temperature,
        asked_temperature=temperature,
        result=result,
    )
    if traces is not None:
        traces.append(trace)
    if ledger is not None:
        ledger.record(
            "generation",
            role,
            result_count=1 if result.text else 0,
            degraded=bool(result.skipped) or result.error is not None,
            detail=receipt_detail(trace),
        )
    return result


def _call_plain(
    llm: Any, prompt: str, temperature: float | None, response_schema: dict | None, images: Any = None
) -> GenerationResult:
    kwargs: dict[str, Any] = {}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if response_schema is not None:
        kwargs["response_schema"] = response_schema
    if images:
        kwargs["images"] = images
    try:
        text = llm.generate(prompt, **kwargs)
    except TypeError:
        # 1-arg test doubles predate the keyword arguments.
        text = llm.generate(prompt)
    return GenerationResult(
        text=text if text is None else str(text),
        backend="unknown",
        model=str(getattr(llm, "model", "") or ""),
        skipped=("detail",),
    )


def new_trace_buffer() -> deque:
    return deque(maxlen=TRACE_CAPACITY)
