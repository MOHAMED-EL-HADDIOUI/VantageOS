"""Speech provider stack: STT behind one interface.

* :class:`LocalSpeechProvider` — real pass-through for already-transcribed
  text; raw audio bytes without an acoustic model raise an explicit error
  instead of a fake transcript.
* :class:`MockSpeechProvider` — deterministic offline transcripts for
  demos, CI, and tests (provenance ``"mock"``).
* :class:`OpenAICompatibleSpeechProvider` — HTTP transcription endpoint.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from src.core.config import Settings
from src.core.errors import ProviderError

logger = logging.getLogger(__name__)

AudioInput = str | bytes


@dataclass
class Transcript:
    text: str
    language: str = "en-US"
    confidence: float = 1.0
    provider: str = "local"
    metadata: dict[str, Any] = field(default_factory=dict)


class SpeechProvider(ABC):
    name = "base"

    @abstractmethod
    async def transcribe(self, audio: AudioInput, timeout: float = 30.0) -> Transcript: ...


class LocalSpeechProvider(SpeechProvider):
    """On-device stub boundary: text passes through, raw audio needs a model."""

    name = "local"

    async def transcribe(self, audio: AudioInput, timeout: float = 30.0) -> Transcript:
        if isinstance(audio, str):
            return Transcript(text=audio, confidence=0.95, provider=self.name)
        if isinstance(audio, (bytes, bytearray)) and not audio:
            raise ProviderError("Empty audio input")
        raise ProviderError(
            "No local acoustic model configured: pass transcribed text, "
            "use the mock provider for demos, or configure an HTTP provider."
        )


class MockSpeechProvider(SpeechProvider):
    """Deterministic offline transcripts."""

    name = "mock"

    def __init__(self, transcripts: dict[str, str] | None = None) -> None:
        self._transcripts = transcripts or {}

    async def transcribe(self, audio: AudioInput, timeout: float = 30.0) -> Transcript:
        if isinstance(audio, str):
            return Transcript(text=audio, confidence=0.9, provider=self.name)
        key = bytes(audio[:64]).hex() if isinstance(audio, (bytes, bytearray)) else ""
        text = self._transcripts.get(key, "mock transcribed request")
        return Transcript(text=text, confidence=0.7, provider=self.name)


class OpenAICompatibleSpeechProvider(SpeechProvider):
    """POSTs raw audio to ``{base_url}/speech/transcribe`` (JSON over HTTP)."""

    name = "openai_compatible"

    def __init__(self, base_url: str, model: str = "", api_key: str = "") -> None:
        if not base_url:
            raise ProviderError("base_url is required for speech HTTP provider")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    async def transcribe(self, audio: AudioInput, timeout: float = 30.0) -> Transcript:
        import asyncio

        if isinstance(audio, str):
            payload_audio: Any = {"transcript": audio}
        else:
            payload_audio = {"audio_hex": bytes(audio).hex()}
        body = json.dumps({"model": self.model, "audio": payload_audio}).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        url = self.base_url + "/speech/transcribe"

        def _post() -> dict[str, Any]:
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    data = json.loads(response.read().decode())
            except Exception as exc:
                raise ProviderError(f"Speech request failed: {exc}") from exc
            if not isinstance(data, dict) or "text" not in data:
                raise ProviderError(f"Malformed speech response: {data!r}"[:200])
            return data

        data = await asyncio.to_thread(_post)
        return Transcript(
            text=str(data.get("text", "")),
            language=str(data.get("language", "en-US")),
            confidence=float(data.get("confidence", 0.8)),
            provider=self.name,
        )


def speech_provider_from_settings(settings: Settings) -> SpeechProvider:
    if settings.speech_provider == "openai_compatible":
        if not settings.llm_base_url:
            logger.warning("Speech HTTP base URL missing; using mock provider")
            return MockSpeechProvider()
        return OpenAICompatibleSpeechProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.api_key,
        )
    if settings.speech_provider == "local":
        return LocalSpeechProvider()
    return MockSpeechProvider()
