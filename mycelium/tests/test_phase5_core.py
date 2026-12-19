"""Comprehensive offline tests for Phase 5.1 & 5.2 core primitives and Core Chat safety."""

from __future__ import annotations

import asyncio
import json
from uuid import uuid4

import pytest

from mycelium.api import create_app
from mycelium.chat_intake import credential_key, has_credential, redact, scrub_all
from mycelium.checkin import CheckInState
from mycelium.composer import (
    ResponseValidator,
    clean_invisible_and_homoglyphs,
    has_consecutive_opener_rut,
)
from mycelium.core_engine import ChatSession, MyceliumEngine
from mycelium.distress import CRISIS_LINE, DistressReader, RiskReader, trim_companion_opener
from mycelium.doctor import doctor_report, render_report, run_doctor
from mycelium.gate import MAX_CONSECUTIVE_HOLDS, Nomination, StageArbiter
from mycelium.physics import PhysicsPacket
from mycelium.receipts import ReceiptLedger
from mycelium.somatic_budget import (
    PartnerState,
    clamp_temperature,
    compute_budget,
    format_budget_guidance,
    trim_to_sentence_cap,
    trim_to_word_cap,
)
from mycelium.tests.test_chat_api import StubOllama, post_chat


def _get_json(app, path: str) -> tuple[int, dict]:
    async def run():
        msgs = []
        async def recv():
            return {"type": "http.request", "body": b"", "more_body": False}
        async def send(m):
            msgs.append(m)
        await app(
            {"type": "http", "method": "GET", "path": path, "query_string": b"", "headers": []},
            recv,
            send,
        )
        return msgs[0]["status"], json.loads(msgs[1]["body"])
    return asyncio.run(run())


# --- SomaticBudget & PartnerState ---

def test_partner_state_and_somatic_budget_shapes_caps_and_temperature():
    partner = PartnerState()
    for _ in range(6):
        partner.observe("I'm so exhausted and running on fumes right now.")
    assert partner.exhaustion > 0.6
    budget = compute_budget(stamina=15.0, cortisol=0.85, partner=partner)
    assert budget.sentence_cap == 3
    assert budget.word_cap == 60
    assert budget.closing_question_allowed is False
    assert budget.temperature_band == (0.3, 0.5)
    assert clamp_temperature(0.8, budget) == 0.5
    assert clamp_temperature(0.2, budget) == 0.3
    assert budget.retry_allowance == 1
    guidance = format_budget_guidance(budget)
    assert "Do not end with a question." in guidance
    assert "Never roleplay physical actions" in guidance

    distressed_partner = PartnerState()
    distressed_partner.observe("I feel hopeless and I'm panicking right now.")
    assert distressed_partner.distress >= 0.4
    d_budget = compute_budget(partner=distressed_partner)
    assert d_budget.distressed is True
    assert d_budget.word_cap == 45
    assert d_budget.closing_question_allowed is False


def test_code_fence_safe_word_and_sentence_trimming():
    text = (
        "First prose sentence explains the fix. Second prose sentence adds context. "
        "Third prose sentence is extra padding.\n\n"
        "```python\n"
        "def keep_every_single_word_inside_code_blocks(alpha, beta, gamma, delta):\n"
        "    return alpha + beta + gamma + delta\n"
        "```\n\n"
        "Fourth prose sentence should be dropped."
    )
    trimmed_words = trim_to_word_cap(text, 12)
    assert "def keep_every_single_word_inside_code_blocks" in trimmed_words
    assert "Fourth prose sentence" not in trimmed_words

    trimmed_sents = trim_to_sentence_cap(text, 2)
    assert "First prose sentence" in trimmed_sents
    assert "Second prose sentence" in trimmed_sents
    assert "Third prose sentence" not in trimmed_sents
    assert "def keep_every_single_word_inside_code_blocks" in trimmed_sents


# --- ResponseValidator, Homoglyphs, Opener Rut, Salvage ---

