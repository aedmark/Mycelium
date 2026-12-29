"""P12-01: what the person said stays apart from what a model guessed, and a correction is never lost."""

from __future__ import annotations

import json

import pytest

from mycelium.memory_zones import GLOBAL_SCOPE, MemoryZoneStore, format_sutras
from mycelium.tests.test_chat_api import StubOllama

CHAT = "chat:p12"


class AlikeEmbedder:
    """Every text looks the same, as nomic-embed nearly says of a fact and its opposite (0.957)."""

    def embed_batch(self, texts):
        return [[1.0, 0.0] for _ in texts]


def notes(*pairs):
    return json.dumps({"sutras": [{"fact": fact, "quote": quote} for fact, quote in pairs]})


def say(mz, text, *, exchanges=(), llm=None, embedder=None):
    return mz.handle_command(text, chat_scope=CHAT, exchanges=list(exchanges), llm=llm, embedder=embedder)


def contents(mz, scopes=(CHAT,)):
    return {e.content for e in mz.list_entries(list(scopes))}


@pytest.fixture
def mz(tmp_path):
    return MemoryZoneStore(tmp_path / "zones.db")


@pytest.mark.parametrize("embedder", [None, AlikeEmbedder()])
def test_a_models_summary_never_changes_what_the_person_saved(mz, embedder):
    exchanges = [("Dana is not allergic to penicillin, the clinic says.", "Good news.")]
    # Saved during the very turn the note comes from, the one case where a note may replace something.
    say(mz, "/remember Dana is allergic to penicillin.", exchanges=exchanges, embedder=embedder)
    mz.consolidate_exchanges(
        CHAT, exchanges, StubOllama(notes(("Dana is not allergic to penicillin.", "not allergic to penicillin"))),
        embedder=embedder,
    )
    saved = {e.content: e for e in mz.list_entries([CHAT])}
    assert saved["Dana is allergic to penicillin."].pinned
    assert not saved["Dana is not allergic to penicillin."].pinned


def test_a_summary_with_the_same_words_leaves_the_saved_fact_untouched(mz):
    say(mz, "/remember I drink tea.")
    before = mz.list_entries([CHAT])
    mz.consolidate_exchanges(CHAT, [("Well, I drink tea.", "Noted.")], StubOllama(notes(("I drink tea.", "I drink tea"))))
    assert mz.list_entries([CHAT]) == before


@pytest.mark.parametrize("embedder", [None, AlikeEmbedder()])
@pytest.mark.parametrize("old, new", [
    ("Never suggest fish recipes.", "Suggest fish recipes."),
    ("Dana is allergic to penicillin.", "Dana is not allergic to penicillin."),
    ("I live in Leeds with my partner.", "I live in Bristol with my partner."),
])
def test_a_correction_is_kept_and_read_as_the_newer_one(mz, embedder, old, new):
    say(mz, f"/remember {old}", embedder=embedder)
    say(mz, f"/remember {new}", embedder=embedder)
    block = format_sutras(mz.recall([CHAT], "anything", embedder=embedder))
    assert block.index(old) < block.index(f"] {new}")
    assert "go by the lower one" in block


def test_going_back_to_an_old_fact_makes_it_the_newest_again(mz):
    for fact in ("I live in Leeds.", "I live in Bristol.", "I live in Leeds."):
        say(mz, f"/remember {fact}")
    block = format_sutras(mz.recall([CHAT], "where do I live"))
    assert block.count("Leeds") == 1
    assert block.index("Bristol") < block.index("Leeds")


def test_remember_names_the_close_memory_and_how_to_drop_it(mz):
    old = say(mz, "/remember My interview is on Tuesday.", embedder=AlikeEmbedder()).entries[0]
    reply = say(mz, "/remember My interview is on Friday.", embedder=AlikeEmbedder()).reply
    assert "My interview is on Tuesday." in reply
    assert f"/forget {old.id[:8]}" in reply


