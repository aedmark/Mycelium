import json
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from lichen.engine import LichenEngine
from lichen.story import Story, StoryEntry
from lichen.story_context import narrator_context
from lichen.story_observations import classify
from lichen.tests.test_story import draft


def finding(kind, target, name, passage):
    return {"kind": kind, "target": target, "name": name, "passage": passage}


def test_semantic_changes_commit_and_survive_restart(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    pilot = StoryEntry(kind="character", name="Pilot", status="present", at_scene="Hangar")
    fuse = StoryEntry(kind="object", name="Fuse", location="player")
    engine.story = Story(scene="Hangar", entries=[pilot, fuse])
    text = "The fuse turns to ash. A mechanic interrupts. Vega, the pilot, salutes."
    engine.llm = Mock()
    engine.llm.generate.side_effect = [draft(text), json.dumps({"identifications": [], "findings": [
        finding("destroyed", "o1", None, 1),
        finding("appeared", None, "mechanic", 2),
    ]})]
    assert text in engine.process_input("I finish the repair.")
    saved = LichenEngine(str(engine.store.path)).story
    assert not saved.possessions and not saved.snapshot(datetime.now(timezone.utc)).visible_items
    assert {p["name"].lower() for p in saved.scene_payload()["characters"]} == {"vega", "mechanic"}
    assert saved.entries[0].entry_id == pilot.entry_id and saved.entries[0].name == "Pilot"
    context, _ = narrator_context(saved, engine.transcript, "Where is the fuse, Vega?")
    assert "Vega" in context and "destroyed" in context
    assert all(o.turn == 2 for o in saved.observations)


def test_hooded_figure_who_stops_and_reveals_a_name_joins_the_cast():
    story = Story(scene="The Last Table")
    intro = ("“Who the hell are you?”The hooded figure stops a few feet away from you, their face "
             "still obscured by the shadows of their hood. They turn to Grimgold. 'Stand down, "
             "Grimgold. This doesn't concern you.'")
    llm = Mock()
    llm.generate.return_value = json.dumps({"identifications": [], "findings": []})
    story = story.reconcile_presence(intro)
    story = classify(llm, story, "I sit at the table.", intro, None, 1)
    assert [person["name"] for person in story.scene_payload()["characters"]] == ["Hooded figure"]

    reveal = "The hooded figure, Shadow, nods at your introduction."
    story = story.reconcile_presence(reveal)
    story = classify(llm, story, "My name's Paul.", reveal, None, 2)
    assert [person["name"] for person in story.scene_payload()["characters"]] == ["Shadow"]
    assert story.entries[0].known_as == "Shadow"
    assert story.reviewed_turn == 2


def test_dialogue_reveal_binds_a_pinned_speaker_and_declines_ambiguity():
    hooded = StoryEntry(kind="character", name="Hooded figure", status="present", at_scene="The Last Table")
    grim = StoryEntry(kind="character", name="Grimgold", status="present", at_scene="The Last Table")
    story = Story(scene="The Last Table", entries=[hooded, grim])

    pinned = ("The hooded figure turns back to you, their gaze sharp. 'As for me,' they say, "
              "'you can call me Shadow. I've been watching you, boy.'")
    assert story.reveal_names(pinned).entries[0].known_as == "Shadow"

    curly = ("The hooded figure turns back to you. ‘As for me,’ they say, "
             "‘you can call me Shadow. I’ve been watching you.’")
    assert story.reveal_names(curly).entries[0].known_as == "Shadow"

    ambiguous = "Grimgold and the hooded figure trade a look. ‘Call me Shadow,’ they say."
    assert story.reveal_names(ambiguous).entries[0].known_as is None

    player = "You say, ‘My name is Paul.’"
    assert story.reveal_names(player).entries[0].known_as is None


def test_bare_untagged_dialogue_belongs_to_the_last_named_character():
    hooded = StoryEntry(kind="character", name="Hooded figure", status="present", at_scene="The Last Table")
    grim = StoryEntry(kind="character", name="Grimgold", status="present", at_scene="The Last Table")
    story = Story(scene="The Last Table", entries=[hooded, grim])

    bare = "The hooded figure turns back to you. ‘Call me Shadow.’"
    assert story.reveal_names(bare).entries[0].known_as == "Shadow"

    # Position decides, not entry order: the later name in the same sentence owns the line.
    order = "Grimgold folds his arms, and the hooded figure leans in. ‘Call me Shadow.’"
    bound = story.reveal_names(order)
    assert bound.entries[0].known_as == "Shadow" and bound.entries[1].known_as is None

    # The player is never the speaker of a reveal, and naming only the player binds no one.
    player = "You straighten your coat. ‘My name is Paul.’"
    assert story.reveal_names(player).entries[0].known_as is None

    # A pronoun tag that stays ambiguous must keep declining rather than fall through.
    ambiguous = "Grimgold and the hooded figure trade a look. ‘Call me Shadow,’ they say."
    assert story.reveal_names(ambiguous).entries[0].known_as is None



def test_name_reveal_declines_are_logged_for_live_turns(capsys):
    hooded = StoryEntry(kind="character", name="Hooded figure", status="present", at_scene="The Last Table")
    grim = StoryEntry(kind="character", name="Grimgold", status="present", at_scene="The Last Table")
    scene = [hooded, grim]
    story = Story(scene="The Last Table", entries=scene)

    # A binding is not a decline and stays quiet.
    assert story.reveal_names("The hooded figure turns back to you. ‘Call me Shadow.’").entries[0].known_as == "Shadow"
    assert "Name reveal declined" not in capsys.readouterr().out

    # Replay suppresses the report so saved turns do not re-log old declines.
    assert story.reveal_names("The rain falls. ‘Call me Shadow.’", report=False).entries[0].known_as is None
    assert "Name reveal declined" not in capsys.readouterr().out

    assert story.reveal_names("The rain falls. ‘Call me Shadow.’").entries[0].known_as is None
    assert "Name reveal declined (unattributed): Shadow" in capsys.readouterr().out

    ambiguous = "Grimgold and the hooded figure trade a look. ‘Call me Shadow,’ they say."
    assert story.reveal_names(ambiguous).entries[0].known_as is None
    assert "Name reveal declined (ambiguous): Shadow" in capsys.readouterr().out

    taken = Story(scene="The Last Table", entries=[
        hooded, StoryEntry(kind="character", name="Shadow", status="present", at_scene="The Last Table"),
    ])
    assert taken.reveal_names("The hooded figure turns back to you. ‘Call me Shadow.’").entries[0].known_as is None
    assert "Name reveal declined (collision)" in capsys.readouterr().out


def test_bare_dialogue_reveal_joins_the_cast_through_the_engine(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    narration = "The hooded figure stops a few feet away from you. ‘Call me Shadow.’"
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(narration),
        json.dumps({"identifications": [], "findings": []}),
    ]
    engine.process_input("I sit at the table.")
    names = {person["name"] for person in engine.story.scene_payload()["characters"]}
    assert "Shadow" in names and "Hooded figure" not in names


def test_dialogue_reveal_joins_the_cast_through_the_engine(tmp_path):
    engine = LichenEngine(str(tmp_path / "game.db"))
    engine.start_adventure("free", None)
    narration = ("The hooded figure stops a few feet away from you. ‘As for me,’ they say, "
                 "‘you can call me Shadow. I’ve been watching you, boy.’")
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(narration),
        json.dumps({"identifications": [], "findings": []}),
    ]
    engine.process_input("I sit at the table.")
    assert "Shadow" in {person["name"] for person in engine.story.scene_payload()["characters"]}


