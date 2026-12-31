"""Lichen's picture, map, pockets and journal (P13-07): a click is a typed command, and nothing is shown the story lacks."""

import json
import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from lichen import api, checkpoint
from lichen.atlas import world_map
from lichen.cartographer import Cartographer, Room
from lichen.engine import LichenEngine
from lichen.inventory import Item
from lichen.stage import BACKDROPS, DRAWINGS, backdrop, drawing, short_name, stage
from lichen.story_journal import transcript_journal
from lichen.turn import Character
from lichen.tests.test_story import draft
from mycelium.tests.test_chat_api import post_chat

SCENES = (Path(__file__).resolve().parent.parent / "static" / "scenes.js").read_text(encoding="utf-8")


@pytest.fixture
def engine(monkeypatch):
    fresh = LichenEngine()
    fresh.llm = Mock()
    monkeypatch.setattr(api, "engine", fresh)
    return fresh


def in_room(engine, *items, points=(), people=(), name="Kitchen", description=""):
    engine.start_adventure("text", None)
    room = engine.cartographer.get_room(engine.cartographer.current_room)
    room.name, room.description = name, description
    room.items = [Item(item, where) for item, where in items]
    room.points_of_interest = list(points)
    room.characters = list(people)
    engine.seeded_opening = False
    return room


def shown(engine):
    return {thing["name"]: thing for thing in stage(engine)["things"]}


# ---------- A click is a typed command ----------

def test_every_click_in_the_lantern_station_does_what_its_words_say(engine):
    engine.start_adventure("text", None)
    key = shown(engine)["Brass Key"]
    assert "picked up Brass Key" in post_chat(api.app, "/api/chat", message=key["do"])[1]["response"]
    state = post_chat(api.app, "/api/chat", message=stage(engine)["ways"][0]["do"])[1]
    assert state["stage"]["name"] == "Lower Platform"
    back = next(place["do"] for place in state["map"]["places"] if place["do"])
    assert post_chat(api.app, "/api/chat", message=back)[1]["stage"]["name"] == "The Lantern Station"
    put_down = next(choice["do"] for choice in state["pockets"][2]["choices"] if choice["say"] == "Put it down")
    assert "You set Brass Key down" in post_chat(api.app, "/api/chat", message=put_down)[1]["response"]
    engine.llm.generate.assert_not_called()


@pytest.mark.parametrize("name", [
    "Brass Key", "The Crown", "Salt and Pepper", "Letter from Home", "Long Thin Rusty Old Iron Garden Rake", "Bread or Cake",
])
def test_a_click_takes_the_thing_whatever_it_is_called(engine, name):
    in_room(engine, (name, "on the table"))
    assert "picked up" in engine.process_input(shown(engine)[name]["do"])
    assert engine.inventory.has(name)
    engine.llm.generate.assert_not_called()


def test_a_bag_offers_what_it_holds_and_room_for_more(engine):
    engine.start_adventure("text", None)
    assert all("Put it in" not in choice["say"] for thing in api.state_payload()["pockets"] for choice in thing["choices"])
    engine.process_input("Take the brass key")
    engine.process_input("Put the brass key in the flask")
    held = {thing["name"]: {choice["say"]: choice["do"] for choice in thing["choices"]} for thing in api.state_payload()["pockets"]}
    assert "You pack Compass in Flask" in engine.process_input(held["Compass"]["Put it in Flask"])
    assert "You take Brass Key from Flask" in engine.process_input(held["Flask"]["Take out Brass Key"])
    engine.llm.generate.assert_not_called()


# ---------- Nothing is shown that the story lacks ----------

def test_a_thing_leaves_the_picture_when_it_is_taken(engine):
    engine.start_adventure("text", None)
    assert shown(engine)["Brass Key"]["art"] == "key"
    engine.process_input("Take the brass key")
    assert "Brass Key" not in shown(engine)


@pytest.mark.parametrize("label", [
    "A missing painting", "Broken oddment", "Smell of smoke from the fireplace", "Pocket watch", "No door", "Shadow of a statue",
    "Painted window", "Fire escape", "Iron bar", "Chest of drawers and doubts, gone",
])
def test_what_is_absent_or_unknown_is_not_drawn(label):
    assert drawing(label) is None


def test_a_thing_is_drawn_for_what_it_is_and_not_for_what_is_near_it():
    assert short_name("Ticket window (a lamp burns beside the shutter)") == "Ticket window"
    assert drawing("Rusted lever beside the door") == "lever"
    assert drawing("Statue of a woman holding a key") == "statue"


def test_what_is_put_away_is_on_the_list_but_not_in_the_picture(engine):
    in_room(engine, ("Copper Knife", "in the cook's belt"), ("Coin", "beneath the shelf"), ("Rope", "in the corner"),
            points=["Letter (in a locked box)"])
    assert {name: thing["art"] for name, thing in shown(engine).items()} == {"Copper Knife": None, "Coin": None, "Rope": "rope", "Letter": None}


