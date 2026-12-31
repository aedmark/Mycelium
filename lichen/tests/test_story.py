import asyncio
import json
import sqlite3
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from lichen import checkpoint
from lichen.engine import LichenEngine
from lichen.story import Story, StoryEntry
from lichen.story_context import narrator_context
from mycelium.tests.test_chat_api import post_chat

@pytest.fixture(autouse=True)
def narrator_only(monkeypatch):
    # These fixtures script the narrator and scene auditor. Semantic readings
    # have their own transport, failure, and restart fixtures in test_observations.
    monkeypatch.setattr("lichen.engine.classify", lambda llm, story, *args: story)


LAST_TABLE_PICKUP = (
    "You reach out and take the letter from the table. The courier watches you, her eyes "
    "darting nervously towards the hooded figure in the corner who seems to be watching your "
    "exchange intently. The tavern's fire crackles, casting an orange glow on the sealed envelope."
)
LAST_TABLE_MESSAGE = "Urgent: Meet me at the Old Mill tomorrow night. I have information about your father. Come alone. -A Friend"
LAST_TABLE_READ = (
    "You tear open the envelope, revealing a single sheet of parchment. The ink is smudged, "
    "as if written in haste. The letter reads:\n\n"
    f"*{LAST_TABLE_MESSAGE}*\n\n"
    "The hooded figure in the corner stiffens, their gaze locked onto you."
)
STALE_COURIER_POSE = "The courier's gaze sharpens, her hand still hovering over the letter."


def change(field, before, after, target="o1"):
    return {"target": target, "field": field, "before": before, "after": after}


def draft(narration, *updates, scene=None, origin="s1", places=(), companions=(), object_changes=(), clarification=None):
    return json.dumps({
        "narration": narration,
        "scene": {"origin": origin, "destination": scene, "places": places, "companions": companions},
        "updates": updates,
        "object_changes": object_changes,
        "clarification": clarification,
    })


def review(outcome, destination=None, witness=0, companions=()):
    return json.dumps({"outcome": outcome, "destination": destination, "witness": witness, "companions": companions})


def test_shared_stamina_colors_pacing_and_saves_last_beat(tmp_path):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "Invalid draft",
        draft("You pocket the letter.", object_changes=[change("custody", "on the table", "player")]),
        draft("You arrive at the old mill. Inside, a lever clatters.", scene="Old Mill"),
    ]
    assert "pocket the letter" in engine.process_input("I pocket the letter.")
    assert engine.physics.energy.stamina == 98.8
    assert all("room for a fuller beat" in call.args[0] for call in engine.llm.generate.call_args_list)
    engine.physics.energy.stamina = 0.5
    assert "clatters" in engine.process_input("I arrive at the old mill.")
    assert engine.physics.energy.stamina == 0
    prompt = engine.llm.generate.call_args.args[0]
    assert "shared stamina is low" in prompt
    assert "[BIOLOGY]" not in prompt
    resumed = LichenEngine(str(engine.store.path))
    assert resumed.story.scene == "Old Mill"
    assert [item.name for item in resumed.story.possessions] == ["Letter"]
    assert resumed.physics.energy.stamina == 0


def test_exhausted_table_can_recall_and_choose_a_saved_pause(tmp_path, monkeypatch):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    engine.physics.energy.stamina = 0
    engine.story.entries[-1].detail = "The courier plans to meet her source at the mill at sunset."
    engine.llm = Mock()
    engine.llm.generate.return_value = draft("The courier plans to meet her source at sunset.")
    _, stalled = post_chat(api.app, message="I leave the tavern.")
    assert stalled["response"] == "[System] The table is out of stamina. Choose Pause play to recover."
    assert "Pause play" in stalled["starter_actions"]
    engine.llm.generate.assert_not_called()

    _, recalled = post_chat(api.app, message="Remind me what the courier planned.")
    assert "sunset" in recalled["response"]
    assert recalled["vitals"]["stamina"] == 0
    assert "read-only recall request" in engine.llm.generate.call_args.args[0]
    assert "shared stamina is low" not in engine.llm.generate.call_args.args[0]

    request_id = str(uuid4())
    _, paused = post_chat(api.app, message="Pause play", request_id=request_id)
    assert paused["vitals"]["stamina"] == 45
    assert "Pause play" not in paused["starter_actions"]
    assert engine.llm.generate.call_count == 1
    resumed = LichenEngine(database)
    assert resumed.story.scene == "The Last Table"
    assert resumed.process_input("Pause play", request_id) == paused["response"]
    assert sum(message == "Pause play" for message, _ in resumed.transcript) == 1
    assert "enough stamina" in resumed.process_input("Pause play")
    assert resumed.physics.energy.stamina == 45


def test_combined_pickup_and_dismissal_repairs_draft_and_commits_once(tmp_path):
    engine = LichenEngine(str(tmp_path / "play.db"))
    engine.start_adventure("free", None)
    narration = ("You take the letter, its wax seal still intact, and nod to the courier. "
                 "She slips out of the booth, her hood obscuring her face once more. "
                 "The tavern door swings shut behind her.")
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(narration),
        draft(narration, object_changes=[change("custody", "on the table", "player")]),
    ]
    action = "I take the letter and dismiss her"
    assert narration in engine.process_input(action)
    assert '"before":"on the table","after":"player"' in engine.llm.generate.call_args.args[0]
    saved = LichenEngine(str(engine.store.path))
    assert [item.name for item in saved.story.possessions] == ["Letter"]
    assert saved.story.scene == "The Last Table"
    assert not saved.story.scene_payload()["characters"]
    assert sum(text == action for text, _ in saved.transcript) == 1


