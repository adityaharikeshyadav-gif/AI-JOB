"""Local Ollama LLM plugin (zero external dependencies)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from .base import LLMPlugin


class OllamaPlugin(LLMPlugin):
    plugin_id = "ollama"
    name = "Ollama (Local)"
    description = "Run any local open-source model via Ollama (no API key or rate limits)."
    default_config = {
        "base_url": "http://localhost:11434",
        "model": "llama3.2",
        "temperature": 0.3,
    }
    config_fields = [
        {"key": "base_url", "label": "Ollama Base URL", "type": "text", "placeholder": "http://localhost:11434"},
        {"key": "model", "label": "Model Name", "type": "text", "placeholder": "llama3.2 / qwen2.5 / mistral"},
        {"key": "temperature", "label": "Temperature", "type": "number", "placeholder": "0.3"},
    ]

    def _clean_url(self, config: dict[str, Any]) -> str:
        return str(config.get("base_url") or self.default_config["base_url"]).rstrip("/")

    def health_check(self, config: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._clean_url(config)}/api/tags"
        try:
            with urllib.request.urlopen(url, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return {
                "ok": True,
                "message": f"Connected to Ollama ({len(models)} local model(s) found).",
                "models": models,
            }
        except urllib.error.URLError as exc:
            return {"ok": False, "message": f"Cannot reach Ollama at {url}: {exc}", "models": []}
        except Exception as exc:  # pragma: no cover - defensive
            return {"ok": False, "message": f"Ollama check failed: {exc}", "models": []}

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        config: dict[str, Any],
    ) -> dict[str, Any]:
        base_url = self._clean_url(config)
        model = str(config.get("model") or self.default_config["model"]).strip()
        temperature = float(config.get("temperature") or self.default_config["temperature"])
        payload = {
            "model": model,
            "stream": False,
            "options": {"temperature": temperature},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            f"{base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"Ollama HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Failed to connect to Ollama at {base_url}: {exc}") from exc

        text = (data.get("message") or {}).get("content") or data.get("response") or ""
        return {"text": text.strip(), "model": model, "provider": self.plugin_id}
