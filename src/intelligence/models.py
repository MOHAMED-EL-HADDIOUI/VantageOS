"""LLM provider abstraction (provider-neutral, env-configured).

:class:`LLMProvider` exposes chat completion with structured JSON support,
timeouts, retries, and token/cost accounting. :class:`MockLLMProvider` is
deterministic and offline. :class:`OpenAICompatibleProvider` speaks the
OpenAI chat-completions dialect over stdlib ``urllib`` so the runtime keeps
zero hard dependencies.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from src.core.config import Settings
from src.core.errors import ProviderError

logger = logging.getLogger(__name__)


@dataclass
class LLMResult:
    text: str = ""
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    model: str = ""
    latency_ms: float = 0.0


class LLMProvider(ABC):
    name = "base"

    @abstractmethod
    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        timeout: float = 30.0,
        max_retries: int = 1,
    ) -> LLMResult: ...

    def describe(self) -> dict[str, str]:
        return {"provider": self.name}


class MockLLMProvider(LLMProvider):
    """Deterministic offline provider for demos, CI, and tests."""

    name = "mock"

    def __init__(self, model: str = "mock-1") -> None:
        self.model = model

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        timeout: float = 30.0,
        max_retries: int = 1,
    ) -> LLMResult:
        last_user = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                last_user = message.get("content", "")
                break
        text = f"mock-analysis: {last_user[:200]}"
        if json_mode:
            text = json.dumps({"analysis": text, "confidence": 0.5})
        return LLMResult(
            text=text,
            tokens_in=sum(len(m.get("content", "")) for m in messages) // 4,
            tokens_out=len(text) // 4,
            model=self.model,
        )


class OpenAICompatibleProvider(LLMProvider):
    """Any OpenAI-dialect ``/chat/completions`` endpoint (vLLM, llama.cpp…)."""

    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        cost_per_1k: float = 0.0,
    ) -> None:
        if not base_url:
            raise ProviderError("base_url is required for openai_compatible provider")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.cost_per_1k = cost_per_1k

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = False,
        timeout: float = 30.0,
        max_retries: int = 1,
    ) -> LLMResult:
        import asyncio

        payload: dict[str, Any] = {"model": self.model, "messages": messages}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        body = json.dumps(payload).encode()
        url = self.base_url + "/chat/completions"

        def _post() -> dict[str, Any]:
            request = urllib.request.Request(url, data=body, headers=self._headers(), method="POST")
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    return json.loads(response.read().decode())
            except Exception as exc:
                raise ProviderError(f"LLM request failed: {exc}") from exc

        start = time.monotonic()
        last_error: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                data = await asyncio.to_thread(_post)
                break
            except ProviderError as exc:
                last_error = exc
                if attempt >= max_retries:
                    raise
                await asyncio.sleep(0.5 * (attempt + 1))
        else:  # pragma: no cover - loop always breaks or raises
            raise ProviderError(f"LLM request failed: {last_error}")
        latency_ms = (time.monotonic() - start) * 1000.0
        try:
            choice = data["choices"][0]["message"]
            usage = data.get("usage", {})
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(f"Malformed LLM response: {exc}") from exc
        return LLMResult(
            text=str(choice.get("content") or ""),
            tool_calls=list(choice.get("tool_calls") or []),
            tokens_in=int(usage.get("prompt_tokens", 0)),
            tokens_out=int(usage.get("completion_tokens", 0)),
            model=self.model,
            latency_ms=latency_ms,
        )


def llm_provider_from_settings(settings: Settings) -> LLMProvider:
    """Factory — never fails startup when credentials are absent (mock fallback)."""
    if settings.llm_provider == "openai_compatible":
        if not settings.llm_base_url:
            logger.warning("LLM base URL missing; falling back to mock provider")
            return MockLLMProvider(model=settings.llm_model)
        return OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.api_key,
        )
    return MockLLMProvider(model=settings.llm_model)
