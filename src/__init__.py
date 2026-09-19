"""
Voice-First Multimodal Operating System for Verticals

A conversational + multimodal interface (voice, vision, gesture) that becomes 
the primary way certain professionals work. It understands context from the 
environment and acts across tools.
"""

__version__ = "0.1.0"
__author__ = "Multimodal OS Team"

from .core.orchestrator import MultimodalOrchestrator, MultimodalInput, ContextState

__all__ = [
    'MultimodalOrchestrator',
    'MultimodalInput', 
    'ContextState'
]
