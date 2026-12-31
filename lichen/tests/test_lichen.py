import json
import sqlite3
from unittest.mock import Mock

import pytest

from lichen.engine import LichenEngine
from lichen.inventory import GordonKnot, Item
from lichen.cartographer import Cartographer, Room
from lichen.commands import CommandProcessor
from lichen.premise import premise_objects, premise_passages, seed_room

SEALED_LETTER = (
    "Rain hammers the tavern glass. A courier slips into my booth, sets a sealed letter "
    "between us and says, \"If anyone asks, we never met.\" She starts to stand, glancing at "
    "the back door."
)


def empty_tavern():
    return {
        "narration": "Rain hammers the tavern glass.",
        "room": {
            "name": "Raven's Roost Tavern", "description": "Rain hammers the tavern glass.",
            "points_of_interest": [], "exits": [], "items": [],
        },
        "handoff": None,
        "characters": [
            {"character_id": None, "name": "Courier", "description": "Soaked and impatient."}
        ],
    }

def test_inventory():
    inv = GordonKnot(max_slots=2)
    assert inv.acquire(Item("Key", "A rusty key"))
    assert inv.has("key")
    assert inv.acquire(Item("Map", "An old map"))
    assert not inv.acquire(Item("Sword", "Too heavy")) # Full
    assert inv.drop("key")
    assert not inv.has("key")
    
def test_cartographer():
    llm_out = """
**[The Dark Cave]**
It is very dark here. You hear bats.
**Points of Interest:**
- A shiny rock
**Exits:**
- North to [Sunlight Clearing]
- West via crack to [Deep Chasm]
"""
    c = Cartographer()
    room = c.parse_room(llm_out)
    assert room.name == "The Dark Cave"
    assert room.slug == "the_dark_cave"
    assert "A shiny rock" in room.points_of_interest
    assert room.exits["NORTH"] == "sunlight_clearing"
    assert room.exits["WEST"] == "deep_chasm"


def test_cartographer_accepts_a_bold_room_title_with_structured_sections():
    cartographer = Cartographer()
    room = cartographer.parse_room(
        "**Workshop**\nA bench and tools.\n**Items:**\n- Brass Key\n**Exits:**\n- North to [Hall]"
    )
    assert room is not None
    assert room.name == "Workshop"
    assert room.items[0].name == "Brass Key"
    assert room.exits == {"NORTH": "hall"}
    assert cartographer.parse_room("**Clue**\nThe note said blue heron.") is None
    assert cartographer.current_room == "workshop"
    
def test_commands():
    inv = GordonKnot()
    inv.acquire(Item("Lantern", "A bright light"))
    c = Cartographer()
    c.parse_room("**[Start]**\nA place.\n**Exits:**\n- North to [End]")
    
    processor = CommandProcessor(inv, c)
    assert "Lantern" in processor.execute("/inventory")
    assert "A place." in processor.execute("/look")
    assert processor.execute("/go north") is None
    assert c.current_room == "end"


