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

翻译走全局 QThreadPool（并发数由 :func:`configure_pool` 限制，默认 2），
结果通过 Qt 信号回到主线程；用 generation 计数丢弃过期结果，避免旧请求的译文
覆盖新输入。排队中的过期任务在真正发请求前就会被跳过。
"""

from __future__ import annotations

import math
import threading
from functools import lru_cache
from typing import Any, Callable, Dict, Optional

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
    QFontMetrics,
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
    QSizePolicy,
    QSplitter,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import config
import engines
import i18n
import menu_glass
import themes
import win_input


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


def _fit_placeholder_text(edit: Any, text: str) -> str:
    """把占位文案按控件当前可用宽度做右侧省略，窄窗时不会被硬截断。

    Args:
        edit: 文本控件（QTextEdit / QTextBrowser）。
        text: 完整占位文案。

    Returns:
        放得下时原样返回；放不下时返回以「…」结尾的省略文案。
    """
    try:
        viewport = edit.viewport()
        avail = viewport.width() - 2 * int(round(edit.document().documentMargin())) - 2
        if avail <= 0:
            return text
        metrics = QFontMetrics(edit.font())
        if metrics.horizontalAdvance(text) <= avail:
            return text
        return metrics.elidedText(text, Qt.TextElideMode.ElideRight, avail)
    except Exception:  # noqa: BLE001 - 取不到宽度时退回完整文案
        return text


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
            ``chevron_down``（展开）/ ``menu``（菜单）/ ``close``（关闭）。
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
    elif kind == "menu":
        # 菜单（三条横线）
        for y in (4.0, 8.0, 12.0):
            painter.drawLine(QPointF(3.2, y), QPointF(12.8, y))
    elif kind == "close":
        painter.drawLine(QPointF(4.5, 4.5), QPointF(11.5, 11.5))
        painter.drawLine(QPointF(11.5, 4.5), QPointF(4.5, 11.5))
    painter.end()
    return pixmap


@lru_cache(maxsize=64)
def _icon_for(kind: str, colors: tuple) -> QIcon:
    """生成带 Normal / Active / On（勾选）状态的 QIcon（按图标类型 + 四态颜色缓存）。

    Args:
        kind: 图标类型，见 :func:`_paint_icon`。
        colors: 四态颜色 ``(常态, 悬停, 勾选, 勾选悬停)``，来自 :func:`themes.icon_colors`。

    Returns:
        QIcon 实例；按钮 checked 时自动使用 State.On 图标。
    """
    normal, hover, on, on_hover = colors
    icon = QIcon()
    icon.addPixmap(_paint_icon(kind, normal), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(_paint_icon(kind, on), QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(_paint_icon(kind, hover), QIcon.Mode.Active, QIcon.State.Off)
    icon.addPixmap(_paint_icon(kind, on_hover), QIcon.Mode.Active, QIcon.State.On)
    return icon


def _make_icon_button(
    parent: QWidget, kind: str, tooltip: str, colors: tuple, *, checkable: bool = False
) -> QPushButton:
    """创建标题栏用的图标按钮（无文字，鼠标悬停由 tooltip 显示名称）。

    Args:
        parent: 父控件。
        kind: 图标类型，见 :func:`_paint_icon`。
        tooltip: 悬停提示文字。
        colors: 图标四态颜色（随界面风格变化）。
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
    button.setIcon(_icon_for(kind, colors))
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


class _GlassContextMenuMixin:
    """给 QTextEdit / QTextBrowser 的标准右键菜单（复制/粘贴/全选）套上毛玻璃样式。

    子类在创建后把 ``_glass_theme_getter`` 设为返回当前风格名的可调用对象即可生效。
    """

    _glass_theme_getter: Optional[Callable[[], str]] = None

    def contextMenuEvent(self, event) -> None:  # type: ignore[override]
        getter = self._glass_theme_getter
        if getter is None:
            super().contextMenuEvent(event)  # type: ignore[misc]
            return
        menu = self.createStandardContextMenu()  # type: ignore[attr-defined]
        menu_glass.install(menu, getter)
        menu.exec(event.globalPos())
        menu.deleteLater()


class _InputEdit(_GlassContextMenuMixin, QTextEdit):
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


