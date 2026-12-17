"""界面风格（主题）定义：纯数据 + QSS 模板生成，不依赖 Qt，可无头单测。

内置 6 套风格：
- ``system``    系统默认（当前浅色卡片风，默认值）
- ``macaron``   马卡龙色（奶油粉白底 + 覆盆子点缀 + 大圆角）
- ``morandi``   莫兰迪色（暖灰米底 + 鼠尾草绿点缀 + 克制圆角）
- ``cyberpunk`` 赛博朋克（深空黑底 + 霓虹青描边 + 荧光粉点缀）
- ``gta6``      GTA6 落日（粉橙紫渐变卡片 + 奶油输入框 + 琥珀强调）
- ``pixel``     像素风（8-bit 深蓝黑底 + 硬边直角 + NES 调色板 + 等宽字）

配置项：``config.json`` → ``ui.theme``，默认 ``system``；未知值回退 ``system``。
"""
from __future__ import annotations

from functools import lru_cache
from typing import Dict, Tuple

#: 可选风格（顺序即菜单顺序，第一项为默认）
THEME_ORDER: Tuple[str, ...] = ("system", "macaron", "morandi", "cyberpunk", "gta6", "pixel")
#: 默认风格
DEFAULT_THEME = "system"

#: 调色板字段说明：
#: bg 卡片底色（可为 qlineargradient 渐变）；border/border_width 卡片描边；
#: radius 卡片圆角；title/text 卡片上的标题/正文；field_* 输入框与预览框；
#: muted/hint/error 状态栏、提示、错误色；accent 强调色；badge_* 语言徽标；
#: btn_* 图标按钮悬停/按下/勾选底色；menu_* 下拉菜单；icon_* 矢量图标四态颜色；
#: font_family 为空表示沿用系统默认字体。
THEMES: Dict[str, Dict[str, str]] = {
    "system": {
        "bg": "#FFFFFF",
        "border": "#E5E7EB",
        "border_width": "1",
        "radius": "12",
        "title": "#111827",
        "text": "#111827",
        "field_text": "#111827",
        "muted": "#6B7280",
        "hint": "#9CA3AF",
        "accent": "#2563EB",
        "badge_bg": "#EFF6FF",
        "badge_text": "#2563EB",
        "badge_hover": "#DBEAFE",
        "badge_press": "#BFDBFE",
        "btn_hover": "#F3F4F6",
        "btn_press": "#E5E7EB",
        "btn_checked": "#EFF6FF",
        "field_bg": "#F9FAFB",
        "field_border": "#E5E7EB",
        "field_focus": "#2563EB",
        "menu_bg": "#FFFFFF",
        "menu_border": "#E5E7EB",
        "menu_text": "#111827",
        "menu_sel": "#EFF6FF",
        "error": "#DC2626",
        "icon": "#6B7280",
        "icon_hover": "#374151",
        "icon_on": "#2563EB",
        "icon_on_hover": "#1D4ED8",
        "font_family": "",
    },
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
        "error": "#D9534F",
        "icon": "#B08BA8",
        "icon_hover": "#8A5F80",
        "icon_on": "#E86A92",
        "icon_on_hover": "#C9436F",
        "font_family": "",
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
        "error": "#B35C52",
        "icon": "#8A867D",
        "icon_hover": "#5E5B54",
        "icon_on": "#5B7061",
        "icon_on_hover": "#48594D",
        "font_family": "",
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
        "error": "#FF5C7A",
        "icon": "#7FB6C9",
        "icon_hover": "#B7ECFF",
        "icon_on": "#00E5FF",
        "icon_on_hover": "#7BF4FF",
        "font_family": "",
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
        "error": "#FFF3B0",
        "icon": "#FFFFFF",
        "icon_hover": "#FFE45C",
        "icon_on": "#FFE45C",
        "icon_on_hover": "#FFF3A8",
        "font_family": "",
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
        "error": "#FF004D",
        "icon": "#94B0C2",
        "icon_hover": "#F4F4F4",
        "icon_on": "#FFEC27",
        "icon_on_hover": "#FFF59A",
        "font_family": "Consolas",
    },
}


def normalize(name: object) -> str:
    """把任意配置值归一化为合法风格名（未知值回退 ``system``）。"""
    value = str(name or "").strip().lower()
    return value if value in THEMES else DEFAULT_THEME


def palette(name: object) -> Dict[str, str]:
    """返回指定风格的调色板（未知值回退默认风格）。"""
    return THEMES[normalize(name)]


