"""
Multimodal OS - Voice-First Operating System for Verticals

A conversational + multimodal interface (voice, vision, gesture) that becomes 
the primary way professionals work across different verticals.

Example usage:
    from multimodal_os import MultimodalOS
    
    # Initialize the OS
    os = MultimodalOS()
    await os.initialize()
    
    # Start a session for a field technician
    session = await os.start_session(
        user_id="tech_001",
        vertical="field_technician"
    )
    
    # Process voice input
    voice_result = await os.process_voice("Show me the repair guide for this unit")
    
    # Process vision input (show-and-tell)
    vision_result = await os.process_vision(camera_frame)
    
    # Process gesture input
    gesture_result = await os.process_gesture(hand_tracking_data)
"""

__version__ = "0.1.0"
__author__ = "Multimodal OS Team"

from typing import Dict, Any, Optional

from src.core.orchestrator import MultimodalOrchestrator, MultimodalInput, ContextState
from src.processors.voice_processor import VoiceProcessor
from src.processors.vision_processor import VisionProcessor
from src.processors.gesture_processor import GestureProcessor
from src.context.context_manager import ContextManager
from src.context.memory_store import MemoryStore
from src.actions.action_executor import ActionExecutor
from src.actions.tool_router import ToolRouter


class MultimodalOS:
    """
    Main entry point for the Voice-First Multimodal OS
    
    Provides a unified interface for:
    - Session management
    - Multimodal input processing
    - Context-aware actions
    - Vertical-specific workflows
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        from typing import Dict, Any, Optional
        
        self.config = config or {}
        self.orchestrator = None
        self.context_manager = None
        self.memory_store = None
        self.action_executor = None
        self.tool_router = None
        self.processors = {}
        self._initialized = False
    
    async def initialize(self):
        """Initialize all OS components"""
        import logging
        from typing import Dict, Any, Optional
        
        logging.basicConfig(level=logging.INFO)
        logger = logging.getLogger(__name__)
        
        # Initialize memory store
        self.memory_store = MemoryStore(self.config.get('memory', {}))
        await self.memory_store.initialize()
        
        # Initialize context manager
        self.context_manager = ContextManager(self.config.get('context', {}))
        await self.context_manager.initialize(self.memory_store)
        
        # Initialize orchestrator
        self.orchestrator = MultimodalOrchestrator(self.config.get('orchestrator', {}))
        await self.orchestrator.initialize()
        
        # Initialize action executor and tool router
        self.action_executor = ActionExecutor(self.config.get('actions', {}))
        self.tool_router = ToolRouter(self.config.get('tools', {}))
        
        # Register common actions
        self._register_default_actions()
        
        # Initialize processors
        await self._initialize_processors()
        
        # Register processors with orchestrator
        for modality, processor in self.processors.items():
            self.orchestrator.register_processor(modality, processor)
        
        self._initialized = True
        logger.info("MultimodalOS initialized successfully")
    
    def _register_default_actions(self):
        """Register default action handlers"""
        from src.actions.action_executor import (
            show_information, navigate_to, query_data, send_notification
        )
        
        self.action_executor.register_action(
            name='show_information',
            description='Display information to user',
            handler=show_information
        )
        
        self.action_executor.register_action(
            name='navigate_to',
            description='Navigate to a location',
            handler=navigate_to
        )
        
        self.action_executor.register_action(
            name='query_data',
            description='Query a data source',
            handler=query_data
        )
        
        self.action_executor.register_action(
            name='send_notification',
            description='Send a notification',
            handler=send_notification
        )
    
    async def _initialize_processors(self):
        """Initialize input processors"""
        from src.processors.voice_processor import VoiceProcessor
        from src.processors.vision_processor import VisionProcessor
        from src.processors.gesture_processor import GestureProcessor
        
        # Voice processor
        voice_config = self.config.get('voice', {})
        self.processors['voice'] = VoiceProcessor(voice_config)
        await self.processors['voice'].initialize()
        
        # Vision processor
        vision_config = self.config.get('vision', {})
        self.processors['vision'] = VisionProcessor(vision_config)
        await self.processors['vision'].initialize()
        
        # Gesture processor
        gesture_config = self.config.get('gesture', {})
        self.processors['gesture'] = GestureProcessor(gesture_config)
        await self.processors['gesture'].initialize()
    
    async def start_session(self, user_id: str, vertical: str,
                           initial_context: Optional[Dict[str, Any]] = None) -> ContextState:
        """Start a new session for a user"""
        if not self._initialized:
            raise RuntimeError("OS not initialized. Call initialize() first.")
        
        return self.context_manager.create_session(
            user_id=user_id,
            vertical=vertical,
            initial_context=initial_context
        )
    
    async def process_voice(self, audio_or_text: Any, 
                           session_id: Optional[str] = None) -> Any:
        """Process voice input"""
        if not self._initialized:
            raise RuntimeError("OS not initialized")
        
        input_data = MultimodalInput(
            modality='voice',
            content=audio_or_text
        )
        
        # Store session context in orchestrator if session_id provided
        if session_id:
            session_context = self.context_manager.get_session(session_id)
            if session_context:
                self.orchestrator.context_state = type('ContextState', (), {
                    'session_id': session_context.session_id,
                    'conversation_history': session_context.conversation_history,
                    'environment_context': {'user_id': session_context.user_id, 'vertical': session_context.vertical},
                    'current_task': session_context.current_task,
                    'user_intent': session_context.user_intent
                })()
        
        return await self.orchestrator.process_input(input_data)
    
    async def process_vision(self, image_data: Any,
                            session_id: Optional[str] = None) -> Any:
        """Process vision input"""
        if not self._initialized:
            raise RuntimeError("OS not initialized")
        
        input_data = MultimodalInput(
            modality='vision',
            content=image_data
        )
        
        if session_id:
            session_context = self.context_manager.get_session(session_id)
            if session_context:
                self.orchestrator.context_state = type('ContextState', (), {
                    'session_id': session_context.session_id,
                    'conversation_history': session_context.conversation_history,
                    'environment_context': {'user_id': session_context.user_id, 'vertical': session_context.vertical},
                    'current_task': session_context.current_task,
                    'user_intent': session_context.user_intent
                })()
        
        return await self.orchestrator.process_input(input_data)
    
    async def process_gesture(self, gesture_data: Any,
                             session_id: Optional[str] = None) -> Any:
        """Process gesture input"""
        if not self._initialized:
            raise RuntimeError("OS not initialized")
        
        input_data = MultimodalInput(
            modality='gesture',
            content=gesture_data
        )
        
        if session_id:
            session_context = self.context_manager.get_session(session_id)
            if session_context:
                self.orchestrator.context_state = type('ContextState', (), {
                    'session_id': session_context.session_id,
                    'conversation_history': session_context.conversation_history,
                    'environment_context': {'user_id': session_context.user_id, 'vertical': session_context.vertical},
                    'current_task': session_context.current_task,
                    'user_intent': session_context.user_intent
                })()
        
        return await self.orchestrator.process_input(input_data)
    
    async def execute_action(self, action_type: str, payload: Dict[str, Any],
                            session_id: Optional[str] = None) -> Any:
        """Execute an action"""
        if not self._initialized:
            raise RuntimeError("OS not initialized")
        
        context = self.context_manager.get_relevant_context(session_id) if session_id else None
        return await self.action_executor.execute(
            {'type': action_type, 'payload': payload},
            context=context
        )
    
    async def shutdown(self):
        """Shutdown the OS gracefully"""
        if self.orchestrator:
            await self.orchestrator.shutdown()
        self._initialized = False


# Import typing at module level
from typing import Dict, Any, Optional

__all__ = [
    'MultimodalOS',
    'MultimodalOrchestrator',
    'MultimodalInput',
    'ContextState',
    'VoiceProcessor',
    'VisionProcessor',
    'GestureProcessor',
    'ContextManager',
    'MemoryStore',
    'ActionExecutor',
    'ToolRouter'
]