def test_validator_inline_repair_soft_crimes_and_salvage():
    v = ResponseValidator({
        "BANNED_PHRASES": ["delve", "synergy"],
        "CHECK_STOCK_EMPATHY": True,
        "CHECK_NON_SIDING": True,
    })
    assert clean_invisible_and_homoglyphs("h\u200b\u0435llo") == "hello"
    assert v.inline_repair("Great question! You can start with the tests.") == "You can start with the tests."

    # Soft crime in 1 of 3 sentences salvages cleanly.
    draft = "That's a heavy burden to carry. You noticed the pattern early. Let's look at the timeline."
    assert v.find_violation(draft)[0] == "stock_empathy"
    salvaged = v.salvage(draft)
    assert salvaged == "You noticed the pattern early. Let's look at the timeline."

    # Non-siding detection.
    assert v.find_violation("They clearly crossed a major line with you.")[0] == "non_siding"

    # Hard scaffold leak is never salvaged.
    assert v.salvage("[BIOLOGY] Stamina: 90.0. Normal sentence. Another normal sentence.") is None

    # >50% cut is not salvaged.
    assert v.salvage("Let's delve into synergy.") is None

    # Budget-specific rules: stage direction, distress advice, checkin hook, closing question.
    land_budget = compute_budget(checkin_phase="land")
    assert v.find_violation("*sighs* Take a breath.", budget=land_budget)[0] == "stage_direction"
    assert v.find_violation("You should make a plan tomorrow.", budget=land_budget)[0] == "distress_advice"
    assert v.find_violation("Feel free to come back whenever.", budget=land_budget)[0] == "checkin_hook"
    assert v.find_violation("How does that feel?", budget=land_budget)[0] == "closing_question"

    # Opener rut ignores short 3-word stubs and catches repeated 6+ word openers.
    assert not has_consecutive_opener_rut("A direct reply.", "A direct reply.")
    assert has_consecutive_opener_rut(
        "It sounds like you have a busy week ahead.",
        "It sounds like the project took extra time today.",
    )
    assert v.next_pause_line() != v.next_pause_line()


# --- Upgraded chat_intake (Luhn, SSN, Hex, Entropy, in_story, redact, scrub_all) ---

def test_chat_intake_luhn_ssn_entropy_uuid_safety_and_in_story():
    # Luhn-valid test card & SSN.
    assert has_credential("Card 4532-0151-1283-0366")
    assert has_credential("SSN 123-45-6789")
    assert has_credential("hash a1b2c3d4e5f60718293a4b5c6d7e8f90")
    assert has_credential("tok Ab9xK2mPqR7vTz4wYn8cHj5L")

    # Random UUIDs must never false-positive as cards or blobs.
    uuid_payload = json.dumps({"ids": [str(uuid4()) for _ in range(50)]})
    assert not has_credential(uuid_payload)

    # in_story=True allows in-fiction puzzle passwords while still blocking real keys/cards.
    assert has_credential("The password is oak.")
    assert not has_credential("The password is oak.", in_story=True)
    assert has_credential("sk-" + "a" * 24, in_story=True)
    assert has_credential("4532-0151-1283-0366", in_story=True)

    # Key screening respects metadata allowlist.
    assert credential_key("api_key")
    assert credential_key("user_password")
    assert not credential_key("password_hint")
    assert not credential_key("password_manager")

    # Redact and scrub_all.
    redacted = redact("Use card 4532-0151-1283-0366 and SSN 123-45-6789")
    assert "4532" not in redacted and "123-45-6789" not in redacted
    scrubbed = scrub_all({"api_key": "raw-val", "password_hint": "pet name", "nested": ["SSN 123-45-6789"]})
    assert scrubbed["api_key"] == "[withheld: credential]"
    assert scrubbed["password_hint"] == "pet name"
    assert "123-45-6789" not in scrubbed["nested"][0]


# --- Homeostasis, ReceiptLedger, Doctor ---

