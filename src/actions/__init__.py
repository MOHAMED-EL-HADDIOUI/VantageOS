"""
Actions Module

Handles action execution, tool orchestration, and cross-application workflows.
"""

__version__ = "0.1.0"

from .action_executor import ActionExecutor, ActionRegistry
from .tool_router import ToolDefinition, ToolRouter

__all__ = ["ActionExecutor", "ActionRegistry", "ToolRouter", "ToolDefinition"]
