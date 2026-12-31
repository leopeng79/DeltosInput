"""语音输入 UI 测试：首次引导对话框（SpeechSetupDialog）/ 语音设置对话框（SpeechSettingsDialog）
以及主程序菜单、语音配置保存与无引擎时的引导流程。"""

from __future__ import annotations

import copy
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

import config
import i18n
import local_speech
import speech
import ui_speech
from test_local_speech import _MODEL_DATA, _install_ready_assets


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    yield app


@pytest.fixture
def speech_env(tmp_path, monkeypatch):
    """隔离模型目录；把模型清单换成小文件，便于快速伪造「已就绪」。"""
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setattr(
        local_speech,
        "MODEL_FILES",
        tuple((name, len(data), "sha") for name, data in _MODEL_DATA.items()),
    )
    monkeypatch.setattr(local_speech, "MODEL_SIZE", sum(len(d) for d in _MODEL_DATA.values()))
    local_speech.clear_cache()
    speech.reset_speech_engines()
    yield tmp_path / "models"
    local_speech.clear_cache()
    speech.reset_speech_engines()


class _FakeInstaller:
    """替代真实下载器：按 mode 直接成功（写入伪造就绪文件）/ 失败 / 取消。"""

    mode = "ok"
    instances = []

    def __init__(self, settings=None, progress=None, runtime_urls=None, model_urls=None, include_tts=False, tts_urls=None):
        self._settings = settings or {}
        self._progress = progress
        self.include_tts = include_tts
        self.cancelled = False
        _FakeInstaller.instances.append(self)

    def cancel(self):
        self.cancelled = True

    def run(self):
        if _FakeInstaller.mode == "cancel":
            raise local_speech.DownloadCancelled()
        if _FakeInstaller.mode == "fail":
            raise local_speech.DownloadError("模拟下载失败")
        if callable(self._progress):
            total = local_speech.RUNTIME_SIZE + local_speech.MODEL_SIZE
            self._progress({"phase": "runtime", "filename": "rt.zip", "done": 1000, "total": total, "speed": 5000})
            self._progress({"phase": "model", "filename": "small-tokens.txt", "done": total, "total": total, "speed": 5000})
        _install_ready_assets(local_speech.models_root(self._settings))
        return local_speech.status(self._settings)


@pytest.fixture
def fake_installer(monkeypatch):
    _FakeInstaller.mode = "ok"
    _FakeInstaller.instances = []
    monkeypatch.setattr(local_speech, "SpeechAssetsInstaller", _FakeInstaller)
    return _FakeInstaller


def _wait_until(qapp, cond, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return cond()


def _speech_cfg(**local_overrides):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG["speech"])
    cfg["local"].update(local_overrides)
    return cfg


# ---------------------------------------------------------------------------
# SpeechSetupDialog
# ---------------------------------------------------------------------------
def test_setup_dialog_initial_state_and_mic_check(qapp, speech_env, monkeypatch):
    monkeypatch.setattr(speech, "list_microphones", lambda: [])
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    dialog.show()
    qapp.processEvents()
    assert dialog._download_btn.isEnabled()
    assert dialog._skip_btn.isVisible()
    assert not dialog._finish_btn.isVisible()
    assert dialog._mic_label.text() == i18n.t("voice.setup.mic_none")
    assert str(speech_env) in dialog._dir_label.text()
    assert not dialog.is_installed()

    monkeypatch.setattr(speech, "list_microphones", lambda: ["USB Microphone", "Built-in Mic"])
    dialog._refresh_mic()
    assert "USB Microphone" in dialog._mic_label.text()
    dialog.reject()
    dialog.deleteLater()


