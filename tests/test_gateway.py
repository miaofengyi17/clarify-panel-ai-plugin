from __future__ import annotations

import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from clarify_panel.config import AppConfig, ProviderProfile
from clarify_panel.gateway import GatewayEngine
from clarify_panel.server import GatewayServer

PANEL = {
    "_clarify": "v1",
    "task": "T",
    "understanding": "U",
    "memory": ["M"],
    "done": ["D"],
    "knowledge": ["K"],
    "risks": ["R"],
    "questions": [
        {
            "id": "q1",
            "question": "Q1",
            "why": "W",
            "options": ["A", "B"],
            "recommended": "A",
        },
        {
            "id": "q2",
            "question": "Q2",
            "why": "W",
            "options": ["A", "B"],
            "recommended": "A",
        },
        {
            "id": "q3",
            "question": "Q3",
            "why": "W",
            "options": ["A", "B"],
            "recommended": "A",
        },
    ],
}
LAST: dict = {}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class Upstream(BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        LAST.clear()
        LAST.update(body)
        content = "正常回答。\n\n```clarify-panel\n" + json.dumps(PANEL, ensure_ascii=False) + "\n```"
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            chunks = [
                "正常",
                "回答。\n\n```clarify-panel\n",
                json.dumps(PANEL, ensure_ascii=False),
                "\n```",
            ]
            for piece in chunks:
                payload = {
                    "id": "x",
                    "object": "chat.completion.chunk",
                    "created": 1,
                    "model": "test",
                    "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}],
                }
                self.wfile.write(f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
            finish = {
                "id": "x",
                "object": "chat.completion.chunk",
                "created": 1,
                "model": "test",
                "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
            }
            self.wfile.write(f"data: {json.dumps(finish)}\n\ndata: [DONE]\n\n".encode())
            return
        data = {
            "id": "x",
            "object": "chat.completion",
            "created": 1,
            "model": "test",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        }
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class GatewayIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.upstream_port = free_port()
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", cls.upstream_port), Upstream)
        threading.Thread(target=cls.upstream.serve_forever, daemon=True).start()
        cls.gateway_port = free_port()
        config = AppConfig(host="127.0.0.1", port=cls.gateway_port, default_provider="mock")
        config.providers = {
            "mock": ProviderProfile(
                id="mock",
                label="Mock",
                protocol="openai",
                base_url=f"http://127.0.0.1:{cls.upstream_port}/v1",
                api_key="",
                models=["test-model"],
            )
        }
        cls.engine = GatewayEngine(config)
        cls.server = GatewayServer(cls.engine, "127.0.0.1", cls.gateway_port)
        if not cls.server.start():
            raise RuntimeError(cls.server.error)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()
        cls.upstream.shutdown()
        cls.upstream.server_close()

    def test_a_non_stream_and_answer_injection(self) -> None:
        response = httpx.post(
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "test-model",
                "messages": [{"role": "user", "content": "写五子棋"}],
            },
            timeout=10,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_clarify", response.text)
        self.assertIn("正常回答", response.json()["choices"][0]["message"]["content"])
        self.assertIn("ClarifyPanel", LAST["messages"][0]["content"])
        self.assertIsNotNone(self.engine.snapshot().panel)
        self.assertTrue(self.engine.record_answers({"q1": "A"}))
        second = httpx.post(
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "test-model",
                "messages": [
                    {"role": "user", "content": "写五子棋"},
                    {"role": "assistant", "content": "正常回答"},
                    {"role": "user", "content": "继续"},
                ],
            },
            timeout=10,
        )
        self.assertEqual(second.status_code, 200)
        self.assertIn("ClarifyPanel 澄清回答", LAST["messages"][-1]["content"])

    def test_b_stream_strips_panel(self) -> None:
        with httpx.stream(
            "POST",
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "test-model",
                "stream": True,
                "messages": [{"role": "user", "content": "流式"}],
            },
            timeout=10,
        ) as response:
            raw = b"".join(response.iter_bytes()).decode("utf-8", "replace")
        self.assertEqual(response.status_code, 200)
        self.assertIn("data: [DONE]", raw)
        self.assertNotIn("_clarify", raw)
        self.assertIn("正常回答", raw)
        self.assertIsNotNone(self.engine.snapshot().panel)


if __name__ == "__main__":
    unittest.main()