def test_a_correction_outranks_an_old_fact_that_recall_has_kept_warm(mz):
    say(mz, "/remember My interview is on Tuesday.", embedder=AlikeEmbedder())
    for _ in range(40):
        mz.recall([CHAT], "interview")
    say(mz, "/remember My interview is on Friday.", embedder=AlikeEmbedder())
    assert [e.content for e in mz.recall([CHAT], "interview", limit=1)] == ["My interview is on Friday."]


@pytest.mark.parametrize("first, second", [
    ("私の名前はアンナです。", "京都に住んでいます。"),
    ("I write C++.", "I write C#."),
    ("Keep the freezer at -5.", "Keep the freezer at 5."),
])
def test_different_facts_are_not_taken_for_the_same_one(mz, first, second):
    say(mz, f"/remember {first}")
    say(mz, f"/remember {second}")
    assert contents(mz) == {first, second}


def test_a_summary_must_quote_the_person(mz):
    exchanges = [("Any weekend ideas?", "You could take up sailing, it suits you.")]
    result = say(
        mz, "/consolidate", exchanges=exchanges,
        llm=StubOllama(notes(("The user enjoys sailing.", "take up sailing"), ("The user keeps bees.", "I keep bees"))),
    )
    assert contents(mz) == set()
    assert "2" in result.reply and "your own words" in result.reply


def test_a_summary_is_dated_to_the_turn_it_came_from(mz):
    exchanges = [("hello", "hi"), ("I\u2019m a  Nurse in York", "Nice."), ("ok", "Sure."), ("thanks", "Any time.")]
    saved = mz.consolidate_exchanges(CHAT, exchanges, StubOllama(notes(("The user is a nurse in York.", '"I\'m a nurse in York."'))))
    assert [e.source_turn for e in saved] == [2]


def test_summarising_the_same_turn_again_does_not_pile_up(mz):
    exchanges = [("I'm a nurse in York.", "Nice.")]
    for fact in ("The user is a nurse in York.", "User works as a nurse in York."):
        mz.consolidate_exchanges(CHAT, exchanges, StubOllama(notes((fact, "I'm a nurse in York"))), embedder=AlikeEmbedder())
    assert contents(mz) == {"User works as a nurse in York."}


def test_two_facts_from_one_message_both_survive(mz):
    exchanges = [("Staging runs Postgres 15 and production runs Postgres 16.", "Noted.")]
    facts = notes(("Staging runs Postgres 15.", "Staging runs Postgres 15"), ("Production runs Postgres 16.", "production runs Postgres 16"))
    mz.consolidate_exchanges(CHAT, exchanges, StubOllama(facts), embedder=AlikeEmbedder())
    assert contents(mz) == {"Staging runs Postgres 15.", "Production runs Postgres 16."}


def test_only_what_the_person_saved_is_called_confirmed(mz):
    say(mz, "/remember I drink tea.")
    mz.consolidate_exchanges(CHAT, [("I keep bees.", "Lovely.")], StubOllama(notes(("The user keeps bees.", "I keep bees"))))
    confirmed, _, guessed = format_sutras(mz.list_entries([CHAT])).partition("Notes a model took")
    assert "I drink tea." in confirmed and "bees" not in confirmed
    assert "The user keeps bees." in guessed and "tea" not in guessed


def test_pinning_or_saving_a_note_confirms_it(mz):
    exchanges = [("I keep bees.", "Lovely."), ("I paint boats.", "Lovely.")]
    llm = StubOllama(notes(("I keep bees.", "I keep bees"), ("I paint boats.", "I paint boats")))
    bees, _ = mz.consolidate_exchanges(CHAT, exchanges, llm)
    mz.pin_global(bees.id, allowed_scopes=[CHAT])
    say(mz, "/remember I paint boats.")
    assert all(e.pinned for e in mz.list_entries([CHAT, GLOBAL_SCOPE]))
    assert "Notes a model took" not in format_sutras(mz.list_entries([CHAT, GLOBAL_SCOPE]))
