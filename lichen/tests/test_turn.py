import json
import sqlite3
from unittest.mock import Mock
from uuid import uuid4

import pytest

from lichen.engine import LichenEngine
from lichen.turn import TURN_SCHEMA


def turn(*, narration="The guard waits.", room=None, handoff=None, containers=(), placement=None):
    return json.dumps({
        "narration": narration, "room": room, "handoff": handoff, "containers": list(containers),
        "placement": placement,
    })


def room(name, *, items=(), exits=()):
    return {
        "name": name,
        "description": f"You stand in {name}.",
        "points_of_interest": ["A clock is ticking."],
        "items": [
            {"name": label, "placement": placement, "reachable": reachable}
            for label, placement, reachable in items
        ],
        "exits": [{"direction": direction, "destination": target} for direction, target in exits],
    }


def adventure(path, *drafts):
    engine = LichenEngine(str(path), structured_turns=True)
    engine.llm = Mock()
    engine.llm.generate.side_effect = drafts
    return engine


def test_text_adventure_uses_shared_stamina_and_resumes_after_pause(tmp_path):
    path = tmp_path / "text.db"
    engine = LichenEngine(str(path))
    engine.start_adventure("text", None)
    engine.llm = Mock()
    engine.llm.generate.return_value = turn(narration="The clock ticks.")
    engine.physics.energy.stamina = 0.5
    assert "clock ticks" in engine.process_input("I wait quietly.")
    assert "shared stamina is low" in engine.llm.generate.call_args.args[0]
    assert engine.physics.energy.stamina == 0
    assert "out of stamina" in engine.process_input("I wait quietly.")
    engine.llm.generate.assert_called_once()
    assert "recovered" in engine.process_input("/pause")
    assert LichenEngine(str(path)).physics.energy.stamina == 45


def test_key_and_stick_are_resolved_from_structured_items(tmp_path):
    path = tmp_path / "adventure.db"
    opening = room("Toy Store", items=[
        ("Tarnished Key", "Beneath the shelf", True),
        ("Gnarled Stick", "Beside the shelf", True),
    ])
    engine = adventure(path, turn(room=opening, narration="**Welcome, traveler!**"))
    assert "Toy Store" in engine.process_input("Choose an adventure for me.")
    assert engine.llm.generate.call_args.kwargs["response_schema"] == TURN_SCHEMA
    assert "picked up Tarnished Key" in engine.process_input("Pick up the key")
    assert "picked up Gnarled Stick" in engine.process_input("take stick")
    engine.llm.generate.assert_called_once()
    resumed = adventure(path)
    assert resumed.inventory.has("Tarnished Key")
    assert resumed.inventory.has("Gnarled Stick")
    assert not resumed.cmd_processor.snapshot().visible_items


def test_structured_turn_sets_a_carried_item_down_with_a_placement(tmp_path):
    path = tmp_path / "place.db"
    engine = adventure(path)
    engine.start_adventure("text", None)
    engine.llm = Mock()
    assert "picked up Brass Key" in engine.process_input("Take the brass key.")
    key = engine.inventory.get_item("Brass Key")
    engine.llm.generate.return_value = turn(
        narration="You set the key on the bench and step back.",
        placement={"item_id": str(key.item_id), "placement": "on the bench"},
    )
    reply = engine.process_input("I leave the key on the bench.")
    assert reply.endswith("You set Brass Key down on the bench.")
    assert not engine.inventory.has("Brass Key")
    room_slug = engine.cartographer.current_room
    assert [(item.name, item.description) for item in engine.cartographer.get_room(room_slug).items] == [
        ("Brass Key", "on the bench")
    ]
    assert [item.name for item in engine.cmd_processor.snapshot().visible_items] == ["Brass Key"]

    resumed = adventure(path)
    placed = resumed.cartographer.get_room(resumed.cartographer.current_room).items
    assert [(item.name, item.description) for item in placed] == [("Brass Key", "on the bench")]
    assert not resumed.inventory.has("Brass Key")


