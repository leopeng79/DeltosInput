"""界面风格（themes.py）测试：调色板完整性、QSS 生成与缓存、跟随系统深浅色、主程序实时切换。"""

from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import config
import i18n
import themes


def test_theme_order_and_palettes_are_complete():
    assert themes.THEME_ORDER == (
        "apple",
        "system",
        "macaron",
        "morandi",
        "cyberpunk",
        "gta6",
        "pixel",
    )
    assert themes.DEFAULT_THEME == "apple"
    required = set(themes.THEMES["apple"])
    for name in themes.THEME_ORDER:
        palette = themes.THEMES[name]
        assert set(palette) == required, name
        for key, value in palette.items():
            assert isinstance(value, str), (name, key)
            if key != "font_family":
                assert value, (name, key)
    # 深色 Apple 调色板字段同样完整
    assert set(themes._EXTRA_PALETTES["apple_dark"]) == required
    # 每套可区分风格的强调色互不相同（system 与 apple 共用浅色调色板）
    accents = {themes.THEMES[name]["accent"] for name in themes.THEME_ORDER if name != "system"}
    assert len(accents) == len(themes.THEME_ORDER) - 1
    assert themes._EXTRA_PALETTES["apple_dark"]["accent"] not in accents


def test_normalize_and_fallbacks():
    assert themes.normalize(" PIXEL ") == "pixel"
    assert themes.normalize("unknown") == "apple"
    assert themes.normalize(None) == "apple"
    assert themes.normalize("apple_dark") == "apple"  # 内部调色板不可直接选用
    assert themes.palette("nope") is themes.THEMES["apple"]
    assert themes.icon_colors("cyberpunk") == ("#7FB6C9", "#B7ECFF", "#00E5FF", "#7BF4FF")
    assert themes.status_color("apple", False) == "#6E6E73"
    assert themes.status_color("apple", True) == "#D70015"


def test_system_theme_follows_os_light_dark(monkeypatch):
    monkeypatch.setenv("CC_SYSTEM_DARK", "0")
    assert themes.resolve("system") == "apple"
    assert themes.palette("system") is themes.THEMES["apple"]
    assert themes.palette("system")["bg"] == "#F5F5F7"
    light_qss = themes.float_qss("system")
    assert "#F5F5F7" in light_qss

    monkeypatch.setenv("CC_SYSTEM_DARK", "1")
    assert themes.resolve("system") == "apple_dark"
    assert themes.palette("system")["bg"] == "#1C1C1E"
    dark_qss = themes.float_qss("system")
    assert "#1C1C1E" in dark_qss
    assert dark_qss != light_qss
    assert "rgba(30, 30, 32, 0)" in themes.menu_qss("system")
    assert themes.glass_tint("system") == (30, 30, 32, 0)
    # 显式 Apple 风格不受系统深浅色影响
    assert themes.resolve("apple") == "apple"
    assert themes.palette("apple")["bg"] == "#F5F5F7"


def test_qss_built_and_cached():
    for name in themes.THEME_ORDER:
        qss = themes.float_qss(name)
        assert "QFrame#card" in qss and "QPushButton#langBadge" in qss
        assert themes.palette(name)["accent"] in qss
        assert themes.float_qss(name) is qss  # lru_cache 命中
        popup = themes.popup_qss(name)
        assert "QFrame#popupCard" in popup
        assert themes.palette(name)["menu_border"] in popup
        assert themes.palette(name)["menu_bg"] in popup
        dialog = themes.dialog_qss(name)
        assert "QPushButton#primaryButton" in dialog
        assert themes.palette(name)["primary_bg"] in dialog
        menu = themes.menu_qss(name)
        assert "QMenu {" in menu and "QMenu::item:selected" in menu
        assert themes.palette(name)["glass_bg"] in menu
        assert themes.palette(name)["glass_sel"] in menu
        assert themes.menu_qss(name) is menu
        assert len(themes.glass_tint(name)) == 4
    # 像素风：直角 + 等宽字体；GTA6：渐变卡片；Apple：系统字体 + 白色输入区
    assert "border-radius: 0px" in themes.float_qss("pixel")
    assert 'font-family: "Consolas"' in themes.float_qss("pixel")
    assert "qlineargradient" in themes.float_qss("gta6")
    apple = themes.float_qss("apple")
    assert 'font-family: "Segoe UI Variable Text"' in apple
    assert "background: #FFFFFF" in apple


