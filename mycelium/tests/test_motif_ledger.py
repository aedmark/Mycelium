import json
import random
from unittest.mock import Mock

import pytest

from mycelium import motif_ledger as ml

TWO = [("Describe a hill.", "A cobalt kite over gorse."), ("Describe a pond.", "Cobalt reeds, gorse and a heron.")]


def test_an_image_wears_out_on_its_second_reply():
    assert "cobalt" not in ml.worn_images("Describe a shop.", TWO[:1])
    worn = ml.worn_images("Describe a shop.", TWO)
    assert "cobalt" in worn and "gorse" in worn and "heron" not in worn


def test_habits_apply_from_the_first_ask():
    assert "rhythmic" in ml.worn_images("Describe a shop.", [])


def test_a_word_the_person_used_is_never_worn():
    assert "ghosts" in ml.worn_images("Describe a shop.", [])
    assert "ghosts" not in ml.worn_images("Write about a ghost.", [])
    assert "salt" not in ml.worn_images("Describe a salt mine.", [], ["salt", "timber"])


def _made_up(name, count):
    return [f"{name}{chr(97 + i // 26)}{chr(97 + i % 26)}" for i in range(count)]


def test_foreseen_images_come_first_and_the_list_is_capped():
    worn = ml.worn_images("Describe a shop.", TWO, ["brass"] + _made_up("word", ml.MAX_WORN))
    assert worn[0] == "brass" and len(worn) == ml.MAX_WORN


def test_plurals_wear_out_together():
    history = [("a", "One kestrel."), ("b", "Two kestrels.")]
    assert sum("kestrel" in w for w in ml.worn_images("Describe a shop.", history)) == 1


def test_ordinary_and_narration_words_are_not_images():
    assert ml.image_words("Something about people that moved behind the wall, time and work") == set()


@pytest.mark.parametrize("message", [
    "Continue.", "Now rewrite it in second person", "make it darker", "Next chapter please", "I like that opening, more",
    "What happens to the heron?", "Describe the pond at night.",  # one from a reply, one from an ask
])
def test_it_stands_down_when_the_message_builds_on_earlier_work(message):
    assert ml.builds_on_earlier(message, TWO)
    assert ml.worn_images(message, TWO, ["brass"]) == []


@pytest.mark.parametrize("message", ["Describe a night market.", "Write a short paragraph about a boxer.",
                                     "Describe another hill.", "Give me a story with a heron in it.",
                                     "Describe the last day of summer."])
def test_a_fresh_ask_does_not_stand_it_down(message):
    assert not ml.builds_on_earlier(message, TWO)


def test_a_name_the_reply_introduced_points_back():
    history = [("Write about a sailor.", "Marisol tied the line.")]
    assert ml.builds_on_earlier("What does Marisol do at dawn?", history)
    assert not ml.builds_on_earlier("What does Tobias do at dawn?", history)


def test_continue_with_no_history_is_a_fresh_ask():
    assert not ml.builds_on_earlier("Continue this: the door opened", [])


@pytest.mark.parametrize(("text", "expected"), [
    ("Brass, Gears, tweezers.", ["brass", "gears", "tweezers"]),
    ("1. brass\n2. gears\n2. gears", ["brass", "gears"]),
    ("Here are the ten words you asked me for, brass", ["brass"]),
    ("", []),
    (None, []),
])
def test_a_forecast_keeps_words_and_drops_chatter(text, expected):
    llm = Mock()
    llm.generate.return_value = text
    assert ml.forecast(llm, "Describe a clock.", "divine") == expected


def test_a_forecast_survives_an_outage():
    llm = Mock()
    llm.generate.side_effect = OSError("down")
    assert ml.forecast(llm, "Describe a clock.", "divine") == []


def test_no_worn_images_means_no_note():
    assert ml.guidance([]) == ""
    assert "brass" in ml.guidance(["brass"])


def test_each_way_of_asking_is_its_own_prompt_about_the_same_request():
    llm = Mock()
    llm.generate.return_value = "brass"
    for way in ml.FORECASTS:
        ml.forecast(llm, "Describe a clock.", way)
    prompts = [call.args[0] for call in llm.generate.call_args_list]
    assert len(set(prompts)) == 4 and set(ml.FORECASTS) == {"foresee", "survey", "foreshadow", "divine"}
    assert all("Describe a clock." in p and p.endswith("separated by commas.") for p in prompts)


def test_a_pair_never_follows_itself_and_every_pair_gets_its_turn():
    rng, last, seen = random.Random(0), None, []
    for _ in range(200):
        pair = ml.next_pair(rng, last)
        assert pair != last and pair[0] != pair[1]
        last = pair
        seen.append(pair)
    assert set(seen) == set(ml.PAIRS) and len(ml.PAIRS) == 6


