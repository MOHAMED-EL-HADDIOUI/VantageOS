"""
Multimodal Orchestrator

The central coordinator that manages input from various modalities (voice, vision, gesture),
maintains context, and routes actions to appropriate tools and services.
"""

from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from datetime import datetime
import asyncio
import logging

logger = logging.getLogger(__name__)


@dataclass
class MultimodalInput:
    """Represents input from any modality"""
    modality: str  # 'voice', 'vision', 'gesture', 'sensor'
    content: Any
    timestamp: datetime = field(default_factory=datetime.now)
    confidence: float = 1.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ContextState:
    """Current context state for the session"""
    session_id: str
    active_objects: List[Dict[str, Any]] = field(default_factory=list)
    conversation_history: List[Dict[str, Any]] = field(default_factory=list)
    environment_context: Dict[str, Any] = field(default_factory=dict)
    user_intent: Optional[str] = None
    current_task: Optional[str] = None


class MultimodalOrchestrator:
    """
    Main orchestrator for the Voice-First Multimodal OS
    
    Coordinates between:
    - Input processors (voice, vision, gesture)
    - Context engine
    - Action executor
    - Hybrid cloud/device services
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.context_state: Optional[ContextState] = None
        self.processors: Dict[str, Any] = {}
        self.action_handlers: Dict[str, Any] = {}
        self._running = False
        
        logger.info("MultimodalOrchestrator initialized")
    
    async def initialize(self):
        """Initialize all components and establish connections"""
        self._running = True
        logger.info("Orchestrator started")
        
    async def shutdown(self):
        """Gracefully shutdown all components"""
        self._running = False
        logger.info("Orchestrator shutdown complete")
    
    def register_processor(self, modality: str, processor: Any):
        """Register an input processor for a specific modality"""
        self.processors[modality] = processor
        logger.info(f"Registered processor for modality: {modality}")
    
    def register_action_handler(self, action_type: str, handler: Any):
        """Register a handler for specific action types"""
        self.action_handlers[action_type] = handler
        logger.info(f"Registered action handler for: {action_type}")
    
    async def process_input(self, input_data: MultimodalInput) -> Optional[Any]:
        """
        Process incoming multimodal input
        
        Args:
            input_data: The multimodal input to process
            
        Returns:
            Response or action result
        """
        if not self._running:
            raise RuntimeError("Orchestrator is not running")
        
        logger.debug(f"Processing {input_data.modality} input")
        
        # Update context with new input
        await self._update_context(input_data)
        
        # Determine intent and route to appropriate handler
        processor = self.processors.get(input_data.modality)
        if not processor:
            logger.warning(f"No processor registered for modality: {input_data.modality}")
            return None
        
        # Process through the modality-specific processor
        result = await processor.process(input_data, self.context_state)
        
        # Execute any resulting actions
        if result and hasattr(result, 'actions'):
            await self._execute_actions(result.actions)
        
        return result
    
    async def _update_context(self, input_data: MultimodalInput):
        """Update the context state with new input"""
        if not self.context_state:
            self.context_state = ContextState(session_id=self._generate_session_id())
        
        # Add to conversation history
        self.context_state.conversation_history.append({
            'timestamp': input_data.timestamp,
            'modality': input_data.modality,
            'content': input_data.content,
            'confidence': input_data.confidence
        })
        
        # Update environment context if present
        if input_data.metadata.get('environment'):
            self.context_state.environment_context.update(
                input_data.metadata['environment']
            )
    
    async def _execute_actions(self, actions: List[Dict[str, Any]]):
        """Execute a list of actions through registered handlers"""
        for action in actions:
            action_type = action.get('type')
            handler = self.action_handlers.get(action_type)
            
            if handler:
                try:
                    await handler.execute(action)
                except Exception as e:
                    logger.error(f"Action execution failed: {e}")
            else:
                logger.warning(f"No handler for action type: {action_type}")
    
    def _generate_session_id(self) -> str:
        """Generate a unique session identifier"""
        import uuid
        return str(uuid.uuid4())
    
    async def start_session(self, user_id: str, vertical: str) -> ContextState:
        """Start a new session for a user in a specific vertical"""
        self.context_state = ContextState(
            session_id=self._generate_session_id()
        )
        self.context_state.environment_context['user_id'] = user_id
        self.context_state.environment_context['vertical'] = vertical
        
        logger.info(f"Started session {self.context_state.session_id} for {user_id} in {vertical}")
        return self.context_state
    
    def get_context(self) -> Optional[ContextState]:
        """Get the current context state"""
        return self.context_state
