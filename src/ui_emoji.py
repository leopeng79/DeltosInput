"""Emoji 表情选择面板（PySide6 实现）。

浮窗标题栏笑脸按钮弹出：顶部分类标签（笑脸 / 手势 / 爱心 / 符号），下方 8 列网格。
点击任意表情发出 ``emoji_chosen`` 信号，由浮窗插入到输入框光标处并触发翻译。
"""

from __future__ import annotations

from typing import List, Optional, Tuple

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import i18n
import themes

#: 每行表情个数
COLUMNS = 8

#: 表情分类：(i18n 名称 key, 标签图标, 表情列表)
EMOJI_CATEGORIES: List[Tuple[str, str, Tuple[str, ...]]] = [
    (
        "emoji.cat.smileys",
        "😀",
        (
            "😀", "😃", "😄", "😁", "😆", "😅", "😂", "🤣",
            "😊", "😇", "🙂", "😉", "😍", "🥰", "😘", "😋",
            "😎", "🤩", "🥳", "🤔", "🤗", "😴", "😢", "😡",
        ),
    ),
    (
        "emoji.cat.gestures",
        "👍",
        (
            "👍", "👎", "👌", "✌️", "🤞", "🤟", "🤝", "👏",
            "🙌", "🙏", "💪", "👋", "🤙", "☝️", "👉", "👈",
            "👆", "👇", "✋", "🖐️", "🫶", "🤲", "🙇", "💁",
        ),
    ),
    (
        "emoji.cat.hearts",
        "❤️",
        (
            "❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍",
            "🤎", "💔", "💕", "💞", "💓", "💗", "💖", "💘",
            "💝", "💟", "💌", "💋", "🥂", "🎁", "🎂", "🎉",
        ),
    ),
    (
        "emoji.cat.symbols",
        "✨",
        (
            "✨", "⭐", "🌟", "🔥", "💯", "✅", "❌", "⚡",
            "🌈", "☀️", "🌙", "⏰", "📌", "📎", "💡", "🔔",
            "🎵", "💬", "☕", "🍕", "🍔", "🚀", "🏆", "🎯",
        ),
    ),
]


class EmojiPanel(QFrame):
    """Emoji 选择弹出面板（无边框 Qt.Popup，失焦自动关闭）。

    Signals:
        emoji_chosen(str): 用户点击了某个表情（单个 emoji 字符串）。
    """

    emoji_chosen = Signal(str)

    def __init__(self, theme: str = themes.DEFAULT_THEME, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setObjectName("emojiPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._theme = themes.normalize(theme)
        self._category = 0
        self._buttons: List[QPushButton] = []
        self._tab_buttons: List[QPushButton] = []
        self._emoji_font = QFont("Segoe UI Emoji", 13)
        self._build_ui()
        self.setStyleSheet(themes.emoji_qss(self._theme))
        self._select_category(0)

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建面板外框：标题 + 分类标签 + 表情网格。"""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(self)
        card.setObjectName("emojiCard")
        outer.addWidget(card)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(4)
        self._title = QLabel(i18n.t("emoji.title"), card)
        self._title.setObjectName("emojiTitle")
        header.addWidget(self._title)
        header.addStretch(1)
        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)
        for index, (name_key, icon, _items) in enumerate(EMOJI_CATEGORIES):
            tab = QPushButton(icon, card)
            tab.setObjectName("emojiTab")
            tab.setCheckable(True)
            tab.setFixedSize(30, 26)
            tab.setFont(self._emoji_font)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            tab.setToolTip(i18n.t(name_key))
            tab.clicked.connect(lambda _checked=False, i=index: self._select_category(i))
            self._tab_group.addButton(tab, index)
            self._tab_buttons.append(tab)
            header.addWidget(tab)
        layout.addLayout(header)

        self._grid = QGridLayout()
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(2)
        layout.addLayout(self._grid)

    def _select_category(self, index: int) -> None:
        """切换分类并重建表情网格。

        Args:
            index: 分类下标（0 起）。
        """
        if index < 0 or index >= len(EMOJI_CATEGORIES):
            return
        self._category = index
        if 0 <= index < len(self._tab_buttons):
            self._tab_buttons[index].setChecked(True)
        for button in self._buttons:
            self._grid.removeWidget(button)
            button.deleteLater()
        self._buttons = []
        items = EMOJI_CATEGORIES[index][2]
        for pos, emoji in enumerate(items):
            button = QPushButton(emoji, self)
            button.setObjectName("emojiBtn")
            button.setFixedSize(34, 32)
            button.setFont(self._emoji_font)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setFlat(True)
            button.clicked.connect(lambda _checked=False, e=emoji: self._choose(e))
            self._grid.addWidget(button, pos // COLUMNS, pos % COLUMNS)
            self._buttons.append(button)

    def _choose(self, emoji: str) -> None:
        """点击表情：先发信号再关闭面板（保证接收方在面板关闭前拿到表情）。"""
        self.emoji_chosen.emit(emoji)
        self.hide()

    # -- 对外接口 ---------------------------------------------------------
    def apply_theme(self, name: str) -> None:
        """切换主题样式。

        Args:
            name: 风格名。
        """
        self._theme = themes.normalize(name)
        self.setStyleSheet(themes.emoji_qss(self._theme))

    def retranslate(self) -> None:
        """按当前界面语言刷新标题与分类悬停提示。"""
        self._title.setText(i18n.t("emoji.title"))
        for tab, (name_key, _icon, _items) in zip(self._tab_buttons, EMOJI_CATEGORIES):
            tab.setToolTip(i18n.t(name_key))

    def category_index(self) -> int:
        """当前选中的分类下标。"""
        return self._category

    def emoji_buttons(self) -> List[QPushButton]:
        """当前分类下的全部表情按钮（测试用）。"""
        return list(self._buttons)

    def show_under(self, anchor: QWidget) -> None:
        """在锚点控件（标题栏笑脸按钮）下方弹出，并保证不超出屏幕。

        Args:
            anchor: 锚点控件。
        """
        self.adjustSize()
        corner = anchor.mapToGlobal(QPoint(0, anchor.height() + 4))
        x, y = corner.x(), corner.y()
        screen = QGuiApplication.screenAt(corner) or QGuiApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            width = max(self.sizeHint().width(), self.width())
            height = max(self.sizeHint().height(), self.height())
            if x + width > area.right():
                x = area.right() - width
            if y + height > area.bottom():
                y = max(area.top(), anchor.mapToGlobal(QPoint(0, 0)).y() - height - 4)
            x = max(area.left(), x)
            y = max(area.top(), y)
        self.move(int(x), int(y))
        self.show()
        self.raise_()
