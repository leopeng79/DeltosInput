"""翻译历史记录对话框（PySide6 实现）。

主菜单 / 浮窗标题栏的「历史记录」入口打开：按时间倒序列出以前翻译过的文本
（时间 · 语言方向 · 引擎 / 原文 / 译文），支持关键字搜索、单击任意记录直接填入
输入窗口并翻译、复制译文、删除单条与清空全部。
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import engines
import history
import i18n
import themes


def format_entry(entry: Dict[str, Any]) -> str:
    """把一条历史记录格式化为列表项的三行文本。

    Args:
        entry: 历史记录字典（见 :mod:`history`）。

    Returns:
        形如 ``时间 · 方向 · 引擎 / 原文 / → 译文`` 的三行文本。
    """
    ts = int(entry.get("ts", 0) or 0)
    when = time.strftime("%m-%d %H:%M", time.localtime(ts)) if ts else ""
    src = str(entry.get("src", "") or "")
    tgt = str(entry.get("tgt", "") or "")
    pair = engines.pair_label(src, tgt) if src and tgt else ""
    engine_key = str(entry.get("engine", "") or "")
    engine_name = engines.engine_label(engine_key) if engine_key else ""
    meta_parts = [part for part in (when, pair, engine_name) if part]
    meta = "  ·  ".join(meta_parts)
    source = str(entry.get("text", "") or "").strip()
    translated = str(entry.get("translated", "") or "").strip()
    return "%s\n%s\n→ %s" % (meta, source, translated)


class HistoryDialog(QDialog):
    """翻译历史记录对话框。

    Args:
        parent: 父窗口。
        theme: 界面风格名（决定对话框配色）。
        entries: 初始记录列表；None 时从 ``path``（默认 history.json）读取。
        path: 历史文件路径；None 使用 :func:`history.default_history_path`。

    Signals:
        entry_activated: 单击某条记录时发出（参数为该条历史记录字典），主程序据此
            立即把历史文本填入输入窗口并翻译（对话框保持打开，可继续浏览或复制/删除）。
    """

    entry_activated = Signal(object)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        theme: str = themes.DEFAULT_THEME,
        entries: Optional[List[Dict[str, Any]]] = None,
        path: Optional[str] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle(i18n.t("history.title"))
        self.setModal(True)
        self.setMinimumSize(640, 480)
        self._theme = themes.normalize(theme)
        self._path = path
        self._entries: List[Dict[str, Any]] = (
            list(entries) if entries is not None else history.load(path)
        )
        self._chosen: Optional[Dict[str, Any]] = None
        self._build_ui()
        self.setStyleSheet(themes.dialog_qss(self._theme))
        self._reload(0)

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建标题 + 说明 + 搜索框 + 列表 + 计数 + 按钮区。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(10)

        self._title = QLabel(i18n.t("history.title"), self)
        self._title.setObjectName("dialogTitle")
        root.addWidget(self._title)

        self._desc = QLabel(i18n.t("history.desc"), self)
        self._desc.setObjectName("dialogDesc")
        self._desc.setWordWrap(True)
        root.addWidget(self._desc)

        self._search = QLineEdit(self)
        self._search.setObjectName("historySearch")
        self._search.setPlaceholderText(i18n.t("history.search_placeholder"))
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._on_search_changed)
        root.addWidget(self._search)

        self._list = QListWidget(self)
        self._list.setObjectName("historyList")
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.setWordWrap(True)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.currentRowChanged.connect(self._update_buttons)
        self._list.itemClicked.connect(self._on_item_clicked)
        self._list.itemDoubleClicked.connect(lambda _item: self.use_selected())
        root.addWidget(self._list, 1)

        self._empty = QLabel(i18n.t("history.empty"), self)
        self._empty.setObjectName("historyEmpty")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self._empty)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self._count = QLabel("", self)
        self._count.setObjectName("historyCount")
        bottom.addWidget(self._count)
        bottom.addStretch(1)

        self._clear_btn = QPushButton(i18n.t("history.clear_all"), self)
        self._clear_btn.setObjectName("dialogButton")
        self._clear_btn.setAutoDefault(False)
        self._clear_btn.clicked.connect(self.clear_all)
        self._copy_btn = QPushButton(i18n.t("history.copy_translation"), self)
        self._copy_btn.setObjectName("dialogButton")
        self._copy_btn.setAutoDefault(False)
        self._copy_btn.clicked.connect(self.copy_selected)
        self._delete_btn = QPushButton(i18n.t("history.delete"), self)
        self._delete_btn.setObjectName("dialogButton")
        self._delete_btn.setAutoDefault(False)
        self._delete_btn.clicked.connect(self.delete_selected)
        self._close_btn = QPushButton(i18n.t("history.close"), self)
        self._close_btn.setObjectName("dialogButton")
        self._close_btn.setAutoDefault(False)
        self._close_btn.clicked.connect(self.reject)
        self._use_btn = QPushButton(i18n.t("history.use_source"), self)
        self._use_btn.setObjectName("primaryButton")
        self._use_btn.setDefault(True)
        self._use_btn.clicked.connect(self.use_selected)
        for button in (self._clear_btn, self._copy_btn, self._delete_btn, self._close_btn, self._use_btn):
            bottom.addWidget(button)
        root.addLayout(bottom)

    # -- 对外接口 ---------------------------------------------------------
    def entries(self) -> List[Dict[str, Any]]:
        """当前对话框持有的全部记录（最新在前）。"""
        return list(self._entries)

    def visible_entries(self) -> List[Dict[str, Any]]:
        """按当前搜索关键字过滤后的记录列表。"""
        query = self._search.text().strip().casefold()
        if not query:
            return list(self._entries)
        matched: List[Dict[str, Any]] = []
        for entry in self._entries:
            haystack = "%s\n%s" % (entry.get("text", ""), entry.get("translated", ""))
            if query in haystack.casefold():
                matched.append(entry)
        return matched

    def entry_count(self) -> int:
        """当前列表里显示的记录条数。"""
        return self._list.count()

    def select_row(self, row: int) -> None:
        """选中第 row 行（从 0 起）。"""
        if 0 <= row < self._list.count():
            self._list.setCurrentRow(row)

    def selected_entry(self) -> Optional[Dict[str, Any]]:
        """当前选中的记录；未选中返回 None。"""
        item = self._list.currentItem()
        if item is None:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, dict) else None

    def chosen_entry(self) -> Optional[Dict[str, Any]]:
        """用户点「填入原文」或双击选中的记录；未选择返回 None。"""
        return self._chosen

    def set_query(self, text: str) -> None:
        """设置搜索关键字（等价于在搜索框输入）。"""
        self._search.setText(text)

    # -- 动作（按钮与测试共用） --------------------------------------------
    def _on_item_clicked(self, item: Optional[QListWidgetItem]) -> None:
        """单击列表记录：发出 ``entry_activated``，让主程序立即把该条文本填入输入窗口。

        Args:
            item: 被点击的列表项；为空时忽略。
        """
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, dict):
            self.entry_activated.emit(data)

    def activate_row(self, row: int) -> bool:
        """按行号触发「单击填入」（等价于用户点击第 row 行），供自检与测试使用。

        Args:
            row: 列表行号（从 0 起）。

        Returns:
            该行存在并已发出信号返回 True。
        """
        if not (0 <= row < self._list.count()):
            return False
        self._list.setCurrentRow(row)
        self._on_item_clicked(self._list.item(row))
        return True

    def use_selected(self) -> None:
        """「填入原文」/ 双击：记录选中项并关闭对话框（Accepted）。"""
        entry = self.selected_entry()
        if entry is None:
            return
        self._chosen = entry
        self.accept()

    def copy_selected(self) -> bool:
        """复制选中记录的译文到剪贴板，并短暂提示「已复制译文」。"""
        entry = self.selected_entry()
        if entry is None:
            return False
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(str(entry.get("translated", "") or ""))
        self._copy_btn.setText(i18n.t("history.copied"))
        QTimer.singleShot(1500, self._restore_copy_text)
        return True

    def delete_selected(self) -> bool:
        """删除选中记录（同时写回 history.json）。"""
        entry = self.selected_entry()
        if entry is None:
            return False
        row = self._list.currentRow()
        history.remove(str(entry.get("id", "") or ""), self._path)
        self._entries = history.load(self._path)
        self._reload(max(0, min(row, len(self.visible_entries()) - 1)))
        return True

    def clear_all(self) -> None:
        """清空全部历史记录。"""
        history.clear(self._path)
        self._entries = []
        self._reload(0)

    # -- 内部逻辑 ---------------------------------------------------------
    def _restore_copy_text(self) -> None:
        """把复制按钮文字恢复为默认文案。"""
        self._copy_btn.setText(i18n.t("history.copy_translation"))

    def _on_search_changed(self, _text: str) -> None:
        self._reload(0)

    def _reload(self, select_row: int = 0) -> None:
        """按搜索条件重建列表并刷新计数 / 空态 / 按钮可用状态。"""
        visible = self.visible_entries()
        self._list.blockSignals(True)
        self._list.clear()
        for entry in visible:
            item = QListWidgetItem(format_entry(entry))
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setToolTip(str(entry.get("text", "") or ""))
            self._list.addItem(item)
        self._list.blockSignals(False)
        if visible:
            self._list.setCurrentRow(max(0, min(select_row, len(visible) - 1)))
        self._empty.setVisible(not visible)
        self._count.setText(i18n.t("history.count", n=len(visible)))
        self._clear_btn.setEnabled(bool(self._entries))
        self._update_buttons()

    def _update_buttons(self, *_args: Any) -> None:
        """按是否选中记录启用 / 禁用操作按钮。"""
        has_selection = self.selected_entry() is not None
        self._copy_btn.setEnabled(has_selection)
        self._delete_btn.setEnabled(has_selection)
        self._use_btn.setEnabled(has_selection)
