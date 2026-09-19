"""
Memory Store

Provides persistent memory for context, sessions, and learned patterns.
Supports both short-term (session) and long-term memory.
"""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from datetime import datetime
import logging
import json

logger = logging.getLogger(__name__)


@dataclass
class MemoryEntry:
    """Represents a memory entry"""
    id: str
    entry_type: str  # 'session', 'interaction', 'learned_pattern', 'object'
    content: Dict[str, Any]
    created_at: datetime = field(default_factory=datetime.now)
    accessed_at: datetime = field(default_factory=datetime.now)
    importance_score: float = 0.5  # For memory prioritization
    tags: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'id': self.id,
            'entry_type': self.entry_type,
            'content': self.content,
            'created_at': self.created_at.isoformat(),
            'accessed_at': self.accessed_at.isoformat(),
            'importance_score': self.importance_score,
            'tags': self.tags
        }


class MemoryStore:
    """
    Manages short-term and long-term memory for the multimodal OS
    
    Features:
    - Session summaries
    - Interaction history
    - Learned patterns and preferences
    - Object/entity memory
    - Importance-based retention
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.short_term_memory: Dict[str, MemoryEntry] = {}
        self.long_term_memory: Dict[str, MemoryEntry] = {}
        self.max_short_term_size = self.config.get('max_short_term', 1000)
        self.persistence_backend = self.config.get('persistence_backend')  # e.g., 'sqlite', 'redis'
        
        logger.info("MemoryStore initialized")
    
    async def initialize(self):
        """Initialize memory store and load from persistence if available"""
        if self.persistence_backend:
            await self._load_from_persistence()
        logger.info("MemoryStore initialized with persistence")
    
    async def _load_from_persistence(self):
        """Load memories from persistent storage"""
        # In production, load from database
        pass
    
    async def save_to_persistence(self):
        """Save important memories to persistent storage"""
        # In production, save to database
        pass
    
    def add_short_term(self, entry: MemoryEntry) -> str:
        """Add entry to short-term memory"""
        self.short_term_memory[entry.id] = entry
        
        # Enforce size limit
        if len(self.short_term_memory) > self.max_short_term_size:
            self._evict_low_importance_short_term()
        
        return entry.id
    
    def add_long_term(self, entry: MemoryEntry) -> str:
        """Add entry to long-term memory"""
        self.long_term_memory[entry.id] = entry
        return entry.id
    
    def _evict_low_importance_short_term(self):
        """Remove low-importance entries from short-term memory"""
        # Sort by importance score and remove lowest
        sorted_entries = sorted(
            self.short_term_memory.items(),
            key=lambda x: x[1].importance_score
        )
        
        # Remove bottom 10%
        num_to_remove = max(1, len(sorted_entries) // 10)
        for i in range(num_to_remove):
            entry_id = sorted_entries[i][0]
            del self.short_term_memory[entry_id]
    
    def get_memory(self, memory_id: str, 
                   from_long_term: bool = False) -> Optional[MemoryEntry]:
        """Retrieve a specific memory"""
        store = self.long_term_memory if from_long_term else self.short_term_memory
        entry = store.get(memory_id)
        
        if entry:
            entry.accessed_at = datetime.now()
        
        return entry
    
    def search_memories(self, query: Dict[str, Any], 
                       from_long_term: bool = False,
                       limit: int = 10) -> List[MemoryEntry]:
        """Search memories based on criteria"""
        store = self.long_term_memory if from_long_term else self.short_term_memory
        
        results = []
        for entry in store.values():
            match = True
            
            # Filter by type
            if 'entry_type' in query and entry.entry_type != query['entry_type']:
                match = False
            
            # Filter by tags
            if 'tags' in query:
                if not any(tag in entry.tags for tag in query['tags']):
                    match = False
            
            # Filter by date range
            if 'after_date' in query:
                if entry.created_at < query['after_date']:
                    match = False
            
            if match:
                results.append(entry)
        
        # Sort by importance and recency
        results.sort(
            key=lambda x: (x.importance_score, x.accessed_at),
            reverse=True
        )
        
        return results[:limit]
    
    def save_session_summary(self, session_context: Any) -> str:
        """Save a summary of a session to long-term memory"""
        import uuid
        
        # Extract key information from session
        summary_content = {
            'user_id': session_context.user_id,
            'vertical': session_context.vertical,
            'duration': (session_context.last_activity - session_context.created_at).total_seconds(),
            'tasks_completed': session_context.current_task,
            'objects_interacted': session_context.active_objects[:5],  # Top 5
            'conversation_turns': len(session_context.conversation_history)
        }
        
        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type='session',
            content=summary_content,
            importance_score=0.7,  # Sessions are moderately important
            tags=[session_context.vertical, 'session']
        )
        
        self.add_long_term(entry)
        logger.debug(f"Saved session summary: {entry.id}")
        
        return entry.id
    
    def save_interaction(self, user_id: str, modality: str, 
                        input_data: Any, result: Any) -> str:
        """Save an interaction to short-term memory"""
        import uuid
        
        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type='interaction',
            content={
                'user_id': user_id,
                'modality': modality,
                'input': str(input_data)[:500],  # Truncate
                'result': str(result)[:500]
            },
            importance_score=0.3,  # Individual interactions less important
            tags=[modality, 'interaction']
        )
        
        self.add_short_term(entry)
        return entry.id
    
    def save_learned_pattern(self, pattern_type: str, pattern_data: Dict[str, Any],
                            vertical: Optional[str] = None) -> str:
        """Save a learned pattern to long-term memory"""
        import uuid
        
        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type='learned_pattern',
            content=pattern_data,
            importance_score=0.8,  # Learned patterns are valuable
            tags=[pattern_type, 'learned'] + ([vertical] if vertical else [])
        )
        
        self.add_long_term(entry)
        logger.info(f"Saved learned pattern: {pattern_type}")
        
        return entry.id
    
    def save_object_memory(self, object_id: str, object_data: Dict[str, Any],
                          user_id: Optional[str] = None) -> str:
        """Save information about an object/entity"""
        import uuid
        
        entry = MemoryEntry(
            id=str(uuid.uuid4()),
            entry_type='object',
            content={
                'object_id': object_id,
                'user_id': user_id,
                **object_data
            },
            importance_score=0.6,
            tags=['object', object_id]
        )
        
        self.add_long_term(entry)
        return entry.id
    
    def update_importance(self, memory_id: str, new_score: float,
                         from_long_term: bool = False) -> bool:
        """Update the importance score of a memory"""
        entry = self.get_memory(memory_id, from_long_term)
        if not entry:
            return False
        
        entry.importance_score = min(1.0, max(0.0, new_score))
        return True
    
    def get_user_preferences(self, user_id: str) -> Dict[str, Any]:
        """Extract user preferences from long-term memory"""
        preferences = {}
        
        # Search for learned patterns related to this user
        patterns = self.search_memories(
            {'entry_type': 'learned_pattern', 'tags': ['user_preference']},
            from_long_term=True,
            limit=50
        )
        
        for pattern in patterns:
            if pattern.content.get('user_id') == user_id:
                pref_type = pattern.content.get('preference_type')
                if pref_type:
                    preferences[pref_type] = pattern.content.get('value')
        
        return preferences
    
    def clear_short_term(self):
        """Clear all short-term memory"""
        self.short_term_memory.clear()
        logger.info("Short-term memory cleared")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get memory store statistics"""
        return {
            'short_term_count': len(self.short_term_memory),
            'long_term_count': len(self.long_term_memory),
            'short_term_types': self._count_by_type(self.short_term_memory),
            'long_term_types': self._count_by_type(self.long_term_memory)
        }
    
    def _count_by_type(self, store: Dict[str, MemoryEntry]) -> Dict[str, int]:
        """Count entries by type"""
        counts = {}
        for entry in store.values():
            counts[entry.entry_type] = counts.get(entry.entry_type, 0) + 1
        return counts