def test_placement_proposal_is_refused_for_an_item_the_player_does_not_carry(tmp_path):
    path = tmp_path / "place.db"
    engine = adventure(path)
    engine.start_adventure("text", None)
    compiler = Mock()
    engine.llm = compiler
    compass = engine.inventory.get_item("Compass")
    compiler.generate.side_effect = [
        turn(narration="You set the compass on the bench.",
             placement={"item_id": str(uuid4()), "placement": "on the bench"}),
        turn(narration="You set the compass on the bench.",
             placement={"item_id": str(compass.item_id), "placement": "on the bench"}),
    ]
    reply = engine.process_input("I leave the compass on the bench.")
    assert reply.endswith("You set Compass down on the bench.")
    assert "Set down only an item_id the player carries." in compiler.generate.call_args.args[0]
    assert not engine.inventory.has("Compass")


def test_structured_turn_packs_and_unpacks_through_the_container_rules(tmp_path):
    engine = adventure(tmp_path / "pack.db")
    engine.start_adventure("text", None)
    engine.llm = Mock()
    assert "picked up Brass Key" in engine.process_input("Take the brass key.")
    key_id = str(engine.inventory.get_item("Brass Key").item_id)
    flask_id = str(engine.inventory.get_item("Flask").item_id)

    engine.llm.generate.return_value = turn(
        narration="You hide the key away.",
        containers=[{"action": "pack", "item_id": key_id, "container_id": flask_id}],
    )
    assert engine.process_input("I hide the key inside the flask.") == (
        "You hide the key away.\n\nYou pack Brass Key in Flask."
    )
    assert not engine.inventory.has("Brass Key")
    flask = next(item for item in engine.cmd_processor.scene()["inventory"] if item["name"] == "Flask")
    assert flask["contents"] == [{"id": key_id, "name": "Brass Key"}]
    snapshot = engine.cmd_processor.snapshot()
    held = next(item for item in snapshot.inventory if item.name == "Flask")
    assert [(content.name, str(content.id)) for content in held.contents] == [("Brass Key", key_id)]

    engine.llm = Mock()
    engine.llm.generate.return_value = turn(
        narration="You fish the key out.",
        containers=[{"action": "unpack", "item_id": key_id, "container_id": flask_id}],
    )
    assert engine.process_input("I fish the key out of the flask.") == (
        "You fish the key out.\n\nYou take Brass Key from Flask."
    )
    assert engine.inventory.has("Brass Key")
    assert not engine.inventory.get_item("Flask").contents


def test_a_pack_proposal_for_an_unpacked_item_is_refused_and_corrected(tmp_path):
    engine = adventure(tmp_path / "pack.db")
    engine.start_adventure("text", None)
    engine.llm = Mock()
    engine.process_input("Take the brass key.")
    key_id = str(engine.inventory.get_item("Brass Key").item_id)
    flask_id = str(engine.inventory.get_item("Flask").item_id)
    assert "pack Brass Key in Flask" in engine.process_input("Put the brass key in the flask.")

    engine.llm.generate.side_effect = [
        turn(narration="You push the key deeper.", containers=[
            {"action": "pack", "item_id": key_id, "container_id": flask_id},
        ]),
        turn(narration="You fish the key out.", containers=[
            {"action": "unpack", "item_id": key_id, "container_id": flask_id},
        ]),
    ]
    reply = engine.process_input("I fish the key out of the flask.")
    assert reply == "You fish the key out.\n\nYou take Brass Key from Flask."
    assert "Pack only an item_id the player currently carries." in engine.llm.generate.call_args.args[0]
    assert engine.inventory.has("Brass Key")


def test_an_observation_turn_cannot_pack_anything(tmp_path):
    engine = adventure(tmp_path / "pack.db")
    engine.start_adventure("text", None)
    engine.llm = Mock()
    engine.process_input("Take the brass key.")
    key_id = str(engine.inventory.get_item("Brass Key").item_id)
    flask_id = str(engine.inventory.get_item("Flask").item_id)
    engine.llm.generate.side_effect = [
        turn(narration="You look closely at the key.", containers=[
            {"action": "pack", "item_id": key_id, "container_id": flask_id},
        ]),
        turn(narration="You look closely at the key."),
    ]
    assert engine.process_input("I examine the brass key closely.") == "You look closely at the key."
    assert engine.inventory.has("Brass Key")


