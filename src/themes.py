"""界面风格（主题）定义：纯数据 + QSS 模板生成，不依赖 Qt，可无头单测。

内置 7 套可选风格（菜单顺序即 :data:`THEME_ORDER`）：

- ``apple``     Apple 风格（浅色专业面板：浅灰底 + 白色输入区 + 系统蓝点缀，**默认值**）
- ``system``    跟随系统（Windows 浅色时同 Apple 浅色，深色时自动切换为 Apple 深色）
- ``macaron``   马卡龙色（奶油粉白底 + 覆盆子点缀 + 大圆角）
- ``morandi``   莫兰迪色（暖灰米底 + 鼠尾草绿点缀 + 克制圆角）
- ``cyberpunk`` 赛博朋克（深空黑底 + 霓虹青描边 + 荧光粉点缀）
- ``gta6``      GTA6 落日（粉橙紫渐变卡片 + 奶油输入框 + 琥珀强调）
- ``pixel``     像素风（8-bit 深蓝黑底 + 硬边直角 + NES 调色板 + 等宽字）

配置项：``config.json`` → ``ui.theme``，默认 ``apple``；未知值回退 ``apple``。
菜单（含子菜单）使用 :func:`menu_qss` 生成半透明毛玻璃样式，并配合
:func:`glass_tint` 调用 :mod:`win_blur` 开启 Windows 亚克力模糊。
"""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from typing import Dict, Tuple

import win_blur

#: 可选风格（顺序即菜单顺序，第一项为默认）
THEME_ORDER: Tuple[str, ...] = (
    "apple",
    "system",
    "macaron",
    "morandi",
    "cyberpunk",
    "gta6",
    "pixel",
)
#: 默认风格
DEFAULT_THEME = "apple"

#: 调色板字段说明：
#: bg 卡片底色（可为 qlineargradient 渐变）；border/border_width 卡片描边；
#: radius 卡片圆角；title/text 卡片上的标题/正文；field_* 输入框与预览框；
#: muted/hint/error 状态栏、提示、错误色；accent 强调色；badge_* 语言徽标；
#: btn_* 图标按钮悬停/按下/勾选底色；menu_* 下拉框（QComboBox 列表）；
#: primary_* 对话框主按钮（底色 / 文字 / 悬停 / 按下）；
#: glass_* 毛玻璃菜单（半透明底色 / 描边 / 文字 / 选中底色 / 选中文字 / 分隔线 /
#: 勾选项文字 / Windows 亚克力着色）；icon_* 矢量图标四态颜色；
#: font_family 为空表示沿用系统默认字体。

#: Apple 浅色专业面板（默认风格；「跟随系统」在浅色模式下也用它）
_APPLE_LIGHT: Dict[str, str] = {
    "bg": "#F5F5F7",
    "border": "#D2D2D7",
    "border_width": "1",
    "radius": "12",
    "title": "#1D1D1F",
    "text": "#1D1D1F",
    "field_text": "#1D1D1F",
    "muted": "#6E6E73",
    "hint": "#86868B",
    "accent": "#0071E3",
    "badge_bg": "#E1EEFC",
    "badge_text": "#0071E3",
    "badge_hover": "#D3E6FB",
    "badge_press": "#C2DCF9",
    "btn_hover": "#E8E8ED",
    "btn_press": "#DCDCE1",
    "btn_checked": "#DCEBFC",
    "field_bg": "#FFFFFF",
    "field_border": "#D2D2D7",
    "field_focus": "#0071E3",
    "menu_bg": "#FFFFFF",
    "menu_border": "#D2D2D7",
    "menu_text": "#1D1D1F",
    "menu_sel": "#0071E3",
    "menu_sel_text": "#FFFFFF",
    "error": "#D70015",
    "icon": "#6E6E73",
    "icon_hover": "#1D1D1F",
    "icon_on": "#0071E3",
    "icon_on_hover": "#0062C4",
    "font_family": "Segoe UI Variable Text",
    "primary_bg": "#0071E3",
    "primary_text": "#FFFFFF",
    "primary_hover": "#0077ED",
    "primary_press": "#0062C4",
    "glass_bg": "rgba(248, 248, 250, 0)",
    "glass_border": "rgba(0, 0, 0, 30)",
    "glass_text": "#1D1D1F",
    "glass_sel": "rgba(0, 113, 227, 235)",
    "glass_sel_text": "#FFFFFF",
    "glass_sep": "rgba(0, 0, 0, 22)",
    "glass_check": "#0071E3",
    "glass_tint": "rgba(248, 248, 250, 0)",
}

