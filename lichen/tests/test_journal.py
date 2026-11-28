import asyncio
import json
from unittest.mock import Mock

import pytest

from lichen import api, checkpoint
from lichen.engine import LichenEngine
from lichen.story import Story, StoryEntry, story_from_room
from lichen.story_context import narrator_context
from lichen.story_observations import classify
from lichen.tests.test_story import draft


LETTER_QUOTE = "The debt of the hearth is paid in blood, not gold; find the roots before the frost takes hold."
LETTER_PROSE = (
    "The wax seal cracks with a crisp snap as you break the seal. Inside, the parchment is old, "
    "the edges brittle and yellowed, but the script is fresh—dark and elegant. It contains no "
    f"long preamble, only a single sentence written in a sprawling, hurried hand: '{LETTER_QUOTE}' "
    "As your eyes linger on the final word, a heavy thud echoes from the tavern's main floor—a "
    "chair overturning—followed by the sharp, rhythmic clatter of boots hitting the floorboards "
    "and moving toward your corner."
)


def _get_state():
    async def run():
        messages = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            messages.append(message)

        scope = {"type": "http", "method": "GET", "path": "/api/state", "query_string": b"", "headers": []}
        await api.app(scope, receive, send)
        return messages[0]["status"], json.loads(messages[1]["body"])

    return asyncio.run(run())


def test_opening_and_reading_letter_captures_verbatim_quote_deterministically(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    # Even when the narrator only marks Letter as open and the continuity pass returns no journal items,
    # the deterministic document extractor locks the exact quote onto Letter and into story.journal.
    engine.llm.generate.side_effect = [
        draft(
            LETTER_PROSE,
            object_changes=[{"target": "o1", "field": "condition", "before": "sealed", "after": "open"}],
        ),
        json.dumps({"identifications": [], "findings": [], "journal": []}),
    ]

    reply = engine.process_input("I open the letter and read it")
    assert LETTER_QUOTE in reply

    saved = LichenEngine(str(engine.store.path)).story
    assert len(saved.journal) == 1
    entry = saved.journal[0]
    assert entry.category == "document"
    assert entry.source_label == "Letter"
    assert entry.quote == LETTER_QUOTE

    letter = next(item for item in saved.entries if item.kind == "object" and item.name == "Letter")
    assert entry.source_id == letter.entry_id
    assert LETTER_QUOTE in (letter.detail or "")

    context, _ = narrator_context(saved, engine.transcript, "What did the letter say about the frost?")
    assert "Journal (verbatim record):" in context
    assert LETTER_QUOTE in context


def test_observations_record_verbatim_dialogue_and_clues_and_reject_paraphrase():
    courier = StoryEntry(kind="character", name="Courier", status="present", at_scene="The Last Table")
    letter = StoryEntry(kind="object", name="Letter", status="sealed", location="on the table", at_scene="The Last Table")
    story = Story(scene="The Last Table", entries=[courier, letter])
    narration = (
        'She leans in slightly. "I\'m just a vessel for a message that needs to be read." '
        "A chair overturns on the tavern's main floor as boots clatter toward your corner."
    )
    llm = Mock()
    llm.generate.return_value = json.dumps({
        "identifications": [],
        "findings": [],
        "journal": [
            {
                "category": "dialogue",
                "target": "c1",
                "quote": "I'm just a vessel for a message that needs to be read.",
                "note": "Courier disclaims ownership",
                "passage": 2,
            },
            {
                "category": "clue",
                "target": None,
                "quote": "boots clatter toward your corner",
                "note": "Pursuers approaching",
                "passage": 2,
            },
            {
                "category": "pact",
                "target": "c1",
                "quote": "She paraphrased something never actually written here.",
                "note": "Hallucinated quote",
                "passage": 2,
            },
        ],
    })

    updated = classify(llm, story, "Who sent you?", narration, None, 2)
    assert [(j.category, j.source_label, j.quote) for j in updated.journal] == [
        ("dialogue", "Courier", "I'm just a vessel for a message that needs to be read."),
        ("clue", "The Last Table", "boots clatter toward your corner"),
    ]


def test_journal_is_append_only_and_exposed_by_api_state(tmp_path, monkeypatch):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(
            LETTER_PROSE,
            object_changes=[{"target": "o1", "field": "condition", "before": "sealed", "after": "open"}],
        ),
        json.dumps({"identifications": [], "findings": []}),
    ]
    engine.process_input("I open the letter and read it")

    before = checkpoint.capture(engine)
    tampered = json.loads(json.dumps(before))
    tampered["story"]["journal"] = []
    with pytest.raises(checkpoint.InconsistentTurn):
        checkpoint.verify_turn(before, tampered)

    monkeypatch.setattr(api, "engine", engine)
    status, payload = _get_state()
    assert status == 200
    assert len(payload["journal"]) == 1
    assert payload["journal"][0]["quote"] == LETTER_QUOTE
    assert payload["journal"][0]["category"] == "document"


