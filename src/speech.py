"""语音模块：麦克风录音 + 语音识别 + 翻译朗读（纯 Python，不依赖 Qt）。

- 录音：Windows winmm ``waveIn``（ctypes）以 16 kHz / 16-bit / 单声道 PCM 录制，
  结束后封装为内存 WAV 字节（绿色免安装，不引入额外依赖）。
- 识别：两种后端——
  1. 本地离线：``local_speech`` 内置 sherpa-onnx 运行时 + Whisper small 多语言量化模型
     （``speech.local``；模型由首次使用下载器获取或离线包内置，免网络、免 API Key）；
  2. 云端 / 自建：OpenAI 兼容的 ``/audio/transcriptions`` 接口（multipart 上传 WAV），
     支持 ``config.json`` 的 ``speech.openai``（OpenAI / Groq / SiliconFlow / 本地
     whisper 服务等）与 ``speech.custom_engines``（自定义第三方语音引擎：
     ``type = openai`` 或 ``generic`` 通用 HTTP 接口）。
- 朗读：本地离线 Kokoro 语音合成（``local_speech.synthesize``）+ Windows ``PlaySoundW``
  播放（``synthesize_speech`` / ``play_wav``），供即时翻译弹窗的小喇叭按钮使用。
- 每个语音引擎可配置 ``max_seconds``（最长录音秒数）与 ``language``（识别语言提示，
  空 = 自动），即「输入语音的时间长短由引擎决定」：录音达到引擎上限会自动结束并识别。
"""

from __future__ import annotations

import ctypes
import io
import re
import threading
import time
import wave
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests

import engines
import i18n
import local_speech

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
#: 默认录音参数：16 kHz / 16-bit / 单声道（语音识别最常用格式）
SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2

#: 单个语音引擎允许的最长录音秒数范围
MIN_MAX_SECONDS = 5
MAX_MAX_SECONDS = 300
DEFAULT_MAX_SECONDS = 60
DEFAULT_TIMEOUT = 60.0

#: 应用语言代码 -> 语音识别接口的语言代码（ISO 639-1；zh-CN / zh-TW 均为 zh）
SPEECH_LANGUAGE_CODES: Dict[str, str] = {
    "zh-CN": "zh",
    "zh-TW": "zh",
    "en": "en",
    "ja": "ja",
    "ko": "ko",
    "ms": "ms",
    "fil": "tl",
    "th": "th",
    "id": "id",
    "vi": "vi",
    "fr": "fr",
    "de": "de",
    "es": "es",
    "pt": "pt",
    "ar": "ar",
    "hi": "hi",
    "tr": "tr",
    "bn": "bn",
}

#: 内置语音引擎 key（自定义语音引擎不得占用）
BUILTIN_SPEECH_KEYS = ("local", "openai")
#: 自定义语音引擎 key 规则：小写字母开头，仅含小写字母 / 数字 / 下划线，2~32 位
_CUSTOM_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
#: 自定义语音引擎支持的类型
CUSTOM_SPEECH_TYPES = ("openai", "generic")

#: 通用 HTTP 语音引擎的默认表单字段名与响应路径
DEFAULT_FILE_FIELD = "file"
DEFAULT_RESPONSE_PATH = "text"


class SpeechError(Exception):
    """语音输入相关错误（录音失败 / 识别失败 / 未配置引擎）。"""


@dataclass
class SpeechResult:
    """一次成功的语音识别结果。

    Attributes:
        text: 识别出的文本。
        engine_key: 实际成功的语音引擎 key。
        engine_label: 语音引擎显示名。
        elapsed_ms: 识别耗时（毫秒）。
    """

    text: str = ""
    engine_key: str = ""
    engine_label: str = ""
    elapsed_ms: float = 0.0


def language_for(code: str) -> str:
    """把应用语言代码转换为语音识别接口使用的语言代码。

    Args:
        code: 应用层语言代码，例如 ``zh-CN`` / ``en``。

    Returns:
        ISO 639-1 语言代码（如 ``zh`` / ``en``）；未知代码原样返回（空串表示自动）。
    """
    text = str(code or "").strip()
    if not text:
        return ""
    return SPEECH_LANGUAGE_CODES.get(text, text)


# ---------------------------------------------------------------------------
# 语音引擎
# ---------------------------------------------------------------------------
def _speech_session() -> requests.Session:
    """返回语音识别请求用的 Session（不读取系统代理，避免本机代理干扰）。"""
    session = requests.Session()
    session.trust_env = False
    return session