def test_setup_dialog_download_success_emits_installed(qapp, speech_env, fake_installer):
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    fired = []
    dialog.installed.connect(lambda: fired.append(True))
    dialog.show()
    dialog._on_download_clicked()
    assert _wait_until(qapp, dialog.is_installed)
    assert fired == [True]
    assert dialog._finish_btn.isVisible()
    assert not dialog._download_btn.isVisible()
    assert not dialog._skip_btn.isVisible()
    assert dialog._progress.value() == ui_speech._PROGRESS_MAX
    assert dialog._status.text() == i18n.t("voice.setup.done")
    assert local_speech.status(dialog.local_settings())["ready"] is True
    dialog._on_download_clicked()  # 已就绪时再点主按钮 = 完成关闭
    assert dialog.result() == ui_speech.QDialog.DialogCode.Accepted
    dialog.deleteLater()


def test_setup_dialog_download_failure_allows_retry(qapp, speech_env, fake_installer):
    fake_installer.mode = "fail"
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    dialog.show()
    dialog._on_download_clicked()
    assert _wait_until(qapp, lambda: "模拟下载失败" in dialog._error.text())
    assert dialog._download_btn.isEnabled()
    assert not dialog._progress.isVisible()
    assert dialog._status.text() == ""
    assert dialog.is_installed() is False
    # 重试成功
    fake_installer.mode = "ok"
    dialog._on_download_clicked()
    assert _wait_until(qapp, dialog.is_installed)
    assert dialog._error.text() == ""
    dialog.reject()
    dialog.deleteLater()


def test_setup_dialog_download_cancel(qapp, speech_env, fake_installer):
    fake_installer.mode = "cancel"
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    dialog.show()
    dialog._on_download_clicked()
    assert _wait_until(qapp, lambda: dialog._status.text() == i18n.t("voice.setup.cancelled"))
    assert dialog._download_btn.isEnabled()
    assert dialog._progress.isVisible() is False
    dialog.reject()
    dialog.deleteLater()


def test_setup_dialog_already_ready_shows_finish(qapp, speech_env):
    _install_ready_assets(str(speech_env))
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    dialog.show()
    qapp.processEvents()
    assert dialog.is_installed()
    assert dialog._finish_btn.isVisible()
    assert not dialog._download_btn.isVisible()
    assert dialog._status.text() == i18n.t("voice.setup.done")
    dialog.accept()
    dialog.deleteLater()


def test_setup_dialog_cancel_button_cancels_installer(qapp, speech_env, fake_installer):
    # 用一个会阻塞的假安装器验证「取消下载」按钮调用 installer.cancel()
    started = {"evt": None}

    class _BlockingInstaller(_FakeInstaller):
        def run(self):
            self.started = True
            while not self.cancelled:
                time.sleep(0.01)
            raise local_speech.DownloadCancelled()

    import threading

    started["evt"] = threading.Event()
    local_speech.SpeechAssetsInstaller = _BlockingInstaller
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    dialog.show()
    dialog._on_download_clicked()
    assert _wait_until(qapp, lambda: dialog._worker is not None and getattr(dialog._worker._installer, "started", False))
    dialog._on_cancel_clicked()
    assert _wait_until(qapp, lambda: dialog._status.text() == i18n.t("voice.setup.cancelled"))
    assert dialog._worker is None
    dialog.reject()
    dialog.deleteLater()


# ---------------------------------------------------------------------------
# SpeechSettingsDialog
# ---------------------------------------------------------------------------
def test_settings_dialog_loads_values_and_engine_options(qapp, speech_env):
    cfg = _speech_cfg(models_dir="my_models", enabled=True)
    cfg["engine"] = "openai"
    cfg["openai"].update(
        {"base_url": "https://api.example.com/v1", "api_key": "sk-x", "model": "whisper-large", "max_seconds": 75}
    )
    cfg["custom_engines"] = [{"key": "my_asr", "name": "自建 ASR", "type": "generic", "url": "http://127.0.0.1:9/asr"}]
    dialog = ui_speech.SpeechSettingsDialog(None, cfg, "apple")
    dialog.show()
    qapp.processEvents()
    assert dialog._fields["base_url"].text() == "https://api.example.com/v1"
    assert dialog._fields["api_key"].text() == "sk-x"
    assert dialog._fields["model"].text() == "whisper-large"
    assert dialog._fields["max_seconds"].text() == "75"
    assert dialog._engine_combo.findData("auto") == 0
    assert dialog._engine_combo.findData("local") >= 0
    assert dialog._engine_combo.findData("openai") >= 0
    assert dialog._engine_combo.findData("my_asr") >= 0
    assert dialog._engine_combo.currentData() == "openai"
    assert dialog._local_enabled.isChecked() is True
    assert i18n.t("voice.settings.local_missing", size=local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE)) in dialog._local_status.text()
    dialog.reject()
    dialog.deleteLater()