def test_handoffs_use_same_transfer_and_preserve_offer_identity(tmp_path):
    path = tmp_path / "adventure.db"
    engine = adventure(
        path, turn(room=room("Hall")),
        turn(handoff={"item_id": None, "new_item_name": "Helmet"}),
        turn(handoff={"item_id": None, "new_item_name": "Second Parchment"}),
    )
    engine.process_input("Start in the hall.")
    assert "picked up Helmet" in engine.process_input("I accept his helmet.")
    assert "Would you like to carry" in engine.process_input("I reach for the second parchment.")
    pending = engine.cmd_processor.pending_transfer
    resumed = adventure(path)
    assert resumed.cmd_processor.pending_transfer == pending
    assert "Helmet" in resumed.process_input("What am I carrying?")
    assert not resumed.inventory.has("Second Parchment")
    assert "picked up Second Parchment" in resumed.process_input("yes")
    assert resumed.cmd_processor.last_pickup.item.id == pending.item.id
    resumed.llm.generate.assert_not_called()


def test_structured_handoff_checks_availability_and_capacity(tmp_path):
    path = tmp_path / "adventure.db"
    opening = room("Hall", items=[("Parchment", "Inside a locked case", False)])
    invalid = turn(handoff={"item_id": str(uuid4()), "new_item_name": None})
    unavailable = turn(handoff={"item_id": None, "new_item_name": "Parchment"})
    engine = adventure(path, turn(room=opening), invalid, unavailable)
    engine.process_input("Start in the hall.")
    stamina = engine.physics.energy.stamina
    assert "couldn't resolve" in engine.process_input("I reach for the parchment.")
    assert engine.physics.energy.stamina == stamina
    assert engine.cmd_processor.pending_transfer is None
    assert not engine.inventory.has("Parchment")

    engine.llm.generate.side_effect = [
        turn(handoff={"item_id": None, "new_item_name": "Helmet"}, narration="The helmet is now yours."),
    ]
    engine.inventory.max_slots = len(engine.inventory.inventory)
    response = engine.process_input("I accept the helmet.")
    assert "cannot carry" in response and "now yours" not in response
    assert not engine.inventory.has("Helmet")


def test_named_and_uncharted_routes_use_structured_room_and_return(tmp_path):
    path = tmp_path / "adventure.db"
    engine = adventure(path, turn(room=room("Woods", exits=[("SOUTH", None)])))
    engine.process_input("Start in the woods.")
    assert "SOUTH (unexplored)" in engine.process_input("look")
    resumed = adventure(path, turn(room=room("Clearing")))
    assert "Clearing" in resumed.process_input("go south")
    assert resumed.cmd_processor.snapshot().exits[0].target == "woods"
    assert "Woods" in resumed.process_input("go north")
    resumed.llm.generate.assert_called_once()


def test_replayed_turn_id_charges_and_transfers_only_once(tmp_path, monkeypatch):
    path = tmp_path / "adventure.db"
    raw_offer = turn(handoff={"item_id": None, "new_item_name": "Helmet"})
    engine = adventure(path, turn(room=room("Hall")), raw_offer, raw_offer)
    engine.process_input("Start in the hall.")
    request_id = str(uuid4())
    with monkeypatch.context() as patch:
        patch.setattr(engine.store, "put_record", Mock(side_effect=sqlite3.OperationalError("injected")))
        assert "could not save" in engine.process_input("I accept the helmet.", request_id).lower()
    assert not engine.inventory.has("Helmet")
    reply = engine.process_input("I accept the helmet.", request_id)
    assert "picked up Helmet" in reply
    resumed = adventure(path)
    stamina = resumed.physics.energy.stamina
    assert resumed.process_input("I accept the helmet.", request_id) == reply
    assert "already used" in resumed.process_input("take a parchment", request_id)
    assert resumed.physics.energy.stamina == stamina
    assert resumed.inventory.list_items().count("Helmet") == 1
    assert len(resumed.cmd_processor.pickups) == 1
    resumed.llm.generate.assert_not_called()


@pytest.mark.parametrize("reply", [turn(narration="Robby can help you explore."), "not JSON"])
def test_dialogue_cannot_create_a_pending_transfer(tmp_path, reply):
    engine = adventure(tmp_path / "adventure.db", turn(room=room("Hall")), reply, reply)
    engine.process_input("Start in the hall.")
    engine.process_input("Ask Robby to help.")
    assert engine.cmd_processor.pending_transfer is None