def test_turn_retries_with_current_vitals_and_keeps_world_context(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = LichenEngine()
    engine.lexicon.vectorize = Mock(return_value={"narrative_drag": 0.9})
    engine.physics.energy.cortisol = 0.65
    engine.cartographer.parse_room("**[Start]**\nA quiet clearing.")
    engine.context_history.append(("Walk into the clearing.", "You entered the clearing."))
    rejected = "**[Wrong Room]**\nIn conclusion, this room should never be mapped."
    accepted = "**[Dark Cave]**\nYou hear bats."
    engine.llm = Mock()
    engine.llm.generate.side_effect = [rejected, accepted]

    assert engine.process_input("Enter the cave.") == accepted

    first, retry = engine.llm.generate.call_args_list
    for call in (first, retry):
        prompt = call.args[0]
        assert all(term not in prompt.casefold() for term in ("lichen", "mycelium", "[physics]", "[biology]", "cortisol"))
        scene = json.loads(prompt.split("[SCENE]\n", 1)[1])
        assert scene["room"]["name"] == "Start"
        assert [item["name"] for item in scene["inventory"]] == ["Compass", "Flask"]
        assert "You entered the clearing." in prompt
        assert call.kwargs == {"temperature": 0.7}
    assert "Keep the next description concise" not in first.args[0]
    assert "Keep the next description concise" in retry.args[0]
    assert engine.physics.energy.stamina == pytest.approx(98.2)
    assert engine.cartographer.current_room == "dark_cave"
    assert engine.cartographer.get_room("wrong_room") is None


@pytest.mark.parametrize(
    ("drafts", "error", "cortisol"),
    [
        (["In conclusion"] * 3, "[FIREWALL REJECTION]", 0.4),
        ([None], "[System] LLM offline or timed out.", 0.1),
    ],
)
def test_failed_turn_respects_call_limit_and_preserves_room(tmp_path, monkeypatch, drafts, error, cortisol):
    monkeypatch.chdir(tmp_path)
    engine = LichenEngine()
    engine.lexicon.vectorize = Mock(return_value={})
    engine.cartographer.parse_room("**[Start]**\nA quiet clearing.")
    engine.llm = Mock()
    engine.llm.generate.side_effect = drafts

    assert engine.process_input("Look around.").startswith(error)

    assert engine.llm.generate.call_count == len(drafts)
    assert engine.physics.energy.cortisol == pytest.approx(cortisol)
    assert engine.cartographer.current_room == "start"
    assert not engine.context_history


def test_snapshot_tracks_confirmed_pickup_across_two_rooms(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = LichenEngine()
    workshop = (
        "**[Workshop]**\nA bench and tools.\n**Points of Interest:**\n- A torn note\n"
        "**Items:**\n- Brass Key\n**Exits:**\n- North to [Hall]"
    )
    hall = "**[Hall]**\nA drafty passage.\n**Items:**\n- Old Lantern\n**Exits:**\n- South to [Workshop]"
    engine.llm = Mock()
    engine.llm.generate.side_effect = [workshop, hall, workshop]

    engine.process_input("Look around the workshop.")
    assert "Brass Key" in engine.process_input("/look")
    initial = engine.cmd_processor.snapshot()
    assert initial.last_pickup is None
    key = initial.visible_items[0]
    assert "no confirmed loose placement" in engine.process_input("/take torn note")

    assert engine.process_input("/take brass key") == "[System] You picked up Brass Key."
    assert "Brass Key" in engine.process_input("/inventory")
    assert "Brass Key" not in engine.process_input("/look")
    assert "drafty passage" in engine.process_input("/go north")
    assert "no such item" in engine.process_input("/take brass key")

    shared = engine.cmd_processor.snapshot()
    assert shared.room.name == "Hall"
    assert [item.name for item in shared.visible_items] == ["Old Lantern"]
    assert key in shared.inventory
    assert shared.last_pickup.item == key
    assert shared.last_pickup.room.name == "Workshop"
    assert shared.exits[0].target == "workshop"
    assert len(engine.llm.generate.call_args_list) == 2

    assert "A bench and tools" in engine.process_input("/go south")
    assert engine.llm.generate.call_count == 2
    engine.process_input("Look around again.")
    assert "Brass Key" not in engine.process_input("/look")
    assert shared.room.name == "Hall"
    assert initial.visible_items[0] == key


def test_lichen_carries_prose_and_command_outcomes_into_follow_up(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = LichenEngine()
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "**[Workshop]**\nA quiet bench.\n**Items:**\n- Brass Key",
        "The clue on the note is blue heron.",
        "The note said blue heron.",
    ]
    engine.process_input("Explore the workshop.")
    engine.process_input("/take brass key")
    engine.process_input("Read the note.")
    assert engine.process_input("What was the clue again?") == "The note said blue heron."

    prompt = engine.llm.generate.call_args.args[0]
    assert "The clue on the note is blue heron." in prompt
    assert "Read the note." in prompt
    assert "/take brass key" in prompt
    assert "You picked up Brass Key." in prompt
    scene = json.loads(prompt.split("[SCENE]\n", 1)[1])
    assert scene["last_pickup"]["item"]["name"] == "Brass Key"
    assert engine.cartographer.current_room == "workshop"


def test_adventure_checkpoint_restores_routes_identity_and_recent_dialogue(tmp_path):
    database = str(tmp_path / "lichen.db")
    lichen = LichenEngine(database)
    lichen.llm = Mock()
    lichen.llm.generate.return_value = (
        "**[Workshop]**\nA Brass Key lies on the bench. The note says blue heron.\n**Items:**\n- Brass Key (on the bench)\n"
        "- Power Pack\n**Exits:**\n- North to [Hall]"
    )

    lichen.process_input("Explore the workshop.")
    key = lichen.cartographer.get_room("workshop").items[0]
    assert lichen.process_input("examine key") == "Brass Key (on the bench)"
    assert "picked up Brass Key" in lichen.process_input("take the key")
    assert "lies on the bench" not in lichen.process_input("look")
    lichen.llm.generate.return_value = None
    assert "offline" in lichen.process_input("go north")

    resumed = LichenEngine(database)
    assert resumed.cartographer.current_room == "hall"
    assert resumed.cmd_processor.snapshot() is None
    resumed.llm = Mock()
    resumed.llm.generate.side_effect = [
        "**[Wrong Room]**\nAn unrelated place.",
        "**[Hall]**\nA quiet passage.\n**Items:**\n- Brass Key\n**Exits:**\n- South to [Wrong Room]",
    ]
    assert "quiet passage" in resumed.process_input("Look around the hall.")
    assert resumed.cartographer.get_room("wrong_room") is None
    assert resumed.cartographer.get_room("hall").exits == {"SOUTH": "workshop"}
    assert resumed.cartographer.get_room("hall").confirmed_exits == {"SOUTH": "workshop"}
    assert "blue heron" in resumed.llm.generate.call_args.args[0]
    second_key = resumed.cartographer.get_room("hall").items[0]
    assert second_key.item_id != key.item_id
    assert "picked up Brass Key" in resumed.process_input("take brass key")
    assert "Workshop" in resumed.process_input("south")

    again = LichenEngine(database)
    again.llm = Mock()
    assert again.process_input("Where am I?") == "You're in Workshop."
    assert again.process_input("What did I pick up in Hall?") == "You picked up Brass Key in Hall."
    assert again.process_input("Where did I pick up the brass key?") == "You picked up Brass Key in Workshop, Hall."
    assert again.process_input("What am I carrying?").count("Brass Key") == 2
    again.llm.generate.assert_not_called()
    assert {item.item_id for item in again.inventory.inventory if item.name == "Brass Key"} == {
        key.item_id, second_key.item_id,
    }
    snapshot = again.cmd_processor.snapshot()
    assert snapshot.last_pickup.item.id == second_key.item_id
    assert snapshot.exits[0].target == "hall"
    assert [item.name for item in snapshot.visible_items] == ["Power Pack"]

    again.llm.generate.return_value = (
        "**[Workshop]**\nA Brass Key lies on the bench.\n**Items:**\n- Brass Key\n**Exits:**\n- North to [Wrong Room]"
    )
    answer = again.process_input("Describe the workshop again.")
    assert "NORTH to Hall" in answer
    assert "Power Pack" in answer
    assert "Brass Key" not in answer


def test_checkpoint_write_failure_rolls_back_pickup_and_allows_retry(tmp_path, monkeypatch):
    database = str(tmp_path / "lichen.db")
    engine = LichenEngine(database)
    engine.llm = Mock()
    engine.llm.generate.return_value = "**[Workshop]**\nA quiet bench.\n**Items:**\n- Brass Key"
    engine.process_input("Explore.")
    old_history = list(engine.context_history)
    with monkeypatch.context() as patch:
        patch.setattr(engine.store, "put_record", Mock(side_effect=sqlite3.OperationalError("injected")))
        assert engine.process_input("/take brass key") == "[System] Could not save this turn. Try again."
    assert list(engine.context_history) == old_history
    assert not engine.inventory.has("Brass Key")
    assert engine.cmd_processor.snapshot().visible_items[0].name == "Brass Key"
    assert engine.cmd_processor.last_pickup is None
    assert "picked up Brass Key" in engine.process_input("/take brass key")
    reopened = LichenEngine(database)
    assert reopened.inventory.has("Brass Key")
    assert not reopened.cmd_processor.snapshot().visible_items


def test_adventure_take_requires_confirmed_access_and_keeps_other_objects(tmp_path):
    engine = LichenEngine(str(tmp_path / "lichen.db"))
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "**[Depot]**\nA dusty shelf.\n**Points of Interest:**\n- Power Pack (on shelf)\n"
        "**Items:**\n- Brass Key (inside a locked case)",
        "**[Depot]**\nThe case opens.\n**Points of Interest:**\n- Brass Key lies on the shelf.",
    ]
    engine.process_input("Explore the depot.")
    assert "no confirmed loose placement" in engine.process_input("take brass key")
    assert [item.name for item in engine.cmd_processor.snapshot().visible_items] == ["Power Pack"]
    engine.process_input("Open the case.")
    assert "picked up Brass Key" in engine.process_input("take brass key")
    assert [item.name for item in engine.cmd_processor.snapshot().visible_items] == ["Power Pack"]
    assert "Brass Key" not in engine.process_input("look")


def test_older_save_keeps_its_history_and_new_full_transcript(tmp_path):
    from lichen import checkpoint

    db = str(tmp_path / "lichen.db")
    engine = LichenEngine(db)
    old = checkpoint.capture(engine)
    old.pop("transcript")
    old["history"] = [["old message", "old reply"]]
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, old)
    engine = LichenEngine(db)
    engine.llm = Mock()
    long_reply = "The note reads " + "violet " * 400
    engine.llm.generate.return_value = long_reply
    engine.process_input("Read the note.")
    for _ in range(7):
        engine.process_input("inventory")
    resumed = LichenEngine(db)
    assert resumed.transcript[:2] == [("old message", "old reply"), ("Read the note.", long_reply)]
    assert len(resumed.transcript) == 9
    assert len(resumed.context_history) == 6
    assert all(message == "inventory" for message, _ in resumed.context_history)


