from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass

from .errors import CodeMemoryError


class ProviderError(CodeMemoryError):
    pass


@dataclass(frozen=True)
class ChatMessage:
    role: str
    content: str


class LocalProvider:
    def complete(self, messages: list[ChatMessage]) -> str:
        raise NotImplementedError


class OllamaProvider(LocalProvider):
    def __init__(self, model: str, base_url: str = "http://localhost:11434", api_key: str | None = None) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def complete(self, messages: list[ChatMessage]) -> str:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
        }
        data = post_json(f"{self.base_url}/api/chat", payload, api_key=self.api_key, provider_name="Ollama")
        try:
            return str(data["message"]["content"])
        except KeyError as error:
            raise ProviderError(f"Ollama response did not contain message.content: {data}") from error


class OpenAICompatibleProvider(LocalProvider):
    def __init__(self, model: str, base_url: str = "http://localhost:1234/v1", api_key: str | None = None) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    def complete(self, messages: list[ChatMessage]) -> str:
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [{"role": message.role, "content": message.content} for message in messages],
        }
        data = post_json(f"{self.base_url}/chat/completions", payload, api_key=self.api_key, provider_name="LM Studio")
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError) as error:
            raise ProviderError(f"OpenAI-compatible response did not contain choices[0].message.content: {data}") from error


def build_provider(provider: str, model: str, base_url: str | None = None, api_key: str | None = None) -> LocalProvider:
    normalized = provider.lower()
    resolved_api_key = api_key or os.getenv("CODE_MEMORY_API_KEY")
    if normalized == "ollama":
        return OllamaProvider(model=model, base_url=base_url or "http://localhost:11434", api_key=resolved_api_key)
    if normalized in {"lm-studio", "openai-compatible"}:
        resolved_api_key = resolved_api_key or os.getenv("LM_STUDIO_API_KEY")
        return OpenAICompatibleProvider(model=model, base_url=base_url or "http://localhost:1234/v1", api_key=resolved_api_key)
    raise ProviderError(f"Unknown provider: {provider}", "Use --provider ollama, lm-studio, or openai-compatible.")


def post_json(
    url: str,
    payload: dict[str, object],
    timeout: int = 120,
    api_key: str | None = None,
    provider_name: str = "Local model server",
) -> dict[str, object]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace").strip()
        if error.code in {401, 403}:
            raise ProviderError(
                f"{provider_name} rejected the request with HTTP {error.code}.",
                "Authentication is enabled. Pass --api-key <key>, or set LM_STUDIO_API_KEY/CODE_MEMORY_API_KEY.",
            ) from error
        if error.code == 404:
            raise ProviderError(
                f"{provider_name} endpoint was not found at {url}.",
                "Check --provider and --base-url. LM Studio usually uses http://localhost:1234/v1.",
            ) from error
        detail = f" Response: {body}" if body else ""
        raise ProviderError(
            f"{provider_name} returned HTTP {error.code}.{detail}",
            "Check that the server is running, the model name is loaded, and the base URL is correct.",
        ) from error
    except urllib.error.URLError as error:
        raise ProviderError(
            f"Could not connect to {provider_name} at {url}.",
            "Start the local model server, or pass the correct --base-url.",
        ) from error
    except json.JSONDecodeError as error:
        raise ProviderError(
            f"{provider_name} returned invalid JSON from {url}.",
            "Check that the endpoint is an Ollama chat endpoint or OpenAI-compatible chat completions endpoint.",
        ) from error
