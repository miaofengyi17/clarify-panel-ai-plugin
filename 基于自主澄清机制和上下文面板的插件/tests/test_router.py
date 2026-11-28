from __future__ import annotations

import unittest

from clarify_panel.config import AppConfig, ProviderProfile
from clarify_panel.router import Router


def make_config() -> AppConfig:
    return AppConfig(
        default_provider="deepseek",
        providers={
            "deepseek": ProviderProfile(
                id="deepseek",
                label="DeepSeek",
                protocol="openai",
                base_url="https://api.deepseek.com/v1",
                api_key="deep-key",
                models=["deepseek-chat"],
            ),
            "openai": ProviderProfile(
                id="openai",
                label="OpenAI",
                protocol="openai",
                base_url="https://api.openai.com/v1",
                api_key="open-key",
                models=["gpt-4o-mini"],
            ),
            "anthropic": ProviderProfile(
                id="anthropic",
                label="Claude",
                protocol="anthropic",
                base_url="https://api.anthropic.com",
                api_key="anth-key",
                models=["claude-sonnet-4-5"],
            ),
            "ollama": ProviderProfile(
                id="ollama",
                label="Ollama",
                protocol="openai",
                base_url="http://localhost:11434/v1",
                api_key="",
                models=["qwen2.5-coder:7b"],
            ),
        },
    )


class RouterTests(unittest.TestCase):
    def test_exact_model(self) -> None:
        route = Router(make_config()).resolve("gpt-4o-mini")
        self.assertEqual(route.profile.id, "openai")
        self.assertEqual(route.api_key, "open-key")

    def test_provider_prefix(self) -> None:
        route = Router(make_config()).resolve("anthropic/claude-sonnet-4-5")
        self.assertEqual(route.profile.id, "anthropic")
        self.assertEqual(route.upstream_model, "claude-sonnet-4-5")

    def test_heuristic(self) -> None:
        route = Router(make_config()).resolve("gpt-4o")
        self.assertEqual(route.profile.id, "openai")
        route = Router(make_config()).resolve("deepseek-reasoner")
        self.assertEqual(route.profile.id, "deepseek")

    def test_default_provider(self) -> None:
        route = Router(make_config()).resolve("some-unknown-model")
        self.assertEqual(route.profile.id, "deepseek")
        self.assertEqual(route.upstream_model, "some-unknown-model")

    def test_incoming_key_for_local_provider(self) -> None:
        route = Router(make_config()).resolve("qwen2.5-coder:7b")
        self.assertEqual(route.profile.id, "ollama")
        self.assertEqual(route.api_key, "")

    def test_incoming_key_when_profile_empty(self) -> None:
        config = make_config()
        config.providers["openai"].api_key = ""
        route = Router(config).resolve("gpt-4o-mini", {"authorization": "Bearer client-key"})
        self.assertEqual(route.api_key, "client-key")


if __name__ == "__main__":
    unittest.main()
