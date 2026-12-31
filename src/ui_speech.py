"""语音输入相关对话框（PySide6 实现）。

- :class:`SpeechSetupDialog`：首次使用引导。轻量包未内置语音模型时，点麦克风 / 按语音
  热键弹出：检测麦克风 → 一键下载本地语音运行时、Whisper small 多语言量化识别模型
  与 Kokoro 离线朗读模型（进度条、断点续传、SHA256 校验、镜像前缀、可取消）→ 完成后直接可用。
- :class:`SpeechSettingsDialog`：语音输入设置。麦克风检测、本地离线模型管理
  （下载 / 删除 / 打开目录）、朗读声音（女声 / 男声）、首选语音引擎、OpenAI 兼容云端引擎配置。

两者都只读写 ``config.json → speech`` 段（由主程序负责写盘与重新注册引擎）。
"""

from __future__ import annotations

import copy
import os
import sys
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import i18n
import local_speech
import speech
import themes

#: 进度条满值（千分比，避免整数百分比跳动）
_PROGRESS_MAX = 1000


def _open_folder(path: str) -> None:
    """在系统文件管理器中打开目录（不存在则先创建）。"""
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    if sys.platform.startswith("win"):
        try:
            os.startfile(path)  # type: ignore[attr-defined]  # noqa: S606 - 仅打开本地目录
            return
        except OSError:
            pass
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def _progress_text(prefix: str, payload: Dict[str, Any]) -> str:
    """把下载进度字典格式化为状态文案。

    Args:
        prefix: i18n key 前缀（``voice.setup`` 或 ``voice.settings``）。
        payload: 安装器进度回调的字典。

    Returns:
        当前阶段的可读文案。
    """
    phase = str(payload.get("phase", "") or "")
    if phase == "extract":
        return i18n.t(prefix + ".extract")
    if phase == "done":
        return i18n.t(prefix + ".done")
    return i18n.t(
        prefix + ".downloading",
        file=str(payload.get("filename", "") or ""),
        done=local_speech.format_size(payload.get("done", 0)),
        total=local_speech.format_size(payload.get("total", 0)),
        speed=local_speech.format_size(payload.get("speed", 0)),
    )


def _progress_value(payload: Dict[str, Any]) -> int:
    """把下载进度字典换算为 0..1000 的进度条值。"""
    if str(payload.get("phase", "") or "") == "done":
        return _PROGRESS_MAX
    total = float(payload.get("total", 0) or 0)
    done = float(payload.get("done", 0) or 0)
    if total <= 0:
        return 0
    return max(0, min(_PROGRESS_MAX, int(_PROGRESS_MAX * done / total)))


class _InstallWorker(QThread):
    """后台下载线程：执行 :class:`local_speech.SpeechAssetsInstaller` 并转发进度。"""

    progressed = Signal(dict)
    succeeded = Signal(dict)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, installer: local_speech.SpeechAssetsInstaller, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._installer = installer
        self._installer._progress = self.progressed.emit  # 进度回调转成 Qt 信号

    def run(self) -> None:  # noqa: D401 - QThread 接口
        try:
            result = self._installer.run()
        except local_speech.DownloadCancelled:
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 - 失败原因要展示到界面
            self.failed.emit(str(exc) or exc.__class__.__name__)
        else:
            self.succeeded.emit(result)

    def cancel(self) -> None:
        """请求取消下载（当前文件保留 .part 以便续传）。"""
        self._installer.cancel()


def _apply_progress(bar: QProgressBar, label: QLabel, prefix: str, payload: dict) -> None:
    """把安装器进度字典同步到进度条与状态文案。"""
    bar.setValue(_progress_value(payload))
    label.setText(_progress_text(prefix, payload))


