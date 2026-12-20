"""User-scoped configuration for Mycelium and its fruiting bodies.

Stored in ``~/.config/mycelium/config.json`` (or ``$XDG_CONFIG_HOME/mycelium/config.json``,
overridable via ``MYCELIUM_CONFIG_PATH`` for isolated tests).
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_LLM_BACKEND = "ollama"

_BACKEND_ALIASES = {"openai", "openai-compatible", "llamacpp", "llama-cpp", "v1"}


def normalize_backend(backend: Any) -> str:
    """Return ``"openai"`` for OpenAI-compatible backends, else ``"ollama"``."""
    value = str(backend or "").strip().lower().replace("_", "-")
    return "openai" if value in _BACKEND_ALIASES else "ollama"

# Mycelium ships no model: the person picks a default at onboarding, and each app may override it.
# An empty model means "use the default"; the think values are the apps' tested reasoning settings.
DEFAULT_MODELS: dict[str, dict[str, Any]] = {
    "core": {"model": "", "think": False},
    "lichen": {"model": "", "think": None},
    "muscaria": {"model": "", "think": None},
    "spore": {"model": "", "think": None},
}
DEFAULT_MODEL_ENV = "MYCELIUM_DEFAULT_MODEL"
NO_MODEL_MESSAGE = (
    "No model is set. Open the Hub to choose a default model, or set MYCELIUM_DEFAULT_MODEL."
)

ENV_MODEL_VARS: dict[str, str] = {
    "core": "MYCELIUM_MODEL",
    "lichen": "LICHEN_MODEL",
    "muscaria": "MUSCARIA_MODEL",
    "spore": "SPORE_MODEL",
}


def get_config_path() -> Path:
    """Return the active config file path in the user's home config directory."""
    override = os.environ.get("MYCELIUM_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg).expanduser() if xdg else Path.home() / ".config"
    return base / "mycelium" / "config.json"


def resolve_db_path(
    filename: str,
    *,
    env_var: str | None = None,
    repo_dir: Path | None = None,
) -> Path:
    """Resolve an app's default SQLite path cleanly for both git checkouts and wheel installs.

    - Honors an explicit environment variable when set.
    - When installed as a wheel inside ``site-packages`` / ``dist-packages``, stores databases
      under ``~/.local/share/mycelium/`` (or ``$XDG_DATA_HOME/mycelium/``) so saves persist
      across working directories and upgrades without writing inside ``site-packages``.
    - In a local checkout, preserves repo-root / current-directory defaults.
    """
    if env_var:
        override = os.environ.get(env_var, "").strip()
        if override:
            return Path(override).expanduser()
    here = Path(__file__).resolve()
    if "site-packages" in here.parts or "dist-packages" in here.parts:
        xdg_data = os.environ.get("XDG_DATA_HOME", "").strip()
        data_dir = (Path(xdg_data).expanduser() if xdg_data else Path.home() / ".local" / "share") / "mycelium"
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir / filename
    return (repo_dir / filename) if repo_dir is not None else Path(filename)


def default_config() -> dict[str, Any]:
    """Return a fresh default configuration dictionary."""
    return {
        "version": 1,
        "onboarded": False,
        "llm_backend": DEFAULT_LLM_BACKEND,
        "ollama_host": DEFAULT_OLLAMA_HOST,
        "embed_host": "",
        "default_model": "",
        "models": copy.deepcopy(DEFAULT_MODELS),
    }


def _normalize_config(raw: Any) -> dict[str, Any]:
    cfg = default_config()
    if not isinstance(raw, dict):
        return cfg
    cfg["onboarded"] = bool(raw.get("onboarded", False))
    cfg["llm_backend"] = normalize_backend(raw.get("llm_backend", DEFAULT_LLM_BACKEND))
    host = raw.get("ollama_host")
    if isinstance(host, str) and host.strip():
        cfg["ollama_host"] = host.strip().rstrip("/")
    embed_host = raw.get("embed_host")
    if isinstance(embed_host, str):
        cfg["embed_host"] = embed_host.strip().rstrip("/")
    default_model = raw.get("default_model")
    if isinstance(default_model, str):
        cfg["default_model"] = default_model.strip()
    models = raw.get("models")
    if isinstance(models, dict):
        for app_name, defaults in DEFAULT_MODELS.items():
            entry = models.get(app_name)
            if isinstance(entry, dict):
                model_name = entry.get("model")
                if isinstance(model_name, str) and model_name.strip():
                    cfg["models"][app_name]["model"] = model_name.strip()
                if "think" in entry and (entry["think"] is None or isinstance(entry["think"], bool)):
                    cfg["models"][app_name]["think"] = entry["think"]
            elif isinstance(entry, str) and entry.strip():
                cfg["models"][app_name]["model"] = entry.strip()
    return cfg


def load_config() -> dict[str, Any]:
    """Load configuration from disk, falling back to defaults when missing or invalid."""
    path = get_config_path()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default_config()
    return _normalize_config(raw)


def save_config(data: dict[str, Any]) -> Path:
    """Atomically write normalized configuration to disk and return its path."""
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = _normalize_config(data)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp_path.write_text(json.dumps(normalized, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)
    return path


def resolve_model_settings(
    app_name: str,
    *,
    default_think: bool | None = None,
) -> tuple[str, bool | None, str]:
    """Resolve ``(model, think, host)``.

    Model priority: the app's env var > the app's own choice in the config > MYCELIUM_DEFAULT_MODEL > the
    config's default model > ``""``. An empty result means nobody has chosen a model yet; clients then refuse
    to call rather than guess at one that may not be installed.
    """
    cfg = load_config()
    host = os.environ.get("OLLAMA_HOST", "").strip().rstrip("/") or cfg["ollama_host"]

    entry = cfg["models"].get(app_name, {})
    model = (
        entry.get("model")
        or os.environ.get(DEFAULT_MODEL_ENV, "").strip()
        or cfg.get("default_model", "")
    )

    if "think" in entry:
        think = entry["think"]
    else:
        think = DEFAULT_MODELS.get(app_name, {}).get("think", default_think)

    env_var = ENV_MODEL_VARS.get(app_name)
    if env_var:
        env_model = os.environ.get(env_var, "").strip()
        if env_model:
            model = env_model

    return model, think, host


def resolve_llm_backend() -> str:
    """Resolve the chat backend: ``MYCELIUM_LLM_BACKEND`` env > config file > ``"ollama"``."""
    env_backend = os.environ.get("MYCELIUM_LLM_BACKEND", "").strip()
    if env_backend:
        return normalize_backend(env_backend)
    return normalize_backend(load_config().get("llm_backend", DEFAULT_LLM_BACKEND))


def resolve_embed_host(chat_host: str | None = None) -> str:
    """Resolve the Ollama host for embeddings.

    Embeddings stay on Ollama even when chat uses an OpenAI-compatible server.
    """
    override = os.environ.get("MYCELIUM_EMBED_HOST", "").strip().rstrip("/")
    if override:
        return override
    cfg = load_config()
    configured = str(cfg.get("embed_host") or "").strip().rstrip("/")
    if configured:
        return configured
    if chat_host and normalize_backend(cfg.get("llm_backend")) == "ollama":
        env_override = os.environ.get("MYCELIUM_LLM_BACKEND", "").strip()
        if not env_override or normalize_backend(env_override) == "ollama":
            return chat_host.rstrip("/")
    env_host = os.environ.get("OLLAMA_HOST", "").strip().rstrip("/")
    if env_host:
        return env_host
    return DEFAULT_OLLAMA_HOST


class _Keep:
    """Sentinel for "leave the reasoning setting alone": ``None`` is a real value (the model decides)."""

    def __repr__(self) -> str:
        return "KEEP"


KEEP: Any = _Keep()
REASONING_CHOICES = {"on": True, "off": False, "model": None}


def reasoning_label(think: Any) -> str:
    """The three-way switch's name for a stored value: on, off, or model (decides)."""
    return {True: "on", False: "off"}.get(think, "model") if think is None or isinstance(think, bool) else "model"


def update_app_model(app_name: str, model: str, think: Any = KEEP) -> dict[str, Any]:
    """Persist a single app's model selection; ``think`` is True, False, None (model decides) or KEEP."""
    clean_model = model.strip()
    if not clean_model:
        raise ValueError("Model name must not be empty.")
    cfg = load_config()
    entry = cfg["models"].setdefault(app_name, {"model": clean_model, "think": None})
    entry["model"] = clean_model
    if think is not KEEP:
        entry["think"] = think
    save_config(cfg)
    return cfg
