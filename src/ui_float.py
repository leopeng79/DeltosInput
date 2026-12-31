"""DeltosInput浮窗（PySide6 实现，默认热键 F9）。

左侧输入原文、右侧实时显示译文；Enter 上屏并发送、Ctrl+Enter 仅上屏、
Shift+Enter 换行、Esc 取消。目标语言由 config["source_lang"/"target_lang"] 决定。

窗口形态（尽量不挡页面）：
- 默认只有「两行输入」的紧凑高度，随输入文字增减自动增高/回落（2~8 行，见 _fit_body）；
- 标题栏「收起 / 展开」：一键折叠成只剩标题栏的细条，再点还原；
- 标题栏「钉住」：勾选后始终置顶并锁定窗口位置 / 大小（不能再拖动或缩放）；
  不勾选时点到浏览器等窗口会自动退到后面，标题栏可拖动、边框可缩放；
- 拖动窗口边框 / 四角可自由调整大小（宽度会记进 config["window"]["width"]）；
- 标题栏「语言 ▾」：直接列出全部翻译方向（中文 ⇄ English / 日本語 / 韩语 / 马来语 / 菲律宾语），
  徽标「中文 ⇄ English」点击仍是快速反向；
- 标题栏「麦克风」：开始 / 结束语音输入（悬停显示热键），录音时按钮高亮并显示剩余时间倒计时；
- 标题栏「清空 / 恢复」：一键清空输入；恢复按输入顺序找回最近 10 条文本（清空、替换、发送、
  隐藏前都会自动存档，更早的记录去「历史记录」里找）；
- 钉住 / 收起展开等按钮只改变窗口形态，不会清空或改动已输入的文本。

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
    QTextCursor,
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
import history
import i18n
import menu_glass
import speech
import themes
import ui_emoji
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

#: 「恢复」按钮最多保留的最近输入文本条数
_RESTORE_LIMIT = 10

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
    """返回引擎下拉框中某项的显示文字（auto 用短名，自定义入口用提示文案，其余走 i18n）。

    Args:
        key: 引擎 key。

    Returns:
        显示文字。
    """
    if key == "auto":
        return i18n.t("float.engine.auto_short")
    if key == _CUSTOM_ENGINE_ITEM:
        return i18n.t("float.engine.custom_item")
    return engines.engine_label(key)


#: 引擎下拉框底部「＋ 自定义翻译引擎…」条目的 data 标记（不是真实引擎 key）
_CUSTOM_ENGINE_ITEM = "__custom_engine__"

#: 图标按钮尺寸与图标绘制尺寸（逻辑像素）
_ICON_BTN_SIZE = 26
_ICON_SIZE = 16


def _paint_icon(kind: str, color: str) -> QPixmap:
    """用 QPainter 画一个 16x16 线性图标（2x 超采样，高分屏清晰）。

    Args:
        kind: 图标类型：``globe``（语言）/ ``emoji``（表情）/ ``mic``（语音输入）/
            ``clear``（清空）/ ``restore``（恢复）/ ``pin``（钉住）/
            ``chevron_up``（收起）/ ``chevron_down``（展开）/ ``history``（历史记录）/
            ``menu``（菜单）/ ``close``（关闭）。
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
    elif kind == "emoji":
        # 笑脸：外圆 + 两只点状眼睛 + 上扬嘴角
        painter.drawEllipse(QRectF(1.8, 1.8, s - 3.6, s - 3.6))
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(5.3, 5.6, 1.9, 1.9))
        painter.drawEllipse(QRectF(8.8, 5.6, 1.9, 1.9))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawPolyline(
            [
                QPointF(4.9, 9.3),
                QPointF(6.4, 10.9),
                QPointF(8.0, 11.3),
                QPointF(9.6, 10.9),
                QPointF(11.1, 9.3),
            ]
        )
    elif kind == "history":
        # 历史记录：时钟（外圆 + 时针分针）
        painter.drawEllipse(QRectF(1.8, 1.8, s - 3.6, s - 3.6))
        painter.drawPolyline([QPointF(8.0, 4.2), QPointF(8.0, 8.2), QPointF(10.8, 9.8)])
    elif kind == "mic":
        # 麦克风：胶囊话筒 + U 形支架 + 底座
        painter.drawRoundedRect(QRectF(6.1, 2.0, 3.8, 7.6), 1.9, 1.9)
        painter.drawArc(QRectF(3.6, 5.2, 8.8, 7.0), 180 * 16, 180 * 16)
        painter.drawLine(QPointF(8.0, 12.2), QPointF(8.0, 14.2))
        painter.drawLine(QPointF(5.4, 14.2), QPointF(10.6, 14.2))
    elif kind == "clear":
        # 清空：退格键轮廓 + 中间叉号
        painter.drawPolyline(
            [
                QPointF(6.2, 3.6),
                QPointF(13.2, 3.6),
                QPointF(13.2, 12.4),
                QPointF(6.2, 12.4),
                QPointF(2.4, 8.0),
                QPointF(6.2, 3.6),
            ]
        )
        painter.drawLine(QPointF(8.2, 6.2), QPointF(11.2, 9.8))
        painter.drawLine(QPointF(11.2, 6.2), QPointF(8.2, 9.8))
    elif kind == "restore":
        # 恢复 / 撤销：向左回转的箭头
        path = QPainterPath()
        path.moveTo(12.6, 12.2)
        path.cubicTo(12.6, 8.0, 10.4, 6.4, 5.4, 6.4)
        painter.drawPath(path)
        painter.drawPolyline(
            [QPointF(8.6, 3.6), QPointF(5.2, 6.4), QPointF(8.6, 9.2)]
        )
    elif kind == "speaker":
        # 小喇叭：实心喇叭 + 两道声波弧线（即时翻译弹窗朗读按钮用）
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        body = QPainterPath()
        body.moveTo(2.2, 6.2)
        body.lineTo(4.6, 6.2)
        body.lineTo(7.8, 3.4)
        body.lineTo(7.8, 12.6)
        body.lineTo(4.6, 9.8)
        body.lineTo(2.2, 9.8)
        body.closeSubpath()
        painter.drawPath(body)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(pen)
        painter.drawArc(QRectF(7.0, 5.4, 4.6, 5.2), -55 * 16, 110 * 16)
        painter.drawArc(QRectF(7.4, 3.4, 7.2, 9.2), -50 * 16, 100 * 16)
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


