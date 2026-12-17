"""CC 输入法浮窗（PySide6 实现，默认热键 F9）。

左侧输入原文、右侧实时显示译文；Enter 上屏并发送、Ctrl+Enter 仅上屏、
Shift+Enter 换行、Esc 取消。目标语言由 config["source_lang"/"target_lang"] 决定。

窗口形态（尽量不挡页面）：
- 默认只有「两行输入」的紧凑高度，随输入文字增减自动增高/回落（2~8 行，见 _fit_body）；
- 标题栏「收起 / 展开」：一键折叠成只剩标题栏的细条，再点还原；
- 标题栏「钉住」：勾选后始终置顶；不勾选时点到浏览器等窗口会自动退到后面；
- 拖动窗口边框 / 四角可自由调整大小（宽度会记进 config["window"]["width"]）；
- 标题栏「语言 ▾」：直接列出全部翻译方向（中文 ⇄ English / 日本語 / 韩语 / 马来语 / 菲律宾语），
  徽标「中文 ⇄ English」点击仍是快速反向。

翻译走全局 QThreadPool（并发数由 :func:`configure_pool` 限制，默认 1），
结果通过 Qt 信号回到主线程；用 generation 计数丢弃过期结果，避免旧请求的译文
覆盖新输入。排队中的过期任务在真正发请求前就会被跳过。
"""

from __future__ import annotations

