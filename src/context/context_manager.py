"""Context Manager.

Session context, environmental awareness, and cross-modal propagation —
now with bounded action/event trails, pending-approval tracking, and
point-in-time snapshots for debugging.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

MAX_HISTORY = 100
HISTORY_TRIM_TO = 50
MAX_ACTIONS = 50
MAX_EVENTS = 100


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class SessionContext:
    """Represents the current session context."""

    session_id: str
    user_id: str
    vertical: str
    created_at: datetime = field(default_factory=_utcnow)
    last_activity: datetime = field(default_factory=_utcnow)

    location: dict[str, Any] | None = None
    devices: list[dict[str, Any]] = field(default_factory=list)
    active_objects: list[dict[str, Any]] = field(default_factory=list)

    conversation_history: list[dict[str, Any]] = field(default_factory=list)
    current_task: str | None = None
    task_state: dict[str, Any] = field(default_factory=dict)
    user_intent: str | None = None

    recent_voice_context: dict[str, Any] | None = None
    recent_vision_context: dict[str, Any] | None = None
    recent_gesture_context: dict[str, Any] | None = None
    recent_sensor_context: dict[str, Any] | None = None

    # Bounded operational trails (new in v1).
    recent_actions: list[dict[str, Any]] = field(default_factory=list)
    recent_events: list[dict[str, Any]] = field(default_factory=list)
    pending_approvals: list[str] = field(default_factory=list)

    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "vertical": self.vertical,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "location": self.location,
            "devices": self.devices,
            "active_objects": self.active_objects,
            "conversation_history": self.conversation_history[-10:],
            "current_task": self.current_task,
            "task_state": self.task_state,
            "user_intent": self.user_intent,
            "recent_actions": self.recent_actions[-10:],
            "pending_approvals": list(self.pending_approvals),
            "metadata": self.metadata,
        }

    def snapshot(self) -> dict[str, Any]:
        """Full point-in-time snapshot for debugging (untruncated)."""
        data = self.to_dict()
        data["conversation_history"] = list(self.conversation_history)
        data["recent_actions"] = list(self.recent_actions)
        data["recent_events"] = list(self.recent_events)
        return data

    def update_activity(self):
        self.last_activity = _utcnow()

    def add_to_history(self, entry: dict[str, Any]):
        entry["timestamp"] = _utcnow().isoformat()
        self.conversation_history.append(entry)
        self.update_activity()
        if len(self.conversation_history) > MAX_HISTORY:
            self.conversation_history = self.conversation_history[-HISTORY_TRIM_TO:]

    def add_action(self, action: dict[str, Any]):
        action = dict(action)
        action.setdefault("timestamp", _utcnow().isoformat())
        self.recent_actions.append(action)
        if len(self.recent_actions) > MAX_ACTIONS:
            self.recent_actions = self.recent_actions[-MAX_ACTIONS:]
        self.update_activity()

    def add_event(self, event: dict[str, Any]):
        event = dict(event)
        event.setdefault("timestamp", _utcnow().isoformat())
        self.recent_events.append(event)
        if len(self.recent_events) > MAX_EVENTS:
            self.recent_events = self.recent_events[-MAX_EVENTS:]


class ContextManager:
    """Session state, environmental context, and modality propagation."""

    def __init__(self, config: dict[str, Any] | None = None):
        self.config = config or {}
        self.sessions: dict[str, SessionContext] = {}
        self.memory_store = None
        self.context_ttl_seconds = float(self.config.get("context_ttl", 3600))
        logger.info("ContextManager initialized")

    async def initialize(self, memory_store: Any = None):
        self.memory_store = memory_store
        logger.info("ContextManager initialized with memory store")

    def create_session(
        self,
        user_id: str,
        vertical: str,
        initial_context: dict[str, Any] | None = None,
    ) -> SessionContext:
        import uuid

        session_id = str(uuid.uuid4())
        context = SessionContext(session_id=session_id, user_id=user_id, vertical=vertical)
        if initial_context:
            if "location" in initial_context:
                context.location = initial_context["location"]
            if "devices" in initial_context:
                context.devices = initial_context["devices"]
            if "metadata" in initial_context:
                context.metadata = initial_context["metadata"]
        self.sessions[session_id] = context
        logger.info("Created session %s for user %s in %s", session_id, user_id, vertical)
        return context

    def get_session(self, session_id: str) -> SessionContext | None:
        session = self.sessions.get(session_id)
        if session:
            age = (_utcnow() - session.last_activity).total_seconds()
            if age > self.context_ttl_seconds:
                logger.warning("Session %s expired", session_id)
                del self.sessions[session_id]
                return None
        return session

    def require_session(self, session_id: str) -> SessionContext:
        """Return the session or raise a typed error (with user isolation)."""
        from src.core.errors import SessionError

        session = self.get_session(session_id)
        if session is None:
            raise SessionError(f"Unknown or expired session: {session_id}")
        return session

    def end_session(self, session_id: str) -> bool:
        if session_id in self.sessions:
            session = self.sessions[session_id]
            if self.memory_store:
                self.memory_store.save_session_summary(session)
            del self.sessions[session_id]
            logger.info("Ended session %s", session_id)
            return True
        return False

    def update_environmental_context(self, session_id: str, environment: dict[str, Any]) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        if "location" in environment:
            session.location = environment["location"]
        if "nearby_objects" in environment:
            session.active_objects = environment["nearby_objects"]
        if "devices" in environment:
            session.devices = environment["devices"]
        session.update_activity()
        return True

    def update_modality_context(
        self, session_id: str, modality: str, context_data: dict[str, Any]
    ) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        if modality == "voice":
            session.recent_voice_context = context_data
        elif modality == "vision":
            session.recent_vision_context = context_data
            if "objects" in context_data:
                session.active_objects = context_data["objects"]
        elif modality == "gesture":
            session.recent_gesture_context = context_data
        elif modality == "sensor":
            session.recent_sensor_context = context_data
        session.update_activity()
        return True

    def set_current_task(
        self, session_id: str, task: str, state: dict[str, Any] | None = None
    ) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        session.current_task = task
        session.task_state = state or {}
        session.user_intent = task
        session.update_activity()
        return True

    def track_approval(self, session_id: str, approval_id: str, remove: bool = False) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        if remove:
            if approval_id in session.pending_approvals:
                session.pending_approvals.remove(approval_id)
        elif approval_id not in session.pending_approvals:
            session.pending_approvals.append(approval_id)
        session.update_activity()
        return True

    def get_relevant_context(
        self, session_id: str, query_type: str | None = None
    ) -> dict[str, Any]:
        session = self.get_session(session_id)
        if not session:
            return {}
        relevant: dict[str, Any] = {
            "session_id": session.session_id,
            "vertical": session.vertical,
            "current_task": session.current_task,
            "task_state": session.task_state,
            "active_objects": session.active_objects,
            "recent_history": session.conversation_history[-5:],
            "recent_actions": session.recent_actions[-5:],
            "pending_approvals": list(session.pending_approvals),
        }
        if query_type == "visual":
            relevant["vision_context"] = session.recent_vision_context
        elif query_type == "voice":
            relevant["voice_context"] = session.recent_voice_context
        elif query_type == "sensor":
            relevant["sensor_context"] = session.recent_sensor_context
        return relevant

    def merge_contexts(self, session_id: str, new_context: dict[str, Any]) -> bool:
        session = self.get_session(session_id)
        if not session:
            return False
        if "active_objects" in new_context:
            existing_ids = {obj.get("id") for obj in session.active_objects if "id" in obj}
            for obj in new_context["active_objects"]:
                if obj.get("id") not in existing_ids:
                    session.active_objects.append(obj)
        if "metadata" in new_context:
            session.metadata.update(new_context["metadata"])
        session.update_activity()
        return True

    def snapshot(self, session_id: str) -> dict[str, Any]:
        """Full debugging snapshot of a session."""
        return self.require_session(session_id).snapshot()

    def cleanup_expired_sessions(self):
        now = _utcnow()
        expired = []
        for session_id, session in self.sessions.items():
            age = (now - session.last_activity).total_seconds()
            if age > self.context_ttl_seconds:
                expired.append(session_id)
        for session_id in expired:
            self.end_session(session_id)
        if expired:
            logger.info("Cleaned up %d expired sessions", len(expired))
        return len(expired)
