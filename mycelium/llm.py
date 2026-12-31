import json
import re
import urllib.request
import urllib.error
from typing import Any, Optional, Sequence

from .config import KEEP, NO_MODEL_MESSAGE
from .generation import DEFAULT_TOP_LOGPROBS, GenerationResult, parse_ollama_logprobs


def offline_reply(llm, default: str = "[System] LLM offline.") -> str:
    """The reply for a failed model call: say so plainly when the cause is that no model was chosen."""
    return f"[System] {NO_MODEL_MESSAGE}" if not getattr(llm, "model", "?") else default


# (host, model) -> whether Ollama lists "thinking" among the model's capabilities (P10-07 inventory).
_REASONING_CACHE: dict[tuple[str, str], bool | None] = {}
_INLINE_THINK = re.compile(r"^\s*<think>(.*?)</think>\s*", re.S)


def ollama_reasoning_supported(host: str, model: str, timeout: float = 3.0) -> bool | None:
    """True or False from /api/show capabilities, cached per model; None when Ollama cannot say.

    The 2026-12-19 inventory found exactly the models listing "thinking" accept ``think``; the others answer
    ``think: true`` with HTTP 400.
    """
    if not model:
        return None
    key = (host.rstrip("/"), model)
    if key in _REASONING_CACHE:
        return _REASONING_CACHE[key]
    req = urllib.request.Request(
        f"{key[0]}/api/show", data=json.dumps({"model": model}).encode(), headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            caps = json.loads(response.read().decode("utf-8")).get("capabilities")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None  # not cached: a later call may reach Ollama
    supported = "thinking" in caps if isinstance(caps, list) else None
    _REASONING_CACHE[key] = supported
    return supported


def strip_inline_reasoning(text: str) -> tuple[str, str]:
    """Remove a leading ``<think>...</think>`` block some templates leave in the reply; returns (reply, removed)."""
    match = _INLINE_THINK.match(text)
    if not match:
        return text, ""
    return text[match.end():], match.group(1)


def _no_model(client) -> GenerationResult:
    """Refuse before any request: Mycelium ships no model, so an empty name means none was chosen."""
    client.last_error = NO_MODEL_MESSAGE
    return GenerationResult(text=None, backend=client.backend, model="", error=NO_MODEL_MESSAGE)


def list_ollama_models(
    host: str = "http://127.0.0.1:11434", timeout: float = 3.0
) -> tuple[bool, list[str], str | None]:
    """Query ``GET /api/tags`` on a local Ollama instance.

    Returns ``(ok, sorted_model_names, error_message)``. A model Ollama lists as unable to write, such as the one
    semantic recall uses, is left out: whoever picked it to talk with would never get a reply.
    """
    url = f"{host.rstrip('/')}/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return False, [], str(exc)

    models: list[str] = []
    for item in payload.get("models", []):
        if isinstance(item, dict):
            name = item.get("name") or item.get("model")
            can = item.get("capabilities")
            if isinstance(name, str) and name.strip() and (not can or "completion" in can):
                models.append(name.strip())
    return True, sorted(dict.fromkeys(models)), None


def _openai_v1(host: str) -> str:
    """Return the ``/v1`` API base for an OpenAI-compatible host."""
    base = host.strip().rstrip("/")
    return base if base.endswith("/v1") else f"{base}/v1"


def list_openai_models(
    host: str = "http://127.0.0.1:8080", timeout: float = 3.0
) -> tuple[bool, list[str], str | None]:
    """Query ``GET /v1/models`` on an OpenAI-compatible server (for example llama.cpp's llama-server).

    Returns ``(ok, sorted_model_names, error_message)``.
    """
    url = f"{_openai_v1(host)}/models"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return False, [], str(exc)

    models: list[str] = []
    for item in payload.get("data", []):
        if isinstance(item, dict):
            name = item.get("id") or item.get("model") or item.get("name")
            if isinstance(name, str) and name.strip():
                models.append(name.strip())
    return True, sorted(dict.fromkeys(models)), None


def list_models(
    host: str, backend: str = "ollama", timeout: float = 3.0
) -> tuple[bool, list[str], str | None]:
    """List models on either an Ollama or an OpenAI-compatible backend."""
    if normalize_backend(backend) == "openai":
        return list_openai_models(host, timeout=timeout)
    return list_ollama_models(host, timeout=timeout)


def normalize_backend(backend: str | None) -> str:
    """Normalize backend names to ``"ollama"`` or ``"openai"``."""
    value = (backend or "").strip().lower().replace("_", "-")
    if value in {"openai", "openai-compatible", "llamacpp", "llama-cpp", "v1"}:
        return "openai"
    return "ollama"


class OllamaInterface:
    """Connects Mycelium to a local Ollama instance."""
    backend = "ollama"

    def __init__(
        self,
        model: str = "",
        host: str = "http://127.0.0.1:11434",
        *,
        think: bool | None = None,
    ):
        self.model = model
        self.host = host.rstrip("/")
        self.api_url = f"{self.host}/api/generate"
        self.think = think
        self.last_error: str | None = None

    def set_model(self, model: str, *, think: Any = KEEP, host: str | None = None) -> None:
        """Switch the active model in place; ``think`` True, False or None (model decides) replaces the setting."""
        clean = model.strip()
        if not clean:
            raise ValueError("Model name must not be empty.")
        self.model = clean
        if think is not KEEP:
            self.think = think
        if host is not None and host.strip():
            self.host = host.strip().rstrip("/")
            self.api_url = f"{self.host}/api/generate"

    def list_models(self, timeout: float = 3.0) -> tuple[bool, list[str], str | None]:
        return list_ollama_models(self.host, timeout=timeout)

    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        *,
        response_schema: dict | None = None,
        images: Sequence[str] | None = None,
    ) -> Optional[str]:
        return self.generate_detailed(
            prompt, temperature, response_schema=response_schema, images=images
        ).text

    def generate_detailed(
        self,
        prompt: str,
        temperature: float = 0.7,
        *,
        response_schema: dict | None = None,
        images: Sequence[str] | None = None,
        logprobs: bool = False,
        top_logprobs: int = DEFAULT_TOP_LOGPROBS,
        max_tokens: int | None = None,
        seed: int | None = None,
    ) -> GenerationResult:
        """Generate and report what was sent and what came back (P10-00); ``text`` is ``None`` on failure."""
        self.last_error = None
        if not self.model:
            return _no_model(self)
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature
            }
        }
        if max_tokens is not None:
            payload["options"]["num_predict"] = int(max_tokens)
        if seed is not None:
            payload["options"]["seed"] = int(seed)
        # Logprobs are read-only: same seed, same text with or without them (probe 2026-12-18).
        if logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = max(0, int(top_logprobs))
        sent = dict(payload["options"])
        supported = self.reasoning_supported()
        skipped: list[str] = []
        if self.think is not None:
            if supported is False:
                # No reasoning mode: "on" cannot be honoured (Ollama answers 400), "off" is already true.
                if self.think is not False:
                    skipped.append("think")
            else:
                payload["think"] = self.think
        if response_schema is not None:
            payload["format"] = response_schema
        if images:
            payload["images"] = [
                img.split(",", 1)[1] if img.startswith("data:") and "," in img else img
                for img in images
            ]

        def failed() -> GenerationResult:
            return GenerationResult(
                text=None, backend=self.backend, model=self.model, sent=sent, error=self.last_error,
                think_asked=self.think, think_sent=payload.get("think"),
                reasoning_supported=supported, skipped=tuple(skipped),
            )

        result: dict | None = None
        for _ in range(2):
            req = urllib.request.Request(
                self.api_url,
                data=json.dumps(payload).encode('utf-8'),
                headers={'Content-Type': 'application/json'}
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as response:
                    result = json.loads(response.read().decode('utf-8'))
                break
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = e.read().decode("utf-8", errors="replace").strip()
                except OSError:
                    pass
                self.last_error = detail or str(e)
                if e.code == 400 and "think" in payload and "does not support thinking" in self.last_error:
                    # Capabilities were unknown and the model has no reasoning mode: learn it, drop the field.
                    _REASONING_CACHE[(self.host, self.model)] = supported = False
                    if payload.pop("think") is not False:
                        skipped.append("think")
                    self.last_error = None
                    continue
                print(f"[OllamaInterface] HTTP {e.code} from {self.host}: {self.last_error}")
                return failed()
            except (urllib.error.URLError, TimeoutError) as e:
                self.last_error = str(e)
                print(f"[OllamaInterface] Error connecting to {self.host}: {e}")
                return failed()
        if result is None:
            return failed()

        text, leaked = strip_inline_reasoning(str(result.get("response", "")))
        parsed = parse_ollama_logprobs(result.get("logprobs")) if logprobs else None
        duration = result.get("total_duration")
        if logprobs and "logprobs" not in result:
            # An older Ollama that ignores the flag returns no array: say so rather than imply "no signal".
            skipped.insert(0, "logprobs")
        return GenerationResult(
            text=text.strip(),
            backend=self.backend,
            model=self.model,
            sent=sent,
            done_reason=result.get("done_reason"),
            prompt_tokens=result.get("prompt_eval_count"),
            eval_tokens=result.get("eval_count"),
            duration_ms=duration / 1e6 if isinstance(duration, (int, float)) else None,
            logprobs=parsed,
            skipped=tuple(skipped),
            think_asked=self.think,
            think_sent=payload.get("think"),
            reasoning_chars=len(result.get("thinking") or "") + len(leaked),
            reasoning_supported=supported,
            reasoning_leaked=bool(leaked),
        )

    def reasoning_supported(self) -> bool | None:
        """Whether the model has a reasoning mode, from Ollama's /api/show capabilities; None if unknown."""
        return ollama_reasoning_supported(self.host, self.model)


class OpenAIInterface:
    """Connects Mycelium to an OpenAI-compatible server (for example llama.cpp's llama-server).

    The host is the server root, for example ``http://127.0.0.1:8080``.
    """

    backend = "openai"

    def __init__(
        self,
        model: str = "",
        host: str = "http://127.0.0.1:8080",
        *,
        think: bool | None = None,
        timeout: float = 300.0,
    ):
        self.model = model
        self.host = host.rstrip("/")
        self.api_base = _openai_v1(self.host)
        self.api_url = f"{self.api_base}/chat/completions"
        self.think = think
        self.timeout = timeout
        self.last_error: str | None = None

    def set_model(self, model: str, *, think: Any = KEEP, host: str | None = None) -> None:
        """Switch the active model in place; ``think`` True, False or None (model decides) replaces the setting."""
        clean = model.strip()
        if not clean:
            raise ValueError("Model name must not be empty.")
        self.model = clean
        if think is not KEEP:
            self.think = think
        if host is not None and host.strip():
            self.host = host.strip().rstrip("/")
            self.api_base = _openai_v1(self.host)
            self.api_url = f"{self.api_base}/chat/completions"

    def list_models(self, timeout: float = 3.0) -> tuple[bool, list[str], str | None]:
        return list_openai_models(self.host, timeout=timeout)

    def reasoning_supported(self) -> bool | None:
        # llama-server does not report capabilities; enable_thinking only reaches templates that read it.
        return None

    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        *,
        response_schema: dict | None = None,
        images: Sequence[str] | None = None,
    ) -> Optional[str]:
        return self.generate_detailed(
            prompt, temperature, response_schema=response_schema, images=images
        ).text

    def generate_detailed(
        self,
        prompt: str,
        temperature: float = 0.7,
        *,
        response_schema: dict | None = None,
        images: Sequence[str] | None = None,
        logprobs: bool = False,
        top_logprobs: int = DEFAULT_TOP_LOGPROBS,
        max_tokens: int | None = None,
        seed: int | None = None,
    ) -> GenerationResult:
        """Generate and report what was sent (P10-00).

        Logprobs are an Ollama-only channel (Q-F, 2026-12-18): a request for them here is not sent
        and is listed in ``skipped``, so the receipt shows the gap instead of hiding it.
        """
        self.last_error = None
        if not self.model:
            return _no_model(self)
        skipped = ("logprobs",) if logprobs else ()
        content: str | list[dict] = prompt
        if images:
            parts: list[dict] = [{"type": "text", "text": prompt}]
            for img in images:
                url = img if img.startswith("data:") else f"data:image/jpeg;base64,{img}"
                parts.append({"type": "image_url", "image_url": {"url": url}})
            content = parts

        payload: dict = {
            "model": self.model,
            "messages": [{"role": "user", "content": content}],
            "stream": False,
            "temperature": temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = int(max_tokens)
        if seed is not None:
            payload["seed"] = int(seed)
        if self.think is not None:
            # llama-server passes this to the chat template (Qwen: reasoning on/off).
            payload["chat_template_kwargs"] = {"enable_thinking": bool(self.think)}
        if response_schema is not None:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "response",
                    "schema": response_schema,
                    "strict": False,
                },
            }

        req = urllib.request.Request(
            self.api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )

        sent = {k: payload[k] for k in ("temperature", "max_tokens", "seed") if k in payload}
        # Only templates that read enable_thinking (Qwen's) obey it; the receipt can only say it was sent.
        think_sent = bool(self.think) if self.think is not None else None

        def failed() -> GenerationResult:
            return GenerationResult(
                text=None, backend=self.backend, model=self.model, sent=sent,
                skipped=skipped, error=self.last_error,
                think_asked=self.think, think_sent=think_sent,
            )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace").strip()
            except OSError:
                pass
            self.last_error = detail or str(e)
            print(f"[OpenAIInterface] HTTP {e.code} from {self.host}: {self.last_error}")
            return failed()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            self.last_error = str(e)
            print(f"[OpenAIInterface] Error connecting to {self.host}: {e}")
            return failed()

        choices = result.get("choices") or []
        if not choices:
            self.last_error = "Server returned no choices."
            return failed()
        message = choices[0].get("message") or {}
        usage = result.get("usage") or {}
        return GenerationResult(
            text=str(message.get("content") or "").strip(),
            backend=self.backend,
            model=self.model,
            sent=sent,
            done_reason=choices[0].get("finish_reason"),
            prompt_tokens=usage.get("prompt_tokens"),
            eval_tokens=usage.get("completion_tokens"),
            skipped=skipped,
            think_asked=self.think,
            think_sent=think_sent,
            reasoning_chars=len(message.get("reasoning_content") or ""),
        )


def create_llm(
    model: str,
    host: str,
    think: bool | None = None,
    *,
    backend: str = "ollama",
) -> OllamaInterface | OpenAIInterface:
    """Build the chat client for the configured backend."""
    if normalize_backend(backend) == "openai":
        return OpenAIInterface(model=model, host=host, think=think)
    return OllamaInterface(model=model, host=host, think=think)
