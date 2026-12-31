"""本地离线语音支持：Whisper small 语音识别 + Kokoro 离线朗读（sherpa-onnx 运行时）。

纯 Python 实现，不依赖 Qt，供 speech.py（本地语音引擎 / 朗读）、ui_speech.py
（下载引导 / 语音设置界面）与构建脚本复用。

绿色目录约定（模型跟随程序目录；可用 config ``speech.local.models_dir`` 或环境变量
``DELTOS_MODELS_DIR`` 覆盖）::

    <程序目录>/models/
        runtime/sherpa_onnx/...          sherpa-onnx 运行时（Python 封装 + DLL，首次使用时下载）
        whisper-small/
            small-encoder.int8.onnx      Whisper small 多语言编码器（int8 量化）
            small-decoder.int8.onnx      Whisper small 多语言解码器（int8 量化）
            small-tokens.txt             词表
        kokoro-multi-lang-v1_0/          Kokoro 离线朗读模型（中英文多声线）
            model.onnx / voices.bin / tokens.txt / lexicon-*.txt / *.fst
            dict/ / espeak-ng-data/

轻量安装包首次点麦克风时由 :class:`SpeechAssetsInstaller` 下载上述运行时、识别模型
与朗读模型（约 720 MB，支持断点续传、SHA256 校验、镜像前缀）；离线完整包已内置
``models/``，开箱即用。下载源：
- 运行时：本仓库 GitHub Release 资产 ``DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip``；
- 识别模型：hf-mirror.com（优先，国内直连）与 huggingface.co（回退）上的
  ``csukuangfj/sherpa-onnx-whisper-small``（模型权重遵循上游 Whisper 许可）；
- 朗读模型：``k2-fsa/sherpa-onnx`` Release 的 ``kokoro-multi-lang-v1_0.tar.bz2``
  （Apache-2.0 / 模型权重遵循上游 Kokoro 许可）。
"""

from __future__ import annotations

import hashlib
import importlib
import io
import os
import re
import shutil
import sys
import tarfile
import tempfile
import threading
import time
import wave
import zipfile
from array import array
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

import i18n

# ---------------------------------------------------------------------------
# 常量（与 GitHub发布/build_speech_assets.py 保持一致）
# ---------------------------------------------------------------------------
#: sherpa-onnx 运行时版本
SHERPA_VERSION = "2.0.4"
#: 运行时分发包资产名（解压后为 models/runtime/sherpa_onnx/...）
RUNTIME_ASSET = "DeltosInput-speech-runtime-sherpa-onnx-%s-win64.zip" % SHERPA_VERSION
#: 运行时分发包大小与 SHA256（固定值，下载后校验）
RUNTIME_SIZE = 11874427
RUNTIME_SHA256 = "c94d7382ab16440853cedb85052f57eec3d0d14be2255c4b09bbdf5903beb2f4"
#: 运行时下载地址（GitHub Release，版本号跟随 engines.APP_VERSION）
RUNTIME_BASE_URL = "https://github.com/leopeng79/DeltosInput/releases/download/v%s/%s"

#: 识别模型目录名与上游仓库（Whisper small 多语言 int8 量化，比 base 明显更准）
MODEL_NAME = "whisper-small"
MODEL_REPO = "csukuangfj/sherpa-onnx-whisper-small"
#: 识别模型文件清单：(文件名, 字节数, SHA256)
MODEL_FILES: Tuple[Tuple[str, int, str], ...] = (
    ("small-encoder.int8.onnx", 112442483, "4cbe7b22fa9026b843b60a68640c747de05bafb1a11b57edc0e66c232d9f33a9"),
    ("small-decoder.int8.onnx", 262226114, "acad50b5c782696e91b55914cc5ab4f756f1532f76e22aa6fc615f39fb69a8ee"),
    ("small-tokens.txt", 816730, "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126"),
)
#: 识别模型总大小（字节）
MODEL_SIZE = sum(size for _name, size, _sha in MODEL_FILES)

#: 离线朗读模型（Kokoro v1.0，中英文多声线）：目录名、上游压缩包与校验值
TTS_MODEL_NAME = "kokoro-multi-lang-v1_0"
TTS_ARCHIVE_NAME = "kokoro-multi-lang-v1_0.tar.bz2"
TTS_ARCHIVE_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
    "kokoro-multi-lang-v1_0.tar.bz2"
)
TTS_ARCHIVE_SIZE = 349894751
TTS_ARCHIVE_SHA256 = "554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c"
#: 朗读模型就绪判定：关键文件 (文件名, 字节数)
TTS_REQUIRED_FILES: Tuple[Tuple[str, int], ...] = (
    ("model.onnx", 325560556),
    ("voices.bin", 28200960),
    ("tokens.txt", 687),
    ("lexicon-us-en.txt", 5956885),
    ("lexicon-zh.txt", 2367843),
    ("phone-zh.fst", 88630),
    ("date-zh.fst", 59154),
    ("number-zh.fst", 64482),
)
#: 朗读模型必需的数据子目录
TTS_REQUIRED_DIRS: Tuple[str, ...] = ("dict", "espeak-ng-data")
#: 朗读文本规整规则文件（kaldifst 不支持含中文的路径，加载时复制到 ASCII 临时目录）
TTS_RULE_FILES: Tuple[str, ...] = ("phone-zh.fst", "date-zh.fst", "number-zh.fst")
#: Kokoro 声线 ID：女声 / 男声 × 英文 / 中文（官方 v1.0 声线表）
TTS_VOICES: Dict[str, Dict[str, int]] = {
    "female": {"en": 3, "zh": 47},   # af_heart / zf_xiaoxiao
    "male": {"en": 16, "zh": 50},    # am_michael / zm_yunxi
}
#: 单次合成的最大字符数（超长文本按句子切分后依次合成）
TTS_MAX_CHARS = 600
#: 相邻句子之间的静音时长（秒）
TTS_GAP_SECONDS = 0.15