def test_merging_takes_the_forecasts_in_turn_and_drops_repeats():
    assert ml.merge(["brass", "gears", "oak"], ["gears", "dust"]) == ["brass", "gears", "dust", "oak"]
    assert ml.merge([], ["dust"]) == ["dust"]


def test_a_thing_you_could_picture_is_never_plain():
    # The plain list came from chat replies, and once hid the commonest image of all: time is a river.
    for word in ("river", "rivers", "water", "salt", "rust", "tree", "anchor", *ml.HABITS):
        assert ml.image_words(f"It was {word}."), word


def test_a_river_that_keeps_coming_back_wears_out():
    history = [("Describe grief.", "Grief is a river."), ("Describe luck.", "Luck is a river.")]
    assert ml.worn_images("Give me a metaphor for time.", history)[0] == "river"


def test_two_full_forecasts_leave_room_for_every_habit():
    foreseen = [f"thing{chr(97 + i)}" for i in range(2 * ml.FORESEEN)]
    assert ml.worn_images("Describe a hill.", [], foreseen) == [*foreseen, *ml.HABITS]


def _taught(*replies, model="gemma", message="Describe a hill."):
    wells = ml.GravityWells()
    for reply in replies:
        wells.learn(model, message, reply)
    return wells


def test_a_well_starts_empty_forms_across_chats_and_belongs_to_one_model():
    assert ml.GravityWells().wells("gemma") == []
    assert _taught("A glacier.", "A glacier.").wells("gemma") == []
    wells = _taught("A glacier.", "A cathedral.", "A glacier.", "A glacier.")
    assert wells.wells("gemma") == ["glacier"] and wells.wells("qwen") == []


def test_a_well_stays_barred_while_avoided_and_then_heals():
    wells = _taught(*["A glacier."] * 3)
    barred = 0
    for _ in range(60):
        wells.learn("gemma", "Describe a hill.", "It was so.")  # no image at all, so no new well forms
        barred += bool(wells.wells("gemma"))
    assert 15 < barred < 59
    wells.learn("gemma", "Describe a hill.", "A glacier.")
    assert wells.wells("gemma") == []  # one visit after healing is welcome


def test_a_word_the_person_types_is_theirs_for_every_model():
    wells = _taught(*["A lighthouse."] * 4)
    for _ in range(4):
        wells.learn("qwen", "Describe a hill.", "A lighthouse.")
    assert wells.wells("gemma") == wells.wells("qwen") == ["lighthouse"]
    wells.learn("gemma", "My novel is set in two lighthouses.", "A lighthouse.")
    for _ in range(10):
        wells.learn("gemma", "Write chapter three.", "A lighthouse.")
    assert wells.wells("gemma") == wells.wells("qwen") == []


def test_a_continuing_piece_and_plain_scenery_dig_no_wells():
    wells = ml.GravityWells()
    for _ in range(5):
        wells.learn("gemma", "Continue.", "A glacier.", continues=True)
        wells.learn("gemma", "Describe a hill.", "Dark water, slow air, rhythmic light. It doesn't.")
    assert wells.wells("gemma") == []


def test_the_memory_survives_a_save_keeps_no_sentences_and_shrugs_off_damage():
    wells = _taught(*["A cobalt glacier swallowed him."] * 3, message="Please describe my cousin Bartholomew.")
    saved = json.loads(json.dumps(wells.to_dict()))
    assert ml.GravityWells(saved).wells("gemma") == wells.wells("gemma") != []
    assert "cobalt glacier" not in json.dumps(saved) and "describe my" not in json.dumps(saved)
    for broken in (None, "x", {"version": 1}, {"version": 1, "pull": [], "worn": {}, "yours": {}}, {"version": 9}):
        assert ml.GravityWells(broken).wells("gemma") == []


def test_wells_join_the_list_after_the_forecast_and_yield_to_the_ask():
    assert ml.worn_images("Describe a hill.", [], ["gorse"], ["glacier"])[:3] == ["gorse", "glacier", ml.HABITS[0]]
    assert "glacier" not in ml.worn_images("Describe a glacier.", [], [], ["glacier"])


def test_the_list_has_room_for_everything():
    foreseen, wells = _made_up("thing", 2 * ml.FORESEEN), _made_up("well", ml.MAX_WELLS)
    assert ml.worn_images("Describe a hill.", [], foreseen, wells) == [*foreseen, *wells, *ml.HABITS]
