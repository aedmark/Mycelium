"""Mycelium in a window of its own (P13-13, D-029).

A fruiting body shows above ground only while the threads below feed it. Here the threads are the Python server and the
fruit is a browser window with no tabs or address bar: opening the window starts the server, and closing it stops it.

- The window is the person's own browser. Core Chat's list of chats lives in that browser, so a separate one would
  come up empty.
- Closing is noticed from a line each browser holds open, not from the browser's process: Chrome hands a new window to
  the copy already running and leaves at once.
- Only a server started here stops by itself. One started any other way is left alone, and so is the model server.
"""

from __future__ import annotations

import asyncio
import json
import os
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

GRACE = 8.0  # seconds without a page before stopping: a reload, or going from the desktop to a program's own page
PATIENCE = 120.0  # and before the first page has come, when the browser may still be starting or asking for a profile
BEAT = 1.0
# Browsers that can show a page as a window of its own, by the name of their desktop entry.
APP_WINDOWS = ("chrome", "chromium", "brave", "edge", "vivaldi")
SHORTCUT = "mycelium-works98"


class WindowLife:
    """Whether anyone still has Mycelium open. ``busy`` says that a reply is being written."""

    def __init__(self, busy: Callable[[], bool] = lambda: False, *, clock: Callable[[], float] = time.monotonic):
        self._busy, self._clock = busy, clock
        self._lines = 0
        self._seen = False
        self._quiet_since = clock()
        self.stopping = False

    def hold(self) -> None:
        """Someone is on their way, so start counting again."""
        self._quiet_since = self._clock()

    @contextmanager
    def line(self) -> Iterator[None]:
        self._lines += 1
        self._seen = True
        try:
            yield
        finally:
            self._lines -= 1
            self.hold()

    def stop(self) -> bool:
        """Stop now, whoever is watching. Refused while a reply is being written."""
        if self._busy():
            return False
        self.stopping = True
        return True

    def over(self) -> bool:
        if not self.stopping and not self._lines:
            if self._busy():
                # The window may be shut on a reply. It is still finished and saved.
                self.hold()
            elif self._clock() - self._quiet_since > (GRACE if self._seen else PATIENCE):
                self.stopping = True
        return self.stopping


def attach_window_routes(app: FastAPI) -> None:
    """``app.state.window`` is a ``WindowLife`` when the server was started with its window, and None otherwise."""
    app.state.window = None

    @app.get("/api/hub/window")
    async def window():
        life = app.state.window
        if life is not None:
            life.hold()
        return JSONResponse(
            {"stops": life is not None, "stopping": bool(life and life.stopping)}, headers={"Cache-Control": "no-store"})

    @app.get("/api/hub/window/line")
    async def line(request: Request):
        life = app.state.window
        if life is None:
            return JSONResponse({"error": "This Mycelium does not stop with its window."}, status_code=404)

        async def beats():
            with life.line():
                while not life.stopping and not await request.is_disconnected():
                    yield b"\n"
                    await asyncio.sleep(BEAT)

        return StreamingResponse(beats(), media_type="text/plain", headers={"Cache-Control": "no-store"})

    @app.post("/api/hub/window/stop")
    async def stop():
        life = app.state.window
        if life is None:
            return JSONResponse({"error": "This Mycelium was not started with its window. Stop it where it was started."}, status_code=409)
        if not life.stop():
            return JSONResponse({"error": "A reply is still being written. Shut down when it is done."}, status_code=409)
        return {"stopping": True}


# ---------- The browser ----------

