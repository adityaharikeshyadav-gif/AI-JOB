"""OpenAI-compatible / FreeLLM API plugin (OpenRouter, Groq, Kilo, OVH, OpenAI, vLLM, LM Studio)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from .base import LLMPlugin


class OpenAICompatPlugin(LLMPlugin):
    plugin_id = "freellm_openai"
    name = "FreeLLM / OpenAI-Compatible API"
    description = (
        "Works with FreeLLM API, OpenRouter, Groq, Kilo, OVH AI Endpoints, OpenAI, "
        "or any OpenAI-compatible /v1/chat/completions server."
    )
    default_config = {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "model": "meta-llama/llama-3.3-70b-instruct:free",
        "temperature": 0.3,
    }
    config_fields = [
        {"key": "base_url", "label": "API Base URL", "type": "text", "placeholder": "https://openrouter.ai/api/v1"},
        {"key": "api_key", "label": "API Key (stored locally, never committed)", "type": "password", "placeholder": "sk-..."},
        {"key": "model", "label": "Model ID", "type": "text", "placeholder": "meta-llama/llama-3.3-70b-instruct:free"},
        {"key": "temperature", "label": "Temperature", "type": "number", "placeholder": "0.3"},
    ]

    def _clean_url(self, config: dict[str, Any]) -> str:
        return str(config.get("base_url") or self.default_config["base_url"]).rstrip("/")

    def _resolve_key(self, config: dict[str, Any]) -> str:
        return str(config.get("api_key") or os.environ.get("FREELLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()

    def _headers(self, config: dict[str, Any]) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        api_key = self._resolve_key(config)
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def health_check(self, config: dict[str, Any]) -> dict[str, Any]:
        url = f"{self._clean_url(config)}/models"
        req = urllib.request.Request(url, headers=self._headers(config), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("id", "") for m in data.get("data", []) if isinstance(m, dict) and m.get("id")]
            return {
                "ok": True,
                "message": f"Connected ({len(models)} model(s) listed).",
                "models": models[:30],
            }
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:300]
            return {"ok": False, "message": f"HTTP {exc.code} from {url}: {body}", "models": []}
        except urllib.error.URLError as exc:
            return {"ok": False, "message": f"Cannot reach {url}: {exc}", "models": []}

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
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(config),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"Provider HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Failed to reach {base_url}: {exc}") from exc

        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            text = str(msg.get("content") or choices[0].get("text") or "")
        return {"text": text.strip(), "model": model, "provider": self.plugin_id}
