"""The guard in conftest.py: a test that reaches for the real Ollama fails, even when the app hides the refusal."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = "import socket, threading, urllib.request\nimport pytest\n"


def run(folder, tests):
    """Run these tests under a copy of the real conftest, so their failures are theirs and not this suite's."""
    shutil.copy(ROOT / "conftest.py", folder)
    (folder / "test_inner.py").write_text(START + tests)
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_inner.py"], cwd=folder,
                          env={**os.environ, "PYTHONPATH": str(ROOT)}, capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout


def test_a_hidden_try_fails_its_test_and_a_stand_in_server_still_works(tmp_path):
    code, out = run(tmp_path, '''
def reach(host="127.0.0.1"):
    try:
        urllib.request.urlopen(f"http://{host}:11434/api/tags", timeout=2)
    except OSError:
        pass  # As the apps do.

def test_hidden():
    reach()

def test_by_name():
    reach("localhost")

def test_in_a_thread():
    thread = threading.Thread(target=reach)
    thread.start()
    thread.join()

def test_stand_in():
    with socket.create_server(("127.0.0.1", 0)) as server:
        socket.create_connection(server.getsockname(), timeout=2).close()
''')
    assert code == 1 and "4 passed, 3 errors" in out, out
    for name in ("test_hidden", "test_by_name", "test_in_a_thread"):
        assert f"test_inner.py::{name} (call) tried to connect to the real Ollama on port 11434" in out
    assert "test_inner.py:6 in reach" in out and "test_stand_in" not in out


def test_a_try_after_the_last_test_still_fails_the_run(tmp_path):
    code, out = run(tmp_path, '''
@pytest.fixture(scope="session")
def late():
    yield
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection(("127.0.0.1", 11434), timeout=2)

def test_fine(late):
    pass
''')
    assert code == 1 and "1 passed" in out and "tried to connect to the real Ollama on port 11434" in out, out