def test_last_table_keeps_departure_open_letter_and_possession_through_restart(tmp_path, monkeypatch):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.llm = Mock()
    status, state = post_chat(api.app, "/api/adventure/start", mode="free", opening="preset")
    assert status == 200
    assert state["inventory"] == []
    assert "Sealed letter on the table." in state["room"]["pois"]
    courier_id = state["room"]["characters"][0]["id"]
    engine.llm.generate.side_effect = [
        draft('“They call him the Shadow Duke,” the courier whispers.',
              {"kind": "fact", "name": "Sender", "detail": "The courier named the Shadow Duke."}),
        draft("You watch the courier leave, blending into the crowd outside.",
              {"kind": "character", "name": "Courier", "status": "away"}),
        draft("You tear open the envelope. The message warns you about a hooded man.",
              object_changes=[change("condition", "sealed", "open"),
                              change("detail", None, "The letter warns about a hooded man.")]),
        draft("A man sits in the far corner. The sealed letter is still on the table.",
              {"kind": "object", "name": "Sealed letter", "status": "sealed"}),
        draft("A man sits in the far corner, his face hidden by a hood.",
              {"kind": "character", "name": "Hooded figure", "status": "present"}),
        draft("You fold the letter and slip it into your pocket.",
              object_changes=[change("custody", "on the table", "player")]),
    ]
    for message in [
        "I ask her who sent her",
        "Let her go. Surely someone here knows more",
        "I open the sealed letter",
        "I look around to see if anyone is watching; especially a hooded figure",
    ]:
        _, state = post_chat(api.app, message=message)
        assert not state["response"].startswith("[System]")
    assert "sealed letter" not in state["response"]
    assert "Open letter on the table." in state["room"]["pois"]
    assert "Letter: The letter warns about a hooded man." in state["room"]["pois"]
    assert [person["name"] for person in state["room"]["characters"]] == ["Hooded figure"]
    assert state["inventory"] == []

    request_id = str(uuid4())
    action = "I pick up the letter and put it in my pocket."
    _, picked_up = post_chat(api.app, message=action, request_id=request_id)
    assert picked_up["inventory"] == ["Letter"]
    resumed = LichenEngine(database)
    monkeypatch.setattr(api, "engine", resumed)
    resumed.llm = Mock()
    _, replayed = post_chat(api.app, message=action, request_id=request_id)
    assert replayed["response"] == picked_up["response"]
    assert resumed.process_input("What am I carrying?") == "You're carrying Letter."
    resumed.llm.generate.assert_not_called()
    saved = json.loads(asyncio.run(api.download_adventure()).body)
    entries = {entry["name"]: entry for entry in saved["story"]["entries"]}
    assert entries["Letter"]["status"] == "open"
    assert entries["Letter"]["detail"] == "The letter warns about a hooded man."
    assert entries["Courier"]["entry_id"] == courier_id
    assert entries["Courier"]["status"] == "away"
    assert post_chat(api.app, "/api/adventure/start", mode="text", opening="preset", replace=True)[0] == 200
    assert post_chat(api.app, "/api/adventure/open", **saved)[1]["inventory"] == ["Letter"]


@pytest.mark.parametrize("pickup", [
    LAST_TABLE_PICKUP,
    "You reach out and grasp the letter before the courier can react.",
    "You reach for the letter and take it.",
    "You reach for the letter. The courier hesitates, then lets it go, her fingers brushing yours briefly.",
], ids=["take", "grasp", "take-pronoun", "release-into-reach"])
def test_last_table_reach_and_take_commits_the_narrated_pickup(tmp_path, monkeypatch, pickup):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("Her hand hovers over the letter. A hooded figure steps inside."),
        draft("You reach out and take a closer look at the letter."),
        draft("You reach out and try to take the letter. The courier blocks your hand."),
        draft(pickup, object_changes=[change("custody", "on the table", "player")]),
    ]
    assert not post_chat(api.app, message="Tell her we know each other")[1]["inventory"]
    assert not post_chat(api.app, message="I look at the letter")[1]["inventory"]
    assert not post_chat(api.app, message="I take the letter")[1]["inventory"]
    status, result = post_chat(api.app, message="I take the letter")
    assert status == 200
    assert result["response"] == f"{pickup}\n\nAdded to inventory: Letter"
    assert result["inventory"] == ["Letter"]
    assert "Sealed letter on the table." not in result["room"]["pois"]
    resumed = LichenEngine(database)
    assert [(entry.name, entry.status) for entry in resumed.story.possessions] == [("Letter", "sealed")]


@pytest.mark.parametrize("later_return", [False, True])
def test_version_one_save_repairs_a_missed_letter_pickup(tmp_path, later_return):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    old_save = checkpoint.capture(engine)
    old_save["story"]["version"] = 1
    old_save["transcript"].append(("I take the letter", LAST_TABLE_PICKUP))
    if later_return:
        old_save["transcript"].append(("I put the letter back", "You set the sealed letter back on the table."))
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, old_save)

    resumed = LichenEngine(database)
    assert [item.name for item in resumed.story.possessions] == ([] if later_return else ["Letter"])
    assert resumed.transcript == old_save["transcript"]
    assert resumed.store.get_record(checkpoint.CHECKPOINT_KEY)["story"]["version"] == 6


def test_courier_conversation_honors_the_held_and_read_letter(tmp_path, monkeypatch):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("The courier hesitates. Her hand hovers over the letter.",
              {"kind": "character", "name": "Courier", "status": "present",
               "detail": "She seems uneasy. Her hand hovers over the letter."}),
        draft(LAST_TABLE_PICKUP, object_changes=[change("custody", "on the table", "player")]),
        draft(LAST_TABLE_READ,
              object_changes=[change("condition", "sealed", "open"), change("detail", None, LAST_TABLE_MESSAGE)]),
        draft(STALE_COURIER_POSE + ' “That one has been following me all night.”'),
        draft('The courier glances at the hooded figure. “They were outside my lodgings, too.”'),
    ]
    post_chat(api.app, message="Tell her we know each other")
    _, after_pickup = post_chat(api.app, message="I take the letter")
    assert after_pickup["room"]["characters"][0]["description"] == "She seems uneasy."
    _, after_read = post_chat(api.app, message="Read letter")
    assert after_read["inventory"] == ["Letter"]
    assert engine.story.possessions[0].status == "open"
    assert engine.story.possessions[0].detail == LAST_TABLE_MESSAGE
    _, reply = post_chat(api.app, message="Ask the courier if they're being followed")
    assert "outside my lodgings" in reply["response"]
    assert reply["inventory"] == ["Letter"]
    initial_prompt, retry_prompt = [call.args[0] for call in engine.llm.generate.call_args_list[-2:]]
    assert "hovers over the letter" not in initial_prompt
    assert '"location":"player"' in initial_prompt
    assert "Continue from its current custody" in retry_prompt
    assert "Her hand hovers over the letter." in engine.transcript[1][1]

    resumed = LichenEngine(database)
    assert resumed.story.possessions[0].status == "open"
    assert resumed.story.possessions[0].detail == LAST_TABLE_MESSAGE
    resumed.llm = Mock()
    resumed.llm.generate.return_value = draft("Earlier, her hand hovered over the letter on the table.")
    assert "hovered over the letter" in resumed.process_input("Remind me what the courier did.")
    resumed.llm.generate.return_value = draft(
        "You hold out the letter. The courier's hand hovers over the letter in your hand."
    )
    assert "hovers over" in resumed.process_input("I show the courier the letter.")
    resumed.llm.generate.return_value = draft(
        "You set the letter on the table. Her hand hovers over the letter.",
        object_changes=[change("custody", "player", "on the table")],
    )
    assert "set the letter" in resumed.process_input("I put down the letter.")
    assert not resumed.story.possessions