def test_one_thing_told_twice_is_drawn_once(engine):
    engine_room = in_room(engine, ("Sealed Letter", "on the table"), points=["letter", "Table", "Heavy oak door", "Doors", "Compass (carried)"])
    things = shown(engine)
    assert "letter" not in things and "Compass" not in things
    assert things["Heavy oak door"]["art"] == "door" and things["Doors"]["art"] is None
    engine_room.points_of_interest = []
    # The table is on record too, as the place where the letter lies.
    assert shown(engine)["Table"]["art"] == "table"


def test_only_a_person_is_drawn_as_a_figure(engine):
    in_room(engine, people=[Character("Mara", "A tired clerk."), Character("Whisper", "A ghost by the stairs."), Character("Old Tom", "A ginger cat.")])
    assert {name: thing["art"] for name, thing in shown(engine).items()} == {"Mara": "person", "Whisper": None, "Old Tom": None}


@pytest.mark.parametrize("name, description, kind", [
    ("Kitchen of the Abandoned Inn", "", "indoors"), ("Garden Shed", "", "indoors"), ("Forest Road", "", "outdoors"),
    ("Obsidian Vault", "", "stone"), ("Foggy Harbor", "", "water"), ("Mira's", "You stand in a narrow library.", "indoors"),
    ("The Last Table", "", None), ("Nowhere", "Through a window you see a forest.", None),
])
def test_a_place_nothing_describes_gets_a_title_card(name, description, kind):
    assert backdrop(name, description) == kind


def test_the_lantern_station_is_drawn_by_hand_only_where_it_is_the_real_one(engine):
    engine.start_adventure("text", None)
    assert stage(engine)["drawn"] == "lantern_station" and stage(engine)["lamp"]
    engine.seeded_opening = False
    assert stage(engine)["drawn"] is None


def test_the_page_can_draw_all_the_engine_names_and_no_more():
    drawn = set()
    for table in ("SMALL", "WALL", "FLOOR"):
        body = SCENES.split(f"const {table} = {{", 1)[1].split("\n    };", 1)[0]
        drawn |= set(re.findall(r"^        (\w+): \[", body, re.M))
    assert drawn == set(DRAWINGS) | {"person"}
    body = SCENES.split("const BACKDROPS = {", 1)[1].split("\n    };", 1)[0]
    assert set(re.findall(r"^        (\w+): \{", body, re.M)) == set(BACKDROPS)


# ---------- The map ----------

def charted(*rooms, here):
    cartographer = Cartographer()
    cartographer.world_map = {room.slug: room for room in rooms}
    cartographer.current_room = here
    return cartographer


def test_places_keep_their_spots_and_never_share_one():
    rooms = (Room("hall", "Hall", "", exits={"EAST": "yard", "UP": "loft", "NORTH": "yard"}, uncharted_exits={"WEST", "NORTHEAST"}),
             Room("yard", "Yard", "", exits={"WEST": "hall", "SOUTH": "hall"}), Room("island", "Island", ""))
    spots = []
    for here in ("hall", "yard"):
        places = world_map(charted(*rooms, here=here))["places"]
        assert len({(place["x"], place["y"]) for place in places}) == len(places) == 6
        spots.append({place["id"]: (place["x"], place["y"]) for place in places})
        assert {place["name"] for place in places if not place["known"]} == {"?", "Loft"}
    assert spots[0] == spots[1]


def test_only_a_place_next_door_can_be_clicked():
    drawn = world_map(charted(Room("hall", "Hall", "", exits={"EAST": "yard"}), Room("yard", "Yard", "", exits={"WEST": "hall", "EAST": "gate"}), here="hall"))
    assert {place["name"]: place["do"] for place in drawn["places"]} == {"Hall": None, "Yard": "Go east", "Gate": None}


def test_an_exit_to_somewhere_unexplored_has_no_name_yet():
    """Kept as a name, "cellar unexplored" is a place no later turn can arrive at."""
    from lichen.turn import ExitDraft, RoomDraft

    room = Cartographer().proposed_room(RoomDraft(name="Kitchen", description="Warm.", points_of_interest=[], items=[], exits=[
        ExitDraft(direction="DOWN", destination="cellar unexplored"), ExitDraft(direction="NORTH", destination="Hallway")]))
    assert room.uncharted_exits == {"DOWN"} and room.exits == {"NORTH": "hallway"}


# ---------- The journal ----------

