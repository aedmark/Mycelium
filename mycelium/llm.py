import json
import urllib.request
import urllib.error
from typing import Optional, Sequence


def list_ollama_models(
    host: str = "http://127.0.0.1:11434", timeout: float = 3.0
) -> tuple[bool, list[str], str | None]:
    """Query ``GET /api/tags`` on a local Ollama instance.

    Returns ``(ok, sorted_model_names, error_message)``.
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
            if isinstance(name, str) and name.strip():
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
        model: str = "mistral-nemo:latest",
        host: str = "http://127.0.0.1:11434",
        *,
        think: bool | None = None,
    ):
        self.model = model
        self.host = host.rstrip("/")
        self.api_url = f"{self.host}/api/generate"
        self.think = think
        self.last_error: str | None = None

    def set_model(self, model: str, *, think: bool | None = None, host: str | None = None) -> None:
        """Switch the active model (and optionally thinking mode or host) in place."""
        clean = model.strip()
        if not clean:
            raise ValueError("Model name must not be empty.")
        self.model = clean
        if think is not None:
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
        self.last_error = None
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature
            }
        }
        if self.think is not None:
            payload["think"] = self.think
        if response_schema is not None:
            payload["format"] = response_schema
        if images:
            payload["images"] = [
                img.split(",", 1)[1] if img.startswith("data:") and "," in img else img
                for img in images
            ]
        
        req = urllib.request.Request(
            self.api_url, 
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                result = json.loads(response.read().decode('utf-8'))
                return result.get("response", "").strip()
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace").strip()
            except OSError:
                pass
            self.last_error = detail or str(e)
            print(f"[OllamaInterface] HTTP {e.code} from {self.host}: {self.last_error}")
            return None
        except (urllib.error.URLError, TimeoutError) as e:
            self.last_error = str(e)
            print(f"[OllamaInterface] Error connecting to {self.host}: {e}")
            return None


class OpenAIInterface:
    """Connects Mycelium to an OpenAI-compatible server (for example llama.cpp's llama-server).

    The host is the server root, for example ``http://127.0.0.1:8080``.
    """

    backend = "openai"

    def __init__(
        self,
        model: str = "qwen4",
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

    def set_model(self, model: str, *, think: bool | None = None, host: str | None = None) -> None:
        """Switch the active model (and optionally thinking mode or host) in place."""
        clean = model.strip()
        if not clean:
            raise ValueError("Model name must not be empty.")
        self.model = clean
        if think is not None:
            self.think = think
        if host is not None and host.strip():
            self.host = host.strip().rstrip("/")
            self.api_base = _openai_v1(self.host)
            self.api_url = f"{self.api_base}/chat/completions"

    def list_models(self, timeout: float = 3.0) -> tuple[bool, list[str], str | None]:
        return list_openai_models(self.host, timeout=timeout)

    def generate(
        self,
        prompt: str,
        temperature: float = 0.7,
        *,
        response_schema: dict | None = None,
        images: Sequence[str] | None = None,
    ) -> Optional[str]:
        self.last_error = None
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

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
            choices = result.get("choices") or []
            if not choices:
                self.last_error = "Server returned no choices."
                return None
            message = choices[0].get("message") or {}
            return str(message.get("content") or "").strip()
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", errors="replace").strip()
            except OSError:
                pass
            self.last_error = detail or str(e)
            print(f"[OpenAIInterface] HTTP {e.code} from {self.host}: {self.last_error}")
            return None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            self.last_error = str(e)
            print(f"[OpenAIInterface] Error connecting to {self.host}: {e}")
            return None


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
