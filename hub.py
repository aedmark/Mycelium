"""Compatibility shim for ``uvicorn hub:app`` in local git checkouts.

Wheel/PyPI installs use the collision-free ``mycelium_hub.app:app`` module directly.
"""

from mycelium_hub.app import (
    APP_REGISTRY,
    HUB_STATIC_DIR,
    AppModelChoice,
    OnboardRequest,
    app,
    create_hub_app,
)

__all__ = [
    "APP_REGISTRY",
    "HUB_STATIC_DIR",
    "AppModelChoice",
    "OnboardRequest",
    "app",
    "create_hub_app",
]