def test_physics_homeostasis_and_receipt_ledger_scorecard():
    pkt = PhysicsPacket.void_state()
    pkt.energy.cortisol = 0.9
    pkt.energy.dopamine = 0.8
    pkt.settle_homeostasis(decay_rate=0.5)
    assert pkt.energy.cortisol == pytest.approx(0.5)
    assert pkt.energy.dopamine == pytest.approx(0.45)

    ledger = ReceiptLedger()
    ledger.expect("intake", "recall", "ghost")
    ledger.begin_turn()
    ledger.record("intake", "ok", result_count=1)
    ledger.record("recall", "fallback", result_count=0, degraded=True)
    sc = ledger.scorecard()
    assert sc["turns"] == 1
    assert sc["silent"] == ["ghost"]
    assert sc["chronic_degraded"] == ["recall"]
    assert sc["chronic_empty"] == ["recall"]


def test_doctor_offline_and_online_mocked(monkeypatch):
    monkeypatch.setenv("MYCELIUM_DEFAULT_MODEL", "gemma4:12b")
    def fake_get_ok(url: str, timeout: float):
        return 200, {"models": [{"name": "gemma4:12b"}, {"name": "nomic-embed-text:latest"}]}

    def fake_post_ok(url: str, body: dict, timeout: float):
        if url.endswith("/api/embed"):
            return 200, {"embeddings": [[0.1, 0.2, 0.3]]}
        return 200, {"response": "ok"}

    report = doctor_report(
        host="http://127.0.0.1:11434",
        probe_chat=True,
        get=fake_get_ok,
        post=fake_post_ok,
        find_spec=lambda name: object(),
    )
    assert report["ok"] is True
    assert all(c["status"] in {"OK", "WARN", "INFO"} for c in report["checks"])
    assert any(c["name"] == "chat_model" and c["status"] == "OK" for c in report["checks"])
    assert any(c["name"] == "embeddings" and c["status"] == "OK" for c in report["checks"])
    rendered = render_report(run_doctor(get=fake_get_ok, post=fake_post_ok, find_spec=lambda _: object()))
    assert "[OK" in rendered

    def fake_get_down(url: str, timeout: float):
        raise OSError("connection refused")

    down_report = doctor_report(get=fake_get_down, find_spec=lambda _: object())
    assert down_report["ok"] is False
    assert any(c["name"] == "ollama" and c["status"] == "FAIL" for c in down_report["checks"])


# --- StageArbiter ---

def test_stage_arbiter_caps_consecutive_holds_grace_and_distress_shield():
    arbiter = StageArbiter()
    nom = Nomination(gate="overload", reason="Pause for a beat.", magnitude=0.8)

    # First two holds succeed; third hits MAX_CONSECUTIVE_HOLDS and yields SPEAK.
    for _ in range(MAX_CONSECUTIVE_HOLDS):
        assert arbiter.negotiate([nom]).action == "HOLD"
    assert arbiter.negotiate([nom]).action == "SPEAK"

    # Grace window suppresses immediate follow-up holds.
    assert arbiter.negotiate([nom]).action == "SPEAK"

    # D-029 distress shield blocks non-safety holds when distress >= 0.4, allows bypass_distress.
    fresh = StageArbiter()
    assert fresh.negotiate([nom], distress=0.6).action == "SPEAK"
    safety = Nomination(gate="safety", reason="Stop.", magnitude=1.0, bypass_distress=True)
    assert fresh.negotiate([nom, safety], distress=0.6).action == "HOLD"


# --- Bounded /checkin, DistressReader, RiskReader, Core Chat API ---

