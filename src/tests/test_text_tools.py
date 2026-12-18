"""v0.5.0 新界面功能离屏测试：钉住锁位、按钮不改输入文本、清空 / 恢复（最近 10 条）、
语音按钮与倒计时、历史记录单击填入。"""

from __future__ import annotations

import copy
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

import config
import engines
import i18n
import speech
import ui_float
import ui_history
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


def install_engine(monkeypatch):
    engine = StubEngine()
    monkeypatch.setitem(engines.ENGINES, engine.key, engine)
    return engine


class FakeRecorder:
    """录音器替身：不碰真实麦克风。"""

    instances = []

    def __init__(self, sample_rate=speech.SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.started_max = None
        self.stopped = False
        self.cancelled = False
        self.wav = b"RIFF" + b"\x00" * 100
        self._elapsed = 0.0
        FakeRecorder.instances.append(self)

    def start(self, max_seconds=60):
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


@pytest.fixture
def paste_recorder(monkeypatch):
    calls = []

    def _fake_paste(hwnd, text, auto_enter=True):
        calls.append({"hwnd": hwnd, "text": text, "auto_enter": auto_enter})
        return True

    monkeypatch.setattr(win_input, "paste_to_window", _fake_paste)
    return calls


# ---------------------------------------------------------------------------
# 1. 钉住 = 置顶 + 锁定位置；按钮不改输入文本
# ---------------------------------------------------------------------------
def test_pin_toggle_keeps_typed_text_and_locks_window(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("正在输入的内容，不能被钉住清空")
        assert wait_until(qapp, lambda: window._preview.toPlainText() != "")
        preview_before = window._preview.toPlainText()

        window._pin_btn.click()
        qapp.processEvents()
        assert window.is_pinned() is True
        assert window._input_edit.toPlainText() == "正在输入的内容，不能被钉住清空"
        assert window._preview.toPlainText() == preview_before
        assert window.isVisible() is True
        # 钉住后不能拖动、不能缩放
        assert window._edges_at(QPointF(1, 1).toPoint()) == 0
        assert window._edges_at(QPointF(window.width() - 1, window.height() - 1).toPoint()) == 0
        window._drag_offset = None
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(window.rect().center()),
            QPointF(window.pos().x() + 40, window.pos().y() + 10),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        window.mousePressEvent(press)
        assert window._drag_offset is None

        # 取消钉住同样不清空文本，并恢复可拖动 / 缩放
        window._pin_btn.click()
        qapp.processEvents()
        assert window.is_pinned() is False
        assert window._input_edit.toPlainText() == "正在输入的内容，不能被钉住清空"
        assert window._preview.toPlainText() == preview_before
        assert window._edges_at(QPointF(1, 1).toPoint()) != 0
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_collapse_expand_and_toolbar_buttons_keep_typed_text(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("折叠展开也要保留我")
        assert wait_until(qapp, lambda: window._preview.toPlainText() != "")
        preview_before = window._preview.toPlainText()

        window._collapse_btn.click()
        qapp.processEvents()
        assert window.is_collapsed() is True
        assert window._input_edit.toPlainText() == "折叠展开也要保留我"

        window._collapse_btn.click()
        qapp.processEvents()
        assert window.is_collapsed() is False
        assert window._input_edit.toPlainText() == "折叠展开也要保留我"
        assert window._preview.toPlainText() == preview_before

        # 打开 / 关闭 Emoji 面板不影响文本
        window._on_emoji_clicked()
        qapp.processEvents()
        window._on_emoji_clicked()
        qapp.processEvents()
        assert window._input_edit.toPlainText() == "折叠展开也要保留我"
        assert window._preview.toPlainText() == preview_before
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_manual_drag_still_works_when_not_pinned(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    qapp.processEvents()
    try:
        assert window.is_pinned() is False
        window._drag_offset = None
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(window.rect().center().x(), 20),
            QPointF(window.pos().x() + 100, window.pos().y() + 20),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        window.mousePressEvent(press)
        assert window._drag_offset is not None
        window._drag_offset = None
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


# ---------------------------------------------------------------------------
# 2. 清空 / 恢复（最近 10 条）
# ---------------------------------------------------------------------------
def test_clear_button_clears_input_and_remembers_text(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("一大段要清空的文本\n第二行")
        assert wait_until(qapp, lambda: window._preview.toPlainText() != "")
        assert window._clear_btn.click is not None
        window._clear_btn.click()
        qapp.processEvents()
        assert window._input_edit.toPlainText() == ""
        assert window._preview.toPlainText() == ""
        assert window.recent_texts() == ["一大段要清空的文本\n第二行"]
        assert window._status.text() == i18n.t("float.status.cleared")
        assert "1" in window._restore_btn.toolTip()
        # 空输入再点清空：不重复入栈、不报错
        assert window.clear_input() is False
        assert window.recent_texts() == ["一大段要清空的文本\n第二行"]
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_restore_cycles_through_recent_texts_in_input_order(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        for text in ("第一条", "第二条", "第三条"):
            window._input_edit.setPlainText(text)
            assert window.clear_input() is True
        assert window.recent_texts() == ["第一条", "第二条", "第三条"]
        assert window._input_edit.toPlainText() == ""

        # 连续点「恢复」：按输入顺序从最近一条往前恢复
        window._restore_btn.click()
        qapp.processEvents()
        assert window._input_edit.toPlainText() == "第三条"
        assert wait_until(qapp, lambda: window._preview.toPlainText() == "第三条")

        window._restore_btn.click()
        qapp.processEvents()
        assert window._input_edit.toPlainText() == "第二条"

        window._restore_btn.click()
        qapp.processEvents()
        assert window._input_edit.toPlainText() == "第一条"

        # 再点一次绕回最近一条，形成循环
        window._restore_btn.click()
        qapp.processEvents()
        assert window._input_edit.toPlainText() == "第三条"
        assert window.recent_texts() == ["第一条", "第二条", "第三条"]
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_restore_preserves_unseen_current_text(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("旧文本")
        window.clear_input()
        # 清空后用户又手打了新内容（未入栈）：恢复前先把它存档，不会丢
        window._input_edit.setPlainText("刚打的新内容")
        assert window.restore_recent() is True
        assert window._input_edit.toPlainText() == "旧文本"
        assert "刚打的新内容" in window.recent_texts()
        # 再点恢复能回到刚才的新内容
        assert window.restore_recent() is True
        assert window._input_edit.toPlainText() == "刚打的新内容"
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_restore_keeps_only_last_ten_texts(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        for i in range(1, 13):
            window._input_edit.setPlainText("文本%02d" % i)
            assert window.clear_input() is True
        texts = window.recent_texts()
        assert len(texts) == ui_float._RESTORE_LIMIT == 10
        assert texts == ["文本%02d" % i for i in range(3, 13)]
        # 最早的 01、02 已被挤出恢复栈（提示去历史记录）
        assert "文本01" not in texts and "文本02" not in texts
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_restore_empty_stack_points_to_history(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        assert window.restore_recent() is False
        assert window._status.text() == i18n.t("float.status.restore_empty")
        assert "历史记录" in window._status.text()
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_hide_remembers_text_so_restore_recovers_after_reopen(qapp, cfg, monkeypatch):
    install_engine(monkeypatch)
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("不小心关掉的内容")
        window._on_cancel()
        qapp.processEvents()
        assert window.isVisible() is False
        assert window._input_edit.toPlainText() == ""
        # 重新打开浮窗：输入框是空的，但「恢复」能找回刚才的内容
        window.activate(0)
        qapp.processEvents()
        assert window._input_edit.toPlainText() == ""
        assert window.restore_recent() is True
        assert window._input_edit.toPlainText() == "不小心关掉的内容"
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_restore_does_not_duplicate_identical_texts(qapp, cfg):
    window = ui_float.FloatWindow(cfg)
    try:
        window._remember_text("重复")
        window._remember_text("其他")
        window._remember_text("重复")
        assert window.recent_texts() == ["其他", "重复"]
    finally:
        window.deleteLater()
        qapp.processEvents()


# ---------------------------------------------------------------------------
# 3. 语音按钮与倒计时
# ---------------------------------------------------------------------------
def test_voice_button_starts_and_stops_recording_with_countdown(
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
        assert window._voice_btn.toolTip() == "语音输入（F10）"
        assert window._voice_countdown.isVisible() is False

        # 点麦克风开始录音：按钮高亮 + 倒计时徽标出现
        window._voice_btn.click()
        qapp.processEvents()
        assert window.voice_state() == "recording"
        assert window._voice_btn.isChecked() is True
        assert window._voice_btn.toolTip() == "结束录音并识别（F10）"
        assert window._voice_countdown.isVisible() is True
        assert window._voice_countdown.text() == "0:20"
        assert "剩余 0:20" in window._status.text()

        rec = voice_env.instances[-1]
        rec._elapsed = 5.0
        window._tick_voice()
        assert window._voice_countdown.text() == "0:15"
        assert "剩余 0:15" in window._status.text()

        # 再点一次结束并识别
        window._voice_btn.click()
        qapp.processEvents()
        assert rec.stopped is True
        assert window._voice_btn.isChecked() is False
        assert window._voice_countdown.isVisible() is False
        assert wait_until(qapp, lambda: window._input_edit.toPlainText() == "你好世界")
        assert wait_until(qapp, lambda: window._preview.toPlainText() == "你好世界")
        assert window.voice_state() == "idle"
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_voice_button_appends_to_existing_input_instead_of_overwriting(
    qapp, cfg, monkeypatch, voice_env, paste_recorder
):
    install_engine(monkeypatch)
    monkeypatch.setattr(
        speech,
        "transcribe",
        lambda wav, preferred="auto", language="": speech.SpeechResult(
            text="世界", engine_key="openai", engine_label="OpenAI 语音"
        ),
    )
    cfg["auto_send"] = False
    window = ui_float.FloatWindow(cfg)
    window.activate(0)
    try:
        window._input_edit.setPlainText("你好")
        window._voice_btn.click()
        qapp.processEvents()
        # 点麦克风开始录音不会清空已输入文本
        assert window._input_edit.toPlainText() == "你好"
        window._voice_btn.click()
        assert wait_until(qapp, lambda: window._input_edit.toPlainText() == "你好世界")
        # 原有文本进入恢复栈，可随时找回
        assert "你好" in window.recent_texts()
    finally:
        window.hide()
        window.deleteLater()
        qapp.processEvents()


def test_merge_dictation_spacing_rules():
    merge = ui_float.FloatWindow._merge_dictation
    assert merge("", "hello") == "hello"
    assert merge("   ", "hello") == "hello"
    assert merge("hello", "world") == "hello world"
    assert merge("hello ", "world") == "hello world"
    assert merge("你好", "世界") == "你好世界"
    assert merge("你好", "world") == "你好 world"
    assert merge("hello", "世界") == "hello 世界"
    assert merge("你好", "") == "你好"


# ---------------------------------------------------------------------------
# 4. 历史记录单击直接填入输入窗口
# ---------------------------------------------------------------------------
def test_history_single_click_emits_entry_activated(qapp, tmp_path, monkeypatch):
    import history

    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    history.record("第一句", "First sentence", "zh-CN", "en", "caiyun")
    history.record("第二句", "Second sentence", "zh-CN", "en", "mymemory")
    dialog = ui_history.HistoryDialog(None, "apple")
    try:
        got = []
        dialog.entry_activated.connect(got.append)
        # 模拟真实点击列表项：itemClicked 信号触发 entry_activated
        item = dialog._list.item(1)
        dialog._list.itemClicked.emit(item)
        assert len(got) == 1 and got[0]["text"] == "第一句"
        # 单击不关闭对话框，用户还能继续复制 / 删除
        assert dialog.result() == 0
        # activate_row 等价路径
        assert dialog.activate_row(0) is True
        assert got[-1]["text"] == "第二句"
    finally:
        dialog.deleteLater()
        qapp.processEvents()


def test_main_history_dialog_click_fills_float_window(qapp, cfg, tmp_path, monkeypatch):
    import history
    import main as main_module

    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    history.record("历史里的原句", "Original sentence in history", "zh-CN", "en", "caiyun")
    stub = StubEngine()
    monkeypatch.setitem(engines.ENGINES, "caiyun", stub)
    controller = main_module.AppController(qapp, cfg)
    try:
        activated = []

        class FakeDialog:
            def __init__(self, parent=None, theme="apple", entries=None, path=None):
                self.entry_activated = type(
                    "Sig", (), {"connect": lambda self, fn: activated.append(fn)}
                )()
                self._chosen = None

            def exec(self):
                # 模拟用户单击第一条记录后关闭对话框
                activated[0](history.load()[0])
                return 0

            def chosen_entry(self):
                return self._chosen

            def deleteLater(self):
                pass

        monkeypatch.setattr(main_module, "HistoryDialog", FakeDialog)
        controller._on_menu_history()
        qapp.processEvents()
        assert controller.float_window._input_edit.toPlainText() == "历史里的原句"
        assert controller.float_window.isVisible() is True
        assert wait_until(qapp, lambda: controller.float_window._preview.toPlainText() == "历史里的原句")
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()