def _is_local_url(url: str) -> bool:
    """判断 URL 是否指向本机（本机服务通常不需要 API Key）。"""
    lowered = url.lower()
    return "://127.0.0.1" in lowered or "://localhost" in lowered or "://[::1]" in lowered


def _transcriptions_url(base_url: str) -> str:
    """把 OpenAI 兼容接口地址补全为 ``.../audio/transcriptions``（已带则原样返回）。"""
    base = str(base_url or "").rstrip("/")
    if base.endswith("/audio/transcriptions"):
        return base
    return base + "/audio/transcriptions"


def _openai_audio_request(
    headers: Dict[str, str], api_key: str, model: str, language: str
) -> Dict[str, str]:
    """构造 OpenAI 兼容转写请求的鉴权头与表单字段（就地补 Authorization 头）。"""
    if api_key and "Authorization" not in headers:
        headers["Authorization"] = "Bearer " + api_key
    data: Dict[str, str] = {"model": model, "response_format": "json"}
    if language:
        data["language"] = language
    return data


class BaseSpeechEngine:
    """语音识别引擎基类。"""

    key: str = "base"
    label: str = "语音识别"
    max_seconds: int = DEFAULT_MAX_SECONDS
    language: str = ""
    timeout: float = DEFAULT_TIMEOUT

    def available(self) -> bool:
        """该引擎当前是否可用（已配置）。"""
        return True

    def transcribe(self, wav: bytes, language: str = "") -> str:
        """识别一段 WAV 音频中的语音。

        Args:
            wav: 完整 WAV 文件字节（16 kHz / 16-bit / 单声道）。
            language: 识别语言提示（ISO 639-1），空串表示自动检测。

        Returns:
            识别出的文本。

        Raises:
            SpeechError: 请求失败、响应异常或结果为空。
        """
        raise NotImplementedError


class OpenAISpeechEngine(BaseSpeechEngine):
    """OpenAI 兼容的语音转写引擎（``POST {base_url}/audio/transcriptions``）。"""

    key = "openai"

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.base_url = "https://api.openai.com/v1"
        self.api_key = ""
        self.model = "whisper-1"
        self.language = ""
        self.max_seconds = DEFAULT_MAX_SECONDS
        self.timeout = DEFAULT_TIMEOUT
        self.label = i18n.t("voice.engine.openai")
        self.apply_settings(settings)

    def apply_settings(self, settings: Optional[Dict[str, Any]]) -> None:
        """应用配置字典（缺失字段保留默认值）。

        Args:
            settings: ``config.json`` 的 ``speech.openai`` 段。
        """
        source = settings if isinstance(settings, dict) else {}
        self.base_url = str(source.get("base_url", "https://api.openai.com/v1") or "").strip()
        self.api_key = str(source.get("api_key", "") or "").strip()
        self.model = str(source.get("model", "whisper-1") or "").strip()
        self.language = str(source.get("language", "") or "").strip()
        self.max_seconds = _clamp_seconds(source.get("max_seconds", DEFAULT_MAX_SECONDS))
        self.timeout = _clamp_timeout(source.get("timeout", DEFAULT_TIMEOUT))
        self.label = i18n.t("voice.engine.openai")

    def available(self) -> bool:
        """配置了 base_url 与 model，且填写了 api_key 或指向本机服务时可用。"""
        if not self.base_url or not self.model:
            return False
        return bool(self.api_key) or _is_local_url(self.base_url)

    def endpoint(self) -> str:
        """返回语音转写接口地址。"""
        return _transcriptions_url(self.base_url)

    def transcribe(self, wav: bytes, language: str = "") -> str:
        """上传 WAV 到 ``/audio/transcriptions`` 并返回识别文本。"""
        if not self.available():
            raise SpeechError(i18n.t("voice.err.unavailable"))
        headers: Dict[str, str] = {}
        lang = (language or self.language or "").strip()
        data = _openai_audio_request(headers, self.api_key, self.model, lang)
        return _post_audio(self.endpoint(), headers, data, wav, DEFAULT_FILE_FIELD, self.timeout)


