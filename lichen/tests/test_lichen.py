from unittest.mock import Mock

import pytest

from lichen.engine import LichenEngine
from lichen.inventory import GordonKnot, Item
from lichen.cartographer import Cartographer
from lichen.commands import CommandProcessor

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
    
def test_commands():
    inv = GordonKnot()
    inv.acquire(Item("Lantern", "A bright light"))
    c = Cartographer()
    c.parse_room("**[Start]**\nA place.\n**Exits:**\n- North to [End]")
    
    processor = CommandProcessor(inv, c)
    assert "Lantern" in processor.execute("/inventory")
    assert "A place." in processor.execute("/look")
    assert "Moving NORTH..." in processor.execute("/go north")
    assert c.current_room == "end"


def test_turn_retries_with_current_vitals_and_keeps_world_context(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    engine = LichenEngine()
    engine.lexicon.vectorize = Mock(return_value={"narrative_drag": 0.9})
    engine.physics.energy.cortisol = 0.65
    engine.cartographer.parse_room("**[Start]**\nA quiet clearing.")
    engine.context_history.append("Narrator: You entered the clearing.")
    rejected = "**[Wrong Room]**\nIn conclusion, this room should never be mapped."
    accepted = "**[Dark Cave]**\nYou hear bats."
    engine.llm = Mock()
    engine.llm.generate.side_effect = [rejected, accepted]

    assert engine.process_input("Enter the cave.") == accepted

    first, retry = engine.llm.generate.call_args_list
    for call in (first, retry):
        prompt = call.args[0]
        assert "[PHYSICS] Drag: 0.90" in prompt
        assert "[CURRENT ROOM]: Start" in prompt
        assert "[MUD STATE]" in prompt
        assert "Narrator: You entered the clearing." in prompt
        assert call.kwargs == {"temperature": 0.7}
    assert "Cortisol: 0.65" in first.args[0]
    assert "Cortisol: 0.75" in retry.args[0]
    assert "The user is in danger." not in first.args[0]
    assert "The user is in danger." in retry.args[0]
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
    assert engine.context_history == []