def test_cross_category_duplicate_quotes_are_deduplicated_across_passes(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    tagged_prose = (
        'She leans closer. "[[quote:Courier|The Guild of the Gilded Rose]]" '
        '"[[quote:Courier|They\'ve been tracking the shipment for weeks.]]"'
    )
    engine.llm = Mock()
    # Pass 1 tags "The Guild of the Gilded Rose" as dialogue from Courier;
    # Pass 2 also emits the same exact text as a clue from the scene.
    engine.llm.generate.side_effect = [
        draft(tagged_prose),
        json.dumps({
            "identifications": [],
            "findings": [],
            "journal": [
                {
                    "category": "clue",
                    "target": None,
                    "quote": "The Guild of the Gilded Rose",
                    "note": "Faction mentioned",
                    "passage": 2,
                },
            ],
        }),
    ]

    engine.process_input("Who is hunting you?")
    saved = LichenEngine(str(engine.store.path)).story
    quotes = [j.quote for j in saved.journal]
    assert quotes == ["The Guild of the Gilded Rose", "They've been tracking the shipment for weeks."]
    assert saved.journal[0].category == "dialogue"
    assert saved.journal[0].source_label == "Courier"


def test_semantic_vector_recall_ranks_paraphrased_journal_entry_first(monkeypatch):
    from lichen.story_journal import JournalEntry
    from mycelium.vector_index import OllamaEmbedder

    monkeypatch.delenv("MYCELIUM_EMBED_OFFLINE", raising=False)
    story = Story(
        scene="The Last Table",
        journal=[
            JournalEntry(turn=1, scene="The Last Table", category="clue", source_label="Tavern",
                         quote="The brass lanterns sway overhead in the warm draft."),
            JournalEntry(turn=2, scene="The Last Table", category="document", source_label="Letter",
                         quote=LETTER_QUOTE),
            JournalEntry(turn=3, scene="The Last Table", category="dialogue", source_label="Barkeep",
                         quote="Last call is at midnight sharp."),
        ],
    )

    class StubEmbedder(OllamaEmbedder):
        def embed_batch(self, texts):
            vecs = []
            for text in texts:
                if "winter" in text.lower() or "frost" in text.lower():
                    vecs.append([1.0, 0.0, 0.0])
                elif "midnight" in text.lower():
                    vecs.append([0.0, 1.0, 0.0])
                else:
                    vecs.append([0.0, 0.0, 1.0])
            return vecs

    # Zero lexical overlap ("winter" vs "frost"), yet semantic ranking promotes the Letter quote first.
    context, _ = narrator_context(story, [], "What did the warning say about winter?", embedder=StubEmbedder())
    journal_line = next(line for line in context.splitlines() if line.startswith("Journal (verbatim record):"))
    parsed = json.loads(journal_line.split(": ", 1)[1])
    assert parsed[0]["quote"] == LETTER_QUOTE

