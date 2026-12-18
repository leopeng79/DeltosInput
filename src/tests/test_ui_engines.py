"""v0.6.0 新功能测试：自定义引擎管理对话框 / 引擎入口 / 输入与译文双侧自适应高度 / Mozhi。"""

from __future__ import annotations

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

import config
import engines
import i18n
import ui_engines
import ui_float


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    yield app


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    data = dict(config.DEFAULT_CONFIG)
    data["debounce_ms"] = 50
    data["engine"] = "auto"
    data["openai"] = dict(config.DEFAULT_CONFIG["openai"])
    data["window"] = dict(config.DEFAULT_CONFIG["window"])
    data["ui"] = dict(config.DEFAULT_CONFIG["ui"])
    data["custom_engines"] = []
    return data


# ---------------------------------------------------------------------------
# 预设与校验
# ---------------------------------------------------------------------------
def test_presets_are_valid_and_unique():
    ids = [p["id"] for p in engines.CUSTOM_ENGINE_PRESETS]
    keys = [p["key"] for p in engines.CUSTOM_ENGINE_PRESETS]
    assert len(ids) == len(set(ids)) >= 10
    assert len(keys) == len(set(keys))
    for preset in engines.CUSTOM_ENGINE_PRESETS:
        spec = {k: v for k, v in preset.items() if k not in ("id", "label")}
        clean, error = ui_engines.validate_spec(spec)
        assert clean is not None, "%s: %s" % (preset["id"], error)
        assert clean["key"] == preset["key"]
        assert clean["type"] == preset["type"]
        # 每个预设都要有说明文案（中英文均非空）
        key = "engine.custom.preset.%s" % preset["id"]
        assert i18n.t(key) != key


def test_validate_spec_rejects_bad_input():
    base = {"key": "my_engine", "name": "Mine", "type": "openai", "url": "https://x.test/v1", "model": "m"}
    assert ui_engines.validate_spec(dict(base))[0] is not None

    bad = dict(base, key="Bad-Key")
    assert "key" in ui_engines.validate_spec(bad)[1].lower() or "小写" in ui_engines.validate_spec(bad)[1]
    assert ui_engines.validate_spec(dict(base, key="google"))[0] is None
    assert ui_engines.validate_spec(dict(base, key="auto"))[0] is None
    assert ui_engines.validate_spec(dict(base, name=""))[0] is None
    assert ui_engines.validate_spec(dict(base, url=""))[0] is None
    assert ui_engines.validate_spec(dict(base, url="ftp://x"))[0] is None
    assert ui_engines.validate_spec(dict(base, model=""))[0] is None
    assert ui_engines.validate_spec(dict(base, timeout="99"))[0] is None
    assert ui_engines.validate_spec(dict(base, timeout="abc"))[0] is None
    assert ui_engines.validate_spec(dict(base, lang_map_raw="{bad"))[0] is None
    assert ui_engines.validate_spec(dict(base), existing_keys=["my_engine"])[0] is None

    # deepl 允许 URL 留空（按 key 后缀自动选 Free / Pro）
    deepl, err = ui_engines.validate_spec(
        {"key": "deepl_free", "name": "DeepL Free", "type": "deepl", "url": "", "api_key": "k:fx"}
    )
    assert err == "" and deepl["type"] == "deepl" and "url" not in deepl

    # generic 解析 headers / body / response_path
    generic, err = ui_engines.validate_spec(
        {
            "key": "my_http",
            "name": "My HTTP",
            "type": "generic",
            "url": "https://api.test/t?key={api_key}",
            "method": "post",
            "headers_raw": '{"X-Key": "{api_key}"}',
            "body_raw": '{"q": "{text}", "to": "{tgt}"}',
            "response_path": "data.0.text",
        }
    )
    assert err == "" and generic["method"] == "POST"
    assert generic["headers"] == {"X-Key": "{api_key}"}
    assert generic["body"] == {"q": "{text}", "to": "{tgt}"}
    assert generic["response_path"] == "data.0.text"


# ---------------------------------------------------------------------------
# 对话框
# ---------------------------------------------------------------------------
def test_dialog_add_from_template_save(qapp):
    dialog = ui_engines.EngineManagerDialog(None, [], "apple")
    assert dialog._list.count() == 0
    idx = dialog._tpl_combo.findData("deepl_free")
    dialog._tpl_combo.setCurrentIndex(idx)
    dialog._add_from_template()
    assert dialog._list.count() == 1
    assert dialog._key_edit.text() == "deepl_free"
    assert dialog._name_edit.text() == "DeepL Free"
    assert dialog._type_combo.currentData() == "deepl"
    dialog.set_field("api_key", "abc:fx")
    assert dialog.save() is True
    assert dialog.selected_key() == "deepl_free"
    specs = dialog.specs()
    assert len(specs) == 1
    assert specs[0] == {
        "key": "deepl_free",
        "name": "DeepL Free",
        "type": "deepl",
        "timeout": 10.0,
        "api_key": "abc:fx",
    }
    dialog.close()


