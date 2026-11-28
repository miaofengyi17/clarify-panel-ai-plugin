"""Local OpenAI-compatible gateway that injects the ClarifyPanel protocol.

The gateway is intentionally stateless at the HTTP layer: it receives the full
chat history from the client (the standard OpenAI format), injects a hidden
system protocol and any panel answers, calls the upstream provider, strips the
panel JSON from the visible answer, and publishes the panel to the desktop UI.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .config import AppConfig, ProviderProfile
from .models import Panel
from .protocol import (
    StreamingPanelFilter,
    build_answers_block,
    build_correction_block,
    inject_protocol,
    parse_panel,
    strip_panel,
)
from .router import Route, Router
from .state import GatewayState


class GatewayError(RuntimeError):
    def __init__(self, message: str, status: int = 502, kind: str = "upstream_error") -> None:
        super().__init__(message)
        self.status = status
        self.kind = kind


def _error_body(message: str, kind: str = "upstream_error") -> dict[str, Any]:
    return {"error": {"message": message, "type": kind, "code": kind}}


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "".join(parts)
    return ""


def session_fingerprint(messages: list[dict[str, Any]]) -> str:
    """Stable-enough conversation key for clients that resend full history."""
    seed = ""
    for message in messages:
        if message.get("role") == "user" and _content_text(message.get("content")):
            seed = _content_text(message.get("content"))
            break
    if not seed:
        for message in messages:
            if message.get("role") in ("system", "developer"):
                seed = _content_text(message.get("content"))
                break
    if not seed:
        seed = json.dumps(messages[:2], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest()[:16]


class GatewayEngine:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.state = GatewayState()
        self.router = Router(config)

    def update_config(self, config: AppConfig) -> None:
        self.config = config
        self.router = Router(config)

    async def handle_chat(self, payload: dict[str, Any], headers: dict[str, str]) -> Response:
        messages = payload.get("messages")
        if not isinstance(messages, list) or not messages:
            raise GatewayError("请求缺少 messages。", 400, "invalid_request")
        model = str(payload.get("model") or "")
        session_id = session_fingerprint(messages)
        route = self.router.resolve(model, headers)
        answers, correction, questions = self.state.consume_pending(session_id)
        answers_block = build_answers_block(answers, questions) if answers else ""
        correction_block = build_correction_block(correction) if correction else ""
        injected = inject_protocol(messages, answers_block, correction_block)
        self.state.record_request(
            session_id,
            route.profile.id,
            route.upstream_model,
            bool(answers_block or correction_block),
        )
        if route.profile.protocol == "openai":
            return await self._openai(route, payload, injected, model, session_id)
        if route.profile.protocol == "anthropic":
            return await self._anthropic(route, payload, injected, model, session_id)
        return await self._gemini(route, payload, injected, model, session_id)

    # ------------------------------------------------------------------ OpenAI
    async def _openai(
        self,
        route: Route,
        payload: dict[str, Any],
        messages: list[dict[str, Any]],
        client_model: str,
        session_id: str,
    ) -> Response:
        upstream_payload = dict(payload)
        upstream_payload["messages"] = messages
        upstream_payload["model"] = route.upstream_model
        url = _openai_url(route.profile.base_url)
        headers = {"Content-Type": "application/json"}
        if route.api_key:
            headers["Authorization"] = f"Bearer {route.api_key}"
        timeout = httpx.Timeout(150.0, connect=20.0)
        if payload.get("stream"):
            return StreamingResponse(
                self._openai_stream(url, headers, upstream_payload, client_model, session_id),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            try:
                response = await client.post(url, headers=headers, json=upstream_payload)
            except httpx.HTTPError as exc:
                raise GatewayError(f"无法连接 {route.profile.label}：{exc}", 502, "network") from exc
        if response.status_code >= 400:
            message = _upstream_error_message(response)
            self.state.record_error(
                session_id,
                f"{route.profile.label} 返回 HTTP {response.status_code}：{message}",
            )
            return JSONResponse(
                _error_body(
                    f"{route.profile.label} 返回 HTTP {response.status_code}：{message}",
                    "upstream_error",
                ),
                status_code=response.status_code,
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise GatewayError(f"{route.profile.label} 返回了非 JSON 响应。", 502, "protocol") from exc
        if not isinstance(data, dict):
            raise GatewayError(f"{route.profile.label} 返回了无法识别的响应。", 502, "protocol")
        self._consume_openai_json(data, session_id, client_model)
        return JSONResponse(data)

    def _consume_openai_json(self, data: dict[str, Any], session_id: str, client_model: str) -> None:
        panel: Panel | None = None
        has_content = False
        has_tool_call = False
        choices = data.get("choices")
        if isinstance(choices, list):
            for choice in choices:
                if not isinstance(choice, dict):
                    continue
                message = choice.get("message")
                if not isinstance(message, dict):
                    continue
                if message.get("tool_calls") or message.get("function_call"):
                    has_tool_call = True
                content = message.get("content")
                if isinstance(content, str) and content.strip():
                    has_content = True
                    parsed = parse_panel(content)
                    if parsed:
                        panel = parsed
                    message["content"] = strip_panel(content)
        data["model"] = client_model or data.get("model", "")
        if panel:
            self.state.record_panel(session_id, panel)
        elif has_content and not has_tool_call:
            self.state.record_no_panel(session_id, "模型返回了回答，但没有附带 clarify-panel 块。")
        elif has_tool_call:
            self.state.record_tool_call(session_id)

    async def _openai_stream(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        client_model: str,
        session_id: str,
    ) -> AsyncIterator[bytes]:
        full_content = ""
        panel_filter = StreamingPanelFilter()
        finish_chunk: dict[str, Any] | None = None
        last_id = f"chatcmpl-{uuid.uuid4().hex[:16]}"
        created = int(time.time())
        emitted_any = False
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(180.0, connect=20.0)) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code >= 400:
                        body = await response.aread()
                        message = body.decode("utf-8", errors="replace")[:500]
                        self.state.record_error(
                            session_id,
                            f"上游返回 HTTP {response.status_code}：{message}",
                        )
                        yield _sse(
                            {
                                "error": {
                                    "message": f"上游返回 HTTP {response.status_code}：{message}",
                                    "type": "upstream_error",
                                }
                            }
                        )
                        yield b"data: [DONE]\n\n"
                        return
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        raw = line[5:].strip()
                        if not raw:
                            continue
                        if raw == "[DONE]":
                            break
                        try:
                            chunk = json.loads(raw)
                        except ValueError:
                            continue
                        if not isinstance(chunk, dict):
                            continue
                        chunk["model"] = client_model or chunk.get("model", "")
                        last_id = str(chunk.get("id") or last_id)
                        created = int(chunk.get("created") or created)
                        choices = chunk.get("choices")
                        if isinstance(choices, list):
                            for choice in choices:
                                if not isinstance(choice, dict):
                                    continue
                                delta = choice.get("delta")
                                if not isinstance(delta, dict):
                                    continue
                                content = delta.get("content")
                                if isinstance(content, str):
                                    full_content += content
                                    forwarded = panel_filter.feed(content)
                                    if forwarded:
                                        delta["content"] = forwarded
                                        emitted_any = True
                                    else:
                                        delta.pop("content", None)
                                if choice.get("finish_reason") is not None:
                                    finish_chunk = chunk
                        if finish_chunk is chunk:
                            continue
                        if choices:
                            yield _sse(chunk)
                            emitted_any = True
        except asyncio.CancelledError:
            raise
        except httpx.HTTPError as exc:
            self.state.record_error(session_id, f"流式连接失败：{exc}")
            yield _sse({"error": {"message": f"流式连接失败：{exc}", "type": "network"}})
            yield b"data: [DONE]\n\n"
            return

        tail = panel_filter.flush()
        if tail:
            yield _sse(
                {
                    "id": last_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": client_model,
                    "choices": [{"index": 0, "delta": {"content": tail}, "finish_reason": None}],
                }
            )
            emitted_any = True
        if not emitted_any:
            yield _sse(
                {
                    "id": last_id,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": client_model,
                    "choices": [
                        {
                            "index": 0,
                            "delta": {"role": "assistant"},
                            "finish_reason": None,
                        }
                    ],
                }
            )
        panel = parse_panel(full_content)
        if panel:
            self.state.record_panel(session_id, panel)
        elif full_content.strip():
            self.state.record_no_panel(session_id, "模型返回了回答，但没有附带 clarify-panel 块。")
        if finish_chunk is not None:
            finish_chunk["model"] = client_model or finish_chunk.get("model", "")
            yield _sse(finish_chunk)
        yield _sse(
            {
                "id": last_id,
                "object": "chat.completion.chunk",
                "created": created,
                "model": client_model,
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
        )
        yield b"data: [DONE]\n\n"

    # -------------------------------------------------------------- Anthropic
    async def _anthropic(
        self,
        route: Route,
        payload: dict[str, Any],
        messages: list[dict[str, Any]],
        client_model: str,
        session_id: str,
    ) -> Response:
        if payload.get("tools"):
            raise GatewayError(
                "当前 Claude 原生适配器暂不支持工具调用；请把该客户端切到 OpenAI 兼容上游，或使用 OpenRouter。",
                400,
                "unsupported_tools",
            )
        system, converted = _anthropic_messages(messages)
        native = {
            "model": route.upstream_model,
            "max_tokens": int(payload.get("max_tokens") or 4096),
            "messages": converted,
            "temperature": payload.get("temperature", 0.2),
        }
        if system:
            native["system"] = system
        if payload.get("top_p") is not None:
            native["top_p"] = payload["top_p"]
        if payload.get("stop"):
            native["stop_sequences"] = payload["stop"]
        headers = {
            "Content-Type": "application/json",
            "x-api-key": route.api_key,
            "anthropic-version": "2023-06-01",
        }
        response = await self._post_native(_anthropic_url(route.profile.base_url), headers, native, route.profile)
        content = _anthropic_text(response)
        panel = parse_panel(content)
        if panel:
            self.state.record_panel(session_id, panel)
        elif content.strip():
            self.state.record_no_panel(session_id, "模型返回了回答，但没有附带 clarify-panel 块。")
        clean = strip_panel(content)
        data = _openai_response(client_model, clean, response)
        if payload.get("stream"):
            return StreamingResponse(self._synthesize_stream(data, clean), media_type="text/event-stream")
        return JSONResponse(data)

    # ------------------------------------------------------------------ Gemini
    async def _gemini(
        self,
        route: Route,
        payload: dict[str, Any],
        messages: list[dict[str, Any]],
        client_model: str,
        session_id: str,
    ) -> Response:
        if payload.get("tools"):
            raise GatewayError(
                "当前 Gemini 原生适配器暂不支持工具调用；请使用 OpenAI 兼容上游或 OpenRouter。",
                400,
                "unsupported_tools",
            )
        system, contents = _gemini_messages(messages)
        native: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": payload.get("temperature", 0.2),
                "maxOutputTokens": int(payload.get("max_tokens") or 4096),
            },
        }
        if system:
            native["systemInstruction"] = {"parts": [{"text": system}]}
        url = _gemini_url(route.profile.base_url, route.upstream_model)
        headers = {"Content-Type": "application/json", "x-goog-api-key": route.api_key}
        response = await self._post_native(url, headers, native, route.profile)
        content = _gemini_text(response)
        panel = parse_panel(content)
        if panel:
            self.state.record_panel(session_id, panel)
        elif content.strip():
            self.state.record_no_panel(session_id, "模型返回了回答，但没有附带 clarify-panel 块。")
        clean = strip_panel(content)
        data = _openai_response(client_model, clean, response)
        if payload.get("stream"):
            return StreamingResponse(self._synthesize_stream(data, clean), media_type="text/event-stream")
        return JSONResponse(data)

    async def _post_native(
        self,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
        profile: ProviderProfile,
    ) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=httpx.Timeout(150.0, connect=20.0), follow_redirects=True) as client:
            try:
                response = await client.post(url, headers=headers, json=payload)
            except httpx.HTTPError as exc:
                raise GatewayError(f"无法连接 {profile.label}：{exc}", 502, "network") from exc
        if response.status_code >= 400:
            raise GatewayError(
                f"{profile.label} 返回 HTTP {response.status_code}：{_upstream_error_message(response)}",
                response.status_code,
                "upstream_error",
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise GatewayError(f"{profile.label} 返回了非 JSON 响应。", 502, "protocol") from exc
        if not isinstance(data, dict):
            raise GatewayError(f"{profile.label} 返回了无法识别的响应。", 502, "protocol")
        return data

    async def _synthesize_stream(self, data: dict[str, Any], text: str) -> AsyncIterator[bytes]:
        base = {
            "id": data.get("id"),
            "object": "chat.completion.chunk",
            "created": data.get("created"),
            "model": data.get("model"),
        }
        first = dict(base)
        first["choices"] = [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}]
        yield _sse(first)
        for start in range(0, len(text), 180):
            chunk = dict(base)
            chunk["choices"] = [
                {
                    "index": 0,
                    "delta": {"content": text[start : start + 180]},
                    "finish_reason": None,
                }
            ]
            yield _sse(chunk)
        last = dict(base)
        last["choices"] = [{"index": 0, "delta": {}, "finish_reason": "stop"}]
        last["usage"] = data.get("usage")
        yield _sse(last)
        yield b"data: [DONE]\n\n"

    # ------------------------------------------------------------------ tests
    def record_answers(self, answers: dict[str, str]) -> bool:
        return self.state.record_answers(answers)

    def record_correction(self, text: str) -> bool:
        return self.state.record_correction(text)

    def snapshot(self):
        return self.state.snapshot()

    def clear(self) -> None:
        self.state.clear()

    def test_provider(self, provider_id: str) -> str:
        profile = self.config.profile(provider_id)
        if profile is None:
            raise RuntimeError("没有这个服务。")
        return self.test_profile(profile)

    def test_profile(self, profile: ProviderProfile) -> str:
        if not profile.base_url:
            raise RuntimeError("Base URL 为空。")
        key = profile.api_key
        if not key and "localhost" not in profile.base_url and "127.0.0.1" not in profile.base_url:
            raise RuntimeError("还没有填写 API Key。")
        model = profile.models[0] if profile.models else ""
        if not model:
            raise RuntimeError("没有配置模型名称。")
        with httpx.Client(timeout=httpx.Timeout(40.0, connect=10.0), follow_redirects=True) as client:
            if profile.protocol == "openai":
                response = client.post(
                    _openai_url(profile.base_url),
                    headers={
                        "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": "ping"}],
                        "max_tokens": 16,
                        "stream": False,
                    },
                )
                if response.status_code >= 400:
                    raise RuntimeError(f"HTTP {response.status_code}: {_upstream_error_message(response)}")
                data = response.json() if response.content else {}
                choices = data.get("choices") or []
                content = choices[0].get("message", {}).get("content", "") if choices else ""
                return str(content or "OK")[:100]
            if profile.protocol == "anthropic":
                response = client.post(
                    _anthropic_url(profile.base_url),
                    headers={
                        "x-api-key": key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "max_tokens": 16,
                        "messages": [{"role": "user", "content": "ping"}],
                    },
                )
                if response.status_code >= 400:
                    raise RuntimeError(f"HTTP {response.status_code}: {_upstream_error_message(response)}")
                return _anthropic_text(response.json())[:100] or "OK"
            response = client.post(
                _gemini_url(profile.base_url, model),
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json={"contents": [{"role": "user", "parts": [{"text": "ping"}]}]},
            )
            if response.status_code >= 400:
                raise RuntimeError(f"HTTP {response.status_code}: {_upstream_error_message(response)}")
            return _gemini_text(response.json())[:100] or "OK"


def create_app(engine: GatewayEngine) -> FastAPI:
    app = FastAPI(title="ClarifyPanel Gateway", version="0.3.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"ok": True, "service": "clarify-panel", "version": "0.3.0"}

    @app.get("/v1/models")
    async def models() -> dict[str, Any]:
        created = int(time.time())
        return {
            "object": "list",
            "data": [
                {
                    "id": model,
                    "object": "model",
                    "created": created,
                    "owned_by": "clarify-panel",
                }
                for model in engine.router.model_ids()
            ],
        }

    @app.post("/v1/chat/completions")
    async def chat_completions(request: Request) -> Response:
        try:
            payload = await request.json()
        except ValueError as exc:
            raise GatewayError("请求体不是合法 JSON。", 400, "invalid_request") from exc
        if not isinstance(payload, dict):
            raise GatewayError("请求体必须是 JSON 对象。", 400, "invalid_request")
        try:
            return await engine.handle_chat(payload, dict(request.headers))
        except GatewayError as exc:
            engine.state.record_error(engine.state.session_id(), str(exc))
            return JSONResponse(_error_body(str(exc), exc.kind), status_code=exc.status)
        except Exception as exc:  # noqa: BLE001 - boundary
            message = f"网关内部错误：{exc}"
            engine.state.record_error(engine.state.session_id(), message)
            return JSONResponse(_error_body(message, "gateway_error"), status_code=500)

    @app.get("/api/state")
    async def state() -> dict[str, Any]:
        snapshot = engine.snapshot()
        return {
            "version": snapshot.version,
            "session_id": snapshot.session_id,
            "provider": snapshot.provider,
            "model": snapshot.model,
            "panel": snapshot.panel,
            "pending_answers": snapshot.pending_answers,
            "pending_correction": snapshot.pending_correction,
            "status": snapshot.status,
            "error": snapshot.error,
            "request_count": snapshot.request_count,
            "updated_at": snapshot.updated_at,
        }

    @app.post("/api/answers")
    async def answers(request: Request) -> dict[str, Any]:
        payload = await request.json()
        if not isinstance(payload, dict):
            return {"ok": False, "message": "answers must be an object"}
        ok = engine.record_answers({str(key): str(value) for key, value in payload.items()})
        return {"ok": ok}

    @app.post("/api/correction")
    async def correction(request: Request) -> dict[str, Any]:
        payload = await request.json()
        text = str((payload or {}).get("text") or "")
        return {"ok": engine.record_correction(text)}

    @app.post("/api/clear")
    async def clear() -> dict[str, Any]:
        engine.clear()
        return {"ok": True}

    return app


def _openai_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    if not base:
        raise GatewayError("Base URL 为空。", 400, "invalid_config")
    parsed_path = base.split("://", 1)[-1].split("/", 1)
    if len(parsed_path) == 1 or not parsed_path[1]:
        base += "/v1"
    return base + "/chat/completions"


def _anthropic_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if base.endswith("/messages"):
        return base
    return base + ("/messages" if base.endswith("/v1") else "/v1/messages")


def _gemini_url(base_url: str, model: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if ":generateContent" in base:
        return base
    if not base.endswith(("/v1beta", "/v1")):
        base += "/v1beta"
    model = model.removeprefix("models/")
    return f"{base}/models/{model}:generateContent"


def _upstream_error_message(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return (response.text or response.reason_phrase)[:300]
    if isinstance(data, dict):
        error = data.get("error")
        if isinstance(error, dict):
            return str(error.get("message") or error)[:300]
        if isinstance(error, str):
            return error[:300]
        for key in ("message", "detail", "msg"):
            if data.get(key):
                return str(data[key])[:300]
    return json.dumps(data, ensure_ascii=False)[:300]


def _sse(data: dict[str, Any]) -> bytes:
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


def _anthropic_messages(
    messages: list[dict[str, Any]],
) -> tuple[str, list[dict[str, str]]]:
    systems: list[str] = []
    converted: list[dict[str, str]] = []
    for message in messages:
        role = message.get("role")
        content = _content_text(message.get("content"))
        if not content:
            continue
        if role in ("system", "developer"):
            systems.append(content)
        elif role in ("user", "assistant"):
            if converted and converted[-1]["role"] == role:
                converted[-1]["content"] += "\n\n" + content
            else:
                converted.append({"role": role, "content": content})
    if not converted:
        converted = [{"role": "user", "content": "ping"}]
    return "\n\n".join(systems), converted


def _gemini_messages(
    messages: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    systems: list[str] = []
    contents: list[dict[str, Any]] = []
    for message in messages:
        role = message.get("role")
        content = _content_text(message.get("content"))
        if not content:
            continue
        if role in ("system", "developer"):
            systems.append(content)
        elif role in ("user", "assistant"):
            gemini_role = "model" if role == "assistant" else "user"
            if contents and contents[-1]["role"] == gemini_role:
                contents[-1]["parts"].append({"text": content})
            else:
                contents.append({"role": gemini_role, "parts": [{"text": content}]})
    if not contents:
        contents = [{"role": "user", "parts": [{"text": "ping"}]}]
    return "\n\n".join(systems), contents


def _anthropic_text(data: dict[str, Any]) -> str:
    content = data.get("content")
    if not isinstance(content, list):
        return ""
    return "".join(
        item.get("text", "") for item in content if isinstance(item, dict) and item.get("type") == "text"
    ).strip()


def _gemini_text(data: dict[str, Any]) -> str:
    candidates = data.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        return ""
    candidate = candidates[0] if isinstance(candidates[0], dict) else {}
    content = candidate.get("content") if isinstance(candidate.get("content"), dict) else {}
    parts = content.get("parts") if isinstance(content.get("parts"), list) else []
    return "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()


def _openai_response(client_model: str, text: str, native: dict[str, Any]) -> dict[str, Any]:
    usage = native.get("usage") if isinstance(native.get("usage"), dict) else {}
    if "input_tokens" in usage or "output_tokens" in usage:
        prompt_tokens = int(usage.get("input_tokens") or 0)
        completion_tokens = int(usage.get("output_tokens") or 0)
    else:
        meta = native.get("usageMetadata") if isinstance(native.get("usageMetadata"), dict) else {}
        prompt_tokens = int(meta.get("promptTokenCount") or 0)
        completion_tokens = int(meta.get("candidatesTokenCount") or 0)
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:16]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": client_model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