def test_failed_attempt_and_invalid_batch_leave_state_intact():
    story = Story(scene="Pier", entries=[StoryEntry(kind="object", name="Ticket", location="player")])
    llm = Mock()
    narration = "The wind tugs at your ticket. You catch it."
    llm.generate.return_value = '{"identifications": [], "findings":[]}'
    assert classify(llm, story, "I try to burn it.", narration, None, 1).possessions == story.possessions
    llm.generate.return_value = json.dumps({"identifications": [], "findings": [
        finding("appeared", None, "guard", 99),
        finding("destroyed", "o1", None, 1),
    ]})
    with pytest.raises(ValueError):
        classify(llm, story, "I try to burn it.", narration, None, 1)
    assert story.possessions and not story.observations

def test_reader_cannot_retire_an_item_from_a_threat_or_failed_action():
    story = Story(scene="Lab", entries=[StoryEntry(kind="object", name="Sample", location="player")])
    text = "You fail to destroy the sample."
    llm = Mock()
    llm.generate.return_value = json.dumps({"identifications": [], "findings": [
        finding("destroyed", "o1", None, 1),
    ]})
    with pytest.raises(ValueError, match="completed"):
        classify(llm, story, "Destroy it.", text, None, 1)
    assert story.possessions and not story.observations

def test_dialogue_survives_invalid_review_and_can_be_reviewed_after_restart(tmp_path):
    path = str(tmp_path / "play.db")
    engine = LichenEngine(path)
    engine.start_adventure("free", None)
    text = "The stranger lowers her hood. ‘Call me Vale.’"
    invalid = json.dumps({"identifications": [], "findings": [finding("appeared", None, "Vale", 90)]})
    engine.llm = Mock()
    engine.llm.generate.side_effect = [draft(text), invalid, invalid]
    assert engine.process_input("Who are you?") == text
    assert engine.llm.generate.call_count == 3
    engine = LichenEngine(path)
    assert engine.transcript[-1] == ("Who are you?", text)
    assert not engine.story.observations
    engine.llm = Mock()
    engine.llm.generate.return_value = json.dumps({"identifications": [], "findings": [
        finding("appeared", None, "Vale", 2)]})
    assert "Reviewed" in engine.process_input("/review")
    assert engine.story.observations[-1].evidence == "‘Call me Vale.’"
    assert engine.story.observations[-1].turn == 2