#: 首次下载总大小（字节）：运行时 + 识别模型 + 朗读模型压缩包
TOTAL_DOWNLOAD_SIZE = RUNTIME_SIZE + MODEL_SIZE + TTS_ARCHIVE_SIZE
#: 识别模型镜像模板（{name} 为文件名）
HF_MIRROR_URL = "https://hf-mirror.com/%s/resolve/main/{name}" % MODEL_REPO
HF_OFFICIAL_URL = "https://huggingface.co/%s/resolve/main/{name}" % MODEL_REPO

#: 采样率（Whisper 固定 16 kHz）
SAMPLE_RATE = 16000
#: Whisper 支持的语言代码（用于 set_option("language_candidates", ...)）
WHISPER_LANGUAGES = frozenset(
    {
        "zh", "en", "ja", "ko", "ms", "tl", "th", "id", "vi",
        "fr", "de", "es", "pt", "ar", "hi", "tr", "bn",
    }
)


class LocalSpeechError(Exception):
    """本地语音相关错误（未安装 / 加载失败 / 解码失败）。"""


class DownloadCancelled(Exception):
    """用户取消了下载。"""


class DownloadError(Exception):
    """下载 / 校验 / 解压失败。"""


# ---------------------------------------------------------------------------
# 路径与就绪状态
# ---------------------------------------------------------------------------
def app_dir() -> str:
    """程序所在目录（打包运行时为 exe 同目录，源码运行时为代码目录）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def models_root(settings: Optional[Dict[str, Any]] = None) -> str:
    """返回模型根目录。

    优先级：环境变量 ``DELTOS_MODELS_DIR`` > ``settings["models_dir"]``（相对路径基于
    程序目录）> ``<程序目录>/models``。

    Args:
        settings: ``config.json`` 的 ``speech.local`` 段。

    Returns:
        模型根目录绝对路径。
    """
    env = os.environ.get("DELTOS_MODELS_DIR", "").strip()
    if env:
        return os.path.abspath(env)
    source = settings if isinstance(settings, dict) else {}
    custom = str(source.get("models_dir", "") or "").strip()
    if custom:
        if os.path.isabs(custom):
            return os.path.abspath(custom)
        return os.path.abspath(os.path.join(app_dir(), custom))
    return os.path.join(app_dir(), "models")


def runtime_dir(root: Optional[str] = None) -> str:
    """运行时目录（其下应有 ``sherpa_onnx/`` 包）。"""
    return os.path.join(root or models_root(), "runtime")


def model_dir(root: Optional[str] = None) -> str:
    """Whisper 模型目录。"""
    return os.path.join(root or models_root(), MODEL_NAME)


def runtime_ready(root: Optional[str] = None) -> bool:
    """运行时是否已就绪（存在 sherpa_onnx 包与关键 DLL / 扩展）。"""
    base = root or models_root()
    pkg = os.path.join(base, "runtime", "sherpa_onnx")
    lib = os.path.join(pkg, "lib")
    if not os.path.isfile(os.path.join(pkg, "__init__.py")):
        return False
    if not os.path.isfile(os.path.join(pkg, "offline_recognizer.py")):
        return False
    try:
        names = os.listdir(lib)
    except OSError:
        return False
    has_pyd = any(n.startswith("_sherpa_onnx") and n.endswith(".pyd") for n in names)
    has_dll = "sherpa-onnx-c-api.dll" in names and "onnxruntime.dll" in names
    return has_pyd and has_dll


def model_ready(root: Optional[str] = None) -> bool:
    """Whisper 模型文件是否齐全（按固定大小判断，快速无哈希开销）。"""
    directory = model_dir(root or models_root())
    for name, size, _sha in MODEL_FILES:
        path = os.path.join(directory, name)
        try:
            if os.path.getsize(path) != size:
                return False
        except OSError:
            return False
    return True


def tts_model_dir(root: Optional[str] = None) -> str:
    """离线朗读模型（Kokoro）目录。"""
    return os.path.join(root or models_root(), TTS_MODEL_NAME)


def tts_ready(root: Optional[str] = None) -> bool:
    """朗读模型是否已就绪（关键文件大小正确且数据目录存在）。"""
    directory = tts_model_dir(root or models_root())
    for name, size in TTS_REQUIRED_FILES:
        try:
            if os.path.getsize(os.path.join(directory, name)) != size:
                return False
        except OSError:
            return False
    for sub in TTS_REQUIRED_DIRS:
        if not os.path.isdir(os.path.join(directory, sub)):
            return False
    return True


def tts_status(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """返回朗读模型的当前状态（不访问网络）。

    Args:
        settings: ``speech.local`` 配置段。

    Returns:
        含 ``ready`` / ``model_dir`` / ``model`` / ``download_size`` / ``total_size`` 的字典。
    """
    root = models_root(settings)
    ready = tts_ready(root)
    return {
        "ready": ready,
        "model_dir": tts_model_dir(root),
        "model": TTS_MODEL_NAME,
        "download_size": 0 if ready else TTS_ARCHIVE_SIZE,
        "total_size": TTS_ARCHIVE_SIZE,
    }


def status(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """返回本地语音资产的当前状态（不访问网络）。

    Args:
        settings: ``speech.local`` 配置段。

    Returns:
        含以下键的字典：``models_root`` / ``runtime_dir`` / ``model_dir`` /
        ``runtime_ready`` / ``model_ready`` / ``ready`` / ``missing`` /
        ``download_size`` / ``total_size`` / ``version`` / ``model`` /
        ``tts_ready`` / ``tts_model_dir`` / ``tts_download_size``。
    """
    root = models_root(settings)
    rt_ok = runtime_ready(root)
    md_ok = model_ready(root)
    tts_ok = tts_ready(root)
    missing: List[str] = []
    pending = 0
    if not rt_ok:
        missing.append("runtime")
        pending += RUNTIME_SIZE
    if not md_ok:
        directory = model_dir(root)
        for name, size, _sha in MODEL_FILES:
            try:
                have = os.path.getsize(os.path.join(directory, name))
            except OSError:
                have = 0
            if have < size:
                missing.append(name)
                pending += size - max(0, have)
    return {
        "models_root": root,
        "runtime_dir": runtime_dir(root),
        "model_dir": model_dir(root),
        "runtime_ready": rt_ok,
        "model_ready": md_ok,
        "ready": rt_ok and md_ok,
        "missing": missing,
        "download_size": pending,
        "total_size": TOTAL_DOWNLOAD_SIZE,
        "version": SHERPA_VERSION,
        "model": MODEL_NAME,
        "tts_ready": tts_ok,
        "tts_model_dir": tts_model_dir(root),
        "tts_download_size": 0 if tts_ok else TTS_ARCHIVE_SIZE,
    }


def format_size(num_bytes: float) -> str:
    """把字节数格式化为人类可读字符串（例如 ``164.5 MB``）。"""
    value = float(num_bytes or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            if unit == "B":
                return "%d B" % int(value)
            return "%.1f %s" % (value, unit)
        value /= 1024.0
    return "%.1f GB" % value


# ---------------------------------------------------------------------------
# 运行时加载与识别
# ---------------------------------------------------------------------------
_LOAD_LOCK = threading.Lock()
_RECOGNIZER_LOCK = threading.Lock()
_TTS_LOCK = threading.Lock()
_LOADED_MODULES: Dict[str, Any] = {}
_DLL_HANDLES: List[Any] = []
_RECOGNIZERS: Dict[Tuple[str, int], Any] = {}
_TTS_ENGINES: Dict[Tuple[str, int], Any] = {}


def clear_cache() -> None:
    """清空已加载的运行时、识别器与朗读引擎缓存（重新安装模型 / 测试用）。"""
    with _LOAD_LOCK:
        _LOADED_MODULES.clear()
    with _RECOGNIZER_LOCK:
        _RECOGNIZERS.clear()
    with _TTS_LOCK:
        _TTS_ENGINES.clear()


def load_sherpa(root: Optional[str] = None) -> Any:
    """加载 sherpa_onnx 模块（优先使用 ``models/runtime`` 内的分发包）。

    Args:
        root: 模型根目录，默认 :func:`models_root`。

    Returns:
        ``sherpa_onnx`` 模块对象。

    Raises:
        LocalSpeechError: 运行时未安装或导入失败。
    """
    base = root or models_root()
    rd = runtime_dir(base)
    with _LOAD_LOCK:
        cached = _LOADED_MODULES.get(rd)
        if cached is not None:
            return cached
        if not runtime_ready(base):
            raise LocalSpeechError(i18n.t("voice.local.err_not_ready"))
        pkg_lib = os.path.join(rd, "sherpa_onnx", "lib")
        if hasattr(os, "add_dll_directory") and os.path.isdir(pkg_lib):
            try:
                _DLL_HANDLES.append(os.add_dll_directory(pkg_lib))
            except OSError:
                pass
        if rd not in sys.path:
            sys.path.insert(0, rd)
        importlib.invalidate_caches()
        try:
            module = importlib.import_module("sherpa_onnx")
        except Exception as exc:  # noqa: BLE001 - 运行时损坏 / 架构不匹配都要给出可读错误
            raise LocalSpeechError(i18n.t("voice.local.err_load", error=exc)) from exc
        _LOADED_MODULES[rd] = module
        return module


def _model_paths(directory: str) -> Tuple[str, str, str]:
    """按文件后缀从当前模型清单推导 ``(encoder, decoder, tokens)`` 绝对路径。"""
    encoder = decoder = tokens = ""
    for name, _size, _sha in MODEL_FILES:
        path = os.path.join(directory, name)
        lowered = name.lower()
        if lowered.endswith("encoder.onnx") or "encoder" in lowered:
            encoder = path
        elif lowered.endswith("decoder.onnx") or "decoder" in lowered:
            decoder = path
        elif lowered.endswith(".txt"):
            tokens = path
    return encoder, decoder, tokens


def _get_recognizer(base: str, threads: int) -> Any:
    """获取（并缓存）Whisper 识别器；使用 language="" 自动检测，按流限制语言。"""
    key = (os.path.normcase(os.path.abspath(base)), int(threads))
    with _RECOGNIZER_LOCK:
        cached = _RECOGNIZERS.get(key)
        if cached is not None:
            return cached
        if not model_ready(base):
            raise LocalSpeechError(i18n.t("voice.local.err_not_ready"))
        sherpa = load_sherpa(base)
        md = model_dir(base)
        encoder, decoder, tokens = _model_paths(md)
        if not (encoder and decoder and tokens):
            raise LocalSpeechError(i18n.t("voice.local.err_not_ready"))
        try:
            recognizer = sherpa.OfflineRecognizer.from_whisper(
                encoder=encoder,
                decoder=decoder,
                tokens=tokens,
                language="",
                task="transcribe",
                num_threads=int(threads),
            )
        except Exception as exc:  # noqa: BLE001
            raise LocalSpeechError(i18n.t("voice.local.err_load", error=exc)) from exc
        _RECOGNIZERS[key] = recognizer
        return recognizer


def _resample(samples: List[float], src_rate: int, dst_rate: int) -> List[float]:
    """线性插值重采样（录音默认 16 kHz，仅外部 WAV 需要）。"""
    if src_rate == dst_rate or not samples:
        return samples
    ratio = dst_rate / float(src_rate)
    out_len = max(1, int(len(samples) * ratio))
    last = len(samples) - 1
    out: List[float] = []
    for i in range(out_len):
        pos = i / ratio
        idx = int(pos)
        frac = pos - idx
        nxt = idx + 1 if idx < last else last
        out.append(samples[idx] * (1.0 - frac) + samples[nxt] * frac)
    return out


def wav_to_samples(wav: bytes) -> Tuple[int, List[float]]:
    """把 16-bit PCM WAV 字节解码为 16 kHz 单声道 float 采样列表（[-1, 1]）。

    Args:
        wav: 完整 WAV 文件字节。

    Returns:
        ``(16000, samples)``。

    Raises:
        LocalSpeechError: WAV 无法解析或位深不是 16-bit。
    """
    try:
        with wave.open(io.BytesIO(wav), "rb") as reader:
            channels = reader.getnchannels()
            width = reader.getsampwidth()
            rate = reader.getframerate()
            frames = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError, ValueError) as exc:
        raise LocalSpeechError(i18n.t("voice.err.no_audio")) from exc
    if width != 2 or not frames:
        raise LocalSpeechError(i18n.t("voice.err.no_audio"))
    data = array("h")
    data.frombytes(frames)
    if sys.byteorder == "big":
        data.byteswap()
    if channels > 1:
        samples = [
            sum(data[i:i + channels]) / float(channels * 32768.0)
            for i in range(0, len(data) - channels + 1, channels)
        ]
    else:
        samples = [value / 32768.0 for value in data]
    if rate != SAMPLE_RATE:
        samples = _resample(samples, rate, SAMPLE_RATE)
    return SAMPLE_RATE, samples


def resolve_threads(settings: Optional[Dict[str, Any]] = None) -> int:
    """计算识别线程数：0/缺省 = ``min(4, CPU 核数)``，范围 1~16。"""
    source = settings if isinstance(settings, dict) else {}
    try:
        value = int(source.get("threads", 0) or 0)
    except (TypeError, ValueError):
        value = 0
    if value <= 0:
        value = min(4, os.cpu_count() or 2)
    return max(1, min(16, value))


def transcribe(wav: bytes, language: str = "", settings: Optional[Dict[str, Any]] = None) -> str:
    """用本地 Whisper base 模型识别一段 WAV 音频（离线、无需网络）。

    Args:
        wav: 完整 WAV 文件字节（推荐 16 kHz / 16-bit / 单声道）。
        language: 语言提示（ISO 639-1，如 ``zh`` / ``en``）；空串或未知语言自动检测。
        settings: ``speech.local`` 配置段。

    Returns:
        识别出的文本（可能为空串，由调用方判断）。

    Raises:
        LocalSpeechError: 模型未安装、运行时加载失败或解码异常。
    """
    source = settings if isinstance(settings, dict) else {}
    base = models_root(source)
    if not (runtime_ready(base) and model_ready(base)):
        raise LocalSpeechError(i18n.t("voice.local.err_not_ready"))
    recognizer = _get_recognizer(base, resolve_threads(source))
    rate, samples = wav_to_samples(wav)
    if not samples:
        raise LocalSpeechError(i18n.t("voice.err.no_audio"))
    try:
        stream = recognizer.create_stream()
        code = str(language or "").strip().lower()
        if code in WHISPER_LANGUAGES:
            try:
                stream.set_option("language_candidates", code)
            except Exception:  # noqa: BLE001 - 旧版运行时没有该选项时退回自动检测
                pass
        stream.accept_waveform(rate, samples)
        recognizer.decode_stream(stream)
        result = stream.result
        return str(getattr(result, "text", "") or "").strip()
    except LocalSpeechError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LocalSpeechError(i18n.t("voice.local.err_load", error=exc)) from exc


# ---------------------------------------------------------------------------
# 离线朗读（Kokoro TTS）
# ---------------------------------------------------------------------------
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
#: 句子切分（保留标点，用于超长文本分段合成）
_SENTENCE_RE = re.compile(r"[^。！？!?；;\n]+[。！？!?；;\n]*|[。！？!?；;\n]+")


def _tts_lang(lang: str, text: str) -> str:
    """把应用语言代码归一化为 Kokoro 支持的 ``zh`` / ``en``（无法判断时按文本检测）。"""
    code = str(lang or "").strip().lower()
    if code.startswith("zh"):
        return "zh"
    if code.startswith("en"):
        return "en"
    if code and code not in ("auto", "unknown"):
        raise LocalSpeechError(i18n.t("voice.tts.err_lang"))
    return "zh" if _CJK_RE.search(text) else "en"


def _split_tts_text(text: str, limit: int = 120) -> List[str]:
    """把文本切成适合单次合成的句子片段（每段不超过 ``limit`` 字符）。

    换行保留为分段边界，行内连续空白折叠为一个空格。
    """
    raw = str(text or "")
    cleaned = "\n".join(" ".join(line.split()) for line in raw.splitlines() if line.strip())
    if not cleaned:
        return []
    pieces: List[str] = []
    for match in _SENTENCE_RE.finditer(cleaned):
        piece = match.group(0).strip()
        while len(piece) > limit:
            pieces.append(piece[:limit])
            piece = piece[limit:].strip()
        if piece:
            pieces.append(piece)
    return pieces or [cleaned[:limit]]


def _rule_fsts_for(md: str) -> Tuple[str, Optional[str]]:
    """为 kaldifst 准备 ASCII 路径的规则文件。

    kaldifst 在 Windows 上无法打开含非 ASCII（例如中文）路径的 fst 文件，因此把
    ``phone-zh.fst`` 等复制到系统临时目录（路径为 ASCII 时）再传入。

    Returns:
        ``(rule_fsts 参数, 需临时切换到的目录)``：临时目录为 None 表示无需切换。
    """
    temp_dir = os.path.join(tempfile.gettempdir(), "deltos-tts-rules")
    if temp_dir.isascii():
        try:
            os.makedirs(temp_dir, exist_ok=True)
            parts: List[str] = []
            for name in TTS_RULE_FILES:
                src = os.path.join(md, name)
                dst = os.path.join(temp_dir, name)
                if not (os.path.isfile(dst) and os.path.getsize(dst) == os.path.getsize(src)):
                    shutil.copyfile(src, dst)
                parts.append(dst)
            return ",".join(parts), None
        except OSError:
            pass
    # 临时目录也含非 ASCII 字符时退回相对路径（调用方在加载期间临时切换工作目录）
    return ",".join(TTS_RULE_FILES), md


def _get_tts(base: str, threads: int) -> Any:
    """获取（并缓存）Kokoro 朗读引擎。"""
    key = (os.path.normcase(os.path.abspath(base)), int(threads))
    with _TTS_LOCK:
        cached = _TTS_ENGINES.get(key)
        if cached is not None:
            return cached
        if not tts_ready(base):
            raise LocalSpeechError(i18n.t("voice.tts.err_not_ready"))
        sherpa = load_sherpa(base)
        md = tts_model_dir(base)
        rule_fsts, switch_dir = _rule_fsts_for(md)
        previous_cwd = os.getcwd()
        try:
            if switch_dir:
                os.chdir(switch_dir)
            cfg = sherpa.OfflineTtsConfig(
                model=sherpa.OfflineTtsModelConfig(
                    kokoro=sherpa.OfflineTtsKokoroModelConfig(
                        model=os.path.join(md, "model.onnx"),
                        voices=os.path.join(md, "voices.bin"),
                        tokens=os.path.join(md, "tokens.txt"),
                        lexicon=",".join(
                            os.path.join(md, name)
                            for name in ("lexicon-us-en.txt", "lexicon-zh.txt")
                        ),
                        data_dir=os.path.join(md, "espeak-ng-data"),
                        dict_dir=os.path.join(md, "dict"),
                    ),
                    num_threads=int(threads),
                    provider="cpu",
                    debug=False,
                ),
                rule_fsts=rule_fsts,
                max_num_sentences=1,
            )
            engine = sherpa.OfflineTts(cfg)
        except Exception as exc:  # noqa: BLE001
            raise LocalSpeechError(i18n.t("voice.tts.err_failed", error=exc)) from exc
        finally:
            if switch_dir:
                try:
                    os.chdir(previous_cwd)
                except OSError:
                    pass
        _TTS_ENGINES[key] = engine
        return engine


def _samples_to_wav(samples: List[float], sample_rate: int) -> bytes:
    """把 [-1, 1] 浮点采样编码为 16-bit 单声道 WAV 字节。"""
    pcm = array("h", (max(-32767, min(32767, int(value * 32767.0))) for value in samples))
    if sys.byteorder == "big":
        pcm.byteswap()
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(int(sample_rate))
        writer.writeframes(pcm.tobytes())
    return buffer.getvalue()


def synthesize(
    text: str,
    lang: str = "",
    voice: str = "female",
    settings: Optional[Dict[str, Any]] = None,
) -> bytes:
    """用本地 Kokoro 模型合成朗读语音（离线，支持中文 / 英文与女声 / 男声）。

    Args:
        text: 要朗读的文本。
        lang: 语言代码（``zh-CN`` / ``zh`` / ``en``；空串自动按文本判断）。
        voice: ``female``（女声）或 ``male``（男声）。
        settings: ``speech.local`` 配置段（读取 ``models_dir`` / ``threads``）。

    Returns:
        16-bit 单声道 WAV 文件字节。

    Raises:
        LocalSpeechError: 文本为空、语言不支持、朗读模型未安装或合成失败。
    """
    cleaned = " ".join(str(text or "").split())
    if not cleaned:
        raise LocalSpeechError(i18n.t("voice.tts.err_empty"))
    if len(cleaned) > TTS_MAX_CHARS:
        cleaned = cleaned[:TTS_MAX_CHARS]
    resolved_lang = _tts_lang(lang, cleaned)
    gender = "male" if str(voice or "").strip().lower() == "male" else "female"
    sid = int(TTS_VOICES[gender][resolved_lang])
    source = settings if isinstance(settings, dict) else {}
    base = models_root(source)
    if not (runtime_ready(base) and tts_ready(base)):
        raise LocalSpeechError(i18n.t("voice.tts.err_not_ready"))
    engine = _get_tts(base, resolve_threads(source))
    samples: List[float] = []
    gap = [0.0] * int(TTS_GAP_SECONDS * int(getattr(engine, "sample_rate", 24000)))
    try:
        for index, piece in enumerate(_split_tts_text(cleaned)):
            audio = engine.generate(piece, sid=sid, speed=1.0)
            if index:
                samples.extend(gap)
            samples.extend(float(value) for value in audio.samples)
    except LocalSpeechError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LocalSpeechError(i18n.t("voice.tts.err_failed", error=exc)) from exc
    if not samples:
        raise LocalSpeechError(i18n.t("voice.tts.err_failed", error="empty audio"))
    return _samples_to_wav(samples, int(getattr(engine, "sample_rate", 24000)))


# ---------------------------------------------------------------------------
# 下载与安装（断点续传 / SHA256 校验 / 镜像前缀）
# ---------------------------------------------------------------------------
ProgressFn = Callable[[Dict[str, Any]], None]


def _app_version() -> str:
    """读取应用版本号（用于拼 GitHub Release 资产地址）。"""
    try:
        import engines  # noqa: PLC0415 - 延迟导入避免循环依赖

        return str(getattr(engines, "APP_VERSION", "0.7.0") or "0.7.0")
    except Exception:  # noqa: BLE001
        return "0.7.0"


def _mirror_prefix(settings: Optional[Dict[str, Any]] = None) -> str:
    """读取镜像前缀：``DELTOS_SPEECH_MIRROR`` 环境变量优先，其次 ``settings["mirror"]``。"""
    env = os.environ.get("DELTOS_SPEECH_MIRROR", "").strip()
    if env:
        return env
    source = settings if isinstance(settings, dict) else {}
    return str(source.get("mirror", "") or "").strip()


def runtime_urls(settings: Optional[Dict[str, Any]] = None) -> List[str]:
    """返回运行时 zip 的候选下载地址（镜像前缀优先，其次 GitHub 直连）。"""
    base = RUNTIME_BASE_URL % (_app_version(), RUNTIME_ASSET)
    prefix = _mirror_prefix(settings)
    urls: List[str] = []
    if prefix:
        urls.append(prefix.rstrip("/") + "/" + base)
    urls.append(base)
    return urls


def model_urls(name: str, settings: Optional[Dict[str, Any]] = None) -> List[str]:
    """返回单个模型文件的候选下载地址（镜像前缀 → hf-mirror → huggingface.co）。"""
    mirror = HF_MIRROR_URL.format(name=name)
    official = HF_OFFICIAL_URL.format(name=name)
    prefix = _mirror_prefix(settings)
    urls: List[str] = []
    if prefix:
        urls.append(prefix.rstrip("/") + "/" + mirror)
    urls.append(mirror)
    urls.append(official)
    # 去重并保持顺序
    seen = set()
    result: List[str] = []
    for url in urls:
        if url not in seen:
            seen.add(url)
            result.append(url)
    return result


def tts_urls(settings: Optional[Dict[str, Any]] = None) -> List[str]:
    """返回朗读模型压缩包的候选下载地址（镜像前缀优先，其次 GitHub 直连）。"""
    prefix = _mirror_prefix(settings)
    urls: List[str] = []
    if prefix:
        urls.append(prefix.rstrip("/") + "/" + TTS_ARCHIVE_URL)
    urls.append(TTS_ARCHIVE_URL)
    return urls


def _sha256_file(path: str) -> str:
    """计算文件 SHA256（分块读取）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class _MirrorFailed(Exception):
    """单个镜像下载失败（尝试下一个镜像）。"""


