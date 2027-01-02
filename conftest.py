"""Repository-wide pytest configuration isolation."""

from __future__ import annotations

import os
import socket
import tempfile
import traceback
from pathlib import Path

import pytest

# The apps open their databases when imported, before any fixture runs, and a factory reset test erases them.
# Point every one at a throwaway folder first, so no test can reach a person's real chats.
_THROWAWAY = tempfile.TemporaryDirectory(prefix="mycelium-tests-")
_DATABASES = (("MYCELIUM_CHAT_DB", "mycelium-chat.db"), ("LICHEN_DB", "lichen.db"),
              ("MUSCARIA_DB", "muscaria.db"), ("SPORE_DB", "spore.db"))
for _var, _name in _DATABASES:
    os.environ[_var] = str(Path(_THROWAWAY.name) / _name)

# A test that reaches the real Ollama still passes, because the apps cope either way, but it loads gigabytes onto
# the graphics card of whoever runs it. So the port is shut here, before any app is imported, and stays shut for
# threads that outlive their test. The apps swallow a refused connection, so each try is also kept and reported.
# Only this process is guarded: a program that a test starts is not.
_OLLAMA_PORT = 11434
_ROOT = Path(__file__).parent
_REACHED: list[str] = []


class ReachedOllama(ConnectionRefusedError):
    """Refused by the tests. The apps see what they would see with Ollama stopped."""


def _shut(real):
    def connect(sock, address):
        if isinstance(address, tuple) and address[1] == _OLLAMA_PORT:
            ours = [f for f in traceback.extract_stack()[:-1]
                    if Path(f.filename).is_relative_to(_ROOT) and "site-packages" not in f.filename]
            _REACHED.append("\n".join([
                f"{os.environ.get('PYTEST_CURRENT_TEST', 'Something outside any test')} tried to connect to the real "
                f"Ollama on port {_OLLAMA_PORT}. Stub the model call in the test. It came from:",
                *(f"  {Path(f.filename).relative_to(_ROOT)}:{f.lineno} in {f.name}" for f in ours[-8:])]))
            raise ReachedOllama(f"Tests may not connect to Ollama on port {_OLLAMA_PORT}.")
        return real(sock, address)
    return connect


socket.socket.connect = _shut(socket.socket.connect)
socket.socket.connect_ex = _shut(socket.socket.connect_ex)


@pytest.fixture(autouse=True)
def no_test_reaches_ollama():
    """Fail any test that tried to connect to the real Ollama, even if the app hid the refusal."""
    yield
    if _REACHED:
        tries = "\n\n".join(_REACHED)
        _REACHED.clear()
        pytest.fail(tries, pytrace=False)


def pytest_sessionfinish(session):
    if _REACHED:  # A thread that outlived the last test.
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter):
    for tried in _REACHED:
        terminalreporter.write_line(tried, red=True)


@pytest.fixture(autouse=True)
def isolate_mycelium_config(tmp_path, monkeypatch):
    """Keep tests isolated from ~/.config/mycelium/config.json and live Ollama embeddings."""
    monkeypatch.setenv("MYCELIUM_CONFIG_PATH", str(tmp_path / "mycelium-config.json"))
    monkeypatch.setenv("MYCELIUM_EMBED_OFFLINE", "1")
    for var, name in _DATABASES:
        monkeypatch.setenv(var, str(tmp_path / name))
    # A model chosen in the developer's shell must not leak into tests that check the no-model state.
    for var in ("MYCELIUM_DEFAULT_MODEL", "MYCELIUM_MODEL", "LICHEN_MODEL", "MUSCARIA_MODEL", "SPORE_MODEL",
                "MYCELIUM_WEIGHT_READER", "MYCELIUM_DISTRESS_READER", "MYCELIUM_PREMISE_CHECK"):
        monkeypatch.delenv(var, raising=False)
    # The weight read is on in production (D-021) and adds a model call per Core Chat turn. Tests that count calls
    # or prompts predate it, so it is off here; mycelium/tests/test_weight.py turns it on where it is the subject.
    monkeypatch.setenv("MYCELIUM_WEIGHT_READER", "0")
    monkeypatch.setenv("MYCELIUM_HONEST_READER", "0")
    # Capability lookups go to Ollama's /api/show; tests that fake the network expect only their own calls.
    # "Unknown" sends the reasoning field as asked, exactly as before P10-07. Tests of detection override this.
    import mycelium.llm as llm

    monkeypatch.setattr(llm, "ollama_reasoning_supported", lambda host, model, timeout=3.0: None)
    llm._REASONING_CACHE.clear()
