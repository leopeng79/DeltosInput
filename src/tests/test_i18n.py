"""中英文双语（i18n）测试：文案表完整性、语言解析、英文界面与实时切换。

所有用例默认由 ``conftest.py`` 固定为简体中文；本文件内的英文用例自行切换语言。
"""

from __future__ import annotations

import json
import os
import string
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

import config
import engines
import i18n


def _fields(text: str) -> set:
    """提取 str.format 模板中的占位符名集合。"""
    return {
        field_name
        for _literal, field_name, _spec, _conv in string.Formatter().parse(text)
        if field_name
    }


# ---------------------------------------------------------------------------
# 文案表与语言解析
# ---------------------------------------------------------------------------
def test_i18n_table_complete_and_placeholder_parity():
    """每个 key 的中英文都非空，且两边的 {占位符} 完全一致。"""
    assert len(i18n._STRINGS) > 80
    for key, pair in i18n._STRINGS.items():
        assert isinstance(pair, tuple) and len(pair) == 2, key
        zh, en = pair
        assert zh.strip(), "中文文案为空: %s" % key
        assert en.strip(), "English text is empty: %s" % key
        assert _fields(zh) == _fields(en), "占位符不一致: %s (%s vs %s)" % (
            key,
            _fields(zh),
            _fields(en),
        )


def test_i18n_t_returns_localized_text_and_formats():
    i18n.set_language("zh")
    assert i18n.t("menu.open_float", key="F9") == "打开边写边译浮窗（F9）"
    i18n.set_language("en")
    assert i18n.t("menu.open_float", key="F9") == "Open Floating Window (F9)"
    assert i18n.t("no.such.key") == "no.such.key"
    assert i18n.t("instant.footer", engine="Caiyun", seconds=0.94, seconds_left=6) == (
        "Caiyun · 0.9s · closes in 6s"
    )


def test_i18n_resolve_explicit_env_and_auto(monkeypatch):
    monkeypatch.delenv("CC_UI_LANG", raising=False)
    assert i18n.resolve("zh") == "zh"
    assert i18n.resolve("en") == "en"
    assert i18n.resolve("EN") == "en"
    assert i18n.resolve("auto") in ("zh", "en")
    assert i18n.resolve(None) in ("zh", "en")

    monkeypatch.setenv("CC_UI_LANG", "en")
    assert i18n.resolve("auto") == "en"
    monkeypatch.setenv("CC_UI_LANG", "zh")
    assert i18n.resolve("auto") == "zh"
    # 显式配置优先于环境变量
    assert i18n.resolve("en") == "en"


def test_config_default_ui_language_is_auto():
    assert config.DEFAULT_CONFIG["ui"] == {"lang": "auto", "theme": "apple"}
    with open(config.CONFIG_PATH, "r", encoding="utf-8") as fp:
        on_disk = json.load(fp)
    assert on_disk["ui"].get("lang") == "auto"


def test_language_and_engine_labels_follow_ui_language():
    i18n.set_language("zh")
    assert engines.pair_label("zh-CN", "ms") == "简体中文 → 马来语"
    assert engines.pair_label("zh-CN", "zh-TW") == "简体中文 → 繁體中文"
    assert engines.pair_label("zh-CN", "th") == "简体中文 → 泰语"
    assert engines.badge_label("zh-CN", "en") == "简体中文 ⇄ English"
    assert engines.badge_label("zh-CN", "pt") == "简体中文 ⇄ 葡萄牙语"
    assert engines.engine_label("caiyun") == "彩云小译"
    assert engines.engine_label("auto") == "自动（智能回退）"

    i18n.set_language("en")
    assert engines.pair_label("zh-CN", "ms") == "Chinese (Simplified) → Malay"
    assert engines.pair_label("fil", "zh-CN") == "Filipino → Chinese (Simplified)"
    assert engines.pair_label("zh-TW", "en") == "Chinese (Traditional) → English"
    assert engines.badge_label("zh-CN", "ko") == "Chinese (Simplified) ⇄ Korean"
    assert engines.badge_label("zh-CN", "de") == "Chinese (Simplified) ⇄ German"
    assert engines.engine_label("caiyun") == "Caiyun"
    assert engines.engine_label("auto") == "Auto (smart fallback)"
    assert engines.engine_label("openai") == "OpenAI-compatible"
    # 未登记的 key 用 fallback
    assert engines.engine_label("unknown", "MyFallback") == "MyFallback"


