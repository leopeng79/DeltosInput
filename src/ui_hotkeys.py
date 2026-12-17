"""快捷键设置对话框（PySide6 实现）。

托盘 / 浮窗右键菜单「快捷键设置…」打开：点击按键框后直接按下新的组合键即可录制，
支持单键 F1–F24 与「修饰键 + 按键」组合；保存后由主程序立即重新注册全局热键。
"""

from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import hotkey
import i18n
import themes

#: 默认热键（恢复默认用）
DEFAULT_FLOAT_HOTKEY = "F9"
DEFAULT_SELECT_HOTKEY = "F8"
DEFAULT_VOICE_HOTKEY = "F10"

#: 单独按下时忽略（等待后续按键）的修饰键 / 锁定键
_IGNORED_KEYS = {
    Qt.Key.Key_Control,
    Qt.Key.Key_Shift,
    Qt.Key.Key_Alt,
    Qt.Key.Key_Meta,
    Qt.Key.Key_AltGr,
    Qt.Key.Key_CapsLock,
    Qt.Key.Key_NumLock,
    Qt.Key.Key_ScrollLock,
}

#: 命名按键（与 hotkey._NAMED_VK 对应）
_NAMED_QT_KEYS: Dict[Qt.Key, str] = {
    Qt.Key.Key_Space: "Space",
    Qt.Key.Key_Tab: "Tab",
    Qt.Key.Key_Enter: "Enter",
    Qt.Key.Key_Return: "Enter",
    Qt.Key.Key_Backspace: "Backspace",
    Qt.Key.Key_Insert: "Insert",
    Qt.Key.Key_Delete: "Delete",
    Qt.Key.Key_Home: "Home",
    Qt.Key.Key_End: "End",
    Qt.Key.Key_PageUp: "PageUp",
    Qt.Key.Key_PageDown: "PageDown",
    Qt.Key.Key_Left: "Left",
    Qt.Key.Key_Up: "Up",
    Qt.Key.Key_Right: "Right",
    Qt.Key.Key_Down: "Down",
}

#: 只允许作为单键使用的功能键
_SINGLE_FUNCTION_KEY_RE = re.compile(r"^F([1-9]|1[0-9]|2[0-4])$")


def _key_token(key: int) -> Optional[str]:
    """把 Qt 键码转换为 hotkey.parse_hotkey 认识的按键名。

    Args:
        key: ``QKeyEvent.key()`` 返回值。

    Returns:
        按键名（如 ``F9`` / ``A`` / ``Space``）；无法识别时返回 None。
    """
    named = _NAMED_QT_KEYS.get(Qt.Key(key))
    if named is not None:
        return named
    if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
        return chr(ord("A") + key - Qt.Key.Key_A)
    if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
        return chr(ord("0") + key - Qt.Key.Key_0)
    if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
        return "F%d" % (key - Qt.Key.Key_F1 + 1)
    return None


def spec_from_key_event(event: QKeyEvent) -> Optional[str]:
    """把一次按键事件转成热键描述字符串（如 ``Ctrl+Alt+F9``）。

    Args:
        event: 键盘按下事件。

    Returns:
        热键描述；按下的是纯修饰键 / 锁定键或无法识别的键时返回 None。
    """
    key = int(event.key())
    if key in _IGNORED_KEYS:
        return None
    token = _key_token(key)
    if token is None:
        return None
    modifiers = event.modifiers()
    parts = []
    if modifiers & Qt.KeyboardModifier.ControlModifier:
        parts.append("Ctrl")
    if modifiers & Qt.KeyboardModifier.AltModifier:
        parts.append("Alt")
    if modifiers & Qt.KeyboardModifier.ShiftModifier:
        parts.append("Shift")
    if modifiers & Qt.KeyboardModifier.MetaModifier:
        parts.append("Win")
    parts.append(token)
    return "+".join(parts)


def is_allowed_single_key(spec: str) -> bool:
    """没有修饰键时，只允许 F1–F24（避免把普通字母 / 数字键注册成全局热键）。

    Args:
        spec: 热键描述，例如 ``F9`` / ``Ctrl+Alt+T``。

    Returns:
        是否允许注册。
    """
    if "+" in spec:
        return True
    return bool(_SINGLE_FUNCTION_KEY_RE.match(spec.strip()))


