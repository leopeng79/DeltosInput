"""DeltosInput 即时翻译弹窗（PySide6 实现）。

两种用法（都显示在鼠标附近、不抢焦点、``popup_timeout_ms`` 后自动关闭）：

- **悬停取词**：显示单词原文 + 音标 + 释义；
- **划选翻译**：显示原文摘要 + 译文。

弹窗采用白色浮层卡片 + 柔和投影，宽度 / 高度随内容动态伸缩（单个单词紧凑，
长文本在最大宽度 / 高度内自动扩展，超出后滚动）。标题行右侧提供「固定」按钮
（固定后不再自动关闭，可按住卡片拖动到桌面任意位置）与「关闭」按钮。

弹窗底部提供小喇叭按钮（朗读单词 / 原文）与「女声 / 男声」切换按钮；
朗读与声音切换分别通过 ``speak_requested`` / ``voice_toggle_requested`` 信号
交给主程序处理（本模块不直接依赖语音合成模块）。
"""

from __future__ import annotations

import ctypes
import math
from ctypes import wintypes
from typing import Any, Dict, Optional

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

import i18n
import themes
import ui_float
import win_input

#: 卡片四周留给投影的透明边距（像素）
_SHADOW_MARGIN = 18
#: 卡片最小 / 最大宽度（像素）——按内容动态取值
_POPUP_MIN_WIDTH = 220
_POPUP_MAX_WIDTH = 420
#: 卡片内边距（左右 / 上下）
_PAD_X = 18
_PAD_Y = 13
#: 标题行右侧两个图标按钮占用的宽度（按钮 + 间距）
_HEADER_BUTTONS_WIDTH = 24 * 2 + 10
#: 正文区域最小 / 最大高度（像素），超出最大高度后出现滚动条
_BODY_MIN_HEIGHT = 24
_BODY_MAX_HEIGHT = 240
_ORIGINAL_MAX_CHARS = 60
_ICON_PX = 14

_GWL_EXSTYLE = -20
_WS_EX_NOACTIVATE = 0x08000000


