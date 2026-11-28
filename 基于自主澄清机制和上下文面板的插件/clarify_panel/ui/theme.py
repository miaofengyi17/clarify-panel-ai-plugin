"""Visual tokens for the desktop panel."""

from __future__ import annotations

from pathlib import Path

import customtkinter as ctk
from PIL import Image

BG = "#080C13"
BG_SOFT = "#0C121D"
CARD = "#111927"
CARD_ALT = "#151F2E"
BORDER = "#223047"
BORDER_SOFT = "#1A2638"
TEXT = "#ECF3FF"
MUTED = "#8B9AB0"
FAINT = "#5D6C82"
ACCENT = "#2DD4BF"
ACCENT_HOVER = "#5EEAD4"
ACCENT_PRESSED = "#14B8A6"
ACCENT_TEXT = "#042F2A"
AMBER = "#F5B94C"
RED = "#FB7185"
BLUE = "#60A5FA"
VIOLET = "#A78BFA"
GREEN = "#34D399"

FONT_UI = "Microsoft YaHei UI"
FONT_MONO = "Consolas"
ASSET_DIR = Path(__file__).resolve().parent.parent / "assets"


def font(size: int, weight: str = "normal") -> tuple[str, int, str]:
    return (FONT_UI, size, weight)


def mono(size: int, weight: str = "normal") -> tuple[str, int, str]:
    return (FONT_MONO, size, weight)


def icon_image(size: int = 32) -> ctk.CTkImage:
    image = Image.open(ASSET_DIR / "icon.png")
    return ctk.CTkImage(light_image=image, dark_image=image, size=(size, size))


def card(parent, **kwargs) -> ctk.CTkFrame:
    options = {
        "fg_color": CARD,
        "corner_radius": 14,
        "border_width": 1,
        "border_color": BORDER,
    }
    options.update(kwargs)
    return ctk.CTkFrame(parent, **options)


def set_window_icon(window) -> None:
    try:
        window.iconbitmap(str(ASSET_DIR / "icon.ico"))
    except Exception:
        try:
            image = Image.open(ASSET_DIR / "icon.png")
            photo = ctk.CTkImage(light_image=image, dark_image=image, size=(32, 32))
            window._icon_ref = photo  # type: ignore[attr-defined]
        except Exception:
            pass


def apply_rounded_corners(window) -> None:
    try:
        import ctypes

        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        preference = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(preference), ctypes.sizeof(preference))
    except Exception:
        pass


def apply_dark_titlebar(window) -> None:
    try:
        import ctypes

        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass
