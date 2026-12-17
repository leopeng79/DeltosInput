"""默认翻译方向跟随系统（direction_auto）与浮窗标题栏菜单按钮测试。

覆盖：
- Windows LANGID / locale -> 18 种翻译语言代码的映射；
- engines.auto_direction_pair 按系统语言给出默认方向；
- 旧版配置（无 direction_auto）迁移：改过方向的保留、默认方向视为跟随系统；
- 首次启动自动套用方向、用户手动改方向后不再被覆盖；
- 菜单「自动选择方向（跟随系统）」开关；
- 浮窗标题栏「菜单」按钮弹出与托盘共用的菜单。
"""

from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

import config
import engines
import i18n


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def gui_cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    data = dict(config.DEFAULT_CONFIG)
    data["ui"] = {"lang": "zh", "theme": "system"}
    data["openai"] = dict(config.DEFAULT_CONFIG["openai"])
    data["window"] = dict(config.DEFAULT_CONFIG["window"])
    data["shortcut"] = dict(config.DEFAULT_CONFIG["shortcut"])
    data["custom_engines"] = []
    return data


def _fresh(cfg):
    """深拷贝一份配置（所有字段都是 JSON 基础类型）。"""
    return json.loads(json.dumps(cfg))


def _dispose(controller, qapp):
    controller.shutdown()
    controller.float_window.deleteLater()
    controller.popup.deleteLater()
    qapp.processEvents()


def _saved():
    with open(config.CONFIG_PATH, encoding="utf-8") as fp:
        return json.load(fp)


# ---------------------------------------------------------------------------
# 系统语言 -> 翻译语言代码
# ---------------------------------------------------------------------------
def test_language_code_from_langid_maps_supported_languages():
    cases = {
        0x0804: "zh-CN",  # 简体中文
        0x0404: "zh-CN",  # 繁體中文
        0x0C04: "zh-CN",  # 中文（香港）
        0x0409: "en",
        0x0411: "ja",
        0x0412: "ko",
        0x043E: "ms",
        0x0464: "fil",
        0x041E: "th",
        0x0421: "id",
        0x042A: "vi",
        0x040C: "fr",
        0x0407: "de",
        0x0C0A: "es",
        0x0816: "pt",
        0x0416: "pt",  # pt-BR
        0x0401: "ar",  # 阿拉伯语（沙特）
        0x0439: "hi",  # 印地语
        0x041F: "tr",  # 土耳其语
        0x0445: "bn",  # 孟加拉语（孟加拉国）
    }
    for langid, code in cases.items():
        assert i18n.language_code_from_langid(langid) == code, hex(langid)
        assert code in engines.LANGUAGES
    # 不支持的系统语言（俄语 / 荷兰语 / 波兰语）回退英文
    assert i18n.language_code_from_langid(0x0419) == "en"
    assert i18n.language_code_from_langid(0x0413) == "en"
    assert i18n.language_code_from_langid(0x0415) == "en"


def test_language_code_from_locale_maps_supported_languages():
    assert i18n.language_code_from_locale("zh_CN") == "zh-CN"
    assert i18n.language_code_from_locale("zh_TW") == "zh-CN"
    assert i18n.language_code_from_locale("ja_JP") == "ja"
    assert i18n.language_code_from_locale("fr_FR") == "fr"
    assert i18n.language_code_from_locale("pt_BR") == "pt"
    assert i18n.language_code_from_locale("fil_PH") == "fil"
    assert i18n.language_code_from_locale("tl_PH") == "fil"
    assert i18n.language_code_from_locale("ar_SA") == "ar"
    assert i18n.language_code_from_locale("hi_IN") == "hi"
    assert i18n.language_code_from_locale("tr_TR") == "tr"
    assert i18n.language_code_from_locale("bn_BD") == "bn"
    assert i18n.language_code_from_locale("ru_RU") == "en"
    assert i18n.language_code_from_locale("") == "en"


