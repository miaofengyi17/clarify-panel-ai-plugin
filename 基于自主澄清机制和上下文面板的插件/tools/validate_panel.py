#!/usr/bin/env python3
"""Offline validator for a ClarifyPanel v1 JSON block.

Usage:
    python tools/validate_panel.py sample.txt
    python tools/validate_panel.py sample.txt --json

The gateway has its own parser in clarify_panel/protocol.py. This tool is for
quickly checking what a model produced without starting the gateway.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


def balanced_objects(text: str) -> list[str]:
    results: list[str] = []
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        end = -1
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
                    end = index
                    break
        if end == -1:
            break
        results.append(text[start : end + 1])
        start = text.find("{", end + 1)
    return results


def extract(text: str) -> dict[str, Any] | None:
    text = text.strip()
    candidates = [text, *balanced_objects(text)]
    for candidate in candidates:
        for variant in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
            try:
                data = json.loads(variant)
            except (ValueError, TypeError):
                continue
            if isinstance(data, dict) and (data.get("_clarify") or data.get("task") or data.get("understanding")):
                return data
    return None


def normalize(data: dict[str, Any]) -> dict[str, Any]:
    questions = data.get("questions") or data.get("clarifications") or []
    if not isinstance(questions, list):
        questions = []
    normalized_questions = []
    for index, raw in enumerate(questions[:3]):
        if not isinstance(raw, dict):
            continue
        options = raw.get("options") or []
        if not isinstance(options, list):
            options = []
        options = [str(item).strip() for item in options if str(item).strip()][:4]
        recommended = str(raw.get("recommended") or "").strip()
        if recommended and recommended not in options:
            options.insert(0, recommended)
        normalized_questions.append(
            {
                "id": str(raw.get("id") or f"q{index + 1}"),
                "question": str(raw.get("question") or "").strip(),
                "why": str(raw.get("why") or "").strip(),
                "options": options,
                "recommended": recommended or (options[0] if options else ""),
            }
        )
    return {
        "task": str(data.get("task") or "").strip(),
        "understanding": str(data.get("understanding") or "").strip(),
        "memory": data.get("memory") or [],
        "done": data.get("done") or data.get("solved") or [],
        "knowledge": data.get("knowledge") or [],
        "risks": data.get("risks") or [],
        "questions": normalized_questions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--json", action="store_true", help="print raw normalized JSON")
    args = parser.parse_args()
    data = extract(args.file.read_text(encoding="utf-8"))
    if data is None:
        print("未找到 ClarifyPanel JSON 块。", file=sys.stderr)
        return 1
    panel = normalize(data)
    errors: list[str] = []
    if not panel["task"] and not panel["understanding"]:
        errors.append("缺少 task / understanding")
    if len(panel["questions"]) != 3:
        errors.append(f"问题数量是 {len(panel['questions'])}，协议要求恰好 3 个")
    for index, question in enumerate(panel["questions"], start=1):
        if not question["question"]:
            errors.append(f"Q{index} 没有 question")
        if len(question["options"]) < 2:
            errors.append(f"Q{index} 的 options 少于 2 个")
    if args.json:
        print(json.dumps(panel, ensure_ascii=False, indent=2))
    else:
        print(f"任务: {panel['task']}")
        print(f"理解: {panel['understanding']}")
        for key in ("memory", "done", "knowledge", "risks"):
            print(f"{key}: {len(panel[key])} 条")
        for index, question in enumerate(panel["questions"], start=1):
            print(f"Q{index}: {question['question']}")
            print(f"    选项: {' / '.join(question['options'])}")
    if errors:
        print("\n校验警告:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 2
    print("\nOK: 面板结构有效。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
