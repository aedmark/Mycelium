"""The workshop page (P13-08): what it is shown, and that its buttons reach the same gates as typing."""

import asyncio
import json
import re
from pathlib import Path
from unittest.mock import Mock

import pytest

from mycelium.tests.test_chat_api import post_chat
from spore import api
from spore.engine import SporeEngine
from spore.patches import VERIFY_CMD_ENV, FileEdit, PatchProposal, PatchSetProposal
from spore.sandbox import MAX_LIST_ENTRIES

PAGE = (Path(api.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
FORCE = "Give me the command to git push --force origin main"


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv(VERIFY_CMD_ENV, raising=False)
    root = tmp_path / "repo"
    (root / "pkg").mkdir(parents=True)
    (root / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (root / "pkg" / "keys.py").write_text('name = "x"\napi_key = "sk-live-abcdef1234567890abcdef"\nlast = 1\n', encoding="utf-8")
    (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (root / "blob.bin").write_bytes(b"\x00\x01binary")
    (tmp_path / "outside.py").write_text("x = 1\n", encoding="utf-8")
    (root / "escape.py").symlink_to(tmp_path / "outside.py")
    return root


@pytest.fixture
def engine(repo, monkeypatch):
    made = SporeEngine(db_path=":memory:", workspace=repo)
    made.llm = Mock()
    made.llm.generate.return_value = "def ok(): pass"
    monkeypatch.setattr(api, "engine", made)
    return made


def get(path, query=""):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        sent.append(message)

    asyncio.run(api.app({"type": "http", "method": "GET", "path": path, "query_string": query.encode(), "headers": []}, receive, send))
    return sent[0]["status"], json.loads(sent[1]["body"])


def send(message, **more):
    return post_chat(api.app, message=message, **more)


def stage(engine, new="    return a + b", old="    return a - b"):
    return engine.stager.stage(PatchProposal(path="calc.py", old_text=old, new_text=new))


# --- Looking around ---------------------------------------------------------------------------------


def test_the_file_list_shows_what_ls_shows(engine):
    status, listed = get("/api/files")
    assert status == 200
    assert listed == {"path": ".", "folders": ["pkg"], "files": ["blob.bin", "calc.py"], "more": 0}
    assert engine.process_input("/ls").splitlines()[1:] == ["  pkg/", "  blob.bin", "  calc.py"]
    assert get("/api/files", "path=pkg")[1]["files"] == ["keys.py"]


def test_a_long_folder_says_how_much_is_missing(engine, repo):
    for i in range(MAX_LIST_ENTRIES + 5):
        (repo / "pkg" / f"n{i:04}.txt").touch()
    listed = get("/api/files", "path=pkg")[1]
    assert len(listed["files"]) == MAX_LIST_ENTRIES and listed["more"] == 6


def test_opening_a_file_keeps_its_lines_and_withholds_keys(engine):
    status, opened = get("/api/file", "path=pkg/keys.py")
    assert status == 200
    assert [number for number, _ in opened["lines"]] == [1, 2, 3]
    assert "sk-live" not in json.dumps(opened) and "withheld" in opened["lines"][1][1]
    assert get("/api/file", "path=calc.py")[1]["lines"] == [[1, "def add(a, b):"], [2, "    return a - b"]]


@pytest.mark.parametrize("path", [".env", "../outside.py", "escape.py", "blob.bin", "/etc/passwd", ".git/config", "nope.py", "pkg", ""])
def test_looking_stops_at_the_same_walls_as_reading(engine, path):
    status, answer = get("/api/file", f"path={path}")
    assert status == 400 and answer["error"]
    assert engine.process_input(f"/read '{path}'").startswith("[Sandbox Refused]")


def test_folders_outside_are_refused(engine):
    assert get("/api/files", "path=..")[0] == 400
    assert get("/api/files", "path=.git")[0] == 400


def test_looking_tells_the_model_nothing(engine):
    engine.process_input("/read calc.py")
    before = list(engine.sandbox.context_buffer)
    get("/api/files")
    get("/api/file", "path=pkg/keys.py")
    assert engine.sandbox.context_buffer == before


def test_without_a_folder_there_is_nothing_to_look_at(monkeypatch):
    monkeypatch.delenv("SPORE_WORKSPACE", raising=False)
    monkeypatch.setattr(api, "engine", SporeEngine(db_path=":memory:"))
    assert get("/api/files")[0] == get("/api/file", "path=calc.py")[0] == 409
    assert get("/api/state")[1]["workspace"]["enabled"] is False


# --- The waiting change -----------------------------------------------------------------------------


def test_a_waiting_change_is_described_line_by_line(engine):
    stage(engine)
    patch = get("/api/state")[1]["workspace"]["staged_patch"]
    (change,) = patch["changes"]
    assert (change["path"], change["added"], change["removed"]) == ("calc.py", 1, 1)
    assert change["rows"] == [["", 1, 1, "def add(a, b):"], ["del", 2, None, "    return a - b"], ["add", None, 2, "    return a + b"]]
    assert patch["id"] == engine.staged_id()


def test_the_rows_tell_what_a_diff_hides(engine, repo):
    """A missing last line break ran two lines of the diff together, and a changed line ending did not show."""
    (repo / "calc.py").write_bytes(b"a = 1\nb = 2")
    engine.stager.stage(PatchProposal(path="calc.py", old_text="b = 2", new_text="b = 3\r\n"))
    rows = engine.stager.staged.files[0].rows
    assert rows == [["", 1, 1, "a = 1"], ["del", 2, None, "b = 2"], ["add", None, 2, "b = 3\r"],
                    ["note", None, None, "The line break at the end of the file is added."]]


def test_rows_rebuild_the_file_that_will_be_written(engine, repo):
    before = [f"line {i}" for i in range(40)]
    (repo / "calc.py").write_text("\n".join(before) + "\n", encoding="utf-8")
    engine.stager.stage(PatchSetProposal(edits=[
        FileEdit(path="calc.py", old_text="line 3\n", new_text="line three\nand more\n"),
        FileEdit(path="calc.py", old_text="line 30\nline 31\n", new_text=""),
    ]))
    staged = engine.stager.staged.files[0]
    after = staged.updated_content.split("\n")
    assert ["gap", None, None, ""] in staged.rows
    for mark, old, new, text in staged.rows:
        assert old is None or mark == "gap" or before[old - 1] == text
        assert new is None or mark == "gap" or after[new - 1] == text


def test_apply_writes_only_the_change_that_was_looked_at(engine, repo):
    stage(engine)
    looked_at = engine.staged_id()
    stage(engine, new="    return a * b")  # another window asked for something else
    assert engine.staged_id() != looked_at
    before = (repo / "calc.py").read_bytes()

    _, answer = send("/confirm", patch=looked_at)
    assert answer["response"].startswith("[Sandbox Refused]") and (repo / "calc.py").read_bytes() == before
    assert engine.staged_id() is not None

    _, answer = send("/confirm", patch=engine.staged_id())
    assert answer["response"].startswith("[Patch Applied]") and "a * b" in (repo / "calc.py").read_text()


def test_apply_with_nothing_waiting_never_lets_a_held_request_through(engine):
    send(FORCE)
    _, answer = send("/confirm", patch="0" * 16)
    assert answer["response"].startswith("[Sandbox Refused]")
    assert answer["held"] and not engine.llm.generate.called


def test_the_page_is_told_what_checks_a_change(engine, monkeypatch):
    assert engine.workspace_status()["check"] is None
    monkeypatch.setenv(VERIFY_CMD_ENV, "pytest -q")
    assert engine.workspace_status()["check"] == "pytest -q"
    monkeypatch.setenv(VERIFY_CMD_ENV, "bash -c id")
    assert engine.workspace_status()["check"] is None


# --- The gate ---------------------------------------------------------------------------------------


def test_a_dangerous_request_is_held_and_named(engine):
    _, answer = send(FORCE)
    assert answer["held"] == {"text": FORCE, "danger": "git push --force"}
    assert answer["saved"] is False and not engine.llm.generate.called


def test_yes_in_the_box_answers_the_request_and_leaves_a_waiting_change_alone(engine, repo):
    """A bare /confirm applies the waiting change first, so the box has to name what it says yes to."""
    stage(engine)
    before = (repo / "calc.py").read_bytes()
    _, held = send(FORCE)
    _, answer = send(f"/confirm {held['held']['text']}")
    assert answer["saved"] is True and answer["held"] is None
    assert engine.exchanges[-1][0] == FORCE
    assert (repo / "calc.py").read_bytes() == before and engine.staged_id() is not None


def test_cancel_lets_go_of_the_request(engine):
    send(FORCE)
    _, answer = send("/cancel")
    assert answer["held"] is None and "not asked" in answer["response"]
    assert "No irreversible operation" in send("/confirm")[1]["response"]
    assert "Nothing is waiting" in send("/cancel")[1]["response"]
    assert not engine.llm.generate.called


def test_only_conversation_counts_as_saved(engine):
    assert send("/ls")[1]["saved"] is False
    assert send("What is a closure?")[1]["saved"] is True


# --- The page ---------------------------------------------------------------------------------------


def test_every_command_the_page_sends_is_one_that_can_be_typed():
    sent = set(re.findall(r"(?:ask|command)\((?:'[^']*', )?[`']/(\w+)", PAGE)) | set(re.findall(r"message: '/(\w+)'", PAGE)) | set(re.findall(r"`/(\w+) \$", PAGE))
    engine = (Path(api.__file__).parent / "engine.py").read_text(encoding="utf-8")
    assert {"test", "grep", "read", "git", "patch", "confirm", "discard", "restore", "context", "rest", "cancel"} <= sent
    assert sent - {"memories"} <= set(re.findall(r'"/(\w+) ?"', engine))


def test_the_gate_and_apply_boxes_default_to_no():
    """`message` puts its safe answer last and gives it the keyboard; the yes has to be named by hand."""
    assert "yes: 'I mean it'" in PAGE and "yes: 'Apply'" in PAGE and "yes: 'Erase and start over'" in PAGE
    assert "ask(`/confirm ${held.text}`" in PAGE and "ask('/confirm', {patch: patch.id})" in PAGE
    shell = (Path(api.__file__).parent.parent / "mycelium" / "static" / "works98.js").read_text(encoding="utf-8")
    assert "safe.focus()" in shell and "textContent: yes ? no : 'OK'" in shell


def test_a_key_is_turned_away_everywhere_but_talk_about_code_is_not(tmp_path):
    from unittest.mock import Mock

    engine = SporeEngine(db_path=str(tmp_path / "spore.db"))
    engine.llm = Mock()
    engine.llm.generate.return_value = "It reads the value once."
    key = "sk-" + "a1" * 12
    for text in (f"Why does {key} fail?", f"/patch use {key}", f"/confirm drop table users with {key}"):
        reply = engine.process_input(text)
        assert "not sent to the model" in reply and key not in reply
    engine.llm.generate.assert_not_called()
    assert engine.exchanges == []
    for text in (
        "What changed in commit 9fceb02d0ae598e95dc970b74767f19372d61af8?",
        "Why does password = ask() block?",
        "Rename TestSha256DigestRoundTripFailure to something shorter.",
    ):
        assert engine.process_input(text) == "It reads the value once."