class _VoiceBridge(QObject):
    """把语音识别线程的结果转投主线程。

    Signals:
        done: ``(generation, SpeechResult 或 None, 错误文案)``。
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
    """DeltosInput主浮窗（边写边译）。

    Args:
        cfg: 配置字典（与 main.py 共享同一对象，修改后会写回 config.json）。
        parent: 父窗口，浮窗通常为顶层窗口，传 None。

    Signals:
        history_requested: 点击标题栏「历史记录」按钮，请求打开历史记录对话框。
        custom_engine_requested: 在引擎下拉框底部选择「自定义翻译引擎…」，请求打开管理对话框。
        voice_setup_requested: 语音输入没有任何可用引擎时发出，请求打开「启用语音输入」引导。
        mic_error_occurred: 打开麦克风失败时发出（携带错误文案），请求显示麦克风检测引导。
    """

    history_requested = Signal()
    custom_engine_requested = Signal()
    voice_setup_requested = Signal()
    mic_error_occurred = Signal(str)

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
        # 最近输入文本（旧 → 新，最多 _RESTORE_LIMIT 条），供「恢复」按钮按输入顺序找回
        self._recent_texts: list = []
        self._restore_index: int = 0
        # 切换窗口标志（钉住）时 Qt 会先隐藏再显示窗口：期间禁止 hideEvent 清空输入
        self._suppress_hide_reset: bool = False

        self._bridge = _TranslateBridge(self)
        self._bridge.done.connect(self._on_translate_done)

        # 语音输入状态：idle（空闲）/ recording（录音中）/ recognizing（识别中）
        self._voice_state: str = "idle"
        self._recorder: Any = None
        self._voice_max_seconds: int = 0
        self._voice_generation: int = 0
        self._voice_auto_send: bool = False
        self._voice_bridge = _VoiceBridge(self)
        self._voice_bridge.done.connect(self._on_voice_done)
        self._voice_timer = QTimer(self)
        self._voice_timer.setInterval(100)
        self._voice_timer.timeout.connect(self._tick_voice)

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
        """按 ``_pinned`` 应用窗口标志：钉住 = 始终置顶并锁定位置；不钉住 = 普通层级（可被浏览器盖住）。

        Qt 的 ``setWindowFlags`` 会先把可见窗口隐藏再重新显示，从而触发 ``hideEvent``；
        这里用 ``_suppress_hide_reset`` 屏蔽隐藏时的内容清理，保证切换钉住不会清空输入文本。
        """
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self._pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self._suppress_hide_reset = True
        try:
            self.setWindowFlags(flags)
            if was_visible:
                self.show()
                self.raise_()
                self.activateWindow()
                edit = getattr(self, "_input_edit", None)
                if edit is not None:
                    edit.setFocus()
        finally:
            self._suppress_hide_reset = False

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
        for code in engines.LANGUAGE_MENU_ORDER:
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

        # Emoji 表情：笑脸图标按钮，点开表情面板，点击表情插入输入框光标处
        self._emoji_btn = _make_icon_button(card, "emoji", i18n.t("float.tip.emoji"), colors)
        self._icon_buttons["emoji"] = self._emoji_btn
        self._emoji_panel = ui_emoji.EmojiPanel(self._theme, self)
        self._emoji_panel.emoji_chosen.connect(self._insert_emoji)
        self._emoji_btn.clicked.connect(self._on_emoji_clicked)

        # 语音输入：小麦克风图标按钮（悬停显示「语音输入（F10）」），录音时高亮并显示倒计时
        self._voice_btn = _make_icon_button(
            card, "mic", self._voice_tooltip(), colors, checkable=True
        )
        self._icon_buttons["voice"] = self._voice_btn
        self._voice_btn.clicked.connect(self._on_voice_clicked)
        self._voice_countdown = QLabel("", card)
        self._voice_countdown.setObjectName("voiceCountdown")
        self._voice_countdown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._voice_countdown.setToolTip(i18n.t("voice.countdown.tip", remaining="", max=""))
        self._voice_countdown.setVisible(False)

        # 清空：退格图标，一键清空输入区（清空前自动存档，可用「恢复」找回）
        self._clear_btn = _make_icon_button(card, "clear", i18n.t("float.tip.clear"), colors)
        self._icon_buttons["clear"] = self._clear_btn
        self._clear_btn.clicked.connect(self.clear_input)

        # 恢复：撤销箭头图标，按输入顺序恢复最近 10 条文本
        self._restore_btn = _make_icon_button(
            card, "restore", i18n.t("float.tip.restore_empty"), colors
        )
        self._icon_buttons["restore"] = self._restore_btn
        self._restore_btn.clicked.connect(self.restore_recent)

        # 钉住（始终置顶 + 锁定位置 / 大小）：图钉图标，勾选后变蓝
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
        self._update_pin_tooltip()

        # 收起 / 展开（折叠成只剩标题栏的细条）：上下箭头图标
        self._collapse_btn = _make_icon_button(
            card, "chevron_up", i18n.t("float.tip.collapse"), colors
        )
        self._icon_buttons["chevron"] = self._collapse_btn
        self._collapse_btn.clicked.connect(self._on_collapse_clicked)

        self._engine_combo = QComboBox(card)
        # 底部「＋ 自定义翻译引擎…」入口文字较长：不让它撑大闭合状态下的 sizeHint，
        # 实际宽度由 _ensure_min_width 按当前最长引擎名单独计算。
        self._engine_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self._engine_combo.setMinimumContentsLength(4)
        current_engine = str(self._cfg.get("engine", "auto") or "auto")
        self._populate_engine_combo(current_engine)
        self._engine_combo.currentIndexChanged.connect(self._on_engine_changed)
        self._engine_combo.setToolTip(i18n.t("float.tip.engine"))
        # 引擎名较长（含自定义引擎）时不压缩，由 _ensure_min_width 负责加宽窗口
        self._engine_combo.setSizePolicy(
            QSizePolicy.Policy.Fixed, self._engine_combo.sizePolicy().verticalPolicy()
        )

        self._close_btn = _make_icon_button(card, "close", i18n.t("float.tip.close"), colors)
        self._icon_buttons["close"] = self._close_btn
        self._close_btn.clicked.connect(self._on_cancel)

        # 历史记录：时钟图标按钮，点开历史记录对话框（由主程序弹出）
        self._history_btn = _make_icon_button(card, "history", i18n.t("float.tip.history"), colors)
        self._icon_buttons["history"] = self._history_btn
        self._history_btn.clicked.connect(self.history_requested.emit)

        # 菜单：三条横线图标，点开与托盘共用的菜单（常用操作 / 翻译设置 / 快捷键…）
        self._menu_btn = _make_icon_button(card, "menu", i18n.t("float.tip.menu"), colors)
        self._icon_buttons["menu"] = self._menu_btn
        self._menu_btn.clicked.connect(self._on_menu_clicked)

        title_bar.addWidget(self._title_label)
        title_bar.addWidget(self._lang_badge)
        title_bar.addWidget(self._lang_btn)
        title_bar.addWidget(self._emoji_btn)
        title_bar.addWidget(self._voice_btn)
        title_bar.addWidget(self._voice_countdown)
        title_bar.addWidget(self._clear_btn)
        title_bar.addWidget(self._restore_btn)
        title_bar.addStretch(1)
        title_bar.addWidget(self._engine_combo)
        title_bar.addWidget(self._history_btn)
        title_bar.addWidget(self._pin_btn)
        title_bar.addWidget(self._collapse_btn)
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

    def _doc_height(self, edit: Any, fallback_width: int) -> int:
        """按控件当前视口宽度计算其文档排版后的像素高度（用于行数自适应）。

        Args:
            edit: 文本控件（QTextEdit / QTextBrowser）。
            fallback_width: 尚未完成首次布局时的估算可用宽度。

        Returns:
            文档高度（像素，向上取整）。
        """
        doc = edit.document()
        tw = edit.viewport().width()
        if tw < 80:
            # 尚未完成首次布局：按窗口宽度估算单栏可用宽度
            tw = max(120, (self.width() - 2 * _RESIZE_MARGIN - 28 - 4) // 2 - 18)
        doc.setTextWidth(tw)
        return int(math.ceil(doc.size().height()))

    def _fit_body(self) -> None:
        """按输入与译文两边的内容行数调整主体高度（2~8 行），并让窗口高度随之伸缩。

        输入框与译文预览区各自按自己的文档高度计算所需行数，取两者较大值；
        两边都额外保留一行空余（避免文字贴着底边），所以「1 行文字」也占 2 行高度。

        - 普通模式：行数增减都会实时跟随（增高 / 回落）；
        - 用户手动拖过高度后（``_manual_height``）：只增高不回落，直到下次 ``activate`` 复位。
        """
        if self._collapsed or self._body is None or self._input_edit is None:
            return
        line_h = max(12, self._input_edit.fontMetrics().lineSpacing())
        min_body = self._min_body_height()
        max_body = self._max_body_height()
        # 输入侧：文档高度 + 控件内边距 + 一行空余
        in_doc_h = self._doc_height(self._input_edit, 0)
        in_need = in_doc_h + _EDIT_CHROME + line_h
        # 译文侧：QTextBrowser 与输入框共用同一套 QSS（padding / border 一致）
        out_doc_h = 0
        if self._preview is not None:
            out_doc_h = self._doc_height(self._preview, 0)
        out_need = out_doc_h + _EDIT_CHROME + line_h if out_doc_h > 0 else 0
        content_body = max(min_body, min(max(in_need, out_need), max_body))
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
        # 引擎下拉框按当前最长引擎名定宽（自定义引擎名可能很长）；
        # 底部「＋ 自定义翻译引擎…」入口不计入宽度，避免闭合状态下拉框被撑得过宽。
        metrics = QFontMetrics(self._engine_combo.font())
        widest = 0
        for index in range(self._engine_combo.count()):
            key = str(self._engine_combo.itemData(index) or "")
            if key == _CUSTOM_ENGINE_ITEM:
                continue
            widest = max(widest, metrics.horizontalAdvance(_engine_item_text(key)))
        self._engine_combo.setMinimumWidth(max(64, widest + 44))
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
        """钉住开关：始终置顶 + 锁定窗口位置与大小（不能再拖动或缩放）。

        切换时不会清空已输入的文本（``_apply_window_flags`` 会屏蔽 Qt 重设窗口标志时的隐藏事件）。

        Args:
            pinned: True 置顶并锁定位置；False 允许被其他窗口盖住、可拖动与缩放。
        """
        pinned = bool(pinned)
        self._pin_btn.setChecked(pinned)
        if pinned == self._pinned:
            self._update_pin_tooltip()
            return
        self._pinned = pinned
        # 钉住时立即结束进行中的拖动 / 缩放
        self._drag_offset = None
        self._resize_edges = 0
        window_cfg = self._cfg.get("window")
        if not isinstance(window_cfg, dict):
            window_cfg = {}
            self._cfg["window"] = window_cfg
        window_cfg["pinned"] = pinned
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次切换
            pass
        self._update_pin_tooltip()
        self._apply_window_flags()

    def _update_pin_tooltip(self) -> None:
        """按当前钉住状态刷新图钉按钮的悬停提示。"""
        button = getattr(self, "_pin_btn", None)
        if button is None:
            return
        button.setToolTip(
            i18n.t("float.tip.pinned") if self._pinned else i18n.t("float.tip.pin")
        )

    def is_pinned(self) -> bool:
        """当前是否钉住（置顶并锁定位置与大小）。

        Returns:
            钉住返回 True。
        """
        return self._pinned

    def target_window(self) -> int:
        """返回上屏目标窗口句柄（最近一次 activate 时记录的前台窗口）。

        Returns:
            目标窗口 HWND；未知时为 0。
        """
        return self._target_hwnd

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
        if self._pinned:
            # 钉住 = 锁定位置与大小：不响应边框 / 四角缩放
            return 0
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
        """清空内容（当前文本自动存入「恢复」栈）、复位为紧凑高度、定位到鼠标附近并显示浮窗。

        Args:
            target_hwnd: 上屏时要恢复焦点的目标窗口句柄。
        """
        if self._voice_state != "idle":
            self.cancel_voice()
        self._target_hwnd = int(target_hwnd or 0)
        self._manual_height = False
        if self._collapsed:
            self.set_collapsed(False)

        self._reset_content(remember=True)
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
        self._refresh_icon("emoji", "emoji")
        self._refresh_icon("voice", "mic")
        self._refresh_icon("clear", "clear")
        self._refresh_icon("restore", "restore")
        self._refresh_icon("pin", "pin")
        self._refresh_icon("chevron", "chevron_down" if self._collapsed else "chevron_up")
        self._refresh_icon("history", "history")
        self._refresh_icon("menu", "menu")
        self._refresh_icon("close", "close")
        # 倒计时徽标宽度按当前字体固定为「00:00」宽，避免每秒跳动导致标题栏抖动
        if hasattr(self, "_voice_countdown"):
            metrics = QFontMetrics(self._voice_countdown.font())
            self._voice_countdown.setFixedWidth(metrics.horizontalAdvance("00:00") + 14)
        if hasattr(self, "_emoji_panel"):
            self._emoji_panel.apply_theme(self._theme)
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
        self._apply_text_direction()
        self._sync_lang_menu()
        self._ensure_min_width()

    def _apply_text_direction(self) -> None:
        """按当前翻译方向设置输入框 / 预览区对齐：阿拉伯语等 RTL 语言右对齐，其余左对齐。"""
        input_edit = getattr(self, "_input_edit", None)
        preview = getattr(self, "_preview", None)
        if input_edit is None or preview is None:
            return
        source_lang, target_lang = self._lang_pair()
        self._set_edit_alignment(
            input_edit,
            Qt.AlignmentFlag.AlignRight if engines.is_rtl(source_lang) else Qt.AlignmentFlag.AlignLeft,
        )
        self._set_edit_alignment(
            preview,
            Qt.AlignmentFlag.AlignRight if engines.is_rtl(target_lang) else Qt.AlignmentFlag.AlignLeft,
        )

    @staticmethod
    def _set_edit_alignment(edit: Any, alignment: Any) -> None:
        """设置文本对齐，同时屏蔽信号（setAlignment 会触发 textChanged 导致重复翻译）。

        Args:
            edit: QPlainTextEdit 实例。
            alignment: Qt 对齐标志。
        """
        blocked = edit.blockSignals(True)
        try:
            edit.setAlignment(alignment)
        finally:
            edit.blockSignals(blocked)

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
        self._emoji_btn.setToolTip(i18n.t("float.tip.emoji"))
        self._voice_btn.setToolTip(self._voice_tooltip())
        self._voice_countdown.setToolTip(i18n.t("voice.countdown.tip", remaining="", max=""))
        self._clear_btn.setToolTip(i18n.t("float.tip.clear"))
        self._update_pin_tooltip()
        self._update_restore_tooltip()
        self._history_btn.setToolTip(i18n.t("float.tip.history"))
        self._menu_btn.setToolTip(i18n.t("float.tip.menu"))
        self._collapse_btn.setToolTip(
            i18n.t("float.tip.expand") if self._collapsed else i18n.t("float.tip.collapse")
        )
        self._close_btn.setToolTip(i18n.t("float.tip.close"))
        if self._voice_state == "recording":
            self._hint_label.setText(i18n.t("voice.hint", key=self._voice_hotkey_label()))
        else:
            self._hint_label.setText(i18n.t("float.hint"))
        self._populate_engine_combo(self._current_engine_key())
        self._lang_src_menu.setTitle(i18n.t("menu.src_lang"))
        self._lang_tgt_menu.setTitle(i18n.t("menu.tgt_lang"))
        for code, action in self._src_actions.items():
            action.setText(i18n.lang_name(code))
        for code, action in self._tgt_actions.items():
            action.setText(i18n.lang_name(code))
        self._preview_placeholder_full = i18n.t("float.placeholder.preview")
        self._engine_combo.setToolTip(i18n.t("float.tip.engine"))
        if hasattr(self, "_emoji_panel"):
            self._emoji_panel.retranslate()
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

    def _on_emoji_clicked(self) -> None:
        """标题栏 Emoji 按钮：在按钮下方弹出 / 收起表情面板。"""
        panel = self._emoji_panel
        if panel.isVisible():
            panel.hide()
            return
        panel.retranslate()
        panel.apply_theme(self._theme)
        panel.show_under(self._emoji_btn)

    def _insert_emoji(self, emoji: str) -> None:
        """把选中的表情插入输入框光标处（插入后触发翻译防抖）。

        Args:
            emoji: 单个 emoji 字符串。
        """
        if not emoji:
            return
        cursor = self._input_edit.textCursor()
        cursor.insertText(emoji)
        self._input_edit.setTextCursor(cursor)
        self._input_edit.setFocus()

    def recall_history(self, entry: Dict[str, Any]) -> None:
        """把一条历史记录重新填入浮窗：必要时切换语言方向，并立即重新翻译。

        Args:
            entry: 历史记录字典（见 :mod:`history`），至少包含 ``text`` / ``src`` / ``tgt``。
        """
        text = str(entry.get("text", "") or "")
        if not text.strip():
            return
        existing = self._input_edit.toPlainText()
        if existing.strip() and existing != text:
            self._remember_text(existing)
        src = str(entry.get("src", "") or "")
        tgt = str(entry.get("tgt", "") or "")
        if (
            src in engines.LANGUAGES
            and tgt in engines.LANGUAGES
            and src != tgt
            and (src, tgt) != self._lang_pair()
        ):
            self.set_language_pair(src, tgt)
        self._debounce.stop()
        self._input_edit.setPlainText(text)
        self._move_cursor_to_end()
        self._fit_body()
        self._debounce.stop()
        self._start_translate(text)

    # -- 清空 / 恢复（最近文本栈） ------------------------------------------
    def _reset_content(self, remember: bool = True) -> None:
        """清空输入框、预览与在途翻译；``remember`` 为 True 时先把当前文本存入恢复栈。

        Args:
            remember: 是否把清空前的输入文本记入「恢复」栈。
        """
        text = self._input_edit.toPlainText()
        if remember and text.strip():
            self._remember_text(text)
        self._generation += 1
        self._debounce.stop()
        self._inflight = False
        self._translated_text = ""
        self._voice_auto_send = False
        self._input_edit.blockSignals(True)
        self._input_edit.clear()
        self._input_edit.blockSignals(False)
        self._preview.clear()
        self._fit_body()

    def _remember_text(self, text: str) -> None:
        """把一段输入文本存入恢复栈（去重置顶，最多保留最近 ``_RESTORE_LIMIT`` 条）。

        Args:
            text: 输入框里的原始文本。
        """
        if not text or not text.strip():
            return
        if text in self._recent_texts:
            self._recent_texts.remove(text)
        self._recent_texts.append(text)
        if len(self._recent_texts) > _RESTORE_LIMIT:
            del self._recent_texts[: len(self._recent_texts) - _RESTORE_LIMIT]
        self._restore_index = len(self._recent_texts)
        self._update_restore_tooltip()

    def _move_cursor_to_end(self) -> None:
        """把输入框光标移到文本末尾（恢复 / 历史回填 / 语音识别后继续输入）。"""
        cursor = self._input_edit.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self._input_edit.setTextCursor(cursor)

    def recent_texts(self) -> list:
        """返回「恢复」栈中的文本（旧 → 新）。"""
        return list(self._recent_texts)

    def clear_input(self) -> bool:
        """「清空」按钮：清空输入区与预览，清空前的文本自动存入恢复栈。

        Returns:
            确实清空了文本返回 True；输入框本来就是空的返回 False。
        """
        text = self._input_edit.toPlainText()
        if not text:
            return False
        self._remember_text(text)
        self._reset_content(remember=False)
        self._fit_body()
        self._set_status(i18n.t("float.status.cleared"))
        self._input_edit.setFocus()
        return True

    def restore_recent(self) -> bool:
        """「恢复」按钮：按输入顺序恢复最近 10 条文本中的上一条（可连续点击循环）。

        当前输入若不在恢复栈中会先存档，保证来回切换不丢内容；栈空时状态栏提示去
        「历史记录」查看更早的记录。

        Returns:
            恢复成功返回 True；没有可恢复文本返回 False。
        """
        if not self._recent_texts:
            self._set_status(i18n.t("float.status.restore_empty"))
            return False
        current = self._input_edit.toPlainText()
        if current.strip() and current not in self._recent_texts:
            self._remember_text(current)
            # 当前文本刚作为最新一条入栈，从它前面一条开始恢复
            self._restore_index = len(self._recent_texts) - 1
        if self._restore_index > len(self._recent_texts):
            self._restore_index = len(self._recent_texts)
        if self._restore_index <= 0:
            self._restore_index = len(self._recent_texts)
        self._restore_index -= 1
        target = self._recent_texts[self._restore_index]
        # 跳过与当前完全相同的条目（最多绕一圈）
        for _ in range(len(self._recent_texts)):
            if target != current:
                break
            if self._restore_index == 0:
                self._restore_index = len(self._recent_texts)
            self._restore_index -= 1
            target = self._recent_texts[self._restore_index]
        self._debounce.stop()
        self._input_edit.blockSignals(True)
        self._input_edit.setPlainText(target)
        self._input_edit.blockSignals(False)
        self._move_cursor_to_end()
        self._fit_body()
        self._update_restore_tooltip()
        self._set_status(i18n.t("float.status.restored"))
        if target.strip():
            self._start_translate(target)
        else:
            self._preview.clear()
        self._input_edit.setFocus()
        return True

    def _update_restore_tooltip(self) -> None:
        """按恢复栈当前条数刷新「恢复」按钮的悬停提示。"""
        button = getattr(self, "_restore_btn", None)
        if button is None:
            return
        count = len(self._recent_texts)
        if count:
            button.setToolTip(i18n.t("float.tip.restore_count", n=count))
        else:
            button.setToolTip(i18n.t("float.tip.restore_empty"))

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
            self._fit_body()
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
            self._apply_text_direction()
            self._fit_body()
            self._set_status(i18n.t("float.status.same_lang"))
            if self._voice_auto_send:
                # 语音输入且源/目标语言相同：无需翻译，直接按自动发送设置上屏
                self._voice_auto_send = False
                if text.strip():
                    self._send_to_screen(text, True)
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
            self._apply_text_direction()
            self._fit_body()
        self._set_status(
            "%s · %.1fs" % (result.engine_label, result.elapsed_ms / 1000.0)
        )
        self._record_history(result)
        if self._voice_auto_send:
            # 语音输入流程：识别文本翻译完成后按「自动发送」设置直接上屏（并回车）
            self._voice_auto_send = False
            if result.text.strip():
                self._send_to_screen(result.text, True)

    def _record_history(self, result: engines.TranslateResult) -> None:
        """把本次成功翻译写入历史记录（失败不影响界面）。

        Args:
            result: 翻译结果。
        """
        text = self._input_edit.toPlainText()
        if not text.strip() or not result.text.strip():
            return
        source_lang, target_lang = self._lang_pair()
        try:
            history.record(text, result.text, source_lang, target_lang, result.engine_key)
        except Exception:  # noqa: BLE001 - 历史记录失败不能影响翻译展示
            pass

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
            self._voice_auto_send = False
            self._preview.clear()
            self._fit_body()
            self._set_status(i18n.t("float.status.failed", error=error), error=True)
            return
        self._show_result(result)  # type: ignore[arg-type]

    def _populate_engine_combo(self, select_key: Optional[str] = None) -> None:
        """重建引擎下拉框：全部引擎（按注册顺序）+ 分隔线 + 底部「自定义翻译引擎…」入口。

        Args:
            select_key: 需要选中的引擎 key；不在列表里时回退到 ``auto``。
        """
        combo = self._engine_combo
        combo.blockSignals(True)
        try:
            combo.clear()
            for key in engines.ENGINE_LABELS:
                combo.addItem(_engine_item_text(key), key)
            combo.insertSeparator(combo.count())
            combo.addItem(_engine_item_text(_CUSTOM_ENGINE_ITEM), _CUSTOM_ENGINE_ITEM)
            target = str(select_key or "auto")
            index = combo.findData(target)
            if index < 0:
                index = combo.findData("auto")
            if index < 0 and combo.count() > 0:
                index = 0
            combo.setCurrentIndex(index)
        finally:
            combo.blockSignals(False)

    def refresh_engines(self, select_key: Optional[str] = None) -> None:
        """自定义引擎增删改后刷新下拉框（主程序调用），必要时同步当前引擎并重译。

        Args:
            select_key: 要选中的引擎 key；None 时保留当前选中项（若已不存在则回退 auto）。
        """
        current = str(select_key or self._current_engine_key() or "auto")
        if current != "auto" and current not in engines.ENGINES:
            current = "auto"
        self._populate_engine_combo(current)
        self._ensure_min_width()
        self._fit_body()

    def _on_engine_changed(self, _index: int) -> None:
        """引擎下拉切换：写回配置并用新引擎重译当前文本。

        选中底部「＋ 自定义翻译引擎…」时恢复原引擎并发出信号，由主程序打开管理对话框。

        Args:
            _index: 下拉框新索引（未使用）。
        """
        engine_key = self._current_engine_key()
        if engine_key == _CUSTOM_ENGINE_ITEM:
            self._populate_engine_combo(str(self._cfg.get("engine", "auto") or "auto"))
            self.custom_engine_requested.emit()
            return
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
        if self._voice_state == "recording":
            return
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
        """Esc / 关闭按钮：取消在途请求（含语音录音 / 识别）并隐藏浮窗。"""
        if self._voice_state != "idle":
            self.cancel_voice()
        self._generation += 1
        self._debounce.stop()
        self.hide()
        self._set_status(i18n.t("float.status.ready"))

    # -- 语音输入 ---------------------------------------------------------
    def voice_state(self) -> str:
        """当前语音输入状态：``idle``（空闲）/ ``recording``（录音中）/ ``recognizing``（识别中）。"""
        return self._voice_state

    def _voice_engine_preferred(self) -> str:
        """读取配置里的首选语音引擎（auto 或具体 key）。"""
        speech_cfg = self._cfg.get("speech")
        if isinstance(speech_cfg, dict):
            return str(speech_cfg.get("engine", "auto") or "auto")
        return "auto"

    def _voice_hotkey_label(self) -> str:
        """读取配置里的语音输入热键（用于状态栏提示）。"""
        return str(self._cfg.get("voice_hotkey", "F10") or "F10")

    def _voice_tooltip(self) -> str:
        """麦克风按钮的悬停提示（空闲显示「语音输入（F10）」，录音中显示「结束录音并识别（F10）」）。"""
        key = self._voice_hotkey_label()
        if self._voice_state == "recording":
            return i18n.t("float.tip.voice_stop", key=key)
        return i18n.t("float.tip.voice", key=key)

    def _sync_voice_button(self) -> None:
        """按当前语音状态同步麦克风按钮的高亮（录音中为勾选态）与悬停提示。"""
        button = getattr(self, "_voice_btn", None)
        if button is None:
            return
        blocked = button.blockSignals(True)
        try:
            button.setChecked(self._voice_state == "recording")
        finally:
            button.blockSignals(blocked)
        button.setToolTip(self._voice_tooltip())

    def _on_voice_clicked(self) -> None:
        """标题栏麦克风按钮：空闲时开始录音，录音中结束并识别（识别中忽略）。"""
        if self._voice_state == "recognizing":
            self._sync_voice_button()
            return
        self.toggle_voice(0)
        self._sync_voice_button()

    def _show_voice_countdown(self, remaining: int, max_seconds: int) -> None:
        """在麦克风旁显示剩余时间倒计时徽标（录音中）。

        Args:
            remaining: 剩余秒数。
            max_seconds: 最长录音秒数（用于悬停提示）。
        """
        label = getattr(self, "_voice_countdown", None)
        if label is None:
            return
        was_visible = label.isVisible()
        label.setText(self._fmt_seconds(remaining))
        label.setToolTip(
            i18n.t(
                "voice.countdown.tip",
                remaining=self._fmt_seconds(remaining),
                max=self._fmt_seconds(max_seconds),
            )
        )
        if not was_visible:
            label.setVisible(True)
            self._ensure_min_width()

    def _hide_voice_countdown(self) -> None:
        """隐藏麦克风旁的倒计时徽标（停止录音 / 取消 / 识别完成）。"""
        label = getattr(self, "_voice_countdown", None)
        if label is None or not label.isVisible():
            return
        label.setVisible(False)
        self._ensure_min_width()

    @staticmethod
    def _merge_dictation(existing: str, recognized: str) -> str:
        """把语音识别文本接到已有输入后面（已有内容时追加，不覆盖用户已输入的文字）。

        Args:
            existing: 输入框原有文本。
            recognized: 本次识别出的文本。

        Returns:
            合并后的文本（中英文混排时在需要处补一个空格）。
        """
        if not existing.strip():
            return recognized
        if not recognized:
            return existing
        last = existing[-1]
        first = recognized[0]
        if last.isalnum() and first.isalnum() and (last.isascii() or first.isascii()):
            return existing + " " + recognized
        return existing + recognized

    @staticmethod
    def _fmt_seconds(seconds: float) -> str:
        """把秒数格式化为 ``m:ss``。"""
        total = max(0, int(seconds))
        return "%d:%02d" % (total // 60, total % 60)

    def toggle_voice(self, target_hwnd: int = 0) -> None:
        """语音输入热键 / 菜单：空闲时开始录音，录音中再按一次结束并识别，识别中忽略。

        Args:
            target_hwnd: 开始录音时的前台窗口句柄（识别完成后把译文上屏到该窗口）。
        """
        if self._voice_state == "idle":
            self.start_voice(target_hwnd)
        elif self._voice_state == "recording":
            self.stop_voice()

    def start_voice(self, target_hwnd: int = 0) -> bool:
        """开始语音输入：显示浮窗并录音；最长录音秒数由语音引擎的 ``max_seconds`` 决定。

        Args:
            target_hwnd: 上屏目标窗口句柄。

        Returns:
            成功开始录音返回 True；未配置语音引擎或麦克风不可用返回 False（状态栏给出原因）。
        """
        if self._voice_state != "idle":
            return False
        preferred = self._voice_engine_preferred()
        max_seconds = speech.max_record_seconds(preferred)
        if max_seconds <= 0:
            if not self.isVisible():
                self.activate(target_hwnd)
            self._set_status(i18n.t("voice.err.not_configured"), error=True)
            self.voice_setup_requested.emit()
            return False
        if not self.isVisible() or target_hwnd:
            self.activate(target_hwnd)
        elif self._collapsed:
            self.set_collapsed(False)
        recorder = speech.AudioRecorder()
        try:
            recorder.start(max_seconds=max_seconds)
        except speech.SpeechError as exc:
            self._set_status(str(exc), error=True)
            self.mic_error_occurred.emit(str(exc))
            return False
        self._recorder = recorder
        self._voice_max_seconds = int(max_seconds)
        self._voice_state = "recording"
        self._voice_auto_send = False
        self._hint_label.setText(i18n.t("voice.hint", key=self._voice_hotkey_label()))
        self._sync_voice_button()
        self._voice_timer.start()
        self._tick_voice()
        return True

    def _tick_voice(self) -> None:
        """录音计时刷新：显示剩余时间倒计时；达到语音引擎上限时自动结束并识别。"""
        if self._voice_state != "recording" or self._recorder is None:
            self._voice_timer.stop()
            return
        elapsed = float(self._recorder.elapsed())
        max_seconds = max(1, self._voice_max_seconds)
        if elapsed >= max_seconds:
            self.stop_voice()
            return
        remaining = max(0, int(math.ceil(max_seconds - elapsed - 1e-9)))
        self._show_voice_countdown(remaining, max_seconds)
        self._set_status(
            i18n.t(
                "voice.status.recording",
                remaining=self._fmt_seconds(remaining),
                max=self._fmt_seconds(max_seconds),
                key=self._voice_hotkey_label(),
            )
        )

    def stop_voice(self) -> None:
        """结束录音并把 WAV 交给语音引擎识别（在全局线程池执行，结果回主线程）。"""
        if self._voice_state != "recording":
            return
        self._voice_timer.stop()
        self._hide_voice_countdown()
        recorder = self._recorder
        self._recorder = None
        self._voice_state = "idle"
        self._sync_voice_button()
        wav = b""
        if recorder is not None:
            try:
                wav = recorder.stop()
            except Exception as exc:  # noqa: BLE001 - 录音收尾失败要给出提示
                self._restore_hint()
                self._set_status(str(exc) or exc.__class__.__name__, error=True)
                return
        self._restore_hint()
        if not wav or len(wav) <= 44:
            self._set_status(i18n.t("voice.err.no_audio"), error=True)
            return
        self._voice_state = "recognizing"
        self._voice_generation += 1
        generation = self._voice_generation
        self._set_status(i18n.t("voice.status.recognizing"))
        source_lang, _target_lang = self._lang_pair()
        language = speech.language_for(source_lang)
        preferred = self._voice_engine_preferred()
        QThreadPool.globalInstance().start(
            PoolTask(lambda: self._voice_worker(generation, wav, preferred, language))
        )

    def _voice_worker(self, generation: int, wav: bytes, preferred: str, language: str) -> None:
        """线程池任务：调用语音识别并把结果投递回主线程。"""
        if generation != self._voice_generation:
            return
        try:
            result = speech.transcribe(wav, preferred, language)
        except Exception as exc:  # noqa: BLE001 - 识别失败要在状态栏反馈
            self._voice_bridge.done.emit(generation, None, str(exc) or exc.__class__.__name__)
            return
        self._voice_bridge.done.emit(generation, result, "")

    def _on_voice_done(self, generation: int, result: object, error: str) -> None:
        """主线程：处理语音识别结果 → 填入输入框 → 立即翻译（自动发送开启时上屏）。"""
        if generation != self._voice_generation:
            return
        if self._voice_state != "recognizing":
            return
        self._voice_state = "idle"
        self._hide_voice_countdown()
        self._sync_voice_button()
        if error:
            self._set_status(error, error=True)
            return
        text = str(getattr(result, "text", "") or "").strip()
        if not text:
            self._set_status(i18n.t("voice.err.empty"), error=True)
            return
        # 已有输入（例如先打字再点麦克风）时不覆盖：把识别结果追加在后面
        existing = self._input_edit.toPlainText()
        if existing.strip():
            self._remember_text(existing)
        combined = self._merge_dictation(existing, text)
        self._debounce.stop()
        self._input_edit.setPlainText(combined)
        self._move_cursor_to_end()
        self._fit_body()
        self._debounce.stop()
        self._voice_auto_send = bool(self._cfg.get("auto_send", True))
        self._start_translate(combined)

    def cancel_voice(self) -> None:
        """取消进行中的语音输入（录音丢弃 / 识别结果作废），状态复位为就绪。"""
        self._voice_timer.stop()
        if self._voice_state == "recording":
            recorder = self._recorder
            self._recorder = None
            if recorder is not None:
                try:
                    recorder.cancel()
                except Exception:  # noqa: BLE001 - 取消失败不影响状态复位
                    pass
        elif self._voice_state == "recognizing":
            self._voice_generation += 1
        self._voice_state = "idle"
        self._voice_auto_send = False
        self._hide_voice_countdown()
        self._sync_voice_button()
        self._restore_hint()
        self._set_status(i18n.t("float.status.ready"))

    def _restore_hint(self) -> None:
        """把底部提示恢复为常规文案。"""
        self._hint_label.setText(i18n.t("float.hint"))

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
            if not self._pinned:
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
        """隐藏时停掉防抖计时器、作废在途结果并把当前文本存入恢复栈后清空（省内存）。

        切换窗口标志（钉住）时 Qt 会先隐藏再显示窗口：``_suppress_hide_reset`` 为 True
        时跳过清理，保证输入文本不受影响。

        Args:
            event: 隐藏事件。
        """
        if self._suppress_hide_reset:
            super().hideEvent(event)
            return
        if self._voice_state != "idle":
            self.cancel_voice()
        self._reset_content(remember=True)
        super().hideEvent(event)