class LocalSpeechEngine(BaseSpeechEngine):
    """本地离线语音引擎（sherpa-onnx + Whisper base 多语言量化模型）。

    配置段 ``config.json → speech.local``：
    - ``enabled``（默认 True）：是否启用本地引擎（模型就绪时可用）；
    - ``models_dir``（默认空 = ``<程序目录>/models``）；
    - ``language``（默认空 = 跟随当前源语言 / 自动检测）；
    - ``max_seconds``（默认 60，5~300）；
    - ``threads``（默认 0 = ``min(4, CPU 核数)``）；
    - ``mirror``（可选镜像前缀，例如 ``https://ghproxy.net/``）。
    """

    key = "local"

    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.enabled = True
        self.models_dir = ""
        self.language = ""
        self.max_seconds = DEFAULT_MAX_SECONDS
        self.threads = 0
        self.mirror = ""
        self.label = i18n.t("voice.engine.local")
        self.apply_settings(settings)

    def apply_settings(self, settings: Optional[Dict[str, Any]]) -> None:
        """应用 ``speech.local`` 配置段（缺失字段保留默认值）。"""
        source = settings if isinstance(settings, dict) else {}
        self.enabled = bool(source.get("enabled", True))
        self.models_dir = str(source.get("models_dir", "") or "").strip()
        self.language = str(source.get("language", "") or "").strip()
        self.max_seconds = _clamp_seconds(source.get("max_seconds", DEFAULT_MAX_SECONDS))
        try:
            self.threads = int(source.get("threads", 0) or 0)
        except (TypeError, ValueError):
            self.threads = 0
        self.mirror = str(source.get("mirror", "") or "").strip()
        self.label = i18n.t("voice.engine.local")

    def local_settings(self) -> Dict[str, Any]:
        """返回传给 :mod:`local_speech` 的配置字典。"""
        return {
            "enabled": self.enabled,
            "models_dir": self.models_dir,
            "language": self.language,
            "max_seconds": self.max_seconds,
            "threads": self.threads,
            "mirror": self.mirror,
        }

    def available(self) -> bool:
        """启用且运行时与模型文件都已就绪时可用。"""
        if not self.enabled:
            return False
        try:
            return bool(local_speech.status(self.local_settings()).get("ready"))
        except Exception:  # noqa: BLE001 - 状态检查失败按不可用处理
            return False

    def transcribe(self, wav: bytes, language: str = "") -> str:
        """离线识别 WAV 音频（不访问网络）。"""
        if not self.available():
            raise SpeechError(i18n.t("voice.err.unavailable"))
        lang = (language or self.language or "").strip()
        try:
            return local_speech.transcribe(wav, lang, self.local_settings())
        except local_speech.LocalSpeechError as exc:
            raise SpeechError(str(exc)) from exc


class CustomSpeechEngine(BaseSpeechEngine):
    """用户在 ``config.json → speech.custom_engines`` 里自定义的语音引擎。

    支持两种类型：
    - ``openai``：任意 OpenAI 兼容的 ``/audio/transcriptions``（自动拼接路径）；
    - ``generic``：通用 HTTP JSON 接口（自定义 url / headers / 文件字段 / 附加表单字段 /
      响应路径），适合自建 FunASR、whisper.cpp server 等。
    """

    def __init__(self, spec: Dict[str, Any]) -> None:
        self.key = str(spec.get("key", "") or "").strip()
        self.label = str(spec.get("name", "") or self.key).strip()
        self.type = str(spec.get("type", "openai") or "openai").strip().lower()
        self.url = str(spec.get("url", "") or "").strip()
        self.api_key = str(spec.get("api_key", "") or "").strip()
        self.model = str(spec.get("model", "") or "").strip()
        self.language = str(spec.get("language", "") or "").strip()
        self.max_seconds = _clamp_seconds(spec.get("max_seconds", DEFAULT_MAX_SECONDS))
        self.timeout = _clamp_timeout(spec.get("timeout", DEFAULT_TIMEOUT))
        raw_headers = spec.get("headers")
        self.headers: Dict[str, str] = (
            {str(k): str(v) for k, v in raw_headers.items()} if isinstance(raw_headers, dict) else {}
        )
        self.file_field = str(spec.get("file_field", DEFAULT_FILE_FIELD) or DEFAULT_FILE_FIELD)
        raw_fields = spec.get("fields")
        self.fields: Dict[str, str] = (
            {str(k): str(v) for k, v in raw_fields.items()} if isinstance(raw_fields, dict) else {}
        )
        self.response_path = str(spec.get("response_path", DEFAULT_RESPONSE_PATH) or DEFAULT_RESPONSE_PATH)

    def available(self) -> bool:
        """配置了 URL，且（openai 类型需 model，或填了 api_key / 本机地址）时可用。"""
        if not self.url:
            return False
        if self.type == "openai":
            if not self.model:
                return False
            return bool(self.api_key) or _is_local_url(self.url)
        return True

    def endpoint(self) -> str:
        """返回实际请求地址（openai 类型自动补 ``/audio/transcriptions``）。"""
        if self.type != "openai":
            return self.url
        return _transcriptions_url(self.url)

    def transcribe(self, wav: bytes, language: str = "") -> str:
        """按引擎类型上传 WAV 并解析识别文本。"""
        if not self.available():
            raise SpeechError(i18n.t("voice.err.unavailable"))
        headers = dict(self.headers)
        if self.type == "openai":
            lang = (language or self.language or "").strip()
            data = _openai_audio_request(headers, self.api_key, self.model, lang)
            return _post_audio(self.endpoint(), headers, data, wav, DEFAULT_FILE_FIELD, self.timeout)
        # generic：按配置的表单字段与响应路径
        data: Dict[str, str] = {}
        for key, value in self.fields.items():
            data[key] = value.replace("{language}", (language or self.language or "").strip())
        return _post_audio(
            self.endpoint(),
            headers,
            data,
            wav,
            self.file_field or DEFAULT_FILE_FIELD,
            self.timeout,
            response_path=self.response_path or DEFAULT_RESPONSE_PATH,
        )