def test_older_save_reconciles_read_letter_and_current_pose_without_rewriting_history(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    old = checkpoint.capture(engine)
    old["story"]["version"] = 2
    courier, letter = old["story"]["entries"][:2]
    courier["detail"] = STALE_COURIER_POSE
    letter["location"] = "on the table"
    old["transcript"] += [
        ("I take the letter", LAST_TABLE_PICKUP),
        ("Read letter", LAST_TABLE_READ),
        ("Ask the courier if they're being followed", STALE_COURIER_POSE),
    ]
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, old)

    resumed = LichenEngine(database)
    assert resumed.transcript == old["transcript"]
    assert resumed.story.possessions[0].status == "open"
    assert resumed.story.possessions[0].detail == LAST_TABLE_MESSAGE
    assert resumed.story.scene_payload()["characters"][0]["description"] is None


def test_object_events_apply_across_props_and_ground_current_custody(tmp_path):
    database = str(tmp_path / "forge.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    smith = StoryEntry(kind="character", name="Smith", status="present", at_scene="Forge",
                       detail="She keeps a brass key on the bench. Her apron is singed.")
    key = StoryEntry(kind="object", name="Brass Key", location="on the bench", at_scene="Forge")
    helmet = StoryEntry(kind="object", name="Iron Helmet", location="on a rack", at_scene="Forge")
    tablet = StoryEntry(kind="object", name="Clay Tablet", status="intact", location="on the bench", at_scene="Forge")
    engine.story = Story(scene="Forge", entries=[smith, key, helmet, tablet])
    prior = "The smith's hand hovers over the brass key. The coals hiss."
    engine.transcript = [("", prior)]
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("The smith clears a space on the bench.", object_changes=[change("custody", "on the bench", "player")]),
        draft("Her hand is still hovering over the brass key."),
        draft("The smith gives a curt nod."),
        draft("She nods an acknowledgment.", object_changes=[change("custody", "player", "c1")]),
        draft("The tablet shatters on the anvil.", object_changes=[change("detail", None, "Scattered fragments.", "o3")]),
        draft("Fragments ring against the anvil.", object_changes=[
            change("condition", "intact", "cracked", "o3"),
            change("custody", "on a rack", "player", "o2"),
        ]),
    ]
    assert "Added to inventory: Brass Key" in engine.process_input("I take the brass key.")
    assert "hiss" in engine.transcript[0][1]
    assert engine.story.scene_payload()["characters"][0]["description"] == "Her apron is singed."
    assert engine.process_input("I ask how much it costs.") == "The smith gives a curt nod."
    assert "hovers over the brass key" not in engine.llm.generate.call_args_list[1].args[0]
    assert "current custody" in engine.llm.generate.call_args_list[2].args[0]
    assert "Brass Key is now with Smith." in engine.process_input("I hand her the key.")
    assert "Brass Key with Smith." in engine.story.scene_payload()["pois"]
    assert not engine.story.possessions
    result = engine.process_input("I crack the tablet and put on the iron helmet.")
    assert "Clay Tablet is now cracked." in result and "Added to inventory: Iron Helmet" in result
    assert "narrated change to Clay Tablet" in engine.llm.generate.call_args_list[-1].args[0]

    resumed = LichenEngine(database)
    events = resumed.story.object_events
    assert [event.object_id for event in events] == [key.entry_id, key.entry_id, tablet.entry_id, helmet.entry_id]
    assert events[1].after == f"holder:{smith.entry_id}"
    assert events[2].turn == events[3].turn
    assert resumed.transcript[0][1] == prior
    assert resumed.process_input("What am I carrying?") == "You're carrying Iron Helmet."


def test_object_references_disambiguate_identical_names_and_reject_a_stale_batch(tmp_path):
    engine = LichenEngine(str(tmp_path / "workshop.db"))
    engine.start_adventure("free", None)
    hook_key = StoryEntry(kind="object", name="Spare Key", location="on the hook", at_scene="Workshop")
    table_key = StoryEntry(kind="object", name="Spare Key", location="on the table", at_scene="Workshop")
    engine.story = Story(scene="Workshop", entries=[hook_key, table_key])
    engine.llm = Mock()
    engine.llm.generate.return_value = draft(
        "The other key stays on the hook.", object_changes=[change("custody", "on the table", "player", "o2")]
    )
    assert "Added to inventory: Spare Key" in engine.process_input("I take the spare key from the table.")
    assert [item.entry_id for item in engine.story.possessions] == [table_key.entry_id]
    assert engine.story.entries[0].location == "on the hook"
    before = checkpoint.capture(engine)
    engine.llm.generate.return_value = draft(
        "You set both keys down.", object_changes=[
            change("custody", "player", "on a shelf", "o2"),
            change("custody", "player", "on a shelf", "o1"),
        ]
    )
    assert engine.process_input("I leave both keys on the shelf.").startswith("[System]")
    assert checkpoint.capture(engine) == before


def free_custody(path):
    engine = LichenEngine(str(path))
    engine.mode = "free"
    key = StoryEntry(kind="object", name="Brass Key", location="player")
    flask = StoryEntry(kind="object", name="Flask", location="player")
    engine.story = Story(scene="Workshop", entries=[key, flask])
    engine.llm = Mock()
    return engine, key, flask


def test_free_adventure_packs_and_sets_items_down_like_text_mode(tmp_path):
    engine, key, flask = free_custody(tmp_path / "custody.db")
    assert engine.process_input("Put the brass key in the flask.") == "[System] You pack Brass Key in Flask."
    assert engine.process_input("What am I carrying?") == "You're carrying Flask (holds Brass Key)."
    held = next(entry for entry in engine.story.entries if entry.name == "Flask")
    assert engine.story.entries[0].location == f"in:{flask.entry_id}"
    assert [item.entry_id for item in engine.story.contents(held)] == [key.entry_id]

    snapshot = engine.story.snapshot(datetime.now(timezone.utc))
    assert snapshot.visible_items == ()
    packed, = snapshot.inventory
    assert (packed.name, [item.name for item in packed.contents]) == ("Flask", ["Brass Key"])
    context, _ = narrator_context(engine.story, engine.transcript, "Hide the key.")
    assert '"location":"in o2"' in context

    assert engine.process_input("Set the brass key down.") == (
        "[System] Brass Key is in Flask. Take it out first."
    )
    assert engine.process_input("Take the brass key out of the flask.") == (
        "[System] You take Brass Key from Flask."
    )
    assert engine.process_input("Put the brass key in the flask.") == "[System] You pack Brass Key in Flask."
    assert engine.process_input("Set the flask down on the bench.") == "[System] You set Flask down on the bench."
    engine.llm.generate.assert_not_called()

    resumed = LichenEngine(str(engine.store.path))
    placed = next(entry for entry in resumed.story.entries if entry.name == "Flask")
    assert (placed.location, placed.at_scene) == ("on the bench", "Workshop")
    assert [item.name for item in resumed.story.contents(placed)] == ["Brass Key"]
    assert not resumed.story.possessions
    assert [item.name for item in resumed.story.snapshot(datetime.now(timezone.utc)).visible_items] == ["Flask"]


