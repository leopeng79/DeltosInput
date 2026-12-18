"""v0.4.0 新界面功能离屏测试：Emoji 面板、RTL 对齐、语音输入状态机。"""

from __future__ import annotations

import copy
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton

import config
import engines
import i18n
import speech
import themes
import ui_emoji
import ui_float
import win_input


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture(autouse=True)
def _reset_speech():
    speech.reset_speech_engines()
    yield
    speech.reset_speech_engines()


@pytest.fixture(autouse=True)
def _clean_engine_cache():
    engines.clear_cache()
    yield
    engines.clear_cache()


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    data = copy.deepcopy(config.DEFAULT_CONFIG)
    data["debounce_ms"] = 50
    data["engine"] = "caiyun"
    return data


class StubEngine:
    """可控翻译引擎替身：返回原文大写。"""

    def __init__(self, key="caiyun", label="彩云小译"):
        self.key = key
        self.label = label
        self.calls = []

    def available(self):
        return True

    def translate(self, text, src, tgt):
        self.calls.append((text, src, tgt))
        return text.upper()


def wait_until(app, predicate, timeout=4.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


def install_engine(monkeypatch, engine=None):
    engine = engine or StubEngine()
    monkeypatch.setitem(engines.ENGINES, engine.key, engine)
    return engine


@pytest.fixture
def paste_recorder(monkeypatch):
    calls = []

    def _fake_paste(hwnd, text, auto_enter=True):
        calls.append({"hwnd": hwnd, "text": text, "auto_enter": auto_enter})
        return True

    monkeypatch.setattr(win_input, "paste_to_window", _fake_paste)
    return calls


class FakeRecorder:
    """录音器替身：不碰真实麦克风，可控制 elapsed 与返回的 WAV。"""

    instances = []

    def __init__(self, sample_rate=speech.SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.started_max = None
        self.stopped = False
        self.cancelled = False
        self.error = None
        self.wav = b"RIFF" + b"\x00" * 100
        self._elapsed = 0.0
        FakeRecorder.instances.append(self)

    def start(self, max_seconds=60):
        if self.error is not None:
            raise self.error
        self.started_max = max_seconds

    def elapsed(self):
        return self._elapsed

    def stop(self):
        self.stopped = True
        return self.wav

    def cancel(self):
        self.cancelled = True


@pytest.fixture
def voice_env(monkeypatch):
    """配置一个本机 OpenAI 兼容语音引擎（max_seconds=20）+ 替身录音器。"""
    FakeRecorder.instances = []
    speech.configure_speech(
        {
            "openai": {
                "base_url": "http://127.0.0.1:9999/v1",
                "model": "whisper-1",
                "max_seconds": 20,
            }
        }
    )
    monkeypatch.setattr(speech, "AudioRecorder", FakeRecorder)
    return FakeRecorder


# ---------------------------------------------------------------------------
# Emoji 面板
# ---------------------------------------------------------------------------
def test_emoji_panel_categories_buttons_and_choose(qapp):
    panel = ui_emoji.EmojiPanel("apple")
    try:
        assert len(ui_emoji.EMOJI_CATEGORIES) == 4
        assert ui_emoji.COLUMNS == 8
        assert panel.category_index() == 0
        buttons = panel.emoji_buttons()
        assert len(buttons) == 24
        assert buttons[0].text() == "😀"
        assert "emojiBtn" in themes.emoji_qss("apple")

        panel._select_category(1)
        assert panel.category_index() == 1
        assert panel.emoji_buttons()[0].text() == "👍"
        panel._select_category(2)
        assert panel.emoji_buttons()[0].text() == "❤️"
        panel._select_category(3)
        assert panel.emoji_buttons()[0].text() == "✨"
        # 越界下标被忽略
        panel._select_category(99)
        assert panel.category_index() == 3

        chosen = []
        panel.emoji_chosen.connect(chosen.append)
        panel._select_category(0)
        panel.emoji_buttons()[2].click()
        assert chosen == ["😄"]
        assert panel.isVisible() is False

        panel.apply_theme("cyberpunk")
        assert panel._theme == "cyberpunk"
        assert "emojiCard" in panel.styleSheet()
    finally:
        panel.deleteLater()
        qapp.processEvents()


def test_emoji_panel_retranslate_and_show_under(qapp):
    anchor = QPushButton("anchor")
    anchor.show()
    panel = ui_emoji.EmojiPanel("apple", anchor)
    try:
        i18n.set_language("en")
        panel.retranslate()
        assert panel._title.text() == "Emoji"
        assert panel._tab_buttons[0].toolTip() == "Smileys"
        assert panel._tab_buttons[1].toolTip() == "Gestures"

        panel.show_under(anchor)
        qapp.processEvents()
        assert panel.isVisible() is True
        panel.hide()
    finally:
        panel.deleteLater()
        anchor.deleteLater()
        qapp.processEvents()


def test_float_emoji_button_toggles_panel_and_inserts_at_cursor(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("你好")
        cursor = window._input_edit.textCursor()
        cursor.setPosition(1)
        window._input_edit.setTextCursor(cursor)

        window._on_emoji_clicked()
        qapp.processEvents()
        assert window._emoji_panel.isVisible() is True
        window._on_emoji_clicked()
        qapp.processEvents()
        assert window._emoji_panel.isVisible() is False

        window._insert_emoji("😀")
        assert window._input_edit.toPlainText() == "你😀好"
        # 插入触发防抖 → 自动翻译，预览包含 emoji
        assert wait_until(qapp, lambda: window._preview.toPlainText() == "你😀好")

        assert window._emoji_btn.toolTip() == "插入 Emoji 表情"
        assert window._history_btn.toolTip() == "历史记录"
        window.retranslate_ui()
        i18n.set_language("en")
        window.retranslate_ui()
        assert window._emoji_btn.toolTip() == "Insert emoji"
        assert window._history_btn.toolTip() == "History"
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


# ---------------------------------------------------------------------------
# RTL 对齐
# ---------------------------------------------------------------------------
def test_rtl_helpers():
    assert engines.is_rtl("ar") is True
    assert engines.is_rtl("en") is False
    assert engines.is_rtl("hi") is False
    assert engines.is_rtl("tr") is False
    assert engines.is_rtl("bn") is False
    assert engines.is_rtl("") is False


def test_rtl_language_pair_sets_text_alignment_without_retrigger(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window.set_language_pair("zh-CN", "ar")
        qapp.processEvents()
        assert window._lang_pair() == ("zh-CN", "ar")
        assert window._input_edit.alignment() == Qt.AlignmentFlag.AlignLeft
        assert window._preview.alignment() == Qt.AlignmentFlag.AlignRight
        assert window._lang_badge.text() == "简体中文 ⇄ 阿拉伯语"

        window.set_language_pair("ar", "en")
        qapp.processEvents()
        assert window._input_edit.alignment() == Qt.AlignmentFlag.AlignRight
        assert window._preview.alignment() == Qt.AlignmentFlag.AlignLeft

        # 翻译结果出来后仍保持目标语言方向，且对齐切换不会再次触发翻译
        window._input_edit.setPlainText("مرحبا")
        assert wait_until(qapp, lambda: window._preview.toPlainText() == "مرحبا")
        assert wait_until(qapp, lambda: window.is_translating() is False)
        assert window._preview.alignment() == Qt.AlignmentFlag.AlignLeft

        window.set_language_pair("en", "ar")
        window._input_edit.setPlainText("hello")
        assert wait_until(qapp, lambda: window._preview.toPlainText() == "HELLO")
        assert window._preview.alignment() == Qt.AlignmentFlag.AlignRight
        assert window._input_edit.alignment() == Qt.AlignmentFlag.AlignLeft
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


# ---------------------------------------------------------------------------
# 语音输入状态机
# ---------------------------------------------------------------------------
def test_voice_records_recognizes_translates_and_auto_sends(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    calls = []

    def fake_transcribe(wav, preferred="auto", language=""):
        calls.append({"wav": wav, "preferred": preferred, "language": language})
        return speech.SpeechResult(
            text="你好世界", engine_key="openai", engine_label="OpenAI 语音", elapsed_ms=12.0
        )

    monkeypatch.setattr(speech, "transcribe", fake_transcribe)
    cfg["auto_send"] = True
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.start_voice(0) is True
        rec = voice_env.instances[-1]
        assert rec.started_max == 20  # 最长录音时长由语音引擎 max_seconds 决定
        assert window.voice_state() == "recording"
        assert "聆听中 · 剩余 0:20（最长 0:20）" in window._status.text()
        assert "再按 F10 或点麦克风结束" in window._status.text()
        assert window._hint_label.text() == "再按 F10 或点麦克风结束并识别 · Esc 取消"
        # 麦克风按钮高亮 + 旁边倒计时徽标显示剩余时间
        assert window._voice_btn.isChecked() is True
        assert window._voice_btn.toolTip() == "结束录音并识别（F10）"
        assert window._voice_countdown.isVisible() is True
        assert window._voice_countdown.text() == "0:20"

        # 录音中按 Enter 不提交
        window._on_submit(True)
        assert paste_recorder == []

        rec._elapsed = 12.4
        window._tick_voice()
        # 剩余 7.6s → 倒计时向上取整显示 0:08
        assert "聆听中 · 剩余 0:08（最长 0:20）" in window._status.text()
        assert window._voice_countdown.text() == "0:08"

        window.toggle_voice(0)
        assert rec.stopped is True
        assert window.voice_state() == "recognizing"
        assert window._status.text() == "语音识别中…"
        assert window._voice_btn.isChecked() is False
        assert window._voice_countdown.isVisible() is False

        assert wait_until(qapp, lambda: len(paste_recorder) == 1)
        assert calls[0]["wav"] == rec.wav
        assert calls[0]["language"] == "zh"
        assert calls[0]["preferred"] == "auto"
        assert paste_recorder[0]["text"] == "你好世界"
        assert paste_recorder[0]["auto_enter"] is True
        assert window.voice_state() == "idle"
        assert window._hint_label.text() == i18n.t("float.hint")
        assert window.isVisible() is False
        # 上屏后浮窗隐藏并清空内容（与普通 Enter 上屏一致）
        assert wait_until(qapp, lambda: window._input_edit.toPlainText() == "")
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_reaches_engine_max_seconds_and_auto_stops(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    monkeypatch.setattr(
        speech,
        "transcribe",
        lambda wav, preferred="auto", language="": speech.SpeechResult(
            text="hello", engine_key="openai", engine_label="OpenAI 语音"
        ),
    )
    cfg["auto_send"] = True
    cfg["source_lang"] = "en"
    cfg["target_lang"] = "zh-CN"
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.start_voice(0) is True
        rec = voice_env.instances[-1]
        rec._elapsed = 20.0
        window._tick_voice()  # 到达引擎上限：自动结束并识别
        assert rec.stopped is True
        assert window.voice_state() == "recognizing"
        assert wait_until(qapp, lambda: len(paste_recorder) == 1)
        assert paste_recorder[0]["text"] == "HELLO"
        assert window.voice_state() == "idle"
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_auto_send_disabled_only_fills_preview(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    monkeypatch.setattr(
        speech,
        "transcribe",
        lambda wav, preferred="auto", language="": speech.SpeechResult(
            text="你好世界", engine_key="openai", engine_label="OpenAI 语音"
        ),
    )
    cfg["auto_send"] = False
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.start_voice(0) is True
        window.stop_voice()
        assert wait_until(qapp, lambda: window._preview.toPlainText() == "你好世界")
        assert wait_until(qapp, lambda: window.voice_state() == "idle")
        assert paste_recorder == []
        assert window.isVisible() is True
        assert window._input_edit.toPlainText() == "你好世界"
        assert window._voice_auto_send is False
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_same_language_auto_sends_without_translation(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    monkeypatch.setattr(
        speech,
        "transcribe",
        lambda wav, preferred="auto", language="": speech.SpeechResult(
            text="你好世界", engine_key="openai", engine_label="OpenAI 语音"
        ),
    )
    cfg["auto_send"] = True
    cfg["source_lang"] = "zh-CN"
    cfg["target_lang"] = "zh-CN"
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.start_voice(0) is True
        window.stop_voice()
        assert wait_until(qapp, lambda: len(paste_recorder) == 1)
        assert paste_recorder[0]["text"] == "你好世界"
        assert paste_recorder[0]["auto_enter"] is True
        assert window.isVisible() is False
        assert window.voice_state() == "idle"
        assert window._voice_auto_send is False
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_uses_configured_hotkey_in_status_and_hint(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    cfg["voice_hotkey"] = "F11"
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.start_voice(0) is True
        assert "再按 F11 或点麦克风结束" in window._status.text()
        assert "F11" in window._hint_label.text()
        assert window._voice_btn.toolTip() == "结束录音并识别（F11）"
        window.cancel_voice()
        assert window._voice_btn.isChecked() is False
        assert window._voice_btn.toolTip() == "语音输入（F11）"
        assert window._voice_countdown.isVisible() is False
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_not_configured_and_device_error(qapp, cfg, monkeypatch, paste_recorder):
    install_engine(monkeypatch)
    speech.reset_speech_engines()  # 默认 openai 未配置 api_key → 无可用引擎
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.start_voice(0) is False
        assert window.voice_state() == "idle"
        assert "未配置语音识别引擎" in window._status.text()

        # 有引擎但麦克风打不开
        speech.configure_speech(
            {"openai": {"base_url": "http://127.0.0.1:9999/v1", "model": "whisper-1"}}
        )
        rec = FakeRecorder()
        rec.error = speech.SpeechError("无法打开麦克风（错误码 5），请检查录音设备")
        monkeypatch.setattr(speech, "AudioRecorder", lambda *a, **kw: rec)
        assert window.start_voice(0) is False
        assert window.voice_state() == "idle"
        assert "错误码 5" in window._status.text()
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_empty_audio_and_recognition_failure(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    transcribe_calls = []

    def failing(wav, preferred="auto", language=""):
        transcribe_calls.append(wav)
        raise speech.SpeechError("语音识别请求失败: boom")

    monkeypatch.setattr(speech, "transcribe", failing)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        # 没录到声音：不调用识别，直接提示
        assert window.start_voice(0) is True
        voice_env.instances[-1].wav = b""
        window.stop_voice()
        assert window.voice_state() == "idle"
        assert "没有录到声音" in window._status.text()
        assert transcribe_calls == []

        # 识别失败：状态栏显示原因，状态复位
        assert window.start_voice(0) is True
        window.stop_voice()
        assert window.voice_state() == "recognizing"
        assert wait_until(qapp, lambda: window.voice_state() == "idle")
        assert "语音识别请求失败" in window._status.text()
        assert len(transcribe_calls) == 1
        assert paste_recorder == []
        assert window._input_edit.toPlainText() == ""
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_cancel_during_recording_and_recognizing(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    started = time.monotonic()

    def slow_transcribe(wav, preferred="auto", language=""):
        time.sleep(0.25)
        return speech.SpeechResult(text="迟到结果", engine_key="openai", engine_label="OpenAI 语音")

    monkeypatch.setattr(speech, "transcribe", slow_transcribe)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        # 录音中取消：丢弃录音
        assert window.start_voice(0) is True
        rec = voice_env.instances[-1]
        window.cancel_voice()
        assert rec.cancelled is True
        assert window.voice_state() == "idle"
        assert window._status.text() == "就绪"

        # 识别中取消：结果作废，不回填不上屏
        assert window.start_voice(0) is True
        window.stop_voice()
        assert window.voice_state() == "recognizing"
        window.cancel_voice()
        assert window.voice_state() == "idle"
        assert window._status.text() == "就绪"
        while time.monotonic() - started < 0.5:
            qapp.processEvents()
            time.sleep(0.01)
        assert paste_recorder == []
        assert window._input_edit.toPlainText() == ""

        # Esc（_on_cancel）在录音中同样取消语音
        assert window.start_voice(0) is True
        rec2 = voice_env.instances[-1]
        window._on_cancel()
        assert rec2.cancelled is True
        assert window.voice_state() == "idle"
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()