class HotkeyEdit(QPushButton):
    """可录制的热键按键框：点击进入录制态，按下组合键后发出 ``captured`` 信号。

    Signals:
        captured(str): 录制到合法的热键描述（尚未做业务校验，由对话框负责）。
        cancel_requested(): 录制中按 Esc。
    """

    captured = Signal(str)
    cancel_requested = Signal()

    def __init__(self, spec: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._spec: str = spec
        self._recording: bool = False
        self.setObjectName("hotkeyEdit")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAutoDefault(False)
        self.setDefault(False)
        self.clicked.connect(self._on_clicked)
        self._refresh_text()

    # -- 对外接口 ---------------------------------------------------------
    def spec(self) -> str:
        """当前记录的热键描述。"""
        return self._spec

    def is_recording(self) -> bool:
        """是否处于录制态。"""
        return self._recording

    def set_spec(self, spec: str) -> None:
        """设置热键并退出录制态。"""
        self._spec = spec
        self._stop_recording()
        self._refresh_text()

    def start_recording(self) -> None:
        """进入录制态：显示提示文案并抢占键盘焦点。"""
        if self._recording:
            return
        self._recording = True
        self._set_recording_style(True)
        self.setText(i18n.t("hotkey.recording"))
        self.setFocus(Qt.FocusReason.OtherFocusReason)

    def stop_recording(self) -> None:
        """取消录制并恢复显示当前热键。"""
        if not self._recording:
            return
        self._stop_recording()
        self._refresh_text()

    # -- 内部逻辑 ---------------------------------------------------------
    def _stop_recording(self) -> None:
        self._recording = False
        self._set_recording_style(False)

    def _set_recording_style(self, recording: bool) -> None:
        self.setProperty("recording", recording)
        style = self.style()
        style.unpolish(self)
        style.polish(self)

    def _refresh_text(self) -> None:
        self.setText(self._spec)

    def _on_clicked(self) -> None:
        if self._recording:
            self.stop_recording()
        else:
            self.start_recording()

    def event(self, ev: QEvent) -> bool:
        """录制态下拦截全部按键（含 Tab），避免焦点被移走或触发默认按钮。"""
        if self._recording:
            etype = ev.type()
            if etype == QEvent.Type.KeyPress:
                self._handle_key(ev)  # type: ignore[arg-type]
                return True
            if etype in (QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride):
                return True
        return super().event(ev)

    def _handle_key(self, event: QKeyEvent) -> None:
        key = int(event.key())
        if key == Qt.Key.Key_Escape and not event.modifiers():
            self.stop_recording()
            self.cancel_requested.emit()
            return
        spec = spec_from_key_event(event)
        if spec is not None:
            self.captured.emit(spec)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt 命名
        """非录制态下避免空格 / 回车误触发；交给父类处理默认点击行为。"""
        super().keyPressEvent(event)


class HotkeyDialog(QDialog):
    """快捷键设置对话框。

    Args:
        parent: 父窗口。
        float_key: 当前浮窗热键。
        select_key: 当前划词热键。
        theme: 界面风格名（决定对话框配色）。
        voice_key: 当前语音输入热键。
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        float_key: str = DEFAULT_FLOAT_HOTKEY,
        select_key: str = DEFAULT_SELECT_HOTKEY,
        theme: str = themes.DEFAULT_THEME,
        voice_key: str = DEFAULT_VOICE_HOTKEY,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle(i18n.t("hotkey.title"))
        self.setModal(True)
        self.setMinimumWidth(460)
        self._theme = themes.normalize(theme)

        self._float_edit = HotkeyEdit(float_key, self)
        self._select_edit = HotkeyEdit(select_key, self)
        self._voice_edit = HotkeyEdit(voice_key, self)
        self._edits = [self._float_edit, self._select_edit, self._voice_edit]
        self._build_ui()
        self.setStyleSheet(themes.dialog_qss(self._theme))

        for edit in self._edits:
            edit.captured.connect(lambda spec, e=edit: self._on_captured(e, spec))
            edit.cancel_requested.connect(self._clear_error)

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建标题 + 说明 + 两行热键 + 规则 + 错误提示 + 按钮区。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(12)

        title = QLabel(i18n.t("hotkey.title"), self)
        title.setObjectName("dialogTitle")
        root.addWidget(title)

        desc = QLabel(i18n.t("hotkey.desc"), self)
        desc.setObjectName("dialogDesc")
        desc.setWordWrap(True)
        root.addWidget(desc)

        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(0, 1)

        float_label = QLabel(i18n.t("hotkey.float"), self)
        float_label.setObjectName("fieldLabel")
        select_label = QLabel(i18n.t("hotkey.select"), self)
        select_label.setObjectName("fieldLabel")
        voice_label = QLabel(i18n.t("hotkey.voice"), self)
        voice_label.setObjectName("fieldLabel")
        grid.addWidget(float_label, 0, 0)
        grid.addWidget(self._float_edit, 0, 1, alignment=Qt.AlignmentFlag.AlignRight)
        grid.addWidget(select_label, 1, 0)
        grid.addWidget(self._select_edit, 1, 1, alignment=Qt.AlignmentFlag.AlignRight)
        grid.addWidget(voice_label, 2, 0)
        grid.addWidget(self._voice_edit, 2, 1, alignment=Qt.AlignmentFlag.AlignRight)
        root.addLayout(grid)

        rules = QLabel(i18n.t("hotkey.rules"), self)
        rules.setObjectName("dialogDesc")
        rules.setWordWrap(True)
        root.addWidget(rules)

        self._error_label = QLabel("", self)
        self._error_label.setObjectName("errorLabel")
        self._error_label.setWordWrap(True)
        self._error_label.hide()
        root.addWidget(self._error_label)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._reset_btn = QPushButton(i18n.t("hotkey.reset"), self)
        self._reset_btn.setObjectName("dialogButton")
        self._reset_btn.setAutoDefault(False)
        self._reset_btn.clicked.connect(self.reset_defaults)
        self._cancel_btn = QPushButton(i18n.t("hotkey.cancel"), self)
        self._cancel_btn.setObjectName("dialogButton")
        self._cancel_btn.setAutoDefault(False)
        self._cancel_btn.clicked.connect(self.reject)
        self._save_btn = QPushButton(i18n.t("hotkey.save"), self)
        self._save_btn.setObjectName("primaryButton")
        self._save_btn.setDefault(True)
        self._save_btn.clicked.connect(self._on_save)
        buttons.addWidget(self._reset_btn)
        buttons.addStretch(1)
        buttons.addWidget(self._cancel_btn)
        buttons.addWidget(self._save_btn)
        root.addLayout(buttons)

    # -- 对外接口 ---------------------------------------------------------
    def values(self) -> Tuple[str, str, str]:
        """返回当前对话框里的 ``(浮窗热键, 划词热键, 语音热键)``。"""
        return self._float_edit.spec(), self._select_edit.spec(), self._voice_edit.spec()

    def reset_defaults(self) -> None:
        """把三个热键恢复为默认值（F9 / F8 / F10）。"""
        self._float_edit.set_spec(DEFAULT_FLOAT_HOTKEY)
        self._select_edit.set_spec(DEFAULT_SELECT_HOTKEY)
        self._voice_edit.set_spec(DEFAULT_VOICE_HOTKEY)
        self._clear_error()

    def show_error(self, message: str) -> None:
        """在对话框内显示一条错误提示。

        Args:
            message: 错误文案。
        """
        self._error_label.setText(message)
        self._error_label.show()
        self.adjustSize()

    def _clear_error(self) -> None:
        self._error_label.setText("")
        self._error_label.hide()

    # -- 内部逻辑 ---------------------------------------------------------
    def _validate(self, edit: HotkeyEdit, spec: str) -> bool:
        """校验单个热键并显示对应错误；合法返回 True。"""
        try:
            hotkey.parse_hotkey(spec)
        except ValueError:
            self.show_error(i18n.t("hotkey.err_invalid", key=spec))
            return False
        if not is_allowed_single_key(spec):
            self.show_error(i18n.t("hotkey.err_modifier"))
            return False
        for other in self._edits:
            if other is edit:
                continue
            if other.spec().strip().lower() == spec.strip().lower():
                self.show_error(i18n.t("hotkey.err_same"))
                return False
        return True

    def _on_captured(self, edit: HotkeyEdit, spec: str) -> None:
        """录制到新按键：校验通过才写入并退出录制态。"""
        if not self._validate(edit, spec):
            return
        self._clear_error()
        edit.set_spec(spec)

    def _on_save(self) -> None:
        """保存前再次校验三项热键（互不重复且合法）。"""
        float_spec, select_spec, voice_spec = self.values()
        if not self._validate(self._float_edit, float_spec):
            return
        if not self._validate(self._select_edit, select_spec):
            return
        if not self._validate(self._voice_edit, voice_spec):
            return
        self._clear_error()
        self.accept()
