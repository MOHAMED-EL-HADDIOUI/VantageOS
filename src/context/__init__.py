"""
Context Engine Module

Manages continuous context memory, session state, and environmental understanding.
Enables the system to maintain awareness across interactions and modalities.
"""

__version__ = "0.1.0"

from .context_manager import ContextManager, SessionContext
from .memory_store import MemoryStore, MemoryEntry

__all__ = ['ContextManager', 'SessionContext', 'MemoryStore', 'MemoryEntry']
