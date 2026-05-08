from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class LocalProvider:
    def complete(self, messages: list[ChatMessage]) -> str:
        raise NotImplementedError


class OllamaProvider(LocalProvider):
    def __init__(self, model: str, base_url: str = "http://localhost:11434") -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")

    def complete(self, messages: list[ChatMessage]) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
        }
        data = post_json(f"{self.base_url}/api/chat", payload)
        try:
            return str(data["message"]["content"])
        except KeyError as error:
            raise ProviderError(f"Ollama response did not contain message.content: {data}") from error


class OpenAICompatibleProvider(LocalProvider):
    def __init__(self, model: str, base_url: str = "http://localhost:1234/v1") -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")

    def complete(self, messages: list[ChatMessage]) -> str:
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
        }
        data = post_json(f"{self.base_url}/chat/completions", payload)
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError) as error:
            raise ProviderError(f"OpenAI-compatible response did not contain choices[0].message.content: {data}") from error


def build_provider(provider: str, model: str, base_url: str | None = None) -> LocalProvider:
    normalized = provider.lower()
    if normalized == "ollama":
        return OllamaProvider(model=model, base_url=base_url or "http://localhost:11434")
    if normalized in {"lm-studio", "openai-compatible"}:
        return OpenAICompatibleProvider(model=model, base_url=base_url or "http://localhost:1234/v1")
    raise ProviderError(f"Unknown provider: {provider}")


def post_json(url: str, payload: dict[str, object], timeout: int = 120) -> dict[str, object]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.URLError as error:
        raise ProviderError(f"Could not connect to local model server at {url}: {error}") from error
    except json.JSONDecodeError as error:
        raise ProviderError(f"Local model server returned invalid JSON from {url}") from error
