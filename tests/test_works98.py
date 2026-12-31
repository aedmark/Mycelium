"""The shared Works 98 shell (P13-01) and the Hub desktop (P13-02)."""

import json
import re
from pathlib import Path

import pytest

import hub
from lichen.api import engine as lichen_engine
from muscaria.api import engine as muscaria_engine
from mycelium.core_engine import MAX_MESSAGE_CHARS
from mycelium.motif_ledger import builds_on_earlier
from mycelium.store import HalcyonStore
from spore.api import engine as spore_engine
from test_hub import _asgi_call

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "mycelium" / "static"
PAGES = {app: (ROOT / folder / "static" / "index.html").read_text(encoding="utf-8")
         for app, folder in (("core", "mycelium"), ("lichen", "lichen"), ("muscaria", "muscaria"), ("spore", "spore"))}
SCENES = (ROOT / "lichen" / "static" / "scenes.js").read_text(encoding="utf-8")
HUB_PAGE = (ROOT / "mycelium_hub" / "static" / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize("prefix", ["", "/chat", "/lichen", "/muscaria", "/spore"])
def test_every_app_serves_the_same_shell(prefix):
    app = hub.create_hub_app()
    for name, kind in (("works98.js", "javascript"), ("works98_guest.js", "javascript"), ("works98.css", "text/css")):
        status, body, headers = _asgi_call(app, "GET", f"{prefix}/api/ui/{name}")
        assert status == 200 and body == (STATIC / name).read_bytes()
        assert kind in dict(headers)[b"content-type"].decode()


@pytest.mark.parametrize("name", ["index.html", "nope.js", "..%2fapi.py", "%2e%2e"])
def test_only_listed_files_are_served(name):
    status, _, _ = _asgi_call(hub.create_hub_app(), "GET", f"/api/ui/{name}")
    assert status == 404


def test_the_shell_and_the_hub_never_turn_words_into_markup():
    for source in (HUB_PAGE, *PAGES.values(), SCENES, *((STATIC / name).read_text(encoding="utf-8") for name in ("works98.js", "works98_guest.js"))):
        assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", source)


def test_hub_page_only_asks_for_elements_and_icons_that_exist():
    made = set(re.findall(r"""\bid(?:=|: )["']([\w-]+)["']""", HUB_PAGE))
    asked = set(re.findall(r"\$\('([\w-]+)'\)", HUB_PAGE))
    assert asked and asked - made <= {"model-default"}  # drawn from its key, by modelRow
    shell = (STATIC / "works98.js").read_text(encoding="utf-8")
    drawn = set(re.findall(r"^        (\w+): `$", shell, re.M))
    assert set(re.findall(r'data-icon="(\w+)"', HUB_PAGE)) | {"core", "lichen", "muscaria", "spore"} <= drawn


@pytest.mark.parametrize("app", ["core", "lichen", "muscaria", "spore"])
def test_a_program_only_asks_for_elements_icons_and_actions_that_exist(app):
    page = PAGES[app]
    made = set(re.findall(r"""\bid(?:=|: )["']([\w-]+)["']""", page))
    assert set(re.findall(r"\$\('([\w-]+)'\)", page)) <= made
    drawn = set(re.findall(r"^        (\w+): `$", (STATIC / "works98.js").read_text(encoding="utf-8"), re.M))
    assert set(re.findall(r'data-icon="(\w+)"', page)) | set(re.findall(r"icon: '(\w+)'", page)) <= drawn
    table = page.split("const ACTS = {", 1)[1].split("\n};", 1)[0]
    acts = set(re.findall(r"^    (?:async )?(\w+)(?:\(\) \{|:)", table, re.M))
    # A menu entry that does nothing would be one of the mockup's promises, not a tool.
    assert set(re.findall(r'data-act="(\w+)"', page)) == acts


def test_a_program_page_has_what_the_shell_dresses():
    shell = (STATIC / "works98.js").read_text(encoding="utf-8")
    needed = set(re.findall(r"getElementById\('([\w-]+)'\)", shell[shell.index("function program(key)"):shell.index("/** Desktop wallpaper")]))
    assert needed == {"own-title", "hub-link", "menubar", "work"}
    assert all(f'id="{one}"' in PAGES[app] for app in PAGES for one in needed)
    # reasoning_switch.js finds the picker by these ids.
    assert "id: 'model-select'" in shell and "id: 'model-status'" in shell


def test_core_chat_knows_every_typed_command():
    """One it did not know would be drawn as a message waiting for a reply."""
    words = set(re.search(r"const COMMAND = /\^\\/\(([\w|]+)\)", PAGES["core"]).group(1).split("|"))
    source = "".join((STATIC.parent / name).read_text(encoding="utf-8") for name in ("checkin.py", "memory_zones.py"))
    assert words == set(re.findall(r'_CMD = re\.compile\(r"\^/(\w+)', source))


def test_core_chat_and_the_engine_agree_on_the_longest_message():
    said = re.search(r"MAX_MESSAGE = ([\d_]+)", PAGES["core"]).group(1)
    assert int(said) == MAX_MESSAGE_CHARS


def test_core_chat_never_claims_a_card_changed_the_reply():
    """P12-02 found that cannot be told, so the page says which cards were sent and stops there."""
    assert "went with your message" in PAGES["core"] and "Whether a card changed the reply cannot be told." in PAGES["core"]
    # Facts are kept per program, so "every program" would be untrue.
    assert "every program" not in PAGES["core"].lower()


def test_one_click_styles_read_as_a_rewrite_of_the_last_piece():
    """Otherwise the engine takes "Riff on that" for a new subject and spends two model calls foreseeing its cliches."""
    styles = re.findall(r"^    ([rkls]): \{.*ask: '([^']+)'\}", PAGES["muscaria"], re.M)
    assert [code for code, _ in styles] == ["r", "k", "l", "s"]
    history = [("Give me a metaphor for time", "A coat closet.")]
    assert all(builds_on_earlier(ask, history) for _, ask in styles)


def test_a_program_can_only_name_or_close_its_own_window_or_open_a_job():
    shell = (STATIC / "works98.js").read_text(encoding="utf-8")
    heard = shell[shell.index("window.addEventListener('works98-window'"):][:540]
    assert "contentWindow === detail.from" in heard and "if (!win) return" in heard
    # What it opens is one of the programs, at a job's name: no address of its own choosing.
    assert "if (all.get(detail.open)?.url) open(detail.open, {hash: `#job=${detail.job}`})" in heard


def test_each_job_exists_and_its_page_has_what_it_needs():
    script = (STATIC / "works98_guest.js").read_text(encoding="utf-8")
    listed = set(re.findall(r"^        (\w+): \(\) =>", script, re.M))
    table = HUB_PAGE.split("$('jobs').append(", 1)[1].split("].map(", 1)[0]
    jobs = {job: app for app, job in re.findall(r"\['(\w+)', '(\w+)',", table)}
    assert set(jobs) == {"story", "picture", "checkin", "adventure", "tests"}
    assert listed == set(jobs) | {"scene"}  # Lichen's button sets this one up, not the Hub
    for job, app in jobs.items():
        assert "api/ui/works98_guest.js" in PAGES[app]
        assert ('id="new-adventure"' if job == "adventure" else 'id="inp"') in PAGES[app]
    assert 'id="attach-image"' in PAGES["muscaria"]
    assert 'id="start-checkin"' in PAGES["core"] and "whenShown('start-checkin'" in script
    # Hub's Recent list has the open page switch chats, unless a reply is on its way.
    assert 'id="new-chat"' in PAGES["core"] and "function switchChat(" in PAGES["core"]
    # A job link prepares; only the person sends.
    assert not re.search(r"submit|fetch\(|'send'|send-btn|KeyboardEvent", script)


def test_a_scene_goes_to_core_chat_only_from_lichens_button():
    """The link has no scene in it, so one opened from anywhere else attaches nothing (P13-09)."""
    core, lichen = PAGES["core"], PAGES["lichen"]
    assert "sessionStorage.setItem('mycelium-scene'" in lichen and "frame.visit('core', 'scene')" in lichen
    take = core[core.index("async function takeScene()"):][:420]
    assert "HANDED = 'mycelium-scene'" in core
    assert "if (!left) return;" in take and "sessionStorage.removeItem(HANDED)" in take
    # A private check-in is not saved, so nothing may be saved into its chat behind it.
    assert "if (isPrivate()) return" in core[core.index("async function takeScene()"):core.index("$('scene-file').addEventListener")]


def test_a_scene_from_lichen_attaches_to_a_chat_as_it_is(empty_apps):
    """Both pages pass the scene on untouched, so what one app gives the other must accept."""
    app = hub.create_hub_app()

    def post(path, body):
        status, raw, _ = _asgi_call(app, "POST", path, body)
        return status, json.loads(raw)

    assert _asgi_call(app, "GET", "/lichen/api/context-snapshot")[0] == 409  # no adventure, nothing to send
    assert post("/lichen/api/adventure/start", {"mode": "text", "opening": "preset"})[0] == 200
    status, raw, _ = _asgi_call(app, "GET", "/lichen/api/context-snapshot")
    assert status == 200
    scene = json.loads(raw)
    _, chat = post("/chat/api/chat/session", {})
    status, attached = post("/chat/api/chat/snapshot", {**chat, "snapshot": scene})
    assert status == 200 and attached["adventure_snapshot"]["room"] == scene["room"]
    _, saved = post("/chat/api/chat/resume", chat)
    assert saved["adventure_snapshot"] == attached["adventure_snapshot"]


def test_every_program_and_tool_has_a_window():
    added = re.findall(r"screen98\.add\(\{\s*key(?:: '(\w+)')?", HUB_PAGE)
    assert added == ["launcher", "", "panel", "monitor", "backup"]  # "" is the loop over the four programs
    opened = set(re.findall(r"screen98\.(?:open|close|isOpen|page)\('(\w+)'", HUB_PAGE))
    assert opened <= {"launcher", "panel", "monitor", "backup", "core"}
    for tool in ("launcher", "panel", "monitor", "backup"):
        assert f'<section id="{tool}" hidden>' in HUB_PAGE


def test_window_buttons_are_drawn_not_typed():
    shell = (STATIC / "works98.js").read_text(encoding="utf-8")
    glyphs = shell[shell.index("const GLYPHS = {"):shell.index("const glyph =")]
    drawn = dict(re.findall(r"(\w+): `\n([^`]+)`", glyphs))
    assert set(drawn) == {"minimize", "maximize", "restore", "close"}
    for rows in (art.split() for art in drawn.values()):
        assert len({len(row) for row in rows}) == 1 and set("".join(rows)) <= {"k", "."}
    assert not re.search(r"[×□❐]", re.sub(r"//.*", "", shell) + HUB_PAGE)


def test_raising_a_window_never_moves_its_frame():
    """Moving a frame in the document reloads it, which would lose a half-typed message or a running reply."""
    shell = (STATIC / "works98.js").read_text(encoding="utf-8")
    raise_ = shell[shell.index("function raise(win)"):shell.index("function focus(win)")]
    assert "zIndex" in raise_ and not re.search(r"append|prepend|before\(|after\(|replaceWith|hidden", raise_)
    assert "visibility: hidden" in (STATIC / "works98.css").read_text(encoding="utf-8")


def test_a_program_cannot_scroll_the_desktop():
    """scrollIntoView reaches out of a frame and would slide every window; only `clip` cannot be scrolled."""
    assert re.search(r"#hub \{[^}]*overflow: clip", HUB_PAGE)


def test_guests_hide_the_link_back_to_the_hub():
    guest = (STATIC / "works98_guest.js").read_text(encoding="utf-8")
    assert "window.top !== window" in guest and "hub-link" in guest
    assert all('id="hub-link"' in page and "works98_guest.js" in page for page in PAGES.values())


def test_record_saved_at(tmp_path):
    store = HalcyonStore(str(tmp_path / "store.db"))
    assert store.record_saved_at("a") is None
    store.put_record("a", {"x": 1})
    first = store.record_saved_at("a")
    store.put_record("a", {"x": 2})
    assert first > 0 and store.record_saved_at("a") >= first


@pytest.fixture
def empty_apps(tmp_path, monkeypatch):
    """The engines outlive each test, so give them empty stores here and put everything back after."""
    lichen_engine.reset_world()
    for name, engine in (("lichen", lichen_engine), ("muscaria", muscaria_engine), ("spore", spore_engine)):
        monkeypatch.setattr(engine, "store", HalcyonStore(str(tmp_path / f"{name}-recent.db")))
    for engine in (muscaria_engine, spore_engine):
        monkeypatch.setattr(engine, "exchanges", [])
    yield
    lichen_engine.reset_world()


def _recent():
    status, raw, _ = _asgi_call(hub.create_hub_app(), "GET", "/api/hub/recent")
    assert status == 200
    return json.loads(raw)["recent"]


def test_recent_lists_saved_work_newest_first(empty_apps):
    assert _recent() == []
    spore_engine.exchanges.append(("/test", "2 passed"))
    spore_engine._save_session()
    lichen_engine.start_adventure("text", None)
    muscaria_engine.exchanges.append(("[image attached] What\n is this?  " + "x" * 100, "A coat."))
    muscaria_engine._save_session()
    recent = _recent()
    assert [item["app"] for item in recent] == ["muscaria", "lichen", "spore"]
    assert recent[0]["title"].startswith("What is this? xxx") and len(recent[0]["title"]) == 72
    assert recent[1]["title"] and recent[2]["title"] == "/test"


def test_recent_leaves_out_a_cleared_chat(empty_apps):
    muscaria_engine.exchanges.append(("Hello", "Hi"))
    muscaria_engine._save_session()
    muscaria_engine.exchanges.clear()
    muscaria_engine._save_session()
    assert _recent() == []