def _clamp_seconds(value: Any) -> int:
    """把 max_seconds 规范化为 ``MIN_MAX_SECONDS..MAX_MAX_SECONDS`` 的整数。"""
    try:
        seconds = int(float(value))
    except (TypeError, ValueError):
        seconds = DEFAULT_MAX_SECONDS
    return max(MIN_MAX_SECONDS, min(MAX_MAX_SECONDS, seconds))


def _clamp_timeout(value: Any) -> float:
    """把超时时间规范化为 5~600 秒。"""
    try:
        timeout = float(value)
    except (TypeError, ValueError):
        timeout = DEFAULT_TIMEOUT
    return max(5.0, min(600.0, timeout))


def _post_audio(
    url: str,
    headers: Dict[str, str],
    data: Dict[str, str],
    wav: bytes,
    file_field: str,
    timeout: float,
    response_path: str = DEFAULT_RESPONSE_PATH,
) -> str:
    """向语音识别接口 multipart 上传 WAV 并解析文本。

    Args:
        url: 接口地址。
        headers: 请求头。
        data: 附加表单字段。
        wav: WAV 文件字节。
        file_field: 文件字段名（通常 ``file``）。
        timeout: 超时秒数。
        response_path: 响应 JSON 中文本字段的点分路径。

    Returns:
        识别文本（已去除首尾空白）。

    Raises:
        SpeechError: 网络异常、HTTP 非 2xx、响应无法解析或文本为空。
    """
    files = {file_field: ("speech.wav", wav, "audio/wav")}
    try:
        response = _speech_session().post(
            url, headers=headers, data=data, files=files, timeout=timeout
        )
    except requests.Timeout as exc:
        raise SpeechError(i18n.t("voice.err.timeout")) from exc
    except requests.RequestException as exc:
        raise SpeechError(i18n.t("voice.err.request") + ": %s" % exc) from exc
    if response.status_code < 200 or response.status_code >= 300:
        detail = (response.text or "").strip().replace("\n", " ")[:160]
        raise SpeechError(i18n.t("voice.err.http", status=response.status_code) + (": " + detail if detail else ""))
    text = ""
    try:
        payload = response.json()
    except ValueError:
        # 部分自建服务直接返回纯文本
        text = (response.text or "").strip()
    else:
        value = engines.pick_path(payload, response_path)
        if value is None and isinstance(payload, dict):
            value = payload.get("text")
        text = str(value or "").strip()
    if not text:
        raise SpeechError(i18n.t("voice.err.empty"))
    return text


# ---------------------------------------------------------------------------
# 语音引擎注册表（由 main.py 启动时按 config.json 注入）
# ---------------------------------------------------------------------------
#: 语音引擎注册表：key -> 引擎实例（保持插入顺序即自动模式的尝试顺序）
SPEECH_ENGINES: Dict[str, BaseSpeechEngine] = {"local": LocalSpeechEngine(), "openai": OpenAISpeechEngine()}

#: 当前配置里的首选语音引擎（auto / openai / 自定义 key）
_PREFERRED_ENGINE: str = "auto"


