import pytest

from mycelium.api import create_app
from mycelium.core_engine import MAX_EXCHANGES, MyceliumEngine
from mycelium.recall import RECALL_FIELD_LIMIT, RECALL_LIMIT, recalled_turns
from mycelium.tests.test_chat_api import StubOllama, post_chat, sample_snapshot


FILLER = [
    "The sill faces east.",
    "I water on Sundays.",
    "The bathroom has no window.",
    "I moved a chair next to the sill.",
    "My niece visits on Fridays.",
    "The kitchen gets cold at night.",
    "The pothos is in a terracotta pot.",
]


def converse(app, messages, session_id=None):
    for message in messages:
        status, result = post_chat(app, message=message, session_id=session_id)
        assert status == 200
        session_id = result["session_id"]
    return session_id


def test_an_old_fact_outside_the_window_is_recalled_with_its_turn(tmp_path):
    model = StubOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    session_id = converse(app, ["My fern is named Juniper.", *FILLER])

    status, _ = post_chat(app, message="What is my fern called?", session_id=session_id)
    assert status == 200

    prompt = model.prompts[-1]
    # The saved turn is older than the window, so only recall can carry it.
    assert len(FILLER) + 1 > MAX_EXCHANGES
    assert '"user": "My fern is named Juniper."' not in prompt
    assert "Earlier turns recalled from this chat's saved transcript" in prompt
    assert "- turn 1 | user: My fern is named Juniper. | you: A direct reply." in prompt
    # Recall reads the transcript it already has: no extra model call and no second copy.
    assert len(model.prompts) == len(FILLER) + 2


def test_a_later_correction_is_recalled_beside_the_old_fact(tmp_path):
    model = StubOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    session_id = converse(app, ["My fern is named Juniper.", "Call the fern Basil from now on.", *FILLER])

    post_chat(app, message="What is my fern called?", session_id=session_id)
    prompt = model.prompts[-1]

    assert "turn 1 | user: My fern is named Juniper." in prompt
    assert "turn 2 | user: Call the fern Basil from now on." in prompt
    assert "A later turn outweighs an earlier one when they disagree." in prompt
    assert prompt.index("turn 1 |") < prompt.index("turn 2 |")


def test_an_unanswered_question_is_recalled_with_what_was_actually_said(tmp_path):
    model = StubOllama("I will walk you through it before you travel.")
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    session_id = converse(app, ["Can you tell me the fern's soil mix later?", *FILLER])

    post_chat(app, message="Did you ever tell me the fern's soil mix?", session_id=session_id)
    prompt = model.prompts[-1]

    # The evidence carries the question and the deferral verbatim, so no answer is invented.
    assert "user: Can you tell me the fern's soil mix later?" in prompt
    assert "you: I will walk you through it before you travel." in prompt
    evidence = prompt.split("Earlier turns recalled")[1].split("USER:")[0]
    assert not {"sphagnum", "perlite", "coir"} & set(evidence.split())


def test_recall_never_crosses_into_another_chat(tmp_path):
    model = StubOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    converse(app, ["My fern is named Juniper.", *FILLER])
    converse(app, [*FILLER, "What is my fern called?"])

    prompt = model.prompts[-1]
    assert prompt.endswith("USER: What is my fern called?\n")
    assert "Juniper" not in prompt
    assert "Earlier turns recalled" not in prompt


def test_recall_does_not_treat_an_attached_snapshot_as_chat_history(tmp_path):
    model = StubOllama()
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    session_id = converse(app, FILLER)
    snapshot = sample_snapshot()
    assert post_chat(app, "/api/chat/snapshot", session_id=session_id, snapshot=snapshot)[0] == 200

    post_chat(app, message="What room does the saved snapshot show?", session_id=session_id)
    prompt = model.prompts[-1]

    assert "Saved Lichen snapshot (fictional game state at capture time)" in prompt
    assert '"name":"Hall"' in prompt
    assert "Earlier turns recalled" not in prompt


def test_recall_survives_restart_and_is_withdrawn_by_deletion(tmp_path):
    database = tmp_path / "chat.db"
    app = create_app(MyceliumEngine(StubOllama()), database=database)
    session_id = converse(app, ["My fern is named Juniper.", *FILLER])

    model = StubOllama()
    restarted = create_app(MyceliumEngine(model), database=database)
    status, _ = post_chat(
        restarted, message="What is my fern called?", session_id=session_id, expected_exchanges=len(FILLER) + 1
    )
    assert status == 200
    assert "Juniper" in model.prompts[-1]

    status, deleted = post_chat(restarted, "/api/chat/delete", session_id=session_id)
    assert (status, deleted) == (200, {"deleted": True})
    status, error = post_chat(restarted, "/api/chat/resume", session_id=session_id)
    assert (status, error["error"]["code"]) == (404, "session_expired")
    # Deletion withdraws the only copy, so no later chat can recall it.
    assert b"Juniper" not in database.read_bytes()


def test_recall_is_bounded_and_prefers_the_newest_strong_matches():
    exchanges = [(f"The lantern number {index} hangs in the hall.", "Noted.") for index in range(1, 7)]

    turns = recalled_turns(exchanges, "Where is the lantern?", window=2)

    assert [turn.turn for turn in turns] == [2, 3, 4]
    assert len(turns) == RECALL_LIMIT


@pytest.mark.parametrize(
    ("exchange", "question"),
    [
        ("I repotted the pothos last week.", "When did I repot the pothos?"),
        ("My niece renamed the fern to Basil.", "Which plant did I rename?"),
        ("I water on Sundays.", "Am I watering on Sundays?"),
        ("The sill faces east.", "Which direction does it face?"),
    ],
)
def test_inflected_word_forms_count_as_the_same_evidence(exchange, question):
    turns = recalled_turns([(exchange, "Understood.")], question, window=0)
    assert [turn.turn for turn in turns] == [1]


def test_a_three_letter_word_does_not_match_a_longer_word():
    # "pot" must not reach "pothos" through the stem rule, or every short word would pull noise in.
    turns = recalled_turns([("I repotted the pothos.", "Understood.")], "What about the pot?", window=0)
    assert turns == []


def test_recall_excerpts_long_fields_and_ignores_filler_words():
    exchanges = [("lantern " + "detail " * 100, "Noted."), ("The hall is quiet.", "Noted.")]

    turn, = recalled_turns(exchanges, "lantern", window=0)
    assert len(turn.user) <= RECALL_FIELD_LIMIT + 2
    assert turn.user.endswith(" …")
    assert recalled_turns(exchanges, "what is it about", window=0) == []
