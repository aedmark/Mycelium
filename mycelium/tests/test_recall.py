import pytest

from mycelium.api import create_app
from mycelium.core_engine import MAX_EXCHANGES, RECALL_REWRITE_ENV, MyceliumEngine
from mycelium.recall import (
    RECALL_FIELD_LIMIT,
    RECALL_LIMIT,
    parse_rewrite,
    recalled_turns,
    rewrite_prompt,
)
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


class RewritingOllama(StubOllama):
    """Answers the rewrite prompt separately so a test can see which words reached the search."""

    def __init__(self, rewrite, *replies):
        super().__init__(*replies)
        self.rewrite = rewrite
        self.rewrite_prompts = []

    def generate(self, prompt, temperature=0.7, **_):
        if "Rewritten question:" in prompt:
            self.rewrite_prompts.append(prompt)
            return self.rewrite
        return super().generate(prompt)


def test_the_rewrite_gate_reaches_a_turn_the_words_alone_miss(tmp_path):
    model = RewritingOllama("The sill faces east, so it gets morning sun.")
    app = create_app(MyceliumEngine(model, recall_rewrite=True), database=tmp_path / "chat.db")
    session_id = converse(app, FILLER)

    status, _ = post_chat(
        app, message="Which way does the morning sun come in?", session_id=session_id
    )
    assert status == 200
    # The sun question shares no word with the sill turn, so only the rewrite can carry it.
    assert "- The sill faces east." in model.rewrite_prompts[0]
    assert "turn 1 | user: The sill faces east." in model.prompts[-1]


def test_a_refusal_keeps_the_gate_closed(tmp_path):
    model = RewritingOllama("NONE")
    app = create_app(MyceliumEngine(model, recall_rewrite=True), database=tmp_path / "chat.db")
    session_id = converse(app, FILLER)

    status, _ = post_chat(app, message="Where is the lantern?", session_id=session_id)
    assert status == 200
    assert len(model.rewrite_prompts) == 1
    assert "Earlier turns recalled" not in model.prompts[-1]


def test_a_broken_rewrite_does_not_fail_the_turn(tmp_path):
    class FailingRewrite(StubOllama):
        def generate(self, prompt, temperature=0.7, **_):
            if "Rewritten question:" in prompt:
                raise ValueError("rewrite failed")
            return super().generate(prompt)

    model = FailingRewrite()
    app = create_app(MyceliumEngine(model, recall_rewrite=True), database=tmp_path / "chat.db")
    session_id = converse(app, FILLER)

    status, result = post_chat(
        app, message="Which way does the morning sun come in?", session_id=session_id
    )
    assert (status, result["response"]) == (200, "A direct reply.")
    # The gate only widens evidence, so its failure costs the missed turns and nothing else.
    assert "Earlier turns recalled" not in model.prompts[-1]


def test_the_gate_stays_off_unless_the_environment_asks_for_it(tmp_path, monkeypatch):
    monkeypatch.delenv(RECALL_REWRITE_ENV, raising=False)
    model = RewritingOllama("The sill faces east.")
    app = create_app(MyceliumEngine(model), database=tmp_path / "chat.db")
    session_id = converse(app, FILLER)
    post_chat(app, message="Which way does the morning sun come in?", session_id=session_id)

    assert model.rewrite_prompts == []
    assert "Earlier turns recalled" not in model.prompts[-1]
    assert len(model.prompts) == len(FILLER) + 1

    monkeypatch.setenv(RECALL_REWRITE_ENV, "1")
    enabled = RewritingOllama("The sill faces east.")
    other = create_app(MyceliumEngine(enabled), database=tmp_path / "other.db")
    enabled_session = converse(other, FILLER)
    post_chat(other, message="Which way does the morning sun come in?", session_id=enabled_session)
    assert enabled.rewrite_prompts


def test_a_rewrite_only_widens_the_search_and_cannot_summon_a_turn():
    exchanges = [("The sill faces east.", "Noted."), ("The kettle is loud.", "Noted.")]
    seen = []

    def rewrite(question, older):
        seen.append([user for user, _ in older])
        return "sill east"

    turns = recalled_turns(exchanges, "Which way does that window look?", window=0, rewrite=rewrite)
    assert [turn.turn for turn in turns] == [1]
    assert seen == [["The sill faces east.", "The kettle is loud."]]
    assert recalled_turns(exchanges, "Where is the lantern?", window=0, rewrite=lambda q, o: "xylophone") == []