def configure_speech(settings: Optional[Dict[str, Any]] = None) -> List[str]:
    """按 ``config.json → speech`` 重新配置语音引擎注册表。

    Args:
        settings: ``speech`` 配置段：``{"engine": "auto", "openai": {...}, "custom_engines": [...]}``。

    Returns:
        被忽略的自定义引擎说明列表（合法时为空列表）。
    """
    global _PREFERRED_ENGINE
    source = settings if isinstance(settings, dict) else {}
    warnings: List[str] = []
    registry: Dict[str, BaseSpeechEngine] = {}
    local_settings = source.get("local") if isinstance(source.get("local"), dict) else {}
    registry["local"] = LocalSpeechEngine(local_settings)
    openai_engine = OpenAISpeechEngine(source.get("openai") if isinstance(source.get("openai"), dict) else {})
    registry["openai"] = openai_engine

    custom = source.get("custom_engines")
    if isinstance(custom, list):
        for index, spec in enumerate(custom):
            if not isinstance(spec, dict):
                warnings.append("custom_engines[%d]: 配置项必须是对象" % index)
                continue
            key = str(spec.get("key", "") or "").strip()
            if not _CUSTOM_KEY_RE.match(key):
                warnings.append("custom_engines[%d]: key %r 不合法（小写字母开头，仅含小写字母/数字/下划线，2~32 位）" % (index, key))
                continue
            if key in BUILTIN_SPEECH_KEYS:
                warnings.append("custom_engines[%d]: key %r 与内置语音引擎重名" % (index, key))
                continue
            if key in registry:
                warnings.append("custom_engines[%d]: key %r 重复" % (index, key))
                continue
            engine_type = str(spec.get("type", "openai") or "openai").strip().lower()
            if engine_type not in CUSTOM_SPEECH_TYPES:
                warnings.append("custom_engines[%d]: 不支持的 type %r（可选 %s）" % (index, engine_type, " / ".join(CUSTOM_SPEECH_TYPES)))
                continue
            url = str(spec.get("url", "") or "").strip()
            if not url.lower().startswith(("http://", "https://")):
                warnings.append("custom_engines[%d]: url 必须以 http:// 或 https:// 开头" % index)
                continue
            if engine_type == "openai" and not str(spec.get("model", "") or "").strip():
                warnings.append("custom_engines[%d]: type=openai 需要填写 model" % index)
                continue
            registry[key] = CustomSpeechEngine(spec)

    SPEECH_ENGINES.clear()
    SPEECH_ENGINES.update(registry)
    preferred = str(source.get("engine", "auto") or "auto").strip()
    _PREFERRED_ENGINE = preferred if preferred in registry else "auto"
    return warnings


def reset_speech_engines() -> None:
    """恢复默认语音引擎配置（测试用）。"""
    configure_speech({})


def speech_engine_label(key: str, fallback: str = "") -> str:
    """返回语音引擎在当前界面语言下的显示名。

    Args:
        key: 语音引擎 key。
        fallback: 表里没有该 key 时使用的名字。

    Returns:
        显示名。
    """
    if key == "local":
        return i18n.t("voice.engine.local")
    if key == "openai":
        return i18n.t("voice.engine.openai")
    engine = SPEECH_ENGINES.get(key)
    if engine is not None and engine.label:
        return engine.label
    return fallback or key


def _engine_order(preferred: str = "auto") -> List[str]:
    """按首选引擎 + 注册顺序返回可用的语音引擎 key 列表。"""
    order: List[str] = []
    preferred_key = str(preferred or "auto").strip()
    if preferred_key in ("", "auto"):
        preferred_key = _PREFERRED_ENGINE
    if preferred_key and preferred_key != "auto" and preferred_key in SPEECH_ENGINES:
        order.append(preferred_key)
    for key in SPEECH_ENGINES:
        if key not in order:
            order.append(key)
    return [key for key in order if SPEECH_ENGINES[key].available()]


def available_engines() -> List[str]:
    """返回当前可用的语音引擎 key 列表（按尝试顺序）。"""
    return _engine_order("auto")


def max_record_seconds(preferred: str = "auto") -> int:
    """返回当前首选可用语音引擎允许的最长录音秒数；没有可用引擎时返回 0。

    Args:
        preferred: 首选语音引擎 key，``auto`` 表示自动选择。

    Returns:
        最长录音秒数（5~300）；无可用引擎返回 0。
    """
    order = _engine_order(preferred)
    if not order:
        return 0
    return int(SPEECH_ENGINES[order[0]].max_seconds)


def transcribe(wav: bytes, preferred: str = "auto", language: str = "") -> SpeechResult:
    """识别 WAV 音频中的语音，失败时自动回退到下一个可用语音引擎。

    Args:
        wav: 完整 WAV 文件字节。
        preferred: 首选语音引擎 key，``auto`` 表示自动选择。
        language: 识别语言提示（ISO 639-1），空串表示自动检测。

    Returns:
        识别结果（文本 + 实际成功的引擎 + 耗时）。

    Raises:
        SpeechError: 没有任何可用引擎，或全部引擎均识别失败。
    """
    order = _engine_order(preferred)
    if not order:
        raise SpeechError(i18n.t("voice.err.not_configured"))
    if not wav or len(wav) <= 44:
        raise SpeechError(i18n.t("voice.err.no_audio"))
    last_error: Optional[Exception] = None
    for key in order:
        engine = SPEECH_ENGINES[key]
        started = time.perf_counter()
        try:
            text = engine.transcribe(wav, language)
        except Exception as exc:  # noqa: BLE001 - 逐个引擎回退
            last_error = exc
            continue
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        cleaned = (text or "").strip()
        if not cleaned:
            last_error = SpeechError(i18n.t("voice.err.empty"))
            continue
        return SpeechResult(
            text=cleaned,
            engine_key=key,
            engine_label=speech_engine_label(key, engine.label),
            elapsed_ms=elapsed_ms,
        )
    if isinstance(last_error, SpeechError):
        raise last_error
    raise SpeechError(str(last_error) if last_error else i18n.t("voice.err.empty"))