def test_look_charts_start_and_resumed_pending_destination(tmp_path):
    db = str(tmp_path / "lichen.db")
    engine = LichenEngine(db)
    engine.llm = Mock()
    engine.llm.generate.return_value = "**[Depot]**\nA platform.\n**Exits:**\n- East to [Yard]"
    assert "platform" in engine.process_input("/look")
    engine.llm.generate.return_value = None
    assert "offline" in engine.process_input("east")
    resumed = LichenEngine(db)
    resumed.llm = Mock()
    resumed.llm.generate.side_effect = [None, "**[Yard]**\nA rail yard."]
    assert "offline" in resumed.process_input("look")
    assert "rail yard" in resumed.process_input("/look")
    assert "WEST to Depot" in resumed.process_input("look")
    assert resumed.llm.generate.call_count == 2


def test_blocked_placement_overrides_item_listing_until_opened(tmp_path):
    db = str(tmp_path / "lichen.db")
    engine = LichenEngine(db)
    engine.llm = Mock()
    engine.llm.generate.return_value = (
        "**[Depot]**\nGlass cases.\n**Items:**\n- Brass Key\n"
        "**Points of Interest:**\n- Brass Key (inside a locked case)"
    )
    engine.process_input("look")
    item_id = engine.cartographer.get_room("depot").items[0].item_id
    resumed = LichenEngine(db)
    assert not resumed.cmd_processor.snapshot().visible_items
    assert not resumed.cmd_processor.scene()["room"]["visible_items"]
    assert "no confirmed loose placement" in resumed.process_input("take brass key")
    resumed.llm = Mock()
    resumed.llm.generate.return_value = "**[Depot]**\nAn open case.\n**Items:**\n- Brass Key (on shelf)"
    resumed.process_input("Open the case.")
    assert "picked up" in resumed.process_input("take brass key")
    assert resumed.cmd_processor.last_pickup.item.id == item_id


