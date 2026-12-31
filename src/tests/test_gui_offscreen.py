"""GUI 离屏测试（QT_QPA_PLATFORM=offscreen）。

覆盖：FloatWindow / PopupWindow 构造与渲染属性、输入防抖→预览更新、清空输入、
generation 丢弃过期结果、Enter/Ctrl+Enter/Shift+Enter/Esc 行为、引擎下拉切换、
标题栏语言菜单、输入行数自适应高度、收起/展开、钉住开关、边框拖动缩放。

所有翻译均由假引擎提供，不依赖真实网络。
"""

from __future__ import annotations

import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QGuiApplication, QIcon, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

import config
import engines
import i18n
import themes
import ui_float
import ui_popup
import win_input


# ---------------------------------------------------------------------------
# 基础设施
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _clean_engine_cache():
    engines.clear_cache()
    yield
    engines.clear_cache()


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    """测试配置：防抖缩短到 50ms，并把配置写盘重定向到 tmp_path。"""
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    data = dict(config.DEFAULT_CONFIG)
    data["debounce_ms"] = 50
    data["engine"] = "caiyun"
    data["openai"] = dict(config.DEFAULT_CONFIG["openai"])
    data["window"] = dict(config.DEFAULT_CONFIG["window"])
    return data


class StubEngine:
    """可控的翻译引擎替身：按文本返回不同译文，可指定延迟。"""

    def __init__(self, key="caiyun", label="彩云小译", delays=None, prefix=""):
        self.key = key
        self.label = label
        self._delays = delays or {}
        self._prefix = prefix
        self.calls = []

    def available(self):
        return True

    def translate(self, text, src, tgt):
        self.calls.append(text)
        delay = self._delays.get(text, self._delays.get("*", 0.0))
        if delay:
            time.sleep(delay)
        return "%s%s" % (self._prefix, text.upper())


class FailingEngine:
    """总是抛 EngineError 的引擎替身。"""

    def __init__(self, key, label, message="boom"):
        self.key = key
        self.label = label
        self.message = message
        self.calls = []

    def available(self):
        return True

    def translate(self, text, src, tgt):
        self.calls.append(text)
        raise engines.EngineError(self.message)


