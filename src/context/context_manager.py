"""
Context Manager

Manages session context, environmental awareness, and cross-modal context propagation.
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime
import logging
import json

logger = logging.getLogger(__name__)


@dataclass
class SessionContext:
    """Represents the current session context"""
    session_id: str
    user_id: str
    vertical: str
    created_at: datetime = field(default_factory=datetime.now)
    last_activity: datetime = field(default_factory=datetime.now)
    
    # Environmental context
    location: Optional[Dict[str, Any]] = None
    devices: List[Dict[str, Any]] = field(default_factory=list)
    active_objects: List[Dict[str, Any]] = field(default_factory=list)
    
    # Conversation and task context
    conversation_history: List[Dict[str, Any]] = field(default_factory=list)
    current_task: Optional[str] = None
    task_state: Dict[str, Any] = field(default_factory=dict)
    user_intent: Optional[str] = None
    
    # Modality-specific context
    recent_voice_context: Optional[Dict[str, Any]] = None
    recent_vision_context: Optional[Dict[str, Any]] = None
    recent_gesture_context: Optional[Dict[str, Any]] = None
    
    # Metadata
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            'session_id': self.session_id,
            'user_id': self.user_id,
            'vertical': self.vertical,
            'created_at': self.created_at.isoformat(),
            'last_activity': self.last_activity.isoformat(),
            'location': self.location,
            'devices': self.devices,
            'active_objects': self.active_objects,
            'conversation_history': self.conversation_history[-10:],  # Last 10 items
            'current_task': self.current_task,
            'task_state': self.task_state,
            'user_intent': self.user_intent,
            'metadata': self.metadata
        }
    
    def update_activity(self):
        """Update last activity timestamp"""
        self.last_activity = datetime.now()
    
    def add_to_history(self, entry: Dict[str, Any]):
        """Add entry to conversation history"""
        entry['timestamp'] = datetime.now().isoformat()
        self.conversation_history.append(entry)
        self.update_activity()
        
        # Limit history size
        if len(self.conversation_history) > 100:
            self.conversation_history = self.conversation_history[-50:]


class ContextManager:
    """
    Manages context across sessions and interactions
    
    Features:
    - Maintains session state
    - Tracks environmental context
    - Propagates context across modalities
    - Supports context persistence and retrieval
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.sessions: Dict[str, SessionContext] = {}
        self.memory_store = None
        self.context_ttl_seconds = self.config.get('context_ttl', 3600)  # 1 hour default
        
        logger.info("ContextManager initialized")
    
    async def initialize(self, memory_store: Any = None):
        """Initialize context manager with optional memory store"""
        self.memory_store = memory_store
        logger.info("ContextManager initialized with memory store")
    
    def create_session(self, user_id: str, vertical: str, 
                      initial_context: Optional[Dict[str, Any]] = None) -> SessionContext:
        """Create a new session context"""
        import uuid
        session_id = str(uuid.uuid4())
        
        context = SessionContext(
            session_id=session_id,
            user_id=user_id,
            vertical=vertical
        )
        
        # Apply any initial context
        if initial_context:
            if 'location' in initial_context:
                context.location = initial_context['location']
            if 'devices' in initial_context:
                context.devices = initial_context['devices']
            if 'metadata' in initial_context:
                context.metadata = initial_context['metadata']
        
        self.sessions[session_id] = context
        logger.info(f"Created session {session_id} for user {user_id} in {vertical}")
        
        return context
    
    def get_session(self, session_id: str) -> Optional[SessionContext]:
        """Retrieve session context by ID"""
        session = self.sessions.get(session_id)
        
        if session:
            # Check if session has expired
            age = (datetime.now() - session.last_activity).total_seconds()
            if age > self.context_ttl_seconds:
                logger.warning(f"Session {session_id} expired")
                del self.sessions[session_id]
                return None
        
        return session
    
    def end_session(self, session_id: str) -> bool:
        """End a session and clean up resources"""
        if session_id in self.sessions:
            # Save to long-term memory if available
            session = self.sessions[session_id]
            if self.memory_store:
                self.memory_store.save_session_summary(session)
            
            del self.sessions[session_id]
            logger.info(f"Ended session {session_id}")
            return True
        
        return False
    
    def update_environmental_context(self, session_id: str, 
                                    environment: Dict[str, Any]) -> bool:
        """Update environmental context for a session"""
        session = self.get_session(session_id)
        if not session:
            return False
        
        if 'location' in environment:
            session.location = environment['location']
        if 'nearby_objects' in environment:
            session.active_objects = environment['nearby_objects']
        if 'devices' in environment:
            session.devices = environment['devices']
        
        session.update_activity()
        return True
    
    def update_modality_context(self, session_id: str, modality: str, 
                               context_data: Dict[str, Any]) -> bool:
        """Update context from a specific modality"""
        session = self.get_session(session_id)
        if not session:
            return False
        
        if modality == 'voice':
            session.recent_voice_context = context_data
        elif modality == 'vision':
            session.recent_vision_context = context_data
            # Update active objects from vision
            if 'objects' in context_data:
                session.active_objects = context_data['objects']
        elif modality == 'gesture':
            session.recent_gesture_context = context_data
        
        session.update_activity()
        return True
    
    def set_current_task(self, session_id: str, task: str, 
                        state: Optional[Dict[str, Any]] = None) -> bool:
        """Set the current task and its state"""
        session = self.get_session(session_id)
        if not session:
            return False
        
        session.current_task = task
        session.task_state = state or {}
        session.user_intent = task  # Simplified intent mapping
        session.update_activity()
        
        return True
    
    def get_relevant_context(self, session_id: str, 
                            query_type: Optional[str] = None) -> Dict[str, Any]:
        """Get context relevant to current interaction"""
        session = self.get_session(session_id)
        if not session:
            return {}
        
        relevant = {
            'session_id': session.session_id,
            'vertical': session.vertical,
            'current_task': session.current_task,
            'task_state': session.task_state,
            'active_objects': session.active_objects,
            'recent_history': session.conversation_history[-5:]
        }
        
        # Add modality-specific context if relevant
        if query_type == 'visual':
            relevant['vision_context'] = session.recent_vision_context
        elif query_type == 'voice':
            relevant['voice_context'] = session.recent_voice_context
        
        return relevant
    
    def merge_contexts(self, session_id: str, 
                      new_context: Dict[str, Any]) -> bool:
        """Merge new context information with existing session context"""
        session = self.get_session(session_id)
        if not session:
            return False
        
        # Merge active objects
        if 'active_objects' in new_context:
            existing_ids = {obj.get('id') for obj in session.active_objects if 'id' in obj}
            for obj in new_context['active_objects']:
                if obj.get('id') not in existing_ids:
                    session.active_objects.append(obj)
        
        # Merge metadata
        if 'metadata' in new_context:
            session.metadata.update(new_context['metadata'])
        
        session.update_activity()
        return True
    
    def cleanup_expired_sessions(self):
        """Remove expired sessions"""
        now = datetime.now()
        expired = []
        
        for session_id, session in self.sessions.items():
            age = (now - session.last_activity).total_seconds()
            if age > self.context_ttl_seconds:
                expired.append(session_id)
        
        for session_id in expired:
            self.end_session(session_id)
        
        if expired:
            logger.info(f"Cleaned up {len(expired)} expired sessions")
        
        return len(expired)
