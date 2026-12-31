"""DeltosInput —— 应用入口。

职责：
- 单实例校验（CreateMutexW）
- 产品图标加载（assets/deltos.ico，缺失时现场绘制）
- 托盘图标与右键菜单（与浮窗共用同一份菜单）
- 全局热键线程（默认 F9 浮窗 / F8 即时翻译开关 / F10 语音，均为单键，注册失败时自动回退）
- 热键线程 -> Qt 主线程的信号桥
- 即时翻译流程的调度（鼠标悬停取词 / 划选松手翻译 / 朗读 / 女声男声切换 / 屏幕中央提示）
- 菜单项：翻译语言（双向） / 引擎 / 自动发送 / 开机自启动（启动文件夹快捷方式） / 帮助 / 配置 / 关于

绿色软件原则：本程序不写任何注册表项；配置写在程序同目录的 config.json；
开机自启动通过在「启动」文件夹创建快捷方式实现（见 autostart.py）。

用法：
    python main.py            # 正常运行
    python main.py --check    # 离屏自检：构造全部 UI 对象后退出 0
    set CC_CHECK_TRANSLATE=1  # 配合 --check：额外真实联网翻译一句（zh -> ms）
"""

from __future__ import annotations

import os
import sys

# --check 自检模式需要在导入 PySide6 / 创建 QApplication 之前切换到离屏平台
if "--check" in sys.argv:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import ctypes
from ctypes import wintypes
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, QPoint, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFont,
    QGuiApplication,
    QIcon,
    QPainter,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)

import autostart
import config
import dictionary
import engines
import history
import hotkey
import i18n
import menu_glass
import shortcut
import speech
import themes
import ui_engines
import ui_float
import ui_speech
import win_input
import win_mouse
import win_uia
from hotkey import HotkeyThread
from ui_float import FloatWindow, PoolTask, configure_pool
from ui_history import HistoryDialog
from ui_hotkeys import HotkeyDialog
from ui_popup import PopupWindow
from ui_toast import ToastWindow
from win_mouse import MouseWatcher

# ---------------------------------------------------------------------------
# 产品信息
# ---------------------------------------------------------------------------
APP_NAME = "DeltosInput"
APP_VERSION = engines.APP_VERSION
APP_TITLE = "DeltosInput · 边写边译"

MUTEX_NAME = "Global\\DeltosInput_SingleInstance"
ERROR_ALREADY_EXISTS = 183

def _icon_dirs() -> List[str]:
    """按优先级列出图标资源目录（兼容源码运行与 PyInstaller 打包）。

    Returns:
        候选目录列表，顺序为：
        1. PyInstaller 解包目录 ``sys._MEIPASS/assets``（onedir 下即 ``_internal/assets``）；
        2. 打包运行时 exe 同目录的 ``assets/``（方便用户自行替换图标）；
        3. 打包运行时 exe 同目录的 ``_internal/assets/``；
        4. 源码运行时本文件同目录的 ``assets/``。
    """
    candidates: List[str] = []
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidates.append(os.path.join(meipass, "assets"))
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        candidates.append(os.path.join(exe_dir, "assets"))
        candidates.append(os.path.join(exe_dir, "_internal", "assets"))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets"))
    return candidates


#: 图标目录（首选实际存在的那一个；源码运行时即与 main.py 同级的 assets/）
ICON_DIR: str = next(
    (d for d in _icon_dirs() if os.path.isdir(d)),
    _icon_dirs()[0],
)

#: 浮窗热键的候选回退链（单键优先，最后才退到组合键）
FLOAT_FALLBACK_HOTKEYS: List[str] = ["F6", "F11", "Ctrl+Alt+F9"]
#: 即时翻译开关热键的候选回退链（单键优先，最后才退到组合键）
INSTANT_FALLBACK_HOTKEYS: List[str] = ["F7", "F4", "Ctrl+Alt+T"]
#: 语音输入热键的候选回退链（单键优先，最后才退到组合键）
VOICE_FALLBACK_HOTKEYS: List[str] = ["F5", "Ctrl+Alt+V"]

#: 菜单「界面风格 ▸」的选项：(风格名, 文案 key)
_THEME_ITEMS: List[Tuple[str, str]] = [(name, "theme." + name) for name in themes.THEME_ORDER]
#: 界面语言选项：(配置值, 文案 key)
_UI_LANG_ITEMS: List[Tuple[str, str]] = [
    ("auto", "menu.ui_lang_auto"),
    ("zh", "menu.ui_lang_zh"),
    ("en", "menu.ui_lang_en"),
]

#: 划选整段翻译：每个字符额外增加的阅读时间（毫秒）
_SELECT_READ_MS_PER_CHAR = 100
#: 划选整段翻译自动关闭时长上限（毫秒）
_SELECT_TIMEOUT_MAX_MS = 30000

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateMutexW.argtypes = [
    ctypes.c_void_p,
    wintypes.BOOL,
    wintypes.LPCWSTR,
]
_kernel32.CreateMutexW.restype = wintypes.HANDLE


# ---------------------------------------------------------------------------
# 单实例
# ---------------------------------------------------------------------------
def acquire_single_instance(name: str = MUTEX_NAME) -> Tuple[bool, Optional[int]]:
    """尝试获取单实例互斥体。

    Args:
        name: 互斥体名称。

    Returns:
        ``(是否获得实例锁, 互斥体句柄)``。创建失败（例如无权限）时视为获得，
        避免误报「已在运行」。
    """
    handle = _kernel32.CreateMutexW(None, False, name)
    if not handle:
        return True, None
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return False, handle
    return True, handle


# ---------------------------------------------------------------------------
# 热键候选链
# ---------------------------------------------------------------------------
def _dedupe_keys(keys: List[str]) -> List[str]:
    """按小写去重并保持原有顺序，避免同一个热键被重复尝试。

    Args:
        keys: 候选热键列表。

    Returns:
        去重后的候选热键列表（保留原始大小写写法）。
    """
    seen = set()
    result: List[str] = []
    for key in keys:
        normalized = str(key).strip().lower()
        if not normalized or normalized in seen:
            continue
        seen.add(normalized)
        result.append(str(key).strip())
    return result


# ---------------------------------------------------------------------------
# 产品图标
# ---------------------------------------------------------------------------
def _painted_icon() -> QIcon:
    """现场绘制 64x64 图标（圆角蓝底 + 白色「D」）。

    Returns:
        绘制出来的图标。
    """
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#2563EB"))
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)
    painter.setPen(QColor("#FFFFFF"))
    font = QFont("Microsoft YaHei UI")
    font.setPixelSize(26)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "D")
    painter.end()
    return QIcon(pixmap)


def load_app_icon() -> QIcon:
    """加载产品图标。

    优先 ``assets/deltos.ico``，其次 ``assets/deltos_256.png``；都不存在或加载失败时
    退回 :func:`_painted_icon` 现场绘制。

    图标目录按 :func:`_icon_dirs` 的顺序查找，因此源码运行与 PyInstaller 打包
    （onedir，资源放在 ``_internal/assets``）都能找到图标。

    Returns:
        可用的 QIcon（不会返回空图标）。
    """
    for directory in _icon_dirs():
        for filename in ("deltos.ico", "deltos_256.png"):
            path = os.path.join(directory, filename)
            if not os.path.exists(path):
                continue
            icon = QIcon(path)
            if not icon.isNull():
                return icon
    return _painted_icon()


# ---------------------------------------------------------------------------
# 控制器
# ---------------------------------------------------------------------------
def _selection_timeout_ms(base_ms: int, selected: str, translated: str) -> int:
    """划选整段翻译的自动关闭时长：基础时长 + 按文本长度增加的阅读时间（封顶）。

    Args:
        base_ms: 配置的基础自动关闭时长（``popup_timeout_ms``）。
        selected: 选中的原文。
        translated: 译文。

    Returns:
        自动关闭毫秒数：``base + max(len(原文), len(译文)) * 100``，
        不超过 :data:`_SELECT_TIMEOUT_MAX_MS`，且不小于 ``base``。
    """
    base = max(800, int(base_ms or 0))
    chars = max(len(selected or ""), len(translated or ""))
    scaled = base + chars * _SELECT_READ_MS_PER_CHAR
    return int(max(base, min(_SELECT_TIMEOUT_MAX_MS, scaled)))


