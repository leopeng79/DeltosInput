"""界面风格（themes.py）测试：调色板完整性、QSS 生成与缓存、主程序实时切换。"""

from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import config
import i18n
import themes


def test_theme_order_and_palettes_are_complete():
    assert themes.THEME_ORDER == ("system", "macaron", "morandi", "cyberpunk", "gta6", "pixel")
    assert themes.DEFAULT_THEME == "system"
    required = set(themes.THEMES["system"])
    for name in themes.THEME_ORDER:
        palette = themes.THEMES[name]
        assert set(palette) == required, name
        for key, value in palette.items():
            assert isinstance(value, str), (name, key)
            if key != "font_family":
                assert value, (name, key)
    # 每套风格的强调色互不相同，确保肉眼可区分
    accents = {themes.THEMES[name]["accent"] for name in themes.THEME_ORDER}
    assert len(accents) == len(themes.THEME_ORDER)


def test_normalize_and_fallbacks():
    assert themes.normalize(" PIXEL ") == "pixel"
    assert themes.normalize("unknown") == "system"
    assert themes.normalize(None) == "system"
    assert themes.palette("nope") is themes.THEMES["system"]
    assert themes.icon_colors("cyberpunk") == ("#7FB6C9", "#B7ECFF", "#00E5FF", "#7BF4FF")
    assert themes.status_color("system", False) == "#6B7280"
    assert themes.status_color("system", True) == "#DC2626"


def test_qss_built_and_cached():
    for name in themes.THEME_ORDER:
        qss = themes.float_qss(name)
        assert "QFrame#card" in qss and "QPushButton#langBadge" in qss
        assert themes.palette(name)["accent"] in qss
        assert themes.float_qss(name) is qss  # lru_cache 命中
        popup = themes.popup_qss(name)
        assert "QFrame#popupCard" in popup
        assert themes.palette(name)["border"] in popup
    # 像素风：直角 + 等宽字体；GTA6：渐变卡片
    assert "border-radius: 0px" in themes.float_qss("pixel")
    assert 'font-family: "Consolas"' in themes.float_qss("pixel")
    assert "qlineargradient" in themes.float_qss("gta6")


def test_theme_labels_localized():
    i18n.set_language("zh")
    assert i18n.t("theme.system") == "系统默认"
    assert i18n.t("theme.macaron") == "马卡龙色"
    assert i18n.t("theme.pixel") == "像素风"
    i18n.set_language("en")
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


def test_controller_switches_theme_live_and_persists(qapp, gui_cfg):
    import main as main_module

    controller = main_module.AppController(qapp, gui_cfg)
    try:
        assert controller.float_window._theme == "system"
        assert controller.popup._theme == "system"
        assert [a.text() for a in controller._theme_group.actions()] == [
            "系统默认", "马卡龙色", "莫兰迪色", "赛博风", "GTA6 风", "像素风",
        ]

        controller.apply_theme("macaron")
        qapp.processEvents()
        assert controller.float_window._theme == "macaron"
        assert controller.popup._theme == "macaron"
        assert "#FFF7FA" in controller.float_window.styleSheet()
        assert "#FFF7FA" in controller.popup.styleSheet()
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
        assert [a.text() for a in controller._theme_group.actions()][0] == "System Default"

        # 非法风格回退 system
        controller.apply_theme("bogus")
        qapp.processEvents()
        assert controller.float_window._theme == "system"
        assert config.DEFAULT_CONFIG["ui"] == {"lang": "auto", "theme": "system"}
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()
