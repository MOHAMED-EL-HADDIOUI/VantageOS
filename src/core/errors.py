"""VantageOS exception hierarchy.

Every error raised by the runtime derives from :class:`VantageError` so
callers can catch the whole family with one clause. External operations
always surface typed errors — never bare ``Exception`` and never silent.
"""


class VantageError(Exception):
    """Base class for all VantageOS errors."""


class ConfigurationError(VantageError):
    """Invalid or missing configuration."""


class InitializationError(VantageError):
    """Component failed to initialize (or was used before initialization)."""


class SessionError(VantageError):
    """Unknown, expired, or cross-user session access."""


class ValidationError(VantageError):
    """Input, schema, or contract validation failed."""


class ProviderError(VantageError):
    """A modality/LLM provider failed (timeout, model failure, bad response)."""


class ToolError(VantageError):
    """Tool lookup, validation, or execution failed."""


class AuthorizationError(VantageError):
    """Missing authentication or insufficient tool permission."""


class ApprovalRequiredError(VantageError):
    """Action needs human approval before it may execute.

    Carries the ``approval_id`` the caller must resolve::

        try:
            await os.execute_action("order_part", {...}, session_id=sid)
        except ApprovalRequiredError as exc:
            approval_id = exc.approval_id
    """

    def __init__(self, message: str, approval_id: str = "") -> None:
        super().__init__(message)
        self.approval_id = approval_id


class ApprovalDeniedError(VantageError):
    """An approval request was rejected."""

    def __init__(self, message: str, approval_id: str = "") -> None:
        super().__init__(message)
        self.approval_id = approval_id


class ActionExecutionError(VantageError):
    """An approved action failed during execution."""


class PersistenceError(VantageError):
    """Memory/storage backend failure."""