class AppController(QObject):
    """协调托盘、浮窗、即时翻译弹窗、屏幕提示、右键菜单与全局热键。

    Signals:
        float_toggle_requested: 热键/菜单请求显示或隐藏浮窗。
        instant_toggle_requested: 热键请求打开 / 关闭即时翻译。
        voice_requested: 热键请求开始 / 结束语音输入。
        hover_detected: 鼠标监听线程检测到悬停单词 ``(单词, x, y)``。
        select_detected: 鼠标监听线程检测到划选松手 ``(x, y)``。
        dismiss_popups: 鼠标在别处单击或离开触发点，请求关闭弹窗 ``(原因: "click" / "leave")``。
        popup_ready: 即时翻译结果就绪 ``(原文, 主体, 底部信息, 超时ms, 是否错误, 音标, 朗读文本, 朗读语言, 类型, 序号)``。
        speak_failed: 朗读失败 ``(错误文案)``。
        hotkey_bound: 热键绑定成功 ``(期望热键, 实际生效热键)``，从热键线程转投主线程。
        hotkey_failed: 热键绑定失败 ``(期望热键, 失败原因)``，从热键线程转投主线程。
    """

    float_toggle_requested = Signal()
    instant_toggle_requested = Signal()
    voice_requested = Signal()
    hover_detected = Signal(str, int, int)
    select_detected = Signal(int, int)
    dismiss_popups = Signal(str)
    popup_ready = Signal(str, str, str, int, bool, str, str, str, str, int)
    speak_failed = Signal(str)
    hotkey_bound = Signal(str, str)
    hotkey_failed = Signal(str, str)

    def __init__(self, app: QApplication, cfg: Dict[str, Any]) -> None:
        """初始化控制器。

        Args:
            app: Qt 应用实例。
            cfg: 配置字典。
        """
        super().__init__()
        self._app = app
        self._cfg = cfg
        self._hotkeys: Optional[HotkeyThread] = None
        self._tray: Optional[QSystemTrayIcon] = None
        self._menu: Optional[QMenu] = None
        self._action_float: Optional[QAction] = None
        self._action_select: Optional[QAction] = None
        self._action_voice: Optional[QAction] = None
        self._action_history: Optional[QAction] = None
        self._action_auto_send: Optional[QAction] = None
        self._action_autostart: Optional[QAction] = None
        self._action_shortcut: Optional[QAction] = None
        self._action_hotkeys: Optional[QAction] = None
        self._action_speech: Optional[QAction] = None
        self._action_direction_auto: Optional[QAction] = None
        self._hotkey_dialog: Optional[HotkeyDialog] = None
        self._history_dialog: Optional[HistoryDialog] = None
        self._engine_group: Optional[QActionGroup] = None
        self._engine_menu: Optional[QMenu] = None
        self._action_engine_custom: Optional[QAction] = None
        self._src_lang_group: Optional[QActionGroup] = None
        self._tgt_lang_group: Optional[QActionGroup] = None
        self._theme_group: Optional[QActionGroup] = None
        self._ui_lang_group: Optional[QActionGroup] = None
        self._engine_actions: Dict[str, QAction] = {}
        self._src_lang_actions: Dict[str, QAction] = {}
        self._tgt_lang_actions: Dict[str, QAction] = {}
        self._theme_actions: Dict[str, QAction] = {}
        #: 期望热键（小写） -> 实际生效热键，例如 {"f9": "F10"}
        self._bound_keys: Dict[str, str] = {}
        self._select_busy: bool = False
        self._hover_busy: bool = False
        #: 划选整段翻译是否在途（已松手、结果尚未展示）
        self._selection_pending: bool = False
        #: 即时翻译触发序号：新的取词 / 划选 / 关闭都会递增，用于丢弃过期结果
        self._instant_seq: int = 0
        #: 全局鼠标监听线程（即时翻译开启时工作，start() 中创建，shutdown() 中停止）
        self._watcher: Optional[MouseWatcher] = None
        #: 是否已连接系统深浅色变化信号（仅 start() 连接，shutdown() 断开）
        self._color_scheme_connected: bool = False
        #: 「启用语音输入」引导对话框是否正在显示（防止重入）
        self._speech_setup_open: bool = False

        # 首次启动（direction_auto=True）按系统语言套用默认翻译方向
        self._apply_auto_direction()

        self._icon: QIcon = load_app_icon()
        self.float_window = FloatWindow(cfg)
        self.popup = PopupWindow(cfg)
        #: 主弹窗被固定时，后续翻译结果使用的额外弹窗（固定弹窗保持不动）
        self._extra_popups: List[PopupWindow] = []
        self.toast = ToastWindow(cfg)
        self.float_window.setWindowIcon(self._icon)
        self.popup.setWindowIcon(self._icon)
        self.toast.setWindowIcon(self._icon)

        self.float_toggle_requested.connect(self._on_float_toggle)
        self.instant_toggle_requested.connect(self._on_instant_hotkey)
        self.voice_requested.connect(self._on_voice_toggle)
        self.hover_detected.connect(self._on_hover_detected)
        self.select_detected.connect(self._on_select_detected)
        self.dismiss_popups.connect(self._on_dismiss_popups)
        self.popup_ready.connect(self._on_popup_ready)
        self.speak_failed.connect(self._on_speak_failed)
        self.hotkey_bound.connect(self._on_hotkey_bound_ui)
        self.hotkey_failed.connect(self._on_hotkey_failed_ui)
        self.popup.speak_requested.connect(self._on_speak_requested)
        self.popup.voice_toggle_requested.connect(self._on_voice_toggle_clicked)
        self.float_window.history_requested.connect(self._on_menu_history)
        self.float_window.custom_engine_requested.connect(self._on_menu_custom_engines)
        self.float_window.voice_setup_requested.connect(self._on_voice_setup_requested)
        self.float_window.mic_error_occurred.connect(self._on_mic_error)

        self._build_menu()
        self._build_tray()

    # -- 右键菜单 ---------------------------------------------------------
    def _build_menu(self) -> None:
        """构建托盘与浮窗共用的右键菜单（勾选与文案在 aboutToShow 时刷新）。

        结构：常用操作 → 翻译与界面设置（子菜单）→ 快捷键设置 → 常规开关 → 帮助 → 退出。
        """
        menu = QMenu()

        # ---- 常用操作 ----
        self._action_float = menu.addAction(i18n.t("menu.open_float", key="F9"))
        self._action_float.triggered.connect(self._on_float_toggle)
        self._action_select = menu.addAction(i18n.t("menu.instant", key="F8"))
        self._action_select.setCheckable(True)
        self._action_select.triggered.connect(self._on_instant_action)
        self._action_voice = menu.addAction(i18n.t("menu.voice", key="F10"))
        self._action_voice.triggered.connect(self._on_voice_toggle)
        self._action_history = menu.addAction(i18n.t("menu.history"))
        self._action_history.triggered.connect(self._on_menu_history)
        action_swap = menu.addAction(i18n.t("menu.swap"))
        action_swap.triggered.connect(self._on_swap_languages)
        menu.addSeparator()

        # ---- 翻译与界面设置（子菜单） ----
        # 翻译引擎（互斥勾选）+ 底部「自定义翻译引擎…」入口
        engine_menu = menu.addMenu(i18n.t("menu.engine"))
        self._engine_menu = engine_menu
        self._populate_engine_menu()

        # 翻译语言（源语言 / 目标语言各自互斥勾选，任意两种语言可互译）
        lang_menu = menu.addMenu(i18n.t("menu.lang"))
        self._src_lang_actions = {}
        self._tgt_lang_actions = {}
        for role, title_key in (("src", "menu.src_lang"), ("tgt", "menu.tgt_lang")):
            sub = lang_menu.addMenu(i18n.t(title_key))
            group = QActionGroup(self)
            group.setExclusive(True)
            store: Dict[str, QAction] = {}
            for code in engines.LANGUAGE_MENU_ORDER:
                action = QAction(i18n.lang_name(code), self)
                action.setCheckable(True)
                action.setData(code)
                group.addAction(action)
                sub.addAction(action)
                store[code] = action
            if role == "src":
                self._src_lang_group = group
                self._src_lang_actions = store
                group.triggered.connect(self._on_menu_src_lang_triggered)
            else:
                self._tgt_lang_group = group
                self._tgt_lang_actions = store
                group.triggered.connect(self._on_menu_tgt_lang_triggered)

        # 自动选择方向（跟随系统）：勾选后按系统语言套用默认方向；手动改方向会自动取消勾选
        lang_menu.addSeparator()
        self._action_direction_auto = lang_menu.addAction(i18n.t("menu.direction_auto"))
        self._action_direction_auto.setCheckable(True)
        self._action_direction_auto.triggered.connect(self._on_menu_direction_auto_toggled)

        # 界面语言（互斥勾选：跟随系统 / 简体中文 / English）
        ui_lang_menu = menu.addMenu(i18n.t("menu.ui_lang"))
        self._ui_lang_group = QActionGroup(self)
        self._ui_lang_group.setExclusive(True)
        for pref, text_key in _UI_LANG_ITEMS:
            action = QAction(i18n.t(text_key), self)
            action.setCheckable(True)
            action.setData(pref)
            self._ui_lang_group.addAction(action)
            ui_lang_menu.addAction(action)
        self._ui_lang_group.triggered.connect(self._on_menu_ui_lang_triggered)

        # 界面风格（互斥勾选：Apple 风格 / 跟随系统 / 马卡龙色 / 莫兰迪色 / 赛博风 / GTA6 风 / 像素风）
        theme_menu = menu.addMenu(i18n.t("menu.theme"))
        self._theme_group = QActionGroup(self)
        self._theme_group.setExclusive(True)
        self._theme_actions = {}
        for name, key in _THEME_ITEMS:
            action = QAction(i18n.t(key), self)
            action.setCheckable(True)
            action.setData(name)
            self._theme_group.addAction(action)
            theme_menu.addAction(action)
            self._theme_actions[name] = action
        self._theme_group.triggered.connect(self._on_menu_theme_triggered)

        menu.addSeparator()

        # ---- 快捷键设置 ----
        self._action_hotkeys = menu.addAction(i18n.t("menu.hotkeys"))
        self._action_hotkeys.triggered.connect(self._on_menu_hotkeys)
        self._action_speech = menu.addAction(i18n.t("menu.speech_settings"))
        self._action_speech.triggered.connect(self._on_menu_speech_settings)

        menu.addSeparator()

        # ---- 常规开关 ----
        self._action_auto_send = menu.addAction(i18n.t("menu.auto_send"))
        self._action_auto_send.setCheckable(True)
        self._action_auto_send.triggered.connect(self._on_toggle_auto_send)

        self._action_autostart = menu.addAction(i18n.t("menu.autostart"))
        self._action_autostart.setCheckable(True)
        self._action_autostart.setToolTip(i18n.t("tip.autostart"))
        self._action_autostart.setStatusTip(i18n.t("tip.autostart"))
        self._action_autostart.triggered.connect(self._on_toggle_autostart)

        self._action_shortcut = menu.addAction(i18n.t("menu.shortcut"))
        self._action_shortcut.setToolTip(i18n.t("tip.shortcut"))
        self._action_shortcut.setStatusTip(i18n.t("tip.shortcut"))
        self._action_shortcut.triggered.connect(self._on_create_shortcut)

        menu.addSeparator()

        # ---- 帮助 ----
        action_help = menu.addAction(i18n.t("menu.help"))
        action_help.triggered.connect(self._show_help)
        action_config = menu.addAction(i18n.t("menu.config"))
        action_config.triggered.connect(self._open_config_file)
        action_about = menu.addAction(i18n.t("menu.about"))
        action_about.triggered.connect(self._show_about)

        menu.addSeparator()

        action_quit = menu.addAction(i18n.t("menu.quit"))
        action_quit.triggered.connect(self.quit)

        menu.aboutToShow.connect(self._refresh_menu)
        # 菜单与全部子菜单使用毛玻璃效果（半透明底色 + Windows 亚克力模糊）
        menu_glass.install(menu, self._theme_pref)

        self._menu = menu
        self.float_window.set_context_menu(menu)

    def _populate_engine_menu(self) -> None:
        """填充「翻译引擎」子菜单：全部引擎（互斥勾选）+ 分隔线 + 自定义引擎入口。"""
        menu = self._engine_menu
        if menu is None:
            return
        menu.clear()
        self._engine_group = QActionGroup(self)
        self._engine_group.setExclusive(True)
        self._engine_actions = {}
        for key, label in engines.ENGINE_LABELS.items():
            action = QAction(i18n.engine_label(key, label), self)
            action.setCheckable(True)
            action.setData(key)
            self._engine_group.addAction(action)
            menu.addAction(action)
            self._engine_actions[key] = action
        self._engine_group.triggered.connect(self._on_menu_engine_triggered)
        menu.addSeparator()
        self._action_engine_custom = menu.addAction(i18n.t("menu.engine_custom"))
        self._action_engine_custom.triggered.connect(self._on_menu_custom_engines)

    def _rebuild_engine_actions(self) -> None:
        """自定义引擎增删改后重建「翻译引擎」子菜单并刷新勾选状态。"""
        self._populate_engine_menu()
        self._refresh_menu()

    def _on_menu_custom_engines(self) -> None:
        """打开「自定义翻译引擎」管理对话框；保存后写入配置并热刷新引擎列表。"""
        dialog = ui_engines.EngineManagerDialog(
            self._dialog_parent(),
            self._cfg.get("custom_engines") or [],
            self._theme_pref(),
        )
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            specs = dialog.specs() if accepted else []
            select_key = dialog.selected_key() if accepted else ""
        finally:
            dialog.deleteLater()
        if not accepted:
            return
        self._save_custom_engines(specs, select_key)

    def _save_custom_engines(self, specs: List[Dict[str, Any]], select_key: str = "") -> None:
        """保存自定义引擎列表：写配置、重新注册引擎、刷新菜单与浮窗下拉框。

        Args:
            specs: 校验后的 ``custom_engines`` 列表。
            select_key: 保存后希望选中的引擎 key（通常是刚编辑的条目）。
        """
        self._cfg["custom_engines"] = list(specs)
        engines.configure_custom_engines(self._cfg["custom_engines"])
        current = str(self._cfg.get("engine", "auto") or "auto")
        if current != "auto" and current not in engines.ENGINES:
            current = "auto"
        if select_key and select_key in engines.ENGINES:
            current = select_key
        self._cfg["engine"] = current
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次使用
            pass
        self._rebuild_engine_actions()
        self.float_window.refresh_engines(current)
        if self.float_window.isVisible():
            self.float_window.retranslate()

    def _rebuild_menu(self) -> None:
        """按当前界面语言重建右键菜单（切换语言后调用），并挂回托盘与浮窗。"""
        old = self._menu
        self._build_menu()
        if self._tray is not None:
            self._tray.setContextMenu(self._menu)
        self._refresh_menu()
        if old is not None:
            old.deleteLater()

    def _theme_pref(self) -> str:
        """读取配置里的界面风格（归一化后的风格名，未知值回退默认 Apple 风格）。"""
        ui_cfg = self._cfg.get("ui")
        return themes.normalize(ui_cfg.get("theme") if isinstance(ui_cfg, dict) else None)

    def _refresh_menu(self) -> None:
        """菜单弹出前按当前配置与实际热键刷新文案与勾选状态。"""
        self._refresh_key_labels()

        engine = str(self._cfg.get("engine", "auto") or "auto")
        for key, action in self._engine_actions.items():
            action.setChecked(key == engine)

        source_lang, target_lang = self._current_pair()
        for code, action in self._src_lang_actions.items():
            action.setChecked(code == source_lang)
        for code, action in self._tgt_lang_actions.items():
            action.setChecked(code == target_lang)
        if self._action_direction_auto is not None:
            self._action_direction_auto.setChecked(bool(self._cfg.get("direction_auto", True)))

        if self._action_select is not None:
            self._action_select.setChecked(bool(self._cfg.get("instant_enabled", False)))
        if self._action_auto_send is not None:
            self._action_auto_send.setChecked(bool(self._cfg.get("auto_send", True)))
        if self._action_autostart is not None:
            self._action_autostart.setChecked(autostart.is_enabled())

        ui_cfg = self._cfg.get("ui")
        ui_pref = str(ui_cfg.get("lang", "auto") if isinstance(ui_cfg, dict) else "auto")
        if self._ui_lang_group is not None:
            for action in self._ui_lang_group.actions():
                action.setChecked(str(action.data() or "auto") == ui_pref)
        theme_pref = self._theme_pref()
        for name, action in self._theme_actions.items():
            action.setChecked(name == theme_pref)

    # -- 托盘 -------------------------------------------------------------
    def _build_tray(self) -> None:
        """创建托盘图标并挂上共用菜单。"""
        tray = QSystemTrayIcon(self._icon, self)
        tray.setToolTip(i18n.t("app.name"))
        tray.setContextMenu(self._menu)
        tray.activated.connect(self._on_tray_activated)
        self._tray = tray
        self._refresh_key_labels()

    def _display_keys(self) -> Tuple[str, str, str]:
        """返回界面展示用的 ``(浮窗键, 即时翻译键, 语音键)``。

        优先使用实际生效的热键（可能来自回退链），取不到时退回配置值。

        Returns:
            ``(浮窗热键, 即时翻译热键, 语音热键)`` 字符串三元组。
        """
        float_cfg = str(self._cfg.get("float_hotkey", "F9") or "F9")
        instant_cfg = str(self._cfg.get("instant_hotkey") or self._cfg.get("select_hotkey") or "F8")
        voice_cfg = str(self._cfg.get("voice_hotkey", "F10") or "F10")
        float_key = self._bound_keys.get(float_cfg.strip().lower(), float_cfg)
        instant_key = self._bound_keys.get(instant_cfg.strip().lower(), instant_cfg)
        voice_key = self._bound_keys.get(voice_cfg.strip().lower(), voice_cfg)
        return float_key, instant_key, voice_key

    def _refresh_key_labels(self) -> None:
        """按实际生效热键刷新菜单项文字与托盘 tooltip（必须在主线程调用）。"""
        float_key, select_key, voice_key = self._display_keys()
        if self._action_float is not None:
            self._action_float.setText(i18n.t("menu.open_float", key=float_key))
        if self._action_select is not None:
            self._action_select.setText(i18n.t("menu.instant", key=select_key))
        if self._action_voice is not None:
            self._action_voice.setText(i18n.t("menu.voice", key=voice_key))
        if self._tray is not None:
            self._tray.setToolTip(
                i18n.t("tray.tooltip", float_key=float_key, select_key=select_key, voice_key=voice_key)
            )

    def _on_tray_activated(self, reason: Any) -> None:
        """双击托盘图标打开浮窗。

        Args:
            reason: QSystemTrayIcon.ActivationReason。
        """
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._on_float_toggle()

    def _dialog_parent(self) -> Optional[QWidget]:
        """返回对话框的父窗口（浮窗可见时以浮窗为父）。

        Returns:
            浮窗可见时返回浮窗，否则返回 None。
        """
        return self.float_window if self.float_window.isVisible() else None

    # -- 启动 / 退出 ------------------------------------------------------
    def start(self) -> None:
        """注册热键、启动鼠标监听、显示托盘（气泡用实际生效热键），并首次显示浮窗。"""
        self._start_hotkeys()
        self._start_mouse_watcher()
        float_key, select_key, voice_key = self._display_keys()
        self._refresh_key_labels()
        # 「跟随系统」风格：Windows 切换深浅色时实时刷新界面
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_color_scheme_changed)
            self._color_scheme_connected = True
        except Exception:  # noqa: BLE001 - 老版本 Qt 无此信号时忽略
            self._color_scheme_connected = False
        if self._tray is not None and QSystemTrayIcon.isSystemTrayAvailable():
            self._tray.show()
            self._tray.showMessage(
                i18n.t("app.name"),
                i18n.t(
                    "notify.started",
                    float_key=float_key,
                    select_key=select_key,
                    voice_key=voice_key,
                ),
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )
        # 首次启动直接显示浮窗，方便用户看到界面
        self.float_window.activate(win_input.get_foreground_window())

    def _start_hotkeys(self, use_fallback: bool = True) -> None:
        """注册全局热键。

        Args:
            use_fallback: True 时在配置热键被占用后按「单键优先」候选链顺延（启动时使用）；
                False 时只注册配置里指定的热键（快捷键设置对话框保存后使用，
                保证「保存的键 = 生效的键」）。
        """
        float_key = str(self._cfg.get("float_hotkey", "F9") or "F9")
        instant_key = str(self._cfg.get("instant_hotkey") or self._cfg.get("select_hotkey") or "F8")
        voice_key = str(self._cfg.get("voice_hotkey", "F10") or "F10")

        if use_fallback:
            float_candidates = _dedupe_keys([float_key] + FLOAT_FALLBACK_HOTKEYS)
            instant_candidates = _dedupe_keys([instant_key] + INSTANT_FALLBACK_HOTKEYS)
            voice_candidates = _dedupe_keys([voice_key] + VOICE_FALLBACK_HOTKEYS)
        else:
            float_candidates = [float_key]
            instant_candidates = [instant_key]
            voice_candidates = [voice_key]

        bindings = [
            (float_candidates, self.float_toggle_requested.emit),
            (instant_candidates, self.instant_toggle_requested.emit),
            (voice_candidates, self.voice_requested.emit),
        ]
        self._hotkeys = HotkeyThread(
            bindings,
            on_bound=self._on_hotkey_bound,
            on_error=self._on_hotkey_error,
        )
        self._hotkeys.start()
        self._hotkeys.ready.wait(timeout=2.0)

    def _stop_hotkeys(self) -> None:
        """停止当前热键线程并等待其注销热键。"""
        if self._hotkeys is None:
            return
        try:
            self._hotkeys.stop()
            self._hotkeys.join(timeout=1.5)
        except Exception:  # noqa: BLE001 - 退出/重注册流程不应抛异常
            pass
        self._hotkeys = None

    def _restart_hotkeys(self, use_fallback: bool = True) -> str:
        """按当前配置重新注册热键，返回未能按期望注册的热键（全部成功返回空串）。

        Args:
            use_fallback: 是否允许候选回退链，见 :meth:`_start_hotkeys`。

        Returns:
            注册失败或被回退的热键描述；全部按期望生效时为空字符串。
        """
        self._stop_hotkeys()
        self._bound_keys.clear()
        self._start_hotkeys(use_fallback=use_fallback)
        thread = self._hotkeys
        if thread is None:
            return str(self._cfg.get("float_hotkey", "F9") or "F9")
        expected = [
            str(self._cfg.get("float_hotkey", "F9") or "F9"),
            str(self._cfg.get("instant_hotkey") or self._cfg.get("select_hotkey") or "F8"),
            str(self._cfg.get("voice_hotkey", "F10") or "F10"),
        ]
        for spec in expected:
            actual = thread.bound.get(spec)
            if actual is None or actual.strip().lower() != spec.strip().lower():
                return spec
        return ""

    def apply_hotkeys(
        self, float_key: str, instant_key: str, voice_key: Optional[str] = None
    ) -> Tuple[bool, str]:
        """应用新的全局热键：校验 → 写配置 → 重新注册；失败时回滚并返回错误文案。

        Args:
            float_key: 新的浮窗热键，例如 ``F9`` / ``Ctrl+Alt+F9``。
            instant_key: 新的即时翻译开关热键，例如 ``F8``。
            voice_key: 新的语音输入热键，例如 ``F10``；None 表示保持当前值不变。

        Returns:
            ``(是否成功, 失败原因)``；成功时原因为空串。
        """
        float_key = str(float_key or "").strip()
        instant_key = str(instant_key or "").strip()
        old_float = str(self._cfg.get("float_hotkey", "F9") or "F9")
        old_instant = str(self._cfg.get("instant_hotkey") or self._cfg.get("select_hotkey") or "F8")
        old_voice = str(self._cfg.get("voice_hotkey", "F10") or "F10")
        voice_key = old_voice if voice_key is None else str(voice_key or "").strip()
        for spec in (float_key, instant_key, voice_key):
            try:
                hotkey.parse_hotkey(spec)
            except ValueError:
                return False, i18n.t("hotkey.err_invalid", key=spec)
        lowered = [float_key.lower(), instant_key.lower(), voice_key.lower()]
        if len(set(lowered)) != 3:
            return False, i18n.t("hotkey.err_same")

        if (
            float_key.lower() == old_float.strip().lower()
            and instant_key.lower() == old_instant.strip().lower()
            and voice_key.lower() == old_voice.strip().lower()
        ):
            return True, ""

        self._cfg["float_hotkey"] = float_key
        self._cfg["instant_hotkey"] = instant_key
        self._cfg["voice_hotkey"] = voice_key
        config.save_config(self._cfg)
        failed = self._restart_hotkeys(use_fallback=False)
        if failed:
            self._cfg["float_hotkey"] = old_float
            self._cfg["instant_hotkey"] = old_instant
            self._cfg["voice_hotkey"] = old_voice
            config.save_config(self._cfg)
            self._restart_hotkeys(use_fallback=True)
            self._refresh_key_labels()
            return False, i18n.t("hotkey.err_occupied", key=failed)

        self._refresh_key_labels()
        new_float, new_instant, new_voice = self._display_keys()
        self._notify(
            i18n.t("app.name"),
            i18n.t("hotkey.saved", float_key=new_float, select_key=new_instant, voice_key=new_voice),
            warning=False,
        )
        return True, ""

    def _on_color_scheme_changed(self, *_args: Any) -> None:
        """系统深浅色切换：当前风格为「跟随系统」时刷新浮窗、弹窗与屏幕提示。

        Args:
            *_args: Qt 信号附带的参数（忽略）。
        """
        if self._theme_pref() != "system":
            return
        self.float_window.apply_theme("system")
        for popup in self._all_popups():
            popup.apply_theme("system")
        self.toast.apply_theme("system")

    def _on_menu_hotkeys(self) -> None:
        """菜单「快捷键设置…」：打开对话框，保存后立即应用；注册失败时留在对话框内提示。"""
        float_key, select_key, voice_key = self._display_keys()
        dialog = HotkeyDialog(
            self._dialog_parent(), float_key, select_key, self._theme_pref(), voice_key=voice_key
        )
        self._hotkey_dialog = dialog
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:
                new_float, new_select, new_voice = dialog.values()
                ok, message = self.apply_hotkeys(new_float, new_select, new_voice)
                if ok:
                    return
                QMessageBox.warning(dialog, i18n.t("hotkey.title"), message)
        finally:
            self._hotkey_dialog = None
            dialog.deleteLater()

    def _on_menu_history(self) -> None:
        """菜单 / 浮窗「历史记录」：打开历史记录对话框。

        单击任意记录立即回填浮窗并重译（对话框保持打开，可继续浏览 / 复制 / 删除）；
        点「填入原文」或双击则回填后关闭对话框。
        """
        # 在对话框弹出前记下上屏目标窗口（对话框激活后前台窗口会变成对话框自身）
        target_hwnd = self.float_window.target_window() or win_input.get_foreground_window()
        dialog = HistoryDialog(self._dialog_parent(), self._theme_pref())
        self._history_dialog = dialog
        filled: Dict[str, Any] = {"id": None}

        def _fill(entry: Any) -> None:
            if not isinstance(entry, dict):
                return
            if not self.float_window.isVisible():
                self.float_window.activate(target_hwnd)
            self.float_window.recall_history(entry)
            filled["id"] = entry.get("id")

        dialog.entry_activated.connect(_fill)
        try:
            dialog.exec()
            entry = dialog.chosen_entry()
            if entry is not None and entry.get("id") != filled["id"]:
                _fill(entry)
            if filled["id"] is not None and self.float_window.isVisible():
                self.float_window.raise_()
        finally:
            self._history_dialog = None
            dialog.deleteLater()

    def _on_hotkey_bound(self, primary: str, actual: str) -> None:
        """热键注册成功回调（在热键线程中执行）：记录实际键并转投主线程刷新界面。

        Args:
            primary: 配置中期望的热键。
            actual: 实际生效的热键。
        """
        self._bound_keys[primary.strip().lower()] = actual
        self.hotkey_bound.emit(primary, actual)

    def _on_hotkey_bound_ui(self, primary: str, actual: str) -> None:
        """主线程：刷新菜单/托盘文字，并在发生回退时提示用户。

        Args:
            primary: 配置中期望的热键。
            actual: 实际生效的热键。
        """
        self._refresh_key_labels()
        if primary.strip().lower() == actual.strip().lower():
            return
        message = i18n.t("notify.hotkey_fallback", primary=primary, actual=actual)
        print("[hotkey] %s" % message)
        self._notify(i18n.t("app.name"), message)

    def _on_hotkey_error(self, primary: str, error: str) -> None:
        """热键注册彻底失败回调（在热键线程中执行）：转投主线程提示用户。

        Args:
            primary: 配置中期望的热键。
            error: 失败原因。
        """
        self.hotkey_failed.emit(primary, error)

    def _on_hotkey_failed_ui(self, primary: str, error: str) -> None:
        """主线程：提示热键注册失败。

        Args:
            primary: 配置中期望的热键。
            error: 失败原因。
        """
        message = i18n.t("notify.hotkey_failed", primary=primary, error=error)
        print("[hotkey] %s" % message)
        self._notify(i18n.t("app.name"), message)

    def _notify(self, title: str, message: str, warning: bool = True) -> None:
        """通过托盘气泡发出提示（托盘不可用时退化为仅打印）。

        Args:
            title: 标题。
            message: 内容。
            warning: True 用警告图标，False 用信息图标。
        """
        if self._tray is not None and self._tray.isVisible():
            icon = (
                QSystemTrayIcon.MessageIcon.Warning
                if warning
                else QSystemTrayIcon.MessageIcon.Information
            )
            self._tray.showMessage(title, message, icon, 5000)

    def shutdown(self) -> None:
        """停止热键线程与鼠标监听、停止朗读、隐藏托盘与窗口。"""
        self._stop_hotkeys()
        self._stop_mouse_watcher()
        try:
            speech.stop_playback()
        except Exception:  # noqa: BLE001 - 退出流程不抛异常
            pass
        if self._color_scheme_connected:
            self._color_scheme_connected = False
            try:
                QGuiApplication.styleHints().colorSchemeChanged.disconnect(
                    self._on_color_scheme_changed
                )
            except Exception:  # noqa: BLE001 - 已断开时忽略
                pass
        if self._tray is not None:
            try:
                self._tray.hide()
            except Exception:  # noqa: BLE001
                pass
        for popup in self._all_popups():
            popup.hide()
        for popup in self._extra_popups:
            popup.deleteLater()
        self._extra_popups = []
        self.toast.hide_now()
        self.float_window.hide()

    def quit(self) -> None:
        """菜单「退出」：清理资源后退出应用。"""
        self.shutdown()
        self._app.quit()

    # -- 浮窗 -------------------------------------------------------------
    def _on_float_toggle(self) -> None:
        """显示 / 隐藏浮窗。"""
        self.float_window.toggle()

    # -- 菜单：引擎 / 目标语言 / 开关 --------------------------------------
    def _on_menu_engine_triggered(self, action: QAction) -> None:
        """菜单「翻译引擎」被点击。

        Args:
            action: 被触发的 QAction，data() 为引擎 key。
        """
        self._apply_engine(str(action.data() or "auto"))

    def _apply_engine(self, engine_key: str) -> None:
        """切换引擎：写配置、同步浮窗下拉框，浮窗可见时立即重译。

        Args:
            engine_key: 引擎 key，例如 ``caiyun``。
        """
        self._cfg["engine"] = engine_key
        config.save_config(self._cfg)
        self.float_window.set_engine(engine_key)
        if self.float_window.isVisible():
            self.float_window.retranslate()

    def _on_menu_ui_lang_triggered(self, action: QAction) -> None:
        """菜单「界面语言」被点击。

        Args:
            action: 被触发的 QAction，data() 为 ``auto`` / ``zh`` / ``en``。
        """
        self.apply_ui_language(str(action.data() or "auto"))

    def apply_ui_language(self, pref: str) -> None:
        """切换界面语言：写配置、全局生效，并立即刷新菜单 / 托盘 / 浮窗 / 弹窗文案。

        Args:
            pref: ``auto``（跟随系统）/ ``zh`` / ``en``。
        """
        pref = str(pref or "auto").strip().lower()
        if pref not in ("auto", "zh", "en"):
            pref = "auto"
        # 换成新字典整体替换，避免与 DEFAULT_CONFIG 共享嵌套对象
        ui_cfg = self._cfg.get("ui")
        ui_cfg = dict(ui_cfg) if isinstance(ui_cfg, dict) else {}
        ui_cfg["lang"] = pref
        self._cfg["ui"] = ui_cfg
        i18n.set_language(pref)
        config.save_config(self._cfg)
        self._rebuild_menu()
        self.float_window.retranslate_ui()
        for popup in self._all_popups():
            popup.retranslate_ui()
        self._notify(i18n.t("app.name"), i18n.t("menu.ui_lang_switched"), warning=False)

    def _on_menu_theme_triggered(self, action: QAction) -> None:
        """菜单「界面风格」被点击。

        Args:
            action: 被触发的 QAction，data() 为风格名。
        """
        self.apply_theme(str(action.data() or themes.DEFAULT_THEME))

    def apply_theme(self, name: str) -> None:
        """切换界面风格：写配置并立即刷新浮窗、弹窗、屏幕提示、菜单样式与勾选。

        Args:
            name: 风格名，见 :data:`themes.THEME_ORDER`；未知值回退默认 Apple 风格。
        """
        theme = themes.normalize(name)
        ui_cfg = self._cfg.get("ui")
        ui_cfg = dict(ui_cfg) if isinstance(ui_cfg, dict) else {}
        ui_cfg["theme"] = theme
        self._cfg["ui"] = ui_cfg
        config.save_config(self._cfg)
        self.float_window.apply_theme(theme)
        for popup in self._all_popups():
            popup.apply_theme(theme)
        self.toast.apply_theme(theme)
        menu_glass.refresh_style(self._menu, theme)
        self._refresh_menu()
        self._notify(
            i18n.t("app.name"),
            i18n.t("menu.theme_switched", name=i18n.t("theme." + theme)),
            warning=False,
        )

    def _on_swap_languages(self) -> None:
        """菜单「⇄ 交换源语言/目标语言」：与点击浮窗语言徽标等价。"""
        self.float_window.swap_languages()

    def _current_pair(self) -> Tuple[str, str]:
        """读取当前配置里的 ``(源语言, 目标语言)``（未知代码回退默认值）。"""
        source_lang = str(self._cfg.get("source_lang", "zh-CN") or "zh-CN")
        target_lang = str(self._cfg.get("target_lang", "en") or "en")
        if source_lang not in engines.LANGUAGES:
            source_lang = "zh-CN"
        if target_lang not in engines.LANGUAGES:
            target_lang = "en"
        return source_lang, target_lang

    def _on_menu_src_lang_triggered(self, action: QAction) -> None:
        """菜单「源语言」被点击：只改源语言；若与目标语言相同则自动对调。

        Args:
            action: 被触发的 QAction，data() 为语言代码。
        """
        code = str(action.data() or "")
        if code not in engines.LANGUAGES:
            return
        source_lang, target_lang = self._current_pair()
        if code == target_lang:
            source_lang, target_lang = target_lang, source_lang
        else:
            source_lang = code
        self._apply_lang_pair(source_lang, target_lang)

    def _on_menu_tgt_lang_triggered(self, action: QAction) -> None:
        """菜单「目标语言」被点击：只改目标语言；若与源语言相同则自动对调。

        Args:
            action: 被触发的 QAction，data() 为语言代码。
        """
        code = str(action.data() or "")
        if code not in engines.LANGUAGES:
            return
        source_lang, target_lang = self._current_pair()
        if code == source_lang:
            source_lang, target_lang = target_lang, source_lang
        else:
            target_lang = code
        self._apply_lang_pair(source_lang, target_lang)

    def _apply_lang_pair(self, source_lang: str, target_lang: str) -> None:
        """切换翻译方向：写配置、刷新浮窗语言徽标与占位文案，浮窗可见时立即重译。

        Args:
            source_lang: 源语言代码，例如 ``en``。
            target_lang: 目标语言代码，例如 ``zh-CN``。
        """
        self._cfg["source_lang"] = source_lang
        self._cfg["target_lang"] = target_lang
        # 用户手动选了方向：不再跟随系统自动覆盖
        self._cfg["direction_auto"] = False
        config.save_config(self._cfg)
        self.float_window.refresh_lang_badge()
        if self.float_window.isVisible():
            self.float_window.retranslate()

    def _apply_auto_direction(self) -> bool:
        """direction_auto 为真时按系统语言套用默认翻译方向并写回配置。

        Returns:
            是否改动了翻译方向。
        """
        if not bool(self._cfg.get("direction_auto", True)):
            return False
        source_lang, target_lang = engines.auto_direction_pair()
        if (self._cfg.get("source_lang"), self._cfg.get("target_lang")) == (
            source_lang,
            target_lang,
        ):
            return False
        self._cfg["source_lang"] = source_lang
        self._cfg["target_lang"] = target_lang
        config.save_config(self._cfg)
        return True

    def _on_menu_direction_auto_toggled(self, checked: bool) -> None:
        """菜单「自动选择方向（跟随系统）」勾选变化。

        Args:
            checked: 勾选时立即按系统语言套用默认方向；取消勾选则保持当前方向。
        """
        self._cfg["direction_auto"] = bool(checked)
        if checked:
            source_lang, target_lang = engines.auto_direction_pair()
            self._cfg["source_lang"] = source_lang
            self._cfg["target_lang"] = target_lang
        config.save_config(self._cfg)
        self.float_window.refresh_lang_badge()
        if checked and self.float_window.isVisible():
            self.float_window.retranslate()
        self._refresh_menu()

    def _on_toggle_auto_send(self, checked: bool) -> None:
        """菜单「自动发送」勾选变化：写回配置并在屏幕中央提示。

        Args:
            checked: 是否勾选。
        """
        enabled = bool(checked)
        self._cfg["auto_send"] = enabled
        config.save_config(self._cfg)
        self._show_feature_toast(i18n.t("feature.auto_send"), enabled)

    def _on_toggle_autostart(self, checked: bool) -> None:
        """菜单「开机自启动」勾选变化：在「启动」文件夹创建/删除快捷方式。

        绿色软件：不读写注册表，只在
        ``%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup`` 下增删
        ``DeltosInput.lnk``（见 :mod:`autostart`）。

        Args:
            checked: 是否勾选。
        """
        if autostart.set_enabled(bool(checked)):
            return
        if self._action_autostart is not None:
            self._action_autostart.setChecked(not bool(checked))
        QMessageBox.warning(
            self._dialog_parent(),
            i18n.t("autostart.fail_title"),
            i18n.t("autostart.fail_msg", path=autostart.startup_dir()),
        )

    def _on_create_shortcut(self) -> None:
        """菜单「创建桌面快捷方式」：在桌面创建指向当前程序的快捷方式。

        默认名 ``DeltosInput``、用程序自带图标；可在 ``config.json`` 的 ``shortcut`` 段自定义
        ``name``（快捷方式名）与 ``icon``（.ico / .exe 图标文件）。
        """
        section = self._cfg.get("shortcut")
        if not isinstance(section, dict):
            section = {}
        name = shortcut.sanitize_name(section.get("name") or shortcut.DEFAULT_NAME)
        spec = shortcut.app_shortcut_spec()
        custom_icon = str(section.get("icon") or "").strip()
        if custom_icon and os.path.isfile(custom_icon):
            spec["icon_file"] = custom_icon
        try:
            lnk = shortcut.create_desktop_lnk(
                name=name,
                target=spec["target"],
                arguments=spec["arguments"],
                work_dir=spec["work_dir"],
                icon_file=spec["icon_file"],
            )
        except Exception as exc:  # noqa: BLE001 - 失败给出提示而不是崩溃
            self._notify(i18n.t("app.name"), i18n.t("shortcut.failed", error=exc))
            return
        self._notify(
            i18n.t("app.name"),
            i18n.t("shortcut.created", name=os.path.basename(lnk)),
            warning=False,
        )

    # -- 菜单：帮助 / 配置 / 关于 ------------------------------------------
    def _show_help(self) -> None:
        """菜单「使用帮助」：列出全部快捷键与引擎说明。"""
        float_key, select_key, voice_key = self._display_keys()
        text = i18n.t("help.body", float_key=float_key, select_key=select_key, voice_key=voice_key)
        box = QMessageBox(self._dialog_parent())
        box.setWindowTitle(i18n.t("help.title"))
        box.setIconPixmap(self._icon.pixmap(48, 48))
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(text)
        box.exec()

    def _open_config_file(self) -> None:
        """菜单「打开配置文件」：用系统默认程序打开 config.json。"""
        path = config.CONFIG_PATH
        try:
            if not os.path.exists(path):
                config.save_config(self._cfg)
            os.startfile(path)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001 - 打不开时给出提示而不是崩溃
            QMessageBox.warning(
                self._dialog_parent(),
                i18n.t("config.open_title"),
                i18n.t("config.open_failed", error=exc),
            )

    def _show_about(self) -> None:
        """菜单「关于 DeltosInput」：展示产品信息、当前引擎与热键。"""
        float_key, select_key, voice_key = self._display_keys()
        engine_key = str(self._cfg.get("engine", "auto") or "auto")
        engine_label = engines.engine_label(engine_key, engines.ENGINE_LABELS.get(engine_key, engine_key))
        source_lang = str(self._cfg.get("source_lang", "zh-CN") or "zh-CN")
        target_lang = str(self._cfg.get("target_lang", "en") or "en")
        box = QMessageBox(self._dialog_parent())
        box.setWindowTitle(i18n.t("about.title", app=APP_NAME))
        box.setIconPixmap(self._icon.pixmap(64, 64))
        box.setText(i18n.t("about.headline", app=APP_NAME, version=APP_VERSION))
        box.setInformativeText(
            i18n.t(
                "about.body",
                engine=engine_label,
                source=i18n.lang_name(source_lang),
                target=i18n.lang_name(target_lang),
                float_key=float_key,
                select_key=select_key,
                voice_key=voice_key,
            )
        )
        box.exec()

    # -- 语音输入 / 语音设置 ------------------------------------------------
    def _on_voice_toggle(self) -> None:
        """语音输入热键 / 菜单：空闲时开始录音，录音中再按一次结束并识别（识别结果自动翻译并发送）。

        没有任何可用语音引擎（轻量包首次使用、未配云端引擎）时，先弹出「启用语音输入」
        引导（一键下载本地模型）；安装完成后自动开始录音。
        """
        if self.float_window.voice_state() == "idle" and not speech.available_engines():
            if self._show_speech_setup():
                self.float_window.toggle_voice(win_input.get_foreground_window())
            return
        self.float_window.toggle_voice(win_input.get_foreground_window())

    def _apply_speech_settings(self, new_cfg: Dict[str, Any]) -> None:
        """保存语音配置：写回 config.json 并重新注册语音引擎（立即生效）。

        Args:
            new_cfg: 新的 ``speech`` 配置段（来自语音设置 / 引导对话框）。
        """
        if not isinstance(new_cfg, dict):
            return
        self._cfg["speech"] = new_cfg
        speech.configure_speech(new_cfg)
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次使用
            pass

    def _on_menu_speech_settings(self) -> None:
        """菜单「语音输入设置…」：打开语音设置对话框，保存后立即生效。"""
        dialog = ui_speech.SpeechSettingsDialog(
            self._dialog_parent(), self._cfg.get("speech") or {}, self._theme_pref()
        )
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            new_cfg = dialog.result_settings() if accepted else None
        finally:
            dialog.deleteLater()
        if accepted and isinstance(new_cfg, dict):
            self._apply_speech_settings(new_cfg)

    def _show_speech_setup(self) -> bool:
        """弹出「启用语音输入」引导；返回本地语音是否已就绪。

        Returns:
            对话框关闭后本地语音可用返回 True（调用方据此自动开始录音）。
        """
        if self._speech_setup_open:
            return False
        self._speech_setup_open = True
        try:
            dialog = ui_speech.SpeechSetupDialog(
                self._dialog_parent(), self._cfg.get("speech") or {}, self._theme_pref()
            )
            dialog.settings_changed.connect(self._apply_speech_settings)
            try:
                dialog.exec()
                installed = dialog.is_installed()
            finally:
                dialog.deleteLater()
        finally:
            self._speech_setup_open = False
        if installed:
            speech.configure_speech(self._cfg.get("speech") or {})
        return bool(installed)

    def _on_voice_setup_requested(self) -> None:
        """浮窗麦克风按钮触发且没有可用语音引擎：延迟到事件循环再弹引导（避免重入录音状态）。"""
        QTimer.singleShot(0, self._run_voice_setup_from_float)

    def _run_voice_setup_from_float(self) -> None:
        """浮窗麦克风按钮的语音引导流程：弹出引导，安装完成后自动开始录音。"""
        if self.float_window.voice_state() != "idle":
            return
        if speech.available_engines():
            self.float_window.toggle_voice(0)
            return
        if self._show_speech_setup():
            self.float_window.toggle_voice(0)

    def _on_mic_error(self, error: str) -> None:
        """打开麦克风失败：显示麦克风检测引导（含「打开语音设置…」入口）。

        Args:
            error: 录音器返回的错误文案。
        """
        box = QMessageBox(self._dialog_parent())
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(i18n.t("voice.mic.err_title"))
        box.setText(i18n.t("voice.mic.err_title"))
        box.setInformativeText(i18n.t("voice.mic.err_guide", error=error))
        open_btn = box.addButton(i18n.t("voice.mic.open_settings"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(i18n.t("voice.mic.dismiss"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            self._on_menu_speech_settings()

    # -- 即时翻译（悬停取词 / 划选松手 / 朗读） ----------------------------
    def _show_feature_toast(self, name: str, enabled: bool) -> None:
        """屏幕中央提示「xxx已打开 / 已关闭」（约 1 秒后自动淡出）。

        Args:
            name: 功能名称（已本地化）。
            enabled: True 提示已打开，False 提示已关闭。
        """
        key = "toast.feature_on" if enabled else "toast.feature_off"
        self.toast.show_message(i18n.t(key, name=name))

    def _start_mouse_watcher(self) -> None:
        """创建并启动全局鼠标监听线程（即时翻译关闭时先暂停）。"""
        if self._watcher is not None:
            return
        try:
            hover_ms = int(self._cfg.get("instant_hover_ms", 450) or 450)
        except (TypeError, ValueError):
            hover_ms = 450
        watcher = MouseWatcher(
            on_hover=self._on_watcher_hover,
            on_select=self._on_watcher_select,
            on_click=self._on_watcher_click,
            on_leave=self._on_watcher_leave,
            hover_ms=hover_ms,
        )
        watcher.pause(not bool(self._cfg.get("instant_enabled", False)))
        watcher.start()
        self._watcher = watcher

    def _stop_mouse_watcher(self) -> None:
        """停止全局鼠标监听线程。"""
        watcher = self._watcher
        self._watcher = None
        if watcher is None:
            return
        try:
            watcher.stop()
            watcher.join(timeout=1.0)
        except Exception:  # noqa: BLE001 - 退出流程不抛异常
            pass

    def _on_watcher_hover(self, word: str, x: int, y: int) -> None:
        """鼠标监听线程：检测到悬停单词（通过信号转投主线程处理）。"""
        self.hover_detected.emit(str(word), int(x), int(y))

    def _on_watcher_select(self, x: int, y: int) -> None:
        """鼠标监听线程：检测到划选松手（通过信号转投主线程处理）。"""
        self.select_detected.emit(int(x), int(y))

    def _on_watcher_click(self, x: int, y: int) -> None:
        """鼠标监听线程：在其它窗口单击（未拖动），请求关闭未固定弹窗。"""
        self.dismiss_popups.emit("click")

    def _on_watcher_leave(self, x: int, y: int) -> None:
        """鼠标监听线程：鼠标离开取词 / 划选触发点，请求关闭单词悬停弹窗。"""
        self.dismiss_popups.emit("leave")

    def _on_dismiss_popups(self, reason: str = "click") -> None:
        """主线程：按触发原因收起未固定的即时翻译弹窗（已固定的弹窗保持不动）。

        单击别处：关闭全部未固定弹窗，并取消在途的整段翻译（用户已取消当前翻译）；
        鼠标移开：只关闭单词悬停弹窗，保留整段翻译弹窗（用户正在阅读），也不取消在途的整段翻译。

        Args:
            reason: ``"click"``（单击别处）或 ``"leave"``（鼠标移开）。
        """
        if reason == "leave":
            if not self._selection_pending:
                self._instant_seq += 1
            self._hide_unpinned_popups(keep_kind="select")
            return
        self._instant_seq += 1
        self._selection_pending = False
        self._hide_unpinned_popups()

    def _on_instant_hotkey(self) -> None:
        """热键：切换即时翻译开关。"""
        self._toggle_instant()

    def _on_instant_action(self, checked: bool) -> None:
        """菜单「即时翻译」勾选变化。

        Args:
            checked: 菜单项勾选状态。
        """
        self._toggle_instant(bool(checked))

    def _toggle_instant(self, checked: Optional[bool] = None) -> bool:
        """打开 / 关闭即时翻译：写配置、暂停或恢复鼠标监听、屏幕中央提示。

        Args:
            checked: 指定目标状态；None 表示在当前状态之间切换。

        Returns:
            切换后的状态。
        """
        current = bool(self._cfg.get("instant_enabled", False))
        enabled = (not current) if checked is None else bool(checked)
        self._cfg["instant_enabled"] = enabled
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次使用
            pass
        if self._watcher is not None:
            self._watcher.pause(not enabled)
        if not enabled:
            self._instant_seq += 1
            self._selection_pending = False
            self._hide_all_popups()
        if self._action_select is not None:
            self._action_select.setChecked(enabled)
        self._show_feature_toast(i18n.t("feature.instant"), enabled)
        return enabled

    @staticmethod
    def _instant_pair(text: str) -> Tuple[str, str]:
        """即时翻译方向：中文译成英文，其他语言译成中文。"""
        source_lang = engines.detect_lang(text)
        target_lang = "en" if source_lang == "zh-CN" else "zh-CN"
        return source_lang, target_lang

    def _hover_blocked(self) -> bool:
        """当前是否应忽略悬停取词：整段翻译在途，或未固定的整段翻译弹窗仍在显示。"""
        if self._selection_pending:
            return True
        for popup in self._all_popups():
            if popup.isVisible() and not popup.is_pinned() and popup.kind() == "select":
                return True
        return False

    def _on_hover_detected(self, word: str, _x: int, _y: int) -> None:
        """主线程：悬停取词 → 后台查词典 / 翻译。

        整段翻译进行中或未固定的整段翻译弹窗仍显示时忽略悬停取词（用户正在阅读整段译文），
        等用户单击别处收起整段翻译后，悬停取词才重新生效。

        Args:
            word: 取到的单词 / 词语。
            _x: 鼠标 X 坐标（未使用）。
            _y: 鼠标 Y 坐标（未使用）。
        """
        if not bool(self._cfg.get("instant_enabled", False)):
            return
        if self._hover_blocked():
            return
        cleaned = str(word or "").strip()
        if not cleaned or self._hover_busy:
            return
        self._instant_seq += 1
        seq = self._instant_seq
        self._hover_busy = True
        QThreadPool.globalInstance().start(PoolTask(lambda: self._hover_worker(cleaned, seq)))

    def _hover_worker(self, word: str, seq: int = 0) -> None:
        """后台线程：查询单词释义与音标 → 投递弹窗内容（带朗读按钮）。

        Args:
            word: 要查询的单词 / 词语。
            seq: 触发序号（随结果回传，主线程据此丢弃过期结果）。
        """
        timeout_ms = int(self._cfg.get("popup_timeout_ms", 6000) or 6000)
        preferred = str(self._cfg.get("engine", "auto") or "auto")
        source_lang, target_lang = self._instant_pair(word)
        try:
            info = dictionary.lookup(word, source_lang, target_lang, preferred)
        except Exception as exc:  # noqa: BLE001 - 查询失败在弹窗中展示
            self.popup_ready.emit(
                word,
                i18n.t("instant.failed", error=str(exc) or exc.__class__.__name__),
                "",
                timeout_ms,
                True,
                "",
                word,
                source_lang,
                "word",
                seq,
            )
            return
        footer = i18n.t(
            "instant.footer",
            engine=info.engine_label,
            seconds=info.elapsed_ms / 1000.0,
            seconds_left=max(1, timeout_ms // 1000),
        )
        self.popup_ready.emit(
            word, info.translation, footer, timeout_ms, False, info.phonetic, word, source_lang, "word", seq
        )

    def _on_select_detected(self, _x: int, _y: int) -> None:
        """主线程：划选松手 → 后台取选中文本并翻译。

        Args:
            _x: 鼠标 X 坐标（未使用）。
            _y: 鼠标 Y 坐标（未使用）。
        """
        if not bool(self._cfg.get("instant_enabled", False)):
            return
        if self._select_busy:
            return
        self._instant_seq += 1
        seq = self._instant_seq
        self._select_busy = True
        self._selection_pending = True
        if self.float_window.isVisible():
            self.float_window.hide()
        self._hide_unpinned_popups()
        QThreadPool.globalInstance().start(PoolTask(lambda: self._select_worker(seq)))

    def _select_worker(self, seq: int = 0) -> None:
        """后台线程：取选中文本 -> 检测语言 -> 翻译 -> 投递弹窗内容（带朗读按钮）。

        翻译方向固定：中文译成英文，其他语言译成中文。自动关闭时长随文本长度增加
        （见 :func:`_selection_timeout_ms`），让用户有足够时间阅读整段译文。

        Args:
            seq: 触发序号（随结果回传，主线程据此丢弃过期结果）。
        """
        base_timeout_ms = int(self._cfg.get("popup_timeout_ms", 6000) or 6000)
        preferred = str(self._cfg.get("engine", "auto") or "auto")
        try:
            selected = win_input.copy_selection_text(500)
        except Exception as exc:  # noqa: BLE001 - 取词失败要优雅提示
            print("[instant] 取词失败: %s" % exc)
            selected = ""

        if not selected.strip():
            self.popup_ready.emit("", i18n.t("instant.no_text"), "", 1500, True, "", "", "", "select", seq)
            return

        source_lang, target_lang = self._instant_pair(selected)
        try:
            result = engines.translate_with_fallback(
                selected, source_lang, target_lang, preferred
            )
        except Exception as exc:  # noqa: BLE001 - 翻译失败在弹窗中展示
            timeout_ms = _selection_timeout_ms(base_timeout_ms, selected, "")
            self.popup_ready.emit(
                selected,
                i18n.t("instant.failed", error=str(exc) or exc.__class__.__name__),
                "",
                timeout_ms,
                True,
                "",
                selected,
                source_lang,
                "select",
                seq,
            )
            return

        timeout_ms = _selection_timeout_ms(base_timeout_ms, selected, result.text)
        footer = i18n.t(
            "instant.footer",
            engine=result.engine_label,
            seconds=result.elapsed_ms / 1000.0,
            seconds_left=max(1, timeout_ms // 1000),
        )
        try:
            history.record(selected, result.text, source_lang, target_lang, result.engine_key)
        except Exception:  # noqa: BLE001 - 历史记录失败不能影响弹窗
            pass
        self.popup_ready.emit(
            selected, result.text, footer, timeout_ms, False, "", selected, source_lang, "select", seq
        )

    def _on_popup_ready(
        self,
        original: str,
        body: str,
        footer: str,
        timeout_ms: int,
        is_error: bool,
        phonetic: str = "",
        speak_text: str = "",
        speak_lang: str = "",
        kind: str = "",
        seq: int = 0,
    ) -> None:
        """主线程：展示即时翻译弹窗（原文 / 音标 / 译文 / 朗读按钮）。

        Args:
            original: 原文。
            body: 主体文本。
            footer: 底部信息。
            timeout_ms: 自动关闭毫秒数。
            is_error: 是否为错误内容。
            phonetic: 音标 / 拼音。
            speak_text: 小喇叭要朗读的文本。
            speak_lang: 朗读文本的语言代码。
            kind: 内容类型（``"word"`` 悬停取词 / ``"select"`` 划选整段翻译）。
            seq: 触发序号；非 0 且与当前序号不一致时丢弃（已被新的取词 / 划选 / 关闭取代）。
        """
        if kind == "word":
            self._hover_busy = False
        elif kind == "select":
            self._select_busy = False
            self._selection_pending = False
        else:
            self._hover_busy = False
            self._select_busy = False
        if seq and seq != self._instant_seq:
            return
        if kind == "word" and self._hover_blocked():
            return
        self._active_popup().show_instant(
            original,
            body,
            footer,
            timeout_ms,
            is_error=is_error,
            phonetic=phonetic,
            speak_text=speak_text,
            speak_lang=speak_lang,
            kind=kind,
        )

    # -- 即时翻译弹窗管理（固定弹窗 + 新结果弹窗） --------------------------
    def _all_popups(self) -> List[PopupWindow]:
        """所有弹窗（主弹窗 + 主弹窗固定后创建的额外弹窗）。"""
        return [self.popup] + list(self._extra_popups)

    def _create_extra_popup(self) -> PopupWindow:
        """创建额外弹窗（与主弹窗同样的图标 / 主题 / 语言 / 朗读回调）。"""
        popup = PopupWindow(self._cfg)
        popup.setWindowIcon(self._icon)
        popup.apply_theme(self._theme_pref())
        popup.retranslate_ui()
        popup.set_voice(self._tts_voice())
        popup.speak_requested.connect(self._on_speak_requested)
        popup.voice_toggle_requested.connect(self._on_voice_toggle_clicked)
        self._extra_popups.append(popup)
        return popup

    def _active_popup(self) -> PopupWindow:
        """返回用于展示下一条结果的弹窗：主弹窗被固定时改用（或新建）额外弹窗。"""
        if self.popup.is_pinned() and self.popup.isVisible():
            for popup in self._extra_popups:
                if popup.isVisible() and not popup.is_pinned():
                    return popup
            return self._create_extra_popup()
        return self.popup

    def _hide_unpinned_popups(self, keep_kind: str = "") -> None:
        """隐藏未固定的弹窗，并清理已经隐藏的额外弹窗。

        Args:
            keep_kind: 非空时保留该内容类型的未固定弹窗（例如 ``"select"`` 保留整段翻译弹窗）。
        """
        for popup in self._all_popups():
            if popup.is_pinned() and popup.isVisible():
                continue
            if keep_kind and popup.kind() == keep_kind:
                continue
            popup.hide()
        kept: List[PopupWindow] = []
        for popup in self._extra_popups:
            if popup.isVisible() and (popup.is_pinned() or (keep_kind and popup.kind() == keep_kind)):
                kept.append(popup)
            else:
                popup.hide()
                popup.deleteLater()
        self._extra_popups = kept

    def _hide_all_popups(self) -> None:
        """隐藏所有弹窗（包括固定状态的弹窗），关闭即时翻译时调用。"""
        for popup in self._all_popups():
            popup.hide()
        for popup in self._extra_popups:
            popup.deleteLater()
        self._extra_popups = []

    # -- 朗读（离线语音合成） ----------------------------------------------
    def _tts_settings(self) -> Dict[str, Any]:
        """读取 ``speech.tts`` 配置段（缺失时补默认值并写回配置字典）。"""
        speech_cfg = self._cfg.get("speech")
        if not isinstance(speech_cfg, dict):
            speech_cfg = {}
            self._cfg["speech"] = speech_cfg
        tts = speech_cfg.get("tts")
        if not isinstance(tts, dict):
            tts = {"enabled": True, "voice": "female"}
            speech_cfg["tts"] = tts
        return tts

    def _tts_voice(self) -> str:
        """当前朗读声音：``female`` 或 ``male``。"""
        voice = str(self._tts_settings().get("voice", "female") or "female").strip().lower()
        return "male" if voice == "male" else "female"

    def _on_voice_toggle_clicked(self) -> None:
        """弹窗「女声 / 男声」按钮：切换朗读声音并保存，屏幕中央提示当前声音。"""
        tts = self._tts_settings()
        new_voice = "female" if self._tts_voice() == "male" else "male"
        tts["voice"] = new_voice
        try:
            config.save_config(self._cfg)
        except Exception:  # noqa: BLE001 - 保存失败不影响本次切换
            pass
        for popup in self._all_popups():
            popup.set_voice(new_voice)
        label = i18n.t("popup.voice_male" if new_voice == "male" else "popup.voice_female")
        self.toast.show_message(i18n.t("toast.voice", voice=label))

    def _on_speak_requested(self, text: str, lang: str) -> None:
        """弹窗小喇叭：后台合成并播放朗读语音。

        Args:
            text: 要朗读的文本。
            lang: 朗读文本的语言代码。
        """
        cleaned = str(text or "").strip()
        if not cleaned:
            return
        if not bool(self._tts_settings().get("enabled", True)):
            self._on_speak_failed(i18n.t("voice.tts.err_not_ready"))
            return
        voice = self._tts_voice()
        speech_cfg = self._cfg.get("speech") if isinstance(self._cfg.get("speech"), dict) else {}
        QThreadPool.globalInstance().start(
            PoolTask(lambda: self._speak_worker(cleaned, lang, voice, speech_cfg))
        )

    def _speak_worker(self, text: str, lang: str, voice: str, speech_cfg: Dict[str, Any]) -> None:
        """后台线程：离线合成语音并播放；失败时把错误文案投递到主线程。

        Args:
            text: 要朗读的文本。
            lang: 语言代码。
            voice: 朗读声音（``female`` / ``male``）。
            speech_cfg: ``speech`` 配置段。
        """
        try:
            wav = speech.synthesize_speech(text, lang, voice, speech_cfg)
            speech.play_wav(wav)
        except Exception as exc:  # noqa: BLE001 - 朗读失败用提示条告知
            self.speak_failed.emit(str(exc) or exc.__class__.__name__)

    def _on_speak_failed(self, message: str) -> None:
        """主线程：朗读失败时在屏幕中央提示原因。

        Args:
            message: 错误文案。
        """
        self.toast.show_message(str(message or i18n.t("voice.tts.err_failed", error="")), 1800)


# ---------------------------------------------------------------------------
# 离屏自检
# ---------------------------------------------------------------------------
def _run_check(app: QApplication, controller: AppController) -> int:
    """--check 模式：构造并显示全部 UI 对象，跑一轮事件处理后退出。

    Args:
        app: Qt 应用实例。
        controller: 控制器实例。

    Returns:
        进程退出码（0 表示自检通过）。
    """
    try:
        controller._refresh_menu()
        app.processEvents()

        pair0 = controller._current_pair()
        direction_auto0 = bool(controller._cfg.get("direction_auto", True))

        controller.float_window.activate(0)
        app.processEvents()
        # 语言徽标（点击切换方向）：切一次再切回来，config.json 复原
        controller.float_window.swap_languages()
        app.processEvents()
        controller.float_window.swap_languages()
        app.processEvents()

        # 新增窗口形态自检：语言菜单切换、收起/展开、钉住开关（全部还原，config 复原）
        float_window = controller.float_window
        source0, target0 = float_window._lang_pair()
        float_window.set_language_pair("zh-CN", "ms")
        app.processEvents()
        float_window.set_language_pair(source0, target0)
        app.processEvents()
        expanded_height = float_window.height()
        float_window.set_collapsed(True)
        app.processEvents()
        assert float_window.is_collapsed() and float_window.height() < expanded_height, "收起未生效"
        float_window.set_collapsed(False)
        app.processEvents()
        assert not float_window.is_collapsed() and float_window.height() >= expanded_height - 2, "展开未恢复"
        pinned0 = float_window.is_pinned()
        float_window._input_edit.setPlainText("钉住测试文本")
        app.processEvents()
        float_window.set_pinned(not pinned0)
        app.processEvents()
        assert float_window._input_edit.toPlainText() == "钉住测试文本", "切换钉住清空了输入文本"
        assert float_window._edges_at(QPoint(1, 1)) == 0, "钉住后仍可拖动缩放边框"
        float_window.set_pinned(pinned0)
        app.processEvents()
        assert float_window._input_edit.toPlainText() == "钉住测试文本", "取消钉住清空了输入文本"
        assert not float_window.is_pinned() or float_window._edges_at(QPoint(1, 1)) == 0

        # 清空 / 恢复自检（临时切到同语言方向避免触发真实网络翻译，稍后统一恢复方向）
        float_window._cfg["source_lang"] = "zh-CN"
        float_window._cfg["target_lang"] = "zh-CN"
        float_window.refresh_lang_badge()
        float_window.activate(0)
        float_window._recent_texts.clear()
        float_window._restore_index = 0
        float_window._input_edit.setPlainText("第一条")
        assert float_window.clear_input() is True
        assert float_window._input_edit.toPlainText() == ""
        float_window._input_edit.setPlainText("第二条")
        assert float_window.clear_input() is True
        assert float_window.recent_texts() == ["第一条", "第二条"], "清空未把文本存入恢复栈"
        assert float_window.restore_recent() is True
        assert float_window._input_edit.toPlainText() == "第二条", "恢复未取回最近一次文本"
        assert float_window.restore_recent() is True
        assert float_window._input_edit.toPlainText() == "第一条", "恢复未按输入顺序继续回退"
        assert float_window._voice_btn.toolTip() == i18n.t(
            "float.tip.voice", key=float_window._voice_hotkey_label()
        ), "麦克风按钮提示异常"
        assert float_window._clear_btn.toolTip() == i18n.t("float.tip.clear"), "清空按钮提示异常"
        assert float_window._restore_btn.toolTip().startswith(
            i18n.t("float.tip.restore").split("（")[0].split(" (")[0]
        ), "恢复按钮提示异常"
        float_window.hide()
        app.processEvents()

        # 上面的手动切换会把 direction_auto 置为 False：恢复原方向与原设置（config 复原）
        controller._cfg["source_lang"], controller._cfg["target_lang"] = pair0
        controller._cfg["direction_auto"] = direction_auto0
        float_window.refresh_lang_badge()
        config.save_config(controller._cfg)
        app.processEvents()

        controller.popup.show_content(
            "你好世界",
            "Hello, world",
            "彩云小译 · 0.9s · 6 秒后自动关闭",
            1200,
            False,
        )
        app.processEvents()
        controller.popup.hide()
        app.processEvents()

        # 可选联网探针：CC_CHECK_TRANSLATE=1 时真实翻译一句（zh -> ms，走 MyMemory），
        # 用于验证打包后的 exe 内引擎与网络栈可用。
        if os.environ.get("CC_CHECK_TRANSLATE") == "1":
            result = engines.translate_with_fallback("你好，欢迎使用 DeltosInput。", "zh-CN", "ms", "auto")
            print("[check] translate: %s | %s | %.0fms" % (result.engine_key, result.text, result.elapsed_ms))

        # 界面语言切换自检：先切中文再切到 English，最后切回原设置（config 复原）
        # 先切中文是为了保证下一步切 English 一定发生语言切换并重置状态栏文案
        # （配置本来就是英文界面时，直接 apply_ui_language("en") 不会重置状态栏）。
        ui_cfg0 = controller._cfg.get("ui")
        lang0 = str(ui_cfg0.get("lang", "auto") if isinstance(ui_cfg0, dict) else "auto")
        controller.apply_ui_language("zh")
        app.processEvents()
        controller.apply_ui_language("en")
        app.processEvents()
        assert "Open Floating Window" in controller._action_float.text(), "英文菜单未生效"
        assert float_window.windowTitle() == "DeltosInput · Write & Translate", "英文标题未生效"
        assert float_window._status.text() == "Ready", "英文状态栏未生效"
        controller.apply_ui_language(lang0)
        app.processEvents()
        assert float_window.windowTitle() == i18n.t("app.title"), "界面语言未恢复"
        assert float_window._menu_btn.toolTip() == i18n.t("float.tip.menu"), "菜单按钮提示异常"
        assert float_window._context_menu is controller._menu, "浮窗未挂载共用菜单"
        assert controller._action_direction_auto is not None, "菜单缺少自动方向开关"
        auto_src, auto_tgt = engines.auto_direction_pair()
        assert (
            auto_src in engines.LANGUAGES
            and auto_tgt in engines.LANGUAGES
            and auto_src != auto_tgt
        ), "自动方向异常"

        # 界面风格自检：默认 Apple 风格 + 菜单毛玻璃；切到赛博风再切回原设置（config 复原）
        theme0 = controller._theme_pref()
        assert themes.DEFAULT_THEME == "apple", "默认风格应为 Apple 风格"
        assert getattr(controller._menu, "_cc_glass_hooked", False), "主菜单未启用毛玻璃"
        assert getattr(float_window._lang_menu, "_cc_glass_hooked", False), "语言菜单未启用毛玻璃"
        assert "QMenu::item:selected" in controller._menu.styleSheet(), "菜单毛玻璃样式未生效"
        controller.apply_theme("cyberpunk")
        app.processEvents()
        assert "#00E5FF" in float_window.styleSheet(), "界面风格未生效"
        assert themes.palette("cyberpunk")["menu_bg"] in controller.popup.styleSheet(), (
            "即时翻译弹窗风格未同步"
        )
        assert "rgba(12, 19, 34, 160)" in controller._menu.styleSheet(), "菜单毛玻璃未随风格切换"
        controller.apply_theme(theme0)
        app.processEvents()
        assert float_window.styleSheet() == themes.float_qss(theme0), "界面风格未恢复"
        assert controller._menu.styleSheet() == themes.menu_qss(theme0), "菜单样式未恢复"
        assert float_window._lang_menu.styleSheet() == themes.menu_qss(theme0), "语言菜单样式未恢复"

        # 快捷键设置对话框自检：构造、默认值、错误提示（不触碰真实热键）
        assert controller._action_hotkeys is not None, "菜单缺少快捷键设置"
        dialog = HotkeyDialog(
            None,
            controller._cfg.get("float_hotkey", "F9"),
            controller._cfg.get("instant_hotkey", "F8"),
            theme0,
            voice_key=controller._cfg.get("voice_hotkey", "F10"),
        )
        dialog.reset_defaults()
        assert dialog.values() == ("F9", "F8", "F10"), "快捷键默认值异常"
        assert len(controller._display_keys()) == 3, "热键展示数量异常"
        assert speech.language_for("zh-CN") == "zh", "语音语言映射异常"
        dialog.show_error("check")
        dialog.deleteLater()
        app.processEvents()

        # v0.7.0 自检：即时翻译（悬停取词 / 音标 / 朗读 / 女声男声 / 屏幕中央提示）
        assert controller._action_select.isCheckable(), "即时翻译菜单项应可勾选"
        assert controller._action_select.text() == i18n.t("menu.instant", key=controller._display_keys()[1]), "即时翻译菜单文案异常"
        assert "hunyuan" in engines.ENGINES and engines.AUTO_ORDER[0] == "hunyuan", "腾讯混元引擎未注册或未排在自动回退首位"
        assert engines.engine_label("hunyuan") == i18n.t("engine.label.hunyuan"), "混元引擎标签异常"
        popup_probe = controller.popup
        popup_probe.show_instant("hello", "int. 喂，你好", "有道词典 · 0.2s · 6 秒后自动关闭", 1200, False, "美 /həˈloʊ/", "hello", "en")
        app.processEvents()
        assert popup_probe._phonetic_label.text() == "美 /həˈloʊ/" and popup_probe._phonetic_label.isVisibleTo(popup_probe), "弹窗音标行未显示"
        assert popup_probe.speak_text() == "hello" and popup_probe._action_row.isVisibleTo(popup_probe), "弹窗朗读工具条未显示"
        assert popup_probe._speak_btn.icon().isNull() is False, "小喇叭图标未绘制"
        popup_probe.set_voice("male")
        assert popup_probe.voice() == "male" and popup_probe._voice_btn.text() == i18n.t("popup.voice_male"), "朗读声音切换异常"
        popup_probe.set_voice("female")
        popup_probe.hide()
        app.processEvents()
        controller.toast.show_message(i18n.t("toast.feature_on", name=i18n.t("feature.instant")), 1000)
        app.processEvents()
        assert controller.toast.message() == i18n.t("toast.feature_on", name=i18n.t("feature.instant")), "屏幕中央提示文案异常"
        controller.toast.hide_now()
        assert not win_uia._normalize_word(" hello, ").startswith(" ") and win_uia._normalize_word("hello") == "hello", "取词规整异常"
        assert win_uia._normalize_word("a b") == "" and win_uia._normalize_word("123") == "", "取词过滤异常"
        assert isinstance(win_mouse.is_left_button_down(), bool), "鼠标左键状态查询异常"
        assert callable(dictionary.lookup) and dictionary.WordInfo().word == "", "词典模块异常"

        # 历史记录对话框自检：用内存样例构造（不读写真实 history.json）
        sample = [
            {
                "id": "check0001",
                "ts": 1766000000,
                "src": "zh-CN",
                "tgt": "en",
                "text": "你好 😀",
                "translated": "Hello 😀",
                "engine": "caiyun",
            }
        ]
        history_dialog = HistoryDialog(None, theme0, entries=sample)
        assert history_dialog.entry_count() == 1, "历史记录列表未加载"
        assert history_dialog.selected_entry() is not None, "历史记录默认未选中"
        history_dialog.set_query("hello")
        assert history_dialog.entry_count() == 1, "历史记录搜索大小写不敏感匹配失败"
        history_dialog.set_query("no-such-text")
        assert history_dialog.entry_count() == 0, "历史记录搜索过滤失败"
        # 单击记录直接填入：entry_activated 携带该条记录
        history_dialog.set_query("")
        activated = []
        history_dialog.entry_activated.connect(activated.append)
        assert history_dialog.activate_row(0) is True
        assert len(activated) == 1 and activated[0]["text"] == "你好 😀", "单击历史记录未触发填入"
        history_dialog.deleteLater()
        app.processEvents()

        # Emoji 面板与新增图标自检（不写配置）
        assert float_window._emoji_panel.emoji_buttons(), "Emoji 面板为空"
        for kind in ("emoji", "history", "mic", "clear", "restore"):
            assert not ui_float._paint_icon(kind, "#6B7280").isNull(), "图标 %s 绘制失败" % kind
        assert len(engines.LANGUAGES) == 18, "语言数量异常"
        assert engines.is_rtl("ar") and not engines.is_rtl("en"), "RTL 判定异常"
        assert [a.data() for a in float_window._lang_src_menu.actions()] == list(
            engines.LANGUAGE_MENU_ORDER
        ), "语言菜单未按首字母顺序排列"

        # v0.6.0 自检：自定义翻译引擎对话框 / 入口 / Mozhi / 译文侧自适应高度
        assert "mozhi" in engines.ENGINES and "mozhi" in engines.AUTO_ORDER, "Mozhi 引擎未注册"
        engine_dialog = ui_engines.EngineManagerDialog(None, [], theme0)
        tpl_index = engine_dialog._tpl_combo.findData("deepl_free")
        assert tpl_index >= 0, "自定义引擎对话框缺少 DeepL 模板"
        engine_dialog._tpl_combo.setCurrentIndex(tpl_index)
        engine_dialog._add_from_template()
        engine_dialog.set_field("api_key", "check:fx")
        assert engine_dialog.save() is True, "自定义引擎对话框模板校验未通过"
        assert engine_dialog.specs()[0]["key"] == "deepl_free", "自定义引擎对话框保存结果异常"
        engine_dialog.deleteLater()
        app.processEvents()
        assert controller._action_engine_custom is not None, "菜单栏缺少自定义翻译引擎入口"
        assert (
            controller._engine_menu.actions()[-1].text() == i18n.t("menu.engine_custom")
        ), "引擎子菜单底部缺少自定义入口"
        custom_index = float_window._engine_combo.findData(ui_float._CUSTOM_ENGINE_ITEM)
        assert custom_index == float_window._engine_combo.count() - 1, "引擎下拉底部缺少自定义入口"
        min_body = float_window._min_body_height()
        float_window._preview.setPlainText("\n".join("line %d" % i for i in range(6)))
        float_window._fit_body()
        assert float_window._body_h > min_body, "译文预览区未随内容自动增高"
        float_window._preview.clear()
        float_window._fit_body()

        # v0.6.0 自检：本地离线语音（状态 / 引导对话框 / 语音设置对话框 / 菜单入口 / 麦克风检测）
        import local_speech

        assert controller._action_speech is not None, "菜单缺少语音输入设置"
        assert controller._action_speech.text() == i18n.t("menu.speech_settings"), "语音设置菜单文案异常"
        assert speech.list_microphones() == speech.list_microphones(), "麦克风检测不稳定"
        local_cfg = dict(controller._cfg.get("speech") or {}).get("local") or {}
        local_state = local_speech.status(local_cfg)
        assert set(("ready", "runtime_ready", "model_ready", "models_root")) <= set(local_state), "本地语音状态缺字段"
        setup_dialog = ui_speech.SpeechSetupDialog(None, controller._cfg.get("speech") or {}, theme0)
        assert setup_dialog._download_btn.isEnabled(), "语音引导对话框下载按钮不可用"
        assert local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE).endswith("MB"), "下载体积文案异常"
        setup_dialog.show()
        app.processEvents()
        if local_state["ready"]:
            assert setup_dialog.is_installed(), "模型已就绪时引导对话框应直接显示可用"
        setup_dialog.reject()
        setup_dialog.deleteLater()
        app.processEvents()
        settings_dialog = ui_speech.SpeechSettingsDialog(None, controller._cfg.get("speech") or {}, theme0)
        assert settings_dialog._engine_combo.findData("auto") == 0, "语音设置缺少自动引擎选项"
        assert settings_dialog._engine_combo.findData("local") >= 0, "语音设置缺少本地引擎选项"
        settings_dialog.show()
        app.processEvents()
        settings_dialog._fields["max_seconds"].setText("1")
        assert settings_dialog.save() is False, "语音设置未校验最长录音秒数"
        settings_dialog._fields["max_seconds"].setText("60")
        assert settings_dialog.save() is True, "语音设置保存校验失败"
        saved_speech = settings_dialog.result_settings()
        assert saved_speech["engine"] in ("auto", "local", "openai"), "语音设置引擎结果异常"
        assert saved_speech["local"].get("enabled") is True, "语音设置本地开关异常"
        settings_dialog.reject()
        settings_dialog.deleteLater()
        app.processEvents()
        if local_state["ready"]:
            # 本地模型已安装（离线包 / 已下载）：真实跑一遍本地识别链路（合成 0.2 秒静音 WAV，不依赖麦克风）
            import io as _io
            import wave as _wave

            buf = _io.BytesIO()
            with _wave.open(buf, "wb") as writer:
                writer.setnchannels(1)
                writer.setsampwidth(2)
                writer.setframerate(16000)
                writer.writeframes(b"\x00\x00" * 3200)
            silence = buf.getvalue()
            local_engine = speech.SPEECH_ENGINES.get("local")
            assert local_engine is not None and local_engine.available(), "本地语音引擎未注册或不可用"
            assert speech.max_record_seconds("local") > 0, "本地语音最长录音秒数异常"
            text = local_engine.transcribe(silence, "zh")
            assert isinstance(text, str), "本地语音识别返回类型异常"
            print("[check] local speech engine OK (model=%s, silence_text=%r)" % (local_speech.MODEL_NAME, text))
        if local_state.get("tts_ready"):
            # 朗读模型已安装：真实合成一句并校验 WAV 头（不实际播放）
            tts_wav = speech.synthesize_speech("你好，欢迎使用。", "zh-CN", "female", controller._cfg.get("speech") or {})
            assert tts_wav[:4] == b"RIFF" and len(tts_wav) > 1000, "离线朗读合成结果异常"
            print("[check] local read-aloud OK (model=%s, wav_bytes=%d)" % (local_speech.TTS_MODEL_NAME, len(tts_wav)))
        else:
            print("[check] local read-aloud model missing (expected in lightweight package)")

        controller.shutdown()
    except Exception as exc:  # noqa: BLE001 - 自检失败要给出明确退出码
        print("[check] FAILED: %s: %s" % (exc.__class__.__name__, exc))
        return 1
    print("[check] OK: 图标/菜单/托盘/浮窗/弹窗对象构造与显示正常")
    return 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main(argv: Optional[list] = None) -> int:
    """程序入口。

    Args:
        argv: 命令行参数列表，默认取 sys.argv。

    Returns:
        进程退出码。
    """
    arguments = list(sys.argv if argv is None else argv)
    check_mode = "--check" in arguments
    # 控制台 / 管道输出统一 UTF-8，避免非 UTF-8 代码页（如 cp1252）下 --check 打印中文报错
    i18n.ensure_utf8_streams()

    app = QApplication(arguments)
    app.setQuitOnLastWindowClosed(False)
    # 浮窗翻译与即时翻译共用一个全局线程池，最多 1 个并发任务，
    # 避免连续输入时堆积大量线程与并发请求。
    configure_pool(2)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(load_app_icon())
    app.setFont(QFont("Microsoft YaHei UI", 10))

    cfg = config.load_config()
    ui_cfg = cfg.get("ui")
    i18n.set_language(ui_cfg.get("lang", "auto") if isinstance(ui_cfg, dict) else "auto")
    engines.configure_openai(cfg.get("openai") or {})
    engines.configure_custom_engines(cfg.get("custom_engines") or [])
    speech.configure_speech(cfg.get("speech") or {})

    # 允许用环境变量换一个互斥体名（自检/测试时可在已运行实例旁边再跑一个 --check）
    mutex_name = os.environ.get("CC_MUTEX_NAME", "").strip() or MUTEX_NAME
    acquired, _mutex = acquire_single_instance(mutex_name)
    if not acquired:
        if not check_mode:
            QMessageBox.information(
                None,
                APP_NAME,
                i18n.t("notify.already_running", app=APP_NAME),
            )
        return 1

    controller = AppController(app, cfg)

    if check_mode:
        return _run_check(app, controller)

    controller.start()
    app.aboutToQuit.connect(controller.shutdown)
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
