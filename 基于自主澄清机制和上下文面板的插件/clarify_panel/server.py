"""Run the FastAPI gateway in a background thread."""

from __future__ import annotations

import threading
import time

import httpx
import uvicorn

from .gateway import GatewayEngine, create_app


class GatewayServer:
    def __init__(self, engine: GatewayEngine, host: str, port: int) -> None:
        self.engine = engine
        self.host = host
        self.port = port
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self.error = ""

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}/v1"

    @property
    def running(self) -> bool:
        return bool(self._server and self._server.started and self._thread and self._thread.is_alive())

    def start(self, timeout: float = 8.0) -> bool:
        app = create_app(self.engine)
        config = uvicorn.Config(
            app,
            host=self.host,
            port=self.port,
            log_level="warning",
            access_log=False,
            lifespan="off",
        )
        self._server = uvicorn.Server(config)
        self._server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
        self._thread = threading.Thread(target=self._server.run, name="clarify-gateway", daemon=True)
        self._thread.start()
        deadline = time.time() + timeout
        while time.time() < deadline:
            if not self._thread.is_alive():
                self.error = f"端口 {self.port} 启动失败，可能已被占用。"
                return False
            try:
                response = httpx.get(f"http://{self.host}:{self.port}/health", timeout=0.5)
                if response.status_code == 200:
                    return True
            except httpx.HTTPError:
                pass
            time.sleep(0.15)
        self.error = f"网关启动超时（端口 {self.port}）。"
        return False

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=3)