def test_reading_recall_uses_saved_exchange_after_restart(tmp_path):
    db = str(tmp_path / "lichen.db")
    engine = LichenEngine(db)
    engine.llm = Mock()
    engine.llm.generate.return_value = "Two words: blue heron."
    engine.process_input("Read the folded note.")
    for _ in range(10):
        engine.process_input("inventory")
    resumed = LichenEngine(db)
    resumed.llm = Mock()
    assert "Two words: blue heron." in resumed.process_input("What did the folded note say?")
    assert "couldn't find" in resumed.process_input("What did the ledger say?")
    resumed.llm.generate.assert_not_called()


def test_plain_english_play_uses_saved_world_and_leaves_improvisation_to_narrator(tmp_path):
    engine = LichenEngine(str(tmp_path / "adventure.db"))
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "**[Workshop]**\nA workbench.\n**Items:**\n- Brass Key\n**Exits:**\n- North to [Hall]",
        "The smell of pine steadies you.",
        "**[Hall]**\nThe tiles gleam.",
    ]
    engine.process_input("I wake up in an old workshop.")
    assert "picked up Brass Key" in engine.process_input("I pick up the brass key.")
    assert "Brass Key" in engine.process_input("I check my pockets.")
    assert "pine" in engine.process_input("I take a deep breath.")
    assert "tiles gleam" in engine.process_input("I head north.")
    assert engine.llm.generate.call_count == 3


def test_adventure_controls_round_trip(tmp_path, monkeypatch):
    import asyncio
    from mycelium.tests.test_chat_api import post_chat
    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "active.db"))
    from lichen import api
    engine = LichenEngine()
    monkeypatch.setattr(api, "engine", engine)
    engine.llm = Mock()
    engine.llm.generate.return_value = "**[Workshop]**\nA bench.\n**Items:**\n- Key"
    engine.process_input("look")
    engine.process_input("take key")
    save = json.loads(asyncio.run(api.download_adventure()).body)
    from lichen import checkpoint
    confirmed = {"confirmed": True}
    assert post_chat(api.app, "/api/adventure/clear", **confirmed)[1]["history"] == []
    resumed = LichenEngine()
    assert resumed.visible_from == len(resumed.transcript) == 2
    assert resumed.inventory.has("Key")
    # A save from before there were modes has none, and starting something else must still keep it.
    engine.mode = None
    status, state = post_chat(api.app, "/api/adventure/start", mode="text", opening="preset")
    assert (status, state["room"]["name"]) == (200, "The Lantern Station")
    assert [past["scene"] for past in checkpoint.archived_adventures(engine)] == ["Workshop"]
    assert len(LichenEngine().transcript) == 1
    state = post_chat(api.app, "/api/adventure/open", **save)[1]
    assert state["room"]["name"] == "Workshop"
    assert state["history"] == save["transcript"]
    assert "Key" in state["inventory"]
    assert post_chat(api.app, "/api/adventure/open", version=1)[0] == 422
    assert LichenEngine().inventory.has("Key")


@pytest.mark.parametrize("mode", ["text", "free"])
def test_saved_opening_resumes_in_the_selected_mode(tmp_path, monkeypatch, mode):
    import asyncio
    from mycelium.tests.test_chat_api import post_chat

    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "active.db"))
    monkeypatch.setenv("LICHEN_STRUCTURED_TURNS", "0" if mode == "text" else "1")
    from lichen import api

    engine = LichenEngine()
    monkeypatch.setattr(api, "engine", engine)
    engine.llm = Mock()
    status, state = post_chat(api.app, "/api/adventure/start", mode=mode, opening="preset")
    assert status == 200
    assert state["mode"] == mode
    assert len(state["starter_actions"]) == 3
    assert post_chat(api.app, "/api/adventure/start", mode=mode, opening="preset")[0] == 409
    if mode == "text":
        assert state["room"]["items"] == ["Brass Key"]
        assert "picked up Brass Key" in engine.process_input("Take the brass key")
        assert "Lower Platform" in engine.process_input("Go east")
        assert "The Lantern Station" in engine.process_input("Go west")
    else:
        assert state["room"]["characters"][0]["name"] == "Courier"
        assert "Sealed letter on the table." in state["room"]["pois"]
        assert "Sealed Letter" not in state["inventory"]
    engine.llm.generate.assert_not_called()
    post_chat(api.app, "/api/adventure/clear", confirmed=True)
    resumed = LichenEngine()
    assert resumed.mode == mode
    assert resumed.structured_turns == (mode == "text")
    assert resumed.cartographer.current_room == ("lantern_station" if mode == "text" else "last_table")
    assert resumed.transcript[0][1] == state["history"][0][1]
    assert resumed.visible_from == len(resumed.transcript)

    save = json.loads(asyncio.run(api.download_adventure()).body)
    other = "free" if mode == "text" else "text"
    assert post_chat(api.app, "/api/adventure/start", mode=other, opening="preset", replace=True)[1]["mode"] == other
    assert LichenEngine().mode == other
    assert post_chat(api.app, "/api/adventure/open", **save)[1]["mode"] == mode
    assert LichenEngine().mode == mode


def test_legacy_save_requires_a_mode_on_import_and_keeps_its_transcript(tmp_path, monkeypatch):
    import asyncio
    from lichen import checkpoint
    from mycelium.tests.test_chat_api import post_chat

    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "active.db"))
    from lichen import api

    engine = LichenEngine(structured_turns=True)
    monkeypatch.setattr(api, "engine", engine)
    legacy = checkpoint.capture(engine)
    legacy.pop("mode")
    legacy.pop("transcript")
    legacy["history"] = [["Look around.", "Pine branches shift overhead."]]
    assert post_chat(api.app, "/api/adventure/open", **legacy)[0] == 409
    assert engine.mode is None
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, legacy)
    assert LichenEngine(structured_turns=True).mode == "text"
    assert LichenEngine(structured_turns=False).mode == "text"

    response = asyncio.run(api.open_adventure(api.AdventureFile.model_validate(legacy), legacy_mode="free"))
    assert response.status_code == 200
    assert json.loads(response.body)["history"] == legacy["history"]
    assert LichenEngine(structured_turns=True).mode == "free"


