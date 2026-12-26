"""Base interface for LLM provider plugins."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class LLMPlugin(ABC):
    """Abstract base class for pluggable LLM backends (Ollama, FreeLLM API, etc.)."""

    plugin_id: str = ""
    name: str = ""
    description: str = ""
    default_config: dict[str, Any] = {}
    config_fields: list[dict[str, Any]] = []

    @abstractmethod
    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        """Run a completion and return {'text': str, 'model': str, 'provider': str}."""

    @abstractmethod
    def health_check(self, config: dict[str, Any]) -> dict[str, Any]:
        """Verify connectivity and return {'ok': bool, 'message': str, 'models': list[str]}."""

    def metadata(self) -> dict[str, Any]:
        return {
            "id": self.plugin_id,
            "name": self.name,
            "description": self.description,
            "default_config": dict(self.default_config),
            "config_fields": list(self.config_fields),
        }