#: Apple 深色专业面板（「跟随系统」在 Windows 深色模式下使用）
_APPLE_DARK: Dict[str, str] = {
    "bg": "#1C1C1E",
    "border": "#3A3A3C",
    "border_width": "1",
    "radius": "12",
    "title": "#F5F5F7",
    "text": "#F5F5F7",
    "field_text": "#F5F5F7",
    "muted": "#A1A1A6",
    "hint": "#86868B",
    "accent": "#0A84FF",
    "badge_bg": "#12365C",
    "badge_text": "#6CB8FF",
    "badge_hover": "#16416D",
    "badge_press": "#1B4C7F",
    "btn_hover": "#2C2C2E",
    "btn_press": "#3A3A3C",
    "btn_checked": "#12365C",
    "field_bg": "#2C2C2E",
    "field_border": "#48484A",
    "field_focus": "#0A84FF",
    "menu_bg": "#2C2C2E",
    "menu_border": "#48484A",
    "menu_text": "#F5F5F7",
    "menu_sel": "#0A84FF",
    "menu_sel_text": "#FFFFFF",
    "error": "#FF453A",
    "icon": "#A1A1A6",
    "icon_hover": "#F5F5F7",
    "icon_on": "#0A84FF",
    "icon_on_hover": "#64B5FF",
    "font_family": "Segoe UI Variable Text",
    "primary_bg": "#0A84FF",
    "primary_text": "#FFFFFF",
    "primary_hover": "#2E95FF",
    "primary_press": "#0071E3",
    "glass_bg": "rgba(30, 30, 32, 0)",
    "glass_border": "rgba(255, 255, 255, 34)",
    "glass_text": "#F5F5F7",
    "glass_sel": "rgba(10, 132, 255, 235)",
    "glass_sel_text": "#FFFFFF",
    "glass_sep": "rgba(255, 255, 255, 26)",
    "glass_check": "#64B5FF",
    "glass_tint": "rgba(30, 30, 32, 0)",
}

