"""Mycelium in a window of its own (P13-13): closing the window stops the server it started, and nothing else."""

import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi import FastAPI

import hub
from mycelium import window
from mycelium.cli import main as cli_main
from mycelium.window import GRACE, PATIENCE, WindowLife, attach_window_routes
from test_hub import _asgi_call

ROOT = Path(__file__).resolve().parent.parent


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def test_it_stops_once_every_page_has_gone(clock):
    life = WindowLife(clock=clock)
    with life.line(), life.line():
        clock.now += 10_000
        assert not life.over()
    clock.now += GRACE - 1  # a reload takes a moment
    assert not life.over()
    with life.line():
        clock.now += 60
    assert not life.over()
    clock.now += GRACE + 1
    assert life.over()


def test_a_browser_may_be_slow_to_start_but_not_for_ever(clock):
    life = WindowLife(clock=clock)
    clock.now += PATIENCE - 1
    assert not life.over()
    clock.now += 2
    assert life.over()


def test_a_reply_under_way_is_finished_first(clock):
    writing = [True]
    life = WindowLife(lambda: writing[0], clock=clock)
    with life.line():
        pass
    clock.now += 500
    assert not life.over() and not life.stop()
    writing[0] = False
    assert not life.over()
    clock.now += GRACE + 1
    assert life.over()


def test_a_hub_started_any_other_way_is_never_stopped_from_a_page():
    app = hub.create_hub_app()
    assert _asgi_call(app, "GET", "/api/hub/window")[1] == b'{"stops":false,"stopping":false}'
    assert _asgi_call(app, "GET", "/api/hub/window/line")[0] == 404
    assert _asgi_call(app, "POST", "/api/hub/window/stop", {})[0] == 409


def test_the_hub_knows_when_any_program_is_writing():
    from muscaria.api import turns

    app = hub.create_hub_app()
    assert not app.state.busy()
    with turns.exclusive():
        assert app.state.busy()


# A small server in place of the Hub: these tests are about starting and stopping.
tiny = FastAPI()
attach_window_routes(tiny)
tiny.state.busy = lambda: False


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_opening_starts_the_server_and_closing_stops_it(monkeypatch):
    monkeypatch.setattr(window, "GRACE", 0.5)
    monkeypatch.setattr(window, "BEAT", 0.1)
    port, opened = free_port(), []

    def browser(url):
        """Holds the line open for a second, as a page does, opens a second window meanwhile, then goes away."""
        def visit():
            with urllib.request.urlopen(f"{url}api/hub/window/line", timeout=5) as line:
                line.read(3)
                opened.append(window.run_window("none", "127.0.0.1", port, show=lambda again: opened.append(again) or True))
        opened.append(url)
        threading.Thread(target=visit).start()
        return True

    began = time.monotonic()
    assert window.run_window("test_window:tiny", "127.0.0.1", port, show=browser) == 0
    assert time.monotonic() - began < 10
    # The second launch found the first, opened a window on it, and started nothing.
    assert opened == [f"http://127.0.0.1:{port}/"] * 2 + [0]
    with pytest.raises(OSError):
        urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hub/window", timeout=1)