class _SpeechDialogBase(QDialog):
    """语音相关对话框基类：麦克风检测、打开模型目录、后台下载线程收尾。"""

    def _current_local_settings(self) -> Dict[str, Any]:
        """返回当前表单对应的 ``speech.local`` 配置段（子类实现）。"""
        return {}

    def _refresh_mic(self) -> None:
        """检测录音设备并刷新提示文案。"""
        names = speech.list_microphones()
        if names:
            self._mic_label.setText(i18n.t("voice.setup.mic_ok", count=len(names), names="、".join(names[:3])))
        else:
            self._mic_label.setText(i18n.t("voice.setup.mic_none"))

    def _on_open_dir(self) -> None:
        """打开模型保存目录。"""
        _open_folder(local_speech.status(self._current_local_settings())["models_root"])

    def _on_cancel_clicked(self) -> None:
        """点击「取消下载」。"""
        if self._worker is None:
            return
        button = getattr(self, "_cancel_dl_btn", None) or getattr(self, "_cancel_btn", None)
        if button is not None:
            button.setEnabled(False)
        self._worker.cancel()

    def _stop_worker(self) -> None:
        """请求取消下载并等待线程退出（最多 3 秒）。"""
        worker = self._worker
        if worker is not None and worker.isRunning():
            worker.cancel()
            worker.wait(3000)
        self._worker = None

    def closeEvent(self, event: Any) -> None:  # noqa: N802 - Qt 命名
        """关闭窗口时取消并等待后台下载线程。"""
        self._stop_worker()
        super().closeEvent(event)

    def reject(self) -> None:  # noqa: D401 - 覆盖 QDialog
        """Esc / 取消：停止下载并关闭。"""
        self._stop_worker()
        super().reject()


