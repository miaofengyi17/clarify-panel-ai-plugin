"""Thread-safe state shared by the FastAPI gateway and the desktop panel."""

from __future__ import annotations

import copy
import threading

from .models import Panel, Snapshot, now_iso


class GatewayState:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._version = 0
        self._session_id = ""
        self._provider = ""
        self._model = ""
        self._panel: dict | None = None
        self._status = "等待 AI 客户端请求"
        self._error = ""
        self._request_count = 0
        self._updated_at = ""
        self._pending: dict[str, dict] = {}

    def _bump(self) -> None:
        self._version += 1
        self._updated_at = now_iso()

    def record_request(self, session_id: str, provider: str, model: str, injected: bool) -> None:
        with self._lock:
            self._session_id = session_id
            self._provider = provider
            self._model = model
            self._error = ""
            self._request_count += 1
            self._status = "已注入澄清回答，等待模型…" if injected else f"正在等待 {model} 回答…"
            self._bump()

    def record_panel(self, session_id: str, panel: Panel) -> None:
        with self._lock:
            self._session_id = session_id
            self._panel = copy.deepcopy(panel.to_dict())
            self._pending.pop(session_id, None)
            self._error = ""
            self._status = "已同步本轮理解"
            self._bump()

    def record_no_panel(self, session_id: str, reason: str = "") -> None:
        with self._lock:
            self._session_id = session_id
            self._error = reason
            self._status = "本轮回答没有附带面板"
            self._bump()

    def record_error(self, session_id: str, message: str) -> None:
        with self._lock:
            self._session_id = session_id or self._session_id
            self._error = message
            self._status = "模型服务返回错误"
            self._bump()

    def record_tool_call(self, session_id: str) -> None:
        with self._lock:
            self._session_id = session_id
            self._status = "模型正在调用工具…"
            self._error = ""
            self._bump()

    def record_answers(self, answers: dict[str, str]) -> bool:
        with self._lock:
            if not self._session_id or not self._panel:
                return False
            if not any(str(value).strip() for value in answers.values()):
                return False
            self._pending[self._session_id] = {
                "answers": {str(key): str(value).strip() for key, value in answers.items() if str(value).strip()},
                "questions": list(self._panel.get("questions") or []),
            }
            self._status = "回答已记录；请在 AI 客户端发送下一条消息"
            self._error = ""
            self._bump()
            return True

    def record_correction(self, text: str) -> bool:
        with self._lock:
            if not self._session_id or not str(text).strip():
                return False
            entry = self._pending.setdefault(self._session_id, {"answers": {}, "questions": []})
            entry["correction"] = str(text).strip()
            self._status = "纠偏已记录；请在 AI 客户端发送下一条消息"
            self._error = ""
            self._bump()
            return True

    def consume_pending(self, session_id: str) -> tuple[dict[str, str], str, list[dict]]:
        with self._lock:
            entry = self._pending.pop(session_id, None) or {}
            answers = dict(entry.get("answers") or {})
            correction = str(entry.get("correction") or "")
            questions = list(entry.get("questions") or [])
            if answers or correction:
                self._status = "回答已注入，等待模型更新面板…"
                self._bump()
            return answers, correction, questions

    def session_id(self) -> str:
        with self._lock:
            return self._session_id

    def clear(self) -> None:
        with self._lock:
            self._panel = None
            self._pending.clear()
            self._error = ""
            self._status = "等待 AI 客户端请求"
            self._bump()

    def snapshot(self) -> Snapshot:
        with self._lock:
            session = self._session_id
            pending = self._pending.get(session, {}) if session else {}
            return Snapshot(
                version=self._version,
                session_id=session,
                provider=self._provider,
                model=self._model,
                panel=copy.deepcopy(self._panel),
                pending_answers=bool(pending.get("answers")),
                pending_correction=bool(pending.get("correction")),
                status=self._status,
                error=self._error,
                request_count=self._request_count,
                updated_at=self._updated_at,
            )
