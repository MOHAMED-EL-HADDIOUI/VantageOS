"""
Input Processors Module

Handles processing of different input modalities: voice, vision, and gesture.
Each processor converts raw input into structured data for the orchestrator.
"""

__version__ = "0.1.0"

from .voice_processor import VoiceProcessor
from .vision_processor import VisionProcessor
from .gesture_processor import GestureProcessor

__all__ = ['VoiceProcessor', 'VisionProcessor', 'GestureProcessor']