# ---------------------------------------------------------------------------
# 首次使用引导：一键下载本地语音
# ---------------------------------------------------------------------------
class SpeechSetupDialog(_SpeechDialogBase):
    """首次点麦克风 / 按语音热键时的引导对话框。

    Signals:
        installed: 本地语音运行时与模型安装完成。
        settings_changed(dict): 在本对话框内打开「语音设置」并保存后发出，携带新的
            ``speech`` 配置段。
    """

    installed = Signal()
    settings_changed = Signal(dict)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        speech_cfg: Optional[Dict[str, Any]] = None,
        theme: str = themes.DEFAULT_THEME,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle(i18n.t("voice.setup.title"))
        self.setModal(True)
        self.setMinimumWidth(640)
        self._theme = themes.normalize(theme)
        self._speech_cfg: Dict[str, Any] = copy.deepcopy(speech_cfg) if isinstance(speech_cfg, dict) else {}
        self._worker: Optional[_InstallWorker] = None
        self._installed = False
        self._build_ui()
        self.setStyleSheet(themes.dialog_qss(self._theme))
        self._refresh_mic()
        self._refresh_state()

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建标题 / 说明 / 麦克风检测 / 目录 / 进度 / 按钮。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(10)

        self._title = QLabel(i18n.t("voice.setup.title"), self)
        self._title.setObjectName("dialogTitle")
        root.addWidget(self._title)

        self._desc = QLabel(
            i18n.t("voice.setup.desc", size=local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE)), self
        )
        self._desc.setObjectName("dialogDesc")
        self._desc.setWordWrap(True)
        root.addWidget(self._desc)

        mic_row = QHBoxLayout()
        mic_row.setSpacing(8)
        self._mic_label = QLabel("", self)
        self._mic_label.setObjectName("dialogDesc")
        self._mic_label.setWordWrap(True)
        mic_row.addWidget(self._mic_label, 1)
        self._mic_btn = QPushButton(i18n.t("voice.setup.mic_recheck"), self)
        self._mic_btn.setObjectName("dialogButton")
        self._mic_btn.setAutoDefault(False)
        self._mic_btn.clicked.connect(self._refresh_mic)
        mic_row.addWidget(self._mic_btn)
        root.addLayout(mic_row)

        self._dir_label = QLabel("", self)
        self._dir_label.setObjectName("dialogDesc")
        self._dir_label.setWordWrap(True)
        self._dir_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self._dir_label)

        self._progress = QProgressBar(self)
        self._progress.setRange(0, _PROGRESS_MAX)
        self._progress.setValue(0)
        self._progress.setTextVisible(False)
        self._progress.setFixedHeight(10)
        self._progress.setVisible(False)
        root.addWidget(self._progress)

        self._status = QLabel("", self)
        self._status.setObjectName("engineStatus")
        self._status.setWordWrap(True)
        root.addWidget(self._status)

        self._error = QLabel("", self)
        self._error.setObjectName("errorLabel")
        self._error.setWordWrap(True)
        root.addWidget(self._error)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self._open_btn = QPushButton(i18n.t("voice.setup.open_dir"), self)
        self._open_btn.setObjectName("dialogButton")
        self._open_btn.setAutoDefault(False)
        self._open_btn.clicked.connect(self._on_open_dir)
        bottom.addWidget(self._open_btn)
        self._settings_btn = QPushButton(i18n.t("voice.setup.settings"), self)
        self._settings_btn.setObjectName("dialogButton")
        self._settings_btn.setAutoDefault(False)
        self._settings_btn.clicked.connect(self._on_settings_clicked)
        bottom.addWidget(self._settings_btn)
        bottom.addStretch(1)
        self._cancel_btn = QPushButton(i18n.t("voice.setup.cancel"), self)
        self._cancel_btn.setObjectName("dialogButton")
        self._cancel_btn.setAutoDefault(False)
        self._cancel_btn.setVisible(False)
        self._cancel_btn.clicked.connect(self._on_cancel_clicked)
        bottom.addWidget(self._cancel_btn)
        self._skip_btn = QPushButton(i18n.t("voice.setup.skip"), self)
        self._skip_btn.setObjectName("dialogButton")
        self._skip_btn.setAutoDefault(False)
        self._skip_btn.clicked.connect(self.reject)
        bottom.addWidget(self._skip_btn)
        self._finish_btn = QPushButton(i18n.t("voice.setup.finish"), self)
        self._finish_btn.setObjectName("primaryButton")
        self._finish_btn.setDefault(True)
        self._finish_btn.setVisible(False)
        self._finish_btn.clicked.connect(self.accept)
        bottom.addWidget(self._finish_btn)
        self._download_btn = QPushButton(
            i18n.t("voice.setup.download", size=local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE)), self
        )
        self._download_btn.setObjectName("primaryButton")
        self._download_btn.setAutoDefault(False)
        self._download_btn.clicked.connect(self._on_download_clicked)
        bottom.addWidget(self._download_btn)
        root.addLayout(bottom)

    # -- 对外接口 ---------------------------------------------------------
    def is_installed(self) -> bool:
        """本地语音是否已就绪（进入前已安装或本次下载完成）。"""
        return self._installed

    def local_settings(self) -> Dict[str, Any]:
        """当前 ``speech.local`` 配置段。"""
        local = self._speech_cfg.get("local")
        return dict(local) if isinstance(local, dict) else {}

    def _current_local_settings(self) -> Dict[str, Any]:
        return self.local_settings()

    # -- 状态刷新 ---------------------------------------------------------
    def _refresh_state(self) -> None:
        """刷新模型目录与就绪状态。"""
        st = local_speech.status(self.local_settings())
        self._dir_label.setText(i18n.t("voice.setup.dir", dir=st["models_root"]))
        if st["ready"] and not self._installed:
            self._mark_ready(silent=True)

    def _mark_ready(self, silent: bool = False) -> None:
        """切换为「已就绪」状态（隐藏下载 / 暂不启用，显示完成）。"""
        self._installed = True
        self._progress.setVisible(True)
        self._progress.setValue(_PROGRESS_MAX)
        self._status.setText(i18n.t("voice.setup.done"))
        self._error.setText("")
        self._download_btn.setVisible(False)
        self._skip_btn.setVisible(False)
        self._cancel_btn.setVisible(False)
        self._finish_btn.setVisible(True)
        self._finish_btn.setDefault(True)
        if not silent:
            self.installed.emit()

    # -- 下载 -------------------------------------------------------------
    def _on_download_clicked(self) -> None:
        """「一键下载并启用」：后台线程下载运行时与模型。"""
        if self._installed:
            self.accept()
            return
        if self._worker is not None and self._worker.isRunning():
            return
        st = local_speech.status(self.local_settings())
        try:
            os.makedirs(st["models_root"], exist_ok=True)
        except OSError as exc:
            self._error.setText(i18n.t("voice.setup.err_mkdir", error=exc))
            return
        self._error.setText("")
        installer = local_speech.SpeechAssetsInstaller(self.local_settings(), include_tts=True)
        worker = _InstallWorker(installer, self)
        worker.progressed.connect(self._on_progress)
        worker.succeeded.connect(self._on_success)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        self._worker = worker
        self._set_busy(True)
        self._progress.setValue(0)
        pending = st["download_size"] + st.get("tts_download_size", 0)
        self._status.setText(i18n.t("voice.setup.downloading", file="", done="0 B", total=local_speech.format_size(pending), speed="0 B"))
        worker.start()

    def _set_busy(self, busy: bool) -> None:
        """切换下载中 / 空闲的按钮可用状态。"""
        self._download_btn.setEnabled(not busy)
        self._skip_btn.setEnabled(not busy)
        self._settings_btn.setEnabled(not busy)
        self._cancel_btn.setVisible(busy)
        self._cancel_btn.setEnabled(busy)
        self._progress.setVisible(busy)
        if not busy:
            self._download_btn.setDefault(True)

    def _on_progress(self, payload: dict) -> None:
        """下载线程进度 → 进度条与状态文案。"""
        _apply_progress(self._progress, self._status, "voice.setup", payload)

    def _on_success(self, _result: dict) -> None:
        """下载并校验完成。"""
        self._worker = None
        self._set_busy(False)
        self._mark_ready()

    def _on_failed(self, message: str) -> None:
        """下载 / 校验失败：显示原因并允许重试（.part 保留可续传）。"""
        self._worker = None
        self._set_busy(False)
        self._progress.setVisible(False)
        self._status.setText("")
        self._error.setText(message)

    def _on_cancelled(self) -> None:
        """用户取消下载。"""
        self._worker = None
        self._set_busy(False)
        self._progress.setVisible(False)
        self._status.setText(i18n.t("voice.setup.cancelled"))

    # -- 其他按钮 ---------------------------------------------------------
    def _on_settings_clicked(self) -> None:
        """在本对话框内打开语音设置；保存后同步配置并刷新状态。"""
        dialog = SpeechSettingsDialog(self, self._speech_cfg, self._theme)
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            new_cfg = dialog.result_settings() if accepted else None
        finally:
            dialog.deleteLater()
        if not accepted or not isinstance(new_cfg, dict):
            return
        self._speech_cfg = new_cfg
        self.settings_changed.emit(copy.deepcopy(new_cfg))
        st = local_speech.status(self.local_settings())
        if st["ready"]:
            self._mark_ready()
        else:
            self._installed = False
            self._refresh_state()