def _desktop_entry(name: str) -> list[str] | None:
    """The command in a Linux desktop entry, without the places where a file would go."""
    homes = [os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share"),
             *(os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")]
    for home in homes:
        try:
            lines = (Path(home) / "applications" / name).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        command = next((line[5:] for line in lines if line.startswith("Exec=")), "")
        return [word for word in shlex.split(command) if not word.startswith(("%", "@@"))] or None
    return None


def default_browser() -> tuple[str, list[str]] | None:
    """The name and command of the browser this Linux desktop opens links with."""
    if not shutil.which("xdg-settings"):
        return None
    try:
        name = subprocess.run(["xdg-settings", "get", "default-web-browser"], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    command = _desktop_entry(name) if name and "/" not in name else None
    return (name, command) if command else None


def open_window(url: str) -> bool:
    """Open ``url`` in the person's own browser. True when it has a window with no tabs or address bar."""
    found = default_browser()
    if found is None or not any(one in found[0].casefold() for one in APP_WINDOWS):
        # Another browser might have such windows, but not this person's chats.
        webbrowser.open_new(url)
        return False
    subprocess.Popen([*found[1], f"--app={url}"], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


# ---------- Starting and stopping ----------

def _get(url: str) -> dict[str, Any] | None:
    """The JSON at ``url``, {} for any other answer, or None when nothing answers."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as answer:
            found = json.loads(answer.read(100_000))
            return found if isinstance(found, dict) else {}
    except (urllib.error.HTTPError, ValueError):
        return {}
    except OSError:
        return None


def who_is_there(url: str, *, wait: float = 15.0) -> str:
    """``nobody``, ``mycelium`` or ``other``. Mycelium is told that a window is on its way, so it does not stop now."""
    until = time.monotonic() + wait
    while True:
        said = _get(f"{url}api/hub/window")
        if said is None:
            return "nobody"
        if not said.get("stopping"):
            break
        if time.monotonic() > until:
            return "other"
        time.sleep(0.3)
    # Mycelium 0.5.0 and older have no such route.
    return "mycelium" if "stops" in said or "recent" in (_get(f"{url}api/hub/recent") or {}) else "other"


def _tell(text: str, *, trouble: bool = False) -> None:
    print(f"[mycelium] {text}", file=sys.stderr if trouble else sys.stdout, flush=True)
    # Started from an icon, there is no terminal to read this in.
    if trouble and not sys.stderr.isatty() and shutil.which("notify-send"):
        subprocess.run(["notify-send", "--app-name=Mycelium", "Mycelium did not start", text], check=False, timeout=5)


def run_window(target: str, host: str, port: int, *, show: Callable[[str], bool] = open_window) -> int:
    """Open Mycelium's window, starting the server unless one is running, and stop the server when the window closes."""
    # The browser keeps chats by address, so this is the one `mycelium` prints too.
    url = f"http://{'127.0.0.1' if host in ('0.0.0.0', '::') else host}:{port}/"
    there = who_is_there(url)
    if there == "other":
        _tell(f"Another program is using port {port}. Close it, or add --port with another number.", trouble=True)
        return 1
    if there == "mycelium":
        show(url)
        _tell("Mycelium is already running, so this only opened a window.")
        return 0

    import uvicorn
    from uvicorn.importer import import_from_string

    app = import_from_string(target)
    life = app.state.window = WindowLife(app.state.busy)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, access_log=False))

    def watch() -> None:
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        life.hold()
        if show(url):
            _tell(f"Open at {url} Close the window to stop Mycelium.")
        else:
            _tell(f"Open at {url} in your browser. Close every Mycelium page to stop it.")
        while not server.should_exit:
            if life.over():
                server.should_exit = True
            time.sleep(0.25)
        # Ctrl+C: let go of the pages, or the server would wait for them.
        life.stopping = True

    threading.Thread(target=watch, name="mycelium-window", daemon=True).start()
    server.run()
    _tell("Stopped.")
    return 0


# ---------- An icon to start it with ----------

def _command(extra: Sequence[str]) -> tuple[list[str], Path | None]:
    """How to start this copy of Mycelium again, and the folder to do it in if it runs from its source."""
    here = Path(__file__).resolve()
    if "site-packages" in here.parts or "dist-packages" in here.parts:
        beside = Path(sys.executable).with_name("mycelium")
        # `uv tool` and pipx link the command somewhere that outlives an upgrade.
        linked = shutil.which("mycelium")
        return [linked or str(beside), "window", *extra], None
    # A checkout keeps its databases in the folder it is started from.
    return [sys.executable, "-m", "mycelium.cli", "window", *extra], here.parent.parent


def _quoted(word: str) -> str:
    """One word of an Exec line. Its rules are its own: % is special, and so are these four inside quotes."""
    word = word.replace("%", "%%")
    if word and all(char.isalnum() or char in "-_./:=+,@%" for char in word):
        return word
    for char in '\\"`$':
        word = word.replace(char, "\\" + char)
    return '"' + word.replace("\\", "\\\\") + '"'


def shortcut_files() -> tuple[Path, Path]:
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share").expanduser()
    return home / "applications" / f"{SHORTCUT}.desktop", home / "icons/hicolor/scalable/apps" / f"{SHORTCUT}.svg"


def make_shortcut(extra: Sequence[str] = (), *, remove: bool = False) -> int:
    """Put Mycelium in the Linux app menu, or take it out."""
    if not sys.platform.startswith("linux"):
        _tell("The app menu entry is only for Linux. `mycelium window` works here too.", trouble=True)
        return 1
    entry, icon = shortcut_files()
    if remove:
        found = [path for path in (entry, icon) if path.exists()]
        for path in found:
            path.unlink()
        _tell("Taken out of the app menu." if found else "It was not in the app menu.")
        return 0
    command, folder = _command(extra)
    browser = default_browser()
    # The name Chromium gives the window. With it the taskbar shows Mycelium's icon and not the browser's.
    family = "brave" if browser and "brave" in browser[0].casefold() else "chrome"
    for path in (entry, icon):
        path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("static") / "works98.svg", icon)
    entry.write_text("\n".join([
        "[Desktop Entry]", "Type=Application", "Name=Mycelium Works 98", "Comment=Chat, write, play and code with your own models",
        f"Exec={' '.join(map(_quoted, command))}", *([f"Path={folder}"] if folder else []),
        f"Icon={icon}", "Terminal=false", "Categories=Office;", f"StartupWMClass={family}-127.0.0.1__-Default", "",
    ]), encoding="utf-8")
    _tell(f"Mycelium Works 98 is in your app menu ({entry}). `mycelium shortcut --remove` takes it out.")
    return 0
