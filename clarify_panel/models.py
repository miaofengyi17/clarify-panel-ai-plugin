"""Data models shared by the local gateway and the desktop panel."""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any


def _text(value: Any, limit: int = 400) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = "；".join(str(item) for item in value)
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())[:limit]


def _items(value: Any, limit: int = 8, item_limit: int = 260) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw = [part.strip(" -•\t") for part in value.replace("；", "\n").splitlines()]
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raw = [value]
    result: list[str] = []
    for item in raw:
        if isinstance(item, dict):
            title = item.get("title") or item.get("topic") or item.get("name") or item.get("text") or ""
            detail = item.get("detail") or item.get("why") or item.get("description") or ""
            item = f"{title}：{detail}" if title and detail else title or detail
        text = _text(item, item_limit)
        if text and text not in result:
            result.append(text)
        if len(result) >= limit:
            break
    return result


@dataclass
class Question:
    qid: str
    question: str
    why: str = ""
    options: list[str] = field(default_factory=list)
    recommended: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.qid,
            "question": self.question,
            "why": self.why,
            "options": list(self.options),
            "recommended": self.recommended,
        }


@dataclass
class Panel:
    task: str = ""
    understanding: str = ""
    memory: list[str] = field(default_factory=list)
    done: list[str] = field(default_factory=list)
    knowledge: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    questions: list[Question] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task": self.task,
            "understanding": self.understanding,
            "memory": list(self.memory),
            "done": list(self.done),
            "knowledge": list(self.knowledge),
            "risks": list(self.risks),
            "questions": [question.to_dict() for question in self.questions],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Panel:
        questions = []
        raw_questions = data.get("questions") or data.get("clarifications") or []
        if isinstance(raw_questions, list):
            for index, raw in enumerate(raw_questions[:3]):
                if not isinstance(raw, dict):
                    continue
                question = _text(raw.get("question") or raw.get("title"), 600)
                if not question:
                    continue
                options = _items(raw.get("options") or raw.get("choices"), limit=4, item_limit=240)
                recommended = _text(raw.get("recommended"), 240)
                if recommended and recommended not in options:
                    options.insert(0, recommended)
                if not recommended and options:
                    recommended = options[0]
                questions.append(
                    Question(
                        qid=_text(raw.get("id") or f"q{index + 1}", 32) or f"q{index + 1}",
                        question=question,
                        why=_text(raw.get("why") or raw.get("reason"), 600),
                        options=options,
                        recommended=recommended,
                    )
                )
        return cls(
            task=_text(data.get("task") or data.get("goal"), 600),
            understanding=_text(data.get("understanding") or data.get("summary"), 1800),
            memory=_items(data.get("memory") or data.get("context"), 8),
            done=_items(data.get("done") or data.get("solved") or data.get("completed"), 8),
            knowledge=_items(data.get("knowledge") or data.get("notes"), 8),
            risks=_items(data.get("risks") or data.get("uncertainties"), 5),
            questions=questions,
        )


@dataclass
class Snapshot:
    """A thread-safe UI snapshot of gateway state."""

    version: int = 0
    session_id: str = ""
    provider: str = ""
    model: str = ""
    panel: dict[str, Any] | None = None
    pending_answers: bool = False
    pending_correction: bool = False
    status: str = "等待 AI 客户端请求"
    error: str = ""
    request_count: int = 0
    updated_at: str = ""


def now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")
