"""Repository-wide pytest configuration isolation."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# The apps open their databases when imported, before any fixture runs, and a factory reset test erases them.
# Point every one at a throwaway folder first, so no test can reach a person's real chats.
_THROWAWAY = tempfile.TemporaryDirectory(prefix="mycelium-tests-")
_DATABASES = (("MYCELIUM_CHAT_DB", "mycelium-chat.db"), ("LICHEN_DB", "lichen.db"),
              ("MUSCARIA_DB", "muscaria.db"), ("SPORE_DB", "spore.db"))
for _var, _name in _DATABASES:
    os.environ[_var] = str(Path(_THROWAWAY.name) / _name)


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