class PopupWindow(QWidget):
    """即时翻译结果弹窗（不抢焦点、自动关闭、可固定拖动）。

    Signals:
        speak_requested(str, str): 点击小喇叭，参数为 ``(要朗读的文本, 语言代码)``。
        voice_toggle_requested(): 点击「女声 / 男声」切换朗读声音。

    Args:
        cfg: 配置字典。
        parent: 父窗口，弹窗为顶层窗口，传 None。
    """

    speak_requested = Signal(str, str)
    voice_toggle_requested = Signal()

    def __init__(self, cfg: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Dict[str, Any] = cfg
        self._theme: str = themes.DEFAULT_THEME
        self._is_error: bool = False
        self._speak_text: str = ""
        self._speak_lang: str = ""
        self._voice_gender: str = "female"
        self._pinned: bool = False
        #: 当前内容类型（"word" 悬停取词 / "select" 划选整段翻译 / "" 未显示或旧接口）
        self._kind: str = ""
        self._base_footer: str = ""
        self._timeout_ms: int = 6000
        self._drag_offset: Optional[QPoint] = None

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

        self._init_window()
        self._build_ui()
        self._load_voice_pref()
        self._refresh_pin_ui()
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
        self.setFixedWidth(_POPUP_MIN_WIDTH + 2 * _SHADOW_MARGIN)
        self.setWindowTitle(i18n.t("popup.title"))

    def _build_ui(self) -> None:
        """搭建「标题行（原文 + 固定 / 关闭）+ 音标 + 译文主体 + 朗读工具条 + 底部信息」。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(_SHADOW_MARGIN, _SHADOW_MARGIN, _SHADOW_MARGIN, _SHADOW_MARGIN)
        root.setSpacing(0)

        self._card = QFrame(self)
        self._card.setObjectName("popupCard")
        root.addWidget(self._card)

        shadow = QGraphicsDropShadowEffect(self._card)
        shadow.setBlurRadius(34)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 64))
        self._card.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(_PAD_X, _PAD_Y, _PAD_X, _PAD_Y)
        layout.setSpacing(6)

        # 标题行：原文 + 固定 / 关闭按钮
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(6)

        self._src_label = QLabel(self._card)
        self._src_label.setObjectName("srcLabel")
        self._src_label.setWordWrap(True)
        self._src_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )

        self._pin_btn = QPushButton(self._card)
        self._pin_btn.setObjectName("pinButton")
        self._pin_btn.setCheckable(True)
        self._pin_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pin_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._pin_btn.setFixedSize(24, 24)
        self._pin_btn.setIconSize(QSize(_ICON_PX, _ICON_PX))
        self._pin_btn.toggled.connect(self._on_pin_toggled)

        self._close_btn = QPushButton(self._card)
        self._close_btn.setObjectName("closeButton")
        self._close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._close_btn.setFixedSize(24, 24)
        self._close_btn.setIconSize(QSize(_ICON_PX, _ICON_PX))
        self._close_btn.clicked.connect(self.hide)

        header.addWidget(self._src_label, 1)
        header.addWidget(self._pin_btn, 0, Qt.AlignmentFlag.AlignTop)
        header.addWidget(self._close_btn, 0, Qt.AlignmentFlag.AlignTop)

        self._phonetic_label = QLabel(self._card)
        self._phonetic_label.setObjectName("phoneticLabel")
        self._phonetic_label.setWordWrap(True)
        self._phonetic_label.hide()

        self._body = QTextBrowser(self._card)
        self._body.setObjectName("bodyText")
        self._body.setReadOnly(True)
        self._body.setFrameShape(QFrame.Shape.NoFrame)
        self._body.setFixedHeight(_BODY_MIN_HEIGHT)
        self._body.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._body.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._body.setOpenExternalLinks(False)

        # 朗读工具条：小喇叭（朗读）+ 女声/男声切换
        self._action_row = QWidget(self._card)
        action_layout = QHBoxLayout(self._action_row)
        action_layout.setContentsMargins(0, 0, 0, 0)
        action_layout.setSpacing(8)
        self._speak_btn = QPushButton(self._action_row)
        self._speak_btn.setObjectName("speakButton")
        self._speak_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._speak_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._speak_btn.setIconSize(QSize(_ICON_PX, _ICON_PX))
        self._speak_btn.clicked.connect(self._on_speak_clicked)
        self._voice_btn = QPushButton(self._action_row)
        self._voice_btn.setObjectName("voiceButton")
        self._voice_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._voice_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._voice_btn.clicked.connect(self.voice_toggle_requested.emit)
        action_layout.addWidget(self._speak_btn)
        action_layout.addWidget(self._voice_btn)
        action_layout.addStretch(1)
        self._action_row.hide()

        self._footer = QLabel(self._card)
        self._footer.setObjectName("footerLabel")
        self._footer.setWordWrap(True)

        layout.addLayout(header)
        layout.addWidget(self._phonetic_label)
        layout.addWidget(self._body)
        layout.addWidget(self._action_row)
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
        """展示弹窗内容并在超时后自动关闭（兼容旧接口，不显示朗读工具条）。

        Args:
            original: 原文（会截断为一行显示）。
            body: 主体文本（译文或错误信息）。
            footer: 底部信息，例如「彩云小译 · 0.9s · 6 秒后自动关闭」。
            timeout_ms: 自动关闭的毫秒数。
            is_error: True 时主体文字用红色显示。
        """
        self.show_instant(original, body, footer, timeout_ms, is_error=is_error)

    def show_instant(
        self,
        original: str,
        body: str,
        footer: str,
        timeout_ms: int,
        is_error: bool = False,
        phonetic: str = "",
        speak_text: str = "",
        speak_lang: str = "",
        kind: str = "",
    ) -> None:
        """展示即时翻译结果（可带音标与朗读按钮），按内容自适应尺寸。

        Args:
            original: 原文（会截断为一行显示）。
            body: 主体文本（译文 / 释义 / 错误信息）。
            footer: 底部信息，例如「腾讯混元 · 0.8s · 6 秒后自动关闭」。
            timeout_ms: 自动关闭的毫秒数。
            is_error: True 时主体文字用红色显示。
            phonetic: 音标 / 拼音（空串不显示音标行）。
            speak_text: 小喇叭要朗读的文本（空串不显示朗读工具条）。
            speak_lang: 朗读文本的语言代码（例如 ``en`` / ``zh-CN``）。
            kind: 内容类型（``"word"`` 悬停取词 / ``"select"`` 划选整段翻译），供主控区分处理。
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

        clean_phonetic = " ".join((phonetic or "").split())
        if clean_phonetic:
            self._phonetic_label.setText(clean_phonetic)
            self._phonetic_label.show()
        else:
            self._phonetic_label.setText("")
            self._phonetic_label.hide()

        self._body.setPlainText(body or "")
        self._is_error = bool(is_error)
        self._kind = str(kind or "")
        self._style_body()
        self._base_footer = footer or ""
        self._timeout_ms = max(800, int(timeout_ms))
        self._apply_footer()

        self._speak_text = str(speak_text or "")
        self._speak_lang = str(speak_lang or "")
        if self._speak_text:
            self._speak_btn.setText(i18n.t("popup.speak"))
            self._speak_btn.setToolTip(i18n.t("popup.speak_tip", voice=self._voice_label()))
            self._action_row.show()
        else:
            self._action_row.hide()

        self._fit_to_content()
        if not self._pinned:
            self._place_near_cursor()
        self.show()
        self.raise_()
        self._apply_noactivate()
        if self._pinned:
            self._timer.stop()
        else:
            self._timer.start(self._timeout_ms)

    def speak_text(self) -> str:
        """当前小喇叭要朗读的文本。"""
        return self._speak_text

    def set_voice(self, gender: str) -> None:
        """设置朗读声音（``female`` / ``male``）并刷新按钮文字与提示。

        Args:
            gender: 朗读声音性别。
        """
        self._voice_gender = "male" if str(gender or "").strip().lower() == "male" else "female"
        self._refresh_voice_button()

    def voice(self) -> str:
        """当前朗读声音（``female`` / ``male``）。"""
        return self._voice_gender

    def is_pinned(self) -> bool:
        """弹窗当前是否处于固定状态。"""
        return self._pinned

    def kind(self) -> str:
        """当前显示内容类型（``"word"`` 悬停取词 / ``"select"`` 划选整段翻译 / ``""`` 无内容）。"""
        return self._kind

    def set_pinned(self, pinned: bool) -> None:
        """切换固定状态（与点击固定按钮等价）。

        Args:
            pinned: True 固定（停止自动关闭、可拖动）；False 取消固定并恢复倒计时。
        """
        value = bool(pinned)
        if self._pin_btn.isChecked() != value:
            self._pin_btn.setChecked(value)
        else:
            self._on_pin_toggled(value)

    def apply_theme(self, name: Optional[str] = None) -> None:
        """应用界面风格（样式表 + 正文颜色 + 图标），与浮窗保持一致。

        Args:
            name: 风格名，见 :data:`themes.THEME_ORDER`；None 时读取当前配置。
        """
        if name is None:
            ui_cfg = self._cfg.get("ui")
            name = ui_cfg.get("theme", themes.DEFAULT_THEME) if isinstance(ui_cfg, dict) else themes.DEFAULT_THEME
        self._theme = themes.normalize(name)
        self.setStyleSheet(themes.popup_qss(self._theme))
        self._style_body()
        self._style_icons()

    def _style_body(self) -> None:
        """按当前主题与是否错误态刷新正文文字样式。"""
        p = themes.palette(self._theme)
        color = p["error"] if self._is_error else p["field_text"]
        size = 14 if self._is_error else 17
        self._body.setStyleSheet(
            "QTextBrowser#bodyText { background: transparent; border: none;"
            " color: %s; font-size: %dpx; }" % (color, size)
        )

    def _style_icons(self) -> None:
        """按当前主题刷新小喇叭 / 固定 / 关闭图标颜色。"""
        colors = themes.icon_colors(self._theme)
        self._speak_btn.setIcon(ui_float._icon_for("speaker", colors))
        self._pin_btn.setIcon(ui_float._icon_for("pin", colors))
        self._close_btn.setIcon(ui_float._icon_for("close", colors))

    def _refresh_voice_button(self) -> None:
        """刷新「女声 / 男声」按钮文字与提示。"""
        key = "popup.voice_male" if self._voice_gender == "male" else "popup.voice_female"
        self._voice_btn.setText(i18n.t(key))
        self._voice_btn.setToolTip(i18n.t("popup.voice_tip"))
        if self._speak_text:
            self._speak_btn.setToolTip(i18n.t("popup.speak_tip", voice=self._voice_label()))

    def _refresh_pin_ui(self) -> None:
        """刷新固定按钮提示、底部文案与拖动光标。"""
        self._pin_btn.setToolTip(i18n.t("popup.unpin_tip" if self._pinned else "popup.pin_tip"))
        self._close_btn.setToolTip(i18n.t("popup.close_tip"))
        self._card.setCursor(
            Qt.CursorShape.OpenHandCursor if self._pinned else Qt.CursorShape.ArrowCursor
        )

    def _voice_label(self) -> str:
        """当前声音的显示名（女声 / 男声）。"""
        key = "popup.voice_male" if self._voice_gender == "male" else "popup.voice_female"
        return i18n.t(key)

    def _load_voice_pref(self) -> None:
        """从配置读取朗读声音偏好（speech.tts.voice）。"""
        speech_cfg = self._cfg.get("speech")
        tts_cfg = speech_cfg.get("tts") if isinstance(speech_cfg, dict) else None
        voice = tts_cfg.get("voice") if isinstance(tts_cfg, dict) else "female"
        self.set_voice(str(voice or "female"))

    def retranslate_ui(self) -> None:
        """按当前界面语言刷新窗口标题、按钮文案（切换语言后由主程序调用）。"""
        self.setWindowTitle(i18n.t("popup.title"))
        self._speak_btn.setText(i18n.t("popup.speak"))
        self._refresh_voice_button()
        self._refresh_pin_ui()
        self._apply_footer()

    # -- 固定 / 拖动 -------------------------------------------------------
    def _on_pin_toggled(self, checked: bool) -> None:
        """固定按钮切换：固定时停止倒计时，取消固定时恢复倒计时。"""
        self._pinned = bool(checked)
        self._refresh_pin_ui()
        self._apply_footer()
        if self._pinned:
            self._timer.stop()
        elif self.isVisible():
            self._timer.start(self._timeout_ms)

    def _apply_footer(self) -> None:
        """底部文案：固定状态显示固定提示，否则显示主程序传入的信息。"""
        if self._pinned:
            self._footer.setText(i18n.t("popup.pinned_footer"))
        else:
            self._footer.setText(self._base_footer)

    def mousePressEvent(self, event) -> None:
        """固定状态下按住卡片可拖动窗口。"""
        if self._pinned and event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._card.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """固定状态下跟随鼠标移动窗口（保持不超出屏幕）。"""
        if self._pinned and self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            self.move(target)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """结束拖动并恢复光标。"""
        if self._drag_offset is not None:
            self._drag_offset = None
            if self._pinned:
                self._card.setCursor(Qt.CursorShape.OpenHandCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # -- 内部逻辑 ---------------------------------------------------------
    def _on_speak_clicked(self) -> None:
        """点击小喇叭：请求朗读当前文本。"""
        if self._speak_text:
            self.speak_requested.emit(self._speak_text, self._speak_lang)

    def _text_width(self, text: str, px: int, bold: bool = False) -> float:
        """按指定字号估算文本中最宽一行的宽度（像素）。"""
        cleaned = str(text or "")
        if not cleaned:
            return 0.0
        font = QFont(self.font())
        font.setPixelSize(px)
        font.setBold(bold)
        metrics = QFontMetricsF(font)
        lines = cleaned.splitlines() or [cleaned]
        return max((metrics.horizontalAdvance(line) for line in lines), default=0.0)

    def _fit_to_content(self) -> None:
        """按内容动态计算卡片宽度与高度（单词紧凑、长文本扩展并封顶滚动）。"""
        src_text = self._src_label.text() if self._src_label.isVisible() else ""
        phonetic_text = self._phonetic_label.text() if self._phonetic_label.isVisible() else ""
        body_text = self._body.toPlainText()
        footer_text = self._footer.text()

        ideal = self._text_width(body_text, 17)
        ideal = max(
            ideal,
            self._text_width(src_text, 12) + _HEADER_BUTTONS_WIDTH,
            self._text_width(phonetic_text, 13),
            self._text_width(footer_text, 11),
        )
        # 单行很短的词保持最小宽度；长文本封顶到最大宽度，正文自动换行
        card_w = int(max(_POPUP_MIN_WIDTH, min(_POPUP_MAX_WIDTH, math.ceil(ideal) + _PAD_X * 2 + 16)))
        inner_w = card_w - _PAD_X * 2
        self._card.setFixedWidth(card_w)
        self._src_label.setMaximumWidth(max(40, inner_w - _HEADER_BUTTONS_WIDTH))
        self._body.setFixedWidth(inner_w)

        doc = self._body.document()
        doc.setTextWidth(inner_w)
        doc_h = float(doc.size().height())
        body_h = int(max(_BODY_MIN_HEIGHT, min(_BODY_MAX_HEIGHT, math.ceil(doc_h) + 2)))
        self._body.setFixedHeight(body_h)

        layout = self._card.layout()
        if layout is not None:
            layout.activate()
        card_h = max(1, self._card.sizeHint().height())
        self.setFixedSize(card_w + _SHADOW_MARGIN * 2, card_h + _SHADOW_MARGIN * 2)

    def _place_near_cursor(self) -> None:
        """把弹窗移动到鼠标附近并 clamp 到屏幕可用区域。"""
        cursor_x, cursor_y = win_input.get_cursor_pos()
        screen = QGuiApplication.screenAt(QPoint(cursor_x, cursor_y))
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geometry: QRect = (
            screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        )
        width = self.width() or (_POPUP_MIN_WIDTH + 2 * _SHADOW_MARGIN)
        height = self.height() or 160
        x = cursor_x + 12
        y = cursor_y + 16
        if x + width > geometry.right():
            x = cursor_x - width - 4
        if y + height > geometry.bottom():
            y = cursor_y - height - 4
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
        """隐藏时停止自动关闭计时器、复位固定状态并清空文本，释放原文/译文引用。

        Args:
            event: 隐藏事件。
        """
        self._timer.stop()
        self._pinned = False
        self._kind = ""
        self._drag_offset = None
        self._pin_btn.blockSignals(True)
        self._pin_btn.setChecked(False)
        self._pin_btn.blockSignals(False)
        self._refresh_pin_ui()
        self._src_label.setText("")
        self._phonetic_label.setText("")
        self._body.setPlainText("")
        self._footer.setText("")
        self._base_footer = ""
        self._speak_text = ""
        self._speak_lang = ""
        super().hideEvent(event)
