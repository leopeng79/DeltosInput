"""快捷键设置对话框（ui_hotkeys.py）与主程序热键应用 / 菜单结构测试。"""

from __future__ import annotations

import json
import os
import threading

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import config
import i18n
import themes
import ui_float
import ui_hotkeys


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


def _key_event(key, modifiers=Qt.KeyboardModifier.NoModifier):
    return QKeyEvent(QEvent.Type.KeyPress, key, modifiers)


# ---------------------------------------------------------------------------
# 纯函数：按键 -> 热键描述、单键规则
# ---------------------------------------------------------------------------
def test_spec_from_key_event_formats_combinations():
    assert ui_hotkeys.spec_from_key_event(_key_event(Qt.Key.Key_F9)) == "F9"
    assert (
        ui_hotkeys.spec_from_key_event(
            _key_event(
                Qt.Key.Key_T,
                Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
            )
        )
        == "Ctrl+Alt+T"
    )
    assert (
        ui_hotkeys.spec_from_key_event(
            _key_event(
                Qt.Key.Key_S,
                Qt.KeyboardModifier.MetaModifier | Qt.KeyboardModifier.ShiftModifier,
            )
        )
        == "Shift+Win+S"
    )
    assert ui_hotkeys.spec_from_key_event(_key_event(Qt.Key.Key_5)) == "5"
    assert ui_hotkeys.spec_from_key_event(_key_event(Qt.Key.Key_Space)) == "Space"
    # 纯修饰键不产生描述
    assert ui_hotkeys.spec_from_key_event(_key_event(Qt.Key.Key_Control)) is None
    assert ui_hotkeys.spec_from_key_event(_key_event(Qt.Key.Key_Shift)) is None


def test_is_allowed_single_key():
    assert ui_hotkeys.is_allowed_single_key("F1")
    assert ui_hotkeys.is_allowed_single_key("F9")
    assert ui_hotkeys.is_allowed_single_key("F24")
    assert not ui_hotkeys.is_allowed_single_key("F25")
    assert not ui_hotkeys.is_allowed_single_key("A")
    assert not ui_hotkeys.is_allowed_single_key("5")
    assert not ui_hotkeys.is_allowed_single_key("Space")
    assert ui_hotkeys.is_allowed_single_key("Ctrl+Alt+T")
    assert ui_hotkeys.is_allowed_single_key("Ctrl+A")


# ---------------------------------------------------------------------------
# 对话框：录制 / 校验 / 恢复默认 / 保存
# ---------------------------------------------------------------------------
def test_dialog_records_valid_combination(qapp):
    dialog = ui_hotkeys.HotkeyDialog(None, "F9", "F8", "system")
    dialog.show()
    qapp.processEvents()
    edit = dialog._float_edit
    edit.click()
    qapp.processEvents()
    assert edit.is_recording()
    assert edit.text() == i18n.t("hotkey.recording")

    QTest.keyClick(
        edit,
        Qt.Key.Key_T,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
    )
    qapp.processEvents()
    assert not edit.is_recording()
    assert edit.text() == "Ctrl+Alt+T"
    assert dialog.values() == ("Ctrl+Alt+T", "F8", "F10")
    dialog.close()
    dialog.deleteLater()
    qapp.processEvents()