class _PreviewBrowser(_GlassContextMenuMixin, QTextBrowser):
    """译文预览区：只读文本浏览框，右键菜单同样使用毛玻璃样式。"""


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
        self._src_actions: Dict[str, Any] = {}
        self._tgt_actions: Dict[str, Any] = {}
        self._icon_buttons: Dict[str, QPushButton] = {}
        self._theme: str = themes.DEFAULT_THEME
        self._status_text: str = ""
        self._status_error: bool = False
        self._auto_width: int = 0
        self._input_placeholder_full: str = ""
        self._preview_placeholder_full: str = i18n.t("float.placeholder.preview")

        self._bridge = _TranslateBridge(self)
        self._bridge.done.connect(self._on_translate_done)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._on_debounce)

        self._init_window()
        self._build_ui()
        self.apply_theme(self._configured_theme())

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
        width = self._configured_width()
        self._pinned = bool(window_cfg.get("pinned", False))
        self.resize(width, _MIN_HEIGHT)
        self.setMinimumSize(_MIN_WIDTH, _MIN_HEIGHT)
        self._apply_window_flags()

    def _configured_width(self) -> int:
        """读取配置里的浮窗宽度（不小于 ``_MIN_WIDTH``）。

        Returns:
            配置宽度（像素）。
        """
        window_cfg = self._cfg.get("window") or {}
        width = int(window_cfg.get("width", 640) or 640)
        return max(_MIN_WIDTH, width)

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
        self._lang_badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._lang_badge.clicked.connect(self.swap_languages)

        # 语言选择：图标按钮（地球），悬停提示「翻译语言」，点开选择源语言 / 目标语言
        colors = themes.icon_colors(self._theme)
        self._lang_btn = _make_icon_button(card, "globe", i18n.t("float.tip.lang"), colors)
        self._icon_buttons["globe"] = self._lang_btn
        self._lang_menu = QMenu(self)
        self._lang_src_menu = self._lang_menu.addMenu(i18n.t("menu.src_lang"))
        self._lang_tgt_menu = self._lang_menu.addMenu(i18n.t("menu.tgt_lang"))
        for code in engines.LANGUAGES:
            for menu, store in ((self._lang_src_menu, self._src_actions), (self._lang_tgt_menu, self._tgt_actions)):
                action = menu.addAction(i18n.lang_name(code))
                action.setCheckable(True)
                action.setData(code)
                store[code] = action
        # QMenu.triggered 会把被点击的 QAction 传进来（QAction.triggered 传的是 checked 布尔）
        self._lang_src_menu.triggered.connect(self._on_lang_action_triggered)
        self._lang_tgt_menu.triggered.connect(self._on_lang_action_triggered)
        self._lang_menu.aboutToShow.connect(self._sync_lang_menu)
        # 语言菜单及其「源语言 / 目标语言」子菜单使用毛玻璃效果
        menu_glass.install(self._lang_menu, lambda: self._theme)
        self._lang_btn.setMenu(self._lang_menu)

        # 钉住（始终置顶）：图钉图标，勾选后变蓝
        self._pin_btn = _make_icon_button(
            card,
            "pin",
            i18n.t("float.tip.pin"),
            colors,
            checkable=True,
        )
        self._icon_buttons["pin"] = self._pin_btn
        self._pin_btn.setChecked(self._pinned)
        self._pin_btn.clicked.connect(self.set_pinned)

        # 收起 / 展开（折叠成只剩标题栏的细条）：上下箭头图标
        self._collapse_btn = _make_icon_button(
            card, "chevron_up", i18n.t("float.tip.collapse"), colors
        )
        self._icon_buttons["chevron"] = self._collapse_btn
        self._collapse_btn.clicked.connect(self._on_collapse_clicked)

        self._engine_combo = QComboBox(card)
        for key in engines.ENGINE_LABELS:
            self._engine_combo.addItem(_engine_item_text(key), key)
        current_engine = str(self._cfg.get("engine", "auto") or "auto")
        index = self._engine_combo.findData(current_engine)
        if index >= 0:
            self._engine_combo.setCurrentIndex(index)
        self._engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        self._engine_combo.setToolTip(i18n.t("float.tip.engine"))
        # 引擎名较长（含自定义引擎）时不压缩，由 _ensure_min_width 负责加宽窗口
        self._engine_combo.setSizePolicy(
            QSizePolicy.Policy.Fixed, self._engine_combo.sizePolicy().verticalPolicy()
        )

        self._close_btn = _make_icon_button(card, "close", i18n.t("float.tip.close"), colors)
        self._icon_buttons["close"] = self._close_btn
        self._close_btn.clicked.connect(self._on_cancel)

        # 菜单：三条横线图标，点开与托盘共用的菜单（常用操作 / 翻译设置 / 快捷键…）
        self._menu_btn = _make_icon_button(card, "menu", i18n.t("float.tip.menu"), colors)
        self._icon_buttons["menu"] = self._menu_btn
        self._menu_btn.clicked.connect(self._on_menu_clicked)

        title_bar.addWidget(self._title_label)
        title_bar.addWidget(self._lang_badge)
        title_bar.addWidget(self._lang_btn)
        title_bar.addStretch(1)
        title_bar.addWidget(self._pin_btn)
        title_bar.addWidget(self._collapse_btn)
        title_bar.addWidget(self._engine_combo)
        title_bar.addWidget(self._menu_btn)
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
        self._input_edit._glass_theme_getter = lambda: self._theme

        self._preview = _PreviewBrowser(splitter)
        self._preview.setObjectName("preview")
        self._preview_placeholder_full = i18n.t("float.placeholder.preview")
        self._preview.setPlaceholderText(self._preview_placeholder_full)
        self._preview.setReadOnly(True)
        self._preview.setOpenExternalLinks(False)
        self._preview._glass_theme_getter = lambda: self._theme

        splitter.splitterMoved.connect(self._update_placeholder_fit)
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
        self._status_text = i18n.t("float.status.ready")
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
            self._ensure_min_width()
            target = self._desired_window_height()
            if self.height() != target:
                self.resize(self.width(), target)
            self._update_hint_visibility()
        finally:
            self._suppress_resize = False

    def _update_hint_visibility(self) -> None:
        """底部提示文案空间不足时自动隐藏，优先保证左侧状态文字完整显示。

        空间仍不够时状态文字右侧省略（完整内容放进悬停提示），不做硬截断。
        """
        if self._footer is None or self._hint_label is None or self._status is None:
            return
        if self._collapsed:
            return
        footer_layout = self._footer.layout()
        spacing = 8
        inner = 0
        if footer_layout is not None:
            spacing = footer_layout.spacing()
            fm = footer_layout.contentsMargins()
            inner = fm.left() + fm.right()
        card_h = 0
        if self._card_layout is not None:
            cm = self._card_layout.contentsMargins()
            card_h = cm.left() + cm.right()
        outer_h = 0
        root = self.layout()
        if root is not None:
            om = root.contentsMargins()
            outer_h = om.left() + om.right()
        available = self.width() - inner - card_h - outer_h
        metrics = QFontMetrics(self._status.font())
        status_w = metrics.horizontalAdvance(self._status_text) if self._status_text else 0
        hint_w = self._hint_label.sizeHint().width()
        show_hint = status_w + spacing + hint_w <= available
        if self._hint_label.isVisible() != show_hint:
            self._hint_label.setVisible(show_hint)
        status_avail = available - ((spacing + hint_w) if show_hint else 0)
        text = self._status_text
        if text and status_avail > 0 and metrics.horizontalAdvance(text) > status_avail:
            self._status.setText(metrics.elidedText(text, Qt.TextElideMode.ElideRight, status_avail))
            self._status.setToolTip(text)
        else:
            self._status.setText(text)
            self._status.setToolTip("")

    def _min_window_width(self) -> int:
        """标题栏完整显示（不截断徽标 / 引擎下拉框）所需的最小窗口宽度。

        Returns:
            最小宽度（像素），不小于 ``_MIN_WIDTH``。
        """
        if self._title_bar is None or self._card_layout is None:
            return _MIN_WIDTH
        self._title_bar.invalidate()
        card = self._card_layout.contentsMargins()
        width = self._title_bar.minimumSize().width() + card.left() + card.right()
        root = self.layout()
        if root is not None:
            outer = root.contentsMargins()
            width += outer.left() + outer.right()
        return max(_MIN_WIDTH, int(width))

    def _ensure_min_width(self) -> None:
        """动态调整最小宽度：文案变长（如切到英文界面 / 更长的语言名）时自动加宽，变短时收回。"""
        # 引擎下拉框按当前最长选项定宽（自定义引擎名可能很长）
        self._engine_combo.setMinimumWidth(self._engine_combo.sizeHint().width())
        self._title_bar.invalidate()
        min_w = self._min_window_width()
        width = self.width()
        self.setMinimumWidth(min_w)
        if width < min_w:
            self._auto_width = min_w
            self.resize(min_w, self.height())
            self._auto_width = self.width()
        elif self._auto_width and width <= self._auto_width:
            # 文案变短（例如切回中文界面）：收回到「配置宽度 / 标题栏最小宽度」中的较大者
            target = max(min_w, self._configured_width())
            if target < width:
                self._auto_width = 0
                self.resize(target, self.height())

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
            self._refresh_icon("chevron", "chevron_down")
            self._collapse_btn.setToolTip(i18n.t("float.tip.expand"))
            self._apply_window_height()
            return

        self._collapsed = False
        if self._body is not None:
            self._body.show()
        if self._footer is not None:
            self._footer.show()
        self._refresh_icon("chevron", "chevron_up")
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

    def _configured_theme(self) -> str:
        """读取配置里的界面风格（未知值回退默认风格）。"""
        ui_cfg = self._cfg.get("ui")
        name = ui_cfg.get("theme", themes.DEFAULT_THEME) if isinstance(ui_cfg, dict) else themes.DEFAULT_THEME
        return themes.normalize(name)

    def apply_theme(self, name: Optional[str] = None) -> None:
        """应用界面风格（样式表 + 矢量图标四态配色 + 状态栏颜色），立即重绘。

        Args:
            name: 风格名，见 :data:`themes.THEME_ORDER`；None 时读取当前配置。
        """
        self._theme = themes.normalize(name if name is not None else self._configured_theme())
        self.setStyleSheet(themes.float_qss(self._theme))
        # 语言菜单（含子菜单）跟随当前风格刷新毛玻璃样式表
        if hasattr(self, "_lang_menu"):
            menu_glass.refresh_style(self._lang_menu, self._theme)
        self._refresh_icon("globe", "globe")
        self._refresh_icon("pin", "pin")
        self._refresh_icon("chevron", "chevron_down" if self._collapsed else "chevron_up")
        self._refresh_icon("menu", "menu")
        self._refresh_icon("close", "close")
        self._status.setStyleSheet(
            "color: %s;" % themes.status_color(self._theme, self._status_error)
        )
        self.update()

    def _refresh_icon(self, key: str, kind: str) -> None:
        """按当前主题重新生成某个图标按钮的图标。

        Args:
            key: 图标按钮键（globe / pin / chevron / menu / close）。
            kind: 图标类型，见 :func:`_paint_icon`。
        """
        button = self._icon_buttons.get(key)
        if button is not None:
            button.setIcon(_icon_for(kind, themes.icon_colors(self._theme)))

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
        self._lang_badge.setMinimumWidth(self._lang_badge.sizeHint().width())
        self._refresh_placeholders()
        self._sync_lang_menu()
        self._ensure_min_width()

    def _sync_lang_menu(self) -> None:
        """同步「语言 ▾」菜单的勾选状态到当前源语言 / 目标语言。"""
        source_lang, target_lang = self._lang_pair()
        for code, action in self._src_actions.items():
            action.setChecked(code == source_lang)
        for code, action in self._tgt_actions.items():
            action.setChecked(code == target_lang)

    def _on_lang_action_triggered(self, action: Any) -> None:
        """「语言 ▾」菜单项被点击：只改源语言或目标语言，另一侧保持不变。

        Args:
            action: 被触发的 QAction，data() 为语言代码。
        """
        code = str(action.data() or "")
        if code not in engines.LANGUAGES:
            return
        source_lang, target_lang = self._lang_pair()
        if action in self._src_actions.values():
            self.set_language_pair(code, target_lang)
        else:
            self.set_language_pair(source_lang, code)

    def set_language_pair(self, source_lang: str, target_lang: str) -> None:
        """切换翻译方向：写回配置、刷新徽标 / 占位 / 菜单勾选，输入非空立即重译。

        Args:
            source_lang: 源语言代码，例如 ``en``。
            target_lang: 目标语言代码，例如 ``zh-CN``。
        """
        old_source, old_target = self._lang_pair()
        if source_lang not in engines.LANGUAGES:
            source_lang = old_source
        if target_lang not in engines.LANGUAGES:
            target_lang = old_target
        if source_lang == target_lang:
            # 选到与另一侧相同的语言：自动对调，保证始终是一对有效方向
            if source_lang == old_target:
                source_lang, target_lang = old_target, old_source
            elif source_lang == old_source:
                source_lang, target_lang = old_target, old_source
            else:
                return
        if (source_lang, target_lang) == (old_source, old_target):
            self.refresh_lang_badge()
            return
        self._cfg["source_lang"] = source_lang
        self._cfg["target_lang"] = target_lang
        # 用户手动选了方向：不再跟随系统自动覆盖
        self._cfg["direction_auto"] = False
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
        self._input_placeholder_full = _placeholder_text(source_lang, target_lang)
        input_edit.setPlaceholderText(
            _fit_placeholder_text(input_edit, self._input_placeholder_full)
        )

    def _update_placeholder_fit(self, *_args: Any) -> None:
        """按当前输入区 / 预览区宽度刷新占位文案（窄窗自动省略，避免显示不全）。"""
        input_edit = getattr(self, "_input_edit", None)
        preview = getattr(self, "_preview", None)
        if input_edit is None or preview is None:
            return
        if self._input_placeholder_full:
            input_edit.setPlaceholderText(
                _fit_placeholder_text(input_edit, self._input_placeholder_full)
            )
        if self._preview_placeholder_full:
            preview.setPlaceholderText(
                _fit_placeholder_text(preview, self._preview_placeholder_full)
            )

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
        self._menu_btn.setToolTip(i18n.t("float.tip.menu"))
        self._collapse_btn.setToolTip(
            i18n.t("float.tip.expand") if self._collapsed else i18n.t("float.tip.collapse")
        )
        self._close_btn.setToolTip(i18n.t("float.tip.close"))
        self._hint_label.setText(i18n.t("float.hint"))
        for index in range(self._engine_combo.count()):
            key = str(self._engine_combo.itemData(index) or "")
            self._engine_combo.setItemText(index, _engine_item_text(key))
        self._lang_src_menu.setTitle(i18n.t("menu.src_lang"))
        self._lang_tgt_menu.setTitle(i18n.t("menu.tgt_lang"))
        for code, action in self._src_actions.items():
            action.setText(i18n.lang_name(code))
        for code, action in self._tgt_actions.items():
            action.setText(i18n.lang_name(code))
        self._preview_placeholder_full = i18n.t("float.placeholder.preview")
        self._engine_combo.setToolTip(i18n.t("float.tip.engine"))
        self.refresh_lang_badge()
        self._update_placeholder_fit()
        if not self._inflight and not self._translated_text:
            self._set_status(i18n.t("float.status.ready"))
        self._update_hint_visibility()

    def set_context_menu(self, menu: QMenu) -> None:
        """挂载与托盘共用的右键菜单（标题栏「菜单」按钮与窗口右键都用它）。

        Args:
            menu: 共享菜单实例。
        """
        self._context_menu = menu

    def _on_menu_clicked(self) -> None:
        """标题栏「菜单」按钮：在按钮下方弹出共用菜单（右对齐按钮右缘，超出屏幕时由 Qt 自动收回）。"""
        menu = self._context_menu
        if menu is None:
            return
        btn = self._menu_btn
        corner = btn.mapToGlobal(QPoint(btn.width(), btn.height() + 4))
        hint = menu.sizeHint()
        menu.popup(QPoint(corner.x() - hint.width(), corner.y()))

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
        if text == self._status_text and bool(error) == self._status_error:
            return
        self._status_text = text
        self._status_error = bool(error)
        self._status.setText(text)
        self._status.setStyleSheet("color: %s;" % themes.status_color(self._theme, bool(error)))
        self._update_hint_visibility()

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
        if result.text != self._translated_text:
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
        self._update_hint_visibility()
        # 子控件布局在 resizeEvent 之后才生效：下一轮事件循环再按新宽度适配占位文案
        self._update_placeholder_fit()
        QTimer.singleShot(0, self._update_placeholder_fit)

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
