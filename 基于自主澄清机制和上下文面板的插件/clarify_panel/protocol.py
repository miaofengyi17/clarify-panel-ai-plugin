"""ClarifyPanel protocol v1: prompt, parsing, stripping and streaming filter.

The local gateway injects ``PROTOCOL_SYSTEM`` into every upstream request. The
upstream model answers normally and appends a hidden ``clarify-panel`` JSON
block; the gateway parses that block, strips it from the client-visible text,
and publishes the panel to the desktop UI.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

from .models import Panel

PROTOCOL_SYSTEM = """你是带 ClarifyPanel 的编程助手。用户正在通过一个本地网关和你对话，网关会在你的回答末尾读取一个隐藏的 JSON 面板，并把它展示在用户桌面上。这个面板用来对齐你和用户对任务的理解，不是额外的一次模型分析。

请在每次正常回答的最后，追加一个 ```clarify-panel 代码块，里面只放一个 JSON 对象：

{
  "_clarify": "v1",
  "task": "一句话说明当前任务",
  "understanding": "你当前对需求的理解，包含关键假设",
  "memory": ["你记住的用户约束、上下文或已确认信息"],
  "done": ["截至本轮已经完成或已经决定的事项"],
  "knowledge": ["实现时需要注意的知识、边界或容易踩的坑"],
  "risks": ["你仍不确定、可能理解错的地方"],
  "questions": [
    {"id": "q1", "question": "具体问题", "why": "为什么这个问题会改变实现", "options": ["用户可能的选择 A", "用户可能的选择 B"], "recommended": "用户可能的选择 A"}
  ]
}

硬性要求：
1. questions 必须恰好 3 个，按重要性排序；每个问题都要针对当前任务中你真正不确定、或用户可能没说但会影响实现的边界、取舍、异常策略或验收标准。
2. 每个问题给 2–4 个用户可以一键选择的常用回答；recommended 必须出现在 options 中。
3. memory / done / knowledge / risks 必须基于当前对话的真实状态，随对话更新，不要编造已完成的事项。
4. 正常回答照常写；这个 JSON 代码块是给本地网关读取的，不要向用户解释它，也不要把它写进代码示例里。
5. 这个代码块只放在回答的最后，不要省略字段，也不要在块后面再写其他内容。
6. 如果当前回合调用了工具、还需要继续执行，可以暂时不输出面板；在最终回答时再输出。"""

_ANSWER_HEADER = "【ClarifyPanel 澄清回答】"
_CORRECTION_HEADER = "【ClarifyPanel 理解纠偏】"


def _balanced_end(text: str, start: int) -> int:
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index
    return -1


def _parse_candidate(candidate: str) -> dict[str, Any] | None:
    variants = [candidate, re.sub(r",\s*([}\]])", r"\1", candidate)]
    for variant in variants:
        try:
            parsed = json.loads(variant)
        except (ValueError, TypeError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def extract_json(text: str) -> dict[str, Any] | None:
    """Find the last plausible panel object in a model answer."""
    if not isinstance(text, str) or not text.strip():
        return None
    key_at = text.rfind('"_clarify"')
    starts: list[int] = []
    if key_at >= 0:
        start = text.rfind("{", 0, key_at)
        if start >= 0:
            starts.append(start)
    # Fallback: inspect every balanced object, without relying on the marker.
    starts.extend(index for index in (m.start() for m in re.finditer(r"\{", text)) if index not in starts)
    for start in sorted(starts, reverse=True):
        end = _balanced_end(text, start)
        if end < 0:
            continue
        parsed = _parse_candidate(text[start : end + 1])
        if not parsed:
            continue
        if parsed.get("_clarify") or (
            parsed.get("task") and (parsed.get("questions") or parsed.get("understanding") or parsed.get("memory"))
        ):
            return parsed
    return None


def _find_block(text: str) -> tuple[int, int] | None:
    """Return [start, end) of the panel block, removing the code fence when present."""
    if not isinstance(text, str):
        return None
    key_at = text.rfind('"_clarify"')
    if key_at < 0:
        return None
    object_start = text.rfind("{", 0, key_at)
    if object_start < 0:
        return None
    object_end = _balanced_end(text, object_start)
    if object_end < 0:
        return None
    start = object_start
    fence_start = text.rfind("```", 0, object_start)
    if fence_start >= 0 and object_start - fence_start <= 160:
        start = fence_start
    end = object_end + 1
    tail = text[end:]
    fence_end = tail.find("```")
    if 0 <= fence_end <= 8:
        end += fence_end + 3
    return start, end