def test_custom_opening_rolls_back_on_generation_and_save_failure(tmp_path, monkeypatch):
    import sqlite3
    from lichen import checkpoint
    from mycelium.tests.test_chat_api import post_chat

    monkeypatch.setenv("LICHEN_DB", str(tmp_path / "active.db"))
    from lichen import api

    engine = LichenEngine()
    monkeypatch.setattr(api, "engine", engine)
    engine.llm = Mock()
    engine.llm.generate.return_value = None
    before = checkpoint.capture(engine)
    custom = {"mode": "free", "opening": "custom", "premise": "I am a watchmaker stranded on a ferry."}
    assert post_chat(api.app, "/api/adventure/start", **custom)[0] == 503
    assert checkpoint.capture(engine) == before
    engine.llm.generate.return_value = json.dumps({
        "narration": "A passenger asks you, the watchmaker, if you can repair her clock.",
        "room": {
            "name": "Ferry", "description": "The ferry creaks.",
            "points_of_interest": [], "exits": [], "items": [],
        },
        "handoff": None,
        "characters": [],
    })
    with monkeypatch.context() as broken:
        broken.setattr(engine.store, "put_record", Mock(side_effect=sqlite3.OperationalError))
        assert post_chat(api.app, "/api/adventure/start", **custom)[0] == 503
        assert checkpoint.capture(engine) == before
    assert LichenEngine().mode is None
    status, state = post_chat(api.app, "/api/adventure/start", **custom)
    assert status == 200
    assert state["room"]["name"] == "Ferry"
    assert state["history"][0][0] == custom["premise"]
    assert "watchmaker" in state["history"][0][1]
    assert LichenEngine().mode == "free"


def test_straw_features_merge_and_empty_item_is_not_pickable(tmp_path):
    engine = LichenEngine(str(tmp_path / "straw.db"))
    engine.llm = Mock()
    scene = (
        "**Straw**\nA clear tube.\n**Points of Interest:**\n"
        "- The opening of the straw, where the light is brighter.\n"
        "- The walls of the straw, covered in condensation.\n"
        "**Items:**\n- None visible.\n**Exits:**\n"
    )
    engine.llm.generate.side_effect = [
        scene + "USER: What can I do?\nYou have two options here.",
        scene.replace("brighter", "brightest").replace("condensation", "lichen"),
    ]
    assert "two options" not in engine.process_input("I'm inside a straw.")
    engine.process_input("I move toward the light.")
    resumed = LichenEngine(str(tmp_path / "straw.db"))
    look = resumed.process_input("look")
    assert look.count("opening of the straw") == look.count("walls of the straw") == 1
    assert "brighter" in look and "covered in condensation" in look
    assert not resumed.cmd_processor.snapshot().visible_items
    hint = resumed.process_input("What can I do?")
    assert "opening" in hint and "try something of your own" in hint


def test_crossing_the_straw_opening_charts_the_other_side(tmp_path):
    engine = LichenEngine(str(tmp_path / "straw.db"))
    engine.llm = Mock()
    straw = "**[Straw]**\nA clear tube.\n**Points of Interest:**\n- The opening of the straw, where the light is brightest."
    engine.llm.generate.side_effect = [straw, straw, "**[Cup Rim]**\nA ceramic ledge."]
    engine.process_input("I'm inside a straw.")
    reply = engine.process_input("I move quickly and attempt to exit through the opening")
    assert "ceramic ledge" in reply
    assert engine.cartographer.current_room == "cup_rim"
    assert engine.cartographer.world_map["straw"].exits["OUT"] == "cup_rim"
    assert "Straw" in engine.process_input("go in")


def test_inspect_guard_in_scene_without_making_guard_portable(tmp_path):
    engine = LichenEngine(str(tmp_path / "mansion.db"))
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "**[Lego Mansion]**\nA Lego figure stands guard.\n**Points of Interest:**\n"
        "- The Lego guard and his miniature armor\n**Items:**\n- Brass Key\n- Iron Key",
        "The guard stands beside a miniature suit of armor.",
    ]
    engine.process_input("I'm inside a Lego mansion.")
    assert "miniature suit" in engine.process_input("Look at the lego guard")
    assert "The Lego guard and his miniature armor" in engine.llm.generate.call_args.args[0]
    assert engine.cartographer.current_room == "lego_mansion"
    assert {item.name for item in engine.cmd_processor.snapshot().visible_items} == {"Brass Key", "Iron Key"}
    assert "Which one" in engine.process_input("examine key")
    assert "Brass Key" in engine.process_input("inspect brass key")
    assert engine.llm.generate.call_count == 2


