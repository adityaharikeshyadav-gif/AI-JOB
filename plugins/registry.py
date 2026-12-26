"""Auto-discovering plugin registry for LLM providers."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
from pathlib import Path
from typing import Any

from .base import LLMPlugin

_PLUGINS_DIR = Path(__file__).resolve().parent


def discover_plugins() -> dict[str, LLMPlugin]:
    """Discover and instantiate all LLMPlugin subclasses in *_plugin.py modules."""
    found: dict[str, LLMPlugin] = {}
    for module_info in pkgutil.iter_modules([str(_PLUGINS_DIR)]):
        if not module_info.name.endswith("_plugin"):
            continue
        module = importlib.import_module(f"{__package__}.{module_info.name}")
        for _, obj in inspect.getmembers(module, inspect.isclass):
            if issubclass(obj, LLMPlugin) and obj is not LLMPlugin and not inspect.isabstract(obj):
                instance = obj()
                if instance.plugin_id:
                    found[instance.plugin_id] = instance
    return found


def mask_config(config: dict[str, Any]) -> dict[str, Any]:
    """Mask sensitive fields (api_key/token/secret) before sending config to the browser."""
    masked: dict[str, Any] = {}
    for key, val in config.items():
        if any(s in key.lower() for s in ("key", "token", "secret")) and isinstance(val, str) and val:
            masked[key] = f"{val[:4]}...{val[-2:]}" if len(val) > 8 else "****"
        else:
            masked[key] = val
    return masked
