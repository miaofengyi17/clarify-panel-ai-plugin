"""Configuration and provider presets for the local gateway."""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

APP_DIR = Path.home() / ".clarify_panel"
CONFIG_PATH = APP_DIR / "config.json"
LOG_PATH = APP_DIR / "app.log"
DEFAULT_PORT = 8765

PROTOCOLS = ("openai", "anthropic", "gemini")


@dataclass
class ProviderProfile:
    id: str
    label: str
    protocol: str = "openai"
    base_url: str = ""
    api_key: str = ""
    models: list[str] = field(default_factory=list)
    enabled: bool = True

    def normalized(self) -> ProviderProfile:
        return ProviderProfile(
            id=self.id.strip().lower(),
            label=self.label.strip() or self.id,
            protocol=self.protocol if self.protocol in PROTOCOLS else "openai",
            base_url=(self.base_url or "").strip().rstrip("/"),
            api_key=(self.api_key or "").strip(),
            models=[str(model).strip() for model in self.models if str(model).strip()],
            enabled=bool(self.enabled),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "protocol": self.protocol,
            "base_url": self.base_url,
            "api_key": self.api_key,
            "models": list(self.models),
            "enabled": self.enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProviderProfile:
        return cls(
            id=str(data.get("id") or "custom"),
            label=str(data.get("label") or data.get("id") or "Custom"),
            protocol=str(data.get("protocol") or "openai"),
            base_url=str(data.get("base_url") or ""),
            api_key=str(data.get("api_key") or ""),
            models=[str(item) for item in (data.get("models") or [])],
            enabled=bool(data.get("enabled", True)),
        ).normalized()


@dataclass
class AppConfig:
    port: int = DEFAULT_PORT
    host: str = "127.0.0.1"
    default_provider: str = "deepseek"
    topmost: bool = True
    providers: dict[str, ProviderProfile] = field(default_factory=dict)
    version: int = 1

    def profile(self, provider_id: str) -> ProviderProfile | None:
        return self.providers.get((provider_id or "").lower())

    def enabled_profiles(self) -> list[ProviderProfile]:
        return [profile for profile in self.providers.values() if profile.enabled]

    def with_missing_presets(self) -> AppConfig:
        defaults = default_config()
        for provider_id, preset in PRESETS.items():
            if provider_id in self.providers:
                profile = self.providers[provider_id]
                if not profile.base_url:
                    profile.base_url = str(preset["base_url"])
                if not profile.models:
                    profile.models = list(preset["models"])
                if not profile.label:
                    profile.label = str(preset["label"])
                env_key = str(preset.get("env") or "")
                if not profile.api_key and env_key:
                    profile.api_key = os.environ.get(env_key, "")
                self.providers[provider_id] = profile.normalized()
            else:
                self.providers[provider_id] = defaults.providers[provider_id]
        if self.default_provider not in self.providers:
            self.default_provider = "deepseek"
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "port": self.port,
            "host": self.host,
            "default_provider": self.default_provider,
            "topmost": self.topmost,
            "providers": {key: profile.to_dict() for key, profile in self.providers.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        raw = data.get("providers")
        providers: dict[str, ProviderProfile] = {}
        if isinstance(raw, dict):
            for key, value in raw.items():
                if isinstance(value, dict):
                    profile = ProviderProfile.from_dict({"id": key, **value})
                    providers[profile.id] = profile
        config = cls(
            port=int(data.get("port") or DEFAULT_PORT),
            host=str(data.get("host") or "127.0.0.1"),
            default_provider=str(data.get("default_provider") or "deepseek"),
            topmost=bool(data.get("topmost", True)),
            providers=providers,
            version=int(data.get("version") or 1),
        )
        return config.with_missing_presets()


PRESETS: dict[str, dict[str, Any]] = {
    "deepseek": {
        "label": "DeepSeek",
        "protocol": "openai",
        "base_url": "https://api.deepseek.com/v1",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "env": "DEEPSEEK_API_KEY",
    },
    "openai": {
        "label": "OpenAI / ChatGPT API",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "o4-mini"],
        "env": "OPENAI_API_KEY",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com",
        "models": [
            "claude-sonnet-4-5",
            "claude-3-7-sonnet-latest",
            "claude-3-5-haiku-latest",
        ],
        "env": "ANTHROPIC_API_KEY",
    },
    "gemini": {
        "label": "Google Gemini",
        "protocol": "gemini",
        "base_url": "https://generativelanguage.googleapis.com",
        "models": ["gemini-2.0-flash", "gemini-2.0-flash-lite", "gemini-1.5-pro"],
        "env": "GEMINI_API_KEY",
    },
    "qwen": {
        "label": "通义千问 / 阿里云百炼",
        "protocol": "openai",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo"],
        "env": "DASHSCOPE_API_KEY",
    },
    "moonshot": {
        "label": "月之暗面 Kimi",
        "protocol": "openai",
        "base_url": "https://api.moonshot.cn/v1",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k", "kimi-latest"],
        "env": "MOONSHOT_API_KEY",
    },
    "zhipu": {
        "label": "智谱 GLM",
        "protocol": "openai",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "models": ["glm-4-flash", "glm-4-plus", "glm-4-air"],
        "env": "ZHIPU_API_KEY",
    },
    "siliconflow": {
        "label": "硅基流动 SiliconFlow",
        "protocol": "openai",
        "base_url": "https://api.siliconflow.cn/v1",
        "models": ["deepseek-ai/DeepSeek-V3", "Qwen/Qwen2.5-72B-Instruct"],
        "env": "SILICONFLOW_API_KEY",
    },
    "openrouter": {
        "label": "OpenRouter",
        "protocol": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "models": [
            "openai/gpt-4o-mini",
            "anthropic/claude-3.5-sonnet",
            "google/gemini-2.0-flash-001",
        ],
        "env": "OPENROUTER_API_KEY",
    },
    "groq": {
        "label": "Groq",
        "protocol": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "models": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
        "env": "GROQ_API_KEY",
    },
    "mistral": {
        "label": "Mistral AI",
        "protocol": "openai",
        "base_url": "https://api.mistral.ai/v1",
        "models": ["mistral-large-latest", "mistral-small-latest"],
        "env": "MISTRAL_API_KEY",
    },
    "xai": {
        "label": "xAI Grok",
        "protocol": "openai",
        "base_url": "https://api.x.ai/v1",
        "models": ["grok-3-mini", "grok-2-latest"],
        "env": "XAI_API_KEY",
    },
    "ollama": {
        "label": "Ollama（本地）",
        "protocol": "openai",
        "base_url": "http://localhost:11434/v1",
        "models": ["qwen2.5-coder:7b", "llama3.1:8b"],
        "env": "",
    },
    "lmstudio": {
        "label": "LM Studio（本地）",
        "protocol": "openai",
        "base_url": "http://localhost:1234/v1",
        "models": ["local-model"],
        "env": "",
    },
    "custom": {
        "label": "自定义 OpenAI 兼容",
        "protocol": "openai",
        "base_url": "",
        "models": [],
        "env": "",
    },
}


def default_config() -> AppConfig:
    providers = {}
    for provider_id, preset in PRESETS.items():
        env_key = str(preset.get("env") or "")
        providers[provider_id] = ProviderProfile(
            id=provider_id,
            label=str(preset["label"]),
            protocol=str(preset["protocol"]),
            base_url=str(preset["base_url"]),
            api_key=os.environ.get(env_key, "") if env_key else "",
            models=list(preset["models"]),
            enabled=True,
        )
    return AppConfig(providers=providers)


def ensure_app_dir() -> Path:
    APP_DIR.mkdir(parents=True, exist_ok=True)
    return APP_DIR


def secure_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
    if os.name != "nt":
        try:
            path.chmod(stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass


def load_config(path: Path = CONFIG_PATH) -> AppConfig:
    ensure_app_dir()
    if not path.is_file():
        return default_config()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return default_config()
        return AppConfig.from_dict(raw)
    except (OSError, ValueError, TypeError):
        return default_config()


def save_config(config: AppConfig, path: Path = CONFIG_PATH) -> None:
    secure_write(path, json.dumps(config.to_dict(), ensure_ascii=False, indent=2) + "\n")


def redact_secret(value: str) -> str:
    if not value:
        return "未设置"
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:4]}…{value[-4:]}"