def test_dialog_generic_preset_and_validation(qapp):
    dialog = ui_engines.EngineManagerDialog(None, [], "apple")
    idx = dialog._tpl_combo.findData("azure")
    dialog._tpl_combo.setCurrentIndex(idx)
    dialog._add_from_template()
    assert dialog._type_combo.currentData() == "generic"
    assert dialog._headers_edit.text().startswith('{"Ocp-Apim-Subscription-Key"')
    assert dialog._body_edit.toPlainText() == '[{"Text": "{text}"}]'
    assert dialog._path_edit.text() == "0.translations.0.text"
    dialog.set_field("api_key", "secret")
    assert dialog.save() is True
    spec = dialog.specs()[0]
    assert spec["key"] == "azure" and spec["headers"]["Ocp-Apim-Subscription-Key"] == "{api_key}"
    assert spec["lang_map"] == {"zh-CN": "zh-Hans", "zh-TW": "zh-Hant"}

    # 非法 key 阻止保存并提示
    dialog.set_field("key", "Bad Key")
    assert dialog.save() is False
    assert dialog._error.text()
    dialog.close()


def test_dialog_duplicate_and_remove(qapp):
    dialog = ui_engines.EngineManagerDialog(
        None,
        [{"key": "one", "name": "One", "type": "libretranslate", "url": "http://127.0.0.1:5000"}],
        "apple",
    )
    assert dialog._list.count() == 1
    dialog._duplicate_current()
    assert dialog._list.count() == 2
    assert dialog._key_edit.text() == "one_copy"
    assert dialog._name_edit.text() == "One (copy)"
    dialog._remove_current()
    assert dialog._list.count() == 1
    assert dialog._key_edit.text() == "one"
    dialog._remove_current()
    assert dialog._list.count() == 0
    assert dialog.save() is True
    assert dialog.specs() == []
    dialog.close()