def test_existing_item_handoff_resolves_by_id_and_rechecks_it_on_confirmation(tmp_path):
    engine = adventure(tmp_path / "adventure.db", turn(room=room("Hall", items=[
        ("First Parchment", "On the table", True),
        ("Second Parchment", "On the shelf", True),
    ])))
    engine.process_input("Start in the hall.")
    second = engine.cartographer.get_room("hall").items[1]
    offer = turn(handoff={"item_id": str(second.item_id), "new_item_name": None})
    engine.llm.generate.side_effect = [offer, offer]
    assert "Second Parchment" in engine.process_input("I reach toward the shelf.")
    assert "leave" in engine.process_input("no")
    assert not engine.inventory.has("Second Parchment")
    engine.process_input("I reach toward the shelf.")
    assert "picked up Second Parchment" in engine.process_input("yes")
    assert engine.cmd_processor.last_pickup.item.id == second.item_id
    assert [item.name for item in engine.cmd_processor.snapshot().visible_items] == ["First Parchment"]


def test_bare_yes_cannot_create_an_offer_after_a_refusal(tmp_path):
    engine = adventure(
        tmp_path / "adventure.db", turn(room=room("Hall")),
        turn(narration="The guard keeps the helmet. Answer my riddle first."),
        turn(handoff={"item_id": None, "new_item_name": "Helmet"}),
        turn(narration="The guard repeats the riddle."),
    )
    engine.process_input("Start in the hall.")
    engine.process_input("I reach for the helmet.")
    assert engine.process_input("yes") == "The guard repeats the riddle."
    assert not engine.inventory.has("Helmet")
    assert engine.cmd_processor.pending_transfer is None


def test_looking_inside_dormant_cube_cannot_invent_a_carry_offer(tmp_path):
    opening = room("Chamber of Tubes")
    opening["points_of_interest"] = ["A dormant tube that appears to be filled with shadows."]
    engine = adventure(
        tmp_path / "adventure.db", turn(room=opening),
        turn(handoff={"item_id": None, "new_item_name": "Lever"}),
        turn(narration="Do you mean the dormant tube with the shadows inside?"),
    )
    engine.process_input("We are trapped in a land of infinite tubes, tunnels, slides, and ballpits")
    reply = engine.process_input("Look inside the dormant cube")
    assert "dormant tube" in reply and "carry" not in reply
    for call in engine.llm.generate.call_args_list[1:]:
        assert call.kwargs["response_schema"]["properties"]["handoff"] == {"type": "null"}
    assert engine.cmd_processor.pending_transfer is None
    assert engine.inventory.list_items() == ["Compass", "Flask"]


def test_new_handoff_needs_an_object_in_the_story(tmp_path):
    engine = adventure(
        tmp_path / "adventure.db", turn(room=room("Hall")),
        turn(handoff={"item_id": None, "new_item_name": "Lever"}),
        turn(narration="The guard glances over."),
    )
    engine.process_input("Start in the hall.")
    assert engine.process_input("I wave to the guard.") == "The guard glances over."
    assert engine.cmd_processor.pending_transfer is None


def test_tavern_sidebar_keeps_character_identity_after_introduction(tmp_path, monkeypatch):
    import asyncio

    from mycelium.tests.test_chat_api import post_chat

    path = tmp_path / "tavern.db"
    engine = adventure(path, turn(room=room("Tavern", exits=[("EAST", "Yard")])))
    engine.process_input("Good evening")
    engine.llm.generate.side_effect = [json.dumps({
        "narration": "A **Dwarf** nurses an ale, and a hooded **Figure** sits in the corner.",
        "room": None, "handoff": None, "characters": [
            {"character_id": None, "name": "Dwarf", "description": "Nursing an ale"},
            {"character_id": None, "name": "Hooded Figure", "description": "Seated in the corner"},
        ],
    })]
    engine.process_input("look at patrons")
    dwarf_id = engine.cartographer.get_room("tavern").characters[0].character_id
    engine.llm.generate.side_effect = [json.dumps({
        "narration": "The dwarf introduces himself as **Thorgrim**.",
        "room": None, "handoff": None, "characters": [
            {"character_id": str(dwarf_id), "name": "Thorgrim", "description": None},
        ],
    })]
    engine.process_input("I return the dwarf's greeting")

    monkeypatch.setenv("LICHEN_DB", str(path))
    from lichen import api
    monkeypatch.setattr(api, "engine", adventure(path, turn(room=room("Yard"))))
    data = json.loads(asyncio.run(api.saved_adventure()).body)
    assert data["room"]["characters"] == [
        {"id": str(dwarf_id), "name": "Thorgrim", "description": "Nursing an ale"},
        {"id": data["room"]["characters"][1]["id"], "name": "Hooded Figure", "description": "Seated in the corner"},
    ]
    save = json.loads(asyncio.run(api.download_adventure()).body)
    assert post_chat(api.app, "/api/adventure/open", **save)[0] == 200
    assert post_chat(api.app, message="east")[1]["room"]["characters"] == []
    assert post_chat(api.app, message="west")[1]["room"]["characters"] == data["room"]["characters"]


