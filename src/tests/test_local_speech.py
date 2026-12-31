"""本地离线语音模块（local_speech.py）与 speech.LocalSpeechEngine 测试。

覆盖：路径与就绪状态、WAV 解码/重采样、识别器调用（伪造 sherpa_onnx）、下载器
（断点续传 / 镜像回退 / SHA256 校验 / 取消 / 解压安装）、本地引擎可用性与自动回退顺序。
"""

from __future__ import annotations

import hashlib
import io
import os
import threading
import types
import zipfile
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import i18n
import local_speech
import speech


# ---------------------------------------------------------------------------
# 工具
# ---------------------------------------------------------------------------
def _fake_runtime_zip() -> bytes:
    """生成一个最小的运行时 zip（结构与真实分发包一致）。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("sherpa_onnx/__init__.py", "# fake runtime\n")
        zf.writestr("sherpa_onnx/offline_recognizer.py", "# fake recognizer\n")
        zf.writestr("sherpa_onnx/lib/_sherpa_onnx.cp314-win_amd64.pyd", b"pyd")
        zf.writestr("sherpa_onnx/lib/sherpa-onnx-c-api.dll", b"dll")
        zf.writestr("sherpa_onnx/lib/onnxruntime.dll", b"dll")
    return buf.getvalue()


_MODEL_DATA = {
    "small-encoder.int8.onnx": b"E" * 5000,
    "small-decoder.int8.onnx": b"D" * 7000,
    "small-tokens.txt": b"T" * 300,
}


def _install_ready_assets(root: str, model_data: dict | None = None) -> None:
    """在 root 下写入伪造的运行时与模型文件（配合已打补丁的 MODEL_FILES）。"""
    import shutil

    payloads = model_data if model_data is not None else _MODEL_DATA
    rt_tmp = os.path.join(root, "_rt_src")
    os.makedirs(rt_tmp, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(_fake_runtime_zip())) as zf:
        zf.extractall(rt_tmp)
    target = os.path.join(root, "runtime")
    if os.path.isdir(target):
        shutil.rmtree(target)
    os.replace(rt_tmp, target)
    md = os.path.join(root, local_speech.MODEL_NAME)
    os.makedirs(md, exist_ok=True)
    for name, _size, _sha in local_speech.MODEL_FILES:
        with open(os.path.join(md, name), "wb") as fh:
            fh.write(payloads[name])


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """隔离模型目录、清空识别器缓存、把模型清单替换为小文件。"""
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setattr(
        local_speech,
        "MODEL_FILES",
        tuple((name, len(data), hashlib.sha256(data).hexdigest()) for name, data in _MODEL_DATA.items()),
    )
    monkeypatch.setattr(local_speech, "MODEL_SIZE", sum(len(d) for d in _MODEL_DATA.values()))
    local_speech.clear_cache()
    speech.reset_speech_engines()
    yield
    local_speech.clear_cache()
    speech.reset_speech_engines()


# ---------------------------------------------------------------------------
# 路径 / 状态
# ---------------------------------------------------------------------------
def test_models_root_precedence(tmp_path, monkeypatch):
    # 1) 环境变量优先
    env_dir = tmp_path / "env-models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(env_dir))
    assert local_speech.models_root({"models_dir": "ignored"}) == str(env_dir)
    # 2) settings.models_dir（相对路径基于程序目录）
    monkeypatch.delenv("DELTOS_MODELS_DIR")
    assert local_speech.models_root({"models_dir": "custom_models"}) == os.path.join(
        local_speech.app_dir(), "custom_models"
    )
    abs_dir = tmp_path / "abs-models"
    assert local_speech.models_root({"models_dir": str(abs_dir)}) == str(abs_dir)
    # 3) 默认：<程序目录>/models
    assert local_speech.models_root({}) == os.path.join(local_speech.app_dir(), "models")


def test_status_empty_root_reports_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "empty"))
    st = local_speech.status({})
    assert st["ready"] is False and st["runtime_ready"] is False and st["model_ready"] is False
    assert st["missing"][0] == "runtime"
    assert "small-encoder.int8.onnx" in st["missing"]
    assert st["download_size"] == local_speech.RUNTIME_SIZE + local_speech.MODEL_SIZE
    assert st["model"] == "whisper-small" and st["version"] == local_speech.SHERPA_VERSION


def test_status_partial_model_reduces_download_size(tmp_path, monkeypatch):
    root = tmp_path / "partial"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    md = root / "whisper-small"
    md.mkdir(parents=True)
    (md / "small-encoder.int8.onnx").write_bytes(b"E" * 1000)  # 只下了一部分
    st = local_speech.status({})
    assert "small-encoder.int8.onnx" in st["missing"]
    expected = local_speech.RUNTIME_SIZE + (5000 - 1000) + 7000 + 300
    assert st["download_size"] == expected


def test_runtime_and_model_ready_with_fake_assets(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    assert local_speech.runtime_ready(str(root)) is False
    _install_ready_assets(str(root))
    assert local_speech.runtime_ready(str(root)) is True
    assert local_speech.model_ready(str(root)) is True
    assert local_speech.status({})["ready"] is True
    # 删除一个 DLL → 运行时不就绪
    os.remove(os.path.join(str(root), "runtime", "sherpa_onnx", "lib", "onnxruntime.dll"))
    assert local_speech.runtime_ready(str(root)) is False
    # 模型大小不对 → 不就绪
    with open(os.path.join(str(root), "whisper-small", "small-tokens.txt"), "wb") as fh:
        fh.write(b"short")
    assert local_speech.model_ready(str(root)) is False


def test_format_size():
    assert local_speech.format_size(0) == "0 B"
    assert local_speech.format_size(1536) == "1.5 KB"
    assert local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE).endswith("MB")


# ---------------------------------------------------------------------------
# WAV 解码
# ---------------------------------------------------------------------------
def test_wav_to_samples_mono_and_values():
    pcm = array("h", [0, 16384, -16384, 32767]).tobytes()
    wav = speech.wav_from_pcm(pcm, 16000, 1, 2)
    rate, samples = local_speech.wav_to_samples(wav)
    assert rate == 16000 and len(samples) == 4
    assert samples[0] == 0.0
    assert abs(samples[1] - 0.5) < 1e-4
    assert abs(samples[2] + 0.5) < 1e-4


def test_wav_to_samples_resample_and_stereo():
    wav8 = speech.wav_from_pcm(array("h", [1000] * 800).tobytes(), 8000, 1, 2)
    rate, samples = local_speech.wav_to_samples(wav8)
    assert rate == 16000 and len(samples) == 1600
    stereo = speech.wav_from_pcm(array("h", [100, 300, 100, 300]).tobytes(), 16000, 2, 2)
    rate, samples = local_speech.wav_to_samples(stereo)
    assert len(samples) == 2 and abs(samples[0] - 200 / 32768.0) < 1e-5


def test_wav_to_samples_rejects_garbage():
    with pytest.raises(local_speech.LocalSpeechError):
        local_speech.wav_to_samples(b"not a wav file")


# ---------------------------------------------------------------------------
# 识别（伪造 sherpa_onnx）
# ---------------------------------------------------------------------------
class _FakeStream:
    def __init__(self):
        self.options = {}
        self.result = types.SimpleNamespace(text="  hello world  ")
        self.audio = None
        self.decoded = False

    def set_option(self, key, value):
        self.options[key] = value

    def accept_waveform(self, rate, samples):
        self.audio = (rate, samples)


class _FakeRecognizer:
    def __init__(self):
        self.streams = []

    def create_stream(self):
        stream = _FakeStream()
        self.streams.append(stream)
        return stream

    def decode_stream(self, stream):
        stream.decoded = True


class _FakeOfflineRecognizer:
    kwargs = None
    last = None

    @classmethod
    def from_whisper(cls, **kwargs):
        cls.kwargs = kwargs
        cls.last = _FakeRecognizer()
        return cls.last


def test_transcribe_uses_runtime_and_language_candidates(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))
    fake_module = types.SimpleNamespace(OfflineRecognizer=_FakeOfflineRecognizer)
    monkeypatch.setattr(local_speech, "load_sherpa", lambda base=None: fake_module)
    wav = speech.wav_from_pcm(array("h", [0] * 160).tobytes(), 16000, 1, 2)

    text = local_speech.transcribe(wav, "zh", {"threads": 3})
    assert text == "hello world"
    assert _FakeOfflineRecognizer.kwargs["language"] == ""
    assert _FakeOfflineRecognizer.kwargs["num_threads"] == 3
    assert _FakeOfflineRecognizer.kwargs["encoder"].endswith("small-encoder.int8.onnx")
    recognizer = _FakeOfflineRecognizer.last
    stream = recognizer.streams[0]
    assert stream.options.get("language_candidates") == "zh"
    assert stream.audio[0] == 16000 and len(stream.audio[1]) == 160
    assert stream.decoded is True

    # 同一根目录 + 同一线程数再次识别复用缓存的识别器
    local_speech.transcribe(wav, "", {"threads": 3})
    assert len(recognizer.streams) == 2
    stream2 = recognizer.streams[1]
    assert "language_candidates" not in stream2.options

    # 未知语言不传 language_candidates
    local_speech.transcribe(wav, "xx", {"threads": 3})
    assert "language_candidates" not in recognizer.streams[2].options
    assert _FakeOfflineRecognizer.last is recognizer


def test_transcribe_requires_installed_model(tmp_path, monkeypatch):
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "empty"))
    wav = speech.wav_from_pcm(array("h", [0] * 160).tobytes(), 16000, 1, 2)
    with pytest.raises(local_speech.LocalSpeechError):
        local_speech.transcribe(wav, "zh", {})


def test_resolve_threads_bounds():
    assert local_speech.resolve_threads({"threads": 2}) == 2
    assert local_speech.resolve_threads({"threads": 0}) >= 1
    assert local_speech.resolve_threads({"threads": 99}) == 16
    assert local_speech.resolve_threads({"threads": "bad"}) >= 1


# ---------------------------------------------------------------------------
# 本地语音引擎（speech.LocalSpeechEngine）
# ---------------------------------------------------------------------------
def test_local_engine_unavailable_then_available(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    speech.configure_speech({"engine": "auto"})
    engine = speech.SPEECH_ENGINES["local"]
    assert engine.available() is False
    _install_ready_assets(str(root))
    assert engine.available() is True
    assert speech.available_engines() == ["local"]
    assert speech.max_record_seconds() == 60
    assert speech.speech_engine_label("local") == i18n.t("voice.engine.local")
    # 关闭本地引擎后不可用
    speech.configure_speech({"local": {"enabled": False, "max_seconds": 30}})
    assert speech.SPEECH_ENGINES["local"].available() is False
    assert speech.available_engines() == []


def test_local_engine_transcribe_delegates_with_language(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))
    calls = []

    def fake_transcribe(wav, language="", settings=None):
        calls.append((wav, language, settings))
        return "本地识别结果"

    monkeypatch.setattr(local_speech, "transcribe", fake_transcribe)
    speech.configure_speech({"local": {"language": "zh", "max_seconds": 45, "threads": 2}})
    engine = speech.SPEECH_ENGINES["local"]
    assert engine.transcribe(b"WAV", "") == "本地识别结果"
    assert calls[-1][1] == "zh" and calls[-1][2]["max_seconds"] == 45 and calls[-1][2]["threads"] == 2
    assert engine.transcribe(b"WAV", "en") == "本地识别结果"
    assert calls[-1][1] == "en"
    assert engine.max_seconds == 45

    def broken(*_args, **_kwargs):
        raise local_speech.LocalSpeechError("模型损坏")

    monkeypatch.setattr(local_speech, "transcribe", broken)
    with pytest.raises(speech.SpeechError):
        engine.transcribe(b"WAV", "zh")


def test_local_engine_preferred_first_in_auto_and_fallback(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))
    speech.configure_speech(
        {"engine": "auto", "openai": {"api_key": "k", "model": "whisper-1"}}
    )
    assert speech.available_engines() == ["local", "openai"]

    # 本地成功 → 不调用 openai
    monkeypatch.setattr(local_speech, "transcribe", lambda wav, language="", settings=None: "本地结果")
    result = speech.transcribe(b"WAV" + b"\x00" * 60, "auto", "zh")
    assert result.engine_key == "local" and result.text == "本地结果"

    # 本地失败 → 自动回退 openai
    def broken(*_args, **_kwargs):
        raise local_speech.LocalSpeechError("坏了")

    monkeypatch.setattr(local_speech, "transcribe", broken)
    monkeypatch.setattr(speech, "_post_audio", lambda *a, **k: "云端结果")
    result2 = speech.transcribe(b"WAV" + b"\x00" * 60, "auto", "zh")
    assert result2.engine_key == "openai" and result2.text == "云端结果"

    # 首选 openai 时 openai 在前
    assert speech.available_engines() == ["local", "openai"]
    speech.configure_speech(
        {"engine": "openai", "openai": {"api_key": "k", "model": "whisper-1"}}
    )
    assert speech.available_engines()[0] == "openai"


def test_custom_speech_engine_cannot_use_local_key():
    warnings = speech.configure_speech(
        {
            "custom_engines": [
                {"key": "local", "type": "openai", "url": "https://x.test", "model": "m"},
            ]
        }
    )
    assert warnings and "重名" in warnings[0]
    assert "local" in speech.SPEECH_ENGINES and speech.SPEECH_ENGINES["local"].key == "local"


def test_list_microphones_returns_list():
    names = speech.list_microphones()
    assert isinstance(names, list)
    assert all(isinstance(n, str) and n for n in names)
    assert speech.microphone_count() == len(names)


# ---------------------------------------------------------------------------
# 下载器（本地 HTTP 服务）
# ---------------------------------------------------------------------------
class _RangeHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler 接口
        server = self.server
        if self.path in server.fail_paths:  # type: ignore[attr-defined]
            self.send_response(404)
            self.end_headers()
            return
        data = server.files.get(self.path)  # type: ignore[attr-defined]
        if data is None:
            self.send_response(404)
            self.end_headers()
            return
        rng = self.headers.get("Range")
        if rng and not server.ignore_range:  # type: ignore[attr-defined]
            server.ranges.append(rng)  # type: ignore[attr-defined]
            start = int(rng.split("=", 1)[1].split("-", 1)[0])
            body = data[start:]
            self.send_response(206)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, len(data) - 1, len(data)))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        return


@pytest.fixture
def http_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _RangeHandler)
    server.files = {}  # type: ignore[attr-defined]
    server.ranges = []  # type: ignore[attr-defined]
    server.fail_paths = set()  # type: ignore[attr-defined]
    server.ignore_range = False  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def download_env(tmp_path, monkeypatch):
    """准备假运行时 zip / 模型数据及其大小与哈希。"""
    rt = _fake_runtime_zip()
    monkeypatch.setattr(local_speech, "RUNTIME_SIZE", len(rt))
    monkeypatch.setattr(local_speech, "RUNTIME_SHA256", hashlib.sha256(rt).hexdigest())
    return rt


def _base_url(server) -> str:
    return "http://127.0.0.1:%d" % server.server_port


def test_installer_full_download_and_install(download_env, http_server, tmp_path, monkeypatch):
    rt = download_env
    base = _base_url(http_server)
    http_server.files["/rt.zip"] = rt
    for name, data in _MODEL_DATA.items():
        http_server.files["/m/" + name] = data
    events = []
    installer = local_speech.SpeechAssetsInstaller(
        progress=events.append,
        runtime_urls=[base + "/rt.zip"],
        model_urls=[base + "/m/{name}"],
    )
    st = installer.run()
    assert st["ready"] is True
    root = local_speech.models_root()
    assert local_speech.runtime_ready(root) and local_speech.model_ready(root)
    assert not os.path.exists(os.path.join(root, "_runtime.zip"))
    assert not any(name.endswith(".part") for name in os.listdir(os.path.join(root, "whisper-small")))
    phases = {e["phase"] for e in events}
    assert {"runtime", "extract", "done"} <= phases
    assert events[-1]["done"] == events[-1]["total"]
    assert events[-1]["done"] == len(rt) + sum(len(d) for d in _MODEL_DATA.values())
    # 再次运行：全部就绪，不再发请求
    installer2 = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/missing.zip"], model_urls=[base + "/missing/{name}"]
    )
    st2 = installer2.run()
    assert st2["ready"] is True


def test_installer_resumes_partial_file_with_range(download_env, http_server, tmp_path, monkeypatch):
    base = _base_url(http_server)
    for name, data in _MODEL_DATA.items():
        http_server.files["/m/" + name] = data
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))  # 运行时已就绪，只缺模型
    md = root / "whisper-small"
    # 模拟上次下到一半：编码器 .part 已有前 2000 字节，其余文件删除
    enc = _MODEL_DATA["small-encoder.int8.onnx"]
    (md / "small-encoder.int8.onnx.part").write_bytes(enc[:2000])
    os.remove(md / "small-encoder.int8.onnx")
    os.remove(md / "small-decoder.int8.onnx")
    os.remove(md / "small-tokens.txt")
    installer = local_speech.SpeechAssetsInstaller(model_urls=[base + "/m/{name}"])
    st = installer.run()
    assert st["ready"] is True
    assert (md / "small-encoder.int8.onnx").read_bytes() == enc
    assert "bytes=2000-" in http_server.ranges
    # 续传已下载的部分也计入总进度，最终 done == total
    assert installer._overall_total == sum(len(d) for d in _MODEL_DATA.values())
    assert installer._overall_done == installer._overall_total


def test_installer_restarts_when_server_ignores_range(download_env, http_server, tmp_path, monkeypatch):
    base = _base_url(http_server)
    http_server.ignore_range = True
    for name, data in _MODEL_DATA.items():
        http_server.files["/m/" + name] = data
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))
    md = root / "whisper-small"
    enc = _MODEL_DATA["small-encoder.int8.onnx"]
    (md / "small-encoder.int8.onnx.part").write_bytes(enc[:1000])
    os.remove(md / "small-encoder.int8.onnx")
    os.remove(md / "small-decoder.int8.onnx")
    os.remove(md / "small-tokens.txt")
    installer = local_speech.SpeechAssetsInstaller(model_urls=[base + "/m/{name}"])
    st = installer.run()
    assert st["ready"] is True
    assert (md / "small-encoder.int8.onnx").read_bytes() == enc
    assert installer._overall_done == installer._overall_total


def test_installer_mirror_fallback(download_env, http_server):
    rt = download_env
    base = _base_url(http_server)
    http_server.fail_paths.add("/broken.zip")
    http_server.files["/rt.zip"] = rt
    for name, data in _MODEL_DATA.items():
        http_server.files["/m/" + name] = data
    installer = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/broken.zip", base + "/rt.zip"],
        model_urls=[base + "/missing/{name}", base + "/m/{name}"],
    )
    st = installer.run()
    assert st["ready"] is True


def test_installer_checksum_mismatch_raises_and_cleans_part(download_env, http_server, tmp_path, monkeypatch):
    base = _base_url(http_server)
    http_server.files["/rt.zip"] = download_env
    for name, data in _MODEL_DATA.items():
        http_server.files["/m/" + name] = data
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))
    md = root / "whisper-small"
    for name in _MODEL_DATA:
        os.remove(md / name)
    # 让 small-tokens.txt 的哈希错误
    bad = tuple(
        (name, size, ("0" * 64 if name == "small-tokens.txt" else sha))
        for name, size, sha in local_speech.MODEL_FILES
    )
    monkeypatch.setattr(local_speech, "MODEL_FILES", bad)
    installer = local_speech.SpeechAssetsInstaller(model_urls=[base + "/m/{name}"])
    with pytest.raises(local_speech.DownloadError) as excinfo:
        installer.run()
    assert "small-tokens.txt" in str(excinfo.value)
    assert not os.path.exists(os.path.join(md, "small-tokens.txt"))
    assert not os.path.exists(os.path.join(md, "small-tokens.txt.part"))
    assert os.path.exists(os.path.join(md, "small-encoder.int8.onnx"))


def test_installer_cancel_keeps_partial_file(download_env, http_server, tmp_path, monkeypatch):
    base = _base_url(http_server)
    http_server.files["/rt.zip"] = download_env
    big = b"E" * (256 * 1024)
    model_data = dict(_MODEL_DATA)
    model_data["small-encoder.int8.onnx"] = big
    for name, data in model_data.items():
        http_server.files["/m/" + name] = data
    monkeypatch.setattr(
        local_speech,
        "MODEL_FILES",
        tuple((name, len(data), hashlib.sha256(data).hexdigest()) for name, data in model_data.items()),
    )
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root), model_data)
    md = root / "whisper-small"
    for name in model_data:
        os.remove(md / name)
    holder = {}
    cancelled = {"flag": False}

    def on_progress(payload):
        if payload.get("phase") == "model" and not cancelled["flag"]:
            cancelled["flag"] = True
            holder["installer"].cancel()

    installer = local_speech.SpeechAssetsInstaller(progress=on_progress, model_urls=[base + "/m/{name}"])
    holder["installer"] = installer
    with pytest.raises(local_speech.DownloadCancelled):
        installer.run()
    part = md / "small-encoder.int8.onnx.part"
    assert part.is_file(), "取消后应保留 .part 以便续传"
    assert 0 < part.stat().st_size < len(big)
    assert not local_speech.model_ready(root)


def test_installer_rejects_bad_runtime_zip(download_env, http_server, tmp_path, monkeypatch):
    base = _base_url(http_server)
    bad_zip = io.BytesIO()
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("other/readme.txt", "no runtime here")
    data = bad_zip.getvalue()
    monkeypatch.setattr(local_speech, "RUNTIME_SIZE", len(data))
    monkeypatch.setattr(local_speech, "RUNTIME_SHA256", hashlib.sha256(data).hexdigest())
    http_server.files["/rt.zip"] = data
    for name, payload in _MODEL_DATA.items():
        http_server.files["/m/" + name] = payload
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    installer = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/rt.zip"], model_urls=[base + "/m/{name}"]
    )
    with pytest.raises(local_speech.DownloadError):
        installer.run()
    assert not local_speech.runtime_ready(str(root))
    assert not os.path.exists(os.path.join(str(root), "runtime.tmp"))


def test_remove_local_assets(tmp_path, monkeypatch):
    root = tmp_path / "models"
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(root))
    _install_ready_assets(str(root))
    assert local_speech.status({})["ready"] is True
    local_speech.remove_local_assets({}, runtime=False)
    assert local_speech.model_ready(str(root)) is False
    assert local_speech.runtime_ready(str(root)) is True
    _install_ready_assets(str(root))
    local_speech.remove_local_assets({}, runtime=True)
    assert not os.path.exists(os.path.join(str(root), "runtime"))
    assert local_speech.status({})["ready"] is False


def test_url_builders_use_version_and_mirror(monkeypatch):
    monkeypatch.delenv("DELTOS_SPEECH_MIRROR", raising=False)
    urls = local_speech.runtime_urls({})
    assert len(urls) == 1 and "releases/download/v" in urls[0] and local_speech.RUNTIME_ASSET in urls[0]
    urls_m = local_speech.runtime_urls({"mirror": "https://mirror.example/"})
    assert urls_m[0].startswith("https://mirror.example/https://github.com/")
    m_urls = local_speech.model_urls("small-tokens.txt", {})
    assert m_urls[0].startswith("https://hf-mirror.com/") and m_urls[1].startswith("https://huggingface.co/")
    monkeypatch.setenv("DELTOS_SPEECH_MIRROR", "https://env-mirror.example/")
    assert local_speech.model_urls("small-tokens.txt", {"mirror": "https://ignored/"})[0].startswith(
        "https://env-mirror.example/"
    )
