"""Free Adventure settles a narrator's bookkeeping slips and still refuses what would make the record wrong."""

from unittest.mock import Mock

import pytest

from lichen.engine import LichenEngine
from lichen.story import Story, StoryEntry
from lichen.tests.test_story import change, draft, review

REFUSED = "[System] The narrator couldn't continue"


@pytest.fixture
def engine(tmp_path, monkeypatch):
    monkeypatch.setattr("lichen.engine.classify", lambda llm, story, *args: story)
    engine = LichenEngine(str(tmp_path / "play.db"))
    engine.start_adventure("free", None)
    engine.story = Story(scene="Courtyard", entries=[
        StoryEntry(kind="character", name="Watchman", status="present", at_scene="Courtyard"),
        StoryEntry(kind="object", name="Pocket Watch", location="on the bench", at_scene="Courtyard"),
        StoryEntry(kind="object", name="Letter", status="sealed", location="player",
                   detail="Black wax with the mark of an eye."),
        StoryEntry(kind="object", name="Dispatch", location="with a clerk", at_scene="Courtyard"),
    ])
    engine.llm = Mock()
    return engine


def play(engine, action, *replies):
    engine.llm.generate.reset_mock()
    engine.llm.generate.side_effect = replies
    return engine.process_input(action)


def recorded(engine, name):
    return next(entry for entry in engine.story.entries if entry.name == name)


@pytest.mark.parametrize("destination", ["s1", "Courtyard", "the courtyard"])
def test_naming_the_current_scene_as_the_destination_is_staying(engine, destination):
    reply = play(engine, "I wait.", draft("Rain drums on the awning.", scene=destination, companions=["Watchman"]))
    assert reply == "Rain drums on the awning."
    assert engine.story.scene == "Courtyard" and not engine.story.scene_events
    assert engine.llm.generate.call_count == 1


def test_staying_by_name_does_not_hide_a_move_the_prose_makes(engine):
    engine.story = engine.story.model_copy(update={"scenes": [*engine.story.scenes, *Story(scene="Cellar").scenes]})
    moved = draft("You arrive at the cellar.", scene="s1")
    assert play(engine, "I wait.", moved, moved).startswith(REFUSED)
    assert engine.story.scene == "Courtyard"


def test_a_new_place_can_be_named_by_the_number_it_is_about_to_get(engine):
    play(engine, "I go to the mill.", draft("You arrive at the old mill.", scene="s2", places=["Old Mill"]))
    assert engine.story.scene == "Old Mill"


def test_a_proposed_move_the_prose_never_makes_is_settled_as_staying(engine):
    reply = play(engine, "I ask about the cellar.",
                 draft("The watchman nods at the trapdoor and says nothing.", scene="Cellar"), review("stay"))
    assert "nods at the trapdoor" in reply
    assert engine.story.scene == "Courtyard"


def test_a_review_cannot_keep_the_player_here_when_the_prose_takes_them_through(engine):
    narration = "The watchman jerks you through the back door. Behind you, the door slams shut."
    lost = [draft(narration, scene="Alley"), review("stay")]
    assert play(engine, "I follow him.", *lost, *lost).startswith(REFUSED)
    assert engine.story.scene == "Courtyard"
    play(engine, "I follow him.", draft(narration, scene="Alley"), review("move", "Alley behind the Courtyard", 1))
    assert engine.story.scene == "Alley behind the Courtyard"


def test_a_place_heard_from_this_side_is_settled_by_the_review(engine):
    engine.story = engine.story.model_copy(update={"scenes": [*engine.story.scenes, *Story(scene="Cellar").scenes]})
    reply = play(engine, "I listen.", draft("The cellar's trapdoor rattles on its hinges."), review("stay"))
    assert "rattles" in reply
    assert engine.story.scene == "Courtyard"


@pytest.mark.parametrize("before", [None, "None", "Closed", "still wrapped"])
def test_a_wrong_before_is_replaced_by_the_recorded_value_when_the_prose_shows_the_change(engine, before):
    play(engine, "I open the letter.", draft(
        "You break the wax and the letter opens.", object_changes=[change("condition", before, "open", "o2")]))
    assert recorded(engine, "Letter").status == "open"
    event = engine.story.object_events[-1]
    assert (event.before, event.after) == ("sealed", "open")


def test_a_change_meant_for_another_object_leaves_this_one_alone(engine):
    # The narrator wrote about the gate's lock under the pocket watch's reference.
    reply = play(engine, "I try the lock.", draft(
        "The lock clicks open and the gate sighs.", object_changes=[change("condition", "locked", "open", "o1")]))
    assert reply == "The lock clicks open and the gate sighs."
    assert recorded(engine, "Pocket Watch").status is None
    assert not engine.story.object_events


