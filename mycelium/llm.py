import json
import urllib.request
import urllib.error
from typing import Optional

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
        self.host = host
        self.api_url = f"{self.host}/api/generate"
        self.think = think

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