THEMES: Dict[str, Dict[str, str]] = {
    "apple": _APPLE_LIGHT,
    # 跟随系统：浅色 = Apple 浅色（与 apple 相同），深色 = _APPLE_DARK（见 resolve）
    "system": _APPLE_LIGHT,
    "macaron": {
        "bg": "#FFF7FA",
        "border": "#F5C6D8",
        "border_width": "1",
        "radius": "16",
        "title": "#5B3A4D",
        "text": "#4A3B52",
        "field_text": "#4A3B52",
        "muted": "#9A86A4",
        "hint": "#BCA9C6",
        "accent": "#E86A92",
        "badge_bg": "#FFE3EE",
        "badge_text": "#D14C78",
        "badge_hover": "#FFD2E3",
        "badge_press": "#FFBDD5",
        "btn_hover": "#FFEAF2",
        "btn_press": "#FFD8E7",
        "btn_checked": "#E4F6EF",
        "field_bg": "#FFFCFD",
        "field_border": "#F3D3E0",
        "field_focus": "#E86A92",
        "menu_bg": "#FFF7FA",
        "menu_border": "#F5C6D8",
        "menu_text": "#4A3B52",
        "menu_sel": "#FFE3EE",
        "menu_sel_text": "#4A3B52",
        "error": "#D9534F",
        "icon": "#B08BA8",
        "icon_hover": "#8A5F80",
        "icon_on": "#E86A92",
        "icon_on_hover": "#C9436F",
        "font_family": "",
        "primary_bg": "#E86A92",
        "primary_text": "#FFFFFF",
        "primary_hover": "#F07BA0",
        "primary_press": "#D14C78",
        "glass_bg": "rgba(255, 247, 250, 155)",
        "glass_border": "rgba(209, 76, 120, 70)",
        "glass_text": "#4A3B52",
        "glass_sel": "rgba(232, 106, 146, 235)",
        "glass_sel_text": "#FFFFFF",
        "glass_sep": "rgba(209, 76, 120, 50)",
        "glass_check": "#D14C78",
        "glass_tint": "rgba(255, 247, 250, 100)",
    },
    "morandi": {
        "bg": "#F4F1EC",
        "border": "#CFC8BD",
        "border_width": "1",
        "radius": "10",
        "title": "#43423D",
        "text": "#3F3E3A",
        "field_text": "#3F3E3A",
        "muted": "#8A867D",
        "hint": "#A39E94",
        "accent": "#6F8574",
        "badge_bg": "#E3E8E2",
        "badge_text": "#5B7061",
        "badge_hover": "#D6DDD5",
        "badge_press": "#C8D2C7",
        "btn_hover": "#EAE6DF",
        "btn_press": "#DDD8CF",
        "btn_checked": "#E3E8E2",
        "field_bg": "#FAF8F4",
        "field_border": "#D6D0C6",
        "field_focus": "#6F8574",
        "menu_bg": "#F4F1EC",
        "menu_border": "#CFC8BD",
        "menu_text": "#3F3E3A",
        "menu_sel": "#E3E8E2",
        "menu_sel_text": "#3F3E3A",
        "error": "#B35C52",
        "icon": "#8A867D",
        "icon_hover": "#5E5B54",
        "icon_on": "#5B7061",
        "icon_on_hover": "#48594D",
        "font_family": "",
        "primary_bg": "#6F8574",
        "primary_text": "#FFFFFF",
        "primary_hover": "#7D9482",
        "primary_press": "#5B7061",
        "glass_bg": "rgba(244, 241, 236, 160)",
        "glass_border": "rgba(0, 0, 0, 28)",
        "glass_text": "#3F3E3A",
        "glass_sel": "rgba(111, 133, 116, 235)",
        "glass_sel_text": "#FFFFFF",
        "glass_sep": "rgba(0, 0, 0, 20)",
        "glass_check": "#5B7061",
        "glass_tint": "rgba(244, 241, 236, 100)",
    },
    "cyberpunk": {
        "bg": "#0A0E1A",
        "border": "#00E5FF",
        "border_width": "1",
        "radius": "8",
        "title": "#E6FBFF",
        "text": "#D7F7FF",
        "field_text": "#D7F7FF",
        "muted": "#7FB6C9",
        "hint": "#5F93A6",
        "accent": "#00E5FF",
        "badge_bg": "#2A1233",
        "badge_text": "#FF5CB8",
        "badge_hover": "#3A1A4A",
        "badge_press": "#4A2160",
        "btn_hover": "#14213A",
        "btn_press": "#1B2C4C",
        "btn_checked": "#1A2E4A",
        "field_bg": "#0E1626",
        "field_border": "#1E3A5C",
        "field_focus": "#00E5FF",
        "menu_bg": "#0C1322",
        "menu_border": "#00E5FF",
        "menu_text": "#D7F7FF",
        "menu_sel": "#1B2C4C",
        "menu_sel_text": "#FFFFFF",
        "error": "#FF5C7A",
        "icon": "#7FB6C9",
        "icon_hover": "#B7ECFF",
        "icon_on": "#00E5FF",
        "icon_on_hover": "#7BF4FF",
        "font_family": "",
        "primary_bg": "#00E5FF",
        "primary_text": "#0A0E1A",
        "primary_hover": "#5CF0FF",
        "primary_press": "#00B8CC",
        "glass_bg": "rgba(12, 19, 34, 160)",
        "glass_border": "rgba(0, 229, 255, 120)",
        "glass_text": "#D7F7FF",
        "glass_sel": "rgba(0, 229, 255, 90)",
        "glass_sel_text": "#FFFFFF",
        "glass_sep": "rgba(0, 229, 255, 70)",
        "glass_check": "#00E5FF",
        "glass_tint": "rgba(12, 19, 34, 110)",
    },
    "gta6": {
        "bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FF5F8F, stop:0.45 #FF9A5A, stop:1 #7B2FF7)",
        "border": "#FFD3BA",
        "border_width": "1",
        "radius": "14",
        "title": "#FFFFFF",
        "text": "#FFFFFF",
        "field_text": "#2B1B3D",
        "muted": "#FFF1E6",
        "hint": "#FFE2CF",
        "accent": "#FFE45C",
        "badge_bg": "#FFFFFF",
        "badge_text": "#C2185B",
        "badge_hover": "#FFE9F0",
        "badge_press": "#FFD3E1",
        "btn_hover": "rgba(255, 255, 255, 0.22)",
        "btn_press": "rgba(255, 255, 255, 0.36)",
        "btn_checked": "rgba(255, 255, 255, 0.26)",
        "field_bg": "#FFF7F0",
        "field_border": "#FFD9C2",
        "field_focus": "#FFFFFF",
        "menu_bg": "#FFF8F2",
        "menu_border": "#FFC9AE",
        "menu_text": "#2B1B3D",
        "menu_sel": "#FFE0CC",
        "menu_sel_text": "#2B1B3D",
        "error": "#FFF3B0",
        "icon": "#FFFFFF",
        "icon_hover": "#FFE45C",
        "icon_on": "#FFE45C",
        "icon_on_hover": "#FFF3A8",
        "font_family": "",
        "primary_bg": "#FFE45C",
        "primary_text": "#2B1B3D",
        "primary_hover": "#FFF08A",
        "primary_press": "#E6CB3F",
        "glass_bg": "rgba(255, 248, 242, 160)",
        "glass_border": "rgba(255, 201, 174, 200)",
        "glass_text": "#2B1B3D",
        "glass_sel": "rgba(255, 228, 92, 240)",
        "glass_sel_text": "#2B1B3D",
        "glass_sep": "rgba(255, 201, 174, 160)",
        "glass_check": "#C2185B",
        "glass_tint": "rgba(255, 248, 242, 100)",
    },
    "pixel": {
        "bg": "#1A1C2C",
        "border": "#000000",
        "border_width": "2",
        "radius": "0",
        "title": "#FFEC27",
        "text": "#F4F4F4",
        "field_text": "#F4F4F4",
        "muted": "#94B0C2",
        "hint": "#6C8CA3",
        "accent": "#29ADFF",
        "badge_bg": "#29ADFF",
        "badge_text": "#1A1C2C",
        "badge_hover": "#41C4FF",
        "badge_press": "#7BE0FF",
        "btn_hover": "#333C57",
        "btn_press": "#566C86",
        "btn_checked": "#333C57",
        "field_bg": "#0F1020",
        "field_border": "#566C86",
        "field_focus": "#FFEC27",
        "menu_bg": "#1A1C2C",
        "menu_border": "#000000",
        "menu_text": "#F4F4F4",
        "menu_sel": "#333C57",
        "menu_sel_text": "#F4F4F4",
        "error": "#FF004D",
        "icon": "#94B0C2",
        "icon_hover": "#F4F4F4",
        "icon_on": "#FFEC27",
        "icon_on_hover": "#FFF59A",
        "font_family": "Consolas",
        "primary_bg": "#29ADFF",
        "primary_text": "#1A1C2C",
        "primary_hover": "#41C4FF",
        "primary_press": "#7BE0FF",
        "glass_bg": "rgba(26, 28, 44, 175)",
        "glass_border": "rgba(0, 0, 0, 220)",
        "glass_text": "#F4F4F4",
        "glass_sel": "rgba(51, 60, 87, 240)",
        "glass_sel_text": "#F4F4F4",
        "glass_sep": "rgba(255, 255, 255, 30)",
        "glass_check": "#FFEC27",
        "glass_tint": "rgba(26, 28, 44, 115)",
    },
}