# ---------------------------------------------------------------------------
# 录音（Windows winmm waveIn，ctypes 实现）
# ---------------------------------------------------------------------------
WAVE_MAPPER = 0xFFFFFFFF
WAVE_FORMAT_PCM = 1
CALLBACK_NULL = 0

_WINMM: Any = None


def _winmm() -> Any:
    """惰性加载 winmm 并声明函数签名（非 Windows 或加载失败抛 SpeechError）。"""
    global _WINMM
    if _WINMM is not None:
        return _WINMM
    if not hasattr(ctypes, "WinDLL"):
        raise SpeechError(i18n.t("voice.err.no_device_platform"))
    lib = ctypes.WinDLL("winmm", use_last_error=True)
    lib.waveInOpen.argtypes = [
        ctypes.POINTER(wintypes.HANDLE),
        wintypes.UINT,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_size_t,
        wintypes.UINT,
    ]
    lib.waveInOpen.restype = wintypes.UINT
    lib.waveInPrepareHeader.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    lib.waveInPrepareHeader.restype = wintypes.UINT
    lib.waveInAddBuffer.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    lib.waveInAddBuffer.restype = wintypes.UINT
    lib.waveInStart.argtypes = [wintypes.HANDLE]
    lib.waveInStart.restype = wintypes.UINT
    lib.waveInStop.argtypes = [wintypes.HANDLE]
    lib.waveInStop.restype = wintypes.UINT
    lib.waveInReset.argtypes = [wintypes.HANDLE]
    lib.waveInReset.restype = wintypes.UINT
    lib.waveInUnprepareHeader.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.UINT]
    lib.waveInUnprepareHeader.restype = wintypes.UINT
    lib.waveInClose.argtypes = [wintypes.HANDLE]
    lib.waveInClose.restype = wintypes.UINT
    lib.waveInGetNumDevs.argtypes = []
    lib.waveInGetNumDevs.restype = wintypes.UINT
    lib.waveInGetDevCapsW.argtypes = [wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    lib.waveInGetDevCapsW.restype = wintypes.UINT
    lib.PlaySoundW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    lib.PlaySoundW.restype = wintypes.BOOL
    _WINMM = lib
    return lib


def _wavein_caps_type() -> Any:
    """构造 WAVEINCAPSW 结构体类型（录音设备名称 / 声道数）。"""

    class WAVEINCAPSW(ctypes.Structure):
        _fields_ = [
            ("wMid", wintypes.WORD),
            ("wPid", wintypes.WORD),
            ("vDriverVersion", wintypes.UINT),
            ("szPname", wintypes.WCHAR * 32),
            ("dwFormats", wintypes.DWORD),
            ("wChannels", wintypes.WORD),
            ("wReserved1", wintypes.WORD),
        ]

    return WAVEINCAPSW


def list_microphones() -> List[str]:
    """列出系统录音设备名称（Windows winmm ``waveInGetDevCapsW``）。

    Returns:
        设备名称列表；非 Windows、无设备或查询失败时返回空列表。
    """
    try:
        lib = _winmm()
        count = int(lib.waveInGetNumDevs())
    except Exception:  # noqa: BLE001 - 检测失败按无设备处理
        return []
    names: List[str] = []
    caps_type = _wavein_caps_type()
    for index in range(max(0, count)):
        caps = caps_type()
        code = lib.waveInGetDevCapsW(index, ctypes.byref(caps), ctypes.sizeof(caps))
        name = (caps.szPname or "").strip() if code == 0 else ""
        names.append(name or ("Microphone %d" % (index + 1)))
    return names


def microphone_count() -> int:
    """返回系统录音设备数量（0 表示未检测到麦克风）。"""
    return len(list_microphones())


def _wave_structs() -> Tuple[Any, Any]:
    """构造 WAVEFORMATEX / WAVEHDR 结构体类型（依赖 ctypes，惰性创建）。"""

    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", wintypes.WORD),
            ("nChannels", wintypes.WORD),
            ("nSamplesPerSec", wintypes.DWORD),
            ("nAvgBytesPerSec", wintypes.DWORD),
            ("nBlockAlign", wintypes.WORD),
            ("wBitsPerSample", wintypes.WORD),
            ("cbSize", wintypes.WORD),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_void_p),
            ("dwBufferLength", wintypes.DWORD),
            ("dwBytesRecorded", wintypes.DWORD),
            ("dwUser", ctypes.c_size_t),
            ("dwFlags", wintypes.DWORD),
            ("dwLoops", wintypes.DWORD),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_size_t),
        ]

    return WAVEFORMATEX, WAVEHDR