def test_narrator_uses_the_same_container_custody_and_refuses_a_loose_container(tmp_path):
    engine, key, flask = free_custody(tmp_path / "custody.db")
    engine.llm.generate.return_value = draft(
        "You tuck the key into the flask.", object_changes=[change("custody", "player", "in o2", "o1")]
    )
    assert "Brass Key is now in Flask." in engine.process_input("I hide the key inside the flask.")
    held = next(entry for entry in engine.story.entries if entry.name == "Flask")
    assert engine.story.entries[0].location == f"in:{flask.entry_id}"
    assert [item.entry_id for item in engine.story.contents(held)] == [key.entry_id]
    assert engine.story.object_events[-1].after == f"in:{flask.entry_id}"

    engine.llm.generate.return_value = draft(
        "You shake the key into your palm.", object_changes=[change("custody", "in o2", "player", "o1")]
    )
    assert "palm" in engine.process_input("I shake the key out of the flask.")
    assert [entry.name for entry in engine.story.possessions] == ["Brass Key", "Flask"]

    engine.story = engine.story.model_copy(update={"entries": [
        *engine.story.entries,
        StoryEntry(kind="object", name="Crate", location="in the corner", at_scene="Workshop"),
    ]})
    before = checkpoint.capture(engine)
    engine.llm.generate.return_value = draft(
        "You drop the key into the crate.", object_changes=[change("custody", "player", "in o3", "o1")]
    )
    assert "couldn't continue" in engine.process_input("I put the key in the crate.")
    assert checkpoint.capture(engine) == before
    assert [entry.name for entry in engine.story.possessions] == ["Brass Key", "Flask"]


def test_free_narrator_must_record_a_narrated_set_down(tmp_path):
    engine, key, _ = free_custody(tmp_path / "release.db")
    engine.story = engine.story.model_copy(update={"entries": [key]})
    engine.llm.generate.side_effect = [
        draft("You drop the brass key behind the counter."),
        draft("You drop the brass key behind the counter.",
              object_changes=[change("custody", "player", "behind the counter", "o1")]),
    ]
    reply = engine.process_input("I leave the key on the counter.")
    assert "Brass Key is now behind the counter." in reply
    assert key.entry_id == engine.story.entries[0].entry_id
    assert (engine.story.entries[0].location, engine.story.entries[0].at_scene) == (
        "behind the counter", "Workshop"
    )
    assert not engine.story.possessions
    assert "Include an object_changes custody change when the player sets Brass Key down." in (
        engine.llm.generate.call_args.args[0]
    )

    resumed = LichenEngine(str(engine.store.path))
    assert [(entry.name, entry.location) for entry in resumed.story.entries] == [
        ("Brass Key", "behind the counter")
    ]
    assert [item.name for item in resumed.story.snapshot(datetime.now(timezone.utc)).visible_items] == [
        "Brass Key"
    ]


def test_free_sidebar_lists_what_each_carried_container_holds(tmp_path, monkeypatch):
    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "active.db"))
    from lichen import api

    engine, _, _ = free_custody(tmp_path / "active.db")
    monkeypatch.setattr(api, "engine", engine)
    engine.process_input("Put the brass key in the flask.")
    state = api.state_payload()
    assert state["inventory"] == ["Flask"]
    assert state["inventory_items"] == [{"name": "Flask", "contents": ["Brass Key"]}]
    assert state["room"]["name"] == "Workshop"


def test_legacy_last_table_checkpoint_uses_the_opening_action_instead_of_a_later_recap(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    old_save = checkpoint.capture(engine)
    old_save.pop("story")
    old_save["transcript"] += [
        ("Let her go. Surely someone here knows more", "You watch the courier leave, blending into the crowd outside."),
        ("I open the sealed letter", 'You carefully tear open the envelope.\n\n'
         '## Message on the Letter:\n\n"Beware the man in the hood. Meet me at the old mill."'),
        ("I look around to see if anyone is watching", "A hooded man sits alone. A sealed letter lies on the table."),
    ]
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, old_save)
    resumed = LichenEngine(database)
    room = resumed.story.scene_payload()
    assert room["characters"] == []
    assert "Open letter on the table." in room["pois"]
    assert any("old mill" in note for note in room["pois"])
    assert resumed.transcript[-1] == old_save["transcript"][-1]
    assert "story" in resumed.store.get_record(checkpoint.CHECKPOINT_KEY)


def test_rejected_narration_and_failed_save_leave_story_unchanged(tmp_path, monkeypatch):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.return_value = draft(
        "You open the letter.", object_changes=[change("condition", "sealed", "open")]
    )
    assert "Letter is now open." in engine.process_input("Open the letter.")
    before = checkpoint.capture(engine)
    engine.llm.generate.return_value = draft("The sealed letter lies on the table.")
    assert engine.process_input("Look around.").startswith("[System]")
    assert checkpoint.capture(engine) == before

    engine.llm.generate.return_value = draft(
        "You pocket the letter.", object_changes=[change("custody", "on the table", "player")]
    )
    monkeypatch.setattr(engine.store, "put_record", Mock(side_effect=sqlite3.OperationalError))
    assert "Could not save" in engine.process_input("I take the letter.")
    assert checkpoint.capture(engine) == before
    assert not engine.story.possessions


