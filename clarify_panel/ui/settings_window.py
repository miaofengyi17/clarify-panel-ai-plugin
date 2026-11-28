"""Settings dialog for gateway port, routing and provider credentials."""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable

import customtkinter as ctk

from ..config import APP_DIR, AppConfig, ProviderProfile, save_config
from ..gateway import GatewayEngine
from .theme import (
    ACCENT,
    ACCENT_HOVER,
    ACCENT_TEXT,
    BG,
    BG_SOFT,
    BORDER,
    CARD_ALT,
    FAINT,
    GREEN,
    MUTED,
    RED,
    TEXT,
    apply_dark_titlebar,
    card,
    font,
    mono,
    set_window_icon,
)


class SettingsWindow(ctk.CTkToplevel):
    WIDTH = 700
    HEIGHT = 760

    def __init__(
        self,
        master,
        engine: GatewayEngine,
        config: AppConfig,
        *,
        on_save: Callable[[AppConfig], None],
    ) -> None:
        super().__init__(master, fg_color=BG)
        self.engine = engine
        self.config_data = config
        self.on_save = on_save
        self.current_id = config.default_provider
        self._testing = False
        self._test_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._show_key = False

        self.title("设置 · ClarifyPanel")
        self.geometry(self._center_geometry())
        self.resizable(False, False)
        self.transient(master)
        self.attributes("-topmost", True)
        set_window_icon(self)
        self.after(80, lambda: apply_dark_titlebar(self))
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<Escape>", lambda _event: self._close())
        self.bind("<Control-Return>", lambda _event: self._save())

        self._build()
        self._load_provider(self.current_id)
        self.after(100, self._poll_test)
        self.after(150, self._grab)

    def _center_geometry(self) -> str:
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = max(0, (screen_w - self.WIDTH) // 2)
        y = max(0, (screen_h - self.HEIGHT) // 2 - 10)
        return f"{self.WIDTH}x{self.HEIGHT}+{x}+{y}"

    def _grab(self) -> None:
        try:
            self.grab_set()
            self.focus_force()
        except Exception:
            pass

    def _build(self) -> None:
        header = ctk.CTkFrame(self, fg_color=BG_SOFT, height=78, corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)
        ctk.CTkLabel(header, text="网关与模型服务", font=font(18, "bold"), text_color=TEXT).pack(
            anchor="w", padx=22, pady=(15, 0)
        )
        ctk.CTkLabel(
            header,
            text="客户端只填 Base URL；上游 API Key 可以在这里配置，也可以由客户端透传。",
            font=font(9),
            text_color=MUTED,
        ).pack(anchor="w", padx=22, pady=(2, 0))
        ctk.CTkButton(
            header,
            text="×",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=CARD_ALT,
            text_color=MUTED,
            font=font(14),
            command=self._close,
        ).place(relx=0.965, rely=0.27, anchor="ne")

        body = ctk.CTkScrollableFrame(
            self,
            fg_color=BG,
            corner_radius=0,
            scrollbar_button_color=BORDER,
            scrollbar_button_hover_color="#31435C",
        )
        body.pack(fill="both", expand=True, padx=0, pady=0)
        content = ctk.CTkFrame(body, fg_color=BG)
        content.pack(fill="x", padx=22, pady=16)

        gateway = card(content)
        gateway.pack(fill="x")
        ctk.CTkLabel(
            gateway,
            text="本地网关",
            font=font(10, "bold"),
            text_color=ACCENT,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 0))
        row = ctk.CTkFrame(gateway, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(8, 0))
        ctk.CTkLabel(row, text="监听端口", font=font(9), text_color=MUTED).pack(side="left")
        self.port_entry = ctk.CTkEntry(
            row,
            width=100,
            height=30,
            corner_radius=7,
            fg_color=BG_SOFT,
            border_color=BORDER,
            font=mono(9),
            text_color=TEXT,
        )
        self.port_entry.pack(side="right")
        self.port_entry.insert(0, str(self.config_data.port))
        ctk.CTkLabel(
            gateway,
            text="保存后自动重启网关。客户端 Base URL 形如 http://127.0.0.1:端口/v1。",
            font=font(8),
            text_color=FAINT,
            wraplength=600,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(4, 0))

        row = ctk.CTkFrame(gateway, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(9, 0))
        ctk.CTkLabel(row, text="默认上游", font=font(9), text_color=MUTED).pack(side="left")
        self.default_menu = ctk.CTkOptionMenu(
            row,
            values=[profile.label for profile in self.config_data.providers.values()],
            width=230,
            height=30,
            fg_color=BG_SOFT,
            button_color=BORDER,
            button_hover_color="#2A3B55",
            dropdown_fg_color=CARD_ALT,
            dropdown_hover_color="#22324A",
            dropdown_text_color=TEXT,
            text_color=TEXT,
            font=font(9),
            dropdown_font=font(9),
        )
        self.default_menu.pack(side="right")
        self.default_menu.set(self.config_data.providers[self.current_id].label)
        self.topmost_switch = ctk.CTkSwitch(
            gateway,
            text="悬浮窗保持置顶",
            font=font(9),
            text_color=MUTED,
            progress_color=ACCENT,
            button_color="#E8F4F2",
            button_hover_color="#FFFFFF",
        )
        self.topmost_switch.pack(anchor="w", padx=14, pady=(10, 12))
        if self.config_data.topmost:
            self.topmost_switch.select()
        else:
            self.topmost_switch.deselect()

        provider = card(content)
        provider.pack(fill="x", pady=(12, 0))
        ctk.CTkLabel(
            provider,
            text="模型服务",
            font=font(10, "bold"),
            text_color=TEXT,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(12, 0))
        self.provider_menu = ctk.CTkOptionMenu(
            provider,
            values=[profile.label for profile in self.config_data.providers.values()],
            width=620,
            height=32,
            fg_color=BG_SOFT,
            button_color=BORDER,
            button_hover_color="#2A3B55",
            dropdown_fg_color=CARD_ALT,
            dropdown_hover_color="#22324A",
            dropdown_text_color=TEXT,
            text_color=TEXT,
            font=font(9),
            dropdown_font=font(9),
            command=self._provider_changed,
        )
        self.provider_menu.pack(fill="x", padx=14, pady=(7, 0))
        self.protocol_label = ctk.CTkLabel(provider, text="", font=font(8), text_color=FAINT, anchor="w")
        self.protocol_label.pack(fill="x", padx=14, pady=(4, 0))

        self._field_label(provider, "Base URL")
        self.base_entry = self._entry(provider)
        self.base_entry.pack(fill="x", padx=14)
        self._field_hint(provider, "写到版本路径为止，例如 https://api.deepseek.com/v1。")

        self._field_label(provider, "模型名称（逗号分隔）")
        self.models_entry = self._entry(provider)
        self.models_entry.pack(fill="x", padx=14)
        self._field_hint(provider, "第一个模型用于连接测试；客户端也可以填 provider/model 强制路由。")

        self._field_label(provider, "API Key")
        key_row = ctk.CTkFrame(provider, fg_color="transparent")
        key_row.pack(fill="x", padx=14)
        self.key_entry = ctk.CTkEntry(
            key_row,
            height=32,
            corner_radius=7,
            fg_color=BG_SOFT,
            border_color=BORDER,
            placeholder_text="sk-…（只保存在本机）",
            font=mono(9),
            text_color=TEXT,
            placeholder_text_color=FAINT,
            show="•",
        )
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.key_toggle = ctk.CTkButton(
            key_row,
            text="显示",
            width=48,
            height=32,
            corner_radius=7,
            fg_color="transparent",
            border_width=1,
            border_color=BORDER,
            hover_color=CARD_ALT,
            text_color=MUTED,
            font=font(8),
            command=self._toggle_key,
        )
        self.key_toggle.pack(side="left", padx=(6, 0))
        ctk.CTkLabel(
            provider,
            text="留空时，使用客户端请求里的 Authorization / x-api-key；适合“客户端已经填了 Key”的情况。",
            font=font(8),
            text_color=FAINT,
            wraplength=600,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(4, 0))

        enable_row = ctk.CTkFrame(provider, fg_color="transparent")
        enable_row.pack(fill="x", padx=14, pady=(9, 0))
        self.enabled_switch = ctk.CTkSwitch(
            enable_row,
            text="启用这个服务（出现在 /v1/models 里）",
            font=font(9),
            text_color=MUTED,
            progress_color=ACCENT,
            button_color="#E8F4F2",
            button_hover_color="#FFFFFF",
        )
        self.enabled_switch.pack(side="left")

        actions = ctk.CTkFrame(provider, fg_color="transparent")
        actions.pack(fill="x", padx=14, pady=(9, 12))
        self.test_button = ctk.CTkButton(
            actions,
            text="测试连接",
            width=100,
            height=32,
            corner_radius=7,
            fg_color="transparent",
            border_width=1,
            border_color=BORDER,
            hover_color=CARD_ALT,
            text_color=TEXT,
            font=font(9),
            command=self._test,
        )
        self.test_button.pack(side="left")
        ctk.CTkButton(
            actions,
            text="设为默认",
            width=86,
            height=32,
            corner_radius=7,
            fg_color="transparent",
            hover_color=CARD_ALT,
            text_color=MUTED,
            font=font(9),
            command=self._set_default,
        ).pack(side="left", padx=(6, 0))
        self.test_result = ctk.CTkLabel(
            provider,
            text="",
            font=font(8),
            text_color=MUTED,
            wraplength=600,
            justify="left",
            anchor="w",
        )
        self.test_result.pack(fill="x", padx=14, pady=(0, 10))

        footer = ctk.CTkFrame(content, fg_color="transparent")
        footer.pack(fill="x", pady=(12, 0))
        ctk.CTkButton(
            footer,
            text="打开配置文件夹",
            width=118,
            height=32,
            fg_color="transparent",
            hover_color=CARD_ALT,
            text_color=FAINT,
            font=font(8),
            command=self._open_folder,
        ).pack(side="left")
        ctk.CTkButton(
            footer,
            text="保存并应用",
            width=130,
            height=36,
            corner_radius=8,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=ACCENT_TEXT,
            font=font(10, "bold"),
            command=self._save,
        ).pack(side="right")

        ctk.CTkLabel(
            content,
            text="提示：这里配置的是“上游模型服务”，不是你要接的客户端。客户端仍然负责聊天界面和会话。",
            font=font(8),
            text_color=FAINT,
            wraplength=620,
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(10, 0))

    def _field_label(self, parent, text: str) -> None:
        ctk.CTkLabel(parent, text=text, font=font(9, "bold"), text_color=MUTED, anchor="w").pack(
            fill="x", padx=14, pady=(8, 3)
        )

    def _field_hint(self, parent, text: str) -> None:
        ctk.CTkLabel(
            parent,
            text=text,
            font=font(8),
            text_color=FAINT,
            wraplength=600,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(3, 0))

    def _entry(self, parent) -> ctk.CTkEntry:
        return ctk.CTkEntry(
            parent,
            height=32,
            corner_radius=7,
            fg_color=BG_SOFT,
            border_width=1,
            border_color=BORDER,
            font=mono(9),
            text_color=TEXT,
            placeholder_text_color=FAINT,
        )

    def _load_provider(self, provider_id: str) -> None:
        profile = self.config_data.profile(provider_id)
        if profile is None:
            return
        self.current_id = profile.id
        self.provider_menu.set(profile.label)
        protocol = {
            "openai": "OpenAI 兼容",
            "anthropic": "Anthropic Messages",
            "gemini": "Gemini GenerateContent",
        }
        self.protocol_label.configure(text=f"协议：{protocol.get(profile.protocol, profile.protocol)}")
        self.base_entry.delete(0, "end")
        self.base_entry.insert(0, profile.base_url)
        self.models_entry.delete(0, "end")
        self.models_entry.insert(0, ", ".join(profile.models))
        self.key_entry.delete(0, "end")
        if profile.api_key:
            self.key_entry.insert(0, profile.api_key)
        if profile.enabled:
            self.enabled_switch.select()
        else:
            self.enabled_switch.deselect()
        self.test_result.configure(text="")

    def _provider_changed(self, label: str) -> None:
        for profile in self.config_data.providers.values():
            if profile.label == label:
                self._load_provider(profile.id)
                return

    def _apply_fields(self) -> ProviderProfile | None:
        profile = self.config_data.profile(self.current_id)
        if profile is None:
            return None
        models = [item.strip() for item in self.models_entry.get().split(",") if item.strip()]
        updated = ProviderProfile(
            id=profile.id,
            label=profile.label,
            protocol=profile.protocol,
            base_url=self.base_entry.get().strip(),
            api_key=self.key_entry.get().strip(),
            models=models,
            enabled=bool(self.enabled_switch.get()),
        ).normalized()
        if not updated.base_url:
            self._set_result("Base URL 不能为空。", RED)
            return None
        if not updated.models:
            self._set_result("至少填一个模型名称。", RED)
            return None
        return updated

    def _set_default(self) -> None:
        profile = self.config_data.profile(self.current_id)
        if profile:
            self.default_menu.set(profile.label)
            self._set_result(f"默认上游已设为 {profile.label}。", GREEN)

    def _toggle_key(self) -> None:
        self._show_key = not self._show_key
        self.key_entry.configure(show="" if self._show_key else "•")
        self.key_toggle.configure(text="隐藏" if self._show_key else "显示")

    def _set_result(self, text: str, color: str = MUTED) -> None:
        self.test_result.configure(text=text, text_color=color)

    def _test(self) -> None:
        if self._testing:
            return
        profile = self._apply_fields()
        if profile is None:
            return
        self._testing = True
        self.test_button.configure(state="disabled", text="测试中…")
        self._set_result("正在连接上游，请稍候…", MUTED)

        def runner() -> None:
            try:
                result = self.engine.test_profile(profile)
                self._test_queue.put(("ok", result))
            except Exception as exc:  # noqa: BLE001 - show any upstream error
                self._test_queue.put(("error", str(exc)))

        threading.Thread(target=runner, daemon=True, name="clarify-test").start()

    def _poll_test(self) -> None:
        try:
            status, message = self._test_queue.get_nowait()
        except queue.Empty:
            if self.winfo_exists():
                self.after(150, self._poll_test)
            return
        self._testing = False
        if not self.winfo_exists():
            return
        self.test_button.configure(state="normal", text="测试连接")
        if status == "ok":
            self._set_result(f"连接成功：{message}", GREEN)
        else:
            self._set_result(message, RED)

    def _save(self) -> None:
        profile = self._apply_fields()
        if profile is None:
            return
        self.config_data.providers[profile.id] = profile
        default_label = self.default_menu.get()
        for candidate in self.config_data.providers.values():
            if candidate.label == default_label:
                self.config_data.default_provider = candidate.id
                break
        self.config_data.topmost = bool(self.topmost_switch.get())
        try:
            port = int(self.port_entry.get().strip())
            if not (1 <= port <= 65535):
                raise ValueError
        except ValueError:
            self._set_result("端口必须是 1–65535 的整数。", RED)
            return
        self.config_data.port = port
        try:
            save_config(self.config_data)
        except OSError as exc:
            self._set_result(f"无法写入配置：{exc}", RED)
            return
        self.on_save(self.config_data)
        self._close()

    def _open_folder(self) -> None:
        import os
        import subprocess
        import sys

        APP_DIR.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(APP_DIR)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(APP_DIR)])
            else:
                subprocess.Popen(["xdg-open", str(APP_DIR)])
        except Exception:
            self._set_result(f"配置目录：{APP_DIR}", MUTED)

    def _close(self) -> None:
        try:
            self.grab_release()
        except Exception:
            pass
        self.destroy()