def wav_from_pcm(
    pcm: bytes, sample_rate: int = SAMPLE_RATE, channels: int = CHANNELS, sample_width: int = SAMPLE_WIDTH
) -> bytes:
    """把裸 PCM 数据封装为 WAV 文件字节。

    Args:
        pcm: 16-bit 小端 PCM 数据。
        sample_rate: 采样率（Hz）。
        channels: 声道数。
        sample_width: 每个采样的字节数（2 = 16-bit）。

    Returns:
        完整 WAV 文件字节。
    """
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(sample_width)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm)
    return buffer.getvalue()


class AudioRecorder:
    """麦克风录音器：16 kHz / 16-bit / 单声道，结束返回 WAV 字节。

    用法::

        rec = AudioRecorder()
        rec.start(max_seconds=60)
        ...  # 用户说话，期间可调用 rec.elapsed() 显示计时
        wav = rec.stop()      # 结束并取回 WAV；或 rec.cancel() 丢弃

    说明：使用一个按最长秒数预分配的大缓冲，调用 ``waveInStop`` + ``waveInReset``
    后由 ``dwBytesRecorded`` 得知实际录到的字节数，逻辑简单且不依赖回调线程。
    """

    def __init__(self, sample_rate: int = SAMPLE_RATE) -> None:
        self.sample_rate = int(sample_rate)
        self._lock = threading.Lock()
        self._handle: Any = None
        self._header: Any = None
        self._buffer: Any = None
        self._recording: bool = False
        self._started_at: float = 0.0
        self._max_seconds: float = 0.0

    @property
    def is_recording(self) -> bool:
        """当前是否正在录音。"""
        return self._recording

    def start(self, max_seconds: float = DEFAULT_MAX_SECONDS) -> None:
        """打开麦克风开始录音。

        Args:
            max_seconds: 最长录音秒数（缓冲区按此大小分配，1~300）。

        Raises:
            SpeechError: 无法打开麦克风或启动录音。
        """
        with self._lock:
            if self._recording:
                return
            lib = _winmm()
            WAVEFORMATEX, WAVEHDR = _wave_structs()
            seconds = max(1.0, min(float(max_seconds), float(MAX_MAX_SECONDS)))
            fmt = WAVEFORMATEX(
                WAVE_FORMAT_PCM,
                CHANNELS,
                self.sample_rate,
                self.sample_rate * CHANNELS * SAMPLE_WIDTH,
                CHANNELS * SAMPLE_WIDTH,
                SAMPLE_WIDTH * 8,
                0,
            )
            handle = ctypes.c_void_p()
            err = lib.waveInOpen(
                ctypes.byref(handle), WAVE_MAPPER, ctypes.byref(fmt), 0, 0, CALLBACK_NULL
            )
            if err != 0 or not handle.value:
                raise SpeechError(i18n.t("voice.err.device", code=err))
            nbytes = int(self.sample_rate * CHANNELS * SAMPLE_WIDTH * seconds)
            buffer = ctypes.create_string_buffer(nbytes)
            header = WAVEHDR()
            header.lpData = ctypes.cast(buffer, ctypes.c_void_p)
            header.dwBufferLength = nbytes
            header.dwBytesRecorded = 0
            header.dwFlags = 0
            size = ctypes.sizeof(WAVEHDR)
            try:
                code = lib.waveInPrepareHeader(handle, ctypes.byref(header), size)
                if code != 0:
                    raise SpeechError(i18n.t("voice.err.device", code=code))
                code = lib.waveInAddBuffer(handle, ctypes.byref(header), size)
                if code != 0:
                    lib.waveInUnprepareHeader(handle, ctypes.byref(header), size)
                    raise SpeechError(i18n.t("voice.err.device", code=code))
                code = lib.waveInStart(handle)
                if code != 0:
                    lib.waveInReset(handle)
                    lib.waveInUnprepareHeader(handle, ctypes.byref(header), size)
                    raise SpeechError(i18n.t("voice.err.device", code=code))
            except SpeechError:
                lib.waveInClose(handle)
                raise
            self._handle = handle
            self._header = header
            self._buffer = buffer
            self._max_seconds = seconds
            self._started_at = time.monotonic()
            self._recording = True

    def elapsed(self) -> float:
        """已录音的秒数（未在录音时返回 0）。"""
        if not self._recording:
            return 0.0
        return max(0.0, time.monotonic() - self._started_at)

    def _finish_locked(self, keep: bool) -> bytes:
        """结束录音并释放设备（调用方需持锁）。"""
        if not self._recording:
            return b""
        self._recording = False
        handle, header, buffer = self._handle, self._header, self._buffer
        lib = _winmm()
        pcm = b""
        try:
            lib.waveInStop(handle)
            lib.waveInReset(handle)
            if keep and header is not None and buffer is not None:
                nbytes = int(header.dwBytesRecorded)
                if nbytes > 0:
                    pcm = ctypes.string_at(buffer, nbytes)
            lib.waveInUnprepareHeader(handle, ctypes.byref(header), ctypes.sizeof(header))
        finally:
            lib.waveInClose(handle)
            self._handle = None
            self._header = None
            self._buffer = None
        if not keep or not pcm:
            return b""
        return wav_from_pcm(pcm, self.sample_rate)

    def stop(self) -> bytes:
        """结束录音并返回 WAV 字节；没录到数据时返回空字节。"""
        with self._lock:
            return self._finish_locked(True)

    def cancel(self) -> None:
        """结束录音并丢弃数据。"""
        with self._lock:
            self._finish_locked(False)


