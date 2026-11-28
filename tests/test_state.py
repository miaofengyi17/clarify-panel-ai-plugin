from __future__ import annotations

import unittest

from clarify_panel.models import Panel, Question
from clarify_panel.state import GatewayState


def panel() -> Panel:
    return Panel(
        task="T",
        understanding="U",
        questions=[Question("q1", "Q1", options=["A", "B"])],
    )


class StateTests(unittest.TestCase):
    def test_panel_and_pending_answers(self) -> None:
        state = GatewayState()
        state.record_request("s1", "deepseek", "deepseek-chat", False)
        state.record_panel("s1", panel())
        snapshot = state.snapshot()
        self.assertIsNotNone(snapshot.panel)
        self.assertEqual(snapshot.status, "已同步本轮理解")
        self.assertTrue(state.record_answers({"q1": "A"}))
        snapshot = state.snapshot()
        self.assertTrue(snapshot.pending_answers)
        answers, correction, questions = state.consume_pending("s1")
        self.assertEqual(answers["q1"], "A")
        self.assertEqual(correction, "")
        self.assertEqual(questions[0]["id"], "q1")
        self.assertFalse(state.snapshot().pending_answers)

    def test_empty_answers_rejected(self) -> None:
        state = GatewayState()
        state.record_request("s1", "p", "m", False)
        state.record_panel("s1", panel())
        self.assertFalse(state.record_answers({}))
        self.assertFalse(state.record_answers({"q1": "   "}))

    def test_correction(self) -> None:
        state = GatewayState()
        state.record_request("s1", "p", "m", False)
        state.record_panel("s1", panel())
        self.assertTrue(state.record_correction("不是 Qt"))
        answers, correction, _ = state.consume_pending("s1")
        self.assertEqual(answers, {})
        self.assertEqual(correction, "不是 Qt")

    def test_record_error(self) -> None:
        state = GatewayState()
        state.record_request("s1", "p", "m", False)
        state.record_error("s1", "boom")
        snapshot = state.snapshot()
        self.assertEqual(snapshot.error, "boom")
        self.assertEqual(snapshot.status, "模型服务返回错误")


if __name__ == "__main__":
    unittest.main()