# ---------------------------------------------------------------------------
# 浮窗下拉框入口 + 控制器保存
# ---------------------------------------------------------------------------
def test_float_combo_has_custom_entry_and_emits(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    combo = window._engine_combo
    custom_index = combo.findData(ui_float._CUSTOM_ENGINE_ITEM)
    assert custom_index == combo.count() - 1
    assert combo.itemText(custom_index).startswith("＋")
    assert combo.itemData(custom_index - 1) is None  # 分隔线
    fired = []
    window.custom_engine_requested.connect(lambda: fired.append(True))
    before = combo.currentData()
    combo.setCurrentIndex(custom_index)
    qapp.processEvents()
    assert fired == [True]
    assert combo.currentData() == before  # 选择被还原，不会误切引擎
    window.close()


def test_refresh_engines_shows_registered_custom_engine(qapp, cfg, monkeypatch):
    monkeypatch.setattr(engines, "ENGINE_LABELS", dict(engines.ENGINE_LABELS))
    monkeypatch.setattr(engines, "ENGINES", dict(engines.ENGINES))
    specs = [{"key": "my_llm", "name": "My LLM", "type": "openai", "url": "https://x.test/v1", "model": "m"}]
    assert engines.configure_custom_engines(specs) == ["my_llm"]
    try:
        window = ui_float.FloatWindow(cfg)
        window.refresh_engines("my_llm")
        combo = window._engine_combo
        assert combo.findData("my_llm") >= 0
        assert combo.currentData() == "my_llm"
        assert "My LLM" in [combo.itemText(i) for i in range(combo.count())]
        # 自定义引擎被删后回退到 auto
        engines.configure_custom_engines([])
        window.refresh_engines("my_llm")
        assert window._engine_combo.currentData() == "auto"
        window.close()
    finally:
        engines.configure_custom_engines([])


def test_controller_save_custom_engines_updates_menu_and_combo(qapp, cfg, monkeypatch):
    import main as main_module

    controller = main_module.AppController(qapp, cfg)
    try:
        specs = [
            {"key": "my_llm", "name": "My LLM", "type": "openai", "url": "https://x.test/v1", "model": "m"}
        ]
        controller._save_custom_engines(specs, "my_llm")
        assert controller._cfg["custom_engines"] == specs
        assert controller._cfg["engine"] == "my_llm"
        assert "my_llm" in controller._engine_actions
        assert "my_llm" in [a.data() for a in controller._engine_menu.actions() if a.data()]
        assert controller.float_window._engine_combo.currentData() == "my_llm"
        # 引擎菜单底部有自定义入口
        texts = [a.text() for a in controller._engine_menu.actions()]
        assert texts[-1] == i18n.t("menu.engine_custom")
        # 删除后回退 auto 且菜单同步移除
        controller._save_custom_engines([], "")
        assert controller._cfg["engine"] == "auto"
        assert "my_llm" not in controller._engine_actions
        assert controller.float_window._engine_combo.currentData() == "auto"
    finally:
        engines.configure_custom_engines([])
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()


# ---------------------------------------------------------------------------
# 输入 / 译文双侧自动高度（保留一行空余）
# ---------------------------------------------------------------------------
def test_body_height_follows_input_and_preview(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.resize(640, window.height())
    window.show()
    qapp.processEvents()
    min_h = window._min_body_height()
    max_h = window._max_body_height()
    line_h = window._input_edit.fontMetrics().lineSpacing()
    assert window._body_h == min_h

    # 仅输入 1 行：保持最小高度（2 行：1 行文字 + 1 行空余）
    window._input_edit.setPlainText("hello")
    qapp.processEvents()
    assert window._body_h == min_h

    # 输入多行：随输入行数增高
    window._input_edit.setPlainText("\n".join("line %d" % i for i in range(5)))
    qapp.processEvents()
    assert min_h < window._body_h <= max_h

    # 输入清空但译文很长（模拟长译文）：译文侧单独撑高窗口
    window._input_edit.blockSignals(True)
    window._input_edit.clear()
    window._input_edit.blockSignals(False)
    window._preview.setPlainText("\n".join("translated line %d" % i for i in range(6)))
    window._fit_body()
    qapp.processEvents()
    assert window._body_h > min_h

    # 译文继续变长：封顶在最大行数
    window._preview.setPlainText("\n".join("translated line %d" % i for i in range(30)))
    window._fit_body()
    qapp.processEvents()
    assert window._body_h == max_h

    # 清空译文：回落最小高度
    window._preview.clear()
    window._fit_body()
    qapp.processEvents()
    assert window._body_h == min_h

    # 1 行输入 + 1 行译文时高度 = 2 行（含 1 行空余）
    window._input_edit.setPlainText("hi")
    window._preview.setPlainText("你好")
    window._fit_body()
    qapp.processEvents()
    assert window._body_h == min_h
    assert line_h > 0
    window.close()


def test_preview_result_grows_window(qapp, cfg, monkeypatch):
    """真实翻译结果写入预览区时，窗口高度随译文行数自动增高。"""
    window = ui_float.FloatWindow(cfg)
    window.resize(640, window.height())
    window.show()
    qapp.processEvents()
    min_h = window._min_body_height()
    result = engines.TranslateResult(
        text="\n".join("A long translated line %d" % i for i in range(6)),
        engine_key="mymemory",
        engine_label="MyMemory",
        elapsed_ms=10.0,
    )
    window._show_result(result)
    qapp.processEvents()
    assert window._body_h > min_h
    window.close()


# ---------------------------------------------------------------------------
# Mozhi 引擎
# ---------------------------------------------------------------------------
class _FakeResp:
    def __init__(self, payload=None, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.HTTPError("HTTP %d" % self.status_code)

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_mozhi_request_mapping_and_parse(monkeypatch):
    calls = []

    class _Session:
        def get(self, url, timeout=None, **kwargs):
            calls.append({"url": url, "params": kwargs.get("params")})
            return _FakeResp({"translated-text": "你好，今天好吗？"})

    monkeypatch.setattr(engines, "_session", lambda: _Session())
    monkeypatch.delenv("CC_MOZHI_URL", raising=False)
    out = engines.MozhiEngine().translate("Hello, how are you today?", "en", "zh-CN")
    assert out == "你好，今天好吗？"
    assert calls[0]["url"] == "https://mozhi.pussthecat.org/api/translate"
    assert calls[0]["params"] == {
        "engine": "yandex",
        "from": "en",
        "to": "zh",
        "text": "Hello, how are you today?",
    }
    # fil → tl
    engines.MozhiEngine().translate("Hello", "en", "fil")
    assert calls[1]["params"]["to"] == "tl"


def test_mozhi_errors(monkeypatch):
    class _Session:
        def __init__(self, payload):
            self.payload = payload

        def get(self, url, timeout=None, **kwargs):
            return _FakeResp(self.payload)

    monkeypatch.setattr(engines, "_session", lambda: _Session({}))
    with pytest.raises(engines.EngineError, match="未返回译文"):
        engines.MozhiEngine().translate("hello", "en", "zh-CN")
    monkeypatch.setattr(engines, "_session", lambda: _Session(["bad"]))
    with pytest.raises(engines.EngineError, match="格式异常"):
        engines.MozhiEngine().translate("hello", "en", "zh-CN")
