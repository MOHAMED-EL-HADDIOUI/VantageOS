"""VantageOS public package alias.

Preferred import path for the v1 runtime::

    from vantageos import MultimodalOS

The legacy ``multimodal_os`` module and ``src.*`` packages remain supported.
"""

from multimodal_os import (
    ActionExecutor,
    ContextManager,
    ContextState,
    GestureProcessor,
    MemoryStore,
    MultimodalInput,
    MultimodalOrchestrator,
    MultimodalOS,
    ToolRouter,
    VisionProcessor,
    VoiceProcessor,
)

__version__ = "1.0.0"

__all__ = [
    "MultimodalOS",
    "MultimodalOrchestrator",
    "MultimodalInput",
    "ContextState",
    "VoiceProcessor",
    "VisionProcessor",
    "GestureProcessor",
    "ContextManager",
    "MemoryStore",
    "ActionExecutor",
    "ToolRouter",
]

if __name__ == "__main__":
    from src.cli.main import main

    main()