def test_scene_arrival_registers_entering_npc_without_capturing_scenery():
    courier = StoryEntry(kind="character", name="Courier", status="present", at_scene="The Last Table")
    story = Story(scene="The Last Table", entries=[courier])
    prose = (
        "The heavy thud of the chair and the frantic rhythm of approaching boots draw the eyes of "
        "the few patrons remaining in the dim light. A burly man with a scarred jaw and a stained "
        "leather apron bursts into the common area, his face a mask of alarm. He doesn't head for "
        "your table first; instead, he skids to a halt near the bar, shouting toward the back rooms. "
        '"They\'re coming through the cellar! They\'re coming through!" '
        "A cold gust of wind bursts into the common area behind him."
    )
    updated = story.reconcile_presence(prose)
    names = [person["name"] for person in updated.scene_payload()["characters"]]
    assert names == ["Courier", "Burly man"]



def test_a_rambling_check_is_cut_short_and_not_asked_again():
    from lichen.story import Story
    from mycelium.generation import GenerationResult

    calls = []

    class Rambler:
        def generate_detailed(self, prompt, **kwargs):
            calls.append(kwargs)
            return GenerationResult(text='{"identifications": [', backend="ollama", model="m", done_reason="length")

    story = Story(scene="Clockgate Alley", entries=[])
    with pytest.raises(ValueError, match="unavailable"):
        classify(Rambler(), story, "I read the dispatch.", "You read the dispatch.", None, 1)
    assert len(calls) == 1 and 0 < calls[0]["max_tokens"] <= 2000


@pytest.mark.parametrize("evidence, gone", [
    ("The brass key turns with a sharp click.", False),
    ("You find the brass key, its bow peeling like burnt parchment.", False),
    ("The candle burns low beside you.", False),
    ("The brass key glints as its flame flickers.", False),
    ("The brass key disappears into your coat.", False),
    ("The brass key melts in the forge.", True),
    ("She throws the brass key into the fire.", True),
    ("You drop it in the acid and it dissolves.", True),
])
def test_a_thing_is_used_up_only_when_the_passage_says_it_is_gone(evidence, gone):
    story = Story(scene="Lab", entries=[StoryEntry(kind="object", name="Brass Key", location="player")])
    llm = Mock()
    llm.generate.return_value = json.dumps({"identifications": [], "findings": [finding("consumed", "o1", None, 1)]})
    settled = classify(llm, story, "I use the key.", evidence, None, 1)
    assert bool(settled.possessions) is not gone
    assert bool(settled.observations) is gone
    assert settled.reviewed_turn == 1