def test_narrated_helmet_and_optional_second_parchment(tmp_path):
    db = str(tmp_path / "hall.db")
    engine = LichenEngine(db)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "**[Hall]**\nThe guard has a helmet.",
        "The guard hands you his helmet.\n[[OFFER: helmet]]",
        "He holds out a second parchment.\n[[OFFER: second parchment]]",
    ]
    engine.process_input("I approach the guard.")
    engine.process_input("I accept his helmet.")
    assert engine.inventory.has("helmet")
    assert "Would you like to carry" in engine.process_input("I reach for it.")
    engine = LichenEngine(db)
    assert not engine.inventory.has("second parchment")
    assert "helmet" in engine.process_input("What am I carrying?")
    assert "picked up" in engine.process_input("yes")
    assert engine.cmd_processor.last_pickup.room.name == "Hall"
    assert LichenEngine(db).inventory.has("second parchment")


def test_toy_store_pickup_handles_descriptive_item_and_hides_inline_markers(tmp_path):
    db = str(tmp_path / "toy-store.db")
    engine = LichenEngine(db)
    engine.llm = Mock()
    engine.llm.generate.side_effect = [
        "**Toy Store**\nTowering shelves fill the room.\n**Points of Interest:**\n"
        "- A large dollhouse stands against the far wall.\n**Items:**\n"
        "- A small, tarnished key lies beneath a nearby shelf.\n"
        "- A dusty, forgotten music box sits on a high shelf.\n**Exits:**\n"
        "- North, towards the dollhouse ([Dollhouse Room])\n\n"
        '“I can help you explore,” says Robby. [[OFFER: Robby\'s assistance]]',
        '“Welcome to the toy store,” says Robby. [[OFFER: Robby\'s insight into the toy store]]',
    ]
    reply = engine.process_input("I'm pea-sized and lost inside a toy store.")
    assert "I can help you explore" in reply and "[[OFFER" not in reply
    assert engine.cartographer.get_room("toy_store").exits == {"NORTH": "dollhouse_room"}
    assert "[[OFFER" not in engine.process_input("Ask Robby where we are")
    assert engine.cmd_processor.offer is None
    assert engine.process_input("Pick up the key") == "[System] You picked up A small, tarnished key."
    assert engine.llm.generate.call_count == 2
    resumed = LichenEngine(db)
    assert resumed.inventory.has("small, tarnished key")
    assert [item.name for item in resumed.cmd_processor.snapshot().visible_items] == ["A dusty, forgotten music box"]


def test_legacy_toy_store_save_recovers_key_from_prose(tmp_path):
    from lichen import checkpoint
    from lichen.inventory import Item

    db = str(tmp_path / "toy-store.db")
    engine = LichenEngine(db)
    room = engine.cartographer.parse_room("**[Toy Store]**\nTowering shelves.")
    label = "A small, tarnished key lies beneath a nearby shelf"
    key = Item(label, "")
    room.items = [key, Item(label + ". *Picked up*", "")]
    room.discovered_items = {item.name.casefold() for item in room.items}
    engine.store.put_record(checkpoint.CHECKPOINT_KEY, checkpoint.capture(engine))

    resumed = LichenEngine(db)
    assert len(resumed.cmd_processor.snapshot().visible_items) == 1
    assert "picked up" in resumed.process_input("Pick up the key")
    assert resumed.cmd_processor.last_pickup.item.id == key.item_id
    assert not resumed.cmd_processor.snapshot().visible_items