def test_auto_direction_pair_follows_system_language(monkeypatch):
    monkeypatch.setattr(i18n, "system_language_code", lambda: "zh-CN")
    assert engines.auto_direction_pair() == ("zh-CN", "en")
    monkeypatch.setattr(i18n, "system_language_code", lambda: "fr")
    assert engines.auto_direction_pair() == ("fr", "en")
    monkeypatch.setattr(i18n, "system_language_code", lambda: "ja")
    assert engines.auto_direction_pair() == ("ja", "en")
    monkeypatch.setattr(i18n, "system_language_code", lambda: "en")
    assert engines.auto_direction_pair() == ("en", "zh-CN")
    # 不支持 / 异常值兜底
    monkeypatch.setattr(i18n, "system_language_code", lambda: "ru")
    assert engines.auto_direction_pair() == ("en", "zh-CN")


def test_real_system_language_code_is_supported():
    code = i18n.system_language_code()
    assert code in engines.LANGUAGES


# ---------------------------------------------------------------------------
# 配置迁移
# ---------------------------------------------------------------------------
def test_old_config_without_direction_auto_is_migrated(tmp_path):
    path = tmp_path / "config.json"

    # 旧版：手动改过方向（简体中文 → 马来语）→ 视为手动，保留方向
    path.write_text(json.dumps({"source_lang": "zh-CN", "target_lang": "ms"}), encoding="utf-8")
    cfg = config.load_config(str(path))
    assert cfg["direction_auto"] is False
    assert (cfg["source_lang"], cfg["target_lang"]) == ("zh-CN", "ms")

    # 旧版：仍是默认方向 → 视为跟随系统
    path.write_text(json.dumps({"source_lang": "zh-CN", "target_lang": "en"}), encoding="utf-8")
    assert config.load_config(str(path))["direction_auto"] is True

    # 旧版：没写过方向字段 → 跟随系统
    path.write_text(json.dumps({"engine": "google"}), encoding="utf-8")
    assert config.load_config(str(path))["direction_auto"] is True

    # 新配置显式写了 direction_auto: false → 尊重它
    path.write_text(
        json.dumps({"source_lang": "zh-CN", "target_lang": "en", "direction_auto": False}),
        encoding="utf-8",
    )
    assert config.load_config(str(path))["direction_auto"] is False

    # 文件不存在 → 默认跟随系统
    assert config.load_config(str(tmp_path / "missing.json"))["direction_auto"] is True


# ---------------------------------------------------------------------------
# 控制器：首次启动套用 / 手动改方向后不再覆盖
# ---------------------------------------------------------------------------
def test_first_launch_applies_system_direction_and_manual_choice_sticks(qapp, gui_cfg, monkeypatch):
    import main as main_module

    monkeypatch.setattr(i18n, "system_language_code", lambda: "fr")
    cfg = _fresh(gui_cfg)
    cfg["source_lang"], cfg["target_lang"] = "zh-CN", "en"
    cfg["direction_auto"] = True

    # 首次启动：非中文系统（法语）→ 默认 法语 → English，并写回配置
    controller = main_module.AppController(qapp, cfg)
    try:
        assert (cfg["source_lang"], cfg["target_lang"]) == ("fr", "en")
        saved = _saved()
        assert saved["direction_auto"] is True
        assert (saved["source_lang"], saved["target_lang"]) == ("fr", "en")
        assert controller.float_window._lang_badge.text() == "法语 ⇄ English"
    finally:
        _dispose(controller, qapp)

    # 用户手动改方向：direction_auto 关闭并记住
    controller = main_module.AppController(qapp, cfg)
    try:
        controller._apply_lang_pair("en", "zh-CN")
        assert cfg["direction_auto"] is False
        saved = _saved()
        assert saved["direction_auto"] is False
        assert (saved["source_lang"], saved["target_lang"]) == ("en", "zh-CN")
    finally:
        _dispose(controller, qapp)

    # 再次启动：系统语言仍为法语，但手动方向保留，不被自动覆盖
    cfg2 = config.load_config()
    controller = main_module.AppController(qapp, cfg2)
    try:
        assert (cfg2["source_lang"], cfg2["target_lang"]) == ("en", "zh-CN")
        assert cfg2["direction_auto"] is False
    finally:
        _dispose(controller, qapp)