def test_gm_can_block_travel_and_a_narrated_arrival_and_pickup_commit(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("A washed-out bridge blocks the road to the old mill. Someone across the river rings a bell.",
              scene="Old Mill"),
        draft("A washed-out bridge blocks the road to the old mill. Someone across the river rings a bell."),
        draft("You adjust your coat and hear the tavern clock chime.", scene="The Old Mill"),
        draft("You adjust your coat and hear the tavern clock chime."),
        draft("After a muddy walk you arrive at the old mill. "
              "A woman at the wheel slams a lever down.\n\n**Updates:**\nInternal model data",
              scene="Old Mill",
              object_changes=[change("custody", "on the table", "player")]),
        draft('“Who sent you?” the miller shouts as the wheel grinds to a stop.',
              {"kind": "character", "name": "Miller", "status": "present"}, origin="s2"),
    ]
    assert "washed-out bridge" in engine.process_input("I go to the mill.")
    assert engine.story.scene == "The Last Table"
    assert not engine.story.possessions
    engine.process_input("I adjust my coat.")
    assert engine.story.scene == "The Last Table"
    assert engine.process_input("I take the letter and head to the mill.").startswith("## Old Mill")
    assert not engine.story.scene_payload()["characters"]
    assert [entry.name for entry in engine.story.possessions] == ["Letter"]
    assert "slams a lever" in engine.transcript[-1][1]
    assert "Internal model data" not in engine.transcript[-1][1]
    engine.process_input("I ask why she stopped the wheel.")
    assert "Current scene: \"Old Mill\"" in engine.llm.generate.call_args.args[0]
    resumed = LichenEngine(database)
    assert resumed.story.scene == "Old Mill"
    assert [character["name"] for character in resumed.story.scene_payload()["characters"]] == ["Miller"]
    assert resumed.process_input("What am I carrying?") == "You're carrying Letter."


def test_scene_contract_separates_known_places_from_actual_arrivals(tmp_path):
    from lichen.story_context import narrator_context

    database = str(tmp_path / "depot.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    lantern = StoryEntry(kind="object", name="Lantern", location="on the platform", at_scene="Train Depot")
    engine.story = Story(scene="Train Depot", entries=[
        lantern, StoryEntry(kind="fact", name="Appointment", detail="Meet at the Glass Atrium after dark."),
    ])
    engine.transcript = [("", "The old yellow ticket window gleams beside the tracks.")]
    depot_id = engine.story.scenes[0].scene_id
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("Wind rattles the Glass Atrium's panes."),
        draft('“Meet at the Glass Atrium,” the porter calls from the ticket window.', places=["Glass Atrium"]),
        draft("You arrive at the Glass Atrium. A gardener plants herself across the path.", scene="s2",
              object_changes=[change("custody", "on the platform", "player")]),
        draft("A bell rings behind the gardener.", origin="s1"),
        draft("A bell rings behind the gardener.", origin="s2"),
        draft("The gate clanks shut behind you as you push your way back into the Train Depot.", origin="s2"),
        draft("You push open the heavy door of the Train Depot as you step inside. A whistle blows.",
              origin="s2", scene="s1", places=["s1", "s2"]),
    ]
    assert "porter" in engine.process_input("I ask what the appointment is about.")
    assert "narration places the player at Glass Atrium" in engine.llm.generate.call_args.args[0]
    assert engine.story.scene == "Train Depot"
    assert not engine.story.scene_events
    assert len(engine.story.scenes) == 2
    atrium_id = engine.story.scenes[1].scene_id

    reply = engine.process_input("I take the lantern and head to the Glass Atrium.")
    assert reply.startswith("## Glass Atrium\n\nYou arrive at the Glass Atrium.")
    assert "Added to inventory: Lantern" in reply
    transition, = engine.story.scene_events
    assert (transition.origin, transition.destination) == (depot_id, atrium_id)
    assert transition.turn == engine.story.object_events[0].turn
    _, recent = narrator_context(engine.story, engine.transcript, "I greet the gardener.")
    assert "Earlier play at Train Depot." in recent[0][1]
    assert "ticket window" not in recent[0][1]
    _, recall = narrator_context(engine.story, engine.transcript, "Remind me what the porter said.")
    assert "ticket window" in recall[0][1]
    assert engine.process_input("I greet the gardener.") == "A bell rings behind the gardener."
    assert "Use that as scene.origin" in engine.llm.generate.call_args.args[0]
    assert engine.process_input("I return to the Train Depot.").startswith("## Train Depot")
    assert "narration places the player at Train Depot" in engine.llm.generate.call_args.args[0]

    resumed = LichenEngine(database)
    assert resumed.story.scene == "Train Depot"
    assert resumed.story.scene_events[-1].destination == depot_id
    assert len(resumed.story.scenes) == 2
    assert resumed.story.possessions[0].entry_id == lantern.entry_id
    assert "yellow ticket window" in resumed.transcript[0][1]


def test_rejected_scene_batch_does_not_save_arrival_or_object_changes(tmp_path):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    before = checkpoint.capture(engine)
    engine.llm = Mock()
    engine.llm.generate.return_value = draft(
        "The tavern's door blocks your path.", scene="Watchtower",
        object_changes=[change("custody", "on the table", "player")],
    )
    assert engine.process_input("I take the letter and head to the watchtower.").startswith("[System]")
    assert checkpoint.capture(engine) == before


def test_unnamed_crossing_repairs_metadata_and_preserves_the_narration(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    engine.story.entries.append(
        StoryEntry(kind="character", name="Guide", status="present", at_scene="The Last Table")
    )
    guide_id = engine.story.entries[-1].entry_id
    tavern_id = engine.story.scenes[0].scene_id
    landing = "The guide steps out, you follow close behind."
    narration = landing + " The street is quiet."
    returning = "The guide pulls you back through the same door."
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(narration, object_changes=[change("custody", "on the table", "player")]),
        review("move", "Street outside The Last Table", 1, ["c2"]),
        draft(returning, origin="s2"),
        review("move", "s1", 1, ["c2"]),
    ]
    reply = engine.process_input("Okay, but you stay in front of me.")
    assert reply == "## Street outside The Last Table\n\n" + narration + "\n\nAdded to inventory: Letter"
    moved, = engine.story.scene_events
    assert moved.origin == tavern_id and moved.arrival == landing
    assert moved.companions == [guide_id]
    assert moved.turn == engine.story.object_events[-1].turn
    assert [person["name"] for person in engine.story.scene_payload()["characters"]] == ["Guide"]
    assert engine.process_input("Let's go back in.") == "## The Last Table\n\n" + returning
    assert engine.story.scene_events[-1].destination == tavern_id
    assert '"previous_scene": "s1"' in engine.llm.generate.call_args.args[0]
    resumed = LichenEngine(database)
    assert resumed.story.scene == "The Last Table"
    assert resumed.story.scene_events == engine.story.scene_events
    assert resumed.transcript == engine.transcript