def icon_colors(name: object) -> Tuple[str, str, str, str]:
    """返回矢量图标的四态颜色：(常态, 悬停, 勾选/激活, 勾选悬停)。"""
    p = palette(name)
    return (p["icon"], p["icon_hover"], p["icon_on"], p["icon_on_hover"])


def status_color(name: object, error: bool = False) -> str:
    """返回状态栏文字颜色（错误态 / 普通态）。"""
    p = palette(name)
    return p["error"] if error else p["muted"]


def _font_rule(p: Dict[str, str]) -> str:
    family = p.get("font_family", "")
    if not family:
        return ""
    return (
        "QFrame#card, QLabel, QPushButton, QComboBox, QTextEdit, QTextBrowser, QMenu "
        '{ font-family: "%s", "Microsoft YaHei"; }\n' % family
    )


@lru_cache(maxsize=16)
def float_qss(name: str) -> str:
    """生成浮窗样式表（结果按风格名缓存）。"""
    p = palette(name)
    radius = int(p["radius"])
    inner = max(0, radius - 4)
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
    border-radius: %(inner)spx;
    padding: 2px 8px;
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
    selection-color: %(menu_text)s;
    color: %(menu_text)s;
}
QTextEdit#inputEdit, QTextBrowser#preview {
    background: %(field_bg)s;
    border: 1px solid %(field_border)s;
    border-radius: %(inner)spx;
    padding: 8px;
    color: %(field_text)s;
    font-size: 15px;
}
QTextEdit#inputEdit:focus { border: 1px solid %(field_focus)s; }
QLabel#statusLabel { color: %(muted)s; font-size: 12px; }
QLabel#hintLabel { color: %(hint)s; font-size: 11px; }
QMenu { background: %(menu_bg)s; border: 1px solid %(menu_border)s; padding: 4px 0; }
QMenu::item { padding: 5px 22px 5px 26px; color: %(menu_text)s; font-size: 13px; }
QMenu::item:selected { background: %(menu_sel)s; }
QMenu::item:checked { font-weight: 600; color: %(accent)s; }
QSplitter::handle { background: transparent; }
"""
        % {
            "bg": p["bg"],
            "bw": p["border_width"],
            "border": p["border"],
            "radius": radius,
            "inner": inner,
            "font": _font_rule(p),
            "title": p["title"],
            "badge_text": p["badge_text"],
            "badge_bg": p["badge_bg"],
            "badge_hover": p["badge_hover"],
            "badge_press": p["badge_press"],
            "btn_hover": p["btn_hover"],
            "btn_press": p["btn_press"],
            "btn_checked": p["btn_checked"],
            "field_text": p["field_text"],
            "field_bg": p["field_bg"],
            "field_border": p["field_border"],
            "field_focus": p["field_focus"],
            "accent": p["accent"],
            "menu_bg": p["menu_bg"],
            "menu_border": p["menu_border"],
            "menu_text": p["menu_text"],
            "menu_sel": p["menu_sel"],
            "muted": p["muted"],
            "hint": p["hint"],
        }
    )


@lru_cache(maxsize=16)
def popup_qss(name: str) -> str:
    """生成划词弹窗样式表（结果按风格名缓存）。"""
    p = palette(name)
    radius = int(p["radius"])
    return (
        """
QFrame#popupCard {
    background: %(bg)s;
    border: %(bw)spx solid %(border)s;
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
"""
        % {
            "bg": p["bg"],
            "bw": p["border_width"],
            "border": p["border"],
            "radius": radius,
            "font": _font_rule(p),
            "muted": p["muted"],
            "hint": p["hint"],
            "field_text": p["field_text"],
        }
    )


@lru_cache(maxsize=16)
def dialog_qss(name: str) -> str:
    """生成设置类对话框（快捷键设置等）的样式表，跟随当前界面风格（结果按风格名缓存）。

    Args:
        name: 风格名，见 :data:`THEME_ORDER`。

    Returns:
        可直接传给 ``QDialog.setStyleSheet`` 的 QSS 字符串。
    """
    p = palette(name)
    radius = max(6, int(p["radius"]) - 2)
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
    color: %(badge_text)s;
    background: %(badge_bg)s;
    border: 1px solid %(accent)s;
    border-radius: %(radius)spx;
    padding: 6px 18px;
    font-size: 13px;
    font-weight: 600;
}
QPushButton#primaryButton:hover { background: %(badge_hover)s; }
QPushButton#primaryButton:pressed { background: %(badge_press)s; }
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
            "badge_hover": p["badge_hover"],
            "badge_press": p["badge_press"],
            "error": p["error"],
            "radius": radius,
            "font": _font_rule(p),
        }
    )
