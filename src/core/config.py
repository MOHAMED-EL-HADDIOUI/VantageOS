"""Typed runtime configuration.

Precedence: explicit dict passed to ``MultimodalOS(config)`` wins over
environment variables, which win over built-in defaults. ``validate()``
runs at startup and raises :class:`ConfigurationError` on bad values.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

from src.core.errors import ConfigurationError

ENV_PREFIX = "VANTAGE_"

DEFAULTS: dict[str, Any] = {
    "env": "dev",
    "log_level": "INFO",
    "storage": "memory",  # 'memory' | 'sqlite'
    "db_path": "./data/vantageos.db",
    "llm_provider": "mock",  # 'mock' | 'openai_compatible'
    "llm_model": "mock-1",
    "llm_base_url": "",
    "api_key": "",
    "speech_provider": "mock",  # 'mock' | 'local' | 'openai_compatible'
    "vision_provider": "mock",  # 'mock' | 'local' | 'http'
    "gesture_provider": "mock",  # 'mock' | 'local'
    "vision_http_url": "",
    "session_ttl": 3600.0,
    "memory_ttl": 86400.0,
    "api_host": "127.0.0.1",
    "api_port": 8000,
}

# config-dict key -> (env suffix, type coercion)
_ENV_MAP = {
    "env": ("ENV", str),
    "log_level": ("LOG_LEVEL", str),
    "storage": ("STORAGE", str),
    "db_path": ("DB_PATH", str),
    "llm_provider": ("LLM_PROVIDER", str),
    "llm_model": ("LLM_MODEL", str),
    "llm_base_url": ("LLM_BASE_URL", str),
    "api_key": ("API_KEY", str),
    "speech_provider": ("SPEECH_PROVIDER", str),
    "vision_provider": ("VISION_PROVIDER", str),
    "gesture_provider": ("GESTURE_PROVIDER", str),
    "vision_http_url": ("VISION_HTTP_URL", str),
    "session_ttl": ("SESSION_TTL", float),
    "memory_ttl": ("MEMORY_TTL", float),
    "api_host": ("API_HOST", str),
    "api_port": ("API_PORT", int),
}


@dataclass
class Settings:
    env: str = "dev"
    log_level: str = "INFO"
    storage: str = "memory"
    db_path: str = "./data/vantageos.db"
    llm_provider: str = "mock"
    llm_model: str = "mock-1"
    llm_base_url: str = ""
    api_key: str = ""
    speech_provider: str = "mock"
    vision_provider: str = "mock"
    gesture_provider: str = "mock"
    vision_http_url: str = ""
    session_ttl: float = 3600.0
    memory_ttl: float = 86400.0
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, overrides: dict[str, Any] | None = None) -> Settings:
        """Build settings from defaults + env + explicit overrides."""
        merged: dict[str, Any] = dict(DEFAULTS)
        for key, (suffix, coerce) in _ENV_MAP.items():
            raw = os.environ.get(ENV_PREFIX + suffix)
            if raw is None or raw == "":
                continue
            try:
                merged[key] = coerce(raw)
            except ValueError as exc:
                raise ConfigurationError(
                    f"Invalid value for {ENV_PREFIX + suffix}: {raw!r}"
                ) from exc
        known = set(DEFAULTS)
        extra: dict[str, Any] = {}
        for key, value in (overrides or {}).items():
            if key in known:
                merged[key] = value
            else:
                extra[key] = value
        settings = cls(**{k: merged[k] for k in known}, extra=extra)
        settings.validate()
        return settings

    def validate(self) -> None:
        """Reject inconsistent configuration early."""
        if self.storage not in ("memory", "sqlite"):
            raise ConfigurationError(f"Unknown storage backend: {self.storage!r}")
        if self.llm_provider not in ("mock", "openai_compatible"):
            raise ConfigurationError(f"Unknown LLM provider: {self.llm_provider!r}")
        if self.speech_provider not in ("mock", "local", "openai_compatible"):
            raise ConfigurationError(f"Unknown speech provider: {self.speech_provider!r}")
        if self.vision_provider not in ("mock", "local", "http"):
            raise ConfigurationError(f"Unknown vision provider: {self.vision_provider!r}")
        if self.gesture_provider not in ("mock", "local"):
            raise ConfigurationError(f"Unknown gesture provider: {self.gesture_provider!r}")
        if self.session_ttl <= 0:
            raise ConfigurationError("session_ttl must be positive")
        if self.memory_ttl <= 0:
            raise ConfigurationError("memory_ttl must be positive")
        if self.llm_provider == "openai_compatible" and not self.llm_base_url:
            raise ConfigurationError(
                "VANTAGE_LLM_BASE_URL is required with openai_compatible provider"
            )
        if self.vision_provider == "http" and not self.vision_http_url:
            raise ConfigurationError(
                "VANTAGE_VISION_HTTP_URL is required with http vision provider"
            )

    def section(self, name: str) -> dict[str, Any]:
        """Legacy per-component config slice (nested ``MultimodalOS(config)`` dicts)."""
        value = self.extra.get(name)
        return dict(value) if isinstance(value, dict) else {}
