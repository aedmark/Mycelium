"""Pre-flight environment and Ollama readiness doctor (python -m mycelium.doctor).

Harvested from BoneAmanita's engine/doctor.py (D-031):
- Read-only checks with zero paid API calls.
- Injectable HTTP and package lookup callables so unit tests run 100% offline.
- Every WARN or FAIL carries one exact actionable fix command.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Literal

from .config import (
    DEFAULT_OLLAMA_HOST,
    get_config_path,
    load_config,
    normalize_backend,
    resolve_embed_host,
    resolve_llm_backend,
    resolve_model_settings,
)
from .vector_index import DEFAULT_EMBED_MODEL

Status = Literal["OK", "WARN", "FAIL", "INFO"]

REQUIRED_PACKAGES = (
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn"),
    ("pydantic", "pydantic"),
    ("yaml", "pyyaml"),
)
OPTIONAL_PACKAGES = (
    ("numpy", "numpy", "fast cosine math and ordvec indexing"),
    ("ordvec", "ordvec>=0.5.0", "SignBitmap + 4-bit RankQuant semantic recall"),
)


@dataclass(frozen=True)
class Check:
    name: str
    status: Status
    detail: str
    fix: str = ""


def _default_get(url: str, timeout: float = 4.0) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _default_post(url: str, payload: dict[str, Any], timeout: float = 15.0) -> tuple[int, dict[str, Any]]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def _normalize_model(name: str) -> str:
    return name if ":" in name else f"{name}:latest"


def check_python() -> Check:
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) >= (3, 10):
        return Check("python", "OK", f"Python {ver}")
    return Check("python", "FAIL", f"Python {ver} (< 3.10)", "Install Python 3.10 or newer.")


def check_packages(find_spec: Callable[[str], Any] = importlib.util.find_spec) -> list[Check]:
    checks: list[Check] = []
    missing_req = [pip_name for mod, pip_name in REQUIRED_PACKAGES if find_spec(mod) is None]
    if missing_req:
        checks.append(
            Check(
                "packages",
                "FAIL",
                f"Missing required package(s): {', '.join(missing_req)}",
                "pip install -r requirements.txt",
            )
        )
    else:
        checks.append(Check("packages", "OK", "All required Python packages installed"))

    for mod, pip_name, purpose in OPTIONAL_PACKAGES:
        if find_spec(mod) is None:
            checks.append(
                Check(
                    f"pkg:{mod}",
                    "WARN",
                    f"Optional package '{mod}' not installed ({purpose} disabled)",
                    f"pip install '{pip_name}'",
                )
            )
        else:
            checks.append(Check(f"pkg:{mod}", "OK", f"{mod} available ({purpose})"))
    return checks


def check_config() -> Check:
    path = get_config_path()
    if not path.exists():
        return Check(
            "config",
            "INFO",
            f"No saved config yet at {path} (will onboard on first Hub launch)",
            "uvicorn hub:app --host 127.0.0.1 --port 42069",
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Config root must be a JSON object")
        onboarded = bool(data.get("onboarded", False))
        return Check("config", "OK", f"Loaded {path} (onboarded={onboarded})")
    except (OSError, ValueError) as exc:
        return Check("config", "WARN", f"Unreadable config at {path}: {exc}", f"rm {path}")


def check_storage(directory: Path | None = None) -> Check:
    target = directory or Path.cwd()
    try:
        fd, tmp = tempfile.mkstemp(prefix=".mycelium-doctor-", dir=str(target))
        os.close(fd)
        os.unlink(tmp)
        return Check("storage", "OK", f"SQLite directory writable: {target}")
    except OSError as exc:
        return Check("storage", "FAIL", f"Directory not writable ({target}): {exc}", f"chmod u+w {target}")


def _check_embeddings(
    *,
    base: str,
    embed_model: str,
    get: Callable[[str, float], tuple[int, dict[str, Any]]],
    post: Callable[[str, dict[str, Any], float], tuple[int, dict[str, Any]]],
) -> list[Check]:
    checks: list[Check] = []
    try:
        _, tags = get(f"{base}/api/tags", 4.0)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        checks.append(Check("embeddings", "WARN", f"Ollama unreachable at {base}: {exc}", "ollama serve"))
        return checks

    installed = sorted(
        {
            item.get("name") or item.get("model")
            for item in tags.get("models", [])
            if isinstance(item, dict) and (item.get("name") or item.get("model"))
        }
    )
    installed_norm = {_normalize_model(m) for m in installed}
    if _normalize_model(embed_model) not in installed_norm:
        checks.append(
            Check(
                "embeddings",
                "WARN",
                f"Embedding model '{embed_model}' not installed (ordvec semantic recall inactive; lexical recall still works)",
                f"ollama pull {embed_model}",
            )
        )
        return checks

    try:
        _, res = post(f"{base}/api/embed", {"model": embed_model, "input": ["mycelium probe"]}, 6.0)
        vecs = res.get("embeddings") or []
        dim = len(vecs[0]) if vecs and isinstance(vecs[0], list) else 0
        if dim > 0:
            checks.append(Check("embeddings", "OK", f"{embed_model} ready ({dim}d vectors)"))
        else:
            checks.append(Check("embeddings", "WARN", f"{embed_model} returned empty embeddings", f"ollama pull {embed_model}"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        checks.append(Check("embeddings", "WARN", f"Embedding probe failed: {exc}", f"ollama pull {embed_model}"))
    return checks


def _check_openai_compatible(
    *,
    host: str,
    model: str,
    embed_model: str,
    get: Callable[[str, float], tuple[int, dict[str, Any]]],
    post: Callable[[str, dict[str, Any], float], tuple[int, dict[str, Any]]],
    probe_chat: bool,
) -> list[Check]:
    checks: list[Check] = []
    base = host.rstrip("/")
    v1 = base if base.endswith("/v1") else f"{base}/v1"
    try:
        _, listed = get(f"{v1}/models", 4.0)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        checks.append(
            Check("openai", "FAIL", f"OpenAI-compatible server unreachable at {base}: {exc}", "Start llama-server on this host")
        )
        return checks

    installed = sorted(
        {
            item.get("id") or item.get("model") or item.get("name")
            for item in listed.get("data", [])
            if isinstance(item, dict) and (item.get("id") or item.get("model") or item.get("name"))
        }
    )
    checks.append(Check("openai", "OK", f"Reachable at {base} ({len(installed)} model(s) available)"))

    installed_norm = {_normalize_model(m) for m in installed}
    if not model:
        checks.append(_no_model_check())
    elif _normalize_model(model) not in installed_norm:
        checks.append(
            Check("chat_model", "FAIL", f"Configured chat model '{model}' is not served", f"Start the server with model '{model}'")
        )
    elif probe_chat:
        t0 = time.monotonic()
        try:
            _, res = post(
                f"{v1}/chat/completions",
                {
                    "model": model,
                    "messages": [{"role": "user", "content": "Reply with the single word: ok"}],
                    "stream": False,
                    "temperature": 0.0,
                    "max_tokens": 64,
                    "chat_template_kwargs": {"enable_thinking": False},
                },
                60.0,
            )
            dt = (time.monotonic() - t0) * 1000
            choices = res.get("choices") or []
            message = (choices[0].get("message") or {}) if choices else {}
            reply = (message.get("content") or "").strip()
            if reply:
                checks.append(Check("chat_model", "OK", f"{model} responded in {dt:.0f} ms"))
            else:
                checks.append(
                    Check(
                        "chat_model",
                        "WARN",
                        f"{model} returned an empty probe reply ({dt:.0f} ms)",
                        "Check reasoning mode (think: false) or raise the server token limit.",
                    )
                )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            checks.append(Check("chat_model", "FAIL", f"{model} probe failed: {exc}", f"Check the server hosting {model}"))
    else:
        checks.append(Check("chat_model", "OK", f"{model} is served"))

    embed_base = resolve_embed_host(host).rstrip("/")
    checks.extend(
        _check_embeddings(base=embed_base, embed_model=embed_model, get=get, post=post)
    )
    return checks


def _no_model_check() -> Check:
    # Mycelium ships no model; until one is chosen there is nothing to probe.
    return Check(
        "chat_model", "FAIL", "No chat model chosen yet",
        "Open the Hub to choose a default model, or set MYCELIUM_DEFAULT_MODEL",
    )


def check_ollama(
    *,
    host: str,
    model: str,
    embed_model: str,
    get: Callable[[str, float], tuple[int, dict[str, Any]]] = _default_get,
    post: Callable[[str, dict[str, Any], float], tuple[int, dict[str, Any]]] = _default_post,
    probe_chat: bool = True,
    backend: str = "ollama",
) -> list[Check]:
    if normalize_backend(backend) == "openai":
        return _check_openai_compatible(
            host=host,
            model=model,
            embed_model=embed_model,
            get=get,
            post=post,
            probe_chat=probe_chat,
        )

    checks: list[Check] = []
    base = host.rstrip("/")
    try:
        _, tags = get(f"{base}/api/tags", 4.0)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        checks.append(Check("ollama", "FAIL", f"Ollama unreachable at {base}: {exc}", "ollama serve"))
        return checks

    installed = sorted(
        {
            item.get("name") or item.get("model")
            for item in tags.get("models", [])
            if isinstance(item, dict) and (item.get("name") or item.get("model"))
        }
    )
    checks.append(Check("ollama", "OK", f"Reachable at {base} ({len(installed)} model(s) installed)"))

    installed_norm = {_normalize_model(m) for m in installed}
    if not model:
        checks.append(_no_model_check())
    elif _normalize_model(model) not in installed_norm:
        checks.append(
            Check(
                "chat_model",
                "FAIL",
                f"Configured chat model '{model}' is not pulled",
                f"ollama pull {model}",
            )
        )
    elif probe_chat:
        t0 = time.monotonic()
        try:
            _, res = post(
                f"{base}/api/generate",
                {
                    "model": model,
                    "prompt": "Reply with the single word: ok",
                    "stream": False,
                    "think": False,
                    "options": {"num_predict": 8, "temperature": 0.0},
                },
                15.0,
            )
            dt = (time.monotonic() - t0) * 1000
            reply = (res.get("response") or "").strip()
            if reply:
                checks.append(Check("chat_model", "OK", f"{model} responded in {dt:.0f} ms"))
            else:
                checks.append(
                    Check(
                        "chat_model",
                        "WARN",
                        f"{model} returned an empty probe reply ({dt:.0f} ms)",
                        "Verify think: false is enabled for reasoning models in Hub Setup.",
                    )
                )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            checks.append(Check("chat_model", "FAIL", f"{model} probe failed: {exc}", f"ollama run {model}"))
    else:
        checks.append(Check("chat_model", "OK", f"{model} is installed"))

    embed_base = resolve_embed_host(host).rstrip("/")
    checks.extend(
        _check_embeddings(base=embed_base, embed_model=embed_model, get=get, post=post)
    )
    return checks


def run_doctor(
    *,
    host: str | None = None,
    get: Callable[[str, float], tuple[int, dict[str, Any]]] | None = None,
    post: Callable[[str, dict[str, Any], float], tuple[int, dict[str, Any]]] | None = None,
    find_spec: Callable[[str], Any] | None = None,
    probe_chat: bool = True,
    storage_dir: Path | None = None,
    backend: str | None = None,
) -> list[Check]:
    cfg = load_config()
    resolved_host = (
        (host or "").strip()
        or os.environ.get("OLLAMA_HOST", "").strip()
        or cfg.get("ollama_host")
        or DEFAULT_OLLAMA_HOST
    )
    core_model = resolve_model_settings("core")[0]
    embed_model = os.environ.get("MYCELIUM_EMBED_MODEL", "").strip() or DEFAULT_EMBED_MODEL

    get_fn = get or _default_get
    post_fn = post or _default_post
    spec_fn = find_spec or importlib.util.find_spec

    checks: list[Check] = [check_python()]
    checks.extend(check_packages(find_spec=spec_fn))
    checks.append(check_config())
    checks.append(check_storage(storage_dir))
    checks.extend(
        check_ollama(
            host=resolved_host,
            model=core_model,
            embed_model=embed_model,
            get=get_fn,
            post=post_fn,
            probe_chat=probe_chat,
            backend=normalize_backend(backend) if backend else resolve_llm_backend(),
        )
    )
    return checks


def doctor_report(**kwargs: Any) -> dict[str, Any]:
    checks = run_doctor(**kwargs)
    has_fail = any(c.status == "FAIL" for c in checks)
    has_warn = any(c.status == "WARN" for c in checks)
    return {
        "ok": not has_fail,
        "status": "FAIL" if has_fail else ("WARN" if has_warn else "OK"),
        "checks": [asdict(c) for c in checks],
    }


def render_report(checks: list[Check]) -> str:
    lines = ["Mycelium Substrate Doctor", "-------------------------"]
    for c in checks:
        lines.append(f"[{c.status:<4}] {c.name:<12} {c.detail}")
        if c.fix and c.status in ("WARN", "FAIL"):
            lines.append(f"       fix: {c.fix}")
    return "\n".join(lines)


def main() -> int:
    probe = "--no-probe" not in sys.argv[1:]
    checks = run_doctor(probe_chat=probe)
    print(render_report(checks))
    return 1 if any(c.status == "FAIL" for c in checks) else 0


if __name__ == "__main__":
    raise SystemExit(main())
