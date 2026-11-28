import json
from unittest.mock import Mock

import pytest

from lichen import checkpoint
from lichen.engine import LichenEngine
from lichen.story import STORY_SCHEMA
from lichen.story_tags import extract_inline_tags
from lichen.tests.test_story import draft


def test_story_schema_places_narration_before_structured_updates():
    props = list(STORY_SCHEMA["properties"].keys())
    assert props.index("narration") < props.index("object_changes")
    assert props.index("narration") < props.index("updates")


def test_extract_inline_tags_strips_all_brackets_including_malformed_and_filters_noise():
    raw = (
        "A [[npc:burly man]] bursts in while [[npc:several patrons]] scatter. "
        "She flips a [[item:silver coin]] and whispers, "
        '"[[quote:Courier|They\'re coming through [[place:the cellar]]!]]" '
        "A broken [[clue:unclosed fragment stays clean and ]] disappears."
    )
    clean, tags = extract_inline_tags(raw, turn=2)

    assert "[[" not in clean and "]]" not in clean
    assert "A burly man bursts in while several patrons scatter." in clean
    assert '"They\'re coming through the cellar!"' in clean
    assert "A broken unclosed fragment stays clean and disappears." in clean

    captured = [(t.kind, t.source, t.text) for t in tags]
    assert ("npc", None, "burly man") in captured
    assert ("item", None, "silver coin") in captured
    assert ("place", None, "the cellar") in captured
    assert ("quote", "Courier", "They're coming through the cellar!") in captured
    # Plural crowds are silently filtered out of NPC tags.
    assert not any(t.kind == "npc" and "patrons" in t.text for t in tags)

    # Offsets point directly to the exact substrings in clean narration.
    for tag in tags:
        assert clean[tag.start:tag.end] == tag.text


def test_extract_inline_tags_collapses_duplicate_leading_article():
    raw = "A [[npc:Bouncer|A broad-shouldered man with a scarred jaw]] stands near the hearth."
    clean, tags = extract_inline_tags(raw, turn=2)
    assert clean == "A broad-shouldered man with a scarred jaw stands near the hearth."
    assert len(tags) == 1
    assert tags[0].source == "Bouncer"
    assert clean[tags[0].start:tags[0].end] == "broad-shouldered man with a scarred jaw"


def test_inline_tags_populate_characters_items_places_and_journal_invisibly(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    tagged_prose = (
        "A [[npc:burly man]] with a scarred jaw bursts in, clutching a [[item:brass lantern]]. "
        "He shouts toward [[place:the cellar]]: "
        '"[[quote:burly man|They\'re coming through the cellar!]]" '
        "Inside the letter you spot: "
        "[[doc:Letter|The debt of the hearth is paid in blood, not gold.]] "
        "[[clue:Boots clatter up the back stairs.]]"
    )
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(
            tagged_prose,
            object_changes=[{"target": "o1", "field": "condition", "before": "sealed", "after": "open"}],
        ),
        json.dumps({"identifications": [], "findings": [], "journal": []}),
    ]

    reply = engine.process_input("I scan the room and check the letter")

    # Player-facing narration has zero tag brackets.
    assert "[[" not in reply and "]]" not in reply
    assert "A burly man with a scarred jaw bursts in, clutching a brass lantern." in reply
    assert "The debt of the hearth is paid in blood, not gold." in reply

    # Persisted Story captured every element deterministically.
    saved = LichenEngine(str(engine.store.path)).story
    chars = {e.name for e in saved.entries if e.kind == "character"}
    objs = {e.name for e in saved.entries if e.kind == "object"}
    places = {p.name for p in saved.scenes}
    assert {"Courier", "Burly man"} <= chars
    assert {"Letter", "Brass lantern"} <= objs
    assert "Cellar" in places

    journal_entries = {(j.category, j.source_label, j.quote) for j in saved.journal}
    assert ("dialogue", "Burly man", "They're coming through the cellar!") in journal_entries
    assert ("document", "Letter", "The debt of the hearth is paid in blood, not gold.") in journal_entries
    assert ("clue", "The Last Table", "Boots clatter up the back stairs.") in journal_entries

    # Inline tag spans survive restart and are append-only in checkpoint verification.
    assert len(saved.inline_tags) == 6
    before = checkpoint.capture(engine)
    tampered = json.loads(json.dumps(before))
    tampered["story"]["inline_tags"] = []
    with pytest.raises(checkpoint.InconsistentTurn):
        checkpoint.verify_turn(before, tampered)