import math
import threading
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import (
    QObject,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QIcon,
    QInputMethodEvent,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import config
import engines
import i18n
import win_input

_STYLE = """
QFrame#card {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    border-radius: 12px;
}
QLabel#titleLabel {
    color: #111827;
    font-size: 15px;
    font-weight: 600;
}
QPushButton#langBadge {
    color: #2563EB;
    font-size: 12px;
    font-weight: 600;
    background: #EFF6FF;
    border: none;
    border-radius: 8px;
    padding: 2px 8px;
}
QPushButton#langBadge:hover { background: #DBEAFE; }
QPushButton#langBadge:pressed { background: #BFDBFE; }
QPushButton#iconBtn {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0px;
}
QPushButton#iconBtn:hover { background: #F3F4F6; }
QPushButton#iconBtn:pressed { background: #E5E7EB; }
QPushButton#iconBtn:checked { background: #EFF6FF; }
QPushButton#iconBtn::menu-indicator { image: none; width: 0px; }
QComboBox {
    color: #111827;
    background: #F9FAFB;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 3px 8px;
    min-width: 96px;
    font-size: 12px;
}
QComboBox:hover { border: 1px solid #2563EB; }
QComboBox::drop-down { border: none; width: 18px; }
QComboBox QAbstractItemView {
    background: #FFFFFF;
    border: 1px solid #E5E7EB;
    selection-background-color: #EFF6FF;
    selection-color: #111827;
    color: #111827;
}
QTextEdit#inputEdit, QTextBrowser#preview {
    background: #F9FAFB;
    border: 1px solid #E5E7EB;
    border-radius: 8px;
    padding: 8px;
    color: #111827;
    font-size: 15px;
}
QTextEdit#inputEdit:focus { border: 1px solid #2563EB; }
QLabel#statusLabel { color: #6B7280; font-size: 12px; }
QLabel#hintLabel { color: #9CA3AF; font-size: 11px; }
QMenu { background: #FFFFFF; border: 1px solid #E5E7EB; padding: 4px 0; }
QMenu::item { padding: 5px 22px 5px 26px; color: #111827; font-size: 13px; }
QMenu::item:selected { background: #EFF6FF; }
QMenu::item:checked { font-weight: 600; color: #2563EB; }
QSplitter::handle { background: transparent; }
"""

#: 标题栏拖动区域高度（窗口内 y 不超过该值即视为拖标题栏）
_DRAG_HEIGHT = 46
#: 可拖动缩放的边框 / 角落宽度
_RESIZE_MARGIN = 6

#: 窗口最小宽高（收起为标题栏时高度约 60，故最小高度取 56 允许收起态）
_MIN_WIDTH = 480
_MIN_HEIGHT = 56

#: 输入区最少 / 最多显示的行数（高度随输入自动在两者之间伸缩）
_MIN_LINES = 2
_MAX_LINES = 8

#: 输入框（QTextEdit）样式：padding 8px + border 1px + 余量 2px
_EDIT_CHROME = 20
#: QTextDocument 默认上下边距合计（4 + 4）
_DOC_MARGIN = 8

#: 拖动缩放的边标记
_EDGE_LEFT = 1
_EDGE_RIGHT = 2
_EDGE_TOP = 4
_EDGE_BOTTOM = 8

def _placeholder_text(source_lang: str, target_lang: str) -> str:
    """按当前界面语言与翻译方向返回输入框占位文案。

    Args:
        source_lang: 源语言代码。
        target_lang: 目标语言代码。

    Returns:
        占位文案。
    """
    if source_lang == "zh-CN" and target_lang == "en":
        return i18n.t("float.placeholder.zh_to_en")
    if source_lang == "zh-CN":
        return i18n.t("float.placeholder.zh_to_other")
    if source_lang == "en" and target_lang == "zh-CN":
        return i18n.t("float.placeholder.en_to_zh")
    return i18n.t("float.placeholder.generic")


def _engine_item_text(key: str) -> str:
    """返回引擎下拉框中某项的显示文字（auto 用短名，其余走 i18n）。

    Args:
        key: 引擎 key。

    Returns:
        显示文字。
    """
    if key == "auto":
        return i18n.t("float.engine.auto_short")
    return engines.engine_label(key)

#: 图标按钮尺寸与图标绘制尺寸（逻辑像素）
_ICON_BTN_SIZE = 26
_ICON_SIZE = 16


def _paint_icon(kind: str, color: str) -> QPixmap:
    """用 QPainter 画一个 16x16 线性图标（2x 超采样，高分屏清晰）。

    Args:
        kind: 图标类型：``globe``（语言）/ ``pin``（钉住）/ ``chevron_up``（收起）/
            ``chevron_down``（展开）/ ``close``（关闭）。
        color: 线条颜色，例如 ``#6B7280``。

    Returns:
        绘制好的 QPixmap（devicePixelRatio = 2）。
    """
    dpr = 2.0
    pixmap = QPixmap(int(_ICON_SIZE * dpr), int(_ICON_SIZE * dpr))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(QColor(color))
    pen.setWidthF(1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    s = float(_ICON_SIZE)

    if kind == "globe":
        # 地球：外圆 + 竖向经线椭圆 + 赤道
        painter.drawEllipse(QRectF(1.6, 1.6, s - 3.2, s - 3.2))
        painter.drawEllipse(QRectF(s * 0.31, 1.6, s * 0.38, s - 3.2))
        painter.drawLine(QPointF(1.6, s / 2), QPointF(s - 1.6, s / 2))
    elif kind == "pin":
        # 图钉：顶部横杠 + 钉帽（实心）+ 针尖
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        head = QPainterPath()
        head.moveTo(5.0, 3.4)
        head.lineTo(11.0, 3.4)
        head.lineTo(9.4, 6.4)
        head.lineTo(9.4, 8.4)
        head.lineTo(6.6, 8.4)
        head.lineTo(6.6, 6.4)
        head.closeSubpath()
        painter.drawPath(head)
        painter.setPen(pen)
        painter.drawLine(QPointF(4.4, 3.2), QPointF(11.6, 3.2))
        painter.drawLine(QPointF(8.0, 8.6), QPointF(8.0, 13.4))
    elif kind == "chevron_up":
        painter.drawPolyline([QPointF(4.0, 10.0), QPointF(8.0, 6.0), QPointF(12.0, 10.0)])
    elif kind == "chevron_down":
        painter.drawPolyline([QPointF(4.0, 6.0), QPointF(8.0, 10.0), QPointF(12.0, 6.0)])
    elif kind == "close":
        painter.drawLine(QPointF(4.5, 4.5), QPointF(11.5, 11.5))
        painter.drawLine(QPointF(11.5, 4.5), QPointF(4.5, 11.5))
    painter.end()
    return pixmap


def _icon_for(kind: str) -> QIcon:
    """生成带 Normal / Active / On（勾选蓝）状态的 QIcon。

    Args:
        kind: 图标类型，见 :func:`_paint_icon`。

    Returns:
        QIcon 实例；按钮 checked 时自动使用蓝色（State.On）图标。
    """
    icon = QIcon()
    icon.addPixmap(_paint_icon(kind, "#6B7280"), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(_paint_icon(kind, "#2563EB"), QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(_paint_icon(kind, "#374151"), QIcon.Mode.Active, QIcon.State.Off)
    icon.addPixmap(_paint_icon(kind, "#1D4ED8"), QIcon.Mode.Active, QIcon.State.On)
    return icon


def _make_icon_button(
    parent: QWidget, kind: str, tooltip: str, *, checkable: bool = False
) -> QPushButton:
    """创建标题栏用的图标按钮（无文字，鼠标悬停由 tooltip 显示名称）。

    Args:
        parent: 父控件。
        kind: 图标类型，见 :func:`_paint_icon`。
        tooltip: 悬停提示文字。
        checkable: 是否可勾选（钉住按钮用）。

    Returns:
        配置好的 QPushButton（objectName = ``iconBtn``）。
    """
    button = QPushButton(parent)
    button.setObjectName("iconBtn")
    button.setFixedSize(_ICON_BTN_SIZE, _ICON_BTN_SIZE)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setToolTip(tooltip)
    button.setCheckable(checkable)
    button.setIconSize(QSize(_ICON_SIZE, _ICON_SIZE))
    button.setIcon(_icon_for(kind))
    return button


class PoolTask(QRunnable):
    """把无参可调用对象交给 QThreadPool 执行的最小 Runnable。

    浮窗翻译与划词流程共用同一个全局线程池，避免每次请求都新建线程。

    Args:
        func: 无参可调用对象。
    """

    def __init__(self, func: Callable[[], None]) -> None:
        super().__init__()
        self._func = func
        self.setAutoDelete(True)

    def run(self) -> None:
        """执行任务；窗口已被销毁时静默丢弃。"""
        try:
            self._func()
        except RuntimeError:
            # 目标 QObject 已被 deleteLater 销毁（例如测试收尾），丢弃即可
            pass


def configure_pool(max_threads: int = 1) -> None:
    """限制全局线程池并发数（幂等，重复调用无副作用）。

    Args:
        max_threads: 最大并发线程数，默认 1（避免并发重复请求同一段文本）。
    """
    QThreadPool.globalInstance().setMaxThreadCount(max(1, int(max_threads)))


class _TranslateBridge(QObject):
    """后台线程 -> 主线程的翻译结果桥。

    Signals:
        done: ``(generation, TranslateResult | None, 错误描述)``。
    """

    done = Signal(int, object, str)


class _InputEdit(QTextEdit):
    """输入框：拦截 Enter / Ctrl+Enter / Esc，并把 Shift+Enter 留给换行。

    中文输入法组词态通过 :meth:`inputMethodEvent` 记录的 ``_preedit`` 判断
    （不能用 ``QInputMethod.isVisible()``：Windows 上中文输入法常驻时它恒为 True）。

    Signals:
        submit: 请求上屏，参数为是否在粘贴后发送回车。
        cancel: 请求取消（Esc）。
    """

    submit = Signal(bool)
    cancel = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """初始化输入框。

        Args:
            parent: 父控件。
        """
        super().__init__(parent)
        #: 输入法当前组词（preedit）文本；非空表示正在组词
        self._preedit: str = ""

    def inputMethodEvent(self, event: QInputMethodEvent) -> None:
        """记录输入法组词文本，供 keyPressEvent 判断是否处于组词态。

        Args:
            event: 输入法事件。
        """
        self._preedit = event.preeditString()
        super().inputMethodEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """处理按键；输入法组词中则全部放行（Enter 用于上屏候选词）。

        Args:
            event: 按键事件。
        """
        if self._preedit:
            super().keyPressEvent(event)
            return

        key = event.key()
        modifiers = event.modifiers()

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.isAutoRepeat():
                event.accept()
                return
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
                return
            if modifiers & Qt.KeyboardModifier.ControlModifier:
                self.submit.emit(False)
                event.accept()
                return
            if modifiers == Qt.KeyboardModifier.NoModifier:
                self.submit.emit(True)
                event.accept()
                return
            super().keyPressEvent(event)
            return

        if key == Qt.Key.Key_Escape:
            self.cancel.emit()
            event.accept()
            return

        super().keyPressEvent(event)


class FloatWindow(QWidget):
    """CC 输入法主浮窗（边写边译）。

    Args:
        cfg: 配置字典（与 main.py 共享同一对象，修改后会写回 config.json）。
        parent: 父窗口，浮窗通常为顶层窗口，传 None。
    """

    def __init__(self, cfg: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg: Dict[str, Any] = cfg
        self._generation: int = 0
        self._translated_text: str = ""
        self._target_hwnd: int = 0
        self._drag_offset: Optional[QPoint] = None
        self._hint_shown: bool = False
        self._context_menu: Optional[QMenu] = None
        self._inflight: bool = False
        self._debounce_ms: int = max(50, int(cfg.get("debounce_ms", 350) or 350))

        # 窗口形态状态
        self._pinned: bool = False
        self._collapsed: bool = False
        self._manual_height: bool = False
        self._body_h: int = 0
        self._expanded_body_h: int = 0
        self._suppress_resize: bool = False
        self._resize_edges: int = 0
        self._resize_origin: QPoint = QPoint()
        self._resize_geom: QRect = QRect()
        self._body: Optional[QWidget] = None
        self._footer: Optional[QWidget] = None
        self._card_layout: Optional[QVBoxLayout] = None
        self._title_bar: Optional[QHBoxLayout] = None
        self._lang_actions: List[Any] = []

        self._bridge = _TranslateBridge(self)
        self._bridge.done.connect(self._on_translate_done)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._on_debounce)

        self._init_window()
        self._build_ui()
        self.setStyleSheet(_STYLE)

        self._input_edit.textChanged.connect(self._on_text_changed)
        self._input_edit.submit.connect(self._on_submit)
        self._input_edit.cancel.connect(self._on_cancel)

        # 初始高度：空输入 → 两行输入区的紧凑高度
        self._fit_body()

    # -- 构建 -------------------------------------------------------------
    def _init_window(self) -> None:
        """设置无边框窗口属性、初始宽度与是否钉住（置顶）。"""
        self.setWindowTitle(i18n.t("app.title"))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        window_cfg = self._cfg.get("window") or {}
        width = int(window_cfg.get("width", 640) or 640)
        width = max(_MIN_WIDTH, width)
        self._pinned = bool(window_cfg.get("pinned", False))
        self.resize(width, _MIN_HEIGHT)
        self.setMinimumSize(_MIN_WIDTH, _MIN_HEIGHT)
        self._apply_window_flags()

    def _apply_window_flags(self) -> None:
        """按 ``_pinned`` 应用窗口标志：钉住 = 始终置顶；不钉住 = 普通层级（可被浏览器盖住）。"""
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if was_visible:
            self.show()
            self.raise_()
            self.activateWindow()
            edit = getattr(self, "_input_edit", None)
            if edit is not None:
                edit.setFocus()

    def _build_ui(self) -> None:
        """搭建标题栏 / 左右分栏 / 状态栏三段式布局。"""
        root = QVBoxLayout(self)
        # 四周留出 _RESIZE_MARGIN 的透明边，供拖动边框 / 四角缩放（事件落在 FloatWindow 自身）
        root.setContentsMargins(_RESIZE_MARGIN, _RESIZE_MARGIN, _RESIZE_MARGIN, _RESIZE_MARGIN)
        root.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("card")
        root.addWidget(card)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)
        self._card_layout = layout

        # ---- 标题栏（可拖动） ----
        title_bar = QHBoxLayout()
        title_bar.setSpacing(6)
        self._title_label = QLabel(i18n.t("app.title"), card)
        self._title_label.setObjectName("titleLabel")

        # 语言徽标：点击 = 快速反向（中文 ⇄ English → English ⇄ 中文）
        self._lang_badge = QPushButton("", card)
        self._lang_badge.setObjectName("langBadge")
        self._lang_badge.setFlat(True)
        self._lang_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self._lang_badge.setToolTip(i18n.t("float.tip.badge"))
        self._lang_badge.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._lang_badge.clicked.connect(self.swap_languages)

        # 语言选择：图标按钮（地球），悬停提示「翻译语言」，点开列出全部方向
        self._lang_btn = _make_icon_button(card, "globe", i18n.t("float.tip.lang"))
        self._lang_menu = QMenu(self)
        for src, tgt in engines.LANG_PAIRS:
            action = self._lang_menu.addAction(engines.pair_label(src, tgt))
            action.setCheckable(True)
            action.setData((src, tgt))
            self._lang_actions.append(action)
        # QMenu.triggered 会把被点击的 QAction 传进来（QAction.triggered 传的是 checked 布尔）
        self._lang_menu.triggered.connect(self._on_lang_action_triggered)
        self._lang_menu.aboutToShow.connect(self._sync_lang_menu)
        self._lang_btn.setMenu(self._lang_menu)

        # 钉住（始终置顶）：图钉图标，勾选后变蓝
        self._pin_btn = _make_icon_button(
            card,
            "pin",
            i18n.t("float.tip.pin"),
            checkable=True,
        )
        self._pin_btn.setChecked(self._pinned)
        self._pin_btn.clicked.connect(self.set_pinned)

        # 收起 / 展开（折叠成只剩标题栏的细条）：上下箭头图标
        self._collapse_btn = _make_icon_button(card, "chevron_up", i18n.t("float.tip.collapse"))
        self._collapse_btn.clicked.connect(self._on_collapse_clicked)

        self._engine_combo = QComboBox(card)
        for key in engines.ENGINE_LABELS:
            self._engine_combo.addItem(_engine_item_text(key), key)
        current_engine = str(self._cfg.get("engine", "auto") or "auto")
        index = self._engine_combo.findData(current_engine)
        if index >= 0:
            self._engine_combo.setCurrentIndex(index)
        self._engine_combo.currentIndexChanged.connect(self._on_engine_changed)

        self._close_btn = _make_icon_button(card, "close", i18n.t("float.tip.close"))
        self._close_btn.clicked.connect(self._on_cancel)

        title_bar.addWidget(self._title_label)
        title_bar.addWidget(self._lang_badge)
        title_bar.addWidget(self._lang_btn)
        title_bar.addStretch(1)
        title_bar.addWidget(self._pin_btn)
        title_bar.addWidget(self._collapse_btn)
        title_bar.addWidget(self._engine_combo)
        title_bar.addWidget(self._close_btn)
        self._title_bar = title_bar
        layout.addLayout(title_bar)

        # ---- 主体：左输入 / 右预览（放进 body 容器：收起时整体隐藏，高度按输入行数自动定） ----
        self._body = QWidget(card)
        body_layout = QHBoxLayout(self._body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        splitter = QSplitter(Qt.Orientation.Horizontal, self._body)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(4)

        self._input_edit = _InputEdit(splitter)
        self._input_edit.setObjectName("inputEdit")
        self._input_edit.setPlaceholderText(i18n.t("float.placeholder.zh_to_en"))
        self._input_edit.setAcceptRichText(False)
        self._input_edit.setTabChangesFocus(True)

        self._preview = QTextBrowser(splitter)
        self._preview.setObjectName("preview")
        self._preview.setPlaceholderText(i18n.t("float.placeholder.preview"))
        self._preview.setReadOnly(True)
        self._preview.setOpenExternalLinks(False)

        splitter.addWidget(self._input_edit)
        splitter.addWidget(self._preview)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        half = max(200, (self.width() - 36) // 2)
        splitter.setSizes([half, half])
        body_layout.addWidget(splitter)
        self._splitter = splitter
        layout.addWidget(self._body)

        # ---- 状态栏 ----
        self._footer = QWidget(card)
        footer = QHBoxLayout(self._footer)
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        self._status = QLabel(i18n.t("float.status.ready"), self._footer)
        self._status.setObjectName("statusLabel")
        self._hint_label = QLabel(i18n.t("float.hint"), self._footer)
        self._hint_label.setObjectName("hintLabel")
        footer.addWidget(self._status)
        footer.addStretch(1)
        footer.addWidget(self._hint_label)
        layout.addWidget(self._footer)

        # 输入框与预览区就绪后再刷新徽标文字与占位文案
        self.refresh_lang_badge()

    # -- 窗口形态：自动高度 / 收起展开 / 钉住 / 拖动缩放 --------------------
    def _min_body_height(self) -> int:
        """两行输入区对应的 body 高度（像素）。

        Returns:
            body 最小高度。
        """
        line_h = max(12, self._input_edit.fontMetrics().lineSpacing())
        return int(line_h * _MIN_LINES) + _DOC_MARGIN + _EDIT_CHROME

    def _max_body_height(self) -> int:
        """最多显示 ``_MAX_LINES`` 行时 body 的高度（像素）。

        Returns:
            body 最大高度。
        """
        line_h = max(12, self._input_edit.fontMetrics().lineSpacing())
        return int(line_h * _MAX_LINES) + _DOC_MARGIN + _EDIT_CHROME

    def _fit_body(self) -> None:
        """按输入文字行数调整输入区高度（2~8 行），并让窗口高度随之伸缩。

        - 普通模式：行数增减都会实时跟随（增高 / 回落）；
        - 用户手动拖过高度后（``_manual_height``）：只增高不回落，直到下次 ``activate`` 复位。
        """
        if self._collapsed or self._body is None or self._input_edit is None:
            return
        edit = self._input_edit
        doc = edit.document()
        tw = edit.viewport().width()
        if tw < 80:
            # 尚未完成首次布局：按窗口宽度估算输入框可用宽度
            tw = max(120, (self.width() - 2 * _RESIZE_MARGIN - 28 - 4) // 2 - 18)
        doc.setTextWidth(tw)
        doc_h = int(math.ceil(doc.size().height()))
        min_body = self._min_body_height()
        max_body = self._max_body_height()
        content_body = max(min_body, min(doc_h + _EDIT_CHROME, max_body))
        if self._manual_height:
            if content_body <= self._body_h:
                return
            body_h = content_body
        else:
            body_h = content_body
        if body_h == self._body_h:
            return
        self._body_h = body_h
        self._body.setFixedHeight(body_h)
        self._apply_window_height()

    def _desired_window_height(self) -> int:
        """按「外透明边 + 卡片内边距 + 标题栏 +（未收起时）输入区 + 状态栏」求窗口应有高度。

        Returns:
            窗口目标高度（像素），不小于 ``minimumHeight()``。
        """
        card_layout = self._card_layout
        margins = card_layout.contentsMargins()
        spacing = card_layout.spacing()
        height = 2 * _RESIZE_MARGIN + margins.top() + margins.bottom()
        height += self._title_bar.sizeHint().height()
        if not self._collapsed:
            height += spacing + self._body_h + spacing + self._footer.sizeHint().height()
        return max(self.minimumHeight(), int(height))

    def _apply_window_height(self) -> None:
        """按当前内容（标题栏 + 输入区 + 状态栏）把窗口高度调到刚好容纳内容。"""
        layout = self.layout()
        if layout is None or self._card_layout is None:
            return
        self._suppress_resize = True
        try:
            self._card_layout.invalidate()
            layout.activate()
            target = self._desired_window_height()
            if self.height() != target:
                self.resize(self.width(), target)
        finally:
            self._suppress_resize = False

    def set_collapsed(self, collapsed: bool) -> None:
        """收起 / 展开浮窗。

        收起后只保留标题栏细条（约一行高），不挡页面；再点「展开」恢复原高度。

        Args:
            collapsed: True 收起，False 展开。
        """
        collapsed = bool(collapsed)
        if collapsed == self._collapsed:
            return
        if collapsed:
            self._expanded_body_h = self._body_h
            self._collapsed = True
            if self._body is not None:
                self._body.hide()
            if self._footer is not None:
                self._footer.hide()
            self._collapse_btn.setIcon(_icon_for("chevron_down"))
            self._collapse_btn.setToolTip(i18n.t("float.tip.expand"))
            self._apply_window_height()
            return

        self._collapsed = False
        if self._body is not None:
            self._body.show()
        if self._footer is not None:
            self._footer.show()
        self._collapse_btn.setIcon(_icon_for("chevron_up"))
        self._collapse_btn.setToolTip(i18n.t("float.tip.collapse"))
        if self._manual_height and self._expanded_body_h > 0:
            self._body_h = self._expanded_body_h
            self._body.setFixedHeight(self._body_h)
            self._apply_window_height()
        else:
            self._body_h = 0
            self._fit_body()

    def _on_collapse_clicked(self) -> None:
        """「收起 / 展开」按钮点击。"""
        self.set_collapsed(not self._collapsed)

    def set_pinned(self, pinned: bool) -> None:
        """钉住（始终置顶）开关：写回 config["window"]["pinned"] 并应用窗口标志。

        Args:
            pinned: True 始终置顶；False 允许被其他窗口盖住。
        """
        pinned = bool(pinned)
        self._pin_btn.setChecked(pinned)
        if pinned == self._pinned:
            return
        self._pinned = pinned
        window_cfg = self._cfg.get("window")
        if not isinstance(window_cfg, dict):
            window_cfg = {}
            self._cfg["window"] = window_cfg
        window_cfg["pinned"] = pinned
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次切换
            pass
        self._apply_window_flags()

    def is_pinned(self) -> bool:
        """当前是否钉住（始终置顶）。

        Returns:
            钉住返回 True。
        """
        return self._pinned

    def is_collapsed(self) -> bool:
        """当前是否已收起为标题栏。

        Returns:
            收起返回 True。
        """
        return self._collapsed

    def _persist_window_width(self) -> None:
        """把当前窗口宽度写回配置（用户拖动边框 / 四角调整后调用）。"""
        window_cfg = self._cfg.get("window")
        if not isinstance(window_cfg, dict):
            window_cfg = {}
            self._cfg["window"] = window_cfg
        width = int(self.width())
        if window_cfg.get("width") == width:
            return
        window_cfg["width"] = width
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败忽略
            pass

    def _edges_at(self, pos: QPoint) -> int:
        """判断窗口坐标 ``pos`` 落在哪些可缩放边上。

        Args:
            pos: 窗口内坐标。

        Returns:
            边标记位组合（_EDGE_LEFT / RIGHT / TOP / BOTTOM），0 表示不在边上。
        """
        x, y = pos.x(), pos.y()
        w, h = self.width(), self.height()
        m = _RESIZE_MARGIN
        edges = 0
        if x <= m:
            edges |= _EDGE_LEFT
        elif x >= w - m - 1:
            edges |= _EDGE_RIGHT
        # 收起为标题栏时只允许左右调宽，不允许上下（高度由标题栏决定）
        if not self._collapsed:
            if y <= m:
                edges |= _EDGE_TOP
            elif y >= h - m - 1:
                edges |= _EDGE_BOTTOM
        return edges

    @staticmethod
    def _edge_cursor(edges: int) -> Any:
        """把边标记换成对应的鼠标指针形状。

        Args:
            edges: 边标记位组合。

        Returns:
            Qt.CursorShape；``edges`` 为 0 时返回 None（恢复默认指针）。
        """
        horizontal = bool(edges & (_EDGE_LEFT | _EDGE_RIGHT))
        vertical = bool(edges & (_EDGE_TOP | _EDGE_BOTTOM))
        if horizontal and vertical:
            top_left_or_bottom_right = bool(edges & _EDGE_LEFT) == bool(edges & _EDGE_TOP)
            return (
                Qt.CursorShape.SizeFDiagCursor
                if top_left_or_bottom_right
                else Qt.CursorShape.SizeBDiagCursor
            )
        if horizontal:
            return Qt.CursorShape.SizeHorCursor
        if vertical:
            return Qt.CursorShape.SizeVerCursor
        return None

    def _perform_resize(self, global_pos: QPoint) -> None:
        """按鼠标拖动量调整窗口几何（保持最小尺寸，拖边时对边固定不动）。

        Args:
            global_pos: 当前鼠标全局坐标。
        """
        edges = self._resize_edges
        if not edges:
            return
        delta = global_pos - self._resize_origin
        geom = self._resize_geom
        left, top, right, bottom = geom.left(), geom.top(), geom.right(), geom.bottom()
        min_w = self.minimumWidth()
        min_h = self.minimumHeight()
        if edges & _EDGE_LEFT:
            left = min(left + delta.x(), right - min_w + 1)
        if edges & _EDGE_RIGHT:
            right = max(right + delta.x(), left + min_w - 1)
        if edges & _EDGE_TOP:
            top = min(top + delta.y(), bottom - min_h + 1)
        if edges & _EDGE_BOTTOM:
            bottom = max(bottom + delta.y(), top + min_h - 1)
        new_w = right - left + 1
        new_h = bottom - top + 1
        chrome = self.height() - (self._body.height() if self._body is not None else 0)
        self._suppress_resize = True
        try:
            self.setGeometry(left, top, new_w, new_h)
            if edges & (_EDGE_TOP | _EDGE_BOTTOM):
                # 手动拖高度：输入区跟着变高 / 变矮（不留白），并标记为手动高度
                self._body_h = max(self._min_body_height(), new_h - chrome)
                if self._body is not None:
                    self._body.setFixedHeight(self._body_h)
                self._manual_height = True
        finally:
            self._suppress_resize = False

    # -- 对外接口 ---------------------------------------------------------
    def activate(self, target_hwnd: int = 0) -> None:
        """清空内容、复位为紧凑高度、定位到鼠标附近并显示浮窗。

        Args:
            target_hwnd: 上屏时要恢复焦点的目标窗口句柄。
        """
        self._target_hwnd = int(target_hwnd or 0)
        self._generation += 1
        self._debounce.stop()
        self._translated_text = ""
        self._manual_height = False
        if self._collapsed:
            self.set_collapsed(False)

        self._input_edit.blockSignals(True)
        self._input_edit.clear()
        self._input_edit.blockSignals(False)
        self._preview.clear()
        self._fit_body()

        if not self._hint_shown:
            self._hint_shown = True
            source_lang, _target_lang = self._lang_pair()
            self._set_status(
                i18n.t("float.status.hint", lang=i18n.lang_name(source_lang))
            )
        else:
            self._set_status(i18n.t("float.status.ready"))

        self._place_near_cursor()
        self.show()
        self.raise_()
        self.activateWindow()
        self._input_edit.setFocus()

    def toggle(self) -> None:
        """显示 / 隐藏浮窗（默认热键 F9 的行为）。"""
        if self.isVisible():
            self._generation += 1
            self._debounce.stop()
            self.hide()
            self._set_status(i18n.t("float.status.ready"))
        else:
            self.activate(win_input.get_foreground_window())

    def is_translating(self) -> bool:
        """当前是否有翻译请求在途。

        Returns:
            有请求在途（含等待防抖结束）时返回 True。
        """
        return self._inflight or self._debounce.isActive()

    def set_engine(self, engine_key: str) -> None:
        """同步引擎下拉框到指定引擎（不触发翻译，由调用方决定是否重译）。

        Args:
            engine_key: 引擎 key，例如 ``caiyun``。
        """
        index = self._engine_combo.findData(engine_key)
        if index < 0 or index == self._engine_combo.currentIndex():
            return
        self._engine_combo.blockSignals(True)
        self._engine_combo.setCurrentIndex(index)
        self._engine_combo.blockSignals(False)

    def refresh_lang_badge(self) -> None:
        """按 ``config["source_lang"]`` / ``config["target_lang"]`` 刷新语言徽标与占位文案。"""
        source_lang, target_lang = self._lang_pair()
        self._lang_badge.setText(engines.badge_label(source_lang, target_lang))
        self._refresh_placeholders()
        self._sync_lang_menu()

    def _sync_lang_menu(self) -> None:
        """同步「语言 ▾」菜单的勾选状态到当前翻译方向。"""
        current = self._lang_pair()
        for action in self._lang_actions:
            data = action.data()
            action.setChecked(tuple(data) == current if isinstance(data, (tuple, list)) else False)

    def _on_lang_action_triggered(self, action: Any) -> None:
        """「语言 ▾」菜单项被点击：切换到所选方向。

        Args:
            action: 被触发的 QAction，data() 为 ``(源语言, 目标语言)``。
        """
        data = action.data()
        if isinstance(data, (tuple, list)) and len(data) == 2:
            self.set_language_pair(str(data[0]), str(data[1]))

    def set_language_pair(self, source_lang: str, target_lang: str) -> None:
        """切换翻译方向：写回配置、刷新徽标 / 占位 / 菜单勾选，输入非空立即重译。

        Args:
            source_lang: 源语言代码，例如 ``en``。
            target_lang: 目标语言代码，例如 ``zh-CN``。
        """
        if self._lang_pair() == (source_lang, target_lang):
            self.refresh_lang_badge()
            return
        self._cfg["source_lang"] = source_lang
        self._cfg["target_lang"] = target_lang
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次切换
            pass
        self.refresh_lang_badge()
        self.retranslate()

    def _lang_pair(self) -> tuple:
        """读取当前 ``(source_lang, target_lang)``。

        Returns:
            ``(源语言代码, 目标语言代码)`` 二元组。
        """
        source_lang = str(self._cfg.get("source_lang", "zh-CN") or "zh-CN")
        target_lang = str(self._cfg.get("target_lang", "en") or "en")
        return source_lang, target_lang

    def _refresh_placeholders(self) -> None:
        """按当前翻译方向刷新输入框占位文案。"""
        input_edit = getattr(self, "_input_edit", None)
        if input_edit is None:
            # _build_ui 还没建到输入框（refresh_lang_badge 被提前调用时）直接跳过
            return
        source_lang, target_lang = self._lang_pair()
        input_edit.setPlaceholderText(_placeholder_text(source_lang, target_lang))

    def swap_languages(self) -> None:
        """交换源语言与目标语言（点击徽标 / 菜单「⇄ 交换源语言/目标语言」）。

        交换后写回 ``config.json``、刷新徽标与占位文案；输入非空立即按新方向重译，
        输入为空则只刷新徽标并把状态复位为「就绪」。
        """
        source_lang, target_lang = self._lang_pair()
        self.set_language_pair(target_lang, source_lang)

    def retranslate(self) -> None:
        """用当前引擎与语言方向重译现有输入（输入为空则只把状态复位为「就绪」）。"""
        text = self._input_edit.toPlainText()
        if text.strip():
            self._start_translate(text)
        else:
            self._set_status(i18n.t("float.status.ready"))

    def retranslate_ui(self) -> None:
        """按当前界面语言刷新浮窗上全部可见文案（主程序切换语言后调用）。"""
        self.setWindowTitle(i18n.t("app.title"))
        self._title_label.setText(i18n.t("app.title"))
        self._lang_badge.setToolTip(i18n.t("float.tip.badge"))
        self._lang_btn.setToolTip(i18n.t("float.tip.lang"))
        self._pin_btn.setToolTip(i18n.t("float.tip.pin"))
        self._collapse_btn.setToolTip(
            i18n.t("float.tip.expand") if self._collapsed else i18n.t("float.tip.collapse")
        )
        self._close_btn.setToolTip(i18n.t("float.tip.close"))
        self._hint_label.setText(i18n.t("float.hint"))
        for index in range(self._engine_combo.count()):
            key = str(self._engine_combo.itemData(index) or "")
            self._engine_combo.setItemText(index, _engine_item_text(key))
        for action in self._lang_actions:
            data = action.data()
            if isinstance(data, (tuple, list)) and len(data) == 2:
                action.setText(engines.pair_label(str(data[0]), str(data[1])))
        self._preview.setPlaceholderText(i18n.t("float.placeholder.preview"))
        self.refresh_lang_badge()
        if not self._inflight and not self._translated_text:
            self._set_status(i18n.t("float.status.ready"))

    def set_context_menu(self, menu: QMenu) -> None:
        """挂载与托盘共用的右键菜单。

        Args:
            menu: 共享菜单实例。
        """
        self._context_menu = menu

    # -- 内部逻辑 ---------------------------------------------------------
    def _current_engine_key(self) -> str:
        """读取下拉框当前选中的引擎 key。

        Returns:
            引擎 key，缺省为 ``auto``。
        """
        data = self._engine_combo.currentData()
        return str(data) if data else "auto"

    def _set_status(self, text: str, error: bool = False) -> None:
        """更新状态栏文字。

        Args:
            text: 状态文字。
            error: True 时用红色显示。
        """
        self._status.setText(text)
        self._status.setStyleSheet("color: #DC2626;" if error else "color: #6B7280;")

    def _place_near_cursor(self) -> None:
        """把浮窗移动到鼠标附近，并 clamp 到屏幕可用区域内。"""
        cursor_x, cursor_y = win_input.get_cursor_pos()
        screen = QGuiApplication.screenAt(QPoint(cursor_x, cursor_y))
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        geometry: QRect = (
            screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
        )
        width = self.width()
        height = self.height()
        x = cursor_x - 40
        y = cursor_y + 24
        x = max(geometry.left(), min(x, geometry.right() - width))
        y = max(geometry.top(), min(y, geometry.bottom() - height))
        self.move(int(x), int(y))

    def _on_text_changed(self) -> None:
        """输入变化：按行数自适应窗口高度，并重置防抖定时器。"""
        self._fit_body()
        self._debounce.start(self._debounce_ms)

    def _on_debounce(self) -> None:
        """防抖结束：空文本清空预览，否则发起翻译。"""
        text = self._input_edit.toPlainText()
        if not text.strip():
            self._generation += 1
            self._inflight = False
            self._translated_text = ""
            self._preview.clear()
            self._set_status(i18n.t("float.status.ready"))
            return
        self._start_translate(text)

    def _start_translate(self, text: str) -> None:
        """递增 generation 并发起翻译。

        三种短路：目标语言与源语言相同 → 直接显示原文；缓存命中 → 直接出结果，
        不进线程池；否则丢进全局线程池排队。

        Args:
            text: 待翻译的原文。
        """
        self._generation += 1
        generation = self._generation
        source_lang, target_lang = self._lang_pair()
        if target_lang == source_lang:
            self._inflight = False
            self._translated_text = text
            self._preview.setPlainText(text)
            self._set_status(i18n.t("float.status.same_lang"))
            return

        preferred = self._current_engine_key()
        cached = engines.cached_result(text, source_lang, target_lang, preferred)
        if cached is not None:
            # 缓存命中：不占线程池、不发网络请求
            self._inflight = False
            self._show_result(cached)
            return

        self._inflight = True
        self._set_status(i18n.t("float.status.translating"))
        QThreadPool.globalInstance().start(
            PoolTask(
                lambda: self._translate_worker(
                    generation, text, preferred, source_lang, target_lang
                )
            )
        )

    def _translate_worker(
        self,
        generation: int,
        text: str,
        preferred: str,
        source_lang: str = "zh-CN",
        target_lang: str = "en",
    ) -> None:
        """线程池任务：调用翻译层并把结果投递回主线程。

        Args:
            generation: 请求代数，用于丢弃过期结果。
            text: 原文。
            preferred: 优先引擎 key。
            source_lang: 源语言代码。
            target_lang: 目标语言代码。
        """
        if generation != self._generation:
            # 排队期间已被更新的请求取代：直接跳过，不发请求
            return
        try:
            result = engines.translate_with_fallback(
                text, source_lang, target_lang, preferred
            )
        except Exception as exc:  # noqa: BLE001 - 任何失败都要反馈到状态栏
            self._bridge.done.emit(generation, None, str(exc) or exc.__class__.__name__)
            return
        self._bridge.done.emit(generation, result, "")

    def _show_result(self, result: engines.TranslateResult) -> None:
        """把译文写进预览并刷新状态栏。

        Args:
            result: 翻译结果。
        """
        self._translated_text = result.text
        self._preview.setPlainText(result.text)
        self._set_status(
            "%s · %.1fs" % (result.engine_label, result.elapsed_ms / 1000.0)
        )

    def _on_translate_done(self, generation: int, result: object, error: str) -> None:
        """主线程：处理翻译结果（generation 不匹配直接丢弃）。

        Args:
            generation: 结果对应的请求代数。
            result: :class:`engines.TranslateResult`，失败时为 None。
            error: 失败原因，成功时为空串。
        """
        if generation != self._generation:
            return
        self._inflight = False
        if error:
            self._translated_text = ""
            self._preview.clear()
            self._set_status(i18n.t("float.status.failed", error=error), error=True)
            return
        self._show_result(result)  # type: ignore[arg-type]

    def _on_engine_changed(self, _index: int) -> None:
        """引擎下拉切换：写回配置并用新引擎重译当前文本。

        Args:
            _index: 下拉框新索引（未使用）。
        """
        engine_key = self._current_engine_key()
        self._cfg["engine"] = engine_key
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次翻译
            pass
        text = self._input_edit.toPlainText()
        if text.strip():
            self._start_translate(text)

    def _on_submit(self, auto_enter: bool) -> None:
        """处理 Enter / Ctrl+Enter。

        Args:
            auto_enter: True 表示粘贴后发送回车。
        """
        text = self._input_edit.toPlainText().strip()
        if not text:
            return
        if not self._translated_text.strip():
            self._set_status(i18n.t("float.status.translating_wait"))
            self._start_translate(self._input_edit.toPlainText())
            return
        self._send_to_screen(self._translated_text, auto_enter)

    def _send_to_screen(self, text: str, auto_enter: bool) -> None:
        """隐藏浮窗并在后台线程把译文粘贴到目标窗口。

        Args:
            text: 译文。
            auto_enter: 是否在粘贴后发送回车。
        """
        should_enter = bool(auto_enter and self._cfg.get("auto_send", True))
        target_hwnd = self._target_hwnd
        self._generation += 1
        self._debounce.stop()
        self.hide()
        self._set_status(i18n.t("float.status.ready"))
        # 上屏是「用户等着的动作」，不能排在翻译请求后面等线程池，所以单独起线程
        thread = threading.Thread(
            target=win_input.paste_to_window,
            args=(target_hwnd, text, should_enter),
            name="paste-to-window",
            daemon=True,
        )
        thread.start()

    def _on_cancel(self) -> None:
        """Esc / 关闭按钮：取消在途请求并隐藏浮窗。"""
        self._generation += 1
        self._debounce.stop()
        self.hide()
        self._set_status(i18n.t("float.status.ready"))

    # -- 事件 -------------------------------------------------------------
    def keyPressEvent(self, event: QKeyEvent) -> None:
        """窗口级 Esc 兜底（焦点不在输入框时）。

        Args:
            event: 按键事件。
        """
        if event.key() == Qt.Key.Key_Escape:
            self._on_cancel()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:
        """窗口尺寸变化：宽度变了要重新按换行计算输入行数（高度自适应）。

        Args:
            event: 尺寸事件。
        """
        super().resizeEvent(event)
        if self._suppress_resize or self._collapsed:
            return
        if self._body is not None and self._input_edit is not None:
            self._suppress_resize = True
            try:
                self._fit_body()
            finally:
                self._suppress_resize = False

    def leaveEvent(self, event) -> None:
        """鼠标离开窗口：恢复默认指针。

        Args:
            event: 离开事件。
        """
        self.unsetCursor()
        super().leaveEvent(event)

    def contextMenuEvent(self, event) -> None:
        """在标题栏 / 窗口空白处右键弹出与托盘共用的菜单。

        输入框与预览区是 QTextEdit 子类，会自己消费右键事件（编辑菜单），
        不会走到这里。

        Args:
            event: 右键菜单事件。
        """
        if self._context_menu is not None:
            self._context_menu.popup(event.globalPos())
            event.accept()
            return
        super().contextMenuEvent(event)

    def mousePressEvent(self, event) -> None:
        """边框 / 四角按下左键开始缩放；标题栏区域按下左键开始拖动。

        Args:
            event: 鼠标事件。
        """
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            edges = self._edges_at(pos)
            if edges:
                self._resize_edges = edges
                self._resize_origin = event.globalPosition().toPoint()
                self._resize_geom = self.geometry()
                event.accept()
                return
            if pos.y() <= _DRAG_HEIGHT:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        """拖动缩放 / 拖动移动窗口；未按键时按所在边更新鼠标指针。

        Args:
            event: 鼠标事件。
        """
        if self._resize_edges and event.buttons() & Qt.MouseButton.LeftButton:
            self._perform_resize(event.globalPosition().toPoint())
            event.accept()
            return
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        if not event.buttons():
            cursor = self._edge_cursor(self._edges_at(event.position().toPoint()))
            if cursor is None:
                self.unsetCursor()
            else:
                self.setCursor(cursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        """结束拖动或缩放；缩放后把宽度写回配置。

        Args:
            event: 鼠标事件。
        """
        if self._resize_edges:
            edges = self._resize_edges
            self._resize_edges = 0
            if edges & (_EDGE_LEFT | _EDGE_RIGHT):
                self._persist_window_width()
            event.accept()
            return
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def showEvent(self, event) -> None:
        """首次显示时样式表字体才真正生效，按真实字体重新校准两行输入区高度。

        Args:
            event: 显示事件。
        """
        super().showEvent(event)
        if self._collapsed or self._manual_height or self._body is None:
            return
        self._suppress_resize = True
        try:
            self._body_h = 0
            self._fit_body()
        finally:
            self._suppress_resize = False

    def hideEvent(self, event) -> None:
        """隐藏时停掉防抖计时器、作废在途结果并清空文本（省内存）。

        Args:
            event: 隐藏事件。
        """
        self._debounce.stop()
        self._generation += 1
        self._inflight = False
        self._input_edit.blockSignals(True)
        self._input_edit.clear()
        self._input_edit.blockSignals(False)
        self._preview.clear()
        self._translated_text = ""
        super().hideEvent(event)
