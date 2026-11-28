"""Desktop floating panel for the local ClarifyPanel gateway."""

from __future__ import annotations

import json
import tkinter as tk
from collections.abc import Callable
from typing import Any

import customtkinter as ctk

from ..config import AppConfig, save_config
from ..gateway import GatewayEngine
from ..server import GatewayServer
from .settings_window import SettingsWindow
from .theme import (
    ACCENT,
    ACCENT_HOVER,
    ACCENT_TEXT,
    AMBER,
    BG,
    BG_SOFT,
    BORDER,
    FAINT,
    GREEN,
    MUTED,
    RED,
    TEXT,
    apply_rounded_corners,
    card,
    font,
    icon_image,
    mono,
    set_window_icon,
)

CLIENT_HINT = "继续，请按我刚刚在 ClarifyPanel 面板里选择的回答继续。"


class ClarifyPanelApp(ctk.CTk):
    WIDTH = 430

    def __init__(self, engine: GatewayEngine, server: GatewayServer, config: AppConfig) -> None:
        super().__init__(fg_color=BG)
        self.engine = engine
        self.server = server
        self.config_data = config
        self.answers: dict[str, str] = {}
        self.expanded: set[str] = set()
        self.correction_open = False
        self.correction_text = ""
        self.snap = engine.snapshot()
        self._last_version = -1
        self._last_panel_sig = ""
        self._last_meta_sig = ""
        self._last_pending_sig = ("", "")
        self._last_error = ""
        self._expanded_height = 820
        self._collapsed = False
        self._scroll_top_on_render = True
        self._toast_job: str | None = None
        self._toast_label = None
        self._answer_entries: dict[str, ctk.CTkEntry] = {}

        self.title("ClarifyPanel")
        self.overrideredirect(True)
        self.attributes("-topmost", bool(config.topmost))
        set_window_icon(self)
        self._place_window()

        self.shell = ctk.CTkFrame(self, fg_color=BG, corner_radius=18, border_width=1, border_color=BORDER)
        self.shell.pack(fill="both", expand=True)
        self._build_header()
        self.body = ctk.CTkScrollableFrame(
            self.shell,
            fg_color=BG,
            corner_radius=0,
            scrollbar_button_color=BORDER,
            scrollbar_button_hover_color="#31435C",
        )
        self.body.pack(fill="both", expand=True, padx=(5, 7), pady=(0, 5))
        self.content = ctk.CTkFrame(self.body, fg_color=BG)
        self.content.pack(fill="x", expand=True)

        self.bind("<Escape>", lambda _event: self._toggle_collapse())
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(120, lambda: apply_rounded_corners(self))
        self.after(250, self._poll)
        self.render()

    # ------------------------------------------------------------------ window
    def _place_window(self) -> None:
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        try:
            scale = float(ctk.ScalingTracker.get_window_scaling(self) or 1.0)
        except Exception:
            scale = 1.0
        physical_w = screen_w * scale
        physical_h = screen_h * scale
        height = min(self._expanded_height, max(620, int((physical_h - 64) / scale)))
        self._expanded_height = height
        x = max(10, int(physical_w - self.WIDTH * scale - 24))
        self.geometry(f"{self.WIDTH}x{height}+{x}+16")

    def _build_header(self) -> None:
        self.header = ctk.CTkFrame(self.shell, fg_color=BG_SOFT, height=68, corner_radius=0)
        self.header.pack(fill="x")
        self.header.pack_propagate(False)
        left = ctk.CTkFrame(self.header, fg_color="transparent")
        left.pack(side="left", fill="y", padx=(15, 8))
        self.logo = ctk.CTkLabel(left, text="", image=icon_image(31), width=31)
        self.logo.pack(side="left", pady=18)
        titles = ctk.CTkFrame(left, fg_color="transparent")
        titles.pack(side="left", padx=(9, 0), pady=(10, 0))
        ctk.CTkLabel(titles, text="ClarifyPanel", font=font(15, "bold"), text_color=TEXT).pack(anchor="w")
        self.subtitle = ctk.CTkLabel(titles, text="", font=font(9), text_color=FAINT)
        self.subtitle.pack(anchor="w", pady=(1, 0))
        actions = ctk.CTkFrame(self.header, fg_color="transparent")
        actions.pack(side="right", padx=(0, 9), pady=18)
        self._header_button(actions, "⚙", self._open_settings)
        self._collapse_button = self._header_button(actions, "−", self._toggle_collapse)
        self._header_button(actions, "✕", self._on_close)
        for widget in (self.header, left, titles, self.logo):
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<Double-Button-1>", lambda _event: self._toggle_collapse())

        status_row = ctk.CTkFrame(self.shell, fg_color="#0A1019", height=34, corner_radius=0)
        status_row.pack(fill="x")
        status_row.pack_propagate(False)
        self.dot = ctk.CTkLabel(status_row, text="●", font=font(7), text_color=GREEN, width=18)
        self.dot.pack(side="left", padx=(14, 0))
        self.status_label = ctk.CTkLabel(status_row, text="", font=font(9), text_color=MUTED, anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            status_row,
            text="当前模型生成 · 0 额外调用",
            font=font(8),
            text_color="#76D7CB",
            fg_color="#0D2422",
            corner_radius=7,
            padx=7,
            height=19,
        ).pack(side="right", padx=11)

    def _header_button(self, parent, text: str, command: Callable[[], None]) -> ctk.CTkButton:
        button = ctk.CTkButton(
            parent,
            text=text,
            width=28,
            height=28,
            corner_radius=8,
            fg_color="transparent",
            hover_color="#1B293C",
            text_color=MUTED,
            font=font(13),
            command=command,
        )
        button.pack(side="left", padx=1)
        return button

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_offset = (
            event.x_root - self.winfo_x(),
            event.y_root - self.winfo_y(),
        )

    def _on_drag(self, event: tk.Event) -> None:
        if not hasattr(self, "_drag_offset"):
            return
        dx, dy = self._drag_offset
        self.geometry(f"+{event.x_root - dx}+{event.y_root - dy}")

    def _toggle_collapse(self) -> None:
        if self._collapsed:
            self.body.pack(fill="both", expand=True, padx=(5, 7), pady=(0, 5))
            self.geometry(f"{self.WIDTH}x{self._expanded_height}+{self.winfo_x()}+{self.winfo_y()}")
            self._collapse_button.configure(text="−")
            self._collapsed = False
        else:
            self.body.pack_forget()
            self.geometry(f"{self.WIDTH}x68+{self.winfo_x()}+{self.winfo_y()}")
            self._collapse_button.configure(text="+")
            self._collapsed = True

    def _on_close(self) -> None:
        try:
            save_config(self.config_data)
        except OSError:
            pass
        self.server.stop()
        self.destroy()

    # ------------------------------------------------------------------ polling
    def _poll(self) -> None:
        snapshot = self.engine.snapshot()
        panel_sig = json.dumps(snapshot.panel, ensure_ascii=False, sort_keys=True) if snapshot.panel else ""
        meta_sig = f"{snapshot.session_id}|{snapshot.provider}|{snapshot.model}"
        pending_sig = (str(snapshot.pending_answers), str(snapshot.pending_correction))
        error_sig = snapshot.error
        if panel_sig != self._last_panel_sig:
            self.answers = {}
            self.expanded.clear()
            self.correction_open = False
            self.correction_text = ""
            self._scroll_top_on_render = True
            self._last_panel_sig = panel_sig
            self.render()
        elif meta_sig != self._last_meta_sig or pending_sig != self._last_pending_sig or error_sig != self._last_error:
            self.render()
        else:
            self._update_status(snapshot)
        self._last_meta_sig = meta_sig
        self._last_pending_sig = pending_sig
        self._last_error = error_sig
        self.snap = snapshot
        self._last_version = snapshot.version
        self.after(250, self._poll)

    def _update_status(self, snapshot) -> None:
        server_ok = self.server.running
        if not server_ok:
            text = self.server.error or "网关未运行"
            color = RED
        elif snapshot.error:
            text = snapshot.error[:80]
            color = RED
        elif snapshot.status:
            text = snapshot.status
            color = GREEN if "已同步" in text else AMBER if "等待" in text or "注入" in text else MUTED
        else:
            text = "等待 AI 客户端请求"
            color = MUTED
        self.dot.configure(text_color=color)
        self.status_label.configure(text=text, text_color=MUTED if color == GREEN else color)
        provider = snapshot.provider or self.config_data.default_provider
        model = snapshot.model or "未指定模型"
        self.subtitle.configure(text=f"{provider} · {model}  |  127.0.0.1:{self.config_data.port}")

    # ------------------------------------------------------------------ render
    def render(self) -> None:
        self._update_status(self.engine.snapshot())
        previous_scroll = 0
        try:
            previous_scroll = float(self.body._parent_canvas.yview()[0])
        except Exception:
            pass
        for child in self.content.winfo_children():
            child.destroy()
        self._answer_entries = {}

        self._render_gateway_card()
        snapshot = self.engine.snapshot()
        if snapshot.error and not snapshot.panel:
            self._error_card(snapshot.error)
        if snapshot.panel:
            self._render_panel(snapshot)
        else:
            self._render_onboarding()
        try:
            if self._scroll_top_on_render:
                self.body._parent_canvas.yview_moveto(0)
                self._scroll_top_on_render = False
            else:
                self.body._parent_canvas.yview_moveto(previous_scroll if snapshot.panel else 0)
        except Exception:
            pass

    def _render_gateway_card(self) -> None:
        outer = card(self.content)
        outer.pack(fill="x", padx=13, pady=(13, 0))
        row = ctk.CTkFrame(outer, fg_color="transparent")
        row.pack(fill="x", padx=13, pady=(11, 0))
        ctk.CTkLabel(row, text="本地网关", font=font(9, "bold"), text_color=ACCENT).pack(side="left")
        running = self.server.running
        ctk.CTkLabel(
            row,
            text="运行中" if running else "未运行",
            font=font(8, "bold"),
            text_color=GREEN if running else RED,
        ).pack(side="right")
        base = self.server.base_url
        line = ctk.CTkFrame(outer, fg_color=BG_SOFT, corner_radius=8)
        line.pack(fill="x", padx=13, pady=(7, 0))
        ctk.CTkLabel(line, text=base, font=mono(9), text_color="#C6D6E8", anchor="w").pack(
            side="left", fill="x", expand=True, padx=10, pady=8
        )
        ctk.CTkButton(
            line,
            text="复制",
            width=50,
            height=26,
            corner_radius=6,
            fg_color="#102A29",
            hover_color="#143B37",
            text_color=ACCENT,
            font=font(8),
            command=lambda: self._copy(base, "Base URL 已复制"),
        ).pack(side="right", padx=6)
        ctk.CTkLabel(
            outer,
            text="把 AI 客户端的 Base URL 改成这个地址；API Key 填在客户端，或填在设置里的上游服务。",
            font=font(8),
            text_color=FAINT,
            wraplength=380,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=13, pady=(6, 11))

    def _error_card(self, message: str) -> None:
        frame = ctk.CTkFrame(
            self.content,
            fg_color="#1E1116",
            corner_radius=12,
            border_width=1,
            border_color="#4C2530",
        )
        frame.pack(fill="x", padx=13, pady=(10, 0))
        ctk.CTkLabel(
            frame,
            text=message,
            font=font(9),
            text_color="#F3B8C3",
            wraplength=390,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=12, pady=10)

    def _render_onboarding(self) -> None:
        outer = card(self.content)
        outer.pack(fill="x", padx=13, pady=(10, 0))
        ctk.CTkLabel(
            outer,
            text="不用浏览器，\n也不用复制提示词。",
            font=font(20, "bold"),
            text_color=TEXT,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(16, 4))
        ctk.CTkLabel(
            outer,
            text="把任意支持 OpenAI 兼容接口的 AI 客户端接到本地网关。当前对话的模型会在同一次回答里生成面板，不需要第二个模型。",
            font=font(9),
            text_color=MUTED,
            wraplength=390,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 12))

        for number, title, detail in (
            (
                "01",
                "在客户端新建 OpenAI 兼容服务",
                "Chatbox / Cherry Studio / Cline / Continue 等都可以。",
            ),
            ("02", "Base URL 填上面的本地地址", f"例如 {self.server.base_url}。"),
            (
                "03",
                "模型名照常填",
                "deepseek-chat / gpt-4o / claude-sonnet-4-5；也可用 provider/model 强制路由。",
            ),
            ("04", "正常提问", "AI 回答后，面板会自己出现。"),
        ):
            row = ctk.CTkFrame(outer, fg_color=BG_SOFT, corner_radius=9)
            row.pack(fill="x", padx=13, pady=(0, 6))
            ctk.CTkLabel(
                row,
                text=number,
                font=mono(9, "bold"),
                text_color=ACCENT,
                width=26,
                anchor="n",
            ).pack(side="left", padx=(9, 0), pady=(8, 0))
            text = ctk.CTkFrame(row, fg_color="transparent")
            text.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=(7, 6))
            ctk.CTkLabel(text, text=title, font=font(9, "bold"), text_color=TEXT, anchor="w").pack(fill="x")
            ctk.CTkLabel(
                text,
                text=detail,
                font=font(8),
                text_color=MUTED,
                wraplength=320,
                justify="left",
                anchor="w",
            ).pack(fill="x", pady=(1, 0))

        chips = ctk.CTkFrame(outer, fg_color="transparent")
        chips.pack(fill="x", padx=13, pady=(5, 7))
        labels = [
            "DeepSeek",
            "OpenAI",
            "Claude",
            "Gemini",
            "Qwen",
            "Kimi",
            "GLM",
            "Ollama",
        ]
        for row_index in range(2):
            row = ctk.CTkFrame(chips, fg_color="transparent")
            row.pack(fill="x", pady=1)
            for label in labels[row_index * 4 : row_index * 4 + 4]:
                ctk.CTkLabel(
                    row,
                    text=label,
                    font=font(8),
                    text_color="#A9C8D8",
                    fg_color="#101B29",
                    corner_radius=6,
                    padx=7,
                    height=20,
                ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            outer,
            text="配置上游 API Key  →",
            height=34,
            corner_radius=8,
            fg_color=ACCENT,
            hover_color=ACCENT_HOVER,
            text_color=ACCENT_TEXT,
            font=font(10, "bold"),
            command=self._open_settings,
        ).pack(fill="x", padx=13, pady=(4, 13))
        ctk.CTkLabel(
            outer,
            text="提示：客户端里填的 Key 会透传给上游；如果客户端只发占位 Key，请在上游设置里填写真实 Key。",
            font=font(8),
            text_color=FAINT,
            wraplength=390,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=16, pady=(0, 12))

    def _render_panel(self, snapshot) -> None:
        panel = snapshot.panel or {}
        outer = card(self.content)
        outer.pack(fill="x", padx=13, pady=(10, 0))
        head = ctk.CTkFrame(outer, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(12, 0))
        ctk.CTkLabel(head, text="CONTEXT · 当前会话", font=mono(9, "bold"), text_color=ACCENT).pack(side="left")
        ctk.CTkLabel(
            head,
            text=f"{snapshot.provider} / {snapshot.model}".strip(" /"),
            font=font(8),
            text_color=FAINT,
        ).pack(side="right")
        ctk.CTkLabel(
            outer,
            text=panel.get("task") or "当前任务",
            font=font(15, "bold"),
            text_color=TEXT,
            wraplength=380,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(7, 3))
        understanding = panel.get("understanding") or ""
        if understanding and understanding != panel.get("task"):
            ctk.CTkLabel(
                outer,
                text=understanding,
                font=font(9),
                text_color="#C6D4E6",
                wraplength=380,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=14, pady=(0, 4))

        memory = panel.get("memory") or []
        if memory:
            self._section_label(outer, "它记住的上下文")
            chips = ctk.CTkFrame(outer, fg_color="transparent")
            chips.pack(fill="x", padx=14, pady=(0, 4))
            for item in memory[:8]:
                ctk.CTkLabel(
                    chips,
                    text=str(item),
                    font=font(8),
                    text_color="#C5D4E8",
                    fg_color="#101B29",
                    corner_radius=6,
                    padx=7,
                    wraplength=350,
                    justify="left",
                ).pack(anchor="w", pady=2)

        done = panel.get("done") or []
        if done:
            self._section_label(outer, "已经做了 / 已确认", GREEN)
            for item in done[:8]:
                row = ctk.CTkFrame(outer, fg_color="transparent")
                row.pack(fill="x", padx=14, pady=1)
                ctk.CTkLabel(row, text="✓", font=font(9, "bold"), text_color=GREEN, width=15).pack(
                    side="left", anchor="n"
                )
                ctk.CTkLabel(
                    row,
                    text=str(item),
                    font=font(9),
                    text_color="#C8D6E8",
                    wraplength=355,
                    justify="left",
                    anchor="w",
                ).pack(side="left", fill="x", expand=True)

        knowledge = panel.get("knowledge") or []
        if knowledge:
            self._section_label(outer, "需要知道的知识", AMBER)
            for item in knowledge[:8]:
                row = ctk.CTkFrame(outer, fg_color="transparent")
                row.pack(fill="x", padx=14, pady=1)
                ctk.CTkLabel(row, text="◆", font=font(7), text_color=AMBER, width=15).pack(side="left", anchor="n")
                ctk.CTkLabel(
                    row,
                    text=str(item),
                    font=font(9),
                    text_color="#C8D6E8",
                    wraplength=355,
                    justify="left",
                    anchor="w",
                ).pack(side="left", fill="x", expand=True)

        risks = panel.get("risks") or []
        if risks:
            risk = ctk.CTkFrame(
                outer,
                fg_color="#1B1118",
                corner_radius=8,
                border_width=1,
                border_color="#3D2831",
            )
            risk.pack(fill="x", padx=14, pady=(8, 2))
            ctk.CTkLabel(
                risk,
                text="仍可能理解错",
                font=font(8, "bold"),
                text_color=RED,
                anchor="w",
            ).pack(fill="x", padx=10, pady=(7, 1))
            for item in risks[:5]:
                ctk.CTkLabel(
                    risk,
                    text=f"· {item}",
                    font=font(8),
                    text_color="#D8AAB5",
                    wraplength=350,
                    justify="left",
                    anchor="w",
                ).pack(fill="x", padx=10, pady=(1, 0))
            ctk.CTkFrame(risk, height=3, fg_color="transparent").pack()

        if self.correction_open:
            box = ctk.CTkFrame(outer, fg_color="transparent")
            box.pack(fill="x", padx=14, pady=(7, 0))
            self.correction_entry = ctk.CTkEntry(
                box,
                height=32,
                corner_radius=7,
                fg_color=BG_SOFT,
                border_color=BORDER,
                placeholder_text="哪里理解错了？直接告诉它…",
                font=font(9),
                text_color=TEXT,
            )
            self.correction_entry.pack(fill="x")
            if self.correction_text:
                self.correction_entry.insert(0, self.correction_text)
            self.correction_entry.bind("<KeyRelease>", lambda _e: self._correction_changed())
            ctk.CTkButton(
                box,
                text="记录纠偏",
                height=28,
                corner_radius=7,
                fg_color="#102A29",
                hover_color="#143B37",
                text_color=ACCENT,
                font=font(8),
                command=self._record_correction,
            ).pack(anchor="w", pady=(4, 0))
        else:
            ctk.CTkButton(
                outer,
                text="理解有偏差？纠正它 →",
                height=24,
                fg_color="transparent",
                hover_color=BG_SOFT,
                text_color="#7FCFC5",
                font=font(8),
                command=self._toggle_correction,
            ).pack(anchor="w", padx=10, pady=(7, 10))

        self._render_questions(panel, snapshot)

    def _section_label(self, parent, text: str, color: str = FAINT) -> None:
        ctk.CTkLabel(parent, text=text, font=font(8, "bold"), text_color=color, anchor="w").pack(
            fill="x", padx=14, pady=(8, 2)
        )

    def _render_questions(self, panel: dict[str, Any], snapshot) -> None:
        questions = panel.get("questions") or []
        outer = card(self.content)
        outer.pack(fill="x", padx=13, pady=(10, 0))
        head = ctk.CTkFrame(outer, fg_color="transparent")
        head.pack(fill="x", padx=14, pady=(11, 0))
        ctk.CTkLabel(head, text="CLARIFY · 自主澄清", font=mono(9, "bold"), text_color=ACCENT).pack(side="left")
        ctk.CTkLabel(head, text=f"{len(questions)} 个问题", font=font(8), text_color=FAINT).pack(side="right")
        ctk.CTkLabel(
            outer,
            text="点问题展开；选项是模型猜的，可以点选，也可以自己写。记录后到客户端发送下一条消息。",
            font=font(8),
            text_color=MUTED,
            wraplength=390,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=14, pady=(5, 6))

        for index, question in enumerate(questions[:3], start=1):
            qid = str(question.get("id") or f"q{index}")
            selected = self.answers.get(qid, "")
            expanded = qid in self.expanded
            item = ctk.CTkFrame(
                outer,
                fg_color="#0D1622",
                corner_radius=9,
                border_width=1,
                border_color="#223247",
            )
            item.pack(fill="x", padx=12, pady=3)
            head_row = ctk.CTkFrame(item, fg_color="transparent")
            head_row.pack(fill="x")
            ctk.CTkLabel(
                head_row,
                text=f"Q{index}",
                font=mono(8, "bold"),
                text_color=ACCENT,
                fg_color="#102A29",
                corner_radius=4,
                width=24,
                height=17,
            ).pack(side="left", padx=(7, 6), pady=8, anchor="n")
            ctk.CTkButton(
                head_row,
                text=str(question.get("question") or ""),
                font=font(9, "bold"),
                fg_color="transparent",
                hover_color="#12202E",
                text_color=TEXT,
                anchor="w",
                height=32,
                command=lambda q=qid: self._toggle_question(q),
            ).pack(side="left", fill="x", expand=True, padx=(0, 6))
            ctk.CTkLabel(
                head_row,
                text="−" if expanded else "+",
                font=font(12),
                text_color=FAINT,
                width=18,
            ).pack(side="right", padx=(0, 6))

            if selected and not expanded:
                ctk.CTkLabel(
                    item,
                    text=f"已选：{selected}",
                    font=font(8),
                    text_color="#78D9CD",
                    wraplength=340,
                    anchor="w",
                    justify="left",
                ).pack(fill="x", padx=(38, 9), pady=(0, 7))

            if expanded:
                body = ctk.CTkFrame(item, fg_color="transparent")
                body.pack(fill="x", padx=(38, 8), pady=(0, 8))
                why = str(question.get("why") or "")
                if why:
                    ctk.CTkLabel(
                        body,
                        text=f"为什么问 · {why}",
                        font=font(8),
                        text_color=FAINT,
                        wraplength=340,
                        justify="left",
                        anchor="w",
                    ).pack(fill="x", pady=(0, 5))
                for option in question.get("options") or []:
                    active = option == selected
                    ctk.CTkButton(
                        body,
                        text=str(option),
                        height=29,
                        corner_radius=7,
                        fg_color="#102A29" if active else "#111C2A",
                        hover_color="#143B37" if active else "#1B2A3D",
                        border_width=1,
                        border_color=ACCENT if active else BORDER,
                        text_color="#B9FFF7" if active else "#C3D2E6",
                        font=font(9),
                        anchor="w",
                        command=lambda q=qid, value=str(option): self._choose(q, value),
                    ).pack(fill="x", pady=2)
                entry = ctk.CTkEntry(
                    body,
                    height=31,
                    corner_radius=7,
                    fg_color=BG_SOFT,
                    border_color=BORDER,
                    placeholder_text="或者直接输入你的回答…",
                    font=font(9),
                    text_color=TEXT,
                )
                entry.pack(fill="x", pady=(5, 0))
                if selected:
                    entry.insert(0, selected)
                entry.bind(
                    "<KeyRelease>",
                    lambda _e, q=qid, e=entry: self._answer_changed(q, e.get()),
                )
                self._answer_entries[qid] = entry

        bar = ctk.CTkFrame(outer, fg_color="transparent")
        bar.pack(fill="x", padx=12, pady=(8, 12))
        count = sum(1 for value in self.answers.values() if value.strip())
        ctk.CTkLabel(
            bar,
            text=f"{count} / {len(questions[:3])} 已回答",
            font=font(8),
            text_color=FAINT,
        ).pack(side="left")
        self.record_button = ctk.CTkButton(
            bar,
            text="回答已记录" if snapshot.pending_answers else "记录回答",
            width=126,
            height=33,
            corner_radius=8,
            fg_color=ACCENT if not snapshot.pending_answers else "#143B37",
            hover_color=ACCENT_HOVER,
            text_color=ACCENT_TEXT,
            font=font(9, "bold"),
            state="disabled" if snapshot.pending_answers else "normal",
            command=self._record_answers,
        )
        self.record_button.pack(side="right")

        if snapshot.pending_answers or snapshot.pending_correction:
            pending = ctk.CTkFrame(
                outer,
                fg_color="#102A29",
                corner_radius=8,
                border_width=1,
                border_color="#2A4A49",
            )
            pending.pack(fill="x", padx=12, pady=(0, 12))
            ctk.CTkLabel(
                pending,
                text="已记录。现在到 AI 客户端发送任意消息（例如“继续”），下一轮会把回答注入当前模型。",
                font=font(8),
                text_color="#A1E9DE",
                wraplength=350,
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=10, pady=(7, 2))
            ctk.CTkButton(
                pending,
                text="复制“继续”提示",
                width=100,
                height=24,
                corner_radius=6,
                fg_color="transparent",
                border_width=1,
                border_color="#2A4A49",
                hover_color="#143B37",
                text_color=ACCENT,
                font=font(8),
                command=lambda: self._copy(CLIENT_HINT, "“继续”提示已复制"),
            ).pack(anchor="w", padx=8, pady=(0, 7))

    # ------------------------------------------------------------------ actions
    def _toggle_question(self, qid: str) -> None:
        if qid in self.expanded:
            self.expanded.remove(qid)
        else:
            self.expanded.add(qid)
        self.render()

    def _choose(self, qid: str, value: str) -> None:
        self.answers[qid] = value
        self.render()

    def _answer_changed(self, qid: str, value: str) -> None:
        value = value.strip()
        if value:
            self.answers[qid] = value
        else:
            self.answers.pop(qid, None)

    def _toggle_correction(self) -> None:
        self.correction_open = not self.correction_open
        self.render()

    def _correction_changed(self) -> None:
        try:
            self.correction_text = self.correction_entry.get().strip()
        except Exception:
            pass

    def _record_answers(self) -> None:
        for qid, entry in self._answer_entries.items():
            try:
                value = entry.get().strip()
            except Exception:
                continue
            if value:
                self.answers[qid] = value
        if not self.answers:
            self._toast("先选择或填写至少一个回答", error=True)
            return
        if self.engine.record_answers(self.answers):
            self._toast("回答已记录；到 AI 客户端发送“继续”")
            self.render()
            self.body._parent_canvas.yview_moveto(1.0)
        else:
            self._toast("当前没有可用的会话；让客户端先发一条消息", error=True)

    def _record_correction(self) -> None:
        self._correction_changed()
        if not self.correction_text:
            self._toast("先写下哪里理解错了", error=True)
            return
        if self.engine.record_correction(self.correction_text):
            self._toast("纠偏已记录；到 AI 客户端发送“继续”")
            self.correction_open = False
            self.correction_text = ""
            self.render()
            self.body._parent_canvas.yview_moveto(1.0)
        else:
            self._toast("当前没有可用的会话", error=True)

    def _copy(self, text: str, message: str) -> None:
        self.clipboard_clear()
        self.clipboard_append(text)
        self.update_idletasks()
        self._toast(message)

    def _open_settings(self) -> None:
        SettingsWindow(self, self.engine, self.config_data, on_save=self._config_saved)

    def _config_saved(self, config: AppConfig) -> None:
        old_port = self.server.port
        self.config_data = config
        self.engine.update_config(config)
        self.attributes("-topmost", bool(config.topmost))
        save_config(config)
        if config.port != old_port:
            self.server.stop()
            new_server = GatewayServer(self.engine, config.host, config.port)
            if new_server.start():
                self.server = new_server
                self._toast(f"网关已重启：{new_server.base_url}")
            else:
                self._toast(f"端口 {config.port} 启动失败，仍在旧端口", error=True)
        self.render()

    def _toast(self, message: str, *, error: bool = False) -> None:
        if self._toast_label is not None:
            try:
                self._toast_label.destroy()
            except Exception:
                pass
        if self._toast_job:
            try:
                self.after_cancel(self._toast_job)
            except Exception:
                pass
        self._toast_label = ctk.CTkLabel(
            self,
            text=message,
            font=font(9),
            text_color="#FFF1F3" if error else "#D8FFF9",
            fg_color="#3A1B23" if error else "#123B36",
            corner_radius=9,
            padx=12,
            pady=7,
        )
        self._toast_label.place(relx=0.5, rely=0.965, anchor="s")
        self._toast_label.lift()
        self._toast_job = self.after(2800, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_job = None
        if self._toast_label is not None:
            try:
                self._toast_label.destroy()
            except Exception:
                pass
        self._toast_label = None
