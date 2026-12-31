"""屏幕中央轻提示（Toast）：用于提示「xxx功能已打开 / 已关闭」。

无边框、置顶、不抢焦点，显示在屏幕正中央，停留约 1 秒后自动淡出消失；
出现 / 消失都带透明度与轻微位移动画（淡入 + 轻微上浮，淡出 + 轻微下沉），
过渡平滑不突兀。

用法::

    toast = ToastWindow(cfg)
    toast.apply_theme("apple")
    toast.show_message("即时翻译已打开")
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QRect,
    Qt,
    QTimer,
)
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import QFrame, QGraphicsDropShadowEffect, QLabel, QVBoxLayout, QWidget

import i18n
import themes

#: 默认停留时长（毫秒）——需求：提示 1 秒后自动关闭
DEFAULT_DURATION_MS = 1000
#: 淡入 / 淡出时长（毫秒）
FADE_IN_MS = 160
FADE_OUT_MS = 240
#: 出现 / 消失时的垂直位移（像素）
SLIDE_PX = 14
#: 默认字号（像素）
FONT_PX = 15
#: 卡片四周留给投影的透明边距（像素）——避免阴影被窗口边界裁成方角
SHADOW_MARGIN = 24


class ToastWindow(QWidget):
    """屏幕中央的轻提示窗口（单例复用，重复调用 show_message 会重新计时）。

    Args:
        cfg: 配置字典（用于读取界面风格）。
        parent: 父窗口，顶层提示传 None。
    """

    def __init__(self, cfg: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Dict[str, Any] = cfg if isinstance(cfg, dict) else {}
        self._theme: str = themes.DEFAULT_THEME
        self._message: str = ""
        self._hiding: bool = False

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setWindowTitle(i18n.t("app.name"))

        self._build_ui()

        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._on_fade_finished)

        self._slide = QPropertyAnimation(self, b"pos", self)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._hold_timer = QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.timeout.connect(self._start_hide)

        self.apply_theme()

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建圆角卡片 + 居中文字（四周留出投影边距）。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN, SHADOW_MARGIN)
        root.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("toastCard")
        root.addWidget(self._card)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(26, 14, 26, 14)
        layout.setSpacing(0)

        self._label = QLabel("", self._card)
        self._label.setObjectName("toastLabel")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._label)

        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(36)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 72))
        self._card.setGraphicsEffect(shadow)

    # -- 对外接口 ---------------------------------------------------------
    def apply_theme(self, name: Optional[str] = None) -> None:
        """应用界面风格（白色浮层卡片 / 深色表面 + 文字取当前主题调色板）。

        Args:
            name: 风格名；None 时读取配置里的 ``ui.theme``。
        """
        if name is None:
            ui_cfg = self._cfg.get("ui")
            name = ui_cfg.get("theme", themes.DEFAULT_THEME) if isinstance(ui_cfg, dict) else themes.DEFAULT_THEME
        self._theme = themes.normalize(name)
        p = themes.palette(self._theme)
        radius = max(18, int(p.get("radius", 14)) + 6)
        self.setStyleSheet(
            "QFrame#toastCard { background: %(bg)s; border: 1px solid %(border)s;"
            " border-radius: %(radius)dpx; }"
            "QLabel#toastLabel { background: transparent; color: %(text)s; font-size: %(font)dpx;"
            ' font-weight: 500; font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif; }'
            % {
                "bg": p.get("menu_bg", p["bg"]),
                "border": p.get("menu_border", p["border"]),
                "radius": radius,
                "text": p["text"],
                "font": FONT_PX,
            }
        )
        self._label.setMinimumHeight(FONT_PX + 10)

    def message(self) -> str:
        """当前（或最近一次）显示的文案。"""
        return self._message

    def is_hiding(self) -> bool:
        """是否正在淡出隐藏。"""
        return self._hiding

    def show_message(self, text: str, duration_ms: int = DEFAULT_DURATION_MS) -> None:
        """在屏幕中央显示一条提示，停留 ``duration_ms`` 后平滑淡出。

        Args:
            text: 提示文案（空串时不显示）。
            duration_ms: 停留毫秒数（默认 1000）。
        """
        message = str(text or "")
        if not message:
            return
        self._message = message
        self._hiding = False
        self._fade.stop()
        self._slide.stop()
        self._hold_timer.stop()

        self._label.setText(message)
        self._label.adjustSize()
        self.adjustSize()

        target = self._centered_pos()
        start = QPoint(target.x(), target.y() + SLIDE_PX)
        self.move(start)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()

        self._fade.setDuration(FADE_IN_MS)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.start()

        self._slide.setDuration(FADE_IN_MS + 40)
        self._slide.setStartValue(start)
        self._slide.setEndValue(target)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.start()

        self._hold_timer.start(max(100, int(duration_ms)))

    def hide_now(self) -> None:
        """立即隐藏（不播放动画）。"""
        self._fade.stop()
        self._slide.stop()
        self._hold_timer.stop()
        self._hiding = False
        self.hide()

    # -- 内部逻辑 ---------------------------------------------------------
    def _centered_pos(self) -> QPoint:
        """计算屏幕正中央（略偏上，视觉更居中）的目标位置。"""
        screen = QGuiApplication.screenAt(self._anchor_point()) or QGuiApplication.primaryScreen()
        geometry: QRect = (
            screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        )
        width = self.width() or 200
        height = self.height() or 44
        x = geometry.left() + (geometry.width() - width) // 2
        y = geometry.top() + int((geometry.height() - height) * 0.46)
        return QPoint(int(x), int(y))

    def _anchor_point(self) -> QPoint:
        """用于选择屏幕的参考点：优先鼠标所在屏幕，否则主屏。"""
        try:
            import win_input

            cx, cy = win_input.get_cursor_pos()
            if cx or cy:
                return QPoint(cx, cy)
        except Exception:  # noqa: BLE001 - 取不到光标位置时退回主屏
            pass
        return QPoint(0, 0)

    def _start_hide(self) -> None:
        """开始淡出 + 轻微下沉。"""
        if not self.isVisible():
            return
        self._hiding = True
        start_opacity = float(self.windowOpacity())
        current = self.pos()
        end = QPoint(current.x(), current.y() + SLIDE_PX // 2)

        self._fade.stop()
        self._fade.setDuration(FADE_OUT_MS)
        self._fade.setStartValue(start_opacity if start_opacity > 0.0 else 1.0)
        self._fade.setEndValue(0.0)
        self._fade.setEasingCurve(QEasingCurve.Type.InCubic)
        self._fade.start()

        self._slide.stop()
        self._slide.setDuration(FADE_OUT_MS)
        self._slide.setStartValue(current)
        self._slide.setEndValue(end)
        self._slide.setEasingCurve(QEasingCurve.Type.InCubic)
        self._slide.start()

    def _on_fade_finished(self) -> None:
        """淡出结束：隐藏窗口并复位透明度。"""
        if not self._hiding:
            return
        self._hiding = False
        self.hide()
        self.setWindowOpacity(1.0)

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        """外部隐藏时停止动画与计时器。"""
        self._fade.stop()
        self._slide.stop()
        self._hold_timer.stop()
        super().hideEvent(event)
