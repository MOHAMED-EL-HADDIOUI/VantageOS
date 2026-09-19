"""Provider stacks: speech, vision, gesture."""

from src.providers.gesture import (
    SUPPORTED_GESTURES,
    GestureProvider,
    GestureReading,
    LocalGestureProvider,
    MockGestureProvider,
    gesture_provider_from_settings,
    normalize_gesture,
)
from src.providers.speech import (
    LocalSpeechProvider,
    MockSpeechProvider,
    OpenAICompatibleSpeechProvider,
    SpeechProvider,
    Transcript,
    speech_provider_from_settings,
)
from src.providers.vision import (
    MOCK_CATALOG,
    HTTPVisionProvider,
    LocalVisionProvider,
    MockVisionProvider,
    VisionAnalysis,
    VisionProvider,
    normalize_detections,
    vision_provider_from_settings,
)

__all__ = [
    "GestureProvider",
    "GestureReading",
    "LocalGestureProvider",
    "MockGestureProvider",
    "SUPPORTED_GESTURES",
    "gesture_provider_from_settings",
    "normalize_gesture",
    "LocalSpeechProvider",
    "MockSpeechProvider",
    "OpenAICompatibleSpeechProvider",
    "SpeechProvider",
    "Transcript",
    "speech_provider_from_settings",
    "HTTPVisionProvider",
    "LocalVisionProvider",
    "MOCK_CATALOG",
    "MockVisionProvider",
    "VisionAnalysis",
    "VisionProvider",
    "normalize_detections",
    "vision_provider_from_settings",
]