#: 不单独出现在菜单里的调色板（「跟随系统」在深色模式下使用）
_EXTRA_PALETTES: Dict[str, Dict[str, str]] = {
    "apple_dark": _APPLE_DARK,
}


def system_prefers_dark() -> bool:
    """当前系统是否为深色模式（Windows 读取「应用模式」；非 Windows 恒为 False）。

    可通过环境变量 ``CC_SYSTEM_DARK=1/0`` 强制指定（测试与截图用）。

    Returns:
        True 表示系统当前为深色模式。
    """
    override = os.environ.get("CC_SYSTEM_DARK", "").strip().lower()
    if override in ("1", "true", "yes", "dark"):
        return True
    if override in ("0", "false", "no", "light"):
        return False
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _kind = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return int(value) == 0
    except Exception:  # noqa: BLE001 - 读不到注册表按浅色处理
        return False


def normalize(name: object) -> str:
    """把任意配置值归一化为合法风格名（未知值回退 :data:`DEFAULT_THEME`）。"""
    value = str(name or "").strip().lower()
    return value if value in THEMES else DEFAULT_THEME


def resolve(name: object) -> str:
    """把风格名解析为实际使用的调色板名。

    ``system``（跟随系统）按系统深浅色解析为 ``apple`` 或 ``apple_dark``，
    其余风格原样返回（未知值先回退默认风格）。
    """
    normalized = normalize(name)
    if normalized == "system":
        return "apple_dark" if system_prefers_dark() else "apple"
    return normalized


def _palette_resolved(resolved: str) -> Dict[str, str]:
    """按已解析的调色板名取调色板。"""
    return _EXTRA_PALETTES.get(resolved) or THEMES[resolved]


