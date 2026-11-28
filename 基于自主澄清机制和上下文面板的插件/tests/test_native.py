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
    "task": "Claude/Gemini 测试",
    "understanding": "测试原生协议",
    "memory": ["M"],
    "done": ["D"],
    "knowledge": ["K"],
    "risks": [],
    "questions": [
        {"id": "q1", "question": "Q1", "options": ["A", "B"], "recommended": "A"},
        {"id": "q2", "question": "Q2", "options": ["A", "B"], "recommended": "A"},
        {"id": "q3", "question": "Q3", "options": ["A", "B"], "recommended": "A"},
    ],
}
TEXT = "原生回答。\n\n```clarify-panel\n" + json.dumps(PANEL, ensure_ascii=False) + "\n```"
SEEN: dict = {}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class NativeUpstream(BaseHTTPRequestHandler):
    def log_message(self, *_args) -> None:
        pass

    def do_POST(self) -> None:
        length = int(self.headers.get("content-length", "0"))
        body = json.loads(self.rfile.read(length) or b"{}")
        SEEN["path"] = self.path
        SEEN["body"] = body
        if self.path.endswith("/messages"):
            response = {
                "content": [{"type": "text", "text": TEXT}],
                "usage": {"input_tokens": 10, "output_tokens": 20},
            }
        else:
            response = {
                "candidates": [{"content": {"parts": [{"text": TEXT}]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 20},
            }
        raw = json.dumps(response, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


class NativeProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.upstream_port = free_port()
        cls.upstream = ThreadingHTTPServer(("127.0.0.1", cls.upstream_port), NativeUpstream)
        threading.Thread(target=cls.upstream.serve_forever, daemon=True).start()
        cls.gateway_port = free_port()
        config = AppConfig(host="127.0.0.1", port=cls.gateway_port, default_provider="anthropic")
        config.providers = {
            "anthropic": ProviderProfile(
                id="anthropic",
                label="Claude",
                protocol="anthropic",
                base_url=f"http://127.0.0.1:{cls.upstream_port}",
                api_key="key",
                models=["claude-test"],
            ),
            "gemini": ProviderProfile(
                id="gemini",
                label="Gemini",
                protocol="gemini",
                base_url=f"http://127.0.0.1:{cls.upstream_port}",
                api_key="key",
                models=["gemini-test"],
            ),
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

    def test_anthropic_non_stream(self) -> None:
        response = httpx.post(
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "claude-test",
                "messages": [{"role": "user", "content": "hi"}],
            },
            timeout=10,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_clarify", response.text)
        self.assertEqual(SEEN["path"], "/v1/messages")
        self.assertIn("ClarifyPanel", SEEN["body"]["system"])
        self.assertIsNotNone(self.engine.snapshot().panel)

    def test_anthropic_stream_is_synthesized(self) -> None:
        with httpx.stream(
            "POST",
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "claude-test",
                "stream": True,
                "messages": [{"role": "user", "content": "hi"}],
            },
            timeout=10,
        ) as response:
            raw = b"".join(response.iter_bytes()).decode("utf-8", "replace")
        self.assertIn("data: [DONE]", raw)
        self.assertNotIn("_clarify", raw)
        self.assertIn("原生回答", raw)

    def test_gemini_non_stream(self) -> None:
        response = httpx.post(
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "gemini-test",
                "messages": [{"role": "user", "content": "hi"}],
            },
            timeout=10,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_clarify", response.text)
        self.assertIn("/v1beta/models/gemini-test:generateContent", SEEN["path"])
        self.assertIsNotNone(self.engine.snapshot().panel)

    def test_native_tools_are_rejected_cleanly(self) -> None:
        response = httpx.post(
            f"http://127.0.0.1:{self.gateway_port}/v1/chat/completions",
            json={
                "model": "claude-test",
                "messages": [{"role": "user", "content": "hi"}],
                "tools": [{"type": "function", "function": {"name": "x", "parameters": {}}}],
            },
            timeout=10,
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("工具调用", response.json()["error"]["message"])


if __name__ == "__main__":
    unittest.main()
