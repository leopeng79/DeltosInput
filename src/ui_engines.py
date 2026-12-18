"""自定义翻译引擎管理对话框（PySide6 实现）。

入口：浮窗标题栏引擎下拉框底部「＋ 自定义翻译引擎…」与主菜单「翻译引擎 ▸ 自定义翻译引擎…」。

功能：
- 列表管理多个自定义引擎（添加 / 复制 / 删除）；
- 从常见服务模板一键添加（DeepL Free、LibreTranslate、Ollama、OpenAI 兼容、
  Google Gemini、Groq、Microsoft Translator、Google Cloud Translation 等）；
- 表单编辑：key / 显示名称 / 接口类型 / URL / API Key / 模型 / 超时 / 语言代码映射，
  以及 generic 类型的 method / headers / body / response_path 模板；
- 「测试连接」用当前表单配置真实翻译一句（en → zh-CN）并显示结果或报错；
- 保存后由主程序写入 config.json 的 ``custom_engines`` 并热刷新引擎注册表。
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

import engines
import i18n
import themes

#: 表单字段顺序（也是隐藏 / 显示控制用的 key 列表）
_TYPE_FIELDS: Dict[str, Tuple[str, ...]] = {
    "libretranslate": ("url", "api_key", "timeout", "lang_map"),
    "deepl": ("url", "api_key", "timeout", "lang_map"),
    "openai": ("url", "api_key", "model", "timeout", "lang_map"),
    "generic": ("url", "api_key", "timeout", "method", "headers", "body", "response_path", "lang_map"),
}

#: 所有可能出现的表单字段
_ALL_FIELDS: Tuple[str, ...] = (
    "key",
    "name",
    "type",
    "url",
    "api_key",
    "model",
    "timeout",
    "lang_map",
    "method",
    "headers",
    "body",
    "response_path",
)

#: 测试连接用的样例句（en → zh-CN）
_TEST_TEXT = "Hello, how are you today?"


def _to_json_text(value: Any) -> str:
    """把 dict / list 等配置值格式化为紧凑 JSON 文本（None → 空串）。"""
    if value is None or value == "":
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def _parse_json_object(raw: str, field_name: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """解析 JSON 对象文本；空串返回 ``(None, "")``，失败返回 ``(None, 错误信息)``。"""
    text = (raw or "").strip()
    if not text:
        return None, ""
    try:
        value = json.loads(text)
    except ValueError as exc:
        return None, i18n.t("engine.custom.err_json", field=field_name, error=str(exc))
    if not isinstance(value, dict):
        return None, i18n.t("engine.custom.err_body_object", field=field_name)
    return value, ""


def _parse_json_any(raw: str, field_name: str) -> Tuple[Any, str, bool]:
    """解析任意 JSON 文本；返回 ``(值, 错误信息, 是否有效)``，空串视为有效且值为 None。"""
    text = (raw or "").strip()
    if not text:
        return None, "", True
    try:
        return json.loads(text), "", True
    except ValueError as exc:
        return None, i18n.t("engine.custom.err_json", field=field_name, error=str(exc)), False


def validate_spec(
    spec: Dict[str, Any], existing_keys: Optional[List[str]] = None, builtin_keys: Optional[Tuple[str, ...]] = None
) -> Tuple[Optional[Dict[str, Any]], str]:
    """校验并规范化单条自定义引擎配置。

    Args:
        spec: 表单收集的原始字典（可含 ``lang_map_raw`` / ``headers_raw`` / ``body_raw`` 文本）。
        existing_keys: 其他自定义引擎已占用的 key（用于查重）。
        builtin_keys: 内置引擎 key（不得占用），默认取 :data:`engines.BUILTIN_ENGINE_KEYS`。

    Returns:
        ``(规范化后的配置, "")``；校验失败返回 ``(None, 错误信息)``。
    """
    builtin = set(builtin_keys if builtin_keys is not None else engines.BUILTIN_ENGINE_KEYS)
    key = str(spec.get("key") or "").strip().lower()
    if not engines.is_valid_custom_key(key):
        return None, i18n.t("engine.custom.err_key_format")
    if key in builtin or key == "auto":
        return None, i18n.t("engine.custom.err_key_builtin", key=key)
    if existing_keys and key in [k.lower() for k in existing_keys]:
        return None, i18n.t("engine.custom.err_key_dup", key=key)

    name = str(spec.get("name") or "").strip()
    if not name:
        return None, i18n.t("engine.custom.err_name")

    kind = str(spec.get("type") or "openai").strip().lower()
    if kind not in engines.CUSTOM_ENGINE_TYPES:
        kind = "generic"

    url = str(spec.get("url") or "").strip()
    if kind != "deepl":
        if not url:
            return None, i18n.t("engine.custom.err_url")
        if not (url.lower().startswith("http://") or url.lower().startswith("https://")):
            return None, i18n.t("engine.custom.err_url_scheme")
    elif url and not (url.lower().startswith("http://") or url.lower().startswith("https://")):
        return None, i18n.t("engine.custom.err_url_scheme")

    api_key = str(spec.get("api_key") or "").strip()
    model = str(spec.get("model") or "").strip()
    if kind == "openai" and not model:
        return None, i18n.t("engine.custom.err_model")

    raw_timeout = spec.get("timeout", 8)
    try:
        timeout = float(raw_timeout if raw_timeout not in (None, "") else 8)
    except (TypeError, ValueError):
        return None, i18n.t("engine.custom.err_timeout")
    if not (1.0 <= timeout <= 60.0):
        return None, i18n.t("engine.custom.err_timeout")

    lang_map: Dict[str, Any] = {}
    if "lang_map_raw" in spec:
        parsed, error = _parse_json_object(str(spec.get("lang_map_raw") or ""), i18n.t("engine.custom.field.lang_map"))
        if error:
            return None, error
        lang_map = parsed or {}
    elif isinstance(spec.get("lang_map"), dict):
        lang_map = dict(spec["lang_map"])

    clean: Dict[str, Any] = {
        "key": key,
        "name": name,
        "type": kind,
        "timeout": timeout,
    }
    if url:
        clean["url"] = url
    if api_key:
        clean["api_key"] = api_key
    if model:
        clean["model"] = model
    if lang_map:
        clean["lang_map"] = {str(k): str(v) for k, v in lang_map.items()}

    if kind == "generic":
        method = str(spec.get("method") or "POST").strip().upper()
        clean["method"] = method if method in ("GET", "POST") else "POST"
        headers_raw = spec.get("headers_raw", _to_json_text(spec.get("headers")))
        headers, error = _parse_json_object(str(headers_raw or ""), i18n.t("engine.custom.field.headers"))
        if error:
            return None, error
        if headers:
            clean["headers"] = {str(k): str(v) for k, v in headers.items()}
        body_raw = spec.get("body_raw")
        if body_raw is None:
            body_value: Any = spec.get("body")
        else:
            body_value, error, ok = _parse_json_any(str(body_raw or ""), i18n.t("engine.custom.field.body"))
            if not ok:
                return None, error
        if body_value not in (None, "", {}, []):
            clean["body"] = body_value
        response_path = str(spec.get("response_path") or "").strip()
        if response_path:
            clean["response_path"] = response_path

    return clean, ""


class _TestBridge(QObject):
    """把后台「测试连接」结果投递回主线程。"""

    done = Signal(bool, str)


class _TestTask(QRunnable):
    """在线程池里执行一次真实翻译测试。"""

    def __init__(self, bridge: _TestBridge, spec: Dict[str, Any], kind: str) -> None:
        super().__init__()
        self._bridge = bridge
        self._spec = spec
        self._kind = kind

    def run(self) -> None:  # noqa: D401 - QRunnable 接口
        started = time.monotonic()
        try:
            engine = engines.CustomEngine(self._spec, self._kind)
            text = engine.translate(_TEST_TEXT, "en", "zh-CN")
            elapsed = time.monotonic() - started
            self._bridge.done.emit(True, i18n.t("engine.custom.test_ok", text=text, seconds=elapsed))
        except Exception as exc:  # noqa: BLE001 - 任何失败都显示在测试结果里
            self._bridge.done.emit(False, i18n.t("engine.custom.test_fail", error=str(exc) or exc.__class__.__name__))


class EngineManagerDialog(QDialog):
    """自定义翻译引擎管理对话框。

    Args:
        parent: 父窗口。
        specs: 当前 ``config.json`` 的 ``custom_engines`` 列表。
        theme: 界面风格名（决定配色）。
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        specs: Optional[List[Dict[str, Any]]] = None,
        theme: str = themes.DEFAULT_THEME,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("settingsDialog")
        self.setWindowTitle(i18n.t("engine.custom.title"))
        self.setModal(True)
        self.setMinimumSize(820, 640)
        self._theme = themes.normalize(theme)
        self._specs: List[Dict[str, Any]] = [dict(s) for s in (specs or []) if isinstance(s, dict)]
        self._result: List[Dict[str, Any]] = []
        self._loading = False
        self._current_row = -1
        self._testing = False
        self._test_bridge = _TestBridge(self)
        self._test_bridge.done.connect(self._on_test_done)
        self._build_ui()
        self.setStyleSheet(themes.dialog_qss(self._theme))
        self._refresh_list(0 if self._specs else -1)

    # -- 构建 -------------------------------------------------------------
    def _build_ui(self) -> None:
        """搭建标题 / 说明 / 模板栏 / 左列表 + 右表单 / 底部按钮。"""
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(10)

        self._title = QLabel(i18n.t("engine.custom.title"), self)
        self._title.setObjectName("dialogTitle")
        root.addWidget(self._title)

        self._desc = QLabel(i18n.t("engine.custom.desc"), self)
        self._desc.setObjectName("dialogDesc")
        self._desc.setWordWrap(True)
        root.addWidget(self._desc)

        # 模板栏：选模板 → 添加
        tpl_row = QHBoxLayout()
        tpl_row.setSpacing(8)
        self._tpl_combo = QComboBox(self)
        self._tpl_combo.setObjectName("engineCombo")
        self._tpl_combo.addItem(i18n.t("engine.custom.template_placeholder"), "")
        for preset in engines.CUSTOM_ENGINE_PRESETS:
            self._tpl_combo.addItem(str(preset.get("label") or preset.get("id")), str(preset.get("id")))
        self._tpl_combo.setMinimumWidth(260)
        tpl_row.addWidget(self._tpl_combo)
        self._tpl_btn = QPushButton(i18n.t("engine.custom.template"), self)
        self._tpl_btn.setObjectName("dialogButton")
        self._tpl_btn.setAutoDefault(False)
        self._tpl_btn.clicked.connect(self._add_from_template)
        tpl_row.addWidget(self._tpl_btn)
        self._tpl_note = QLabel(i18n.t("engine.custom.template_note"), self)
        self._tpl_note.setObjectName("dialogDesc")
        tpl_row.addWidget(self._tpl_note)
        tpl_row.addStretch(1)
        root.addLayout(tpl_row)

        body = QHBoxLayout()
        body.setSpacing(12)

        # 左：已添加的引擎列表 + 操作按钮
        left = QVBoxLayout()
        left.setSpacing(6)
        self._list_title = QLabel(i18n.t("engine.custom.list_title"), self)
        self._list_title.setObjectName("fieldLabel")
        left.addWidget(self._list_title)
        self._list = QListWidget(self)
        self._list.setObjectName("engineList")
        self._list.setFixedWidth(220)
        self._list.setWordWrap(True)
        self._list.currentRowChanged.connect(self._on_row_changed)
        left.addWidget(self._list, 1)
        list_btns = QHBoxLayout()
        list_btns.setSpacing(6)
        self._add_btn = QPushButton(i18n.t("engine.custom.add"), self)
        self._add_btn.setObjectName("dialogButton")
        self._add_btn.setAutoDefault(False)
        self._add_btn.clicked.connect(self._add_blank)
        self._dup_btn = QPushButton(i18n.t("engine.custom.duplicate"), self)
        self._dup_btn.setObjectName("dialogButton")
        self._dup_btn.setAutoDefault(False)
        self._dup_btn.clicked.connect(self._duplicate_current)
        self._remove_btn = QPushButton(i18n.t("engine.custom.remove"), self)
        self._remove_btn.setObjectName("dialogButton")
        self._remove_btn.setAutoDefault(False)
        self._remove_btn.clicked.connect(self._remove_current)
        for button in (self._add_btn, self._dup_btn, self._remove_btn):
            list_btns.addWidget(button)
        left.addLayout(list_btns)
        body.addLayout(left)

        # 右：表单（放进滚动区，窗口较矮时可滚动）
        form_host = QWidget(self)
        form = QFormLayout(form_host)
        form.setContentsMargins(0, 0, 4, 0)
        form.setSpacing(8)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._form = form
        self._labels: Dict[str, QLabel] = {}
        self._fields: Dict[str, QWidget] = {}

        def _add_row(name: str, label_key: str, widget: QWidget) -> None:
            label = QLabel(i18n.t(label_key), form_host)
            label.setObjectName("fieldLabel")
            self._labels[name] = label
            self._fields[name] = widget
            form.addRow(label, widget)

        self._key_edit = QLineEdit(form_host)
        self._key_edit.setObjectName("engineInput")
        self._key_edit.setPlaceholderText(i18n.t("engine.custom.field.key_placeholder"))
        _add_row("key", "engine.custom.field.key", self._key_edit)

        self._name_edit = QLineEdit(form_host)
        self._name_edit.setObjectName("engineInput")
        self._name_edit.setPlaceholderText(i18n.t("engine.custom.field.name_placeholder"))
        _add_row("name", "engine.custom.field.name", self._name_edit)

        self._type_combo = QComboBox(form_host)
        self._type_combo.setObjectName("engineCombo")
        for kind in engines.CUSTOM_ENGINE_TYPES:
            self._type_combo.addItem(i18n.t("engine.custom.type.%s" % kind), kind)
        self._type_combo.currentIndexChanged.connect(self._on_type_changed)
        _add_row("type", "engine.custom.field.type", self._type_combo)

        self._url_edit = QLineEdit(form_host)
        self._url_edit.setObjectName("engineInput")
        self._url_edit.setPlaceholderText(i18n.t("engine.custom.field.url_placeholder"))
        _add_row("url", "engine.custom.field.url", self._url_edit)

        self._key_api_edit = QLineEdit(form_host)
        self._key_api_edit.setObjectName("engineInput")
        self._key_api_edit.setPlaceholderText(i18n.t("engine.custom.field.api_key_placeholder"))
        self._key_api_edit.setEchoMode(QLineEdit.EchoMode.Password)
        _add_row("api_key", "engine.custom.field.api_key", self._key_api_edit)

        self._model_edit = QLineEdit(form_host)
        self._model_edit.setObjectName("engineInput")
        self._model_edit.setPlaceholderText(i18n.t("engine.custom.field.model_placeholder"))
        _add_row("model", "engine.custom.field.model", self._model_edit)

        self._timeout_edit = QLineEdit(form_host)
        self._timeout_edit.setObjectName("engineInput")
        self._timeout_edit.setPlaceholderText("8")
        _add_row("timeout", "engine.custom.field.timeout", self._timeout_edit)

        self._method_combo = QComboBox(form_host)
        self._method_combo.setObjectName("engineCombo")
        self._method_combo.addItem("POST", "POST")
        self._method_combo.addItem("GET", "GET")
        _add_row("method", "engine.custom.field.method", self._method_combo)

        self._headers_edit = QLineEdit(form_host)
        self._headers_edit.setObjectName("engineInput")
        self._headers_edit.setPlaceholderText(i18n.t("engine.custom.field.headers_placeholder"))
        _add_row("headers", "engine.custom.field.headers", self._headers_edit)

        self._body_edit = QPlainTextEdit(form_host)
        self._body_edit.setObjectName("engineInput")
        self._body_edit.setPlaceholderText(i18n.t("engine.custom.field.body_placeholder"))
        self._body_edit.setFixedHeight(76)
        _add_row("body", "engine.custom.field.body", self._body_edit)

        self._path_edit = QLineEdit(form_host)
        self._path_edit.setObjectName("engineInput")
        self._path_edit.setPlaceholderText(i18n.t("engine.custom.field.response_path_placeholder"))
        _add_row("response_path", "engine.custom.field.response_path", self._path_edit)

        self._langmap_edit = QLineEdit(form_host)
        self._langmap_edit.setObjectName("engineInput")
        self._langmap_edit.setPlaceholderText(i18n.t("engine.custom.field.lang_map_placeholder"))
        _add_row("lang_map", "engine.custom.field.lang_map", self._langmap_edit)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(form_host)
        body.addWidget(scroll, 1)
        root.addLayout(body, 1)

        # 类型说明 + 测试结果
        self._hint = QLabel("", self)
        self._hint.setObjectName("dialogDesc")
        self._hint.setWordWrap(True)
        root.addWidget(self._hint)

        test_row = QHBoxLayout()
        test_row.setSpacing(10)
        self._test_btn = QPushButton(i18n.t("engine.custom.test"), self)
        self._test_btn.setObjectName("dialogButton")
        self._test_btn.setAutoDefault(False)
        self._test_btn.clicked.connect(self._on_test_clicked)
        test_row.addWidget(self._test_btn)
        self._status = QLabel("", self)
        self._status.setObjectName("engineStatus")
        self._status.setWordWrap(True)
        test_row.addWidget(self._status, 1)
        root.addLayout(test_row)

        # 底部按钮
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        self._error = QLabel("", self)
        self._error.setObjectName("errorLabel")
        self._error.setWordWrap(True)
        bottom.addWidget(self._error, 1)
        self._cancel_btn = QPushButton(i18n.t("engine.custom.cancel"), self)
        self._cancel_btn.setObjectName("dialogButton")
        self._cancel_btn.setAutoDefault(False)
        self._cancel_btn.clicked.connect(self.reject)
        self._save_btn = QPushButton(i18n.t("engine.custom.save"), self)
        self._save_btn.setObjectName("primaryButton")
        self._save_btn.setDefault(True)
        self._save_btn.clicked.connect(self._on_save_clicked)
        bottom.addWidget(self._cancel_btn)
        bottom.addWidget(self._save_btn)
        root.addLayout(bottom)

    # -- 对外接口 ---------------------------------------------------------
    def specs(self) -> List[Dict[str, Any]]:
        """保存成功后的自定义引擎配置列表（未保存时为空列表）。"""
        return [dict(item) for item in self._result]

    def selected_key(self) -> str:
        """保存后应选中的引擎 key（最后一个被选中的条目）。"""
        if 0 <= self._current_row < len(self._result):
            return str(self._result[self._current_row].get("key") or "")
        return str(self._result[0].get("key") or "") if self._result else ""

    def select_row(self, row: int) -> None:
        """选中列表第 row 行（供测试与外部调用）。"""
        if 0 <= row < self._list.count():
            self._list.setCurrentRow(row)

    def set_field(self, name: str, value: str) -> None:
        """设置表单字段值（测试用；类型字段传 kind 字符串）。"""
        if name == "type":
            index = self._type_combo.findData(value)
            if index >= 0:
                self._type_combo.setCurrentIndex(index)
            return
        if name == "method":
            index = self._method_combo.findData(value)
            if index >= 0:
                self._method_combo.setCurrentIndex(index)
            return
        if name == "body":
            self._body_edit.setPlainText(value)
            return
        widget = self._fields.get(name)
        if isinstance(widget, QLineEdit):
            widget.setText(value)

    def add_spec(self, spec: Dict[str, Any]) -> int:
        """直接追加一条配置到列表并选中（测试用），返回行号。"""
        self._flush_current()
        self._specs.append(dict(spec))
        self._refresh_list(len(self._specs) - 1)
        return len(self._specs) - 1

    def save(self) -> bool:
        """校验全部配置并保存到内存结果（等同点击「保存」但不关闭窗口，测试用）。"""
        return self._validate_all()

    # -- 列表操作 ---------------------------------------------------------
    def _refresh_list(self, select_row: int) -> None:
        """重建左侧列表并选中指定行。"""
        self._loading = True
        try:
            self._list.clear()
            for spec in self._specs:
                label = "%s\n%s" % (
                    str(spec.get("name") or spec.get("key") or "?"),
                    str(spec.get("key") or ""),
                )
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, spec)
                self._list.addItem(item)
            if self._specs:
                row = select_row if 0 <= select_row < len(self._specs) else 0
                self._list.setCurrentRow(row)
            else:
                self._current_row = -1
                self._set_form_enabled(False)
                self._clear_form()
                self._set_status(i18n.t("engine.custom.list_empty"), False)
        finally:
            self._loading = False
        if self._specs:
            row = self._list.currentRow()
            self._load_row(row)
        self._update_buttons()

    def _update_buttons(self) -> None:
        """按当前是否有选中项刷新删除 / 复制按钮可用状态。"""
        has = 0 <= self._current_row < len(self._specs)
        self._remove_btn.setEnabled(has)
        self._dup_btn.setEnabled(has)
        self._test_btn.setEnabled(has and not self._testing)

    def _set_form_enabled(self, enabled: bool) -> None:
        """启用 / 禁用右侧表单全部字段。"""
        for widget in self._fields.values():
            widget.setEnabled(enabled)

    def _clear_form(self) -> None:
        """清空表单控件。"""
        for name, widget in self._fields.items():
            if isinstance(widget, QLineEdit):
                widget.setText("")
            elif isinstance(widget, QPlainTextEdit):
                widget.setPlainText("")
            elif isinstance(widget, QComboBox):
                widget.setCurrentIndex(0)
        self._hint.setText("")

    def _load_row(self, row: int) -> None:
        """把第 row 条配置载入右侧表单。"""
        if not (0 <= row < len(self._specs)):
            return
        spec = self._specs[row]
        self._current_row = row
        self._loading = True
        try:
            self._set_form_enabled(True)
            self._key_edit.setText(str(spec.get("key") or ""))
            self._name_edit.setText(str(spec.get("name") or ""))
            kind = str(spec.get("type") or "openai").strip().lower()
            index = self._type_combo.findData(kind)
            self._type_combo.setCurrentIndex(index if index >= 0 else 0)
            self._url_edit.setText(str(spec.get("url") or spec.get("base_url") or ""))
            self._key_api_edit.setText(str(spec.get("api_key") or ""))
            self._model_edit.setText(str(spec.get("model") or ""))
            timeout = spec.get("timeout", 8)
            self._timeout_edit.setText(str(timeout if timeout not in (None, "") else 8))
            method = str(spec.get("method") or "POST").upper()
            m_index = self._method_combo.findData(method)
            self._method_combo.setCurrentIndex(m_index if m_index >= 0 else 0)
            self._headers_edit.setText(_to_json_text(spec.get("headers")))
            self._body_edit.setPlainText(_to_json_text(spec.get("body")))
            self._path_edit.setText(str(spec.get("response_path") or ""))
            self._langmap_edit.setText(_to_json_text(spec.get("lang_map")))
        finally:
            self._loading = False
        self._apply_type_visibility()
        self._set_status("", False)

    def _collect_form(self) -> Dict[str, Any]:
        """读取表单当前值，生成原始 spec 字典（含 *_raw 文本字段）。"""
        kind = str(self._type_combo.currentData() or "generic")
        spec: Dict[str, Any] = {
            "key": self._key_edit.text().strip().lower(),
            "name": self._name_edit.text().strip(),
            "type": kind,
            "url": self._url_edit.text().strip(),
            "api_key": self._key_api_edit.text().strip(),
            "model": self._model_edit.text().strip(),
            "timeout": self._timeout_edit.text().strip(),
            "method": str(self._method_combo.currentData() or "POST"),
            "headers_raw": self._headers_edit.text().strip(),
            "body_raw": self._body_edit.toPlainText().strip(),
            "response_path": self._path_edit.text().strip(),
            "lang_map_raw": self._langmap_edit.text().strip(),
        }
        return spec

    def _flush_current(self) -> None:
        """把当前表单内容写回 ``self._specs`` 当前条目（切换行 / 新增 / 保存前调用）。"""
        if self._loading or not (0 <= self._current_row < len(self._specs)):
            return
        self._specs[self._current_row] = self._collect_form()

    def _on_row_changed(self, row: int) -> None:
        """列表选中行变化：先保存上一行表单，再载入新行。"""
        if self._loading:
            return
        if row == self._current_row:
            return
        self._flush_current()
        if row < 0:
            self._current_row = -1
            return
        self._load_row(row)
        self._update_buttons()

    def _on_type_changed(self, _index: int) -> None:
        """接口类型切换：显示对应字段并刷新说明。"""
        if self._loading:
            return
        self._apply_type_visibility()

    def _apply_type_visibility(self) -> None:
        """按当前接口类型显示 / 隐藏表单行与说明文字。"""
        kind = str(self._type_combo.currentData() or "generic")
        visible = set(_TYPE_FIELDS.get(kind, _TYPE_FIELDS["generic"])) | {"key", "name", "type"}
        for name in _ALL_FIELDS:
            show = name in visible
            label = self._labels.get(name)
            widget = self._fields.get(name)
            if label is not None:
                label.setVisible(show)
            if widget is not None:
                widget.setVisible(show)
        self._hint.setText(i18n.t("engine.custom.hint.%s" % kind))

    def _unique_key(self, base: str) -> str:
        """生成不与内置 / 已有条目冲突的 key。"""
        used = set(engines.BUILTIN_ENGINE_KEYS) | {"auto"}
        used |= {str(s.get("key") or "").lower() for s in self._specs}
        candidate = base
        index = 2
        while candidate in used or not engines.is_valid_custom_key(candidate):
            suffix = "_%d" % index
            candidate = (base[: 32 - len(suffix)] + suffix) if base else "engine_%d" % index
            index += 1
        return candidate

    def _add_blank(self) -> None:
        """「添加」：追加一条空白 OpenAI 兼容配置。"""
        self._flush_current()
        spec = {
            "key": self._unique_key("my_engine"),
            "name": "My Engine",
            "type": "openai",
            "url": "https://api.openai.com/v1",
            "api_key": "",
            "model": "gpt-4o-mini",
            "timeout": 15,
        }
        self._specs.append(spec)
        self._refresh_list(len(self._specs) - 1)
        self._name_edit.setFocus()
        self._name_edit.selectAll()

    def _add_from_template(self) -> None:
        """「从模板添加」：按所选模板追加一条已预填的配置。"""
        preset_id = str(self._tpl_combo.currentData() or "")
        if not preset_id:
            self._set_status(i18n.t("engine.custom.err_template"), True)
            return
        preset = next((p for p in engines.CUSTOM_ENGINE_PRESETS if p.get("id") == preset_id), None)
        if preset is None:
            return
        self._flush_current()
        spec = {k: v for k, v in preset.items() if k not in ("id", "label", "description")}
        spec["key"] = self._unique_key(str(spec.get("key") or "custom"))
        if isinstance(spec.get("headers"), dict):
            spec["headers"] = dict(spec["headers"])
        if isinstance(spec.get("body"), (dict, list)):
            spec["body"] = json.loads(json.dumps(spec["body"]))
        if isinstance(spec.get("lang_map"), dict):
            spec["lang_map"] = dict(spec["lang_map"])
        self._specs.append(spec)
        self._refresh_list(len(self._specs) - 1)
        self._tpl_combo.setCurrentIndex(0)
        # 模板通常只需要补 API Key：有密钥字段时直接聚焦
        if spec.get("api_key") == "" and self._key_api_edit.isVisible():
            self._key_api_edit.setFocus()
        self._set_status("", False)

    def _duplicate_current(self) -> None:
        """「复制」：复制当前选中的配置并以新 key 追加。"""
        self._flush_current()
        if not (0 <= self._current_row < len(self._specs)):
            return
        spec = dict(self._specs[self._current_row])
        base_key = str(spec.get("key") or "engine")
        spec["key"] = self._unique_key(base_key + "_copy")
        spec["name"] = "%s (copy)" % str(spec.get("name") or base_key)
        self._specs.append(spec)
        self._refresh_list(len(self._specs) - 1)

    def _remove_current(self) -> None:
        """「删除」：删除当前选中的配置。"""
        if not (0 <= self._current_row < len(self._specs)):
            return
        row = self._current_row
        self._flush_current()
        del self._specs[row]
        self._refresh_list(min(row, len(self._specs) - 1))

    # -- 校验 / 测试 / 保存 ------------------------------------------------
    def _set_status(self, text: str, error: bool) -> None:
        """更新测试结果 / 提示标签。"""
        self._status.setText(text)
        self._status.setStyleSheet("color: %s;" % themes.status_color(self._theme, bool(error)))

    def _finalize_current(self) -> Tuple[Optional[Dict[str, Any]], str]:
        """校验当前表单（用于测试连接）。"""
        self._flush_current()
        if not (0 <= self._current_row < len(self._specs)):
            return None, i18n.t("engine.custom.list_empty")
        spec = self._specs[self._current_row]
        others = [
            str(s.get("key") or "")
            for idx, s in enumerate(self._specs)
            if idx != self._current_row
        ]
        return validate_spec(spec, existing_keys=others)

    def _on_test_clicked(self) -> None:
        """「测试连接」：校验当前表单并在后台线程真实翻译一句。"""
        if self._testing:
            return
        self._error.setText("")
        spec, error = self._finalize_current()
        if spec is None:
            self._set_status(error, True)
            return
        self._testing = True
        self._test_btn.setEnabled(False)
        self._test_btn.setText(i18n.t("engine.custom.testing"))
        self._set_status(i18n.t("engine.custom.testing"), False)
        QThreadPool.globalInstance().start(
            _TestTask(self._test_bridge, spec, str(spec.get("type") or "generic"))
        )

    def _on_test_done(self, ok: bool, message: str) -> None:
        """主线程：显示测试结果。"""
        self._testing = False
        self._test_btn.setEnabled(True)
        self._test_btn.setText(i18n.t("engine.custom.test"))
        self._set_status(message, not ok)

    def _validate_all(self) -> bool:
        """校验全部条目；失败时选中出错行并显示错误，返回 False。"""
        self._flush_current()
        finalized: List[Dict[str, Any]] = []
        seen: List[str] = []
        for index, raw in enumerate(self._specs):
            spec, error = validate_spec(raw, existing_keys=seen)
            if spec is None:
                self._error.setText(error)
                self._list.setCurrentRow(index)
                self._set_status(error, True)
                return False
            seen.append(spec["key"])
            finalized.append(spec)
        self._result = finalized
        self._error.setText("")
        return True

    def _on_save_clicked(self) -> None:
        """「保存」：校验通过后关闭对话框并接受。"""
        if self._validate_all():
            self.accept()

    def reject(self) -> None:  # noqa: D401 - 覆盖 QDialog
        """取消 / 关闭对话框。"""
        self._testing = False
        super().reject()