def palette(name: object) -> Dict[str, str]:
    """返回指定风格（已按系统深浅色解析）的调色板。"""
    return _palette_resolved(resolve(name))


def icon_colors(name: object) -> Tuple[str, str, str, str]:
    """返回矢量图标的四态颜色：(常态, 悬停, 勾选/激活, 勾选悬停)。"""
    p = palette(name)
    return (p["icon"], p["icon_hover"], p["icon_on"], p["icon_on_hover"])


def status_color(name: object, error: bool = False) -> str:
    """返回状态栏文字颜色（错误态 / 普通态）。"""
    p = palette(name)
    return p["error"] if error else p["muted"]


def glass_tint(name: object) -> Tuple[int, int, int, int]:
    """返回菜单毛玻璃的 Windows 亚克力着色 ``(r, g, b, a)``。"""
    return win_blur.parse_rgba(palette(name)["glass_tint"])


def _font_rule(p: Dict[str, str]) -> str:
    family = p.get("font_family", "")
    if not family:
        return ""
    return (
        "QFrame#card, QLabel, QPushButton, QComboBox, QTextEdit, QTextBrowser, QMenu "
        '{ font-family: "%s", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei"; }\n'
        % family
    )


@lru_cache(maxsize=32)
def _float_qss_resolved(resolved: str) -> str:
    """生成浮窗样式表（按已解析调色板名缓存）。"""
    p = _palette_resolved(resolved)
    radius = int(p["radius"])
    inner = max(0, radius - 4)
    pill = max(0, radius - 1)
    return (
        """
QFrame#card {
    background: %(bg)s;
    border: %(bw)spx solid %(border)s;
    border-radius: %(radius)spx;
}
%(font)sQLabel#titleLabel {
    color: %(title)s;
    font-size: 15px;
    font-weight: 600;
}
QPushButton#langBadge {
    color: %(badge_text)s;
    font-size: 12px;
    font-weight: 600;
    background: %(badge_bg)s;
    border: none;
    border-radius: %(pill)spx;
    padding: 3px 10px;
}
QPushButton#langBadge:hover { background: %(badge_hover)s; }
QPushButton#langBadge:pressed { background: %(badge_press)s; }
QPushButton#iconBtn {
    background: transparent;
    border: none;
    border-radius: %(inner)spx;
    padding: 0px;
}
QPushButton#iconBtn:hover { background: %(btn_hover)s; }
QPushButton#iconBtn:pressed { background: %(btn_press)s; }
QPushButton#iconBtn:checked { background: %(btn_checked)s; }
QPushButton#iconBtn::menu-indicator { image: none; width: 0px; }
QComboBox {
    color: %(field_text)s;
    background: %(field_bg)s;
    border: 1px solid %(field_border)s;
    border-radius: %(inner)spx;
    padding: 3px 8px;
    min-width: 96px;
    font-size: 12px;
}
QComboBox:hover { border: 1px solid %(accent)s; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background: %(menu_bg)s;
    border: 1px solid %(menu_border)s;
    selection-background-color: %(menu_sel)s;
    selection-color: %(menu_sel_text)s;
    color: %(menu_text)s;
    outline: 0px;
    padding: 4px;
}
QTextEdit#inputEdit, QTextBrowser#preview {
    background: %(field_bg)s;
    border: 1px solid %(field_border)s;
    border-radius: %(inner)spx;
    padding: 8px;
    color: %(field_text)s;
    font-size: 15px;
    selection-background-color: %(accent)s;
    selection-color: %(primary_text)s;
}
QTextEdit#inputEdit:focus { border: 1px solid %(field_focus)s; }
QTextBrowser#preview { selection-background-color: %(accent)s; selection-color: %(primary_text)s; }
QLabel#statusLabel { color: %(muted)s; font-size: 12px; }
QLabel#hintLabel { color: %(hint)s; font-size: 11px; }
QLabel#voiceCountdown {
    background: %(error)s;
    color: #FFFFFF;
    border-radius: %(inner)spx;
    padding: 2px 6px;
    font-size: 12px;
    font-weight: 600;
}
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 2px 2px 0px;
}
QScrollBar::handle:vertical {
    background: %(hint)s;
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: %(muted)s; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
    background: transparent;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QSplitter::handle { background: transparent; }
"""
        % {
            "bg": p["bg"],
            "bw": p["border_width"],
            "border": p["border"],
            "radius": radius,
            "inner": inner,
            "pill": pill,
            "font": _font_rule(p),
            "title": p["title"],
            "badge_text": p["badge_text"],
            "badge_bg": p["badge_bg"],
            "badge_hover": p["badge_hover"],
            "badge_press": p["badge_press"],
            "btn_hover": p["btn_hover"],
            "btn_press": p["btn_press"],
            "btn_checked": p["btn_checked"],
            "error": p["error"],
            "field_text": p["field_text"],
            "field_bg": p["field_bg"],
            "field_border": p["field_border"],
            "field_focus": p["field_focus"],
            "accent": p["accent"],
            "primary_text": p["primary_text"],
            "menu_bg": p["menu_bg"],
            "menu_border": p["menu_border"],
            "menu_text": p["menu_text"],
            "menu_sel": p["menu_sel"],
            "menu_sel_text": p["menu_sel_text"],
            "muted": p["muted"],
            "hint": p["hint"],
        }
    )