# ---------------------------------------------------------------------------
# 翻译朗读（本地离线合成 + winmm 播放）
# ---------------------------------------------------------------------------
#: PlaySoundW 标志：异步播放 + 内存 WAV + 找不到设备时不回退默认声音
_SND_ASYNC = 0x0001
_SND_NODEFAULT = 0x0002
_SND_MEMORY = 0x0004
#: 当前正在播放的 WAV 缓冲区（异步播放期间必须保持引用，避免被回收）
_PLAY_BUFFER: Any = None
_PLAY_LOCK = threading.Lock()


def synthesize_speech(
    text: str,
    lang: str = "",
    voice: str = "female",
    settings: Optional[Dict[str, Any]] = None,
) -> bytes:
    """离线合成朗读语音（本地 Kokoro 模型），返回 WAV 字节。

    Args:
        text: 要朗读的文本。
        lang: 语言代码（``zh-CN`` / ``zh`` / ``en``；空串自动判断）。
        voice: ``female``（女声）或 ``male``（男声）。
        settings: ``speech`` 配置段（读取其中的 ``local`` 子段）。

    Returns:
        16-bit 单声道 WAV 文件字节。

    Raises:
        SpeechError: 文本为空、语言不支持、朗读模型未安装或合成失败。
    """
    source = settings if isinstance(settings, dict) else {}
    local_cfg = source.get("local") if isinstance(source.get("local"), dict) else {}
    try:
        return local_speech.synthesize(text, lang, voice, local_cfg)
    except local_speech.LocalSpeechError as exc:
        raise SpeechError(str(exc)) from exc


def stop_playback() -> None:
    """停止当前正在播放的朗读语音。"""
    global _PLAY_BUFFER
    try:
        _winmm().PlaySoundW(None, None, 0)
    except Exception:  # noqa: BLE001 - 非 Windows / 无音频设备时忽略
        pass
    with _PLAY_LOCK:
        _PLAY_BUFFER = None


def play_wav(wav: bytes) -> None:
    """异步播放一段 WAV 音频（会先停止上一段朗读）。

    Args:
        wav: 完整 WAV 文件字节。

    Raises:
        SpeechError: 非 Windows 平台或系统播放接口调用失败。
    """
    global _PLAY_BUFFER
    if not wav:
        return
    try:
        lib = _winmm()
    except SpeechError as exc:
        raise SpeechError(str(exc)) from exc
    buffer = ctypes.create_string_buffer(wav, len(wav))
    with _PLAY_LOCK:
        lib.PlaySoundW(None, None, 0)
        ok = lib.PlaySoundW(
            ctypes.cast(buffer, ctypes.c_void_p),
            None,
            _SND_MEMORY | _SND_ASYNC | _SND_NODEFAULT,
        )
        if not ok:
            raise SpeechError(i18n.t("voice.tts.err_failed", error="PlaySoundW failed"))
        _PLAY_BUFFER = buffer
