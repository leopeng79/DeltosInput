"""本地离线语音识别支持（sherpa-onnx 运行时 + Whisper base 多语言 int8 量化模型）。

纯 Python 实现，不依赖 Qt，供 speech.py（本地语音引擎）、ui_speech.py（下载引导 /
语音设置界面）与构建脚本复用。

绿色目录约定（模型跟随程序目录；可用 config ``speech.local.models_dir`` 或环境变量
``DELTOS_MODELS_DIR`` 覆盖）::

    <程序目录>/models/
        runtime/sherpa_onnx/...          sherpa-onnx 运行时（Python 封装 + DLL，首次使用时下载）
        whisper-base/
            base-encoder.int8.onnx       Whisper base 多语言编码器（int8 量化）
            base-decoder.int8.onnx       Whisper base 多语言解码器（int8 量化）
            base-tokens.txt              词表

轻量安装包首次点麦克风时由 :class:`SpeechAssetsInstaller` 下载上述运行时与模型
（约 165 MB，支持断点续传、SHA256 校验、镜像前缀）；离线完整包已内置 ``models/``，
开箱即用。下载源：
- 运行时：本仓库 GitHub Release 资产 ``DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip``；
- 模型：hf-mirror.com（优先，国内直连）与 huggingface.co（回退）上的
  ``csukuangfj/sherpa-onnx-whisper-base``（MIT / 模型权重遵循上游 Whisper 许可）。
"""

from __future__ import annotations

import hashlib
import importlib
import io
import os
import shutil
import sys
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

#: 模型目录名与上游仓库
MODEL_NAME = "whisper-base"
MODEL_REPO = "csukuangfj/sherpa-onnx-whisper-base"
#: 模型文件清单：(文件名, 字节数, SHA256)
MODEL_FILES: Tuple[Tuple[str, int, str], ...] = (
    ("base-encoder.int8.onnx", 29120534, "0b8fb1304b6109976038efff5ace81720e00386f3ff6b54ee8c75291ca0a1e11"),
    ("base-decoder.int8.onnx", 130672026, "9759d217388a01b3a4c7c15533201067b48ae819c4daafc8624e64b9409dc02d"),
    ("base-tokens.txt", 816730, "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126"),
)
#: 模型总大小（字节）
MODEL_SIZE = sum(size for _name, size, _sha in MODEL_FILES)
#: 首次下载总大小（字节）：运行时 + 模型
TOTAL_DOWNLOAD_SIZE = RUNTIME_SIZE + MODEL_SIZE
#: 模型镜像模板（{name} 为文件名）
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


def status(settings: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """返回本地语音资产的当前状态（不访问网络）。

    Args:
        settings: ``speech.local`` 配置段。

    Returns:
        含以下键的字典：``models_root`` / ``runtime_dir`` / ``model_dir`` /
        ``runtime_ready`` / ``model_ready`` / ``ready`` / ``missing`` /
        ``download_size`` / ``total_size`` / ``version`` / ``model``。
    """
    root = models_root(settings)
    rt_ok = runtime_ready(root)
    md_ok = model_ready(root)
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
_LOADED_MODULES: Dict[str, Any] = {}
_DLL_HANDLES: List[Any] = []
_RECOGNIZERS: Dict[Tuple[str, int], Any] = {}


def clear_cache() -> None:
    """清空已加载的运行时与识别器缓存（重新安装模型 / 测试用）。"""
    with _LOAD_LOCK:
        _LOADED_MODULES.clear()
    with _RECOGNIZER_LOCK:
        _RECOGNIZERS.clear()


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
        try:
            recognizer = sherpa.OfflineRecognizer.from_whisper(
                encoder=os.path.join(md, "base-encoder.int8.onnx"),
                decoder=os.path.join(md, "base-decoder.int8.onnx"),
                tokens=os.path.join(md, "base-tokens.txt"),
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
# 下载与安装（断点续传 / SHA256 校验 / 镜像前缀）
# ---------------------------------------------------------------------------
ProgressFn = Callable[[Dict[str, Any]], None]


def _app_version() -> str:
    """读取应用版本号（用于拼 GitHub Release 资产地址）。"""
    try:
        import engines  # noqa: PLC0415 - 延迟导入避免循环依赖

        return str(getattr(engines, "APP_VERSION", "0.6.0") or "0.6.0")
    except Exception:  # noqa: BLE001
        return "0.6.0"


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
    """下载并安装本地语音运行时与 Whisper base 模型。

    支持：断点续传（``.part`` 文件 + HTTP Range）、逐文件 SHA256 校验、多镜像回退、
    取消、进度回调。线程安全：``run()`` 在后台线程调用，``cancel()`` 可在任意线程调用。

    Args:
        settings: ``speech.local`` 配置段（读取 ``models_dir`` / ``mirror``）。
        progress: 进度回调，参数为字典（``phase`` / ``filename`` / ``done`` / ``total`` /
            ``overall_done`` / ``overall_total`` / ``speed``）。
        runtime_urls: 覆盖运行时下载地址（测试用）。
        model_urls: 覆盖模型下载地址（测试用），``{name}`` 会被替换为文件名。
    """

    def __init__(
        self,
        settings: Optional[Dict[str, Any]] = None,
        progress: Optional[ProgressFn] = None,
        runtime_urls: Optional[List[str]] = None,
        model_urls: Optional[List[str]] = None,
    ) -> None:
        self._settings = dict(settings or {})
        self._progress = progress
        self._cancel_event = threading.Event()
        self._custom_runtime_urls = list(runtime_urls) if runtime_urls else None
        self._custom_model_urls = list(model_urls) if model_urls else None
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
        """执行安装：缺运行时则下载解压，缺模型则逐个下载校验。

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
        self._overall_total = (RUNTIME_SIZE if rt_needed else 0) + sum(s for _n, s, _s in pending_models)
        self._overall_done = 0
        self._speed_mark_time = time.monotonic()
        self._speed_mark_bytes = 0
        if rt_needed:
            self._ensure_runtime()
        self._ensure_model(pending_models)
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
        """逐个下载缺失的模型文件。"""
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


def remove_local_assets(settings: Optional[Dict[str, Any]] = None, runtime: bool = False) -> None:
    """删除已下载的本地语音模型（可选同时删除运行时）。

    Args:
        settings: ``speech.local`` 配置段。
        runtime: 是否同时删除运行时目录。
    """
    root = models_root(settings)
    shutil.rmtree(model_dir(root), ignore_errors=True)
    if runtime:
        shutil.rmtree(runtime_dir(root), ignore_errors=True)
    clear_cache()
