from __future__ import annotations

import unittest

from clarify_panel.protocol import (
    PROTOCOL_SYSTEM,
    StreamingPanelFilter,
    build_answers_block,
    build_correction_block,
    inject_protocol,
    parse_panel,
    strip_panel,
)

PANEL = {
    "_clarify": "v1",
    "task": "用 C++ 写五子棋",
    "understanding": "控制台、15×15、双人对战。",
    "memory": ["用户指定 C++"],
    "done": ["实现棋盘", "实现五连检测"],
    "knowledge": ["四方向扫描要注意越界"],
    "risks": ["图形界面可能返工"],
    "questions": [
        {
            "id": "q1",
            "question": "界面选哪种？",
            "why": "决定技术栈。",
            "options": ["控制台", "Qt"],
            "recommended": "控制台",
        },
        {
            "id": "q2",
            "question": "需要 AI 吗？",
            "why": "决定代码量。",
            "options": ["双人", "AI"],
            "recommended": "双人",
        },
        {
            "id": "q3",
            "question": "棋盘多大？",
            "why": "决定数组和测试。",
            "options": ["15×15", "自定义"],
            "recommended": "15×15",
        },
    ],
}


class ProtocolTests(unittest.TestCase):
    def test_prompt_requires_panel_and_three_questions(self) -> None:
        self.assertIn("clarify-panel", PROTOCOL_SYSTEM)
        self.assertIn("恰好 3 个", PROTOCOL_SYSTEM)
        self.assertIn("不要在块后面再写其他内容", PROTOCOL_SYSTEM)

    def test_parse_fenced_and_strip(self) -> None:
        text = "这是正常回答。\n\n```clarify-panel\n" + __import__("json").dumps(PANEL, ensure_ascii=False) + "\n```\n"
        panel = parse_panel(text)
        self.assertIsNotNone(panel)
        self.assertEqual(panel.task, "用 C++ 写五子棋")
        self.assertEqual(len(panel.questions), 3)
        clean = strip_panel(text)
        self.assertIn("这是正常回答。", clean)
        self.assertNotIn("_clarify", clean)

    def test_parse_raw_json_and_strip(self) -> None:
        import json

        text = "answer\n" + json.dumps(PANEL, ensure_ascii=False)
        panel = parse_panel(text)
        self.assertIsNotNone(panel)
        self.assertEqual(strip_panel(text), "answer")

    def test_invalid_panel_is_ignored(self) -> None:
        self.assertIsNone(parse_panel("just an answer"))
        self.assertIsNone(parse_panel('{"_clarify":"v1"}'))

    def test_stream_filter_hides_split_panel(self) -> None:
        import json

        text = "正常回答。\n\n```clarify-panel\n" + json.dumps(PANEL, ensure_ascii=False) + "\n```"
        filter_ = StreamingPanelFilter()
        output = ""
        for index in range(0, len(text), 7):
            output += filter_.feed(text[index : index + 7])
        output += filter_.flush()
        self.assertIn("正常回答", output)
        self.assertNotIn("_clarify", output)
        self.assertNotIn("clarify-panel", output)

    def test_stream_filter_without_panel(self) -> None:
        filter_ = StreamingPanelFilter()
        output = filter_.feed("hello ") + filter_.feed("world") + filter_.flush()
        self.assertEqual(output, "hello world")

    def test_answers_block(self) -> None:
        questions = [
            {"id": "q1", "question": "界面？"},
            {"id": "q2", "question": "AI？"},
        ]
        block = build_answers_block({"q1": "控制台", "q2": "双人"}, questions)
        self.assertIn("控制台", block)
        self.assertIn("双人", block)
        self.assertIn("ClarifyPanel 澄清回答", block)

    def test_correction_block(self) -> None:
        block = build_correction_block("我要控制台，不是 Qt")
        self.assertIn("理解纠偏", block)
        self.assertIn("我要控制台", block)

    def test_inject_system_and_answers(self) -> None:
        messages = [
            {"role": "system", "content": "原有系统提示"},
            {"role": "user", "content": "写五子棋"},
        ]
        injected = inject_protocol(messages, "ANSWER", "CORRECTION")
        self.assertIn(PROTOCOL_SYSTEM, injected[0]["content"])
        self.assertIn("原有系统提示", injected[0]["content"])
        self.assertIn("ANSWER", injected[1]["content"])
        self.assertIn("CORRECTION", injected[1]["content"])
        self.assertEqual(messages[1]["content"], "写五子棋")

    def test_inject_without_system(self) -> None:
        messages = [{"role": "user", "content": "hi"}]
        injected = inject_protocol(messages)
        self.assertEqual(injected[0]["role"], "system")
        self.assertIn(PROTOCOL_SYSTEM, injected[0]["content"])


if __name__ == "__main__":
    unittest.main()