class SpeechAssetsInstaller:
    """下载并安装本地语音运行时、Whisper small 识别模型与 Kokoro 朗读模型。

    支持：断点续传（``.part`` 文件 + HTTP Range）、逐文件 SHA256 校验、多镜像回退、
    取消、进度回调。线程安全：``run()`` 在后台线程调用，``cancel()`` 可在任意线程调用。

    Args:
        settings: ``speech.local`` 配置段（读取 ``models_dir`` / ``mirror``）。
        progress: 进度回调，参数为字典（``phase`` / ``filename`` / ``done`` / ``total`` /
            ``overall_done`` / ``overall_total`` / ``speed``）。
        runtime_urls: 覆盖运行时下载地址（测试用）。
        model_urls: 覆盖模型下载地址（测试用），``{name}`` 会被替换为文件名。
        include_tts: 是否同时安装离线朗读模型（界面「一键下载」传 True）。
        tts_urls: 覆盖朗读模型压缩包下载地址（测试用）。
    """

    def __init__(
        self,
        settings: Optional[Dict[str, Any]] = None,
        progress: Optional[ProgressFn] = None,
        runtime_urls: Optional[List[str]] = None,
        model_urls: Optional[List[str]] = None,
        include_tts: bool = False,
        tts_urls: Optional[List[str]] = None,
    ) -> None:
        self._settings = dict(settings or {})
        self._progress = progress
        self._cancel_event = threading.Event()
        self._custom_runtime_urls = list(runtime_urls) if runtime_urls else None
        self._custom_model_urls = list(model_urls) if model_urls else None
        self._custom_tts_urls = list(tts_urls) if tts_urls else None
        self._include_tts = bool(include_tts)
        self._session = requests.Session()
        self._session.trust_env = False  # 镜像直连，避免系统代理干扰
        self.root = models_root(self._settings)
        self._overall_done = 0
        self._overall_total = 0
        self._last_emit = 0.0
        self._speed_mark_time = 0.0
        self._speed_mark_bytes = 0
        self._speed = 0.0

    # -- 对外接口 ---------------------------------------------------------
    def cancel(self) -> None:
        """请求取消下载（当前文件保留 ``.part`` 以便下次续传）。"""
        self._cancel_event.set()

    @property
    def cancelled(self) -> bool:
        """是否已请求取消。"""
        return self._cancel_event.is_set()

    def run(self) -> Dict[str, Any]:
        """执行安装：缺运行时则下载解压，缺识别模型则逐个下载校验，缺朗读模型则下载解压。

        Returns:
            :func:`status` 的结果（``ready`` 应为 True）。

        Raises:
            DownloadCancelled: 用户取消。
            DownloadError: 所有镜像均失败 / 校验失败 / 解压失败。
        """
        rt_needed = not runtime_ready(self.root)
        pending_models = []
        for name, size, sha in MODEL_FILES:
            path = os.path.join(model_dir(self.root), name)
            try:
                have = os.path.getsize(path)
            except OSError:
                have = 0
            if have != size:
                pending_models.append((name, size, sha))
        tts_needed = self._include_tts and not tts_ready(self.root)
        self._overall_total = (
            (RUNTIME_SIZE if rt_needed else 0)
            + sum(s for _n, s, _s in pending_models)
            + (TTS_ARCHIVE_SIZE if tts_needed else 0)
        )
        self._overall_done = 0
        self._speed_mark_time = time.monotonic()
        self._speed_mark_bytes = 0
        if rt_needed:
            self._ensure_runtime()
        self._ensure_model(pending_models)
        if tts_needed:
            self._ensure_tts()
        self._emit("done", "", force=True)
        return status(self._settings)

    # -- 进度 -------------------------------------------------------------
    def _emit(self, phase: str, filename: str, force: bool = False) -> None:
        """节流触发进度回调（默认 0.15 秒一次）。"""
        now = time.monotonic()
        if not force and now - self._last_emit < 0.15:
            return
        self._last_emit = now
        if self._progress is None:
            return
        try:
            self._progress(
                {
                    "phase": phase,
                    "filename": filename,
                    "done": self._overall_done,
                    "total": self._overall_total,
                    "overall_done": self._overall_done,
                    "overall_total": self._overall_total,
                    "speed": self._speed,
                }
            )
        except Exception:  # noqa: BLE001 - 界面回调异常不能打断下载
            pass

    def _advance(self, nbytes: int, phase: str, filename: str) -> None:
        """累加进度并按秒估算下载速度。"""
        self._overall_done += nbytes
        now = time.monotonic()
        elapsed = now - self._speed_mark_time
        if elapsed >= 0.5:
            delta = self._overall_done - self._speed_mark_bytes
            self._speed = delta / elapsed
            self._speed_mark_time = now
            self._speed_mark_bytes = self._overall_done
        self._emit(phase, filename)

    def _check_cancel(self) -> None:
        if self._cancel_event.is_set():
            raise DownloadCancelled()

    # -- 下载单文件 -------------------------------------------------------
    def _download(self, urls: List[str], dest: str, size: int, sha256: str, phase: str, label: str) -> None:
        """下载单个文件到 dest（带断点续传、多镜像回退与 SHA256 校验）。"""
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        part = dest + ".part"
        if os.path.isfile(dest):
            try:
                if os.path.getsize(dest) == size and (not sha256 or _sha256_file(dest) == sha256):
                    self._overall_done += size
                    self._emit(phase, label, force=True)
                    return
            except OSError:
                pass
            try:
                os.remove(dest)
            except OSError:
                pass
        last_error = ""
        for url in urls:
            self._check_cancel()
            try:
                self._fetch(url, part, size, phase, label)
            except _MirrorFailed as exc:
                last_error = str(exc)
                continue
            break
        else:
            raise DownloadError(i18n.t("voice.local.err_download", error=last_error or "no mirror"))
        self._check_cancel()
        try:
            actual_size = os.path.getsize(part)
        except OSError as exc:
            raise DownloadError(i18n.t("voice.local.err_download", error=exc)) from exc
        if actual_size != size:
            raise DownloadError(i18n.t("voice.local.err_download", error="size %d != %d" % (actual_size, size)))
        if sha256 and _sha256_file(part) != sha256:
            try:
                os.remove(part)
            except OSError:
                pass
            raise DownloadError(i18n.t("voice.local.err_checksum", file=label))
        os.replace(part, dest)

    def _fetch(self, url: str, part: str, size: int, phase: str, label: str) -> None:
        """从单个 URL 下载（或续传）到 part 文件；失败抛 :class:`_MirrorFailed`。"""
        pos = 0
        if os.path.isfile(part):
            try:
                pos = os.path.getsize(part)
            except OSError:
                pos = 0
            if pos > size:
                pos = 0
                try:
                    os.remove(part)
                except OSError:
                    pass
            else:
                # 续传已存在的部分也计入总进度
                self._overall_done += pos
                self._speed_mark_bytes += pos
        if pos >= size and size > 0:
            return
        headers = {"Range": "bytes=%d-" % pos} if pos > 0 else {}
        try:
            response = self._session.get(url, headers=headers, stream=True, timeout=(10, 60))
        except requests.RequestException as exc:
            raise _MirrorFailed("%s: %s" % (url, exc.__class__.__name__)) from exc
        with response:
            status_code = response.status_code
            if status_code == 416 and pos > 0:
                return
            if status_code == 206 and pos > 0:
                mode = "ab"
            elif status_code == 200:
                mode = "wb"
                if pos > 0:
                    # 服务端不支持 Range：从头开始，扣回先前计入的续传字节
                    self._overall_done -= pos
                    self._speed_mark_bytes -= pos
                    pos = 0
            else:
                raise _MirrorFailed("%s: HTTP %d" % (url, status_code))
            try:
                with open(part, mode) as fh:
                    for chunk in response.iter_content(chunk_size=64 * 1024):
                        self._check_cancel()
                        if not chunk:
                            continue
                        fh.write(chunk)
                        pos += len(chunk)
                        self._advance(len(chunk), phase, label)
                        if size > 0 and pos >= size:
                            break
            except requests.RequestException as exc:
                raise _MirrorFailed("%s: %s" % (url, exc.__class__.__name__)) from exc
            except OSError as exc:
                raise DownloadError(i18n.t("voice.local.err_download", error=exc)) from exc
        if size > 0 and pos < size:
            raise _MirrorFailed("%s: incomplete %d/%d" % (url, pos, size))

    # -- 运行时 / 模型 ----------------------------------------------------
    def _ensure_runtime(self) -> None:
        """下载并解压运行时 zip 到 ``<root>/runtime``。"""
        if runtime_ready(self.root):
            return
        urls = self._custom_runtime_urls or runtime_urls(self._settings)
        zip_path = os.path.join(self.root, "_runtime.zip")
        self._download(urls, zip_path, RUNTIME_SIZE, RUNTIME_SHA256, "runtime", RUNTIME_ASSET)
        self._emit("extract", RUNTIME_ASSET, force=True)
        target = runtime_dir(self.root)
        tmp_dir = target + ".tmp"
        shutil.rmtree(tmp_dir, ignore_errors=True)
        try:
            try:
                with zipfile.ZipFile(zip_path) as zf:
                    base_abs = os.path.abspath(tmp_dir)
                    for info in zf.infolist():
                        member = os.path.abspath(os.path.join(tmp_dir, info.filename))
                        if member != base_abs and not member.startswith(base_abs + os.sep):
                            raise DownloadError(i18n.t("voice.local.err_layout"))
                    zf.extractall(tmp_dir)
            except zipfile.BadZipFile as exc:
                raise DownloadError(i18n.t("voice.local.err_layout")) from exc
            if not os.path.isfile(os.path.join(tmp_dir, "sherpa_onnx", "__init__.py")):
                raise DownloadError(i18n.t("voice.local.err_layout"))
            shutil.rmtree(target, ignore_errors=True)
            os.replace(tmp_dir, target)
        except BaseException:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        finally:
            try:
                os.remove(zip_path)
            except OSError:
                pass
        clear_cache()

    def _ensure_model(self, pending: List[Tuple[str, int, str]]) -> None:
        """逐个下载缺失的识别模型文件。"""
        directory = model_dir(self.root)
        os.makedirs(directory, exist_ok=True)
        for name, size, sha in pending:
            if self._custom_model_urls:
                urls = [url.format(name=name) for url in self._custom_model_urls]
            else:
                urls = model_urls(name, self._settings)
            dest = os.path.join(directory, name)
            self._download(urls, dest, size, sha, "model", name)
        if pending:
            clear_cache()

    def _ensure_tts(self) -> None:
        """下载并解压朗读模型压缩包（tar.bz2）到 ``<root>/kokoro-multi-lang-v1_0``。"""
        if tts_ready(self.root):
            return
        urls = self._custom_tts_urls or tts_urls(self._settings)
        archive = os.path.join(self.root, TTS_ARCHIVE_NAME)
        self._download(urls, archive, TTS_ARCHIVE_SIZE, TTS_ARCHIVE_SHA256, "tts", TTS_ARCHIVE_NAME)
        self._emit("extract", TTS_ARCHIVE_NAME, force=True)
        target = tts_model_dir(self.root)
        tmp_dir = target + ".tmp"
        shutil.rmtree(tmp_dir, ignore_errors=True)
        try:
            try:
                os.makedirs(tmp_dir, exist_ok=True)
                base_abs = os.path.abspath(tmp_dir)
                with tarfile.open(archive, "r:bz2") as tf:
                    for member in tf.getmembers():
                        member_path = os.path.abspath(os.path.join(tmp_dir, member.name))
                        if member_path != base_abs and not member_path.startswith(base_abs + os.sep):
                            raise DownloadError(i18n.t("voice.local.err_layout"))
                        if member.issym() or member.islnk():
                            raise DownloadError(i18n.t("voice.local.err_layout"))
                    try:
                        tf.extractall(tmp_dir, filter="data")
                    except TypeError:  # Python < 3.12 没有 filter 参数
                        tf.extractall(tmp_dir)
            except (tarfile.TarError, EOFError, OSError) as exc:
                raise DownloadError(i18n.t("voice.local.err_layout")) from exc
            inner = os.path.join(tmp_dir, TTS_MODEL_NAME)
            if not os.path.isdir(inner):
                raise DownloadError(i18n.t("voice.local.err_layout"))
            shutil.rmtree(target, ignore_errors=True)
            os.replace(inner, target)
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except BaseException:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            raise
        finally:
            try:
                os.remove(archive)
            except OSError:
                pass
        clear_cache()


def remove_local_assets(
    settings: Optional[Dict[str, Any]] = None, runtime: bool = False, tts: bool = True
) -> None:
    """删除已下载的本地语音模型（可选同时删除运行时 / 朗读模型）。

    Args:
        settings: ``speech.local`` 配置段。
        runtime: 是否同时删除运行时目录。
        tts: 是否同时删除离线朗读模型（默认删除）。
    """
    root = models_root(settings)
    shutil.rmtree(model_dir(root), ignore_errors=True)
    if tts:
        shutil.rmtree(tts_model_dir(root), ignore_errors=True)
    if runtime:
        shutil.rmtree(runtime_dir(root), ignore_errors=True)
    clear_cache()