def test_engine_error_messages_are_localized():
    i18n.set_language("en")
    with pytest.raises(engines.EngineError, match="OpenAI-compatible engine is not configured"):
        engines.OpenAICompatEngine().translate("hello", "en", "zh-CN")
    i18n.set_language("zh")
    with pytest.raises(engines.EngineError, match="OpenAI 兼容引擎尚未配置"):
        engines.OpenAICompatEngine().translate("hello", "en", "zh-CN")


# ---------------------------------------------------------------------------
# GUI：英文界面与实时切换
# ---------------------------------------------------------------------------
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
    return data


def test_float_window_builds_in_english(qapp, gui_cfg):
    import ui_float

    i18n.set_language("en")
    window = ui_float.FloatWindow(gui_cfg)
    window.show()
    qapp.processEvents()

    assert window.windowTitle() == "DeltosInput · Write & Translate"
    assert window._title_label.text() == "DeltosInput · Write & Translate"
    assert window._status.text() == "Ready"
    assert window._hint_label.text().startswith("Enter paste & send")
    assert window._input_edit.placeholderText().startswith("Type Chinese")
    assert window._preview_placeholder_full == "Translation appears here in real time"
    assert window._preview.placeholderText().startswith("Translation appears here")
    assert window._lang_badge.toolTip() == "Swap source / target language"
    assert window._lang_btn.toolTip() == "Choose languages"
    assert window._pin_btn.toolTip() == "Pin (always on top, lock position)"
    assert window._collapse_btn.toolTip() == "Collapse to title bar"
    assert window._voice_btn.toolTip() == "Voice input (F10)"
    assert window._clear_btn.toolTip() == "Clear input"
    assert window._restore_btn.toolTip() == "Restore (nothing to restore)"
    assert window._close_btn.toolTip() == "Close (Esc)"
    assert window._engine_combo.toolTip() == "Translation engine"
    # 引擎下拉与语言菜单：英文
    texts = [window._engine_combo.itemText(i) for i in range(window._engine_combo.count())]
    assert texts[0] == "Auto" and "Caiyun" in texts
    src_texts = [a.text() for a in window._src_actions.values()]
    tgt_texts = [a.text() for a in window._tgt_actions.values()]
    assert "Chinese (Simplified)" in src_texts and "Chinese (Traditional)" in src_texts
    assert "Thai" in tgt_texts and "Portuguese" in tgt_texts
    # 徽标：中文界面下是「简体中文 ⇄ English」，英文界面下是「Chinese (Simplified) ⇄ English」
    assert window._lang_badge.text() == "Chinese (Simplified) ⇄ English"

    # 切到 en 后的英文就绪提示随方向变化
    window.set_language_pair("en", "zh-CN")
    qapp.processEvents()
    assert window._input_edit.placeholderText().startswith("Type English")
    assert window._lang_badge.text() == "English ⇄ Chinese (Simplified)"

    window.hide()
    window.deleteLater()
    qapp.processEvents()


