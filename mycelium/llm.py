import json
import urllib.request
import urllib.error
from typing import Optional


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


class OllamaInterface:
    """Connects Mycelium to a local Ollama instance."""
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

    def generate(
        self, prompt: str, temperature: float = 0.7, *, response_schema: dict | None = None
    ) -> Optional[str]:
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
        
        req = urllib.request.Request(
            self.api_url, 
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'}
        )
        
        try:
            with urllib.request.urlopen(req, timeout=120) as response:
                result = json.loads(response.read().decode('utf-8'))
                return result.get("response", "").strip()
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"[OllamaInterface] Error connecting to {self.host}: {e}")
            return None