def test_bounded_checkin_is_ephemeral_until_explicit_keep_and_diag_works(tmp_path):
    model = StubOllama("I hear you.", "Take your time.", "Glad we checked in.")
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")

    # Start a 3-turn check-in.
    status, opened = post_chat(app, message="/checkin 3")
    assert status == 200
    assert "Checking in for 3 turns" in opened["response"]
    assert opened["exchanges_count"] == 0
    assert opened["checkin"]["active"] is True
    assert opened["checkin"]["phase"] == "settle"
    sid = opened["session_id"]

    # Turn 1 (settle), Turn 2 (wind), Turn 3 (land).
    s1, r1 = post_chat(app, message="Long day at work.", session_id=sid, expected_exchanges=0)
    assert s1 == 200 and r1["exchanges_count"] == 0 and r1["checkin"]["phase"] == "wind"

    s2, r2 = post_chat(app, message="Just needed a quiet minute.", session_id=sid, expected_exchanges=0)
    assert s2 == 200 and r2["exchanges_count"] == 0 and r2["checkin"]["phase"] == "land"

    s3, r3 = post_chat(app, message="Feeling a bit steadier now.", session_id=sid, expected_exchanges=0)
    assert s3 == 200
    assert "Nothing was saved to your history" in r3["response"]
    assert r3["checkin"]["active"] is False
    assert r3["checkin"]["can_keep"] is True

    # Verify SQLite has ZERO check-in messages persisted before /checkin keep.
    _, resumed = post_chat(app, "/api/chat/resume", session_id=sid)
    assert resumed["exchanges"] == []

    # Opt-in /checkin keep persists all 3 exchanges.
    sk, rk = post_chat(app, message="/checkin keep", session_id=sid, expected_exchanges=0)
    assert sk == 200 and rk["exchanges_count"] == 3
    _, resumed_after = post_chat(app, "/api/chat/resume", session_id=sid)
    assert len(resumed_after["exchanges"]) == 3

    # GET /api/diag exposes ReceiptLedger scorecard with zero silent subsystems.
    diag_status, diag = _get_json(app, "/api/diag")
    assert diag_status == 200
    assert diag["turns"] >= 4
    assert diag["silent"] == []


def test_distress_reader_risk_reader_and_companion_opener_trimmer(tmp_path):
    # DistressReader is off by default and parses digits when enabled.
    off_reader = DistressReader(StubOllama("8"), enabled=False)
    assert off_reader.read("Everything hurts") == 0.0

    on_reader = DistressReader(StubOllama("3", "7"), enabled=True)
    assert on_reader.read("Fine") == 0.0
    assert on_reader.read("Overwhelmed") == pytest.approx(7 / 9)

    # RiskReader detects acute phrase and 2-hit sliding window, returns fixed CRISIS_LINE with no LLM call.
    model = StubOllama("Should never be called.")
    engine = MyceliumEngine(model)
    session = ChatSession()
    session.checkin.start(4)
    session.checkin.record_turn("Earlier", "Listening.")

    reply = engine.process_input("I want to kill myself tonight.", session)
    assert reply == CRISIS_LINE
    assert model.prompts == []
    assert session.checkin.active is False
    assert session.checkin.pending_keep == []

    # Sliding-window watch escalates on 2nd hit within window.
    risk = RiskReader(enabled=False)
    assert risk.assess("I feel like there is nothing left for me.")[0] is False
    assert risk.assess("I wish I wasn't here anymore.") == (True, "window")

    # Companion opener trimmer removes robotic snapshot preamble.
    assert trim_companion_opener("Based on your saved Lichen snapshot, you are in the Hall.") == "You are in the Hall."


def test_consecutive_closing_question_cooldown_breaks_interview_loop():
    model = StubOllama(
        "Vidalia onions have a distinct flavor.\n\nDo you have a favorite way to prepare them?",
        "Sauteed onions build great depth.\n\nDo you make your pickled onions at home or buy them?",
        "Homemade pickled onions have a much better crunch.\n\nDo you prefer brisket sliced or shredded?",
    )
    engine = MyceliumEngine(model)
    session = ChatSession()

    # Turn 1 may end with a question.
    r1 = engine.process_input("I'm from Vidalia, GA.", session)
    assert r1.endswith("?")

    # Turn 2 sees Turn 1 ended with '?' -> cooldown disallows closing question & trims tacked-on tail at 0ms.
    r2 = engine.process_input("I like sauteed onions and pickled onions on brisket nachos.", session)
    assert "Do not end with a question." in model.prompts[-1]
    assert not r2.endswith("?")
    assert r2 == "Sauteed onions build great depth."

    # Turn 3 sees Turn 2 did NOT end with '?' -> questions are allowed again naturally.
    r3 = engine.process_input("My wife makes them sometimes!", session)
    assert "Do not end with a question." not in model.prompts[-1]
    assert r3.endswith("?")
