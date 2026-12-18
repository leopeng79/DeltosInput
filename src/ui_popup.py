"""DeltosInput划词弹窗（PySide6 实现）。

由全局热键（默认 F8）触发，显示在鼠标附近，不抢焦点，
``popup_timeout_ms`` 后自动关闭。样式与浮窗保持统一的浅色卡片风。
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Any, Dict, Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import i18n
import themes
import win_input

_POPUP_WIDTH = 420
_BODY_MAX_HEIGHT = 200
_ORIGINAL_MAX_CHARS = 60


_GWL_EXSTYLE = -20
_WS_EX_NOACTIVATE = 0x08000000


class PopupWindow(QWidget):
    """划词结果弹窗（不抢焦点、自动关闭）。

    Args:
        cfg: 配置字典。
        parent: 父窗口，弹窗为顶层窗口，传 None。
    """

    def __init__(self, cfg: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Dict[str, Any] = cfg
        self._theme: str = themes.DEFAULT_THEME
        self._is_error: bool = False

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

        self._init_window()
        self._build_ui()
        self.apply_theme()

    # -- 构建 -------------------------------------------------------------
    def _init_window(self) -> None:
        """设置无边框、置顶、不抢焦点的窗口属性。"""
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(_POPUP_WIDTH)
        self.setWindowTitle(i18n.t("popup.title"))

    def _build_ui(self) -> None:
        """搭建「原文小字 + 译文主体 + 底部信息」布局。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("popupCard")
        root.addWidget(card)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        self._src_label = QLabel(card)
        self._src_label.setObjectName("srcLabel")
        self._src_label.setWordWrap(True)

        self._body = QTextBrowser(card)
        self._body.setObjectName("bodyText")
        self._body.setReadOnly(True)
        self._body.setFrameShape(QFrame.Shape.NoFrame)
        self._body.setMaximumHeight(_BODY_MAX_HEIGHT)
        self._body.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._body.setOpenExternalLinks(False)

        self._footer = QLabel(card)
        self._footer.setObjectName("footerLabel")
        self._footer.setWordWrap(True)

        layout.addWidget(self._src_label)
        layout.addWidget(self._body, 1)
        layout.addWidget(self._footer)

    # -- 对外接口 ---------------------------------------------------------
    def show_content(
        self,
        original: str,
        body: str,
        footer: str,
        timeout_ms: int,
        is_error: bool = False,
    ) -> None:
        """展示弹窗内容并在超时后自动关闭。

        Args:
            original: 原文（会截断为一行显示）。
            body: 主体文本（译文或错误信息）。
            footer: 底部信息，例如「彩云小译 · 0.9s · 6 秒后自动关闭」。
            timeout_ms: 自动关闭的毫秒数。
            is_error: True 时主体文字用红色显示。
        """
        self._timer.stop()

        source = " ".join((original or "").split())
        if len(source) > _ORIGINAL_MAX_CHARS:
            source = source[:_ORIGINAL_MAX_CHARS] + "…"
        if source:
            self._src_label.setText(i18n.t("popup.source", text=source))
            self._src_label.show()
        else:
            self._src_label.setText("")
            self._src_label.hide()

        self._body.setPlainText(body or "")
        self._is_error = bool(is_error)
        self._style_body()
        self._footer.setText(footer or "")

        self.adjustSize()
        self._place_near_cursor()
        self.show()
        self.raise_()
        self._apply_noactivate()
        self._timer.start(max(800, int(timeout_ms)))

    def apply_theme(self, name: Optional[str] = None) -> None:
        """应用界面风格（样式表 + 正文颜色），与浮窗保持一致。

        Args:
            name: 风格名，见 :data:`themes.THEME_ORDER`；None 时读取当前配置。
        """
        if name is None:
            ui_cfg = self._cfg.get("ui")
            name = ui_cfg.get("theme", themes.DEFAULT_THEME) if isinstance(ui_cfg, dict) else themes.DEFAULT_THEME
        self._theme = themes.normalize(name)
        self.setStyleSheet(themes.popup_qss(self._theme))
        self._style_body()

    def _style_body(self) -> None:
        """按当前主题与是否错误态刷新正文文字样式。"""
        p = themes.palette(self._theme)
        color = p["error"] if self._is_error else p["field_text"]
        size = 14 if self._is_error else 17
        self._body.setStyleSheet(
            "QTextBrowser#bodyText { background: transparent; border: none;"
            " color: %s; font-size: %dpx; }" % (color, size)
        )

    def retranslate_ui(self) -> None:
        """按当前界面语言刷新窗口标题（切换语言后由主程序调用）。"""
        self.setWindowTitle(i18n.t("popup.title"))

    # -- 内部逻辑 ---------------------------------------------------------
    def _place_near_cursor(self) -> None:
        """把弹窗移动到鼠标附近并 clamp 到屏幕可用区域。"""
        cursor_x, cursor_y = win_input.get_cursor_pos()
        screen = QGuiApplication.screenAt(QPoint(cursor_x, cursor_y))
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geometry: QRect = (
            screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        )
        width = self.width() or _POPUP_WIDTH
        height = self.height() or 160
        x = cursor_x + 16
        y = cursor_y + 20
        if x + width > geometry.right():
            x = cursor_x - width - 16
        x = max(geometry.left(), min(x, geometry.right() - width))
        y = max(geometry.top(), min(y, geometry.bottom() - height))
        self.move(int(x), int(y))

    def _apply_noactivate(self) -> None:
        """给窗口加上 WS_EX_NOACTIVATE，确保弹出时不抢走焦点。"""
        try:
            hwnd = int(self.winId())
        except Exception:  # noqa: BLE001 - 拿不到句柄时放弃设置
            return
        try:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            get_long = user32.GetWindowLongW
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            get_long.restype = ctypes.c_long
            set_long = user32.SetWindowLongW
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
            set_long.restype = ctypes.c_long
            ex_style = get_long(wintypes.HWND(hwnd), _GWL_EXSTYLE)
            set_long(wintypes.HWND(hwnd), _GWL_EXSTYLE, ex_style | _WS_EX_NOACTIVATE)
        except Exception:  # noqa: BLE001 - 设置失败不影响显示
            pass

    def hideEvent(self, event) -> None:
        """隐藏时停止自动关闭计时器并清空文本，释放原文/译文引用。

        Args:
            event: 隐藏事件。
        """
        self._timer.stop()
        self._src_label.setText("")
        self._body.setPlainText("")
        self._footer.setText("")
        super().hideEvent(event)
