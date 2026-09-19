"""Voice Processor: provider-based STT + local intent understanding.

Pipeline: audio/text -> SpeechProvider.transcribe -> intent.parse ->
VoiceResult. Simple commands still resolve through the fast on-device path;
complex transcripts carry full intent detail for the planner.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from src.core.contracts import Entity, Intent, Observation
from src.core.errors import ProviderError
from src.intelligence import intent as intent_engine
from src.multimodal.fusion import merge_confidence
from src.providers.speech import (
    MockSpeechProvider,
    SpeechProvider,
)

logger = logging.getLogger(__name__)


@dataclass
class VoiceResult:
    """Result from voice processing."""

    transcript: str
    intent: str | None = None
    entities: list[dict[str, Any]] = field(default_factory=list)
    confidence: float = 1.0
    actions: list[dict[str, Any]] = field(default_factory=list)
    intent_detail: Intent | None = None
    warnings: list[str] = field(default_factory=list)
    provider: str = "mock"


class VoiceProcessor:
    """Voice input with pluggable speech providers (mock/local/HTTP)."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.provider: SpeechProvider = MockSpeechProvider()
        self.on_device_model = None
        self.cloud_endpoint = self.config.get("cloud_endpoint")
        self.supported_languages = self.config.get("languages", ["en-US"])
        self.wake_word = self.config.get("wake_word", "hey assistant")
        provider_name = str(self.config.get("provider", "mock"))
        if provider_name == "local":
            from src.providers.speech import LocalSpeechProvider

            self.provider = LocalSpeechProvider()
        logger.info("VoiceProcessor initialized (provider=%s)", self.provider.name)

    async def initialize(self):
        """Initialize voice processing models and connections."""
        self.on_device_model = self._load_on_device_model()
        logger.info("VoiceProcessor models loaded")

    def _load_on_device_model(self) -> Any:
        return {"status": "loaded"}

    @classmethod
    def with_provider(cls, provider: SpeechProvider, config: dict | None = None) -> VoiceProcessor:
        instance = cls(config)
        instance.provider = provider
        return instance

    async def process(self, input_data: Any, context_state: Any) -> VoiceResult:
        audio_data = input_data.content
        metadata = getattr(input_data, "metadata", {}) or {}
        try:
            transcript = await self._speech_to_text(audio_data)
            provider_name = self.provider.name
            warnings: list[str] = []
        except ProviderError as exc:
            logger.warning("STT failed, using raw text fallback: %s", exc)
            transcript = audio_data if isinstance(audio_data, str) else ""
            provider_name = "fallback"
            warnings = [str(exc)]
            if not transcript:
                return VoiceResult(
                    transcript="",
                    intent="unknown",
                    confidence=0.0,
                    warnings=warnings,
                    provider=provider_name,
                )
        vertical = self._vertical_from_context(context_state)
        if self._is_simple_command(transcript.text):
            result = await self._process_on_device(transcript.text, context_state)
        else:
            result = await self._process_cloud(transcript.text, context_state, vertical=vertical)
        result.provider = provider_name
        result.confidence = merge_confidence([transcript.confidence, result.confidence])
        if metadata.get("question"):
            result.actions.append({"type": "query", "payload": {"question": metadata["question"]}})
        return result

    def observation(self, result: VoiceResult, session_id: str = "") -> Observation:
        return Observation(
            modality="voice",
            content=result.transcript,
            session_id=session_id,
            entities=[
                Entity(e["type"], e["value"], e.get("confidence", 0.8), "voice")
                for e in result.entities
            ],
            confidence=result.confidence,
            provenance=f"voice:{result.provider}",
        )

    async def _speech_to_text(self, audio_data: Any):
        return await self.provider.transcribe(audio_data)

    def _vertical_from_context(self, context_state: Any) -> str | None:
        if context_state is None:
            return None
        env = getattr(context_state, "environment_context", {}) or {}
        return env.get("vertical")

    def _is_simple_command(self, transcript: str) -> bool:
        simple_patterns = ["stop", "start", "pause", "resume", "yes", "no", "cancel", "confirm"]
        transcript_lower = transcript.lower()
        return any(pattern in transcript_lower for pattern in simple_patterns)

    async def _process_on_device(self, transcript: str, context_state: Any) -> VoiceResult:
        transcript_lower = transcript.lower()
        intent_map = {
            "stop": "action_stop",
            "pause": "action_pause",
            "resume": "action_resume",
            "yes": "confirm",
            "no": "cancel",
        }
        intent = None
        for pattern, mapped_intent in intent_map.items():
            if pattern in transcript_lower:
                intent = mapped_intent
                break
        detail = intent_engine.parse(transcript)
        return VoiceResult(
            transcript=transcript,
            intent=intent or detail.name,
            entities=[{"type": e.type, "value": e.value} for e in detail.entities],
            confidence=0.95,
            intent_detail=detail,
        )

    async def _process_cloud(
        self, transcript: str, context_state: Any, vertical: str | None = None
    ) -> VoiceResult:
        detail = intent_engine.parse(transcript, vertical=vertical)
        actions = []
        if detail.name not in ("unknown", "general_query", "query"):
            args = {e.type: e.value for e in detail.entities}
            args["question"] = transcript
            actions.append({"type": detail.name, "payload": args})
        else:
            actions.append({"type": "query", "payload": {"question": transcript}})
        return VoiceResult(
            transcript=transcript,
            intent=detail.name,
            entities=[
                {"type": e.type, "value": e.value, "confidence": e.confidence}
                for e in detail.entities
            ],
            confidence=detail.confidence,
            actions=actions,
            intent_detail=detail,
        )

    def set_wake_word(self, wake_word: str):
        self.wake_word = wake_word
        logger.info("Wake word updated to: %s", wake_word)

    async def detect_wake_word(self, audio_stream: bytes) -> bool:
        return self.wake_word.lower() in audio_stream.decode("utf-8", errors="ignore").lower()