def test_a_port_used_by_something_else_is_left_alone(capsys, monkeypatch):
    monkeypatch.setattr(window.shutil, "which", lambda _: None)
    with subprocess.Popen([sys.executable, "-m", "http.server", "0", "--bind", "127.0.0.1"], cwd=ROOT / "docs",
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as other:
        try:
            port = _port_of(other)
            assert window.run_window("none", "127.0.0.1", port, show=lambda _: pytest.fail("opened")) == 1
        finally:
            other.kill()
    assert f"port {port}" in capsys.readouterr().err


def _port_of(process):
    for _ in range(100):
        listing = subprocess.run(["ss", "-ltnp"], capture_output=True, text=True).stdout
        if found := re.search(rf"127\.0\.0\.1:(\d+).*pid={process.pid},", listing):
            return int(found[1])
        time.sleep(0.05)
    raise AssertionError("it never listened")


@pytest.mark.parametrize("name, own", [("google-chrome.desktop", True), ("com.brave.Browser.desktop", True), ("firefox.desktop", False)])
def test_the_window_is_the_persons_own_browser(monkeypatch, name, own):
    ran, tabs = [], []
    monkeypatch.setattr(window, "default_browser", lambda: (name, ["browse", "--quick"]))
    monkeypatch.setattr(window.subprocess, "Popen", lambda command, **_: ran.append(command))
    monkeypatch.setattr(window.webbrowser, "open_new", tabs.append)
    assert window.open_window("http://127.0.0.1:1/") is own
    assert (ran, tabs) == (([["browse", "--quick", "--app=http://127.0.0.1:1/"]], []) if own else ([], ["http://127.0.0.1:1/"]))


def test_a_desktop_entry_gives_its_command_without_the_file_places(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    (tmp_path / "applications").mkdir()
    (tmp_path / "applications/x.desktop").write_text(
        "[Desktop Entry]\nExec=/usr/bin/flatpak run --file-forwarding com.brave.Browser @@u %U @@\n[Desktop Action new]\nExec=other\n")
    assert window._desktop_entry("x.desktop") == ["/usr/bin/flatpak", "run", "--file-forwarding", "com.brave.Browser"]


def test_the_shortcut_starts_this_copy_with_the_same_options_and_can_be_taken_out(tmp_path, monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "linux")
    monkeypatch.setattr(window, "default_browser", lambda: None)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    monkeypatch.setenv("SPORE_WORKSPACE", "")
    folder = tmp_path / 'my "code" $1 100%'
    folder.mkdir()
    assert cli_main(["shortcut", "--port", "4300", "--workspace", str(folder)]) == 0
    entry, icon = window.shortcut_files()
    said = dict(line.split("=", 1) for line in entry.read_text().splitlines() if "=" in line)
    # Undone in the order a desktop does it: the file's escapes, then the quotes, then the percent signs.
    # A shell reads those quotes by the same rules; Python's shlex leaves the backslash before a $.
    line = said["Exec"].replace("\\\\", "\\")
    words = [word.replace("%%", "%") for word in subprocess.run(
        ["sh", "-c", f"printf '%s\\n' {line}"], capture_output=True, text=True, check=True).stdout.splitlines()]
    assert words == [sys.executable, "-m", "mycelium.cli", "window", "--port", "4300", "--workspace", str(folder)]
    assert said["Path"] == str(ROOT) and Path(said["Icon"]) == icon and icon.read_text().startswith("<svg")
    assert cli_main(["shortcut", "--remove"]) == 0
    assert not entry.exists() and not icon.exists()


def test_the_command_opens_the_hub():
    asked = []
    assert cli_main(["window", "--port", "4300"], run_window_fn=lambda *about: asked.append(about) or 0) == 0
    assert asked == [("mycelium_hub.app:app", "127.0.0.1", 4300)]


def test_the_menu_icon_is_the_one_on_the_desktop():
    script = (ROOT / "mycelium/static/works98.js").read_text(encoding="utf-8")
    ink = dict(re.findall(r"(\w): '(#[0-9a-f]{6})'", re.search(r"const INK = \{(.*?)\}", script)[1]))
    rows = re.search(r"\n        works: `(.*?)`", script, re.S)[1].split()
    drawn = [(m.start(), y, len(m[0]), ink[m[1]]) for y, row in enumerate(rows) for m in re.finditer(r"([^.])\1*", row)]
    saved = re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="1" fill="(#\w+)"/>', (ROOT / "mycelium/static/works98.svg").read_text())
    assert [(int(x), int(y), int(w), fill) for x, y, w, fill in saved] == drawn


def test_what_would_be_lost_is_asked_about_first():
    assert "life.guard(isPrivate)" in (ROOT / "mycelium/static/index.html").read_text(encoding="utf-8")
    assert "life.guard(() => Boolean(staged()))" in (ROOT / "spore/static/index.html").read_text(encoding="utf-8")
