"""Model-name routing to provider profiles."""

from __future__ import annotations

from dataclasses import dataclass

from .config import AppConfig, ProviderProfile


@dataclass
class Route:
    profile: ProviderProfile
    upstream_model: str
    api_key: str


class Router:
    def __init__(self, config: AppConfig) -> None:
        self.config = config

    def resolve(self, model: str, headers: dict[str, str] | None = None) -> Route:
        requested = (model or "").strip()
        headers = headers or {}
        profile: ProviderProfile | None = None
        upstream_model = requested

        if "/" in requested:
            prefix, rest = requested.split("/", 1)
            candidate = self.config.profile(prefix)
            if candidate is not None and rest:
                profile = candidate
                upstream_model = rest

        if profile is None:
            profile = self._match_by_model(requested)
        if profile is None:
            profile = self.config.profile(self.config.default_provider) or next(
                iter(self.config.providers.values()), None
            )
        if profile is None:
            raise RuntimeError("没有可用的模型服务配置。")
        if not upstream_model:
            upstream_model = profile.models[0] if profile.models else ""
        if not upstream_model:
            raise RuntimeError(f"{profile.label} 没有配置模型名称。")
        if not profile.base_url:
            raise RuntimeError(f"{profile.label} 没有配置 Base URL。")

        key = profile.api_key or _incoming_key(headers)
        if not key and not _is_local(profile.base_url):
            raise RuntimeError(f"{profile.label} 没有 API Key；请在设置里填写，或在客户端里传入。")
        return Route(profile=profile, upstream_model=upstream_model, api_key=key)

    def _match_by_model(self, model: str) -> ProviderProfile | None:
        if not model:
            return None
        lowered = model.lower()
        for profile in self.config.enabled_profiles():
            for candidate in profile.models:
                if lowered == candidate.lower():
                    return profile
        for profile in self.config.enabled_profiles():
            if any(
                lowered.startswith(candidate.lower()) or candidate.lower().startswith(lowered)
                for candidate in profile.models
            ):
                return profile
        heuristics = (
            ("deepseek", ("deepseek-",)),
            ("openai", ("gpt-", "o1", "o3", "o4", "chatgpt")),
            ("anthropic", ("claude-",)),
            ("gemini", ("gemini-",)),
            ("qwen", ("qwen-", "qwq-")),
            ("moonshot", ("moonshot-", "kimi-")),
            ("zhipu", ("glm-",)),
            ("mistral", ("mistral-", "codestral-")),
            ("xai", ("grok-",)),
            ("groq", ("llama-3", "mixtral-")),
        )
        for provider_id, prefixes in heuristics:
            if lowered.startswith(prefixes):
                profile = self.config.profile(provider_id)
                if profile and profile.enabled:
                    return profile
        return None

    def model_ids(self) -> list[str]:
        ids: list[str] = []
        for profile in self.config.enabled_profiles():
            for model in profile.models:
                ids.append(f"{profile.id}/{model}")
                if model not in ids:
                    ids.append(model)
        return ids


def _incoming_key(headers: dict[str, str]) -> str:
    authorization = headers.get("authorization") or headers.get("Authorization") or ""
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    for name in ("x-api-key", "x-goog-api-key", "api-key"):
        value = headers.get(name) or headers.get(name.title())
        if value:
            return value.strip()
    return ""


def _is_local(base_url: str) -> bool:
    lowered = (base_url or "").lower()
    return "localhost" in lowered or "127.0.0.1" in lowered or "0.0.0.0" in lowered
