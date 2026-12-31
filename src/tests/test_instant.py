"""即时翻译相关测试（离线）。

覆盖：有道词典解析与缓存、UIA 取词与 Win32 Edit 回退、鼠标监听状态机、
屏幕中央 Toast、弹窗音标 / 喇叭 / 女声男声、主控制器开关与朗读流程。
"""

from __future__ import annotations

import copy
import ctypes
import json
import os
import sys
import time
import types

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

import config
import dictionary
import engines
import i18n
import speech
import themes
import ui_popup
import ui_toast
import win_mouse
import win_uia


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    yield app


@pytest.fixture
def cfg():
    data = copy.deepcopy(config.DEFAULT_CONFIG)
    data["ui"] = {"lang": "zh", "theme": "apple"}
    return data


def wait_until(predicate, timeout=4.0):
    """轮询等待条件成立（处理 Qt 事件）。"""
    app = QApplication.instance()
    deadline = time.time() + timeout
    while time.time() < deadline:
        if app is not None:
            app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    if app is not None:
        app.processEvents()
    return bool(predicate())


def wait_until_bg(predicate, timeout=3.0):
    """轮询等待后台线程条件成立（不处理 Qt 事件）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return bool(predicate())


# ---------------------------------------------------------------------------
# dictionary：有道解析 / 查询 / 缓存 / 回退
# ---------------------------------------------------------------------------
EN_DATA = {
    "ec": {
        "word": [
            {
                "usphone": "həˈloʊ",
                "ukphone": "həˈləʊ",
                "trs": [
                    {"tr": [{"l": {"i": ["int. 你好；喂"]}}]},
                    {"tr": [{"l": {"i": {"#text": "n. 招呼"}}}]},
                    {"tr": [{"l": {"#tran": "喂"}}]},
                ],
            }
        ]
    }
}

ZH_DATA = {
    "ce": {
        "word": [
            {
                "phone": "nǐ hǎo",
                "trs": [
                    {"tr": [{"l": {"pos": "int.", "i": {"#text": "hello; hi"}}}]},
                    {"tr": [{"l": {"#tran": "你好；喂；哈罗"}}]},
                ],
            }
        ]
    }
}


def test_text_of_handles_nested_nodes():
    assert dictionary._text_of("abc") == "abc"
    assert dictionary._text_of({"#text": "hi"}) == "hi"
    assert dictionary._text_of({"#tran": "译"}) == "译"
    assert dictionary._text_of([{"#text": "a"}, "b", {"#tran": "c"}]) == "abc"
    assert dictionary._text_of(None) == ""
    assert dictionary._text_of(123) == ""


def test_clean_line_collapses_and_truncates():
    assert dictionary._clean_line("  a   b\n c ") == "a b c"
    long_line = "x" * (dictionary.MAX_LINE_CHARS + 10)
    cleaned = dictionary._clean_line(long_line)
    assert len(cleaned) == dictionary.MAX_LINE_CHARS
    assert cleaned.endswith("…")


def test_phonetic_from_us_uk_and_duplicate():
    assert dictionary._phonetic_from({"usphone": "a", "ukphone": "b"}) == "美 /a/  英 /b/"
    assert dictionary._phonetic_from({"usphone": "a", "ukphone": "a"}) == "美 /a/"
    assert dictionary._phonetic_from({"ukphone": "b"}) == "英 /b/"
    assert dictionary._phonetic_from({}) == ""


def test_parse_english_word():
    phonetic, lines = dictionary._parse_english_word(EN_DATA)
    assert phonetic == "美 /həˈloʊ/  英 /həˈləʊ/"
    assert lines == ["int. 你好；喂", "n. 招呼", "喂"]


def test_parse_chinese_word():
    phonetic, lines = dictionary._parse_chinese_word(ZH_DATA)
    assert phonetic == "nǐ hǎo"
    assert lines == ["int. hello; hi", "你好；喂；哈罗"]


def test_parse_ignores_malformed_payloads():
    assert dictionary._parse_english_word({}) == ("", [])
    assert dictionary._parse_english_word({"ec": {"word": []}}) == ("", [])
    assert dictionary._parse_english_word({"ec": {"word": ["bad", {"trs": [None, {"tr": [{"l": None}]}]}]}}) == ("", [])
    assert dictionary._parse_chinese_word({"ce": "bad"}) == ("", [])


def test_lookup_english_uses_youdao_and_caches(monkeypatch):
    dictionary.clear_cache()
    fetched = []

    def fake_fetch(word):
        fetched.append(word)
        return EN_DATA

    monkeypatch.setattr(dictionary, "_fetch_youdao", fake_fetch)
    monkeypatch.setattr(
        engines,
        "translate_with_fallback",
        lambda *_a, **_k: pytest.fail("有道命中时不应回退翻译引擎"),
    )
    info = dictionary.lookup("Hello", "en", "zh-CN")
    assert info.word == "Hello"
    assert info.phonetic == "美 /həˈloʊ/  英 /həˈləʊ/"
    assert "int. 你好；喂" in info.translation
    assert info.source == "youdao"
    assert info.engine_label == i18n.t("dict.source")
    assert info.elapsed_ms >= 0

    again = dictionary.lookup("hello", "en", "zh-CN")
    assert again is info
    assert fetched == ["Hello"]  # 大小写归一化后命中缓存

    dictionary.clear_cache()
    dictionary.lookup("hello", "en", "zh-CN")
    assert fetched == ["Hello", "hello"]
    dictionary.clear_cache()


def test_lookup_chinese_to_english(monkeypatch):
    dictionary.clear_cache()
    monkeypatch.setattr(dictionary, "_fetch_youdao", lambda word: ZH_DATA)
    info = dictionary.lookup("你好", "zh-CN", "en")
    assert info.phonetic == "nǐ hǎo"
    assert info.translation.splitlines() == ["int. hello; hi", "你好；喂；哈罗"]
    assert info.source == "youdao"
    dictionary.clear_cache()


def test_lookup_falls_back_to_engine(monkeypatch):
    dictionary.clear_cache()
    monkeypatch.setattr(dictionary, "_fetch_youdao", lambda word: None)
    calls = []

    def fake_translate(text, src, tgt, preferred):
        calls.append((text, src, tgt, preferred))
        return types.SimpleNamespace(
            text="你好", engine_key="caiyun", engine_label="彩云小译", elapsed_ms=12.0
        )

    monkeypatch.setattr(engines, "translate_with_fallback", fake_translate)
    info = dictionary.lookup("hello", "", "", "caiyun")
    assert calls == [("hello", "en", "zh-CN", "caiyun")]
    assert info.translation == "你好"
    assert info.phonetic == ""
    assert info.source == "caiyun"
    assert info.engine_label == "彩云小译"
    dictionary.clear_cache()


def test_lookup_youdao_without_lines_falls_back(monkeypatch):
    dictionary.clear_cache()
    monkeypatch.setattr(dictionary, "_fetch_youdao", lambda word: {"ec": {"word": []}})
    monkeypatch.setattr(
        engines,
        "translate_with_fallback",
        lambda *_a, **_k: types.SimpleNamespace(
            text="译文", engine_key="hunyuan", engine_label="腾讯混元", elapsed_ms=1.0
        ),
    )
    info = dictionary.lookup("xyz", "en", "zh-CN")
    assert info.translation == "译文"
    assert info.source == "hunyuan"
    dictionary.clear_cache()


def test_lookup_empty_word_returns_empty():
    assert dictionary.lookup("   ") == dictionary.WordInfo()


def test_lookup_propagates_unexpected_fetch_error(monkeypatch):
    dictionary.clear_cache()
    monkeypatch.setattr(dictionary, "_fetch_youdao", lambda word: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(
        engines,
        "translate_with_fallback",
        lambda *_a, **_k: types.SimpleNamespace(
            text="ok", engine_key="mymemory", engine_label="MyMemory", elapsed_ms=1.0
        ),
    )
    with pytest.raises(RuntimeError):
        dictionary.lookup("hello", "en", "zh-CN")
    dictionary.clear_cache()


# ---------------------------------------------------------------------------
# win_uia：清洗 / 回退 / Edit 控件
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "raw, expected",
    [
        ("hello", "hello"),
        ("  (hello),  ", "hello"),
        ("你好", "你好"),
        ("don't", "don't"),
        ("well-known", "well-known"),
        ("", ""),
        ("hello world", ""),
        ("12345", ""),
        ("a" * (win_uia.MAX_WORD_CHARS + 1), ""),
        ("...", ""),
        ("café", "café"),
    ],
)
def test_normalize_word(raw, expected):
    assert win_uia._normalize_word(raw) == expected


def test_word_around_extracts_boundaries():
    text = "hello world 你好世界"
    assert win_uia._word_around(text, 0) == "hello"
    assert win_uia._word_around(text, 4) == "hello"
    assert win_uia._word_around(text, 5) == "hello"  # 空格处回退到前一个词
    assert win_uia._word_around(text, 7) == "world"
    assert win_uia._word_around(text, 12) == "你好世界"
    assert win_uia._word_around(text, len(text) + 5) == "你好世界"
    assert win_uia._word_around("", 0) == ""
    assert win_uia._word_around("   ", 1) == ""
    assert win_uia._word_around("a - b", 2) == ""


class _FakeUser32:
    """伪造 user32：模拟一个普通 Edit 控件。"""

    def __init__(self, text="hello world 你好", style=0, class_name="Edit", index=1, char_pos=(0, 0)):
        self.text = text
        self.style = style
        self.class_name = class_name
        self.index = index
        self.char_pos = char_pos
        self.sent = []

    def WindowFromPoint(self, _point):
        return 12345

    def GetClassNameW(self, _hwnd, buf, _size):
        buf.value = self.class_name
        return len(self.class_name)

    def _deltos_get_long(self, _hwnd, _index):
        return self.style

    def SendMessageW(self, _hwnd, msg, _wp, lp):
        self.sent.append(msg)
        if msg == win_uia._WM_GETTEXTLENGTH:
            return len(self.text)
        if msg == win_uia._WM_GETTEXT:
            raw = self.text.encode("utf-16-le") + b"\x00\x00"
            ctypes.memmove(lp, raw, len(raw))
            return len(self.text)
        if msg == win_uia._EM_CHARFROMPOS:
            return self.index
        if msg == win_uia._EM_POSFROMCHAR:
            cx, cy = self.char_pos
            return ((cy & 0xFFFF) << 16) | (cx & 0xFFFF)
        if msg == win_uia._WM_GETFONT:
            return 0
        return 0

    def ScreenToClient(self, _hwnd, point_ref):
        point = point_ref._obj
        point.x = 6
        point.y = 4
        return 1

    def GetDC(self, _hwnd):
        return 1

    def ReleaseDC(self, _hwnd, _hdc):
        return 1


class _FakeGdi32:
    """伪造 gdi32：返回固定的 10x16 字符尺寸。"""

    def SelectObject(self, _hdc, obj):
        return obj

    def GetTextExtentPoint32W(self, _hdc, _ch, _n, size_ref):
        size_ref._obj.cx = 10
        size_ref._obj.cy = 16
        return 1


def test_edit_word_at_fallback(monkeypatch):
    fake = _FakeUser32(text="hello world 你好", index=7)
    monkeypatch.setattr(win_uia, "_USER32", fake)
    monkeypatch.setattr(win_uia, "_GDI32", _FakeGdi32())
    assert win_uia._edit_word_at(200, 200) == "world"

    fake.index = 13
    assert win_uia._edit_word_at(200, 200) == "你好"

    fake.index = 5  # 空格处
    assert win_uia._edit_word_at(200, 200) == "hello"


def test_edit_word_at_rejects_point_outside_char_cell(monkeypatch):
    # 鼠标点 (6,4) 远离字符矩形 (50,50,10,16)：EM_CHARFROMPOS 仍返回最近字符，但应被过滤
    fake = _FakeUser32(text="hello world", index=7, char_pos=(50, 50))
    monkeypatch.setattr(win_uia, "_USER32", fake)
    monkeypatch.setattr(win_uia, "_GDI32", _FakeGdi32())
    assert win_uia._edit_word_at(200, 200) == ""

    # 点在字符矩形内（容差内）则正常取词
    fake.char_pos = (0, 0)
    assert win_uia._edit_word_at(200, 200) == "world"

    # 点击在文本末尾之后（索引越界）不取词
    fake.index = len(fake.text)
    assert win_uia._edit_word_at(200, 200) == ""


def test_edit_word_at_skips_password_and_non_edit(monkeypatch):
    monkeypatch.setattr(win_uia, "_USER32", _FakeUser32(style=win_uia._ES_PASSWORD))
    assert win_uia._edit_word_at(200, 200) == ""

    monkeypatch.setattr(win_uia, "_USER32", _FakeUser32(class_name="Static"))
    assert win_uia._edit_word_at(200, 200) == ""


def test_edit_word_at_handles_bad_index_and_negative_point(monkeypatch):
    fake = _FakeUser32(index=-1)
    monkeypatch.setattr(win_uia, "_USER32", fake)
    assert win_uia._edit_word_at(200, 200) == ""

    fake.index = 0
    fake.ScreenToClient = lambda _h, ref: (setattr(ref._obj, "x", -5), setattr(ref._obj, "y", 0), 1)[-1]
    assert win_uia._edit_word_at(200, 200) == ""


def test_edit_word_at_non_windows(monkeypatch):
    monkeypatch.setattr(win_uia.sys, "platform", "linux")
    assert win_uia._edit_word_at(10, 10) == ""


def test_word_at_point_prefers_uia_then_edit_fallback(monkeypatch):
    class _Session:
        def __init__(self, result="", exc=None):
            self.result = result
            self.exc = exc

        def word_at(self, _x, _y):
            if self.exc is not None:
                raise self.exc
            return self.result

    monkeypatch.setattr(win_uia, "_edit_word_at", lambda x, y: "from-edit")

    monkeypatch.setattr(win_uia, "_session", lambda: _Session("from-uia"))
    assert win_uia.word_at_point(1, 2) == "from-uia"

    monkeypatch.setattr(win_uia, "_session", lambda: _Session(""))
    assert win_uia.word_at_point(1, 2) == "from-edit"

    monkeypatch.setattr(win_uia, "_session", lambda: _Session(exc=RuntimeError("uia")))
    assert win_uia.word_at_point(1, 2) == "from-edit"

    monkeypatch.setattr(win_uia, "_session", lambda: None)
    assert win_uia.word_at_point(1, 2) == "from-edit"

    def _boom(_x, _y):
        raise OSError("edit")

    monkeypatch.setattr(win_uia, "_edit_word_at", _boom)
    assert win_uia.word_at_point(1, 2) == ""


def test_uia_session_failure_is_cached(monkeypatch):
    calls = []

    def _fail():
        calls.append(1)
        raise OSError("no com")

    win_uia.reset()
    monkeypatch.setattr(win_uia, "_UiaSession", _fail)
    assert win_uia._session() is None
    assert win_uia._session() is None
    assert len(calls) == 1
    win_uia.reset()


# ---------------------------------------------------------------------------
# win_mouse：MouseWatcher 状态机（注入时钟/光标/按键/取词替身）
# ---------------------------------------------------------------------------
class _MouseRig:
    def __init__(self):
        self.x = 100
        self.y = 100
        self.down = False
        self.word_value = ""
        self.own_value = False
        self.word_error = None

    def cursor(self):
        return (self.x, self.y)

    def button(self):
        return self.down

    def word_at(self, _x, _y):
        if self.word_error is not None:
            raise self.word_error
        return self.word_value

    def own_at(self, _x, _y):
        return self.own_value


def _start_watcher(rig, hover_ms=40, poll_ms=5):
    hovers = []
    selects = []
    watcher = win_mouse.MouseWatcher(
        on_hover=lambda word, x, y: hovers.append((word, x, y)),
        on_select=lambda x, y: selects.append((x, y)),
        hover_ms=hover_ms,
        poll_ms=poll_ms,
        word_provider=rig.word_at,
        cursor_provider=rig.cursor,
        button_provider=rig.button,
        own_window_provider=rig.own_at,
    )
    watcher.start()
    return watcher, hovers, selects


def test_mouse_watcher_hover_triggers_once_per_position():
    rig = _MouseRig()
    rig.word_value = "hello"
    watcher, hovers, selects = _start_watcher(rig)
    try:
        assert wait_until_bg(lambda: len(hovers) == 1)
        assert hovers[0] == ("hello", 100, 100)
        time.sleep(0.12)
        assert len(hovers) == 1  # 同一位置只触发一次

        rig.x, rig.y = 300, 200
        assert wait_until_bg(lambda: len(hovers) == 2)
        assert hovers[1] == ("hello", 300, 200)
        assert selects == []
    finally:
        watcher.stop()
        watcher.join(1.0)
    assert not watcher.is_alive()


def test_mouse_watcher_drag_release_triggers_select():
    rig = _MouseRig()
    rig.word_value = "hello"
    watcher, hovers, selects = _start_watcher(rig, hover_ms=500)
    try:
        rig.down = True
        time.sleep(0.03)
        rig.x, rig.y = 140, 140
        time.sleep(0.03)
        rig.down = False
        assert wait_until_bg(lambda: len(selects) == 1)
        assert selects == [(140, 140)]
        assert hovers == []
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_watcher_single_click_does_not_select():
    rig = _MouseRig()
    watcher, hovers, selects = _start_watcher(rig, hover_ms=500)
    try:
        rig.down = True
        time.sleep(0.04)
        rig.down = False
        time.sleep(0.15)
        assert selects == []
        assert hovers == []
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_watcher_skips_own_window_and_empty_word():
    rig = _MouseRig()
    rig.word_value = "hello"
    rig.own_value = True
    watcher, hovers, selects = _start_watcher(rig)
    try:
        time.sleep(0.15)
        assert hovers == []
        rig.own_value = False
        rig.word_value = ""
        time.sleep(0.15)
        assert hovers == []
        rig.word_value = "world"
        rig.x = 50
        assert wait_until_bg(lambda: len(hovers) == 1)
        assert hovers[0][0] == "world"
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_watcher_pause_and_resume():
    rig = _MouseRig()
    rig.word_value = "hello"
    watcher, hovers, selects = _start_watcher(rig)
    try:
        watcher.pause(True)
        time.sleep(0.15)
        assert hovers == []
        watcher.pause(False)
        assert wait_until_bg(lambda: len(hovers) == 1)
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_watcher_survives_word_provider_error():
    rig = _MouseRig()
    rig.word_error = RuntimeError("uia failed")
    watcher, hovers, selects = _start_watcher(rig)
    try:
        time.sleep(0.15)
        assert watcher.is_alive()
        assert hovers == []
        rig.word_error = None
        rig.word_value = "ok"
        rig.x = 250
        assert wait_until_bg(lambda: len(hovers) == 1)
        assert hovers[0][0] == "ok"
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_helpers_return_sane_values():
    assert isinstance(win_mouse.is_left_button_down(), bool)
    assert isinstance(win_mouse.is_own_window_at(0, 0), bool)
    assert isinstance(win_mouse.window_pid_at(-10000, -10000), int)


# ---------------------------------------------------------------------------
# ui_toast：屏幕中央提示与淡入淡出
# ---------------------------------------------------------------------------
def test_toast_window_flags_and_theme(qapp, cfg):
    toast = ui_toast.ToastWindow(cfg)
    flags = toast.windowFlags()
    assert bool(flags & Qt.WindowType.Tool)
    assert bool(flags & Qt.WindowType.FramelessWindowHint)
    assert bool(flags & Qt.WindowType.WindowStaysOnTopHint)
    assert bool(flags & Qt.WindowType.WindowDoesNotAcceptFocus)
    assert bool(flags & Qt.WindowType.WindowTransparentForInput)
    assert toast.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert toast.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    toast.apply_theme("dark")
    assert toast._theme == themes.normalize("dark")
    assert themes.palette(toast._theme)["menu_bg"] in toast.styleSheet()
    assert ui_toast.SHADOW_MARGIN > 0
    toast.deleteLater()
    qapp.processEvents()


def test_toast_show_message_fades_out_automatically(qapp, cfg):
    toast = ui_toast.ToastWindow(cfg)
    toast.show_message("即时翻译已打开")
    assert toast.message() == "即时翻译已打开"
    assert toast._label.text() == "即时翻译已打开"
    assert toast.isVisible()
    assert toast._hold_timer.isActive()
    assert toast._fade.state() != toast._fade.State.Stopped
    assert wait_until(lambda: not toast.isVisible(), 4.0), "提示未在 1 秒后自动淡出"
    assert toast.is_hiding() is False
    toast.deleteLater()
    qapp.processEvents()


def test_toast_empty_message_ignored_and_repeat_resets(qapp, cfg):
    toast = ui_toast.ToastWindow(cfg)
    toast.show_message("")
    assert toast.message() == ""
    assert not toast.isVisible()

    toast.show_message("第一条", 1500)
    assert toast.message() == "第一条"
    toast.show_message("第二条", 1500)
    assert toast.message() == "第二条"
    assert toast._label.text() == "第二条"
    assert toast.isVisible()

    toast.hide_now()
    assert not toast.isVisible()
    assert toast.is_hiding() is False
    toast.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# ui_popup：即时翻译弹窗（音标 / 喇叭 / 女声男声）
# ---------------------------------------------------------------------------
def test_popup_show_instant_with_phonetic_and_speak(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.show_instant(
        "hello",
        "int. 你好；喂\nn. 招呼",
        "有道词典 · 0.1s · 6 秒后自动关闭",
        8000,
        False,
        phonetic="美 /həˈloʊ/  英 /həˈləʊ/",
        speak_text="hello",
        speak_lang="en",
    )
    assert popup.isVisible()
    assert popup._phonetic_label.isVisible()
    assert popup._phonetic_label.text() == "美 /həˈloʊ/ 英 /həˈləʊ/"  # 空白折叠
    assert popup._action_row.isVisible()
    assert not popup._speak_btn.icon().isNull()
    assert popup._speak_btn.text() == i18n.t("popup.speak")
    assert popup.speak_text() == "hello"
    assert popup._voice_btn.text() == i18n.t("popup.voice_female")
    assert popup.voice() == "female"

    spoken = []
    popup.speak_requested.connect(lambda text, lang: spoken.append((text, lang)))
    popup._speak_btn.click()
    assert spoken == [("hello", "en")]

    toggles = []
    popup.voice_toggle_requested.connect(lambda: toggles.append(1))
    popup._voice_btn.click()
    assert toggles == [1]

    popup.set_voice("male")
    assert popup.voice() == "male"
    assert popup._voice_btn.text() == i18n.t("popup.voice_male")
    assert "男声" in popup._speak_btn.toolTip()
    popup.set_voice("unknown")
    assert popup.voice() == "female"

    popup.hide()
    qapp.processEvents()
    assert popup.speak_text() == ""
    assert popup._phonetic_label.text() == ""
    popup.deleteLater()
    qapp.processEvents()


def test_popup_show_instant_without_phonetic_or_speak(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.show_instant("你好世界", "Hello, world", "腾讯混元 · 0.8s", 8000)
    assert popup.isVisible()
    assert not popup._phonetic_label.isVisible()
    assert not popup._action_row.isVisible()
    assert popup.speak_text() == ""
    popup.hide()
    popup.deleteLater()
    qapp.processEvents()


def test_popup_reads_voice_pref_from_config(qapp, cfg):
    cfg["speech"]["tts"] = {"enabled": True, "voice": "male"}
    popup = ui_popup.PopupWindow(cfg)
    assert popup.voice() == "male"
    assert popup._voice_btn.text() == i18n.t("popup.voice_male")
    popup.deleteLater()
    qapp.processEvents()


def test_popup_retranslate_ui_updates_buttons(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.set_voice("male")
    i18n.set_language("en")
    try:
        popup.retranslate_ui()
        assert popup.windowTitle() == i18n.t("popup.title")
        assert popup._speak_btn.text() == i18n.t("popup.speak")
        assert popup._voice_btn.text() == i18n.t("popup.voice_male")
    finally:
        i18n.set_language("zh")
    popup.deleteLater()
    qapp.processEvents()


def test_popup_speak_click_without_text_emits_nothing(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    spoken = []
    popup.speak_requested.connect(lambda *a: spoken.append(a))
    popup._on_speak_clicked()
    assert spoken == []
    popup.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 弹窗外观：动态尺寸 / 固定按钮 / 拖动 / 额外弹窗
# ---------------------------------------------------------------------------
def test_popup_dynamic_size_compact_for_word_and_wider_for_long_text(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    margin2 = ui_popup._SHADOW_MARGIN * 2

    popup.show_instant("github", "GitHub", "腾讯混元 · 0.9s", 6000, False, "美 /ˈɡɪthʌb/", "github", "en")
    qapp.processEvents()
    short_w, short_h = popup.width(), popup.height()
    assert short_w >= ui_popup._POPUP_MIN_WIDTH + margin2
    assert short_w <= ui_popup._POPUP_MAX_WIDTH + margin2
    assert popup._body.height() < 80, "单词弹窗正文不应占很大高度"
    popup.hide()

    long_text = "GitHub 是一个面向开源及私有软件项目的托管平台，因为只支持 Git 作为唯一的版本库格式进行托管，故名 GitHub。" * 4
    popup.show_instant("github", long_text, "腾讯混元 · 1.2s", 6000, False, "", "github", "en")
    qapp.processEvents()
    long_w, long_h = popup.width(), popup.height()
    assert short_w < long_w, "长文本应比单词更宽"
    assert long_w <= ui_popup._POPUP_MAX_WIDTH + margin2
    assert long_h > short_h, "长文本应更高"
    assert popup._body.height() <= ui_popup._BODY_MAX_HEIGHT
    popup.hide()
    popup.deleteLater()
    qapp.processEvents()


def test_popup_pin_stops_timer_and_unpin_restarts(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.show_instant("hello", "你好", "腾讯混元 · 0.5s · 6 秒后自动关闭", 6000, False, "", "hello", "en")
    assert popup._timer.isActive()
    assert popup.is_pinned() is False
    assert popup._pin_btn.toolTip() == i18n.t("popup.pin_tip")

    popup._pin_btn.click()
    assert popup.is_pinned() is True
    assert not popup._timer.isActive(), "固定后不应自动关闭"
    assert popup._footer.text() == i18n.t("popup.pinned_footer")
    assert popup._pin_btn.toolTip() == i18n.t("popup.unpin_tip")
    assert popup._close_btn.toolTip() == i18n.t("popup.close_tip")
    assert popup._close_btn.icon().isNull() is False
    assert popup._pin_btn.icon().isNull() is False

    popup._pin_btn.click()
    assert popup.is_pinned() is False
    assert popup._timer.isActive()
    assert popup._footer.text() == "腾讯混元 · 0.5s · 6 秒后自动关闭"

    popup._close_btn.click()
    assert not popup.isVisible()
    popup.deleteLater()
    qapp.processEvents()


class _FakeMouse:
    """用真实 QMouseEvent 构造鼠标事件（带全局坐标），便于直接调用事件处理器。"""

    def __init__(self, gx, gy, button=Qt.MouseButton.LeftButton, buttons=Qt.MouseButton.LeftButton):
        self._gx = gx
        self._gy = gy
        self._button = button
        self._buttons = buttons

    def _event(self, kind):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QMouseEvent

        return QMouseEvent(
            kind,
            QPointF(0, 0),
            QPointF(self._gx, self._gy),
            self._button,
            self._buttons,
            Qt.KeyboardModifier.NoModifier,
        )

    def press(self):
        from PySide6.QtCore import QEvent

        return self._event(QEvent.Type.MouseButtonPress)

    def move(self):
        from PySide6.QtCore import QEvent

        return self._event(QEvent.Type.MouseMove)

    def release(self):
        from PySide6.QtCore import QEvent

        return self._event(QEvent.Type.MouseButtonRelease)


def test_popup_pinned_drag_moves_window_and_unpinned_does_not(qapp, cfg):
    from PySide6.QtCore import QPoint

    popup = ui_popup.PopupWindow(cfg)
    popup.show_instant("hello", "你好", "", 6000, False, "", "hello", "en")
    qapp.processEvents()
    start = popup.pos()

    # 未固定时拖动不移动窗口
    popup.mousePressEvent(_FakeMouse(start.x() + 20, start.y() + 20).press())
    popup.mouseMoveEvent(_FakeMouse(start.x() + 80, start.y() + 60).move())
    popup.mouseReleaseEvent(_FakeMouse(start.x() + 80, start.y() + 60).release())
    assert popup.pos() == start

    popup.set_pinned(True)
    assert popup.is_pinned() is True
    top_left = popup.frameGeometry().topLeft()
    popup.mousePressEvent(_FakeMouse(top_left.x() + 10, top_left.y() + 10).press())
    popup.mouseMoveEvent(_FakeMouse(top_left.x() + 60, top_left.y() + 50).move())
    popup.mouseReleaseEvent(_FakeMouse(top_left.x() + 60, top_left.y() + 50).release())
    assert popup.pos() == QPoint(start.x() + 50, start.y() + 40)
    popup.hide()
    assert popup.is_pinned() is False, "隐藏后应复位固定状态"
    assert popup._pin_btn.isChecked() is False
    popup.deleteLater()
    qapp.processEvents()


def test_popup_retranslate_refreshes_pin_tooltips(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.set_pinned(True)
    i18n.set_language("en")
    try:
        popup.retranslate_ui()
        assert popup._pin_btn.toolTip() == i18n.t("popup.unpin_tip")
        assert popup._close_btn.toolTip() == i18n.t("popup.close_tip")
        assert popup._footer.text() == i18n.t("popup.pinned_footer")
    finally:
        i18n.set_language("zh")
    popup.deleteLater()
    qapp.processEvents()


def test_controller_pinned_popup_uses_extra_popup_for_new_results(controller, monkeypatch):
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._on_popup_ready("one", "One", "f1", 6000, False, "", "one", "en")
    assert controller.popup.isVisible()
    controller.popup.set_pinned(True)

    controller._on_popup_ready("two", "Two", "f2", 6000, False, "", "two", "en")
    assert controller.popup.is_pinned() is True
    assert controller.popup._body.toPlainText() == "One", "固定弹窗内容不应被覆盖"
    assert len(controller._extra_popups) == 1
    extra = controller._extra_popups[0]
    assert extra.isVisible()
    assert extra._body.toPlainText() == "Two"
    assert extra.is_pinned() is False

    # 再来一条结果复用未固定的额外弹窗
    controller._on_popup_ready("three", "Three", "f3", 6000, False, "", "three", "en")
    assert len(controller._extra_popups) == 1
    assert extra._body.toPlainText() == "Three"
    assert controller.popup._body.toPlainText() == "One"

    # 关闭即时翻译时所有弹窗（含固定弹窗）都隐藏，额外弹窗被清理
    controller._toggle_instant(False)
    assert not controller.popup.isVisible()
    assert not extra.isVisible()
    assert controller._extra_popups == []


def test_controller_theme_language_voice_apply_to_extra_popups(controller, monkeypatch):
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._on_popup_ready("one", "One", "f1", 6000, False, "", "one", "en")
    controller.popup.set_pinned(True)
    controller._on_popup_ready("two", "Two", "f2", 6000, False, "", "two", "en")
    extra = controller._extra_popups[0]

    controller.apply_theme("cyberpunk")
    assert extra.styleSheet() == themes.popup_qss("cyberpunk")

    controller.apply_ui_language("en")
    try:
        assert extra._speak_btn.text() == i18n.t("popup.speak")
        controller._on_voice_toggle_clicked()
        assert extra.voice() == "male"
        assert controller.popup.voice() == "male"
    finally:
        controller.apply_ui_language("zh")
    controller._toggle_instant(False)


# ---------------------------------------------------------------------------
# 主控制器：即时翻译开关 / Toast / 悬停 / 划选 / 朗读
# ---------------------------------------------------------------------------
@pytest.fixture
def controller(qapp, tmp_path, monkeypatch):
    import main as main_module

    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "models"))
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["ui"] = {"lang": "zh", "theme": "apple"}
    ctrl = main_module.AppController(qapp, cfg)
    yield ctrl
    ctrl.shutdown()
    ctrl.float_window.deleteLater()
    ctrl.popup.deleteLater()
    ctrl.toast.deleteLater()
    qapp.processEvents()


class _FakeWatcher:
    def __init__(self):
        self.paused = []
        self.stopped = False

    def pause(self, value=True):
        self.paused.append(bool(value))

    def stop(self):
        self.stopped = True

    def join(self, timeout=None):
        return None


def test_controller_toggle_instant_updates_config_and_toast(controller, monkeypatch):
    toast_calls = []
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: toast_calls.append(a))
    watcher = _FakeWatcher()
    controller._watcher = watcher
    monkeypatch.setattr(controller, "_start_mouse_watcher", lambda: None)

    assert controller._toggle_instant() is True
    assert controller._cfg["instant_enabled"] is True
    assert watcher.paused[-1] is False
    assert controller._action_select.isChecked() is True
    assert toast_calls[-1][0] == "即时翻译已打开"
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["instant_enabled"] is True

    assert controller._toggle_instant(False) is False
    assert controller._cfg["instant_enabled"] is False
    assert watcher.paused[-1] is True
    assert controller._action_select.isChecked() is False
    assert toast_calls[-1][0] == "即时翻译已关闭"
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["instant_enabled"] is False


def test_controller_instant_hotkey_and_action(controller, monkeypatch):
    messages = []
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: messages.append(a[0]))
    monkeypatch.setattr(controller, "_start_mouse_watcher", lambda: None)
    controller._on_instant_action(True)
    assert controller._cfg["instant_enabled"] is True
    assert messages[-1] == "即时翻译已打开"
    controller._on_instant_hotkey()
    assert controller._cfg["instant_enabled"] is False
    assert messages[-1] == "即时翻译已关闭"


def test_controller_auto_send_shows_toast(controller, monkeypatch):
    messages = []
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: messages.append(a[0]))
    controller._on_toggle_auto_send(True)
    assert controller._cfg["auto_send"] is True
    assert messages[-1] == "自动发送已打开"
    controller._on_toggle_auto_send(False)
    assert messages[-1] == "自动发送已关闭"


def test_controller_instant_pair():
    import main as main_module

    assert main_module.AppController._instant_pair("你好") == ("zh-CN", "en")
    assert main_module.AppController._instant_pair("hello") == ("en", "zh-CN")


def test_controller_hover_worker_emits_popup_payload(controller, monkeypatch):
    info = dictionary.WordInfo(
        word="hello",
        phonetic="美 /həˈloʊ/  英 /həˈləʊ/",
        translation="int. 你好；喂",
        source="youdao",
        engine_label="有道词典",
        elapsed_ms=123.4,
    )
    monkeypatch.setattr(dictionary, "lookup", lambda *a, **k: info)
    emitted = []
    controller.popup_ready.connect(lambda *a: emitted.append(a))
    controller._hover_worker("hello")
    assert len(emitted) == 1
    original, body, footer, timeout_ms, is_error, phonetic, speak_text, speak_lang = emitted[0][:8]
    assert emitted[0][8:] == ("word", 0)
    assert original == "hello"
    assert body == "int. 你好；喂"
    assert "有道词典" in footer and "0.1s" in footer
    assert timeout_ms == controller._cfg["popup_timeout_ms"]
    assert is_error is False
    assert phonetic == "美 /həˈloʊ/  英 /həˈləʊ/"
    assert speak_text == "hello"
    assert speak_lang == "en"


def test_controller_hover_worker_error(controller, monkeypatch):
    def _boom(*_a, **_k):
        raise RuntimeError("network down")

    monkeypatch.setattr(dictionary, "lookup", _boom)
    emitted = []
    controller.popup_ready.connect(lambda *a: emitted.append(a))
    controller._hover_worker("hello")
    original, body, _footer, _timeout, is_error, phonetic, speak_text, speak_lang = emitted[0][:8]
    assert emitted[0][8] == "word"
    assert original == "hello"
    assert is_error is True
    assert "network down" in body
    assert phonetic == ""
    assert speak_text == "hello"
    assert speak_lang == "en"


def test_controller_select_worker_translates_and_records(controller, monkeypatch):
    import history
    import win_input

    monkeypatch.setattr(win_input, "copy_selection_text", lambda limit=0: "今天天气不错")
    calls = []

    def fake_translate(text, src, tgt, preferred):
        calls.append((text, src, tgt, preferred))
        return types.SimpleNamespace(
            text="The weather is nice today",
            engine_key="hunyuan",
            engine_label="腾讯混元",
            elapsed_ms=456.0,
        )

    monkeypatch.setattr(engines, "translate_with_fallback", fake_translate)
    recorded = []
    monkeypatch.setattr(history, "record", lambda *a: recorded.append(a))
    emitted = []
    controller.popup_ready.connect(lambda *a: emitted.append(a))

    controller._select_worker()
    assert calls == [("今天天气不错", "zh-CN", "en", controller._cfg["engine"])]
    original, body, footer, timeout_ms, is_error, phonetic, speak_text, speak_lang = emitted[0][:8]
    assert emitted[0][8:] == ("select", 0)
    assert original == "今天天气不错"
    assert body == "The weather is nice today"
    assert "腾讯混元" in footer and "0.5s" in footer
    import main as main_module

    assert timeout_ms == main_module._selection_timeout_ms(
        controller._cfg["popup_timeout_ms"], original, body
    )
    assert timeout_ms > controller._cfg["popup_timeout_ms"], "整段翻译应比基础时长更久"
    assert is_error is False
    assert phonetic == ""
    assert speak_text == "今天天气不错"
    assert speak_lang == "zh-CN"
    assert recorded and recorded[0][0] == "今天天气不错"


def test_controller_select_worker_empty_selection(controller, monkeypatch):
    import win_input

    monkeypatch.setattr(win_input, "copy_selection_text", lambda limit=0: "   ")
    emitted = []
    controller.popup_ready.connect(lambda *a: emitted.append(a))
    controller._select_worker()
    original, body, _footer, timeout_ms, is_error, _ph, _st, _sl = emitted[0][:8]
    assert emitted[0][8:] == ("select", 0)
    assert original == ""
    assert body == i18n.t("instant.no_text")
    assert timeout_ms == 1500
    assert is_error is True


def test_controller_select_worker_handles_selection_error(controller, monkeypatch):
    import win_input

    monkeypatch.setattr(
        win_input, "copy_selection_text", lambda limit=0: (_ for _ in ()).throw(RuntimeError("clip"))
    )
    emitted = []
    controller.popup_ready.connect(lambda *a: emitted.append(a))
    controller._select_worker()
    assert emitted[0][1] == i18n.t("instant.no_text")


def test_controller_hover_and_select_detection_respect_enabled(controller, monkeypatch):
    import main as main_module

    started = []

    class _FakePool:
        def start(self, task):
            started.append(task)

    monkeypatch.setattr(main_module.QThreadPool, "globalInstance", staticmethod(lambda: _FakePool()))
    controller._cfg["instant_enabled"] = False
    controller._on_hover_detected("hello", 0, 0)
    controller._on_select_detected(0, 0)
    assert started == []

    controller._cfg["instant_enabled"] = True
    controller._on_hover_detected("hello", 0, 0)
    assert controller._hover_busy is True
    controller._on_hover_detected("world", 0, 0)  # busy 时忽略
    assert len(started) == 1

    controller._select_busy = False
    controller._on_select_detected(0, 0)
    assert controller._select_busy is True
    controller._on_select_detected(0, 0)  # busy 时忽略
    assert len(started) == 2


def test_controller_on_popup_ready_shows_instant_and_clears_busy(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(
        controller.popup,
        "show_instant",
        lambda *a, **k: calls.append((a, k)),
    )
    controller._hover_busy = True
    controller._select_busy = True
    controller._on_popup_ready("word", "body", "footer", 5000, False, "ph", "word", "en")
    assert controller._hover_busy is False
    assert controller._select_busy is False
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert args == ("word", "body", "footer", 5000)
    assert kwargs == {
        "is_error": False,
        "phonetic": "ph",
        "speak_text": "word",
        "speak_lang": "en",
        "kind": "",
    }


def test_controller_watcher_callbacks_emit_signals(controller):
    hovers = []
    selects = []
    controller.hover_detected.connect(lambda *a: hovers.append(a))
    controller.select_detected.connect(lambda *a: selects.append(a))
    controller._on_watcher_hover("hello", 10, 20)
    controller._on_watcher_select(30, 40)
    assert hovers == [("hello", 10, 20)]
    assert selects == [(30, 40)]


def test_controller_voice_toggle_switches_and_saves(controller, monkeypatch):
    messages = []
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: messages.append(a[0]))
    voices = []
    monkeypatch.setattr(controller.popup, "set_voice", lambda v: voices.append(v))

    controller._on_voice_toggle_clicked()
    assert controller._cfg["speech"]["tts"]["voice"] == "male"
    assert voices[-1] == "male"
    assert messages[-1] == i18n.t("toast.voice", voice=i18n.t("popup.voice_male"))
    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["speech"]["tts"]["voice"] == "male"

    controller._on_voice_toggle_clicked()
    assert controller._cfg["speech"]["tts"]["voice"] == "female"
    assert voices[-1] == "female"
    assert messages[-1] == i18n.t("toast.voice", voice=i18n.t("popup.voice_female"))


def test_controller_speak_worker_synthesizes_and_plays(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(
        speech,
        "synthesize_speech",
        lambda text, lang, voice, cfg: (calls.append(("synth", text, lang, voice, cfg)), b"RIFFdata")[1],
    )
    monkeypatch.setattr(speech, "play_wav", lambda wav: calls.append(("play", wav)))
    controller._speak_worker("hello", "en", "male", {"local": {"threads": 2}})
    assert calls[0] == ("synth", "hello", "en", "male", {"local": {"threads": 2}})
    assert calls[1] == ("play", b"RIFFdata")


def test_controller_speak_worker_failure_emits_signal(controller, monkeypatch):
    def _fail(*_a, **_k):
        raise speech.SpeechError("朗读模型未安装")

    monkeypatch.setattr(speech, "synthesize_speech", _fail)
    failed = []
    controller.speak_failed.connect(lambda msg: failed.append(msg))
    controller._speak_worker("hello", "en", "female", {})
    assert failed == ["朗读模型未安装"]


def test_controller_speak_requested_disabled_tts(controller, monkeypatch):
    controller._cfg["speech"]["tts"] = {"enabled": False, "voice": "female"}
    messages = []
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: messages.append(a))
    controller._on_speak_requested("hello", "en")
    assert messages and messages[-1][0] == i18n.t("voice.tts.err_not_ready")


def test_controller_speak_requested_runs_worker(controller, monkeypatch):
    import main as main_module

    started = []

    class _FakePool:
        def start(self, task):
            started.append(task)
            task.run()

    monkeypatch.setattr(main_module.QThreadPool, "globalInstance", staticmethod(lambda: _FakePool()))
    calls = []
    monkeypatch.setattr(controller, "_speak_worker", lambda *a: calls.append(a))
    controller._on_speak_requested("  hello  ", "en")
    assert len(started) == 1
    assert calls and calls[0][0] == "hello"
    assert calls[0][1] == "en"
    assert calls[0][2] == "female"
    assert isinstance(calls[0][3], dict)

    controller._on_speak_requested("   ", "en")
    assert len(started) == 1


def test_controller_speak_failed_shows_toast(controller, monkeypatch):
    messages = []
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: messages.append(a))
    controller._on_speak_failed("朗读失败")
    assert messages == [("朗读失败", 1800)]


# ---------------------------------------------------------------------------
# Bug 修复回归：空白区域不误取词、单击别处 / 鼠标移开关闭弹窗
# ---------------------------------------------------------------------------
def test_point_in_rects_checks_bounds_and_tolerance():
    rects = [(205.0, 28.0, 28.0, 16.0)]
    assert win_uia._point_in_rects(210, 30, rects)
    assert win_uia._point_in_rects(205 - 2, 28 - 2, rects)
    assert win_uia._point_in_rects(205 + 28 + 2, 28 + 16 + 2, rects)
    assert not win_uia._point_in_rects(240, 30, rects)
    assert not win_uia._point_in_rects(500, 300, rects)
    assert not win_uia._point_in_rects(5, 5, [(0, 0, 0, 10), (10, 10, 10, 10)])
    assert win_uia._point_in_rects(12, 12, [(0, 0, 0, 10), (10, 10, 10, 10)])


class _FakeOleAut32:
    def SysFreeString(self, _ptr):
        return None


def _fake_uia_session(text, rects):
    """构造只实现 word_at 所需 COM 调用的假 UIA 会话。"""

    class _Session:
        _automation = 1
        _text_pattern_iid = win_uia._guid(win_uia._IID_IUIAUTOMATION_TEXT_PATTERN)
        _oleaut32 = _FakeOleAut32()

        def __init__(self):
            self._keep = None

        def _release(self, _ptr):
            return None

        def _range_rects(self, _rng):
            return list(rects)

        def _invoke(self, _ptr, index, _restype, _argtypes, *args):
            if index == 7:  # ElementFromPoint
                args[1]._obj.value = 11
            elif index == 14:  # GetCurrentPatternAs
                args[2]._obj.value = 22
            elif index == 3:  # RangeFromPoint
                args[1]._obj.value = 33
            elif index == 12:  # GetText
                buf = ctypes.create_unicode_buffer(text)
                self._keep = buf
                args[1]._obj.value = ctypes.addressof(buf)
            return 0

    return _Session()


def test_uia_word_at_rejects_nearest_word_outside_bounding_rect():
    # Chromium / Electron 对空白处 RangeFromPoint 会返回最近的文字（如菜单「编辑」），
    # 包围盒不在鼠标下时必须丢弃
    session = _fake_uia_session("编辑(", [(205.0, 28.0, 28.0, 16.0)])
    assert win_uia._UiaSession.word_at(session, 500, 300) == ""
    assert win_uia._UiaSession.word_at(session, 206, 30) == "编辑"

    # 鼠标确实在单词包围盒内：正常取词
    inside = _fake_uia_session("hello", [(200.0, 100.0, 40.0, 20.0)])
    assert win_uia._UiaSession.word_at(inside, 210, 110) == "hello"

    # 控件不提供包围盒信息时保持兼容（仍返回单词）
    no_rects = _fake_uia_session("hello", [])
    assert win_uia._UiaSession.word_at(no_rects, 210, 110) == "hello"


def test_mouse_watcher_click_outside_triggers_click_inside_ignored():
    rig = _MouseRig()
    clicks = []
    watcher = win_mouse.MouseWatcher(
        on_click=lambda x, y: clicks.append((x, y)),
        hover_ms=40,
        poll_ms=5,
        word_provider=rig.word_at,
        cursor_provider=rig.cursor,
        button_provider=rig.button,
        own_window_provider=rig.own_at,
    )
    watcher.start()
    try:
        rig.down = True
        time.sleep(0.04)
        rig.down = False
        assert wait_until_bg(lambda: len(clicks) == 1)
        assert clicks[0] == (100, 100)

        # 在本程序自己的弹窗 / 浮窗内单击不触发关闭
        rig.own_value = True
        rig.down = True
        time.sleep(0.04)
        rig.down = False
        time.sleep(0.08)
        assert len(clicks) == 1
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_watcher_leave_triggers_after_moving_away():
    rig = _MouseRig()
    rig.word_value = "hello"
    hovers = []
    leaves = []
    watcher = win_mouse.MouseWatcher(
        on_hover=lambda w, x, y: hovers.append((w, x, y)),
        on_leave=lambda x, y: leaves.append((x, y)),
        hover_ms=30,
        poll_ms=5,
        word_provider=rig.word_at,
        cursor_provider=rig.cursor,
        button_provider=rig.button,
        own_window_provider=rig.own_at,
    )
    watcher.start()
    try:
        assert wait_until_bg(lambda: len(hovers) == 1)
        rig.word_value = ""

        # 小范围移动（< LEAVE_DISTANCE）不触发
        rig.x, rig.y = 150, 100
        time.sleep(0.08)
        assert leaves == []

        # 远离触发点且不在本程序窗口内：触发一次
        rig.x, rig.y = 260, 100
        assert wait_until_bg(lambda: len(leaves) == 1)
        assert leaves[0] == (260, 100)
        time.sleep(0.08)
        assert len(leaves) == 1
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_mouse_watcher_leave_skipped_over_own_window_and_when_paused():
    rig = _MouseRig()
    rig.word_value = "hello"
    hovers = []
    leaves = []
    watcher = win_mouse.MouseWatcher(
        on_hover=lambda w, x, y: hovers.append((w, x, y)),
        on_leave=lambda x, y: leaves.append((x, y)),
        hover_ms=30,
        poll_ms=5,
        word_provider=rig.word_at,
        cursor_provider=rig.cursor,
        button_provider=rig.button,
        own_window_provider=rig.own_at,
    )
    watcher.start()
    try:
        assert wait_until_bg(lambda: len(hovers) == 1)
        rig.word_value = ""
        rig.own_value = True
        rig.x, rig.y = 300, 100
        time.sleep(0.10)
        assert leaves == [], "鼠标在本程序弹窗内时不应触发移开关闭"

        rig.own_value = False
        assert wait_until_bg(lambda: len(leaves) == 1)
        assert leaves[0] == (300, 100)

        # 暂停（关闭即时翻译）后不触发
        rig.word_value = "hello"
        rig.x, rig.y = 100, 100
        assert wait_until_bg(lambda: len(hovers) == 2)
        rig.word_value = ""
        watcher.pause(True)
        rig.x, rig.y = 300, 100
        time.sleep(0.12)
        assert len(leaves) == 1
    finally:
        watcher.stop()
        watcher.join(1.0)


def test_controller_dismiss_popups_hides_only_unpinned(controller, monkeypatch):
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._on_popup_ready("one", "One", "f1", 6000, False, "", "one", "en")
    assert controller.popup.isVisible()
    controller.popup.set_pinned(True)
    controller._on_popup_ready("two", "Two", "f2", 6000, False, "", "two", "en")
    extra = controller._extra_popups[0]
    assert extra.isVisible()

    controller._on_dismiss_popups()
    assert controller.popup.isVisible() and controller.popup.is_pinned()
    assert not extra.isVisible()
    assert controller._extra_popups == []

    controller.popup.set_pinned(False)
    controller._on_dismiss_popups()
    assert not controller.popup.isVisible()
    assert controller.popup.is_pinned() is False



# ---------------------------------------------------------------------------
# 整段翻译保护：悬停取词不打断整段翻译、点击后才恢复、超时按文本长度缩放
# ---------------------------------------------------------------------------
class _RecordingPool:
    """记录提交任务的假线程池（不真正执行后台任务）。"""

    def __init__(self, started):
        self._started = started

    def start(self, task):
        self._started.append(task)


def test_popup_kind_tracks_content_and_resets_on_hide(qapp, cfg):
    popup = ui_popup.PopupWindow(cfg)
    popup.show_instant("word", "body", "footer", 6000, kind="word")
    assert popup.kind() == "word"
    popup.show_instant("一段文字", "translated", "footer", 12000, kind="select")
    assert popup.kind() == "select"
    popup.hide()
    assert popup.kind() == "", "隐藏后应清空弹窗内容类型"
    popup.deleteLater()
    qapp.processEvents()


def test_selection_timeout_scales_with_text_length():
    import main as main_module

    assert main_module._selection_timeout_ms(6000, "", "") == 6000
    assert main_module._selection_timeout_ms(6000, "短句", "short") == 6000 + 5 * 100
    assert main_module._selection_timeout_ms(6000, "字" * 500, "x" * 500) == 30000
    assert main_module._selection_timeout_ms(60000, "字", "x") == 60000, "用户配置的基础时长更大时不应被压缩"


def test_controller_hover_ignored_while_selection_popup_visible(controller, monkeypatch):
    import main as main_module

    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._cfg["instant_enabled"] = True
    started = []
    monkeypatch.setattr(
        main_module.QThreadPool, "globalInstance", staticmethod(lambda: _RecordingPool(started))
    )
    controller._on_popup_ready(
        "一段被选中的文字", "Selected text", "f", 12000, False, "", "一段被选中的文字", "zh-CN", kind="select"
    )
    assert controller.popup.isVisible() and controller.popup.kind() == "select"

    controller._on_hover_detected("word", 0, 0)
    assert started == [], "整段翻译弹窗显示时，悬停取词不应触发"
    assert controller._hover_busy is False


def test_controller_hover_result_dropped_while_selection_pending(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(controller.popup, "show_instant", lambda *a, **k: calls.append((a, k)))
    controller._selection_pending = True
    controller._hover_busy = True
    controller._on_popup_ready("word", "释义", "f", 6000, False, "", "word", "en", kind="word")
    assert calls == [], "整段翻译进行中，迟到的悬停结果不应弹出"
    assert controller._hover_busy is False, "被丢弃的结果也要复位悬停 busy 标记"
    assert controller._selection_pending is True, "整段翻译仍在进行中"


def test_controller_selection_result_replaces_word_popup_and_blocks_hover(controller, monkeypatch):
    import main as main_module

    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._cfg["instant_enabled"] = True
    started = []
    monkeypatch.setattr(
        main_module.QThreadPool, "globalInstance", staticmethod(lambda: _RecordingPool(started))
    )
    controller._on_popup_ready("word", "单词释义", "f", 6000, False, "", "word", "en", kind="word")
    assert controller.popup.kind() == "word"

    controller._on_popup_ready(
        "整段文字", "整段译文", "f", 12000, False, "", "整段文字", "zh-CN", kind="select"
    )
    assert controller.popup.kind() == "select"
    assert controller.popup._body.toPlainText() == "整段译文"

    controller._on_hover_detected("another", 0, 0)
    assert started == [], "整段翻译结果展示后悬停取词应被忽略"


def test_controller_click_dismisses_selection_and_restores_hover(controller, monkeypatch):
    import main as main_module

    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._cfg["instant_enabled"] = True
    started = []
    monkeypatch.setattr(
        main_module.QThreadPool, "globalInstance", staticmethod(lambda: _RecordingPool(started))
    )
    controller._on_popup_ready(
        "整段文字", "整段译文", "f", 12000, False, "", "整段文字", "zh-CN", kind="select"
    )

    controller._on_dismiss_popups("leave")
    assert controller.popup.isVisible(), "鼠标移开不应关闭整段翻译弹窗"
    controller._on_hover_detected("word", 0, 0)
    assert started == []

    controller._on_dismiss_popups("click")
    assert not controller.popup.isVisible()
    assert controller.popup.kind() == ""
    controller._on_hover_detected("word", 0, 0)
    assert controller._hover_busy is True
    assert len(started) == 1, "点击关闭整段翻译后应恢复悬停取词"


def test_controller_leave_hides_word_popup_but_keeps_selection_popup(controller, monkeypatch):
    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._on_popup_ready("word", "单词释义", "f", 6000, False, "", "word", "en", kind="word")
    assert controller.popup.isVisible()
    controller._on_dismiss_popups("leave")
    assert not controller.popup.isVisible(), "鼠标移开应关闭单词悬停弹窗"

    controller._on_popup_ready(
        "整段文字", "整段译文", "f", 12000, False, "", "整段文字", "zh-CN", kind="select"
    )
    assert controller.popup.isVisible()
    controller._on_dismiss_popups("leave")
    assert controller.popup.isVisible(), "鼠标移开应保留整段翻译弹窗"
    assert controller.popup.kind() == "select"


def test_controller_click_cancels_inflight_selection_result(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(controller.popup, "show_instant", lambda *a, **k: calls.append((a, k)))
    controller._select_busy = True
    controller._selection_pending = True
    controller._instant_seq = 7
    controller._on_dismiss_popups("click")
    controller._on_popup_ready(
        "整段文字", "整段译文", "f", 12000, False, "", "整段文字", "zh-CN", kind="select", seq=7
    )
    assert calls == [], "点击取消后，在途的整段翻译结果不应再弹出"
    assert controller._selection_pending is False
    assert controller._select_busy is False


def test_controller_stale_result_dropped_after_new_trigger(controller, monkeypatch):
    calls = []
    monkeypatch.setattr(controller.popup, "show_instant", lambda *a, **k: calls.append((a, k)))
    controller._instant_seq = 3
    controller._on_popup_ready("old", "旧词", "f", 6000, False, "", "old", "en", kind="word", seq=2)
    assert calls == [], "旧触发的结果应被丢弃"
    controller._on_popup_ready("new", "新词", "f", 6000, False, "", "new", "en", kind="word", seq=3)
    assert len(calls) == 1


def test_controller_pinned_selection_popup_allows_hover_into_extra_popup(controller, monkeypatch):
    import main as main_module

    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._cfg["instant_enabled"] = True
    started = []
    monkeypatch.setattr(
        main_module.QThreadPool, "globalInstance", staticmethod(lambda: _RecordingPool(started))
    )
    controller._on_popup_ready(
        "整段文字", "整段译文", "f", 12000, False, "", "整段文字", "zh-CN", kind="select"
    )
    controller.popup.set_pinned(True)
    controller._on_hover_detected("word", 0, 0)
    assert controller._hover_busy is True
    assert len(started) == 1, "固定后的整段弹窗不应阻止悬停取词"

    controller._on_popup_ready("word", "单词释义", "f", 6000, False, "", "word", "en", kind="word")
    assert controller.popup.is_pinned() and controller.popup.kind() == "select"
    assert controller.popup._body.toPlainText() == "整段译文"
    assert len(controller._extra_popups) == 1
    assert controller._extra_popups[0].kind() == "word"
    assert controller._extra_popups[0]._body.toPlainText() == "单词释义"


def test_controller_selection_flow_blocks_hover_until_click(controller, monkeypatch):
    """真实线程池串联：整段翻译显示 → 悬停不打断 → 移开保留 → 点击后恢复悬停取词。"""
    import history
    import main as main_module
    import win_input

    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._cfg["instant_enabled"] = True
    selected = "find books and papers; filter results by year, language, and format"
    translated = "查找书籍和论文；按年份、语言和格式筛选结果"
    monkeypatch.setattr(win_input, "copy_selection_text", lambda limit=0: selected)
    monkeypatch.setattr(
        engines,
        "translate_with_fallback",
        lambda *a, **k: types.SimpleNamespace(
            text=translated, engine_key="hunyuan", engine_label="腾讯混元", elapsed_ms=320.0
        ),
    )
    monkeypatch.setattr(history, "record", lambda *a: None)
    info = dictionary.WordInfo(
        word="and",
        phonetic="美 /ænd/",
        translation="conj. 和；与",
        source="youdao",
        engine_label="有道词典",
        elapsed_ms=210.0,
    )
    monkeypatch.setattr(dictionary, "lookup", lambda *a, **k: info)

    controller._on_select_detected(0, 0)
    assert wait_until(lambda: controller.popup.isVisible())
    assert controller.popup.kind() == "select"
    assert controller.popup._body.toPlainText() == translated
    expected_timeout = main_module._selection_timeout_ms(
        controller._cfg["popup_timeout_ms"], selected, translated
    )
    assert controller.popup._timeout_ms == expected_timeout
    assert expected_timeout > controller._cfg["popup_timeout_ms"], "整段翻译应给更长的阅读时间"

    # 鼠标划过其他单词：悬停取词被忽略，整段译文保持不变
    controller._on_hover_detected("and", 0, 0)
    time.sleep(0.25)
    assert controller.popup.kind() == "select"
    assert controller.popup._body.toPlainText() == translated
    assert controller._hover_busy is False

    # 鼠标移开：整段翻译弹窗保留
    controller._on_dismiss_popups("leave")
    assert controller.popup.isVisible()

    # 点击别处：收起整段翻译，随后悬停取词恢复
    controller._on_dismiss_popups("click")
    assert not controller.popup.isVisible()
    controller._on_hover_detected("and", 0, 0)
    assert wait_until(lambda: controller.popup.isVisible() and controller.popup.kind() == "word")
    assert controller.popup._body.toPlainText() == "conj. 和；与"


def test_controller_click_during_inflight_selection_discards_result(controller, monkeypatch):
    """整段翻译还在途中时点击别处：结果到达后不应再弹出。"""
    import threading

    import history
    import win_input

    monkeypatch.setattr(controller.toast, "show_message", lambda *a, **k: None)
    controller._cfg["instant_enabled"] = True
    monkeypatch.setattr(win_input, "copy_selection_text", lambda limit=0: "一段正在翻译的文字")
    started = threading.Event()
    release = threading.Event()

    def slow_translate(*_a, **_k):
        started.set()
        release.wait(2.0)
        return types.SimpleNamespace(
            text="text being translated",
            engine_key="hunyuan",
            engine_label="腾讯混元",
            elapsed_ms=900.0,
        )

    monkeypatch.setattr(engines, "translate_with_fallback", slow_translate)
    monkeypatch.setattr(history, "record", lambda *a: None)

    controller._on_select_detected(0, 0)
    assert started.wait(2.0)
    controller._on_dismiss_popups("click")
    release.set()
    assert wait_until(lambda: controller._select_busy is False)
    assert not controller.popup.isVisible(), "点击取消后，在途整段翻译结果不应弹出"
    assert controller._selection_pending is False
