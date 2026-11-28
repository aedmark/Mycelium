"""Repository-wide pytest configuration isolation."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolate_mycelium_config(tmp_path, monkeypatch):
    """Keep tests isolated from ~/.config/mycelium/config.json and live Ollama embeddings."""
    monkeypatch.setenv("MYCELIUM_CONFIG_PATH", str(tmp_path / "mycelium-config.json"))
    monkeypatch.setenv("MYCELIUM_EMBED_OFFLINE", "1")