@pytest.mark.parametrize("narration,needs_review", [
    ("You follow the guide to the door and look out. A wagon blocks the way, so you stay inside.", False),
    ("You walk through the room to your booth. The bartender slides you a mug.", True),
    ("The guide slips out alone. You watch from the table.", False),
    ('“You follow me outside,” the guide says. You keep your seat.', False),
])
def test_movement_review_keeps_stationary_turns_stationary(tmp_path, narration, needs_review):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [draft(narration), *([review("stay")] if needs_review else [])]
    assert engine.process_input("I see what happens next.") == narration
    assert not engine.story.scene_events
    assert engine.story.scene == "The Last Table"
    assert engine.llm.generate.call_count == 1 + needs_review


def test_review_commits_the_intermediate_place_reached(tmp_path):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    landing = "You cross onto a narrow landing."
    narration = landing + " Rubble blocks the way to the watchtower."
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(narration, scene="Watchtower"),
        review("move", "Landing below the Watchtower", 1),
    ]
    assert engine.process_input("I head to the watchtower.") == "## Landing below the Watchtower\n\n" + narration
    assert engine.story.scene_events[0].arrival == landing
    assert {scene.name for scene in engine.story.scenes} == {"The Last Table", "Landing below the Watchtower"}


def test_later_crossing_supersedes_an_earlier_arrival(tmp_path):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    final_crossing = "You follow the porter through a hatch under the stairs."
    narration = "You enter the East Hall. " + final_crossing + " Damp stone walls surround you."
    engine.llm.generate.side_effect = [
        draft(narration, scene="East Hall", places=["East Hall"]),
        review("move", "Cellar below East Hall", 2, companions=["c1"]),
    ]
    assert engine.process_input("I'll follow the porter.") == "## Cellar below East Hall\n\n" + narration
    assert engine.story.scene_events[0].arrival == final_crossing
    assert not engine.story.scene_events[0].companions
    courier = next(entry for entry in engine.story.entries if entry.name == "Courier")
    assert courier.at_scene == "The Last Table"
    assert {scene.name for scene in engine.story.scenes} == {
        "The Last Table", "East Hall", "Cellar below East Hall",
    }


def test_review_cannot_invent_a_crossing_or_commit_partial_changes(tmp_path):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    before = checkpoint.capture(engine)
    narration = 'You follow the courier to the door. “You step out,” she urges.'
    engine.llm = Mock()
    invalid = draft(narration, object_changes=[change("custody", "on the table", "player")])
    engine.llm.generate.side_effect = [invalid, review("move", "Street", 9)] * 2
    assert engine.process_input("I take the letter and walk with the courier.").startswith("[System]")
    assert engine.llm.generate.call_count == 4
    assert checkpoint.capture(engine) == before


BACK_DOOR_REPLAY = (
    "As you follow the courier, you point at the hooded figure and loudly declare, 'It were him!' "
    "The hooded figure startles, then quickly stands and pulls their hood tighter around their face before "
    "darting out of the tavern's back door. The commotion draws the attention of the tavern's patrons, "
    "and a few of them start to move towards you, looking displeased.\n\n"
    "The courier glances back at you, her eyes wide with surprise but also gratitude. 'Well done,' she murmurs, "
    "before turning and continuing her swift pace towards the back door. As you reach it, she pushes it open, "
    "revealing a dark alleyway behind the tavern."
)