def test_text_adventure_has_a_journal_read_from_what_was_said():
    entries = transcript_journal([
        ("Talk to the cook", 'The **Cook** wipes his hands. "You are awake. Good. That letter has been waiting." He nods.'),
        ("Look at the sign", 'The sign reads "NO TRAINS AFTER DARK". The Cook shrugs.'),
        ("Take the key", "[System] You picked up Brass Key."),
        ("Wait", 'From the dark: "Do not go down there tonight."'),
        ("Wait", 'From the dark: "Do not go down there tonight."'),
        ("Say it", '[System] "This is not part of the story."'),
    ], ["Cook", "Mara"])
    assert [(entry["turn"], entry["category"], entry["source"], entry["quote"]) for entry in entries] == [
        (1, "dialogue", "Cook", "You are awake. Good. That letter has been waiting."),
        (2, "document", "Look at the sign", "NO TRAINS AFTER DARK"),
        (3, "find", "Picked up", "Brass Key"),
        (4, "clue", "Nobody named", "Do not go down there tonight."),
    ]


# ---------- Adventures ----------

def test_a_new_adventure_keeps_the_old_one_and_a_failed_one_changes_nothing(engine):
    post_chat(api.app, "/api/adventure/start", mode="text", opening="preset")
    engine.process_input("Take the brass key")
    assert post_chat(api.app, "/api/adventure/start", mode="free", opening="preset")[0] == 409
    engine.llm.generate.return_value = "not an opening"
    status, _ = post_chat(api.app, "/api/adventure/start", mode="text", opening="custom", premise="A quiet mill.", replace=True)
    assert status == 503
    assert engine.inventory.has("Brass Key") and LichenEngine().inventory.has("Brass Key")
    assert checkpoint.archived_adventures(engine) == []
    status, state = post_chat(api.app, "/api/adventure/start", mode="free", opening="preset", replace=True)
    assert status == 200 and state["stage"]["name"] == "The Last Table"
    assert [archive["scene"] for archive in checkpoint.archived_adventures(engine)] == ["The Lantern Station"]


def test_the_world_is_not_swapped_under_a_turn(engine):
    engine.start_adventure("text", None)
    with api.turns.exclusive():
        for path, body in (("start", {"mode": "text", "opening": "preset", "replace": True}), ("clear", {"confirmed": True})):
            assert post_chat(api.app, f"/api/adventure/{path}", **body)[0] == 409
    assert engine.mode == "text" and engine.transcript


def test_naming_who_is_present_is_no_reason_to_refuse_a_turn(engine):
    engine.start_adventure("free", None)
    engine.llm.generate.side_effect = [draft("The courier looks at the door and says nothing.", companions=["c1"])] + [json.dumps({})] * 5
    assert "looks at the door" in engine.process_input("Ask who is looking for her")
    assert not engine.story.scene_events


def test_the_page_offers_words_the_engine_knows(engine):
    page = (Path(__file__).resolve().parent.parent / "static" / "index.html").read_text(encoding="utf-8")
    assert "play(now.mode === 'text' ? 'Look' : 'Look around')" in page and "play('Check my pockets')" in page
    engine.start_adventure("text", None)
    assert "The Lantern Station" in engine.process_input("Look") and "Compass" in engine.process_input("Check my pockets")
    engine.llm.generate.assert_not_called()


def test_an_adventure_only_looked_at_again_is_filed_once(engine):
    post_chat(api.app, "/api/adventure/start", mode="text", opening="preset")
    engine.process_input("Take the brass key")
    post_chat(api.app, "/api/adventure/start", mode="free", opening="preset", replace=True)
    [station] = checkpoint.archived_adventures(engine)
    saved = engine.store.get_record(checkpoint.ARCHIVE_PREFIX + station["id"])
    for _ in range(2):
        assert post_chat(api.app, "/api/adventure/open", **saved)[0] == 200
        post_chat(api.app, "/api/adventure/start", mode="free", opening="preset", replace=True)
    scenes = [past["scene"] for past in checkpoint.archived_adventures(engine)]
    assert scenes.count("The Lantern Station") == 1
    # One more move makes it another story, so both are kept.
    post_chat(api.app, "/api/adventure/open", **saved)
    engine.process_input("Go east")
    post_chat(api.app, "/api/adventure/start", mode="free", opening="preset", replace=True)
    assert len([past for past in checkpoint.archived_adventures(engine) if past["mode"] == "text"]) == 2


def test_a_failed_start_puts_back_an_adventure_that_was_already_filed(engine):
    post_chat(api.app, "/api/adventure/start", mode="text", opening="preset")
    post_chat(api.app, "/api/adventure/start", mode="free", opening="preset", replace=True)
    [station] = checkpoint.archived_adventures(engine)
    post_chat(api.app, "/api/adventure/open", **engine.store.get_record(checkpoint.ARCHIVE_PREFIX + station["id"]))
    engine.llm.generate.return_value = "not an opening"
    assert post_chat(api.app, "/api/adventure/start", mode="text", opening="custom", premise="A quiet mill.", replace=True)[0] == 503
    assert LichenEngine().cartographer.current_room == "lantern_station"
    assert station["id"] in [past["id"] for past in checkpoint.archived_adventures(engine)]


def test_review_in_a_text_adventure_says_where_it_belongs(engine):
    engine.start_adventure("text", None)
    assert "Free Adventure" in engine.process_input("/review")
    engine.llm.generate.assert_not_called()