def test_theme_labels_localized():
    i18n.set_language("zh")
    assert i18n.t("theme.apple") == "Apple 风格"
    assert i18n.t("theme.system") == "跟随系统"
    assert i18n.t("theme.macaron") == "马卡龙色"
    assert i18n.t("theme.pixel") == "像素风"
    i18n.set_language("en")
    assert i18n.t("theme.apple") == "Apple Style"
    assert i18n.t("theme.system") == "Follow System"
    assert i18n.t("theme.cyberpunk") == "Cyberpunk"
    assert i18n.t("theme.gta6") == "GTA6 Sunset"
    i18n.set_language("zh")


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def gui_cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    data = dict(config.DEFAULT_CONFIG)
    data["debounce_ms"] = 50
    data["openai"] = dict(config.DEFAULT_CONFIG["openai"])
    data["window"] = dict(config.DEFAULT_CONFIG["window"])
    data["shortcut"] = dict(config.DEFAULT_CONFIG["shortcut"])
    data["ui"] = dict(config.DEFAULT_CONFIG["ui"])
    data["custom_engines"] = []
    return data


def test_controller_switches_theme_live_and_persists(qapp, gui_cfg, monkeypatch):
    import main as main_module

    monkeypatch.setenv("CC_SYSTEM_DARK", "0")
    controller = main_module.AppController(qapp, gui_cfg)
    try:
        # 默认 Apple 风格
        assert controller.float_window._theme == "apple"
        assert controller.popup._theme == "apple"
        assert [a.text() for a in controller._theme_group.actions()] == [
            "Apple 风格", "跟随系统", "马卡龙色", "莫兰迪色", "赛博风", "GTA6 风", "像素风",
        ]
        # 主菜单与全部子菜单启用毛玻璃（透明背景属性 + 毛玻璃样式表）
        assert getattr(controller._menu, "_cc_glass_hooked", False)
        assert "QMenu::item:selected" in controller._menu.styleSheet()
        assert themes.palette("apple")["glass_bg"] in controller._menu.styleSheet()
        for action in controller._menu.actions():
            sub = action.menu()
            if sub is not None:
                assert getattr(sub, "_cc_glass_hooked", False), action.text()
                assert themes.palette("apple")["glass_bg"] in sub.styleSheet(), action.text()

        controller.apply_theme("macaron")
        qapp.processEvents()
        assert controller.float_window._theme == "macaron"
        assert controller.popup._theme == "macaron"
        assert "#FFF7FA" in controller.float_window.styleSheet()
        assert "#FFF7FA" in controller.popup.styleSheet()
        assert themes.palette("macaron")["glass_bg"] in controller._menu.styleSheet()
        checked = [a.data() for a in controller._theme_group.actions() if a.isChecked()]
        assert checked == ["macaron"]
        with open(config.CONFIG_PATH, "r", encoding="utf-8") as fp:
            saved = json.load(fp)
        assert saved["ui"]["theme"] == "macaron"
        assert saved["ui"]["lang"] == "auto"  # 切主题不能影响界面语言设置

        # 切换界面语言不能把主题配置冲掉
        controller.apply_ui_language("en")
        qapp.processEvents()
        with open(config.CONFIG_PATH, "r", encoding="utf-8") as fp:
            assert json.load(fp)["ui"] == {"lang": "en", "theme": "macaron"}
        assert [a.text() for a in controller._theme_group.actions()][0] == "Apple Style"
        # 语言切换会重建菜单，新菜单同样启用毛玻璃
        assert getattr(controller._menu, "_cc_glass_hooked", False)
        assert themes.palette("macaron")["glass_bg"] in controller._menu.styleSheet()

        # 「跟随系统」按系统深浅色生效
        monkeypatch.setenv("CC_SYSTEM_DARK", "1")
        controller.apply_theme("system")
        qapp.processEvents()
        assert controller.float_window._theme == "system"
        assert "#1C1C1E" in controller.float_window.styleSheet()
        assert themes.palette("system")["menu_bg"] in controller.popup.styleSheet()
        assert themes.palette("system")["menu_bg"] in controller.toast.styleSheet()
        assert "rgba(30, 30, 32, 0)" in controller._menu.styleSheet()

        # 非法风格回退 Apple
        controller.apply_theme("bogus")
        qapp.processEvents()
        assert controller.float_window._theme == "apple"
        assert config.DEFAULT_CONFIG["ui"] == {"lang": "auto", "theme": "apple"}
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()