def test_text_premise_seeds_the_letter_and_the_back_door(tmp_path):
    engine = LichenEngine(str(tmp_path / "premise.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = json.dumps(empty_tavern())
    engine.start_adventure("text", SEALED_LETTER)

    room = engine.cartographer.get_room(engine.cartographer.current_room)
    assert [(item.name, item.description) for item in room.items] == [("Sealed letter", "between us")]
    assert "Back door" in room.points_of_interest
    assert room.uncharted_exits == {"OUT"}
    assert "Items:\n- Sealed letter" in engine.transcript[0][1]
    assert engine.process_input("Take the letter.") == "[System] You picked up Sealed letter."
    assert engine.inventory.has("sealed letter")


def test_text_premise_following_the_back_door_charts_the_other_side(tmp_path):
    engine = LichenEngine(str(tmp_path / "premise.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = json.dumps(empty_tavern())
    engine.start_adventure("text", SEALED_LETTER)
    origin = engine.cartographer.current_room

    engine.llm.generate.return_value = json.dumps({
        "narration": "You follow her through the back door into a rain-slick alley.",
        "room": {
            "name": "Alley behind the Tavern", "description": "Rain sheets across the cobbles.",
            "points_of_interest": [], "exits": [], "items": [],
        },
        "handoff": None, "characters": [],
    })
    reply = engine.process_input("Follow her through the back door.")
    assert "Alley behind the Tavern" in reply
    assert engine.cartographer.current_room == "alley_behind_the_tavern"
    assert engine.cartographer.world_map[origin].exits["OUT"] == "alley_behind_the_tavern"


@pytest.mark.parametrize("opening, props, passages", [
    (SEALED_LETTER, [("Sealed letter", "between us")], [("Back door", "OUT")]),
    ("I wake in a cell. A guard slides a bowl of water through the bars and leaves a rusted key on the floor.",
     [("Bowl of water", None), ("Rusted key", "on the floor")], []),
    ("A snowbound cabin. My brother sets a rifle on the table between us and says nothing.",
     [("Rifle", "on the table")], []),
    ("A cramped ferry cabin at night. I am a watchmaker travelling to the mainland with a case of tools.",
     [], []),
    ("A desert waystation. Nobody has come through the north door in weeks.", [], []),
    ("The market at dawn. A fishmonger hands me a wrapped parcel and points me toward the harbour gate.",
     [("Wrapped parcel", None)], [("Gate", "OUT")]),
], ids=["sealed-letter", "cell", "cabin", "ferry", "unused-door", "market"])
def test_premise_extraction_reads_props_and_routes(opening, props, passages):
    assert [(prop.name, prop.placement) for prop in premise_objects(opening)] == props
    assert [(passage.name, passage.direction) for passage in premise_passages(opening)] == passages


# Twenty player-written openings: what the premise names, not what the draft registers.
# Possession ("I carry a knife"), action verbs ("knocks over a bottle"), and fire verbs ("a candle
# burns") stay out on purpose; see docs/archive/PREMISE_COVERAGE.md.
PREMISE_CORPUS = [
    ("A market at dawn. A fishmonger hands me a wrapped parcel and points me toward the harbour gate.",
     {"Wrapped parcel"}),
    ("I wake in a cell. A guard slides a bowl of water through the bars and leaves a rusted key on the floor.",
     {"Bowl of water", "Rusted key"}),
    ("A snowbound cabin. My brother sets a rifle on the table between us and says nothing.", {"Rifle"}),
    ("The harbour at night. Someone has left a lantern on the pier.", {"Lantern"}),
    ("A sealed letter sits on the table in front of me.", {"Sealed letter"}),
    ("The ferry cabin. My case of tools is under the bunk.", {"Case of tools"}),
    ("A tavern. A stranger offers me a drink and a room key.", {"Drink", "Room key"}),
    ("A laboratory. My mentor hands me a sealed envelope marked urgent.", {"Sealed envelope marked urgent"}),
    ("A rooftop at midnight. I grip the ledge and pull myself up.", set()),
    ("A dock at dawn. A sailor hands me a manifest and points at the ship.", {"Manifest"}),
    ("A train platform. The conductor sets my suitcase beside me.", {"Suitcase"}),
    ("An empty office. A key card lies on the desk.", {"Key card"}),
    ("A basement. Someone has put a crowbar on the workbench.", {"Crowbar"}),
    ("A lighthouse. The keeper hands me a brass telescope and a logbook.", {"Brass telescope", "Logbook"}),
    ("I stand in a rain-soaked street with a folded map.", set()),
    ("An alley behind the bakery. A cat knocks over a milk bottle.", set()),
    ("A quiet chapel. A candle burns on the altar.", set()),
    ("The tavern sits at the crossroads.", set()),
    ("Storm clouds gather over the yard. The gate is open.", set()),
    ("I carry a long knife and a coil of rope.", set()),
]


@pytest.mark.parametrize(("opening", "expected"), PREMISE_CORPUS)
def test_premise_corpus_seeds_the_named_props(opening, expected):
    assert {prop.name for prop in premise_objects(opening)} == expected


def test_a_premise_prop_behind_a_lock_stays_scenery():
    room = Room("vault", "Vault", "A cold room.")
    assert seed_room(room, "She sets a brass key inside a locked cabinet.")
    assert not room.items
    assert "brass key" in room.blocked_items
    assert room.points_of_interest == ["Brass key (inside a locked cabinet)"]


def test_packed_container_crosses_a_room_boundary_and_survives_restart(tmp_path, monkeypatch):
    from lichen import api, checkpoint

    database = str(tmp_path / "pack.db")
    engine = LichenEngine(database)
    engine.llm = Mock()
    engine.start_adventure("text", None)
    assert "picked up" in engine.process_input("Take the brass key.")
    key_id = engine.inventory.get_item("Brass Key").item_id

    assert engine.process_input("Put the brass key in the flask.") == "[System] You pack Brass Key in Flask."
    assert not engine.inventory.has("Brass Key")
    assert "Flask (holds Brass Key)" in engine.process_input("inventory")
    from lichen import api as lichen_api
    monkeypatch.setattr(lichen_api, "engine", engine)
    sidebar = lichen_api.state_payload()
    assert sidebar["inventory"] == ["Compass", "Flask"]
    assert sidebar["inventory_items"] == [
        {"name": "Compass", "contents": []}, {"name": "Flask", "contents": ["Brass Key"]},
    ]
    assert "Lower Platform" in engine.process_input("Go east.")
    assert engine.inventory.has("Flask")
    assert engine.process_input("Take the brass key.") == (
        "[System] Brass Key is in Flask. Take it from there."
    )
    engine.llm.generate.assert_not_called()

    snapshot = engine.cmd_processor.snapshot()
    held = next(item for item in snapshot.inventory if item.name == "Flask")
    assert [(content.name, content.id) for content in held.contents] == [("Brass Key", key_id)]
    saved = checkpoint.capture(engine)
    assert api.AdventureFile.model_validate(saved).inventory[1].contents[0].item_id == key_id

    resumed = LichenEngine(database)
    flask = resumed.inventory.get_item("Flask")
    assert [(item.name, item.item_id) for item in flask.contents] == [("Brass Key", key_id)]
    assert resumed.cartographer.get_room(resumed.cartographer.current_room).name == "Lower Platform"
    assert resumed.process_input("Take the brass key from the flask.") == (
        "[System] You take Brass Key from Flask."
    )
    assert resumed.inventory.has("Brass Key")
    assert resumed.inventory.get_item("Brass Key").item_id == key_id
    assert not resumed.inventory.get_item("Flask").contents


def test_a_carried_item_can_be_set_down_and_taken_again(tmp_path):
    database = str(tmp_path / "place.db")
    engine = LichenEngine(database)
    engine.llm = Mock()
    engine.start_adventure("text", None)
    assert "picked up Brass Key" in engine.process_input("Take the brass key.")
    key_id = engine.inventory.get_item("Brass Key").item_id

    assert engine.process_input("Drop the brass key on the counter.") == (
        "[System] You set Brass Key down on the counter."
    )
    room = engine.cartographer.get_room(engine.cartographer.current_room)
    assert [(item.name, item.description, item.item_id) for item in room.items] == [
        ("Brass Key", "on the counter", key_id)
    ]
    assert not engine.inventory.has("Brass Key")
    assert [item.name for item in engine.cmd_processor.snapshot().visible_items] == ["Brass Key"]

    resumed = LichenEngine(database)
    room = resumed.cartographer.get_room(resumed.cartographer.current_room)
    assert [(item.name, item.item_id) for item in room.items] == [("Brass Key", key_id)]
    assert resumed.process_input("Take the brass key.") == "[System] You picked up Brass Key."
    assert resumed.inventory.get_item("Brass Key").item_id == key_id
    assert not resumed.cartographer.get_room("lantern_station").items


def test_a_short_name_answers_where_a_long_named_item_was_taken(tmp_path):
    engine = LichenEngine(str(tmp_path / "recall.db"))
    engine.llm = Mock()
    engine.start_adventure("text", None)
    room = engine.cartographer.get_room(engine.cartographer.current_room)
    room.items.append(Item(name="Chipped Enamel Mug", description="A chipped enamel mug."))
    assert engine.process_input("Take the mug.") == "[System] You picked up Chipped Enamel Mug."
    assert engine.process_input("Where did I take the mug?") == (
        f"You picked up Chipped Enamel Mug in {room.name}."
    )


def test_a_packed_item_must_be_taken_out_before_it_is_set_down(tmp_path):
    engine = LichenEngine(str(tmp_path / "place.db"))
    engine.llm = Mock()
    engine.start_adventure("text", None)
    engine.process_input("Take the brass key.")
    engine.process_input("Put the brass key in the flask.")
    assert engine.process_input("Drop the brass key.") == (
        "[System] Brass Key is in Flask. Take it out first."
    )
    assert engine.process_input("Take the brass key from the flask.") == (
        "[System] You take Brass Key from Flask."
    )
    assert "set Brass Key down on the ground" in engine.process_input("Drop the brass key.")


def test_container_commands_name_the_obstacle(tmp_path):
    engine = LichenEngine(str(tmp_path / "pack.db"))
    engine.llm = Mock()
    engine.start_adventure("text", None)
    engine.process_input("Take the brass key.")

    assert "empty" in engine.process_input("Take the brass key from the flask.")
    assert "cannot hold itself" in engine.process_input("Put the flask in the flask.")
    assert "pack Brass Key in Flask" in engine.process_input("Put the brass key in the flask.")
    assert "holds something" in engine.process_input("Put the flask in the compass.")
    assert "map isn't in Flask" in engine.process_input("Take the map from the flask.")
    assert "Compass is empty" in engine.process_input("Take the brass key from the compass.")
    assert "aren't carrying" in engine.process_input("Put the lantern in the flask.")
    assert engine.process_input("Unpack the flask.") == "[System] You empty Flask: Brass Key."
    assert "Compass" in engine.inventory.list_items()
    assert engine.inventory.has("Brass Key")


def test_a_container_holds_four_items_and_stops(tmp_path):
    engine = LichenEngine(str(tmp_path / "pack.db"))
    engine.llm = Mock()
    engine.start_adventure("text", None)
    for name in ("Map", "Rope", "Coin", "Charm", "Pin"):
        assert engine.inventory.acquire(Item(name, ""))
    for name in ("Map", "Rope", "Coin", "Charm"):
        assert "pack" in engine.process_input(f"Put the {name} in the flask.")
    assert engine.process_input("Put the pin in the flask.") == "[System] Flask is full."
    assert engine.process_input("Unpack the flask.") == (
        "[System] You empty Flask: Map, Rope, Coin, Charm."
    )
    assert engine.inventory.has("Pin") and engine.inventory.has("Charm")


def test_whispering_woods_maps_bold_items_after_a_greeting(tmp_path):
    engine = LichenEngine(str(tmp_path / "woods.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = (
        "**Welcome, traveler!**\n\n"
        "You find yourself in the **Whispering Woods**, the sun dappling through the dense canopy above.\n\n"
        "**Points of Interest:**\n- A **towering oak tree** with initials carved into its trunk.\n"
        "- A small, bubbling stream cutting through the forest floor.\n\n"
        "**Items:**\n- A **Gnarled Stick** (useful for prodding or support) leans against the oak tree.\n"
        "- A **Wicker Basket** sits by the stream, half-buried in leaves.\n\n"
        "**Exits:**\n- North, deeper into the woods.\n- South, towards a faint clearing.\n\n"
        "You're carrying:\n- A **Compass**\n- A **Flask**"
    )
    engine.process_input("Take me on an adventure; you pick")
    snapshot = engine.cmd_processor.snapshot()
    assert snapshot.room.name == "Whispering Woods"
    assert [item.name for item in snapshot.visible_items] == ["A Gnarled Stick", "A Wicker Basket"]
    assert "sun dappling" in engine.process_input("look")
    assert "picked up" in engine.process_input("take stick")
    engine.llm.generate.assert_called_once()
    assert engine.inventory.has("gnarled stick")
    assert [item.name for item in engine.cmd_processor.snapshot().visible_items] == ["A Wicker Basket"]
