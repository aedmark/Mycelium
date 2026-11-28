"""Repository-wide pytest configuration isolation."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolate_mycelium_config(tmp_path, monkeypatch):
    """Keep tests isolated from the user's real ~/.config/mycelium/config.json."""
    monkeypatch.setenv("MYCELIUM_CONFIG_PATH", str(tmp_path / "mycelium-config.json"))