def test_settings_dialog_validates_and_saves(qapp, speech_env):
    cfg = _speech_cfg(models_dir="my_models")
    cfg["custom_engines"] = [{"key": "my_asr", "type": "generic", "url": "http://127.0.0.1:9/asr"}]
    dialog = ui_speech.SpeechSettingsDialog(None, cfg, "apple")
    dialog.show()
    assert dialog.result_settings() == {}

    dialog._fields["max_seconds"].setText("0")
    assert dialog.save() is False
    assert dialog._error.text() == i18n.t("voice.settings.err_seconds")
    dialog._fields["max_seconds"].setText("60")
    dialog._fields["timeout"].setText("abc")
    assert dialog.save() is False
    dialog._fields["timeout"].setText("45")
    dialog._fields["base_url"].setText("https://api.groq.com/openai/v1")
    dialog._fields["api_key"].setText("gsk-test")
    dialog._fields["model"].setText("whisper-large-v3")
    dialog._fields["language"].setText("zh")
    dialog._local_enabled.setChecked(False)
    index = dialog._engine_combo.findData("local")
    dialog._engine_combo.setCurrentIndex(index)
    assert dialog.save() is True
    assert dialog._error.text() == ""
    result = dialog.result_settings()
    assert result["engine"] == "local"
    assert result["local"]["enabled"] is False
    assert result["local"]["models_dir"] == "my_models"  # 未在界面编辑的键保留
    assert result["openai"]["base_url"] == "https://api.groq.com/openai/v1"
    assert result["openai"]["api_key"] == "gsk-test"
    assert result["openai"]["model"] == "whisper-large-v3"
    assert result["openai"]["language"] == "zh"
    assert result["openai"]["max_seconds"] == 60 and result["openai"]["timeout"] == 45
    assert result["custom_engines"] == cfg["custom_engines"]
    dialog.deleteLater()


def test_settings_dialog_download_and_remove_model(qapp, speech_env, fake_installer):
    dialog = ui_speech.SpeechSettingsDialog(None, _speech_cfg(), "apple")
    dialog.show()
    assert dialog._rm_btn.isEnabled() is False
    dialog._on_download_clicked()
    assert _wait_until(qapp, lambda: dialog._dl_status.text() == i18n.t("voice.settings.done"))
    assert dialog._dl_progress.value() == ui_speech._PROGRESS_MAX
    assert dialog._local_status.text().startswith(i18n.t("voice.settings.local_ready").split("·")[0])
    assert dialog._rm_btn.isEnabled() is True
    assert local_speech.status({})["ready"] is True

    assert dialog.remove_model(confirm=False) is True
    assert local_speech.status({})["ready"] is False
    assert dialog._dl_status.text() == i18n.t("voice.settings.local_removed")
    assert dialog._rm_btn.isEnabled() is False
    dialog.reject()
    dialog.deleteLater()


def test_settings_dialog_download_failure(qapp, speech_env, fake_installer):
    fake_installer.mode = "fail"
    dialog = ui_speech.SpeechSettingsDialog(None, _speech_cfg(), "apple")
    dialog.show()
    dialog._on_download_clicked()
    assert _wait_until(qapp, lambda: "模拟下载失败" in dialog._error.text())
    assert dialog._dl_btn.isEnabled() is True
    assert dialog._save_btn.isEnabled() is True
    dialog.reject()
    dialog.deleteLater()


