"""翻译历史记录（history.py / ui_history.py）与浮窗 / 划词回填集成测试。"""

from __future__ import annotations

import json
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtWidgets import QApplication, QDialog

import config
import engines
import history
import i18n
import ui_float
import ui_history
import win_input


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
def hist_path(tmp_path, monkeypatch):
    """把 config.CONFIG_PATH 重定向到 tmp_path，历史文件随之为 tmp_path/history.json。"""
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    return str(tmp_path / "history.json")


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    data = dict(config.DEFAULT_CONFIG)
    data["debounce_ms"] = 50
    data["engine"] = "caiyun"
    data["openai"] = dict(config.DEFAULT_CONFIG["openai"])
    data["window"] = dict(config.DEFAULT_CONFIG["window"])
    data["speech"] = json.loads(json.dumps(config.DEFAULT_CONFIG["speech"]))
    return data


class StubEngine:
    """可控翻译引擎替身：返回 ``prefix + 原文大写``。"""

    def __init__(self, key="caiyun", label="彩云小译", prefix=""):
        self.key = key
        self.label = label
        self._prefix = prefix
        self.calls = []

    def available(self):
        return True

    def translate(self, text, src, tgt):
        self.calls.append((text, src, tgt))
        return "%s%s" % (self._prefix, text.upper())