def strip_panel(text: str) -> str:
    """Remove the hidden panel block from a normal (non-streamed) answer."""
    block = _find_block(text)
    if not block:
        return text.rstrip()
    start, end = block
    return (text[:start] + text[end:]).strip()


def parse_panel(text: str) -> Panel | None:
    data = extract_json(text)
    if not data:
        return None
    panel = Panel.from_dict(data)
    if not (panel.task or panel.understanding or panel.memory or panel.done or panel.questions):
        return None
    return panel


class StreamingPanelFilter:
    """Forward normal answer text while suppressing the trailing panel block.

    The model streams tokens; we hold a small tail so a marker split across
    chunks is not leaked. Once the panel marker is seen, everything after it is
    suppressed; the block is at the end by protocol.
    """

    HOLD = 120

    def __init__(self) -> None:
        self.pending = ""
        self.started = False
        self.suppressed = ""

    def feed(self, text: str) -> str:
        if not text:
            return ""
        self.pending += text
        if self.started:
            self.suppressed += self.pending
            self.pending = ""
            return ""
        key_at = self.pending.rfind('"_clarify"')
        if key_at < 0:
            if len(self.pending) <= self.HOLD:
                return ""
            output = self.pending[: -self.HOLD]
            self.pending = self.pending[-self.HOLD :]
            return output
        object_start = self.pending.rfind("{", 0, key_at)
        start = object_start if object_start >= 0 else key_at
        fence_start = self.pending.rfind("```", 0, max(start, 0))
        if fence_start >= 0 and start - fence_start <= 160:
            start = fence_start
        output = self.pending[:start]
        self.suppressed = self.pending[start:]
        self.pending = ""
        self.started = True
        return output

    def flush(self) -> str:
        if not self.started:
            output = self.pending
            self.pending = ""
            return output
        self.suppressed += self.pending
        self.pending = ""
        return ""


def build_answers_block(answers: dict[str, str], questions: Iterable[dict[str, Any]]) -> str:
    items: list[tuple[str, str]] = []
    for question in questions:
        qid = str(question.get("id") or "")
        answer = (answers.get(qid) or "").strip()
        if answer:
            items.append((str(question.get("question") or ""), answer))
    if not items:
        return ""
    lines = [_ANSWER_HEADER, "用户刚刚在 ClarifyPanel 面板中回答了以下澄清问题："]
    for index, (question, answer) in enumerate(items, start=1):
        lines.append(f"{index}. {question}")
        lines.append(f"   回答：{answer}")
    lines.append("")
    lines.append(
        "请把这些回答视为用户对上一轮澄清问题的选择，基于它们继续当前任务；回答末尾仍要更新 ClarifyPanel JSON 块。"
    )
    return "\n".join(lines)


def build_correction_block(text: str) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    return "\n".join(
        [
            _CORRECTION_HEADER,
            f"用户认为你当前的理解有偏差：{text}",
            "请先修正理解，再继续任务；回答末尾仍要更新 ClarifyPanel JSON 块。",
        ]
    )


def inject_protocol(
    messages: list[dict[str, Any]],
    answers_block: str = "",
    correction_block: str = "",
) -> list[dict[str, Any]]:
    """Return a copy of messages with the hidden protocol/answers injected."""
    injected = [dict(message) for message in messages]
    system_index = next(
        (index for index, message in enumerate(injected) if message.get("role") in ("system", "developer")),
        None,
    )
    if system_index is not None:
        current = injected[system_index].get("content")
        if isinstance(current, str):
            injected[system_index]["content"] = current.rstrip() + "\n\n" + PROTOCOL_SYSTEM
        else:
            injected.insert(0, {"role": "system", "content": PROTOCOL_SYSTEM})
    else:
        injected.insert(0, {"role": "system", "content": PROTOCOL_SYSTEM})

    extra = "\n\n".join(part for part in (answers_block, correction_block) if part)
    if not extra:
        return injected

    target = None
    for message in reversed(injected):
        if message.get("role") == "user":
            target = message
            break
    if target is None:
        injected.append({"role": "user", "content": extra})
    elif isinstance(target.get("content"), str):
        target["content"] = target["content"].rstrip() + "\n\n" + extra
    else:
        injected.append({"role": "user", "content": extra})
    return injected


def question_dicts(panel: Panel | dict[str, Any] | None) -> list[dict[str, Any]]:
    if panel is None:
        return []
    if isinstance(panel, Panel):
        return [question.to_dict() for question in panel.questions]
    return list(panel.get("questions") or [])