def test_revealed_alley_stays_inactive_until_player_crosses(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    engine.llm = Mock()
    alley = "Alleyway behind The Last Table"
    crossing = "You dart through the back door, and you land in the alleyway behind The Last Table."
    engine.llm.generate.side_effect = [
        draft(f"## {alley}\n\n{BACK_DOOR_REPLAY}", scene=alley, places=[alley], companions=["c1"]),
        draft(crossing, scene="s2", companions=["c1"]),
    ]
    reply = engine.process_input('I quickly follow, pointing at the hooded figure and claiming loudly "It were him!"')
    assert reply == BACK_DOOR_REPLAY
    assert engine.story.scene == "The Last Table"
    assert not engine.story.scene_events
    assert engine.llm.generate.call_count == 1
    assert engine.process_input("I dart through the door.") == f"## {alley}\n\n{crossing}"
    move, = engine.story.scene_events
    assert move.arrival == crossing
    assert move.turn == 3
    resumed = LichenEngine(database)
    assert resumed.story.scene == alley
    assert resumed.transcript[-2][1] == BACK_DOOR_REPLAY


@pytest.mark.parametrize("narration", [
    "You knock on the Observatory's door.",
    "You open the Observatory's door. The telescope's brass gleams within.",
    "You peer through the Observatory's gate.",
])
def test_named_gateway_does_not_prove_arrival(tmp_path, narration):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.return_value = draft(narration, scene="Observatory", places=["Observatory"])
    assert engine.process_input("I head to the observatory.") == narration
    assert engine.story.scene == "The Last Table"
    assert not engine.story.scene_events


@pytest.mark.parametrize("narration", [
    "As you follow the courier, the hooded figure races outside, passing you without a word.",
    "You follow the courier as she walks into the alley, but you hold your ground.",
    "You nearly step into the alley, but change your mind.",
])
def test_review_needs_actual_player_movement_at_its_witness(tmp_path, narration):
    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.llm = Mock()
    stationary = "You remain by the door."
    engine.llm.generate.side_effect = [draft(narration), review("move", "Alley", 1), draft(stationary)]
    assert engine.process_input("I see what happens next.") == stationary
    assert "Show the player crossing or occupying the destination" in engine.llm.generate.call_args.args[0]
    assert engine.story.scene == "The Last Table"
    assert not engine.story.scene_events


def test_scene_reply_renders_one_arrival_keeps_the_response_and_records_the_witness(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    landing = "You push open the heavy door of the Signal Tower and step inside."
    consequence = "A keeper lowers a lamp from the landing and locks eyes with you."
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(f"## Signal Tower\n\n{landing}\n\n{landing}\n\n{consequence}", scene="Signal Tower"),
        draft("**Signal Tower**\n\n“Wait,” the keeper says.", origin="s2"),
        draft("The collapsed steps block the way to the catwalk. The keeper holds up her lamp.", origin="s2"),
    ]

    reply = engine.process_input("I head to the signal tower.")
    assert reply == f"## Signal Tower\n\n{landing}\n\n{consequence}"
    assert engine.story.scene_events[0].arrival == landing
    assert engine.llm.generate.call_count == 1
    assert engine.process_input("I ask what she's doing.") == "“Wait,” the keeper says."
    blocked = engine.process_input("I go to the catwalk.")
    assert blocked.startswith("The collapsed steps block the way")
    assert len(engine.story.scene_events) == 1

    resumed = LichenEngine(database)
    assert resumed.story.scene == "Signal Tower"
    assert resumed.transcript[-3][1] == reply


def test_clarification_saves_pending_intent_without_advancing_the_world(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    action = "I step out of the way."
    question = "Are you dodging Thorne or clearing a path to the door?"
    engine.story.last_beat = "Thorne has charged at you. Patrons are running for the door."
    before = checkpoint.capture(engine)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft(None, scene="Porch", clarification=question),
        draft("", clarification=question),
    ]
    request_id = str(uuid4())
    assert engine.process_input(action, request_id) == question
    assert engine.story.pending_intent.action == action
    assert engine.story.last_beat == before["story"]["last_beat"]
    assert checkpoint.capture(engine)["physics"] == before["physics"]
    assert not engine.story.scene_events

    resumed = LichenEngine(database)
    resumed.llm = Mock()
    assert resumed.process_input(action, request_id) == question
    resumed.llm.generate.assert_not_called()
    resumed.llm.generate.return_value = draft(
        "Thorne barrels past you into a chair. The door is clear.",
    )
    assert "barrels past" in resumed.process_input("GM: I am dodging Thorne.")
    prompt = resumed.llm.generate.call_args.args[0]
    assert 'Pending player intent (JSON): {"action": "I step out of the way."' in prompt
    assert "guidance to the GM" in prompt
    assert resumed.story.pending_intent is None
    assert resumed.story.last_beat == "Thorne barrels past you into a chair. The door is clear."
    assert resumed.story.last_beat_turn == len(resumed.transcript)
    assert resumed.physics.energy.stamina < before["physics"]["energy"]["stamina"]


def test_followup_starts_after_escape_and_recovery(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    engine.story.entries.extend([
        StoryEntry(kind="character", name="Thorne", status="present", at_scene="The Last Table"),
        StoryEntry(kind="character", name="Hooded figure", status="present", at_scene="The Last Table"),
    ])
    engine.llm = Mock()
    engine.llm.generate.return_value = draft(
        "Thorne slips on the ale. The hooded figure darts out the door and is already gone by the time Thorne "
        "picks himself up. Thorne charges at you.",
    )
    assert "charges" in engine.process_input("I smash the mug and yell that a fight has started.")
    resumed = LichenEngine(database)
    resumed.llm = Mock()
    resumed.llm.generate.side_effect = [
        draft("Thorne is still struggling to get back up."),
        draft("Thorne sails past you and collides with a table."),
    ]
    assert "collides with a table" in resumed.process_input("I step out of the way.")
    assert "already got up" in resumed.llm.generate.call_args.args[0]
    assert "Latest settled beat:" in resumed.llm.generate.call_args.args[0]
    assert "Thorne charges at you" in resumed.llm.generate.call_args.args[0]
    assert resumed.llm.generate.call_args.args[0].count("Thorne charges at you") == 1
    assert "Hooded figure" not in {person["name"] for person in resumed.story.scene_payload()["characters"]}
    resumed.llm.generate.side_effect = [
        draft("The hooded figure, now halfway out the door, pauses and looks back."),
        draft("Ale drips from the edge of the table."),
    ]
    assert "Ale drips" in resumed.process_input("I look for the stranger.")
    assert "Continue from their departure" in resumed.llm.generate.call_args.args[0]


def test_older_story_rebuilds_missed_arrival_and_pickup_without_editing_history(tmp_path):
    database = str(tmp_path / "active.db")
    engine = LichenEngine(database)
    engine.start_adventure("free", None)
    old = checkpoint.capture(engine)
    old["story"].pop("version")
    old["transcript"] += [
        ("Let her go.", "The courier gives you a curt nod, then slips away, leaving you with the letter."),
        ("I take the letter.", "You tuck the letter inside your coat."),
        ("I head to the mill.", "You arrive at the old mill. The wheel rattles in the current."),
    ]
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, old)
    recovered = LichenEngine(database)
    assert recovered.story.scene == "Old Mill"
    assert [entry.name for entry in recovered.story.possessions] == ["Letter"]
    assert recovered.transcript == old["transcript"]
    assert recovered.store.get_record(checkpoint.CHECKPOINT_KEY)["story"]["version"] == 6


def test_versionless_story_file_import_matches_checkpoint_recovery(tmp_path, monkeypatch):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    versionless = checkpoint.capture(engine)
    versionless["story"].pop("version")
    versionless["transcript"] += [
        ("I take the letter.", LAST_TABLE_PICKUP),
        ("I head to the mill.", "You arrive at the old mill. The wheel rattles in the current."),
    ]

    engine.store.put_record(checkpoint.CHECKPOINT_KEY, versionless)
    restarted = LichenEngine(database)
    assert restarted.story.scene == "Old Mill"
    assert [entry.name for entry in restarted.story.possessions] == ["Letter"]

    # The typed import fills a default version unless the file's own version survives.
    imported_database = str(tmp_path / "imported.db")
    imported = LichenEngine(imported_database)
    monkeypatch.setattr(api, "engine", imported)
    status, state = post_chat(api.app, "/api/adventure/open", **versionless)
    assert status == 200
    assert state["room"]["name"] == "Old Mill"
    assert state["inventory"] == ["Letter"]
    reopened = LichenEngine(imported_database)
    assert reopened.story.scene == "Old Mill"
    assert [entry.name for entry in reopened.story.possessions] == ["Letter"]


def test_free_adventure_snapshot_exports_objects_and_pickup_origin(tmp_path, monkeypatch):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api
    from mycelium.adventure_snapshot import AdventureSnapshot

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("You pocket the letter.", object_changes=[change("custody", "on the table", "player")]),
        draft("You arrive at the old mill. Inside, a lever clatters.",
              {"kind": "object", "name": "Lever", "location": "on the wall"}, scene="Old Mill"),
    ]
    engine.process_input("I pocket the letter.")
    engine.process_input("I head to the old mill.")

    response = asyncio.run(api.export_snapshot())
    assert response.status_code == 200
    snapshot = AdventureSnapshot.model_validate(json.loads(response.body))
    assert (snapshot.room.id, snapshot.room.name) == ("old_mill", "Old Mill")
    assert [item.name for item in snapshot.inventory] == ["Letter"]
    assert [item.name for item in snapshot.visible_items] == ["Lever"]
    assert snapshot.last_pickup.item.name == "Letter"
    assert snapshot.last_pickup.room.name == "The Last Table"
    assert snapshot.pickup_answer("Where did I pick up the letter?") == (
        "In the saved Lichen snapshot, you picked up Letter in The Last Table."
    )
    assert "no confirmed pickup for that item" in snapshot.pickup_answer("Where did I pick up the lantern?")