def float_qss(name: str) -> str:
    """生成浮窗样式表（结果按解析后的调色板名缓存）。"""
    return _float_qss_resolved(resolve(name))


@lru_cache(maxsize=32)
def _menu_qss_resolved(resolved: str) -> str:
    """生成菜单（含子菜单）的毛玻璃样式表（按已解析调色板名缓存）。"""
    p = _palette_resolved(resolved)
    family = p.get("font_family", "")
    font_rule = (
        '    font-family: "%s", "Segoe UI", "Microsoft YaHei UI", "Microsoft YaHei";\n'
        % family
        if family
        else ""
    )
    return (
        """
QMenu {
    background-color: %(glass_bg)s;
    border: 1px solid %(glass_border)s;
    border-radius: 10px;
    padding: 6px;
%(font)s    font-size: 13px;
}
QMenu::item {
    color: %(glass_text)s;
    background: transparent;
    padding: 6px 26px 6px 30px;
    margin: 1px 0px;
    border-radius: 6px;
}
QMenu::item:selected {
    background: %(glass_sel)s;
    color: %(glass_sel_text)s;
}
QMenu::item:checked {
    font-weight: 600;
    color: %(glass_check)s;
}
QMenu::item:checked:selected {
    color: %(glass_sel_text)s;
}
QMenu::item:disabled {
    color: %(hint)s;
}
QMenu::separator {
    height: 1px;
    background: %(glass_sep)s;
    margin: 5px 10px;
}
"""
        % {
            "glass_bg": p["glass_bg"],
            "glass_border": p["glass_border"],
            "glass_text": p["glass_text"],
            "glass_sel": p["glass_sel"],
            "glass_sel_text": p["glass_sel_text"],
            "glass_check": p["glass_check"],
            "glass_sep": p["glass_sep"],
            "hint": p["hint"],
            "font": font_rule,
        }
    )


def menu_qss(name: str) -> str:
    """生成菜单（含子菜单）的毛玻璃样式表（结果按解析后的调色板名缓存）。"""
    return _menu_qss_resolved(resolve(name))


