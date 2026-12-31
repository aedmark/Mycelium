"""Offline tests for Phase 5.3 upgrades across Lichen, Muscaria, Spore, and Unified Hub."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import Mock
from urllib.error import URLError

import hub
from lichen.engine import LichenEngine, _leaves_observation_pending
from lichen.tests.test_story import draft
from muscaria.engine import MuscariaEngine, extract_steering_tags
from spore.engine import SporeEngine


def _get_json(app, path: str) -> tuple[int, dict]:
    async def run():
        msgs = []
        async def recv():
            return {"type": "http.request", "body": b"", "more_body": False}
        async def send(m):
            msgs.append(m)
        await app(
            {"type": "http", "method": "GET", "path": path, "raw_path": path.encode(), "query_string": b"", "headers": []},
            recv,
            send,
        )
        return msgs[0]["status"], json.loads(b"".join(m.get("body", b"") for m in msgs[1:]))
    return asyncio.run(run())


def test_lichen_in_story_password_observation_stall_and_diag(tmp_path, monkeypatch):
    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "lichen.db"))
    engine = LichenEngine(db_path=str(tmp_path / "lichen.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(narration="The sentry nods at the word oak and unbars the latch."),
        '{"identifications": [], "findings": [], "journal": []}',
    ]

    # In-story adventure password is allowed (in_story=True), while real API keys stay blocked.
    reply = engine.process_input("I whisper the password is oak.")
    assert "sentry nods" in reply
    blocked = engine.process_input("My key is sk-" + "x" * 24)
    assert "not sent to the model" in blocked

    # Observation stall guard detects permission-asking stalls on explicit inspection actions.
    assert _leaves_observation_pending("inspect the sealed letter", "Would you like to look closer at the seal?")
    assert not _leaves_observation_pending("walk north", "Would you like to look closer?")

    # ReceiptLedger is populated and exposed on /api/diag.
    from lichen import api as lichen_api
    monkeypatch.setattr(lichen_api, "engine", engine)
    # Use the app's existing route backed by engine.ledger after re-attaching or testing direct ledger.
    sc = engine.ledger.scorecard()
    assert sc["turns"] >= 2
    assert "intake" in sc["subsystems"]


def test_lichen_free_adventure_skips_idempotent_condition_and_retries_distinct_errors(tmp_path):
    engine = LichenEngine(db_path=str(tmp_path / "lichen_retry.db"))
    engine.start_adventure("free", None)
    # Mark o1 (Letter) as already open.
    engine.story = engine.story.model_copy(
        update={
            "entries": [
                e.model_copy(update={"status": "open"}) if e.name == "Letter" else e
                for e in engine.story.entries
            ]
        }
    )
    engine.llm = Mock()
    # Idempotent condition change (before='folded', after='open' when already 'open') commits on attempt 1.
    engine.llm.generate.side_effect = [
        draft(
            narration="The watchman holds the open letter toward the lantern.",
            object_changes=[{"target": "o1", "field": "condition", "before": "folded", "after": "open"}],
        ),
        '{"identifications": [], "findings": [], "journal": []}',
    ]
    reply = engine.process_input("I ask to see the letter.")
    assert "open letter" in reply

    # Two distinct rejections (an unproven move -> an arrival no reading supports) earn a 3rd recovery pass.
    engine.llm.generate.side_effect = [
        draft(
            narration="He taps the letter.",
            object_changes=[{"target": "o1", "field": "custody", "before": "wrong", "after": "in a drawer"}],
        ),
        draft(
            narration="He gestures toward the inner gate.",
            scene="Inner Sanctum",
        ),
        "{}",
        draft(narration="He lowers his lantern and hands you the dispatch to read."),
        '{"identifications": [], "findings": [], "journal": []}',
    ]
    recovered = engine.process_input("I inspect the dispatch.")
    assert "hands you the dispatch" in recovered


def test_muscaria_micro_tags_salvage_and_diag(tmp_path):
    cleaned, hints = extract_steering_tags("[!r] [!k] Sketch a glass greenhouse at dusk.")
    assert cleaned == "Sketch a glass greenhouse at dusk."
    assert len(hints) == 2

    engine = MuscariaEngine(db_path=str(tmp_path / "muscaria.db"))
    engine.motif_mode = "off"  # the replies below are scripted; the juggle would spend two on its forecasts
    engine.llm = Mock()
    engine.llm.generate.return_value = "Three angles shimmer in cold glass."
    reply = engine.process_input("[!r] Sketch a glass greenhouse.")
    assert reply == "Three angles shimmer in cold glass."
    assert "riff boldly" in engine.llm.generate.call_args.args[0]
    assert "[!r]" not in engine.llm.generate.call_args.args[0]

    # Soft crime in 1 of 3 sentences is salvaged on the final attempt instead of full rejection.
    engine.llm.generate.side_effect = [
        "That's a heavy burden. Rain beads on copper gutters. Lantern light pools below.",
        "That's a heavy burden. Rain beads on copper gutters. Lantern light pools below.",
        "That's a heavy burden. Rain beads on copper gutters. Lantern light pools below.",
    ]
    salvaged = engine.process_input("Describe the alley.")
    assert salvaged == "Rain beads on copper gutters. Lantern light pools below."
    assert engine.ledger.scorecard()["turns"] >= 2


def test_spore_point_of_no_return_gate_and_code_safe_low_stamina(tmp_path):
    engine = SporeEngine(db_path=str(tmp_path / "spore.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = "git push --force-with-lease origin main"

    # Irreversible command is held without touching LLM or stamina.
    held = engine.process_input("Run git push --force origin main")
    assert held.startswith("[Gate]")
    assert engine.llm.generate.call_count == 0
    assert engine.physics.energy.stamina == 100.0

    # /confirm executes the queued command.
    confirmed = engine.process_input("/confirm")
    assert "force-with-lease" in confirmed
    assert engine.llm.generate.call_count == 1
    assert "explicitly confirmed" in engine.llm.generate.call_args.args[0]

    # /confirm with nothing pending returns clean notice.
    assert "No irreversible operation" in engine.process_input("/confirm")

    # Low stamina trims extra prose sentences while preserving fenced code untouched.
    engine.physics.energy.stamina = 15.0
    engine.llm.generate.return_value = (
        "Sentence one. Sentence two. Sentence three. Sentence four.\n\n"
        "```python\ndef exact():\n    return 42\n```"
    )
    trimmed = engine.process_input("Show exact().")
    assert "def exact():\n    return 42" in trimmed
    assert "Sentence four." not in trimmed


def test_hub_doctor_and_diag_routes(monkeypatch):
    def offline(*args, **kwargs):
        raise URLError("connection refused")

    monkeypatch.setattr("mycelium.llm.urllib.request.urlopen", offline)
    monkeypatch.setattr("mycelium.doctor._default_get", lambda url, timeout: (_ for _ in ()).throw(OSError("down")))
    hub_app = hub.create_hub_app()

    doc_status, doc = _get_json(hub_app, "/api/hub/doctor")
    assert doc_status == 200
    assert doc["ok"] is False
    assert any(c["name"] == "ollama" for c in doc["checks"])

    diag_status, diag = _get_json(hub_app, "/api/hub/diag")
    assert diag_status == 200
    assert set(diag["apps"].keys()) == {"core", "lichen", "muscaria", "spore"}
    for app_key in ("chat", "lichen", "muscaria", "spore"):
        st, body = _get_json(hub_app, f"/{app_key}/api/diag")
        assert st == 200
        assert "turns" in body