def test_play_history_survives_clear_new_and_import(tmp_path, monkeypatch):
    database = str(tmp_path / "active.db")
    monkeypatch.setenv("LICHEN_DB", database)
    from lichen import api

    engine = LichenEngine(database)
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    first_log = list(map(list, engine.transcript))
    first_save = checkpoint.capture(engine)
    post_chat(api.app, "/api/adventure/clear", confirmed=True)
    assert json.loads(asyncio.run(api.adventure_history()).body)["transcript"] == first_log
    assert post_chat(api.app, "/api/adventure/start", mode="text", opening="preset", replace=True)[0] == 200
    assert post_chat(api.app, "/api/adventure/open", **first_save)[0] == 200
    monkeypatch.setattr(api, "engine", LichenEngine(database))
    history = json.loads(asyncio.run(api.adventure_history()).body)
    assert history["transcript"] == first_log
    assert [archive["mode"] for archive in history["archives"]] == ["text", "free"]
    archive_id = history["archives"][-1]["id"]
    archive = json.loads(asyncio.run(api.archived_adventure(archive_id)).body)
    assert archive["transcript"] == first_log


def test_gm_retrieves_older_notes_and_exchanges_with_a_bounded_prompt(tmp_path):
    from lichen.story import StoryEntry
    from lichen.story_context import narrator_context

    engine = LichenEngine(str(tmp_path / "active.db"))
    engine.start_adventure("free", None)
    engine.story.entries.append(StoryEntry(kind="fact", name="Shadow Duke",
                                           detail="The courier named him as the sender."))
    transcript = [
        ("Who sent the letter?", "The courier whispered: Shadow Duke. Meet him at the old mill."),
        *(("Look at the ducks.", "Ducks paddle in the rain. " * 150) for _ in range(50)),
    ]
    context, recent = narrator_context(engine.story, transcript, "What did the Shadow Duke want?")
    assert "courier named him as the sender" in context
    assert "Meet him at the old mill" in context
    assert "Ducks" not in context
    assert len(context) < 4_000
    assert sum(len(action) + len(reply) for action, reply in recent) < 1_500
    engine.transcript = transcript
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("The meeting starts now at the mill.", scene="Old Mill"),
        draft("The courier named the Shadow Duke."),
    ]
    assert engine.process_input("Remind me who the Shadow Duke was.") == "The courier named the Shadow Duke."
    assert engine.story.scene == "The Last Table"
    assert "read-only recall request" in engine.llm.generate.call_args.args[0]


def test_premise_letter_becomes_an_addressable_object_with_custody(tmp_path):
    from lichen.story_context import narrator_context

    engine = LichenEngine(str(tmp_path / "premise.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = json.dumps({
        "narration": "A courier sets a sealed letter between you and starts to stand.",
        "room": {
            "name": "Raven's Roost Tavern", "description": "Rain hammers the tavern glass.",
            "points_of_interest": ["Sealed letter between us.", "Who is following the courier?"],
            "exits": [], "items": [],
        },
        "handoff": None,
        "characters": [{"character_id": None, "name": "Courier", "description": "Soaked and impatient."}],
    })
    engine.start_adventure("free", (
        "Rain hammers the tavern glass. A courier sets a sealed letter between us and says, "
        "\"If anyone asks, we never met.\" She starts to stand."
    ))

    letter = next(entry for entry in engine.story.entries if entry.kind == "object")
    assert (letter.name, letter.location, letter.at_scene) == (
        "Sealed letter", "between us", "Raven's Roost Tavern"
    )
    assert not [entry for entry in engine.story.entries
                if entry.kind == "fact" and "letter" in entry.name.casefold()]
    context, _ = narrator_context(engine.story, engine.transcript, "Take the letter.")
    assert '"ref":"o1"' in context and '"location":"between us"' in context

    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("You tuck the letter into your coat and stand."),
        draft("You tuck the letter into your coat and stand.",
              object_changes=[change("custody", "between us", "player")]),
    ]
    reply = engine.process_input("Take the letter.")
    assert "tuck" in reply
    assert [entry.name for entry in engine.story.possessions] == ["Sealed letter"]
    assert "Include an object_changes custody change when the player takes Sealed letter." in (
        engine.llm.generate.call_args.args[0]
    )

    resumed = LichenEngine(str(engine.store.path))
    assert [(entry.name, entry.location) for entry in resumed.story.possessions] == [
        ("Sealed letter", "player")
    ]


def test_roster_tracks_unlisted_participants_and_reuses_identity(tmp_path):
    engine = LichenEngine(str(tmp_path / "roster.db"))
    engine.start_adventure("free", None)
    engine.story = Story(scene="Archive", entries=[
        StoryEntry(kind="character", name="Archivist", status="present", at_scene="Archive")
    ])
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        draft("You thank the archivist. They walk away. A mapmaker approaches you. "
              '“A captain approaches you in my dream,” the mapmaker says.'),
        draft("The mapmaker greets you again."),
        draft("The mapmaker leaves. The archivist returns."),
    ]
    engine.process_input("I close the atlas.")
    present = engine.story.scene_payload()["characters"]
    assert [p["name"] for p in present] == ["Mapmaker"]
    engine.process_input("I wait.")
    assert engine.story.scene_payload()["characters"] == present
    engine.process_input("I finish the conversation.")
    resumed = LichenEngine(str(engine.store.path))
    assert [p["name"] for p in resumed.story.scene_payload()["characters"]] == ["Archivist"]


def test_open_older_story_repairs_local_cast_and_preserves_history(tmp_path, monkeypatch):
    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "import.db"))
    from lichen import api

    engine = LichenEngine()
    monkeypatch.setattr(api, "engine", engine)
    engine.start_adventure("free", None)
    saved = checkpoint.capture(engine)
    saved["story"] = Story(scene="Observatory", entries=[
        StoryEntry(kind="character", name="Astronomer", status="present", at_scene="Observatory")
    ]).model_dump(mode="json")
    saved["story"]["version"] = 5
    saved["transcript"] = [
        ["I nod.", "You turn to the astronomer. She walks away."],
        ["I inspect the lens.", "Someone unfolds a chart, an engineer in blue. He steps over to you."],
        ["Remind me who came by.", "A sailor greets you."],
    ]
    status, response = post_chat(api.app, "/api/adventure/open", **saved)
    assert status == 200
    assert response["history"] == saved["transcript"]
    people = response["room"]["characters"]
    assert [p["name"] for p in people] == ["Engineer"]
    assert LichenEngine(str(engine.store.path)).story.scene_payload()["characters"] == people
