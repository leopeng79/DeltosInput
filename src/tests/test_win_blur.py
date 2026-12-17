"""Windows 毛玻璃工具（win_blur.py）与菜单毛玻璃接入（menu_glass.py）测试。"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import menu_glass
import themes
import win_blur


def test_parse_rgba_variants():
    assert win_blur.parse_rgba("rgba(248, 248, 250, 150)") == (248, 248, 250, 150)
    assert win_blur.parse_rgba("rgba(30,30,32,120)") == (30, 30, 32, 120)
    # 0–1 小数 alpha 自动换算为 0–255
    assert win_blur.parse_rgba("rgba(0, 113, 227, 0.5)") == (0, 113, 227, 128)
    assert win_blur.parse_rgba("rgb(10, 20, 30)") == (10, 20, 30, 255)
    assert win_blur.parse_rgba("#1D1D1F") == (29, 29, 31, 255)
    # 越界钳制 / 无法解析回退不透明白色
    assert win_blur.parse_rgba("rgba(300, 0, 0, 999)") == (255, 0, 0, 255)
    assert win_blur.parse_rgba("not-a-color") == (255, 255, 255, 255)
    assert win_blur.parse_rgba("") == (255, 255, 255, 255)


def test_rgba_to_abgr():
    assert win_blur.rgba_to_abgr((248, 248, 250, 95)) == (95 << 24) | (250 << 16) | (248 << 8) | 248
    assert win_blur.rgba_to_abgr((1, 2, 3, 4)) == 0x04030201
    assert win_blur.rgba_to_abgr((255, 255, 255, 255)) == 0xFFFFFFFF


def test_enable_acrylic_rejects_invalid_input(monkeypatch):
    assert win_blur.enable_acrylic(0, (248, 248, 250, 95)) is False
    monkeypatch.setattr(win_blur.sys, "platform", "linux")
    assert win_blur.enable_acrylic(12345, (248, 248, 250, 95)) is False


@pytest.mark.skipif(sys.platform != "win32", reason="仅 Windows 有 SetWindowCompositionAttribute")
def test_enable_acrylic_on_windows_never_raises():
    # 无效句柄时函数应安全返回布尔值（失败不抛异常）
    result = win_blur.enable_acrylic(0x7FFFFFF0, (248, 248, 250, 95))
    assert isinstance(result, bool)


def test_glass_tint_matches_palette(monkeypatch):
    for name in themes.THEME_ORDER:
        tint = themes.glass_tint(name)
        assert isinstance(tint, tuple) and len(tint) == 4
        assert all(isinstance(v, int) and 0 <= v <= 255 for v in tint)
        assert tint == win_blur.parse_rgba(themes.palette(name)["glass_tint"])
    # 「跟随系统」在深色模式下使用深色 Apple 着色
    monkeypatch.setenv("CC_SYSTEM_DARK", "0")
    light_tint = themes.glass_tint("system")
    monkeypatch.setenv("CC_SYSTEM_DARK", "1")
    dark_tint = themes.glass_tint("system")
    assert light_tint == (248, 248, 250, 0)
    assert dark_tint == (30, 30, 32, 0)
    assert light_tint != dark_tint


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    yield app


def test_menu_glass_install_hooks_menu_and_submenus(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMenu

    root = QMenu()
    root.addAction("打开浮窗")
    engine = root.addMenu("翻译引擎")
    engine.addAction("彩云小译")
    lang = root.addMenu("翻译语言")
    src = lang.addMenu("源语言")
    src.addAction("简体中文")
    lang.addSeparator()
    auto = lang.addAction("自动选择方向（跟随系统）")
    auto.setCheckable(True)
    auto.setChecked(True)

    current = {"name": "apple"}
    menu_glass.install(root, lambda: current["name"])
    for menu in (root, engine, lang, src):
        assert getattr(menu, "_cc_glass_hooked", False)
        assert menu.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        assert "QMenu::item:selected" in menu.styleSheet()
        assert themes.palette("apple")["glass_bg"] in menu.styleSheet()

    # 重复 install 幂等：不抛异常、样式保持
    menu_glass.install(root, lambda: current["name"])
    assert getattr(root, "_cc_glass_hooked", False)

    # 切换主题后 refresh_style 递归刷新全部子菜单
    menu_glass.refresh_style(root, "cyberpunk")
    for menu in (root, engine, lang, src):
        assert themes.palette("cyberpunk")["glass_bg"] in menu.styleSheet()
    assert themes.palette("cyberpunk")["glass_text"] in src.styleSheet()

    # 弹出前（aboutToShow）按当时主题刷新样式；离屏/无有效句柄时仅跳过系统模糊
    current["name"] = "cyberpunk"
    root.aboutToShow.emit()
    assert themes.palette("cyberpunk")["glass_bg"] in root.styleSheet()
    assert themes.palette("cyberpunk")["glass_bg"] in src.styleSheet()

    # 动态主题 getter：每次弹出时重新求值
    other = QMenu()
    other.addAction("x")
    menu_glass.install(other, lambda: current["name"])
    assert themes.palette("cyberpunk")["glass_bg"] in other.styleSheet()
    current["name"] = "macaron"
    other.aboutToShow.emit()
    assert themes.palette("macaron")["glass_bg"] in other.styleSheet()

    # None 菜单安全返回
    menu_glass.install(None)
    menu_glass.refresh_style(None)
    for menu in (root, other):
        menu.close()
        menu.deleteLater()
    qapp.processEvents()


def test_float_context_menus_use_glass_style(qapp, tmp_path, monkeypatch):
    import config
    import ui_float

    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    cfg = dict(config.DEFAULT_CONFIG)
    cfg["ui"] = dict(config.DEFAULT_CONFIG["ui"])
    window = ui_float.FloatWindow(cfg)
    try:
        # 输入框与预览区的标准右键菜单也挂了毛玻璃 getter
        assert callable(window._input_edit._glass_theme_getter)
        assert callable(window._preview._glass_theme_getter)
        assert window._input_edit._glass_theme_getter() == "apple"
    finally:
        window.deleteLater()
        qapp.processEvents()