def test_an_empty_record_does_not_take_a_condition_meant_for_something_else(engine):
    play(engine, "I work on the lock.", draft(
        "He watches you set the first tumbler.", object_changes=[change("condition", None, "first tumbler set", "o1")]))
    assert recorded(engine, "Pocket Watch").status is None


def test_an_unproven_move_of_a_named_object_goes_back_to_the_narrator(engine):
    wrong = draft("The watchman frowns at the pocket watch.", object_changes=[change("custody", "in his coat", "c1")])
    right = draft("The watchman lifts the pocket watch.", object_changes=[change("custody", "on the bench", "c1")])
    play(engine, "I wait.", wrong, right)
    assert "custody is 'on the bench'" in engine.llm.generate.call_args.args[0]
    assert recorded(engine, "Pocket Watch").location.startswith("holder:")


def test_a_held_object_is_not_moved_by_a_narrator_that_forgot_who_holds_it(engine):
    forgot = draft("The letter lies on the table.", object_changes=[change("custody", "on a shelf", "on the table", "o2")])
    assert play(engine, "I look around.", forgot, forgot).startswith(REFUSED)
    assert recorded(engine, "Letter").location == "player"


def test_a_recorded_detail_is_not_written_over_by_a_narrator_that_did_not_read_it(engine):
    play(engine, "I look at the letter.", draft(
        "The letter glows.", object_changes=[change("detail", "Plain red wax.", "It glows.", "o2")]))
    assert recorded(engine, "Letter").detail == "Black wax with the mark of an eye."


def test_an_update_of_a_known_object_becomes_the_change_the_prose_shows(engine):
    play(engine, "I open the letter.", draft(
        "The letter cracks open in the rain.",
        {"kind": "object", "name": "Letter", "status": "cracked open", "location": "Courtyard", "detail": "Wet."}))
    letter = recorded(engine, "Letter")
    assert (letter.status, letter.location, letter.detail) == (
        "cracked open", "player", "Black wax with the mark of an eye.")


def test_an_update_that_only_says_an_object_is_here_changes_nothing(engine):
    reply = play(engine, "I wait.", draft(
        "Rain falls on the pocket watch.", {"kind": "object", "name": "Pocket Watch", "status": "present"}))
    assert reply == "Rain falls on the pocket watch."
    assert not engine.story.object_events


@pytest.mark.parametrize("narration", [
    "You take the dispatch and fold it away.",
    "The clerk sighs. The dispatch in your hand is damp.",
])
def test_a_pickup_the_prose_completes_is_recorded_from_the_prose(engine, narration):
    reply = play(engine, "I ask for the dispatch.", draft(narration))
    assert "Added to inventory: Dispatch" in reply
    assert recorded(engine, "Dispatch").location == "player"


@pytest.mark.parametrize("narration", [
    "“You take the dispatch, or you leave,” the clerk says.",
    "The clerk holds the dispatch out of reach.",
])
def test_talk_of_a_pickup_is_not_a_pickup(engine, narration):
    assert not play(engine, "I ask for the dispatch.", draft(narration)).startswith("[System]")
    assert recorded(engine, "Dispatch").location == "with a clerk"


@pytest.mark.parametrize("narration", [
    "If you take the dispatch, the clerk will shout.",
    "You take the dispatch. The clerk snatches it back.",
])
def test_a_pickup_the_program_cannot_be_sure_of_is_not_recorded_by_it(engine, narration):
    assert play(engine, "I ask for the dispatch.", draft(narration), draft(narration)).startswith(REFUSED)
    assert recorded(engine, "Dispatch").location == "with a clerk"


def test_a_thing_the_prose_leaves_where_it_was_is_not_carried_off(engine):
    play(engine, "I take the dispatch.", draft(
        "His eyes slide to the pocket watch on the bench.", object_changes=[change("custody", "on the bench", "player")]))
    assert recorded(engine, "Pocket Watch").location == "on the bench"


@pytest.mark.parametrize("after, held", [("your coat pocket", "player"), ("in player’s apron pocket", "player"), ("with the watchman", "holder:")])
def test_a_holder_put_in_words_is_recorded_as_that_holder(engine, after, held):
    play(engine, "I ask for the watch.", draft(
        "The pocket watch changes hands.", object_changes=[change("custody", "on the bench", after)]))
    assert recorded(engine, "Pocket Watch").location.startswith(held)


