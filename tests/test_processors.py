"""Processor unit tests: providers, validation, thresholds, honesty."""

import pytest

from src.core.errors import ProviderError, ValidationError


async def test_voice_mock_transcript_passthrough():
    from src.processors.voice_processor import VoiceProcessor

    proc = VoiceProcessor({})
    await proc.initialize()
    result = await proc.process(_input("voice", "hello world"), None)
    assert result.transcript == "hello world"
    assert result.intent


async def test_voice_local_provider_rejects_raw_bytes():
    from src.processors.voice_processor import VoiceProcessor
    from src.providers.speech import LocalSpeechProvider

    proc = VoiceProcessor.with_provider(LocalSpeechProvider())
    with pytest.raises(ProviderError):
        await LocalSpeechProvider().transcribe(b"\x00\x01\x02")
    result = await proc.process(_input("voice", "stop"), None)
    assert result.intent == "action_stop"


async def test_vision_local_validates_frames():
    from src.processors.vision_processor import VisionProcessor
    from src.providers.vision import LocalVisionProvider

    proc = VisionProcessor.with_provider(LocalVisionProvider())
    result = await proc.process(
        _input("vision", {"detections": [{"label": "valve", "confidence": 0.9}]}), None
    )
    assert [o.label for o in result.objects] == ["valve"]
    empty = await proc.process(_input("vision", b"raw-bytes-no-model"), None)
    assert empty.objects == [] and empty.confidence == 0.0
    assert empty.warnings


async def test_vision_rejects_bad_detections():
    from src.providers.vision import normalize_detections

    with pytest.raises(ValidationError):
        normalize_detections([{"nonsense": 1}])
    with pytest.raises(ValidationError):
        normalize_detections([{"label": "x", "confidence": 9.0}])


async def test_gesture_local_validation_and_mapping():
    from src.processors.gesture_processor import GestureProcessor
    from src.providers.gesture import LocalGestureProvider

    proc = GestureProcessor.with_provider(LocalGestureProvider())
    result = await proc.process(_input("gesture", {"gesture": "swipe", "confidence": 0.8}), None)
    assert result.gesture_type == "swipe" and result.intent == "navigate"
    with pytest.raises(ValidationError):
        await LocalGestureProvider().recognize({"gesture": "flap"})
    unknown = await proc.process(_input("gesture", {"gesture": "wave", "confidence": 0.1}), None)
    assert unknown.warnings  # below min_confidence


async def test_sensor_thresholds_and_validation():
    from src.processors.sensor_processor import SensorProcessor

    proc = SensorProcessor({})
    result = await proc.process(_input("sensor", {"sensor_type": "temperature", "value": 95}), None)
    assert len(result.alerts) == 1
    assert result.actions and result.actions[0]["type"] == "send_notification"
    calm = await proc.process(
        _input("sensor", {"sensor_type": "battery", "value": 80, "unit": "%"}), None
    )
    assert calm.alerts == []
    bad = await proc.process(_input("sensor", {"sensor_type": "telepathy", "value": 1}), None)
    assert bad.events == [] and bad.warnings


def _input(modality, content):
    from src.core.orchestrator import MultimodalInput

    return MultimodalInput(modality=modality, content=content)