def test_tavern_conversation_recovers_from_invalid_turn_fields(tmp_path):
    from lichen.turn import NARRATION_SCHEMA, SOCIAL_TURN_SCHEMA

    path = tmp_path / "tavern.db"
    malformed = json.loads(turn(narration="You sit down beside the dwarf."))
    malformed["handoff"] = {"item_id": "invalid", "new_item_name": None}
    reply = "Thorgrim pulls out a stool and calls to the bartender for an ale."
    engine = adventure(
        path, turn(room=room("Tavern")), json.dumps(malformed), json.dumps({"narration": reply}),
    )
    engine.process_input("Good evening")
    action = "Sit next to the dwarf and ask for an ale"
    assert engine.process_input(action) == reply
    first, retry = engine.llm.generate.call_args_list[-2:]
    assert first.kwargs["response_schema"] == SOCIAL_TURN_SCHEMA
    assert retry.kwargs["response_schema"] == NARRATION_SCHEMA
    assert engine.cartographer.current_room == "tavern"
    assert engine.cmd_processor.pending_transfer is None
    assert engine.inventory.list_items() == ["Compass", "Flask"]
    assert adventure(path).transcript[-1] == (action, reply)


def test_serving_ale_does_not_create_an_inventory_offer(tmp_path):
    engine = adventure(
        tmp_path / "tavern.db", turn(room=room("Tavern")),
        turn(narration="The bartender sets an ale on the bar.",
             handoff={"item_id": None, "new_item_name": "Ale"}),
    )
    engine.process_input("Good evening")
    assert engine.process_input("Sit next to the dwarf and ask for an ale") == "The bartender sets an ale on the bar."
    assert engine.cmd_processor.pending_transfer is None
    assert not engine.inventory.has("Ale")


@pytest.mark.parametrize("bad_id", ["Thorgrim", str(uuid4())], ids=["malformed", "unknown"])
def test_tavern_dialogue_continues_when_character_ids_are_wrong(tmp_path, bad_id):
    from lichen.cartographer import Room
    from lichen.turn import Character

    path = tmp_path / "tavern.db"
    response = "Thorgrim chuckles and pushes the tankard closer. 'Here's to clear priorities.'"
    draft = json.loads(turn(narration=response))
    draft["characters"] = [
        {"character_id": bad_id, "name": "Other Thorgrim", "description": None}
    ]
    engine = adventure(path, json.dumps(draft))
    tavern = Room("tavern", "Tavern", "A lively tavern.")
    thorgrim = Character("Thorgrim", "Seated at the bar.")
    tavern.characters.append(thorgrim)
    engine.cartographer.record_room(tavern)

    assert engine.process_input("I'm here to kick ass and chew bubblegum") == response
    engine.llm.generate.assert_called_once()
    resumed = adventure(path)
    assert resumed.cartographer.get_room("tavern").characters == [thorgrim]
    assert resumed.cmd_processor.pending_transfer is None


@pytest.mark.parametrize("entity", ["character", "room item", "inventory item"])
def test_saved_world_rejects_a_turn_that_loses_an_entity(tmp_path, monkeypatch, entity):
    from lichen.turn import Character

    path = tmp_path / "tavern.db"
    engine = adventure(path, turn(room=room("Tavern", items=[("Tankard", "On the bar", True)])))
    assert "Tavern" in engine.process_input("Start in a tavern.")
    tavern = engine.cartographer.get_room("tavern")
    tavern.characters.append(Character("Thorgrim", "Seated at the bar."))
    engine.process_input("look")

    def drop_entity(text):
        if entity == "character":
            tavern.characters.clear()
        elif entity == "room item":
            tavern.items.clear()
        else:
            engine.inventory.inventory.clear()
        engine._remember(text, "The room is suddenly empty.")
        return "The room is suddenly empty."

    with monkeypatch.context() as patch:
        patch.setattr(engine, "_run_turn", drop_entity)
        assert "conflicted with the saved world" in engine.process_input("I look around.")

    for saved_engine in (engine, adventure(path)):
        saved = saved_engine.cartographer.get_room("tavern")
        assert [person.name for person in saved.characters] == ["Thorgrim"]
        assert [item.name for item in saved.items] == ["Tankard"]
        assert saved_engine.inventory.list_items() == ["Compass", "Flask"]
        assert saved_engine.transcript[-1][0] == "look"