def test_narrator_tags_do_not_reach_the_record_or_the_reply(engine):
    reply = play(engine, "I look at the watch.", draft(
        "The pocket watch ticks.", object_changes=[change("detail", None, "[[clue:It runs backward.]]")]))
    assert reply == "The pocket watch ticks.\n\nPocket Watch: It runs backward."
    assert recorded(engine, "Pocket Watch").detail == "It runs backward."


def test_two_updates_of_one_entity_are_read_as_one_unless_they_disagree(engine):
    guard = {"kind": "character", "name": "Guard"}
    play(engine, "I wait.", draft("A guard walks in.", {**guard, "status": "present"}, {**guard, "detail": "Limping."}))
    assert (recorded(engine, "Guard").status, recorded(engine, "Guard").detail) == ("present", "Limping.")
    torn = draft("A guard turns.", {**guard, "status": "present"}, {**guard, "status": "away"})
    assert play(engine, "I wait.", torn, torn).startswith(REFUSED)


def test_a_first_condition_is_recorded_when_the_prose_is_about_that_object(engine):
    unlocked = [change("condition", "locked", "unlocked", "o3")]
    play(engine, "I wait.", draft("The clerk taps the **dispatch**. A lock clicks.", object_changes=unlocked))
    assert recorded(engine, "Dispatch").status == "unlocked"
    play(engine, "I wait.", draft("You watch the door.", object_changes=[change("condition", "shut", "open", "o1")]))
    assert recorded(engine, "Pocket Watch").status is None


def test_a_new_object_can_be_found_and_taken_in_one_turn(engine):
    play(engine, "I take whatever is inside.", draft(
        "Inside lies a ledger. You tuck it under one arm.",
        {"kind": "object", "name": "Ledger", "status": "worn", "location": "in the chest"},
        object_changes=[change("custody", None, "player", "o4")]))
    assert recorded(engine, "Ledger").location == "player"


def test_the_container_is_not_taken_along_with_what_was_in_it(engine):
    play(engine, "I take whatever is inside.", draft(
        "The key turns in the pocket watch and its back springs open.",
        object_changes=[change("custody", "on the bench", "player")]))
    assert recorded(engine, "Pocket Watch").location == "on the bench"


@pytest.mark.parametrize("narration, action", [
    ("The gate swings inward and you step through.", "I push the gate open."),
    ("The watchman pulls a pocket watch from his coat. “You're asking a lot,” he says.", "I ask to borrow the lantern."),
])
def test_a_thing_nobody_handed_over_is_not_added_to_the_inventory(engine, narration, action):
    engine.story = engine.story.model_copy(update={"last_beat": None})
    changes = [change("custody", "on the bench", "player")]
    play(engine, action, draft(narration, object_changes=changes), review("stay"))
    assert recorded(engine, "Pocket Watch").location == "on the bench"


def test_a_thing_handed_over_without_its_name_is_still_taken(engine):
    play(engine, "I nod.", draft("You tuck it under your arm.", object_changes=[change("custody", "on the bench", "player")]))
    assert recorded(engine, "Pocket Watch").location == "player"


def test_a_name_in_bold_is_the_same_object(engine):
    play(engine, "I look.", draft(
        "The [[item:**Pocket Watch**]] ticks.", {"kind": "object", "name": "**Pocket Watch**", "status": "present"}))
    assert [entry.name for entry in engine.story.entries if "Watch" in entry.name and entry.kind == "object"] == ["Pocket Watch"]


def test_empty_and_oversized_fields_do_not_cost_the_turn(engine):
    play(engine, "I look.", draft(
        "A lamp hangs here.",
        {"kind": "object", "name": "Lamp", "status": "x" * 120, "location": "s1", "detail": ""},
        object_changes=[change("condition", None, "")]))
    lamp = recorded(engine, "Lamp")
    assert (lamp.status, lamp.location, lamp.detail) == (None, None, None)


@pytest.mark.parametrize("narration", [
    "The ladder groans. You haul yourself upward and clear the hatch.",
    "The wind bites. You climb the old ladder onto the deck.",
    "The wind bites. The hatch slams shut behind you.",
])
def test_a_told_way_through_is_a_crossing(engine, narration):
    play(engine, "I climb the ladder.", draft(narration, scene="Deck"), review("move", "Deck", 2))
    assert engine.story.scene == "Deck"


def test_a_wrong_starting_place_matters_only_when_the_player_stays(engine):
    engine.story = engine.story.model_copy(update={"scenes": [*engine.story.scenes, *Story(scene="Cellar").scenes]})
    lost = draft("Dust hangs in the air.", origin="s2")
    assert play(engine, "I wait.", lost, lost).startswith(REFUSED)
    play(engine, "I go to the mill.", draft("You arrive at the old mill.", origin="s2", scene="Old Mill"))
    assert engine.story.scene == "Old Mill"