def wait_until(app, predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


# ---------------------------------------------------------------------------
# 纯存储：history.py
# ---------------------------------------------------------------------------
def test_default_history_path_sits_next_to_config(hist_path):
    assert history.default_history_path() == hist_path
    assert history.HISTORY_FILENAME == "history.json"


def test_record_load_dedupe_and_persist(hist_path):
    first = history.record("你好", "Hello", "zh-CN", "en", "caiyun")
    assert first is not None and len(first["id"]) == 12 and first["ts"] > 0
    time.sleep(0.01)
    second = history.record("早上好", "Good morning", "zh-CN", "en", "mymemory")
    assert second is not None and second["id"] != first["id"]
    entries = history.load()
    assert [e["text"] for e in entries] == ["早上好", "你好"]
    assert entries[0]["engine"] == "mymemory"
    assert entries[1]["translated"] == "Hello"

    # 相同原文 + 方向：去重并置顶，译文 / 引擎更新为最新
    time.sleep(0.01)
    again = history.record("你好", "Hi there", "zh-CN", "en", "google")
    entries = history.load()
    assert len(entries) == 2
    assert entries[0]["id"] == again["id"]
    assert entries[0]["translated"] == "Hi there" and entries[0]["engine"] == "google"
    assert entries[1]["text"] == "早上好"

    # 同原文但方向不同：视为不同记录
    history.record("你好", "こんにちは", "zh-CN", "ja", "mymemory")
    assert len(history.load()) == 3

    # 落盘为 UTF-8 且不转义中文
    raw = open(hist_path, encoding="utf-8").read()
    assert "早上好" in raw and "Good morning" in raw
    data = json.loads(raw)
    assert data["version"] == 1 and isinstance(data["entries"], list)


def test_record_skips_empty_text_or_translation(hist_path):
    assert history.record("", "Hello", "zh-CN", "en") is None
    assert history.record("你好", "   ", "zh-CN", "en") is None
    assert history.load() == []


def test_record_keeps_emoji_and_unicode(hist_path):
    history.record("明天开会 😀🎉", "Meeting tomorrow 😀🎉", "zh-CN", "en", "caiyun")
    entry = history.load()[0]
    assert entry["text"] == "明天开会 😀🎉"
    assert entry["translated"] == "Meeting tomorrow 😀🎉"
    assert "😀" in open(hist_path, encoding="utf-8").read()


def test_record_caps_at_max_entries(hist_path):
    for i in range(history.MAX_ENTRIES + 5):
        history.record("原文 %d" % i, "译文 %d" % i, "zh-CN", "en", "caiyun")
    entries = history.load()
    assert len(entries) == history.MAX_ENTRIES
    assert entries[0]["text"] == "原文 %d" % (history.MAX_ENTRIES + 4)
    assert entries[-1]["text"] == "原文 5"


def test_remove_and_clear(hist_path):
    a = history.record("甲", "A", "zh-CN", "en")
    b = history.record("乙", "B", "zh-CN", "en")
    assert history.remove("no-such-id") is False
    assert history.remove(a["id"]) is True
    assert [e["text"] for e in history.load()] == ["乙"]
    assert history.clear() is True
    assert history.load() == []
    # 清空后仍可继续记录
    history.record("丙", "C", "zh-CN", "en")
    assert [e["text"] for e in history.load()] == ["丙"]
    assert b["id"] != a["id"]


def test_corrupt_or_legacy_file_is_tolerated(hist_path):
    with open(hist_path, "w", encoding="utf-8") as fp:
        fp.write("{not valid json")
    assert history.load() == []
    history.record("你好", "Hello", "zh-CN", "en")
    assert history.load()[0]["text"] == "你好"

    # 兼容直接是列表的旧格式；无效条目被丢弃
    with open(hist_path, "w", encoding="utf-8") as fp:
        json.dump([{"text": "旧记录", "translated": "Old"}, {"text": "", "translated": "x"}, "bad"], fp)
    entries = history.load()
    assert len(entries) == 1 and entries[0]["text"] == "旧记录"
    assert entries[0]["id"] and entries[0]["src"] == ""


# ---------------------------------------------------------------------------
# 历史记录对话框：ui_history.py
# ---------------------------------------------------------------------------
def test_format_entry_contains_meta_source_and_translation(hist_path):
    entry = {
        "id": "x1",
        "ts": int(time.mktime((2026, 12, 17, 15, 30, 0, 0, 0, -1))),
        "src": "zh-CN",
        "tgt": "en",
        "text": "明天开会 😀",
        "translated": "Meeting tomorrow 😀",
        "engine": "caiyun",
    }
    text = ui_history.format_entry(entry)
    lines = text.split("\n")
    assert len(lines) == 3
    assert "12-17 15:30" in lines[0] and "简体中文 → English" in lines[0] and "彩云小译" in lines[0]
    assert lines[1] == "明天开会 😀"
    assert lines[2] == "→ Meeting tomorrow 😀"


def test_history_dialog_lists_searches_and_uses(qapp, hist_path):
    history.record("第一句", "First sentence", "zh-CN", "en", "caiyun")
    history.record("第二句 😀", "Second sentence 😀", "zh-CN", "en", "mymemory")
    dialog = ui_history.HistoryDialog(None, "apple")
    assert dialog.entry_count() == 2
    assert dialog.entries()[0]["text"] == "第二句 😀"
    assert dialog.selected_entry()["text"] == "第二句 😀"
    assert "2" in dialog._count.text()

    # 搜索（大小写不敏感，匹配原文或译文）
    dialog.set_query("FIRST")
    assert dialog.entry_count() == 1
    assert dialog.selected_entry()["text"] == "第一句"
    dialog.set_query("😀")
    assert dialog.entry_count() == 1
    dialog.set_query("no-such-text")
    assert dialog.entry_count() == 0
    assert dialog.selected_entry() is None
    assert not dialog._use_btn.isEnabled()
    assert dialog._empty.isVisible() or not dialog._empty.isHidden()
    dialog.set_query("")
    assert dialog.entry_count() == 2

    # 选中并「填入原文」→ Accepted + chosen_entry
    dialog.select_row(1)
    dialog.use_selected()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.chosen_entry()["text"] == "第一句"
    dialog.deleteLater()
    qapp.processEvents()


def test_history_dialog_copy_delete_and_clear(qapp, hist_path):
    history.record("甲", "Alpha", "zh-CN", "en", "caiyun")
    history.record("乙", "Beta", "zh-CN", "en", "caiyun")
    dialog = ui_history.HistoryDialog(None, "apple")
    dialog.select_row(0)
    assert dialog.copy_selected() is True
    assert QApplication.clipboard().text() == "Beta"
    assert dialog._copy_btn.text() == i18n.t("history.copied")

    # 删除选中项：列表与文件同步
    assert dialog.delete_selected() is True
    assert dialog.entry_count() == 1
    assert [e["text"] for e in history.load()] == ["甲"]
    assert dialog.selected_entry()["text"] == "甲"

    # 清空全部
    dialog.clear_all()
    assert dialog.entry_count() == 0
    assert history.load() == []
    assert not dialog._clear_btn.isEnabled()
    assert not dialog._use_btn.isEnabled()
    dialog.deleteLater()
    qapp.processEvents()


def test_history_dialog_empty_state(qapp, hist_path):
    dialog = ui_history.HistoryDialog(None, "apple")
    assert dialog.entry_count() == 0
    assert dialog.selected_entry() is None
    assert not dialog._empty.isHidden()
    assert dialog._count.text() == i18n.t("history.count", n=0)
    dialog.deleteLater()
    qapp.processEvents()


def test_history_dialog_english_ui(qapp, hist_path):
    i18n.set_language("en")
    try:
        history.record("你好", "Hello", "zh-CN", "en", "caiyun")
        dialog = ui_history.HistoryDialog(None, "apple")
        assert dialog.windowTitle() == "Translation History"
        assert dialog._use_btn.text() == "Use Original"
        assert dialog._clear_btn.text() == "Clear All"
        assert "1" in dialog._count.text()
        text = dialog._list.item(0).text()
        assert "Chinese (Simplified) → English" in text and "Caiyun" in text
        dialog.deleteLater()
        qapp.processEvents()
    finally:
        i18n.set_language("zh")


# ---------------------------------------------------------------------------
# 浮窗 / 划词 / 菜单 集成
# ---------------------------------------------------------------------------
def test_float_window_records_history_after_translation(qapp, cfg, monkeypatch):
    monkeypatch.setitem(engines.ENGINES, "caiyun", StubEngine(prefix="EN:"))
    window = ui_float.FloatWindow(cfg)
    window._input_edit.setPlainText("明天开会 😀")
    assert wait_until(qapp, lambda: window._preview.toPlainText() == "EN:明天开会 😀", 4.0)
    entries = history.load()
    assert len(entries) == 1
    entry = entries[0]
    assert entry["text"] == "明天开会 😀"
    assert entry["translated"] == "EN:明天开会 😀"
    assert (entry["src"], entry["tgt"], entry["engine"]) == ("zh-CN", "en", "caiyun")
    window.deleteLater()
    qapp.processEvents()


def test_float_window_history_button_emits_signal(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    fired = []
    window.history_requested.connect(lambda: fired.append(True))
    window._history_btn.click()
    qapp.processEvents()
    assert fired == [True]
    assert window._history_btn.toolTip() == i18n.t("float.tip.history")
    window.deleteLater()
    qapp.processEvents()


def test_float_window_recall_history_switches_pair_and_retranslates(qapp, cfg, monkeypatch):
    stub = StubEngine(prefix="OUT:")
    monkeypatch.setitem(engines.ENGINES, "caiyun", stub)
    window = ui_float.FloatWindow(cfg)
    assert window._lang_pair() == ("zh-CN", "en")
    entry = {"id": "r1", "ts": 1, "src": "zh-CN", "tgt": "ja", "text": "早上好 😀", "translated": "おはよう 😀", "engine": "caiyun"}
    window.recall_history(entry)
    assert window._lang_pair() == ("zh-CN", "ja")
    assert window._input_edit.toPlainText() == "早上好 😀"
    assert wait_until(qapp, lambda: window._preview.toPlainText() == "OUT:早上好 😀", 4.0)
    assert stub.calls[-1] == ("早上好 😀", "zh-CN", "ja")
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["target_lang"] == "ja" and saved["direction_auto"] is False
    window.deleteLater()
    qapp.processEvents()


def test_select_worker_records_history(qapp, cfg, monkeypatch):
    import main as main_module

    controller = main_module.AppController(qapp, cfg)
    try:
        monkeypatch.setattr(win_input, "copy_selection_text", lambda limit=500: "今天天气很好 😀")
        result = engines.TranslateResult(
            text="The weather is nice today 😀",
            engine_key="mymemory",
            engine_label="MyMemory",
            elapsed_ms=120.0,
        )
        monkeypatch.setattr(engines, "translate_with_fallback", lambda *a, **k: result)
        received = []
        controller.popup_ready.connect(lambda *args: received.append(args))
        controller._select_worker()
        qapp.processEvents()
        assert received and received[0][1] == result.text
        entries = history.load()
        assert entries[0]["text"] == "今天天气很好 😀"
        assert entries[0]["translated"] == "The weather is nice today 😀"
        assert (entries[0]["src"], entries[0]["tgt"], entries[0]["engine"]) == ("zh-CN", "en", "mymemory")
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()


def test_menu_has_history_action_and_dialog_wiring(qapp, cfg, monkeypatch):
    import main as main_module

    controller = main_module.AppController(qapp, cfg)
    try:
        assert controller._action_history is not None
        assert controller._action_history.text() == i18n.t("menu.history")
        assert controller.float_window._context_menu is controller._menu
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()