def test_a_word_read_that_already_matches_skips_the_rewrite():
    exchanges = [("The sill faces east.", "Noted.")]
    calls = []

    def rewrite(question, older):
        calls.append(question)
        return "sill east"

    turns = recalled_turns(exchanges, "Which direction does it face?", window=0, rewrite=rewrite)
    assert [turn.turn for turn in turns] == [1]
    # Restating a hit would spend a model call for the turns already in hand.
    assert calls == []


def test_a_declined_or_broken_rewrite_leaves_the_word_read_unchanged():
    exchanges = [("The sill faces east.", "Noted.")]
    question = "Which way does that window look?"

    assert recalled_turns(exchanges, question, window=0, rewrite=lambda q, o: "NONE") == []

    def broken(question, older):
        raise OSError("model went away")

    assert recalled_turns(exchanges, question, window=0, rewrite=broken) == []


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (None, None),
        ("", None),
        ("  NONE  ", None),
        ("none", None),
        ("The transcript does not contain any information about a lantern.", None),
        ("It is impossible to rewrite the question from the transcript.", None),
        ('"The sill faces east."', "The sill faces east."),
    ],
)
def test_only_a_rewrite_the_model_stood_behind_is_kept(reply, expected):
    assert parse_rewrite(reply) == expected


def test_the_rewrite_prompt_is_bounded_and_spreads_over_the_whole_history():
    # The measured sixty-exchange chat leaves fifty-four older turns; a bound that took the newest forty
    # would never show the fact at turn 2.
    older = [(f"turn {index} " + "detail " * 200, "Noted.") for index in range(1, 55)]

    prompt = rewrite_prompt("Where is the lantern?", older)

    assert prompt.count("\n- ") == 40
    assert "- turn 1 " in prompt
    assert "- turn 2 " in prompt
    assert "- turn 54 " in prompt
    assert "reply with exactly NONE" in prompt
    assert prompt.rstrip().endswith("Rewritten question:")


def test_recall_excerpts_long_fields_and_ignores_filler_words():
    exchanges = [("lantern " + "detail " * 100, "Noted."), ("The hall is quiet.", "Noted.")]

    turn, = recalled_turns(exchanges, "lantern", window=0)
    assert len(turn.user) <= RECALL_FIELD_LIMIT + 2
    assert turn.user.endswith(" …")
    assert recalled_turns(exchanges, "what is it about", window=0) == []


def test_vector_index_fallback_recalls_paraphrase_and_filters_flat_distractors(tmp_path, monkeypatch):
    from mycelium.vector_index import OllamaEmbedder

    monkeypatch.delenv("MYCELIUM_EMBED_OFFLINE", raising=False)

    class ParaphraseEmbedder(OllamaEmbedder):
        def __init__(self):
            super().__init__()
            self.calls = 0

        def embed_batch(self, texts):
            self.calls += 1
            vecs = []
            for text in texts:
                low = text.lower()
                if "morning sun" in low or "sill faces east" in low:
                    vecs.append([1.0, 0.0, 0.0])
                elif "absent" in low:
                    # Flat, middling similarity to every unrelated turn should be rejected by margin gate.
                    vecs.append([0.55, 0.55, 0.55])
                else:
                    vecs.append([0.0, 1.0, 0.0])
            return vecs

    embedder = ParaphraseEmbedder()
    model = StubOllama()
    app = create_app(MyceliumEngine(model, embedder=embedder), database=tmp_path / "chat.db")
    session_id = converse(app, FILLER)

    # Paraphrase with zero word overlap recalls turn 1 via VectorIndex.
    status, _ = post_chat(app, message="Which way does the morning sun come in?", session_id=session_id)
    assert status == 200
    assert "turn 1 | user: The sill faces east." in model.prompts[-1]
    assert embedder.calls == 1

    # Absent topic with flat scores across distractors stays quiet.
    status, _ = post_chat(app, message="What about the absent topic?", session_id=session_id)
    assert status == 200
    assert "Earlier turns recalled" not in model.prompts[-1]

    # Direct lexical hit skips the embedder completely.
    calls_before = embedder.calls
    status, _ = post_chat(app, message="Which way does the sill face?", session_id=session_id)
    assert status == 200
    assert "turn 1 | user: The sill faces east." in model.prompts[-1]
    assert embedder.calls == calls_before
