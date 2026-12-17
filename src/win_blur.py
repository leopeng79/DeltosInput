"""Windows 毛玻璃（Acrylic）窗口背景：纯 ctypes 实现，不依赖 Qt，可无头单测。

用途：给菜单等弹出窗口的原生句柄开启系统级背景模糊（毛玻璃），配合 Qt 侧
``WA_TranslucentBackground`` + 半透明 QSS 底色实现「毛玻璃菜单」。

实现策略：
- 优先 ``SetWindowCompositionAttribute(ACCENT_ENABLE_ACRYLICBLURBEHIND)``
  （Windows 10 1803+ / Windows 11 均可用），带一层很淡的着色（tint）与模糊；
- 失败则退回 ``ACCENT_ENABLE_BLURBEHIND``（更老的 Windows 10）；
- Windows 11 额外请求窗口圆角（``DWMWA_WINDOW_CORNER_PREFERENCE``），失败忽略；
- 非 Windows 或任何异常都返回 ``False``（菜单仍有半透明底色，只是没有系统模糊）。
"""

from __future__ import annotations

import ctypes
import re
import sys
from typing import Tuple

#: RGBA 四元组（每项 0–255）
Rgba = Tuple[int, int, int, int]

#: SetWindowCompositionAttribute 的属性号与 AccentState 取值
WCA_ACCENT_POLICY = 19
ACCENT_ENABLE_BLURBEHIND = 3
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4
ACCENT_FLAG_DRAW_ALL_BORDERS = 2

#: DwmSetWindowAttribute：窗口圆角偏好（Windows 11）
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_ROUND = 2

_RGBA_RE = re.compile(
    r"rgba?\(\s*([0-9]*\.?[0-9]+)\s*,\s*([0-9]*\.?[0-9]+)\s*,\s*([0-9]*\.?[0-9]+)"
    r"(?:\s*,\s*([0-9]*\.?[0-9]+))?\s*\)"
)
_HEX_RE = re.compile(r"^#([0-9a-fA-F]{6})$")


class _AccentPolicy(ctypes.Structure):
    """ACCENT_POLICY 结构体（user32!SetWindowCompositionAttribute 的入参）。"""

    _fields_ = [
        ("AccentState", ctypes.c_int),
        ("AccentFlags", ctypes.c_int),
        ("GradientColor", ctypes.c_uint),
        ("AnimationId", ctypes.c_int),
    ]


class _WindowCompositionAttributeData(ctypes.Structure):
    """WINDOWCOMPOSITIONATTRIBDATA 结构体。"""

    _fields_ = [
        ("Attribute", ctypes.c_int),
        ("Data", ctypes.c_void_p),
        ("SizeOfData", ctypes.c_size_t),
    ]


def _clamp(value: float) -> int:
    return max(0, min(255, int(round(value))))


def parse_rgba(text: str) -> Rgba:
    """把 ``rgba(r, g, b, a)`` 或 ``#RRGGBB`` 解析为 ``(r, g, b, a)``。

    ``rgba`` 的 alpha 支持 0–255 整数，也支持 0–1 小数（自动换算为 0–255）；
    ``rgb(...)`` 视为不透明。无法解析时返回不透明白色 ``(255, 255, 255, 255)``。

    Args:
        text: CSS 颜色字符串，例如 ``"rgba(248, 248, 250, 150)"`` 或 ``"#1D1D1F"``。

    Returns:
        ``(r, g, b, a)``，每项 0–255。
    """
    raw = str(text or "").strip()
    match = _RGBA_RE.match(raw)
    if match:
        r, g, b = (float(match.group(i)) for i in (1, 2, 3))
        alpha_text = match.group(4)
        if alpha_text is None:
            a = 255.0
        else:
            a = float(alpha_text)
            if "." in alpha_text and a <= 1.0:
                a *= 255.0
        return (_clamp(r), _clamp(g), _clamp(b), _clamp(a))
    hex_match = _HEX_RE.match(raw)
    if hex_match:
        value = hex_match.group(1)
        return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), 255)
    return (255, 255, 255, 255)


def rgba_to_abgr(rgba: Rgba) -> int:
    """把 ``(r, g, b, a)`` 转成 Win32 ``ACCENT_POLICY.GradientColor`` 使用的 0xAABBGGRR。

    Args:
        rgba: ``(r, g, b, a)``，每项 0–255。

    Returns:
        32 位整数 ``(a << 24) | (b << 16) | (g << 8) | r``。
    """
    r, g, b, a = (_clamp(v) for v in rgba)
    return (a << 24) | (b << 16) | (g << 8) | r


def _set_round_corners(hwnd: int) -> None:
    """Windows 11：请求窗口使用系统圆角（老系统或失败时静默忽略）。"""
    try:
        dwmapi = ctypes.windll.dwmapi
        pref = ctypes.c_int(DWMWCP_ROUND)
        dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd),
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(pref),
            ctypes.sizeof(pref),
        )
    except Exception:  # noqa: BLE001 - 仅影响圆角观感
        pass


def enable_acrylic(hwnd: int, tint: Rgba) -> bool:
    """给指定窗口开启亚克力毛玻璃背景（可重复调用）。

    Args:
        hwnd: 原生窗口句柄（Qt 侧传 ``int(widget.winId())``）。
        tint: 模糊层着色 ``(r, g, b, a)``；alpha 越小越通透（建议 60–120）。

    Returns:
        True 表示已成功开启（亚克力或普通模糊）；非 Windows / 失败返回 False。
    """
    if sys.platform != "win32" or not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        setter = getattr(user32, "SetWindowCompositionAttribute", None)
        if setter is None:
            return False
        setter.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WindowCompositionAttributeData)]
        setter.restype = ctypes.c_int
        color = rgba_to_abgr(tint)
        ok = False
        # 先试亚克力（带模糊 + 轻着色），不行再退回普通模糊
        for state, flags in (
            (ACCENT_ENABLE_ACRYLICBLURBEHIND, ACCENT_FLAG_DRAW_ALL_BORDERS),
            (ACCENT_ENABLE_BLURBEHIND, 0),
        ):
            policy = _AccentPolicy(state, flags, color, 0)
            data = _WindowCompositionAttributeData(
                WCA_ACCENT_POLICY, ctypes.addressof(policy), ctypes.sizeof(policy)
            )
            if setter(ctypes.c_void_p(int(hwnd)), ctypes.byref(data)):
                ok = True
                break
        _set_round_corners(int(hwnd))
        return ok
    except Exception:  # noqa: BLE001 - 毛玻璃只是观感增强，失败不能影响程序
        return False