def test_dialog_rejects_bare_letter_and_duplicate(qapp):
    dialog = ui_hotkeys.HotkeyDialog(None, "F9", "F8", "system")
    dialog.show()
    qapp.processEvents()
    edit = dialog._float_edit
    edit.click()
    qapp.processEvents()

    # 裸字母不允许：保持录制态、值不变、显示规则提示
    QTest.keyClick(edit, Qt.Key.Key_A)
    qapp.processEvents()
    assert edit.is_recording()
    assert dialog.values()[0] == "F9"
    assert dialog._error_label.isVisible()
    assert dialog._error_label.text() == i18n.t("hotkey.err_modifier")

    # 与另一项重复：同样拒绝
    QTest.keyClick(edit, Qt.Key.Key_F8)
    qapp.processEvents()
    assert edit.is_recording()
    assert dialog._error_label.text() == i18n.t("hotkey.err_same")

    # Esc 取消录制并恢复原值
    QTest.keyClick(edit, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert not edit.is_recording()
    assert edit.text() == "F9"
    assert not dialog._error_label.isVisible()
    dialog.close()
    dialog.deleteLater()
    qapp.processEvents()


def test_dialog_reset_defaults_and_save(qapp):
    dialog = ui_hotkeys.HotkeyDialog(None, "Ctrl+Alt+F9", "Ctrl+Alt+T", "system")
    dialog.show()
    qapp.processEvents()
    dialog.reset_defaults()
    assert dialog.values() == ("F9", "F8", "F10")

    # 录制一个新的划词热键并保存
    edit = dialog._instant_edit
    edit.click()
    qapp.processEvents()
    QTest.keyClick(edit, Qt.Key.Key_F7)
    qapp.processEvents()
    assert dialog.values() == ("F9", "F7", "F10")
    dialog._save_btn.click()
    qapp.processEvents()
    assert dialog.result() == QDialog.DialogCode.Accepted
    dialog.deleteLater()
    qapp.processEvents()


def test_dialog_save_blocks_duplicate(qapp):
    dialog = ui_hotkeys.HotkeyDialog(None, "F9", "F9", "system")
    dialog.show()
    qapp.processEvents()
    dialog._save_btn.click()
    qapp.processEvents()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog._error_label.text() == i18n.t("hotkey.err_same")
    dialog.close()
    dialog.deleteLater()
    qapp.processEvents()


def test_dialog_rejects_voice_duplicate_and_saves_three_keys(qapp):
    dialog = ui_hotkeys.HotkeyDialog(None, "F9", "F8", "system", voice_key="F10")
    dialog.show()
    qapp.processEvents()
    assert dialog.values() == ("F9", "F8", "F10")
    # 语音热键与浮窗热键重复：拒绝
    edit = dialog._voice_edit
    edit.click()
    qapp.processEvents()
    QTest.keyClick(edit, Qt.Key.Key_F9)
    qapp.processEvents()
    assert edit.is_recording()
    assert dialog._error_label.text() == i18n.t("hotkey.err_same")
    # 改为合法的 F11 并保存
    QTest.keyClick(edit, Qt.Key.Key_F11)
    qapp.processEvents()
    assert not edit.is_recording()
    assert dialog.values() == ("F9", "F8", "F11")
    dialog._save_btn.click()
    qapp.processEvents()
    assert dialog.result() == QDialog.DialogCode.Accepted
    dialog.deleteLater()
    qapp.processEvents()


# ---------------------------------------------------------------------------
# 控制器：应用热键 / 冲突回滚 / 菜单结构
# ---------------------------------------------------------------------------
class _FakeHotkeyThread:
    """替身热键线程：OCCUPIED 里的热键视为被占用。"""

    occupied: set = set()

    def __init__(self, bindings, on_bound=None, on_error=None):
        self.bound = {}
        self.failed = {}
        self.ready = threading.Event()
        self.ready.set()
        for candidates, _callback in bindings:
            cands = [candidates] if isinstance(candidates, str) else list(candidates)
            primary = cands[0]
            for cand in cands:
                if cand in self.occupied:
                    continue
                self.bound[primary] = cand
                if on_bound is not None:
                    on_bound(primary, cand)
                break
            else:
                self.failed[primary] = "occupied"
                if on_error is not None:
                    on_error(primary, "occupied")

    def start(self):
        pass

    def stop(self):
        pass

    def join(self, timeout=None):
        pass


def _make_controller(qapp, gui_cfg, monkeypatch, occupied=()):
    import main as main_module

    _FakeHotkeyThread.occupied = set(occupied)
    monkeypatch.setattr(main_module, "HotkeyThread", _FakeHotkeyThread)
    controller = main_module.AppController(qapp, gui_cfg)
    return controller


def test_apply_hotkeys_success_updates_config_and_menu(qapp, gui_cfg, monkeypatch):
    controller = _make_controller(qapp, gui_cfg, monkeypatch)
    try:
        ok, message = controller.apply_hotkeys("Ctrl+Alt+F9", "F8")
        qapp.processEvents()
        assert ok and message == ""
        saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
        assert saved["float_hotkey"] == "Ctrl+Alt+F9" and saved["instant_hotkey"] == "F8"
        assert "Ctrl+Alt+F9" in controller._action_float.text()
        assert controller._display_keys() == ("Ctrl+Alt+F9", "F8", "F10")

        # 非法描述 / 相同热键（含与语音热键重复）
        ok, message = controller.apply_hotkeys("", "F8")
        assert not ok and message == i18n.t("hotkey.err_invalid", key="")
        ok, message = controller.apply_hotkeys("F9", "F9")
        assert not ok and message == i18n.t("hotkey.err_same")
        ok, message = controller.apply_hotkeys("F9", "F8", "F9")
        assert not ok and message == i18n.t("hotkey.err_same")

        # 修改语音输入热键
        ok, message = controller.apply_hotkeys("Ctrl+Alt+F9", "F8", "F11")
        qapp.processEvents()
        assert ok and message == ""
        saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
        assert saved["voice_hotkey"] == "F11"
        assert controller._display_keys() == ("Ctrl+Alt+F9", "F8", "F11")
        assert "F11" in controller._action_voice.text()
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()


def test_apply_hotkeys_rolls_back_when_occupied(qapp, gui_cfg, monkeypatch):
    controller = _make_controller(qapp, gui_cfg, monkeypatch, occupied={"F12"})
    try:
        ok, message = controller.apply_hotkeys("F12", "F8")
        qapp.processEvents()
        assert not ok
        assert message == i18n.t("hotkey.err_occupied", key="F12")
        saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
        assert saved["float_hotkey"] == "F9" and saved["instant_hotkey"] == "F8"
        assert controller._display_keys() == ("F9", "F8", "F10")
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()


def test_menu_layout_groups_and_submenus(qapp, gui_cfg, monkeypatch):
    controller = _make_controller(qapp, gui_cfg, monkeypatch)
    try:
        top = controller._menu.actions()
        labels = [a.text() for a in top]
        assert labels == [
            "打开边写边译浮窗（F9）",
            "即时翻译（F8）",
            "语音输入（F10）",
            "历史记录…",
            "⇄ 交换源语言/目标语言",
            "",
            "翻译引擎",
            "翻译语言",
            "界面语言",
            "界面风格",
            "",
            "快捷键设置…",
            "语音输入设置…",
            "",
            "自动发送（上屏后按回车）",
            "开机自启动（启动文件夹快捷方式）",
            "创建桌面快捷方式",
            "",
            "使用帮助",
            "打开配置文件",
            "关于 DeltosInput",
            "",
            "退出",
        ]
        separators = [i for i, a in enumerate(top) if a.isSeparator()]
        assert separators == [5, 10, 13, 17, 21]
        # 子菜单：翻译引擎 / 翻译语言（含源语言、目标语言两个二级子菜单）/ 界面语言 / 界面风格
        by_text = {a.text(): a for a in top if a.text()}
        assert by_text["翻译引擎"].menu() is not None
        lang_menu = by_text["翻译语言"].menu()
        assert [a.text() for a in lang_menu.actions()] == [
            "源语言",
            "目标语言",
            "",
            "自动选择方向（跟随系统）",
        ]
        assert len(by_text["界面语言"].menu().actions()) == 3
        assert len(by_text["界面风格"].menu().actions()) == len(themes.THEME_ORDER)
    finally:
        controller.shutdown()
        controller.float_window.deleteLater()
        controller.popup.deleteLater()
        qapp.processEvents()


# ---------------------------------------------------------------------------
# 浮窗：空间不足时自动隐藏底部提示，保证状态文字完整
# ---------------------------------------------------------------------------
def test_footer_hint_hides_when_narrow_and_returns_when_wide(qapp, gui_cfg):
    cfg = dict(gui_cfg)
    cfg["source_lang"] = "zh-CN"
    cfg["target_lang"] = "en"
    window = ui_float.FloatWindow(cfg)
    window.show()
    window.resize(1600, window.height())
    qapp.processEvents()
    assert window._hint_label.isVisible()

    # 缩到最小宽度后状态文字变长（例如翻译失败的错误信息）：空间不足，提示自动隐藏
    window.resize(window.minimumWidth(), window.height())
    qapp.processEvents()
    window._set_status("翻译失败：网络连接超时，请检查网络后重试。" * 2, error=True)
    qapp.processEvents()
    assert not window._hint_label.isVisible()

    # 状态恢复简短后，提示重新出现
    window._set_status("就绪")
    qapp.processEvents()
    assert window._hint_label.isVisible()
    window.close()
    window.deleteLater()
    qapp.processEvents()