def test_controller_switches_ui_language_live_and_persists(qapp, gui_cfg):
    """apply_ui_language("en") 立即刷新菜单 / 托盘 / 浮窗 / 弹窗并写入 config.json。"""
    import main as main_module

    controller = main_module.AppController(qapp, gui_cfg)
    try:
        assert controller.float_window.windowTitle() == "DeltosInput · 边写边译"
        assert controller.popup.windowTitle() == "即时翻译"

        controller.apply_ui_language("en")
        qapp.processEvents()

        # 菜单文案变英文
        texts = [a.text() for a in controller._menu.actions()]
        assert "Create Desktop Shortcut" in texts
        assert "Quit" in texts
        assert controller._action_float.text() == "Open Floating Window (F9)"
        assert controller._action_select.text() == "Instant Translate (F8)"
        assert controller._action_autostart.toolTip().startswith("Launch at startup")
        # 引擎子菜单与语言子菜单：英文
        engine_texts = [a.text() for a in controller._engine_actions.values()]
        assert "Auto (smart fallback)" in engine_texts and "Caiyun" in engine_texts
        src_texts = [a.text() for a in controller._src_lang_actions.values()]
        tgt_texts = [a.text() for a in controller._tgt_lang_actions.values()]
        assert "Chinese (Simplified)" in src_texts and "Chinese (Traditional)" in src_texts
        assert "Portuguese" in tgt_texts and "Vietnamese" in tgt_texts
        # 托盘 tooltip
        assert controller._tray.toolTip() == "DeltosInput (F9 window / F8 instant translate / F10 voice)"
        # 浮窗与弹窗
        assert controller.float_window.windowTitle() == "DeltosInput · Write & Translate"
        assert controller.float_window._status.text() == "Ready"
        assert controller.popup.windowTitle() == "Instant Translation"
        # 界面语言子菜单勾选在 en 上
        checked = [a.data() for a in controller._ui_lang_group.actions() if a.isChecked()]
        assert checked == ["en"]
        # 已写入 config.json
        with open(config.CONFIG_PATH, "r", encoding="utf-8") as fp:
            saved = json.load(fp)
        assert saved["ui"]["lang"] == "en"
        assert saved["ui"]["theme"] == "apple"
        # DEFAULT_CONFIG 不被污染
        assert config.DEFAULT_CONFIG["ui"] == {"lang": "auto", "theme": "apple"}

        # 切回中文
        controller.apply_ui_language("zh")
        qapp.processEvents()
        texts = [a.text() for a in controller._menu.actions()]
        assert "创建桌面快捷方式" in texts and "退出" in texts
        assert controller.float_window.windowTitle() == "DeltosInput · 边写边译"
        assert controller.float_window._status.text() == "就绪"
        assert controller.popup.windowTitle() == "即时翻译"
        assert controller._tray.toolTip() == "DeltosInput（F9 浮窗 / F8 即时翻译 / F10 语音）"

        # 非法值回退为 auto（跟随系统，不抛异常）
        controller.apply_ui_language("xx")
        qapp.processEvents()
        with open(config.CONFIG_PATH, "r", encoding="utf-8") as fp:
            saved = json.load(fp)["ui"]
            assert saved["lang"] == "auto" and saved["theme"] == "apple"
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()


def test_ensure_utf8_streams_reconfigures_and_replaces_missing(monkeypatch):
    """ensure_utf8_streams：可重配置的流切 UTF-8；windowed 下为 None 时替换为空设备。"""

    class FakeStream:
        def __init__(self):
            self.calls = []

        def reconfigure(self, **kwargs):
            self.calls.append(kwargs)

    out, err = FakeStream(), FakeStream()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    i18n.ensure_utf8_streams()
    assert out.calls == [{"encoding": "utf-8", "errors": "replace"}]
    assert err.calls == [{"encoding": "utf-8", "errors": "replace"}]

    # windowed 模式（pythonw）下流为 None：替换为空设备，print 中文不再报错
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    i18n.ensure_utf8_streams()
    replaced_out, replaced_err = sys.stdout, sys.stderr
    assert replaced_out is not None and replaced_err is not None
    try:
        print("中文")
    finally:
        replaced_out.close()
        replaced_err.close()