def wait_until(app, predicate, timeout=3.0):
    """反复处理事件直到条件成立或超时。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


@pytest.fixture
def paste_recorder(monkeypatch):
    """拦截 win_input.paste_to_window，记录上屏调用而不注入真实按键。"""
    calls = []

    def _fake_paste(hwnd, text, auto_enter=True):
        calls.append({"hwnd": hwnd, "text": text, "auto_enter": auto_enter})
        return True

    monkeypatch.setattr(win_input, "paste_to_window", _fake_paste)
    return calls


def install_engine(monkeypatch, engine, key=None):
    """把替身引擎注册进 ENGINES 表。"""
    monkeypatch.setitem(engines.ENGINES, key or engine.key, engine)
    return engine


def translate_into(app, window, text, expect=None):
    """在浮窗里输入文本并等待预览出现（或匹配 expect）。"""
    window._input_edit.setPlainText(text)
    predicate = (lambda: window._preview.toPlainText() == expect) if expect else (
        lambda: bool(window._preview.toPlainText().strip())
    )
    assert wait_until(app, predicate, 4.0), (
        "预览未更新，当前=%r，状态=%r" % (window._preview.toPlainText(), window._status.text())
    )


# ---------------------------------------------------------------------------
# 构造与静态渲染属性
# ---------------------------------------------------------------------------
def test_placeholder_fits_or_elides_with_ellipsis(qapp):
    """占位文案放得下就完整显示，放不下时右侧省略（以 … 结尾），绝不出现硬截断。"""
    import ui_float

    edit = ui_float._InputEdit()
    edit.resize(90, 40)
    edit.show()
    qapp.processEvents()
    full = i18n.t("float.placeholder.generic")
    fitted = ui_float._fit_placeholder_text(edit, full)
    assert fitted.endswith("…")
    assert fitted != full
    edit.resize(640, 40)
    qapp.processEvents()
    assert ui_float._fit_placeholder_text(edit, full) == full
    edit.hide()
    edit.deleteLater()
    qapp.processEvents()


def test_float_window_builds(qapp, cfg):
    window = ui_float.FloatWindow(cfg)

    assert window.windowTitle() == "DeltosInput · 边写边译"
    assert bool(window.windowFlags() & Qt.WindowType.FramelessWindowHint)
    # 默认不钉住：不强制置顶，点到浏览器等窗口后自动退到后面（不挡页面）
    assert not bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    assert window.is_pinned() is False
    assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    # 默认宽度 = 配置宽度；标题栏内容（徽标 / 下拉框 / 图标按钮）放不下时自动加宽
    assert window.width() == max(cfg["window"]["width"], window._min_window_width())
    # 初始高度 = 两行输入区的紧凑高度（不再是固定的 280 大窗）
    window.show()
    qapp.processEvents()
    assert window._body.height() == window._min_body_height()
    assert window._body.height() < window._max_body_height()
    assert window.height() < 220
    assert window.height() >= window.minimumHeight()
    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_float_window_has_all_controls(qapp, cfg):
    window = ui_float.FloatWindow(cfg)

    combo = window._engine_combo
    assert combo.count() == len(engines.ENGINE_LABELS) + 2
    assert [combo.itemData(i) for i in range(combo.count())] == [
        "auto",
        "caiyun",
        "hunyuan",
        "mymemory",
        "google",
        "mozhi",
        "openai",
        None,
        "__custom_engine__",
    ]
    assert combo.currentData() == "caiyun"
    assert window._status.text() == "就绪"

    hint = window.findChild(QLabel, "hintLabel")
    assert hint is not None
    assert "Enter 上屏并发送" in hint.text()
    assert "Ctrl+Enter" in hint.text()
    assert "Shift+Enter" in hint.text()
    assert "Esc" in hint.text()

    title = window.findChild(QLabel, "titleLabel")
    assert title is not None and title.text() == "DeltosInput · 边写边译"
    badge = window.findChild(QPushButton, "langBadge")
    assert badge is not None and "中文" in badge.text() and "English" in badge.text()
    assert "⇄" in badge.text()

    assert window._input_placeholder_full == "输入中文，右侧显示英文…"
    assert window._input_edit.placeholderText()
    assert window._preview.isReadOnly()
    assert window._input_edit.acceptRichText() is False

    # 新增的窗口形态控件：纯图标按钮（无文字，鼠标悬停 tooltip 显示名称）
    for button in (
        window._lang_btn,
        window._emoji_btn,
        window._voice_btn,
        window._clear_btn,
        window._restore_btn,
        window._pin_btn,
        window._collapse_btn,
        window._history_btn,
        window._menu_btn,
        window._close_btn,
    ):
        assert button.objectName() == "iconBtn"
        assert button.text() == ""
        assert not button.icon().isNull()
        assert button.toolTip()
        assert button.width() == button.height() == ui_float._ICON_BTN_SIZE
    assert window._lang_btn.toolTip() == "选择语言"
    assert window._pin_btn.isCheckable() and window._pin_btn.toolTip() == "钉住（置顶并锁定位置）"
    assert window._collapse_btn.toolTip() == "收起为标题栏"
    assert window._engine_combo.toolTip() == "翻译引擎"
    assert window._voice_btn.toolTip() == "语音输入（F10）"
    assert window._clear_btn.toolTip() == "清空输入"
    assert window._restore_btn.toolTip() == "恢复（暂无可恢复的文本）"
    assert window._voice_countdown.objectName() == "voiceCountdown"
    assert window._voice_countdown.isHidden()
    window.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 窗口形态：语言菜单 / 自动高度 / 收起展开 / 钉住 / 拖动缩放
# ---------------------------------------------------------------------------
def test_title_bar_icons_render_non_empty(qapp):
    for kind in (
        "globe",
        "emoji",
        "history",
        "menu",
        "mic",
        "clear",
        "restore",
        "pin",
        "chevron_up",
        "chevron_down",
        "close",
    ):
        pixmap = ui_float._paint_icon(kind, "#6B7280")
        assert not pixmap.isNull()
        assert pixmap.width() == int(ui_float._ICON_SIZE * 2)
        image = pixmap.toImage()
        painted = sum(
            1
            for x in range(image.width())
            for y in range(image.height())
            if image.pixelColor(x, y).alpha() > 0
        )
        assert painted > 20, "图标 %s 几乎没画出内容" % kind
    # 钉住图标勾选态为蓝色、未勾选为灰色
    icon = ui_float._icon_for("pin", themes.icon_colors("system"))
    off = icon.pixmap(ui_float._ICON_SIZE, ui_float._ICON_SIZE, QIcon.Mode.Normal, QIcon.State.Off)
    on = icon.pixmap(ui_float._ICON_SIZE, ui_float._ICON_SIZE, QIcon.Mode.Normal, QIcon.State.On)
    assert not off.isNull() and not on.isNull()


def test_lang_menu_lists_all_languages_in_chinese(qapp, cfg):
    window = ui_float.FloatWindow(cfg)

    # 顶层：源语言 / 目标语言两个子菜单，各自列出 18 种语言
    assert [a.text() for a in window._lang_menu.actions()] == ["源语言", "目标语言"]
    src_labels = [a.text() for a in window._lang_src_menu.actions()]
    tgt_labels = [a.text() for a in window._lang_tgt_menu.actions()]
    assert len(src_labels) == len(tgt_labels) == len(engines.LANGUAGES) == 18
    assert src_labels == [
        "阿拉伯语", "孟加拉语", "简体中文", "繁體中文", "English", "菲律宾语",
        "法语", "德语", "印地语", "印尼语", "日本語", "韩语", "马来语",
        "葡萄牙语", "西班牙语", "泰语", "土耳其语", "越南语",
    ]
    # 排列顺序 = 按英文语言名首字母（A–Z）
    assert [a.data() for a in window._lang_src_menu.actions()] == list(engines.LANGUAGE_MENU_ORDER)
    assert [a.data() for a in window._lang_tgt_menu.actions()] == list(engines.LANGUAGE_MENU_ORDER)
    assert [engines.LANGUAGES[c] for c in engines.LANGUAGE_MENU_ORDER] == sorted(
        engines.LANGUAGES.values(), key=str.lower
    )
    assert "Bahasa" not in "".join(src_labels) and "Filipino" not in "".join(src_labels)

    # 当前方向勾选：默认 zh-CN -> en
    window._sync_lang_menu()
    assert [c for c, a in window._src_actions.items() if a.isChecked()] == ["zh-CN"]
    assert [c for c, a in window._tgt_actions.items() if a.isChecked()] == ["en"]

    # 点选目标语言「马来语」→ 只改目标语言 + 写配置 + 刷新徽标
    window._tgt_actions["ms"].trigger()
    qapp.processEvents()
    assert window._lang_pair() == ("zh-CN", "ms")
    assert window._lang_badge.text() == "简体中文%s马来语" % engines.SWAP_SYMBOL
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["target_lang"] == "ms"

    # 点选源语言「泰语」→ 只改源语言，目标语言保持马来语
    window._src_actions["th"].trigger()
    qapp.processEvents()
    assert window._lang_pair() == ("th", "ms")

    # 目标语言选到与源语言相同（泰语）→ 自动对调
    window._tgt_actions["th"].trigger()
    qapp.processEvents()
    assert window._lang_pair() == ("ms", "th")

    # 徽标反向
    window.swap_languages()
    qapp.processEvents()
    assert window._lang_pair() == ("th", "ms")
    assert window._lang_badge.text() == "泰语%s马来语" % engines.SWAP_SYMBOL
    window.deleteLater()
    qapp.processEvents()


def test_theme_switch_updates_stylesheet_and_icons(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    # 默认 Apple 风格：浅灰面板 + 12px 圆角
    assert window._theme == "apple"
    assert "#F5F5F7" in window.styleSheet()
    assert "border-radius: 12px" in window.styleSheet()

    # 语言菜单（含子菜单）启用了毛玻璃：透明背景属性 + 菜单样式表
    for menu in (window._lang_menu, window._lang_src_menu, window._lang_tgt_menu):
        assert getattr(menu, "_cc_glass_hooked", False)
        assert menu.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        assert "QMenu::item:selected" in menu.styleSheet()
        assert themes.palette("apple")["glass_bg"] in menu.styleSheet()

    window.apply_theme("pixel")
    qapp.processEvents()
    assert window._theme == "pixel"
    assert "#1A1C2C" in window.styleSheet()
    assert "border-radius: 0px" in window.styleSheet()
    assert "#94B0C2" in window._status.styleSheet()
    assert themes.palette("pixel")["glass_bg"] in window._lang_menu.styleSheet()
    assert not window._lang_btn.icon().isNull()
    assert not window._collapse_btn.icon().isNull()

    # 未知风格回退默认 Apple 风格
    window.apply_theme("no-such-theme")
    assert window._theme == "apple"
    assert "#F5F5F7" in window.styleSheet()
    window.deleteLater()
    qapp.processEvents()


def test_english_ui_widens_window_so_badge_is_not_clipped(qapp, cfg):
    """英文界面文案更长（Chinese (Simplified) ⇄ English）：徽标与下拉框不被压缩，窗口自动加宽。"""
    i18n.set_language("en")
    window = ui_float.FloatWindow(cfg)
    window.retranslate_ui()
    window.show()
    qapp.processEvents()
    badge = window._lang_badge
    combo = window._engine_combo
    assert badge.text() == "Chinese (Simplified)%sEnglish" % engines.SWAP_SYMBOL
    assert badge.width() >= badge.sizeHint().width()
    assert combo.width() >= combo.sizeHint().width()
    en_width = window.width()
    assert en_width >= 640
    assert en_width >= window._min_window_width()

    # 切回中文：文案变短，窗口收回（配置宽度或标题栏最小宽度中的较大者），徽标仍完整显示
    i18n.set_language("zh")
    window.retranslate_ui()
    qapp.processEvents()
    assert badge.text() == "简体中文%sEnglish" % engines.SWAP_SYMBOL
    assert badge.width() >= badge.sizeHint().width()
    assert window.width() < en_width
    assert window.width() == max(640, window._min_window_width())
    window.close()
    window.deleteLater()
    qapp.processEvents()


def test_auto_height_grows_with_lines_and_shrinks_back(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    qapp.processEvents()
    base_body = window._body.height()
    base_height = window.height()
    assert base_body == window._min_body_height()

    # 输入多行（Shift+Enter 换行）→ 输入区与窗口变高
    window._input_edit.setPlainText("\n".join("第%d行中文内容" % i for i in range(1, 6)))
    qapp.processEvents()
    grown_body = window._body.height()
    grown_height = window.height()
    assert grown_body > base_body
    assert grown_height > base_height
    assert grown_body <= window._max_body_height()

    # 删减文字 → 自动回落到两行
    window._input_edit.setPlainText("")
    qapp.processEvents()
    assert window._body.height() == base_body
    assert window.height() == base_height

    # 长段落：最多 8 行封顶，不无限增高
    window._input_edit.setPlainText("\n".join("第%d行" % i for i in range(1, 30)))
    qapp.processEvents()
    assert window._body.height() == window._max_body_height()
    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_collapse_and_expand(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    qapp.processEvents()
    expanded_height = window.height()
    assert not window.is_collapsed()

    window.set_collapsed(True)
    qapp.processEvents()
    assert window.is_collapsed() is True
    assert "展开" in window._collapse_btn.toolTip()
    assert not window._collapse_btn.icon().isNull()
    assert window._body.isHidden() and window._footer.isHidden()
    collapsed_height = window.height()
    assert collapsed_height < expanded_height

    # 收起态按 F9 重新唤起：自动展开并回到紧凑高度
    window.set_collapsed(False)
    qapp.processEvents()
    assert window.is_collapsed() is False
    assert "收起" in window._collapse_btn.toolTip()
    assert not window._collapse_btn.icon().isNull()
    assert window._body.isVisible() and window._footer.isVisible()
    assert window.height() >= expanded_height - 2

    # 点击「收起 / 展开」按钮
    window._collapse_btn.click()
    qapp.processEvents()
    assert window.is_collapsed() is True
    window._collapse_btn.click()
    qapp.processEvents()
    assert window.is_collapsed() is False
    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_pin_toggle_applies_flag_and_persists(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    qapp.processEvents()
    assert window.is_pinned() is False

    window.set_pinned(True)
    qapp.processEvents()
    assert window.is_pinned() is True
    assert window._pin_btn.isChecked() is True
    assert bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    # 钉住 = 置顶 + 锁定位置与大小：不能再拖动、不能再用边框缩放
    assert window._pin_btn.toolTip() == i18n.t("float.tip.pinned")
    assert window._edges_at(QPoint(1, 1)) == 0
    assert window._edges_at(QPoint(window.width() - 1, window.height() - 1)) == 0
    start = window.pos()
    window._drag_offset = None
    title_click = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(window.rect().center()),
        QPointF(start.x() + 50, start.y() + 10),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.mousePressEvent(title_click)
    assert window._drag_offset is None, "钉住后仍能开始拖动窗口"
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["window"]["pinned"] is True

    window.set_pinned(False)
    qapp.processEvents()
    assert window.is_pinned() is False
    assert window._pin_btn.isChecked() is False
    assert not bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    assert window._pin_btn.toolTip() == i18n.t("float.tip.pin")
    assert window._edges_at(QPoint(1, 1)) != 0
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["window"]["pinned"] is False
    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_pinned_state_restored_from_config(qapp, cfg):
    cfg["window"]["pinned"] = True
    window = ui_float.FloatWindow(cfg)
    assert window.is_pinned() is True
    assert window._pin_btn.isChecked() is True
    assert bool(window.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    window.deleteLater()
    qapp.processEvents()


def test_resize_edge_detection_and_cursors(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    qapp.processEvents()
    w, h = window.width(), window.height()
    m = ui_float._RESIZE_MARGIN

    assert window._edges_at(QPoint(w // 2, h // 2)) == 0
    assert window._edges_at(QPoint(1, h // 2)) == ui_float._EDGE_LEFT
    assert window._edges_at(QPoint(w - 1, h // 2)) == ui_float._EDGE_RIGHT
    assert window._edges_at(QPoint(w // 2, 1)) == ui_float._EDGE_TOP
    assert window._edges_at(QPoint(w // 2, h - 1)) == ui_float._EDGE_BOTTOM
    assert window._edges_at(QPoint(1, 1)) == (ui_float._EDGE_LEFT | ui_float._EDGE_TOP)
    assert window._edges_at(QPoint(w - 1, h - 1)) == (
        ui_float._EDGE_RIGHT | ui_float._EDGE_BOTTOM
    )
    # 距边超过 margin 不算边
    assert window._edges_at(QPoint(m + 1, h // 2)) == 0

    assert window._edge_cursor(ui_float._EDGE_LEFT | ui_float._EDGE_TOP) == Qt.CursorShape.SizeFDiagCursor
    assert window._edge_cursor(ui_float._EDGE_RIGHT | ui_float._EDGE_TOP) == Qt.CursorShape.SizeBDiagCursor
    assert window._edge_cursor(ui_float._EDGE_LEFT) == Qt.CursorShape.SizeHorCursor
    assert window._edge_cursor(ui_float._EDGE_BOTTOM) == Qt.CursorShape.SizeVerCursor
    assert window._edge_cursor(0) is None

    # 模拟拖右下角放大 120x60：几何变大、宽度落盘
    origin = QPoint(1000, 1000)
    window._resize_edges = ui_float._EDGE_RIGHT | ui_float._EDGE_BOTTOM
    window._resize_origin = origin
    window._resize_geom = window.geometry()
    start_w, start_h = window.width(), window.height()
    window._perform_resize(QPoint(1000 + 120, 1000 + 60))
    qapp.processEvents()
    assert window.width() == start_w + 120
    assert window.height() >= start_h + 60 - 1
    window._resize_edges = 0
    window._persist_window_width()
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["window"]["width"] == window.width()

    # 最小尺寸限制：往内猛拖不会小于 minimumSize
    window._resize_edges = ui_float._EDGE_LEFT | ui_float._EDGE_TOP
    window._resize_origin = QPoint(1000, 1000)
    window._resize_geom = window.geometry()
    window._perform_resize(QPoint(5000, 5000))
    qapp.processEvents()
    assert window.width() >= window.minimumWidth()
    assert window.height() >= window.minimumHeight()
    window._resize_edges = 0
    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_app_menu_create_shortcut_default_and_custom(qapp, cfg, tmp_path, monkeypatch):
    """菜单「创建桌面快捷方式」：默认 DeltosInput.lnk；名称 / 图标可在 config.json 的 shortcut 段自定义。"""
    import main as main_module
    import shortcut

    out = tmp_path / "desktop"
    out.mkdir()
    monkeypatch.setattr(shortcut, "desktop_dir", lambda: str(out))

    controller = main_module.AppController(qapp, cfg)
    texts = [action.text() for action in controller._menu.actions()]
    assert "创建桌面快捷方式" in texts
    action = next(a for a in controller._menu.actions() if a.text() == "创建桌面快捷方式")
    assert "shortcut" in action.toolTip()

    # 默认名称：DeltosInput.lnk
    controller._on_create_shortcut()
    qapp.processEvents()
    assert (out / "DeltosInput.lnk").is_file()

    # 自定义名称：config["shortcut"]["name"]
    cfg["shortcut"] = {"name": "我的CC翻译", "icon": ""}
    controller._on_create_shortcut()
    qapp.processEvents()
    assert (out / "我的CC翻译.lnk").is_file()

    # 自定义图标：用 assets/deltos.ico
    cfg["shortcut"] = {"name": "带图标", "icon": str(config.__file__).replace("config.py", "assets/deltos.ico")}
    controller._on_create_shortcut()
    qapp.processEvents()
    assert (out / "带图标.lnk").is_file()

    controller.shutdown()
    controller.float_window.deleteLater()
    controller.popup.deleteLater()
    qapp.processEvents()


def test_popup_window_builds_and_shows(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)

    assert bool(popup.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
    assert bool(popup.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus)
    assert popup.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert popup.width() == ui_popup._POPUP_MIN_WIDTH + 2 * ui_popup._SHADOW_MARGIN

    popup.show_content("你好世界", "Hello, world", "彩云小译 · 0.1s · 6 秒后自动关闭", 800, False)

    assert popup.isVisible()
    assert popup._body.toPlainText() == "Hello, world"
    assert popup._src_label.text() == "原文：你好世界"
    assert popup._footer.text() == "彩云小译 · 0.1s · 6 秒后自动关闭"
    assert "DC2626" not in popup._body.styleSheet()
    assert popup._timer.isActive()

    assert wait_until(qapp, lambda: not popup.isVisible(), 3.0), "弹窗未在超时后自动关闭"
    popup.deleteLater()
    qapp.processEvents()


def test_popup_truncates_long_original_and_marks_error(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    long_text = "很长的原文" * 40

    popup.show_content(long_text, "翻译失败：全部引擎不可用", "", 800, True)

    source = popup._src_label.text()
    assert source.startswith("原文：")
    assert source.endswith("…")
    assert len(source) <= 4 + ui_popup._ORIGINAL_MAX_CHARS + 1
    assert themes.palette(popup._theme)["error"] in popup._body.styleSheet()
    popup.hide()
    popup.deleteLater()
    qapp.processEvents()


def test_popup_hides_source_label_when_original_empty(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.show_content("", "未检测到选中的文本", "", 800, True)
    assert popup._src_label.isHidden() or not popup._src_label.isVisible()
    assert popup._body.toPlainText() == "未检测到选中的文本"
    popup.hide()
    popup.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 防抖 -> 预览
# ---------------------------------------------------------------------------
def test_typing_updates_preview_after_debounce(qapp, cfg, monkeypatch):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    assert window.isVisible()
    assert window._input_edit.toPlainText() == ""

    translate_into(qapp, window, "你好世界", "你好世界")

    assert window._preview.toPlainText() == "你好世界"
    status = window._status.text()
    assert "彩云小译" in status and "s" in status
    assert window.is_translating() is False

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_debounce_coalesces_rapid_typing(qapp, cfg, monkeypatch):
    engine = install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    for piece in ("你", "你好", "你好世", "你好世界"):
        window._input_edit.setPlainText(piece)

    assert wait_until(qapp, lambda: window._preview.toPlainText() == "你好世界", 4.0)
    # 防抖只应触发一次翻译请求
    assert engine.calls == ["你好世界"]

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_clearing_input_clears_preview(qapp, cfg, monkeypatch):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    translate_into(qapp, window, "你好", "你好")
    window._input_edit.setPlainText("")

    assert wait_until(
        qapp,
        lambda: window._preview.toPlainText() == "" and window._status.text() == "就绪",
        3.0,
    )

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_whitespace_only_input_clears_preview(qapp, cfg, monkeypatch):
    engine = install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    translate_into(qapp, window, "你好", "你好")
    window._input_edit.setPlainText("   \n  ")

    assert wait_until(qapp, lambda: window._preview.toPlainText() == "", 3.0)
    assert engine.calls == ["你好"]

    window.hide()
    window.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# generation 机制
# ---------------------------------------------------------------------------
def test_stale_result_is_discarded(qapp, cfg, monkeypatch):
    engine = install_engine(
        monkeypatch, StubEngine(delays={"慢速文本": 0.6, "快速文本": 0.0})
    )
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    window._input_edit.setPlainText("慢速文本")
    assert wait_until(qapp, lambda: len(engine.calls) >= 1, 3.0), "慢请求未发出"

    window._input_edit.setPlainText("快速文本")
    assert wait_until(qapp, lambda: window._preview.toPlainText() == "快速文本", 3.0)

    # 慢请求返回后不应覆盖新结果
    deadline = time.time() + 1.2
    while time.time() < deadline:
        qapp.processEvents()
        assert window._preview.toPlainText() == "快速文本"
        time.sleep(0.02)

    assert window._preview.toPlainText() == "快速文本"
    assert len(engine.calls) == 2

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_activate_bumps_generation_and_resets_view(qapp, cfg, monkeypatch):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好", "你好")

    generation_before = window._generation
    window.activate(0)

    assert window._generation > generation_before
    assert window._input_edit.toPlainText() == ""
    assert window._preview.toPlainText() == ""
    assert window._translated_text == ""

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_toggle_shows_and_hides(qapp, cfg, monkeypatch):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)

    window.activate(0)
    assert window.isVisible()

    window.toggle()
    assert not window.isVisible()

    window.toggle()
    assert window.isVisible()

    window.hide()
    window.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 键盘行为
# ---------------------------------------------------------------------------
def test_escape_cancels_and_hides(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好", "你好")

    QTest.keyClick(window._input_edit, Qt.Key.Key_Escape)
    qapp.processEvents()

    assert not window.isVisible()
    assert paste_recorder == []
    assert window._status.text() == "就绪"

    window.deleteLater()
    qapp.processEvents()


def test_enter_pastes_and_sends_auto_enter(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好世界", "你好世界")

    QTest.keyClick(window._input_edit, Qt.Key.Key_Return)

    assert wait_until(qapp, lambda: len(paste_recorder) == 1, 2.0), "Enter 未触发上屏"
    assert paste_recorder[0]["text"] == "你好世界"
    assert paste_recorder[0]["auto_enter"] is True
    assert wait_until(qapp, lambda: not window.isVisible(), 1.0)

    window.deleteLater()
    qapp.processEvents()


def test_ctrl_enter_pastes_without_auto_enter(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好世界", "你好世界")

    QTest.keyClick(
        window._input_edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier
    )

    assert wait_until(qapp, lambda: len(paste_recorder) == 1, 2.0), "Ctrl+Enter 未触发上屏"
    assert paste_recorder[0]["text"] == "你好世界"
    assert paste_recorder[0]["auto_enter"] is False

    window.deleteLater()
    qapp.processEvents()


def test_enter_with_pending_translation_does_not_paste(qapp, cfg, monkeypatch, paste_recorder):
    engine = install_engine(monkeypatch, StubEngine(delays={"*": 0.5}))
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    window._input_edit.setPlainText("你好世界")
    QTest.keyClick(window._input_edit, Qt.Key.Key_Return)  # 防抖尚未结束，译文为空

    assert paste_recorder == []
    assert window.isVisible()
    assert "翻译中" in window._status.text()

    # 翻译完成后也不应自动上屏（用户需再按一次 Enter）
    assert wait_until(qapp, lambda: window._preview.toPlainText() == "你好世界", 3.0)
    deadline = time.time() + 0.3
    while time.time() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    assert paste_recorder == []
    assert window.isVisible()
    assert len(engine.calls) >= 1

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_enter_with_empty_input_does_nothing(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    QTest.keyClick(window._input_edit, Qt.Key.Key_Return)
    qapp.processEvents()

    assert paste_recorder == []
    assert window.isVisible()

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_shift_enter_inserts_newline(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    window._input_edit.setPlainText("第一行")
    QTest.keyClick(
        window._input_edit, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier
    )
    qapp.processEvents()

    assert "\n" in window._input_edit.toPlainText()
    assert paste_recorder == []
    assert window.isVisible()

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_auto_send_disabled_config_forces_no_enter(qapp, cfg, monkeypatch, paste_recorder):
    cfg["auto_send"] = False
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好", "你好")

    QTest.keyClick(window._input_edit, Qt.Key.Key_Return)

    assert wait_until(qapp, lambda: len(paste_recorder) == 1, 2.0)
    assert paste_recorder[0]["auto_enter"] is False

    window.deleteLater()
    qapp.processEvents()


def test_enter_submits_even_when_ime_reports_visible(qapp, cfg, monkeypatch, paste_recorder):
    """中文输入法常驻（QInputMethod.isVisible() 恒为 True）时，Enter 仍必须上屏。

    回归自 P0 缺陷：旧实现用 ``QInputMethod.isVisible()`` 判断"组词中"，
    Windows 中文输入法常驻时该值恒为 True，导致 Enter 被放行成换行。
    现改为跟踪 ``inputMethodEvent`` 的 preedit 字符串。
    """
    install_engine(monkeypatch, StubEngine())
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好世界", "你好世界")

    class _FakeInputMethod:
        def isVisible(self):
            return True  # 模拟 Windows 中文输入法激活时的真实取值

    class _GuiShim:
        def __getattr__(self, name):
            return getattr(QGuiApplication, name)

        @staticmethod
        def inputMethod():
            return _FakeInputMethod()

    monkeypatch.setattr(ui_float, "QGuiApplication", _GuiShim)

    QTest.keyClick(window._input_edit, Qt.Key.Key_Return)
    qapp.processEvents()

    assert wait_until(qapp, lambda: len(paste_recorder) == 1, 1.5), "Enter 未触发上屏"
    assert paste_recorder[0]["text"] == "你好世界"
    assert not window.isVisible()

    window.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 引擎下拉切换
# ---------------------------------------------------------------------------
def test_engine_combo_change_retranslates_and_persists(qapp, cfg, monkeypatch):
    caiyun = install_engine(monkeypatch, StubEngine(key="caiyun", label="彩云小译"))
    mymemory = install_engine(
        monkeypatch, StubEngine(key="mymemory", label="MyMemory", prefix="MM:")
    )
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    translate_into(qapp, window, "你好", "你好")
    assert "彩云小译" in window._status.text()

    index = window._engine_combo.findData("mymemory")
    window._engine_combo.setCurrentIndex(index)

    assert wait_until(qapp, lambda: window._preview.toPlainText() == "MM:你好", 3.0)
    assert "MyMemory" in window._status.text()
    assert cfg["engine"] == "mymemory"
    assert len(caiyun.calls) == 1
    assert len(mymemory.calls) == 1

    saved = config.load_config(str(config.CONFIG_PATH))
    assert saved["engine"] == "mymemory"

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_engine_change_without_text_does_not_translate(qapp, cfg, monkeypatch):
    caiyun = install_engine(monkeypatch, StubEngine(key="caiyun", label="彩云小译"))
    mymemory = install_engine(
        monkeypatch, StubEngine(key="mymemory", label="MyMemory", prefix="MM:")
    )
    window = ui_float.FloatWindow(cfg)
    window.activate(0)

    window._engine_combo.setCurrentIndex(window._engine_combo.findData("mymemory"))
    qapp.processEvents()

    assert caiyun.calls == [] and mymemory.calls == []
    assert cfg["engine"] == "mymemory"

    window.hide()
    window.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 全部引擎失败时的界面表现
# ---------------------------------------------------------------------------
def test_all_engines_failed_shows_error_status(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch, FailingEngine("caiyun", "彩云小译", "rc=1001"))
    install_engine(monkeypatch, FailingEngine("hunyuan", "腾讯混元", "HTTP 500"))
    install_engine(monkeypatch, FailingEngine("mymemory", "MyMemory", "配额已用尽"))
    install_engine(monkeypatch, FailingEngine("google", "Google", "超时"))
    install_engine(monkeypatch, FailingEngine("mozhi", "Mozhi (Yandex)", "超时"))

    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    window._input_edit.setPlainText("你好")

    assert wait_until(qapp, lambda: "翻译失败" in window._status.text(), 4.0), (
        "状态栏未显示翻译失败，实际=%r" % window._status.text()
    )
    assert window._preview.toPlainText() == ""
    assert window._translated_text == ""

    # 失败状态下按 Enter 不应把空译文粘贴出去
    QTest.keyClick(window._input_edit, Qt.Key.Key_Return)
    qapp.processEvents()
    assert paste_recorder == []

    window.hide()
    window.deleteLater()
    qapp.processEvents()