@lru_cache(maxsize=32)
def _popup_qss_resolved(resolved: str) -> str:
    """生成即时翻译弹窗样式表（按已解析调色板名缓存）。"""
    p = _palette_resolved(resolved)
    radius = max(16, int(p["radius"]) + 4)
    btn_radius = 7
    return (
        """
QFrame#popupCard {
    background: %(surface)s;
    border: %(bw)spx solid %(surface_border)s;
    border-radius: %(radius)spx;
}
%(font)sQLabel#srcLabel {
    color: %(muted)s;
    font-size: 12px;
}
QLabel#footerLabel {
    color: %(hint)s;
    font-size: 11px;
}
QTextBrowser#bodyText {
    background: transparent;
    border: none;
    color: %(field_text)s;
    font-size: 17px;
}
QTextBrowser#bodyText QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0px 2px 2px;
}
QTextBrowser#bodyText QScrollBar::handle:vertical {
    background: %(scroll_handle)s;
    min-height: 24px;
    border-radius: 3px;
}
QTextBrowser#bodyText QScrollBar::handle:vertical:hover {
    background: %(accent)s;
}
QTextBrowser#bodyText QScrollBar::add-line:vertical,
QTextBrowser#bodyText QScrollBar::sub-line:vertical {
    height: 0px;
    background: transparent;
}
QTextBrowser#bodyText QScrollBar::add-page:vertical,
QTextBrowser#bodyText QScrollBar::sub-page:vertical {
    background: transparent;
}
QLabel#phoneticLabel {
    color: %(muted)s;
    font-size: 13px;
}
QPushButton#pinButton, QPushButton#closeButton {
    background: transparent;
    border: none;
    border-radius: %(btn_radius)spx;
    padding: 0px;
}
QPushButton#pinButton:hover, QPushButton#closeButton:hover {
    background: %(btn_hover)s;
}
QPushButton#pinButton:pressed, QPushButton#closeButton:pressed {
    background: %(btn_press)s;
}
QPushButton#pinButton:checked {
    background: %(badge_bg)s;
}
QPushButton#speakButton {
    color: %(text)s;
    background: %(surface)s;
    border: 1px solid %(field_border)s;
    border-radius: 13px;
    padding: 4px 12px 4px 8px;
    font-size: 12px;
}
QPushButton#speakButton:hover {
    border-color: %(accent)s;
    color: %(accent)s;
}
QPushButton#voiceButton {
    color: %(muted)s;
    background: transparent;
    border: 1px solid %(field_border)s;
    border-radius: 13px;
    padding: 4px 12px;
    font-size: 12px;
}
QPushButton#voiceButton:hover {
    border-color: %(accent)s;
    color: %(accent)s;
}
"""
        % {
            "surface": p.get("menu_bg", p["bg"]),
            "surface_border": p.get("menu_border", p["border"]),
            "bw": p["border_width"],
            "radius": radius,
            "btn_radius": btn_radius,
            "font": _font_rule(p),
            "muted": p["muted"],
            "hint": p["hint"],
            "field_text": p["field_text"],
            "text": p["text"],
            "field_border": p["field_border"],
            "scroll_handle": p["field_border"],
            "btn_hover": p["btn_hover"],
            "btn_press": p["btn_press"],
            "badge_bg": p["badge_bg"],
            "accent": p["accent"],
        }
    )


def popup_qss(name: str) -> str:
    """生成划词弹窗样式表（结果按解析后的调色板名缓存）。"""
    return _popup_qss_resolved(resolve(name))


@lru_cache(maxsize=32)
def _dialog_qss_resolved(resolved: str) -> str:
    """生成设置类对话框（快捷键设置等）的样式表（按已解析调色板名缓存）。"""
    p = _palette_resolved(resolved)
    radius = max(0, int(p["radius"]) - 4)
    return (
        """
QDialog#settingsDialog {
    background: %(bg)s;
}
%(font)sQLabel#dialogTitle {
    color: %(title)s;
    font-size: 16px;
    font-weight: 600;
}
QLabel#dialogDesc {
    color: %(muted)s;
    font-size: 12px;
}
QLabel#fieldLabel {
    color: %(text)s;
    font-size: 13px;
}
QPushButton#hotkeyEdit {
    color: %(field_text)s;
    background: %(field_bg)s;
    border: 1px solid %(field_border)s;
    border-radius: %(radius)spx;
    padding: 7px 12px;
    font-size: 13px;
    min-width: 180px;
    text-align: center;
}
QPushButton#hotkeyEdit:hover { border-color: %(accent)s; }
QPushButton#hotkeyEdit[recording="true"] {
    border: 2px solid %(accent)s;
    background: %(badge_bg)s;
    color: %(badge_text)s;
}
QLabel#errorLabel {
    color: %(error)s;
    font-size: 12px;
}
QPushButton#dialogButton {
    color: %(text)s;
    background: %(field_bg)s;
    border: 1px solid %(border)s;
    border-radius: %(radius)spx;
    padding: 6px 16px;
    font-size: 13px;
}
QPushButton#dialogButton:hover { border-color: %(accent)s; }
QPushButton#primaryButton {
    color: %(primary_text)s;
    background: %(primary_bg)s;
    border: 1px solid %(primary_bg)s;
    border-radius: %(radius)spx;
    padding: 6px 18px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#primaryButton:hover {
    background: %(primary_hover)s;
    border-color: %(primary_hover)s;
}
QPushButton#primaryButton:pressed {
    background: %(primary_press)s;
    border-color: %(primary_press)s;
}
QLineEdit#historySearch {
    color: %(field_text)s;
    background: %(field_bg)s;
    border: 1px solid %(field_border)s;
    border-radius: %(radius)spx;
    padding: 6px 10px;
    font-size: 13px;
}
QLineEdit#historySearch:focus { border-color: %(accent)s; }
QLineEdit#engineInput, QPlainTextEdit#engineInput, QComboBox#engineCombo {
    color: %(field_text)s;
    background: %(field_bg)s;
    border: 1px solid %(field_border)s;
    border-radius: %(radius)spx;
    padding: 5px 8px;
    font-size: 13px;
}
QLineEdit#engineInput:focus, QPlainTextEdit#engineInput:focus, QComboBox#engineCombo:focus {
    border-color: %(accent)s;
}
QListWidget#engineList {
    color: %(text)s;
    background: %(field_bg)s;
    border: 1px solid %(border)s;
    border-radius: %(radius)spx;
    padding: 4px;
    font-size: 13px;
    outline: 0;
}
QListWidget#engineList::item {
    padding: 6px 8px;
    border-radius: %(radius)spx;
    border-bottom: 1px solid %(border)s;
}
QListWidget#engineList::item:hover {
    background: %(badge_bg)s;
    color: %(badge_text)s;
}
QListWidget#engineList::item:selected {
    background: %(badge_bg)s;
    color: %(badge_text)s;
}
QLabel#historyCount, QLabel#historyEmpty {
    color: %(muted)s;
    font-size: 12px;
}
QListWidget#historyList {
    color: %(text)s;
    background: %(field_bg)s;
    border: 1px solid %(border)s;
    border-radius: %(radius)spx;
    padding: 4px;
    font-size: 13px;
    outline: 0;
}
QListWidget#historyList::item {
    padding: 8px 10px;
    border-radius: %(radius)spx;
    border-bottom: 1px solid %(border)s;
}
QListWidget#historyList::item:hover {
    background: %(badge_bg)s;
    color: %(badge_text)s;
}
QListWidget#historyList::item:selected {
    background: %(badge_bg)s;
    color: %(badge_text)s;
}
"""
        % {
            "bg": p["bg"],
            "title": p["title"],
            "text": p["text"],
            "muted": p["muted"],
            "field_text": p["field_text"],
            "field_bg": p["field_bg"],
            "field_border": p["field_border"],
            "border": p["border"],
            "accent": p["accent"],
            "badge_bg": p["badge_bg"],
            "badge_text": p["badge_text"],
            "primary_bg": p["primary_bg"],
            "primary_text": p["primary_text"],
            "primary_hover": p["primary_hover"],
            "primary_press": p["primary_press"],
            "error": p["error"],
            "radius": radius,
            "font": _font_rule(p),
        }
    )