def test_swap_on_float_window_turns_off_direction_auto(qapp, gui_cfg):
    import ui_float

    cfg = _fresh(gui_cfg)
    cfg["source_lang"], cfg["target_lang"] = "ja", "en"
    cfg["direction_auto"] = True
    window = ui_float.FloatWindow(cfg)
    try:
        window.swap_languages()
        assert (cfg["source_lang"], cfg["target_lang"]) == ("en", "ja")
        assert cfg["direction_auto"] is False
        saved = _saved()
        assert saved["direction_auto"] is False
        assert (saved["source_lang"], saved["target_lang"]) == ("en", "ja")
    finally:
        window.deleteLater()
        qapp.processEvents()


def test_menu_direction_auto_toggle_restores_system_direction(qapp, gui_cfg, monkeypatch):
    import main as main_module

    monkeypatch.setattr(i18n, "system_language_code", lambda: "de")
    cfg = _fresh(gui_cfg)
    cfg["source_lang"], cfg["target_lang"] = "en", "zh-CN"
    cfg["direction_auto"] = False

    controller = main_module.AppController(qapp, cfg)
    try:
        controller._refresh_menu()
        action = controller._action_direction_auto
        assert action is not None and not action.isChecked()

        # 勾选「自动选择方向（跟随系统）」：立即按系统语言（德语）套用方向
        action.trigger()
        qapp.processEvents()
        assert cfg["direction_auto"] is True
        assert (cfg["source_lang"], cfg["target_lang"]) == ("de", "en")
        assert action.isChecked()
        saved = _saved()
        assert saved["direction_auto"] is True
        assert (saved["source_lang"], saved["target_lang"]) == ("de", "en")
        assert controller.float_window._lang_badge.text() == "德语 ⇄ English"

        # 手动在菜单里选源语言：自动取消，方向按手动结果保存
        controller._on_menu_src_lang_triggered(controller._src_lang_actions["ja"])
        controller._refresh_menu()
        assert cfg["direction_auto"] is False
        assert not action.isChecked()
        assert (cfg["source_lang"], cfg["target_lang"]) == ("ja", "en")
    finally:
        _dispose(controller, qapp)


# ---------------------------------------------------------------------------
# 浮窗标题栏「菜单」按钮
# ---------------------------------------------------------------------------
def test_title_bar_menu_button_opens_shared_menu(qapp, gui_cfg):
    import main as main_module

    controller = main_module.AppController(qapp, gui_cfg)
    window = controller.float_window
    try:
        assert window._menu_btn.toolTip() == i18n.t("float.tip.menu")
        assert not window._menu_btn.icon().isNull()
        assert window._context_menu is controller._menu

        window.show()
        qapp.processEvents()
        window._menu_btn.click()
        qapp.processEvents()
        assert controller._menu.isVisible()

        # 弹出的是与托盘共用的同一个菜单实例
        texts = [a.text() for a in controller._menu.actions() if a.text()]
        assert "快捷键设置…" in texts
        assert "翻译引擎" in texts
        assert "自动选择方向（跟随系统）" not in texts  # 在「翻译语言」子菜单里

        controller._menu.close()
        qapp.processEvents()
        assert not controller._menu.isVisible()
    finally:
        _dispose(controller, qapp)


def test_title_bar_menu_tooltip_follows_ui_language(qapp, gui_cfg):
    import main as main_module

    controller = main_module.AppController(qapp, gui_cfg)
    try:
        controller.apply_ui_language("en")
        qapp.processEvents()
        assert controller.float_window._menu_btn.toolTip() == "Menu"
        # 切换语言会重建菜单，浮窗仍挂着新菜单
        assert controller.float_window._context_menu is controller._menu
    finally:
        _dispose(controller, qapp)
