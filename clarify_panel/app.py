"""Application entry point and CLI."""

from __future__ import annotations

import argparse
import ctypes
import logging
import sys
import time

from . import __version__
from .config import CONFIG_PATH, load_config, save_config
from .gateway import GatewayEngine
from .server import GatewayServer

LOGGER = logging.getLogger("clarify_panel")


def _setup_logging() -> None:
    from .config import APP_DIR, LOG_PATH

    APP_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=LOG_PATH,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        encoding="utf-8",
    )


def _windows_setup() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ClarifyPanel.Gateway.0.3")
    except Exception:
        pass


def diagnose(config) -> int:
    print(f"ClarifyPanel {__version__}")
    print(f"Config: {CONFIG_PATH}")
    print(f"Gateway: http://{config.host}:{config.port}/v1")
    print(f"Default provider: {config.default_provider}")
    for profile in config.providers.values():
        key = "set" if profile.api_key else "not set"
        print(f"  - {profile.id:12} {profile.protocol:9} {profile.base_url or '(empty)':45} key={key}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="clarify-panel",
        description="本地 OpenAI 兼容网关 + 桌面上下文面板。",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--port", type=int, default=None, help="覆盖配置里的网关端口")
    parser.add_argument("--headless", action="store_true", help="只启动网关，不打开桌面面板")
    parser.add_argument("--diagnose", action="store_true", help="打印配置后退出")
    args = parser.parse_args(argv)

    _setup_logging()
    config = load_config()
    if args.port:
        config.port = args.port
    if args.diagnose:
        return diagnose(config)

    _windows_setup()
    engine = GatewayEngine(config)
    server = GatewayServer(engine, config.host, config.port)
    if not server.start():
        print(f"网关启动失败：{server.error}", file=sys.stderr)
        print(
            "请检查端口是否被占用，或修改 ~/.clarify_panel/config.json。",
            file=sys.stderr,
        )
        return 2

    print(f"ClarifyPanel gateway: {server.base_url}")
    print("把 AI 客户端的 Base URL 改成上面的地址。按 Ctrl+C 退出。" if args.headless else "桌面面板已启动。")

    if args.headless:
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            server.stop()
            return 0

    import customtkinter as ctk

    from .ui.main_window import ClarifyPanelApp

    ctk.set_appearance_mode("dark")
    try:
        app = ClarifyPanelApp(engine, server, config)
    except Exception as exc:
        server.stop()
        print(f"无法创建桌面面板：{exc}", file=sys.stderr)
        return 2
    try:
        app.mainloop()
    finally:
        server.stop()
        try:
            save_config(config)
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