def test_dialogue_does_not_turn_an_earlier_drink_order_into_inventory(tmp_path):
    reply = "Thorgrim laughs. 'In that order?'"
    engine = adventure(
        tmp_path / "tavern.db", turn(room=room("Tavern")),
        turn(narration="The bartender pours your ale."),
        turn(narration=reply, handoff={"item_id": None, "new_item_name": "Ale"}),
    )
    engine.process_input("Good evening")
    engine.process_input("I sit next to the dwarf and tell him I would like an ale")
    assert engine.process_input("I'm here to kick ass and chew bubblegum") == reply
    assert engine.cmd_processor.pending_transfer is None
    assert not engine.inventory.has("Ale")


def test_untracked_bold_mentions_are_checked_and_revisited_after_restart(tmp_path, capsys):
    path = tmp_path / "tavern.db"
    opening = room("Tavern", items=[("Tankard", "On the bar", True)], exits=[("EAST", "Quiet Yard")])
    narration = (
        "**Thorgrim** points towards the **Quiet Yard** with a **Tankard** in his hand. "
        "He gestures to a **Sealed Letter** by the fireplace and says **don't open it yet**."
    )
    first = adventure(path, turn(room=opening), turn(narration=narration))
    first.process_input("Start in a tavern.")
    assert first.process_input("I return the greeting.") == narration
    assert first.cmd_processor.untracked_mentions(narration) == [
        "Thorgrim", "Sealed Letter", "don't open it yet",
    ]
    assert "Unverified bold mentions" in capsys.readouterr().out
    assert not first.cartographer.get_room("tavern").characters
    assert not first.inventory.has("Sealed Letter")

    corrected = json.loads(turn(
        narration="Thorgrim nods at the letter.",
        room=room("Tavern", items=[("Sealed Letter", "Beside the fireplace", True)]),
    ))
    corrected["characters"] = [
        {"character_id": None, "name": "Thorgrim", "description": "Seated by the fire."},
    ]
    resumed = adventure(path, json.dumps(corrected))
    resumed.process_input("Look by the fireplace.")
    prompt = resumed.llm.generate.call_args.args[0]
    assert "Earlier bold phrases without a matching record" in prompt
    assert '"Thorgrim", "Sealed Letter"' in prompt
    assert resumed.cmd_processor.untracked_mentions(narration) == ["don't open it yet"]
    assert {item.name for item in resumed.cmd_processor.snapshot().visible_items} == {"Tankard", "Sealed Letter"}
    assert not resumed.inventory.has("Sealed Letter")


def test_carving_inspection_keeps_narration_and_tracks_new_discoveries(tmp_path):
    path = tmp_path / "cave.db"
    opening = room("Cave Entrance", exits=[("NORTH", "Deep Cave")])
    opening["description"] = "A damp, cool cave entrance with intricate carvings."
    opening["points_of_interest"] = ["Intricate Carvings"]
    discovery = {
        **opening, "points_of_interest": ["Intricate Carvings", "An etched map"],
    }
    detail = "Up close, the cuts form a map. Three carved circles mark a route into the cave."
    engine = adventure(
        path, turn(room=opening),
        turn(narration=opening["description"], room=opening),
        turn(narration=detail, room=discovery),
    )
    assert "Cave Entrance" in engine.process_input("Let's go on an adventure")
    assert engine.process_input("I look at the intricate carvings") == detail
    assert "closer look reveals" in engine.llm.generate.call_args.args[0]

    resumed = adventure(path)
    cave = resumed.cartographer.get_room("cave_entrance")
    assert cave.description == opening["description"]
    assert cave.exits == {"NORTH": "deep_cave"}
    assert "An etched map" in cave.points_of_interest
    assert resumed.transcript[-1][1] == detail
