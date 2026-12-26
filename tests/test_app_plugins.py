"""Tests for the LLM plugin system and app_server prompt injection."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import app_server  # noqa: E402
from plugins.ollama_plugin import OllamaPlugin  # noqa: E402
from plugins.openai_compat_plugin import OpenAICompatPlugin  # noqa: E402
from plugins.registry import discover_plugins, mask_config  # noqa: E402


class TestPluginsAndServer(unittest.TestCase):
    def test_discover_builtin_plugins(self) -> None:
        plugins = discover_plugins()
        self.assertIn("ollama", plugins)
        self.assertIn("freellm_openai", plugins)

    def test_mask_config_hides_api_keys(self) -> None:
        masked = mask_config({
            "base_url": "https://openrouter.ai/api/v1",
            "api_key": "sk-1234567890abcdef",
            "model": "llama-3.3",
        })
        self.assertEqual(masked["base_url"], "https://openrouter.ai/api/v1")
        self.assertNotIn("1234567890abcd", masked["api_key"])
        self.assertTrue(masked["api_key"].startswith("sk-1"))

    def test_backend_prompt_exists_and_builds_user_prompt(self) -> None:
        sys_prompt = app_server.load_system_prompt()
        self.assertIn("Strict Factual Accuracy", sys_prompt)
        user_prompt = app_server.build_user_prompt(
            {
                "company": "Aftershoot",
                "role": "ML Intern",
                "job_description": "Build Python CV pipelines.",
                "experience": "Python Backend Intern at Deckoviz",
                "projects": "SATYAVERIFY",
                "skills": "Python, FastAPI, OpenCV",
            },
            {"name": "Aftershoot", "tier": "product", "track_record_score": 69},
        )
        self.assertIn("Aftershoot", user_prompt)
        self.assertIn("UNTRUSTED DATA", user_prompt)
        self.assertIn("SATYAVERIFY", user_prompt)

    @patch("urllib.request.urlopen")
    def test_ollama_generate_mocked(self, mock_urlopen: MagicMock) -> None:
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(
            {"message": {"content": "### 1. Fit Verdict\nStrong match"}}
        ).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        plugin = OllamaPlugin()
        res = plugin.generate(
            system_prompt="Be factual.",
            user_prompt="Role: ML Intern",
            config={"base_url": "http://localhost:11434", "model": "llama3.2"},
        )
        self.assertEqual(res["provider"], "ollama")
        self.assertIn("Strong match", res["text"])

    @patch("urllib.request.urlopen")
    def test_openai_compat_generate_mocked(self, mock_urlopen: MagicMock) -> None:
        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps(
            {"choices": [{"message": {"content": "### 1. Fit Verdict\nGreat fit"}}]}
        ).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        plugin = OpenAICompatPlugin()
        res = plugin.generate(
            system_prompt="Be factual.",
            user_prompt="Role: Python Intern",
            config={"base_url": "https://openrouter.ai/api/v1", "api_key": "sk-test", "model": "m1"},
        )
        self.assertEqual(res["provider"], "freellm_openai")
        self.assertIn("Great fit", res["text"])


if __name__ == "__main__":
    unittest.main()