def dialog_qss(name: str) -> str:
    """生成设置类对话框（快捷键设置等）的样式表，跟随当前界面风格。

    Args:
        name: 风格名，见 :data:`THEME_ORDER`。

    Returns:
        可直接传给 ``QDialog.setStyleSheet`` 的 QSS 字符串。
    """
    return _dialog_qss_resolved(resolve(name))


@lru_cache(maxsize=32)
def _emoji_qss_resolved(resolved: str) -> str:
    """生成 Emoji 表情选择面板的样式表（按已解析调色板名缓存）。"""
    p = _palette_resolved(resolved)
    radius = max(0, int(p["radius"]) - 2)
    return (
        """
QFrame#emojiPanel {
    background: transparent;
}
QFrame#emojiCard {
    background: %(bg)s;
    border: 1px solid %(border)s;
    border-radius: %(radius)spx;
}
QLabel#emojiTitle {
    color: %(title)s;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#emojiTab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: %(radius)spx;
    padding: 0px;
}
QPushButton#emojiTab:hover {
    background: %(field_bg)s;
    border-color: %(border)s;
}
QPushButton#emojiTab:checked {
    background: %(badge_bg)s;
    border-color: %(accent)s;
}
QPushButton#emojiBtn {
    background: transparent;
    border: none;
    border-radius: %(radius)spx;
    padding: 0px;
}
QPushButton#emojiBtn:hover {
    background: %(field_bg)s;
}
QPushButton#emojiBtn:pressed {
    background: %(badge_bg)s;
}
"""
        % {
            "bg": p["bg"],
            "title": p["title"],
            "border": p["border"],
            "accent": p["accent"],
            "field_bg": p["field_bg"],
            "badge_bg": p["badge_bg"],
            "radius": radius,
        }
    )


def emoji_qss(name: str) -> str:
    """生成 Emoji 表情选择面板的样式表，跟随当前界面风格。

    Args:
        name: 风格名，见 :data:`THEME_ORDER`。

    Returns:
        可直接传给 ``QFrame.setStyleSheet`` 的 QSS 字符串。
    """
    return _emoji_qss_resolved(resolve(name))