# ---------------------------------------------------------------------------
# 主程序集成：菜单入口 / 保存语音设置 / 无引擎时先弹引导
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


def test_controller_menu_has_speech_settings_and_applies_config(qapp, controller, speech_env):
    assert controller._action_speech is not None
    assert controller._action_speech.text() == i18n.t("menu.speech_settings")

    new_cfg = _speech_cfg(max_seconds=90, enabled=True)
    new_cfg["engine"] = "local"
    new_cfg["openai"]["api_key"] = "sk-new"
    controller._apply_speech_settings(new_cfg)
    assert controller._cfg["speech"]["engine"] == "local"
    assert controller._cfg["speech"]["openai"]["api_key"] == "sk-new"
    assert speech.SPEECH_ENGINES["local"].max_seconds == 90
    import json

    saved = json.loads(open(config.CONFIG_PATH, encoding="utf-8").read())
    assert saved["speech"]["engine"] == "local"
    assert saved["speech"]["local"]["max_seconds"] == 90


def test_controller_voice_toggle_opens_setup_when_no_engine(qapp, controller, speech_env, monkeypatch):
    calls = {"setup": 0, "toggle": 0}
    monkeypatch.setattr(speech, "available_engines", lambda: [])

    def fake_setup():
        calls["setup"] += 1
        return False

    monkeypatch.setattr(controller, "_show_speech_setup", fake_setup)
    monkeypatch.setattr(controller.float_window, "toggle_voice", lambda *_a, **_k: calls.__setitem__("toggle", calls["toggle"] + 1))
    controller._on_voice_toggle()
    assert calls == {"setup": 1, "toggle": 0}

    # 引导安装完成后自动开始录音
    monkeypatch.setattr(controller, "_show_speech_setup", lambda: True)
    controller._on_voice_toggle()
    assert calls["toggle"] == 1

    # 已有可用引擎：直接录音，不弹引导
    monkeypatch.setattr(speech, "available_engines", lambda: ["local"])
    controller._on_voice_toggle()
    assert calls["toggle"] == 2


def test_controller_show_speech_setup_connects_settings_and_returns_installed(qapp, controller, speech_env, monkeypatch):
    events = []

    class _FakeDialog:
        def __init__(self, parent, speech_cfg, theme):
            self.speech_cfg = speech_cfg
            self.settings_changed = self

        def connect(self, slot):
            events.append(("connect", slot))

        def exec(self):
            events.append(("exec",))
            return 0

        def is_installed(self):
            return True

        def deleteLater(self):
            events.append(("delete",))

    monkeypatch.setattr(ui_speech, "SpeechSetupDialog", _FakeDialog)
    assert controller._show_speech_setup() is True
    kinds = [e[0] for e in events]
    assert kinds[0] == "connect" and "exec" in kinds and "delete" in kinds
    assert controller._speech_setup_open is False


def test_controller_voice_setup_requested_is_deferred(qapp, controller, speech_env, monkeypatch):
    called = []
    monkeypatch.setattr(controller, "_run_voice_setup_from_float", lambda: called.append(True))
    controller._on_voice_setup_requested()
    assert called == []
    qapp.processEvents()
    assert called == [True]


def test_controller_run_voice_setup_from_float_retries_when_installed(qapp, controller, speech_env, monkeypatch):
    monkeypatch.setattr(speech, "available_engines", lambda: [])
    monkeypatch.setattr(controller, "_show_speech_setup", lambda: True)
    toggles = []
    monkeypatch.setattr(controller.float_window, "toggle_voice", lambda hwnd=0: toggles.append(hwnd))
    controller._run_voice_setup_from_float()
    assert toggles == [0]