# ---------------------------------------------------------------------------
# 语音输入设置对话框
# ---------------------------------------------------------------------------
class SpeechSettingsDialog(_SpeechDialogBase):
    """语音输入设置：麦克风检测 / 本地离线模型管理 / 朗读声音 / 首选引擎 / 云端引擎。

    Args:
        parent: 父窗口。
        speech_cfg: ``config.json`` 的 ``speech`` 配置段。
        theme: 界面风格名。
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        speech_cfg: Optional[Dict[str, Any]] = None,
        theme: str = themes.DEFAULT_THEME,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle(i18n.t("voice.settings.title"))
        self.setModal(True)
        self.setMinimumWidth(680)
        self._theme = themes.normalize(theme)
        source = copy.deepcopy(speech_cfg) if isinstance(speech_cfg, dict) else {}
        self._speech: Dict[str, Any] = {
            "engine": str(source.get("engine", "auto") or "auto"),
            "local": dict(source.get("local")) if isinstance(source.get("local"), dict) else {},
            "openai": dict(source.get("openai")) if isinstance(source.get("openai"), dict) else {},
            "custom_engines": list(source.get("custom_engines")) if isinstance(source.get("custom_engines"), list) else [],
            "tts": dict(source.get("tts")) if isinstance(source.get("tts"), dict) else {},
        }
        self._result: Optional[Dict[str, Any]] = None
        self._worker: Optional[_InstallWorker] = None
        self._build_ui()
        self.setStyleSheet(themes.dialog_qss(self._theme))
        self._load_values()
        self._refresh_mic()
        self._refresh_local()

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建各分组：麦克风 / 本地模型 / 首选引擎 / 云端引擎 / 底部按钮。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(8)

        self._title = QLabel(i18n.t("voice.settings.title"), self)
        self._title.setObjectName("dialogTitle")
        root.addWidget(self._title)

        self._desc = QLabel(i18n.t("voice.settings.desc"), self)
        self._desc.setObjectName("dialogDesc")
        self._desc.setWordWrap(True)
        root.addWidget(self._desc)

        # 麦克风
        mic_title = QLabel(i18n.t("voice.settings.mic_section"), self)
        mic_title.setObjectName("fieldLabel")
        root.addWidget(mic_title)
        mic_row = QHBoxLayout()
        mic_row.setSpacing(8)
        self._mic_label = QLabel("", self)
        self._mic_label.setObjectName("dialogDesc")
        self._mic_label.setWordWrap(True)
        mic_row.addWidget(self._mic_label, 1)
        self._mic_btn = QPushButton(i18n.t("voice.setup.mic_recheck"), self)
        self._mic_btn.setObjectName("dialogButton")
        self._mic_btn.setAutoDefault(False)
        self._mic_btn.clicked.connect(self._refresh_mic)
        mic_row.addWidget(self._mic_btn)
        root.addLayout(mic_row)

        # 本地离线语音
        local_title = QLabel(i18n.t("voice.settings.local_section"), self)
        local_title.setObjectName("fieldLabel")
        root.addWidget(local_title)
        self._local_status = QLabel("", self)
        self._local_status.setObjectName("dialogDesc")
        self._local_status.setWordWrap(True)
        root.addWidget(self._local_status)
        local_row = QHBoxLayout()
        local_row.setSpacing(8)
        self._local_enabled = QCheckBox(i18n.t("voice.settings.local_enable"), self)
        local_row.addWidget(self._local_enabled)
        local_row.addStretch(1)
        self._dl_btn = QPushButton(i18n.t("voice.settings.local_download"), self)
        self._dl_btn.setObjectName("dialogButton")
        self._dl_btn.setAutoDefault(False)
        self._dl_btn.clicked.connect(self._on_download_clicked)
        local_row.addWidget(self._dl_btn)
        self._cancel_dl_btn = QPushButton(i18n.t("voice.setup.cancel"), self)
        self._cancel_dl_btn.setObjectName("dialogButton")
        self._cancel_dl_btn.setAutoDefault(False)
        self._cancel_dl_btn.setVisible(False)
        self._cancel_dl_btn.clicked.connect(self._on_cancel_clicked)
        local_row.addWidget(self._cancel_dl_btn)
        self._rm_btn = QPushButton(i18n.t("voice.settings.local_remove"), self)
        self._rm_btn.setObjectName("dialogButton")
        self._rm_btn.setAutoDefault(False)
        self._rm_btn.clicked.connect(self._on_remove_clicked)
        local_row.addWidget(self._rm_btn)
        self._open_btn = QPushButton(i18n.t("voice.setup.open_dir"), self)
        self._open_btn.setObjectName("dialogButton")
        self._open_btn.setAutoDefault(False)
        self._open_btn.clicked.connect(self._on_open_dir)
        local_row.addWidget(self._open_btn)
        root.addLayout(local_row)

        self._dl_progress = QProgressBar(self)
        self._dl_progress.setRange(0, _PROGRESS_MAX)
        self._dl_progress.setValue(0)
        self._dl_progress.setTextVisible(False)
        self._dl_progress.setFixedHeight(10)
        self._dl_progress.setVisible(False)
        root.addWidget(self._dl_progress)

        self._dl_status = QLabel("", self)
        self._dl_status.setObjectName("engineStatus")
        self._dl_status.setWordWrap(True)
        root.addWidget(self._dl_status)

        # 翻译朗读（离线语音合成）
        tts_title = QLabel(i18n.t("voice.tts.section"), self)
        tts_title.setObjectName("fieldLabel")
        root.addWidget(tts_title)
        self._tts_status = QLabel("", self)
        self._tts_status.setObjectName("dialogDesc")
        self._tts_status.setWordWrap(True)
        root.addWidget(self._tts_status)
        tts_row = QHBoxLayout()
        tts_row.setSpacing(8)
        self._tts_enabled = QCheckBox(i18n.t("voice.tts.enable"), self)
        tts_row.addWidget(self._tts_enabled)
        tts_voice_label = QLabel(i18n.t("voice.tts.voice"), self)
        tts_voice_label.setObjectName("fieldLabel")
        tts_row.addWidget(tts_voice_label)
        self._voice_combo = QComboBox(self)
        self._voice_combo.addItem(i18n.t("voice.tts.voice_female"), "female")
        self._voice_combo.addItem(i18n.t("voice.tts.voice_male"), "male")
        tts_row.addWidget(self._voice_combo)
        tts_row.addStretch(1)
        root.addLayout(tts_row)

        # 首选语音引擎
        engine_title = QLabel(i18n.t("voice.settings.engine_section"), self)
        engine_title.setObjectName("fieldLabel")
        root.addWidget(engine_title)
        self._engine_combo = QComboBox(self)
        self._engine_combo.setObjectName("engineCombo")
        root.addWidget(self._engine_combo)
        engine_note = QLabel(i18n.t("voice.settings.engine_note"), self)
        engine_note.setObjectName("dialogDesc")
        engine_note.setWordWrap(True)
        root.addWidget(engine_note)

        # 云端 / 自建引擎
        cloud_title = QLabel(i18n.t("voice.settings.cloud_section"), self)
        cloud_title.setObjectName("fieldLabel")
        root.addWidget(cloud_title)
        form_host = QWidget(self)
        form = QFormLayout(form_host)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._cloud_form = form
        self._fields: Dict[str, QLineEdit] = {}

        def _add_field(name: str, label_key: str, placeholder: str = "", password: bool = False) -> QLineEdit:
            label = QLabel(i18n.t(label_key), form_host)
            label.setObjectName("fieldLabel")
            edit = QLineEdit(form_host)
            edit.setObjectName("engineInput")
            edit.setPlaceholderText(placeholder)
            if password:
                edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._fields[name] = edit
            form.addRow(label, edit)
            return edit

        _add_field("base_url", "voice.settings.field.base_url", "https://api.openai.com/v1")
        _add_field("api_key", "voice.settings.field.api_key", "sk-…", password=True)
        _add_field("model", "voice.settings.field.model", "whisper-1")
        _add_field("language", "voice.settings.field.language", "zh / en / …")
        _add_field("max_seconds", "voice.settings.field.max_seconds", "60")
        _add_field("timeout", "voice.settings.field.timeout", "60")
        root.addWidget(form_host)

        self._error = QLabel("", self)
        self._error.setObjectName("errorLabel")
        self._error.setWordWrap(True)
        root.addWidget(self._error)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addStretch(1)
        self._cancel_btn = QPushButton(i18n.t("voice.settings.cancel"), self)
        self._cancel_btn.setObjectName("dialogButton")
        self._cancel_btn.setAutoDefault(False)
        self._cancel_btn.clicked.connect(self.reject)
        bottom.addWidget(self._cancel_btn)
        self._save_btn = QPushButton(i18n.t("voice.settings.save"), self)
        self._save_btn.setObjectName("primaryButton")
        self._save_btn.setDefault(True)
        self._save_btn.clicked.connect(self._on_save_clicked)
        bottom.addWidget(self._save_btn)
        root.addLayout(bottom)

    # -- 载入 / 刷新 ------------------------------------------------------
    def _load_values(self) -> None:
        """把配置值填入表单与引擎下拉框。"""
        local = self._speech["local"]
        self._local_enabled.setChecked(bool(local.get("enabled", True)))
        openai = self._speech["openai"]
        self._fields["base_url"].setText(str(openai.get("base_url", "https://api.openai.com/v1") or ""))
        self._fields["api_key"].setText(str(openai.get("api_key", "") or ""))
        self._fields["model"].setText(str(openai.get("model", "whisper-1") or ""))
        self._fields["language"].setText(str(openai.get("language", "") or ""))
        self._fields["max_seconds"].setText(str(openai.get("max_seconds", 60) or 60))
        self._fields["timeout"].setText(str(openai.get("timeout", 60) or 60))

        self._engine_combo.clear()
        self._engine_combo.addItem(i18n.t("voice.settings.engine_auto"), "auto")
        self._engine_combo.addItem(speech.speech_engine_label("local"), "local")
        self._engine_combo.addItem(speech.speech_engine_label("openai"), "openai")
        for spec in self._speech["custom_engines"]:
            if not isinstance(spec, dict):
                continue
            key = str(spec.get("key", "") or "").strip()
            if not key or self._engine_combo.findData(key) >= 0:
                continue
            label = str(spec.get("name", "") or key)
            self._engine_combo.addItem(label, key)
        engine = str(self._speech.get("engine", "auto") or "auto")
        index = self._engine_combo.findData(engine)
        self._engine_combo.setCurrentIndex(index if index >= 0 else 0)

        tts = self._speech["tts"]
        self._tts_enabled.setChecked(bool(tts.get("enabled", True)))
        voice = "male" if str(tts.get("voice", "female") or "").strip().lower() == "male" else "female"
        voice_index = self._voice_combo.findData(voice)
        self._voice_combo.setCurrentIndex(voice_index if voice_index >= 0 else 0)

    def _local_settings(self) -> Dict[str, Any]:
        """当前表单对应的 ``speech.local`` 配置（保留未在界面编辑的键）。"""
        local = dict(self._speech["local"])
        local["enabled"] = bool(self._local_enabled.isChecked())
        return local

    def _current_local_settings(self) -> Dict[str, Any]:
        return self._local_settings()

    def _refresh_local(self) -> None:
        """刷新本地模型 / 朗读模型状态文案与删除按钮可用性。"""
        st = local_speech.status(self._local_settings())
        if st["ready"]:
            self._local_status.setText(
                i18n.t(
                    "voice.settings.local_ready",
                    version=st["version"],
                    size=local_speech.format_size(local_speech.MODEL_SIZE),
                )
            )
        else:
            self._local_status.setText(
                i18n.t(
                    "voice.settings.local_missing",
                    size=local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE),
                )
            )
        if st.get("tts_ready"):
            self._tts_status.setText(i18n.t("voice.tts.ready", model=local_speech.TTS_MODEL_NAME))
        else:
            self._tts_status.setText(
                i18n.t(
                    "voice.tts.missing",
                    size=local_speech.format_size(local_speech.TTS_ARCHIVE_SIZE),
                )
            )
        self._rm_btn.setEnabled(bool(st["runtime_ready"] or st["model_ready"] or st.get("tts_ready")))

    def _set_downloading(self, busy: bool) -> None:
        """切换下载中 / 空闲的控件状态。"""
        self._dl_btn.setEnabled(not busy)
        if busy:
            self._rm_btn.setEnabled(False)
        self._save_btn.setEnabled(not busy)
        self._cancel_btn.setEnabled(not busy)
        self._cancel_dl_btn.setVisible(busy)
        self._cancel_dl_btn.setEnabled(busy)
        self._dl_progress.setVisible(busy)
        if not busy:
            self._refresh_local()

    # -- 本地模型下载 / 删除 ----------------------------------------------
    def _on_download_clicked(self) -> None:
        """下载 / 重新安装本地语音运行时与模型。"""
        if self._worker is not None and self._worker.isRunning():
            return
        local = self._local_settings()
        st = local_speech.status(local)
        try:
            os.makedirs(st["models_root"], exist_ok=True)
        except OSError as exc:
            self._error.setText(i18n.t("voice.setup.err_mkdir", error=exc))
            return
        self._error.setText("")
        self._dl_status.setText("")
        installer = local_speech.SpeechAssetsInstaller(local, include_tts=True)
        worker = _InstallWorker(installer, self)
        worker.progressed.connect(self._on_progress)
        worker.succeeded.connect(self._on_download_ok)
        worker.failed.connect(self._on_download_failed)
        worker.cancelled.connect(self._on_download_cancelled)
        self._worker = worker
        self._dl_progress.setValue(0)
        self._set_downloading(True)
        pending = st["download_size"] + st.get("tts_download_size", 0)
        self._dl_status.setText(i18n.t("voice.settings.downloading", file="", done="0 B", total=local_speech.format_size(pending), speed="0 B"))
        worker.start()

    def _on_progress(self, payload: dict) -> None:
        """下载进度 → 进度条与状态文案。"""
        _apply_progress(self._dl_progress, self._dl_status, "voice.settings", payload)

    def _on_download_ok(self, _result: dict) -> None:
        """下载并校验完成。"""
        self._worker = None
        self._set_downloading(False)
        self._dl_progress.setValue(_PROGRESS_MAX)
        self._dl_status.setText(i18n.t("voice.settings.done"))
        self._local_enabled.setChecked(True)

    def _on_download_failed(self, message: str) -> None:
        """下载失败：展示原因并允许重试。"""
        self._worker = None
        self._set_downloading(False)
        self._dl_progress.setVisible(False)
        self._error.setText(message)

    def _on_download_cancelled(self) -> None:
        """取消下载。"""
        self._worker = None
        self._set_downloading(False)
        self._dl_progress.setVisible(False)
        self._dl_status.setText(i18n.t("voice.setup.cancelled"))

    def _on_remove_clicked(self) -> None:
        """删除模型（先确认）。"""
        self.remove_model(confirm=True)

    def remove_model(self, confirm: bool = True) -> bool:
        """删除已下载的本地模型与运行时。

        Args:
            confirm: 是否弹出确认框（测试可传 False）。

        Returns:
            实际删除返回 True。
        """
        if confirm:
            answer = QMessageBox.question(
                self,
                i18n.t("voice.settings.local_remove_title"),
                i18n.t(
                    "voice.settings.local_remove_confirm",
                    size=local_speech.format_size(local_speech.MODEL_SIZE),
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return False
        local_speech.remove_local_assets(self._local_settings(), runtime=True)
        self._dl_status.setText(i18n.t("voice.settings.local_removed"))
        self._refresh_local()
        return True

    # -- 保存 -------------------------------------------------------------
    def result_settings(self) -> Dict[str, Any]:
        """保存后的 ``speech`` 配置段（未保存时返回空字典）。"""
        return copy.deepcopy(self._result) if isinstance(self._result, dict) else {}

    def save(self) -> bool:
        """校验并生成新的 ``speech`` 配置段；失败时在错误栏给出原因。"""
        max_raw = self._fields["max_seconds"].text().strip()
        timeout_raw = self._fields["timeout"].text().strip()
        try:
            max_seconds = int(float(max_raw))
        except ValueError:
            max_seconds = -1
        try:
            timeout = float(timeout_raw)
        except ValueError:
            timeout = -1.0
        if not (speech.MIN_MAX_SECONDS <= max_seconds <= speech.MAX_MAX_SECONDS) or not (5.0 <= timeout <= 600.0):
            self._error.setText(i18n.t("voice.settings.err_seconds"))
            return False
        self._error.setText("")

        local = self._local_settings()
        openai = dict(self._speech["openai"])
        openai.update(
            {
                "base_url": self._fields["base_url"].text().strip(),
                "api_key": self._fields["api_key"].text().strip(),
                "model": self._fields["model"].text().strip(),
                "language": self._fields["language"].text().strip(),
                "max_seconds": max_seconds,
                "timeout": int(timeout) if float(timeout).is_integer() else timeout,
            }
        )
        engine = str(self._engine_combo.currentData() or "auto")
        if engine not in ("auto", "local", "openai") and self._engine_combo.findData(engine) < 0:
            engine = "auto"
        tts = dict(self._speech["tts"])
        tts["enabled"] = bool(self._tts_enabled.isChecked())
        tts["voice"] = "male" if str(self._voice_combo.currentData() or "female") == "male" else "female"
        self._result = {
            "engine": engine,
            "local": local,
            "openai": openai,
            "custom_engines": copy.deepcopy(self._speech["custom_engines"]),
            "tts": tts,
        }
        return True

    def _on_save_clicked(self) -> None:
        """「保存」按钮：校验通过后接受对话框。"""
        if self.save():
            self.accept()
