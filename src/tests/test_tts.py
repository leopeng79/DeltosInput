"""离线朗读（Kokoro TTS）与语音播放测试（离线）。

覆盖：朗读模型状态 / 就绪判定、语言归一化与分段、WAV 编码、synthesize 调用与缓存、
Kokoro 配置构造与规则文件 ASCII 路径处理、安装器 include_tts 下载解压与安全校验、
speech 朗读合成 / PlaySoundW 播放、语音设置对话框朗读分组。
"""

from __future__ import annotations

import copy
import hashlib
import io
import os
import shutil
import sys
import tarfile
import threading
import types
import wave
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QProgressBar

import config
import i18n
import local_speech
import speech
import ui_speech
from test_local_speech import _MODEL_DATA, _fake_runtime_zip, _install_ready_assets

TTS_DATA = {
    "model.onnx": b"M" * 400,
    "voices.bin": b"V" * 200,
    "tokens.txt": b"T" * 50,
    "phone-zh.fst": b"P" * 30,
    "date-zh.fst": b"D" * 20,
    "number-zh.fst": b"N" * 10,
}
TTS_DIRS = ("dict", "espeak-ng-data")
TTS_RULES = ("phone-zh.fst", "date-zh.fst", "number-zh.fst")


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    yield app


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setattr(
        local_speech,
        "MODEL_FILES",
        tuple((name, len(data), hashlib.sha256(data).hexdigest()) for name, data in _MODEL_DATA.items()),
    )
    monkeypatch.setattr(local_speech, "MODEL_SIZE", sum(len(d) for d in _MODEL_DATA.values()))
    monkeypatch.setattr(local_speech, "TTS_REQUIRED_FILES", tuple((n, len(d)) for n, d in TTS_DATA.items()))
    monkeypatch.setattr(local_speech, "TTS_REQUIRED_DIRS", TTS_DIRS)
    monkeypatch.setattr(local_speech, "TTS_RULE_FILES", TTS_RULES)
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SIZE", 1234)
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SHA256", "0" * 64)
    local_speech.clear_cache()
    speech.reset_speech_engines()
    yield
    local_speech.clear_cache()
    speech.reset_speech_engines()


def _write_tts(root, data=None, dirs=TTS_DIRS):
    directory = os.path.join(str(root), local_speech.TTS_MODEL_NAME)
    os.makedirs(directory, exist_ok=True)
    for name, content in (data if data is not None else TTS_DATA).items():
        with open(os.path.join(directory, name), "wb") as fh:
            fh.write(content)
    for sub in dirs:
        os.makedirs(os.path.join(directory, sub), exist_ok=True)
    return directory


# ---------------------------------------------------------------------------
# 状态 / 就绪
# ---------------------------------------------------------------------------
def test_tts_status_missing_then_ready(tmp_path):
    root = tmp_path / "models"
    assert local_speech.tts_ready(str(root)) is False
    st = local_speech.tts_status()
    assert st["ready"] is False
    assert st["model"] == local_speech.TTS_MODEL_NAME
    assert st["model_dir"] == local_speech.tts_model_dir(str(root))
    assert st["download_size"] == 1234
    assert st["total_size"] == 1234

    _write_tts(root)
    assert local_speech.tts_ready(str(root)) is True
    st = local_speech.tts_status()
    assert st["ready"] is True
    assert st["download_size"] == 0

    # 文件大小不符 → 未就绪
    with open(os.path.join(local_speech.tts_model_dir(str(root)), "model.onnx"), "wb") as fh:
        fh.write(b"short")
    assert local_speech.tts_ready(str(root)) is False

    # 子目录缺失 → 未就绪
    _write_tts(root)
    shutil.rmtree(os.path.join(local_speech.tts_model_dir(str(root)), "dict"))
    assert local_speech.tts_ready(str(root)) is False


def test_status_includes_tts_fields(tmp_path):
    root = tmp_path / "models"
    _install_ready_assets(str(root))
    st = local_speech.status()
    assert st["ready"] is True
    assert st["tts_ready"] is False
    assert st["tts_download_size"] == 1234
    assert st["tts_model_dir"] == local_speech.tts_model_dir(str(root))
    assert st["total_size"] == local_speech.TOTAL_DOWNLOAD_SIZE

    _write_tts(root)
    st = local_speech.status()
    assert st["tts_ready"] is True
    assert st["tts_download_size"] == 0


def test_remove_local_assets_tts_flag(tmp_path):
    root = tmp_path / "models"
    _install_ready_assets(str(root))
    _write_tts(root)
    tts_dir = local_speech.tts_model_dir(str(root))
    model_dir = local_speech.model_dir(str(root))
    runtime_dir = local_speech.runtime_dir(str(root))

    local_speech.remove_local_assets(tts=False)
    assert os.path.isdir(tts_dir)
    assert not os.path.isdir(model_dir)
    assert os.path.isdir(runtime_dir)

    _install_ready_assets(str(root))
    local_speech.remove_local_assets()
    assert not os.path.isdir(tts_dir)
    assert not os.path.isdir(model_dir)
    assert os.path.isdir(runtime_dir)

    local_speech.remove_local_assets(runtime=True)
    assert not os.path.isdir(runtime_dir)


def test_tts_urls_mirror(monkeypatch):
    urls = local_speech.tts_urls()
    assert urls[-1] == local_speech.TTS_ARCHIVE_URL
    urls = local_speech.tts_urls({"mirror": "https://mirror.example/"})
    assert urls[0] == "https://mirror.example/" + local_speech.TTS_ARCHIVE_URL
    assert urls[-1] == local_speech.TTS_ARCHIVE_URL
    monkeypatch.setenv("DELTOS_SPEECH_MIRROR", "https://env.example")
    assert local_speech.tts_urls({"mirror": "https://ignored"})[0] == "https://env.example/" + local_speech.TTS_ARCHIVE_URL


# ---------------------------------------------------------------------------
# 语言归一化 / 分段 / WAV
# ---------------------------------------------------------------------------
def test_tts_lang_normalization():
    assert local_speech._tts_lang("zh-CN", "hello") == "zh"
    assert local_speech._tts_lang("zh-TW", "hello") == "zh"
    assert local_speech._tts_lang("zh", "hello") == "zh"
    assert local_speech._tts_lang("en", "你好") == "en"
    assert local_speech._tts_lang("EN", "你好") == "en"
    assert local_speech._tts_lang("", "你好") == "zh"
    assert local_speech._tts_lang("auto", "hello") == "en"
    assert local_speech._tts_lang("unknown", "hello") == "en"
    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech._tts_lang("fr", "bonjour")
    assert str(excinfo.value) == i18n.t("voice.tts.err_lang")


def test_split_tts_text():
    assert local_speech._split_tts_text("") == []
    assert local_speech._split_tts_text("   ") == []
    assert local_speech._split_tts_text("  你好。  世界！ ") == ["你好。", "世界！"]
    assert local_speech._split_tts_text("第一句；第二句\n第三句") == ["第一句；", "第二句", "第三句"]
    pieces = local_speech._split_tts_text("a" * 25, limit=10)
    assert pieces == ["a" * 10, "a" * 10, "a" * 5]
    long_cn = "你好。" * 50
    pieces = local_speech._split_tts_text(long_cn, limit=12)
    assert all(len(p) <= 12 for p in pieces)
    assert "".join(pieces).replace(" ", "") == long_cn


def test_samples_to_wav_encodes_16bit_mono():
    wav = local_speech._samples_to_wav([0.0, 1.0, -1.0, 0.5], 16000)
    assert wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav), "rb") as reader:
        assert reader.getnchannels() == 1
        assert reader.getsampwidth() == 2
        assert reader.getframerate() == 16000
        assert reader.getnframes() == 4
        samples = array("h")
        samples.frombytes(reader.readframes(4))
    assert samples[0] == 0
    assert samples[1] == 32767
    assert samples[2] == -32767
    assert samples[3] == int(0.5 * 32767)
    # 超范围采样被钳制
    wav = local_speech._samples_to_wav([2.0, -2.0], 8000)
    with wave.open(io.BytesIO(wav), "rb") as reader:
        raw = array("h")
        raw.frombytes(reader.readframes(2))
    assert list(raw) == [32767, -32767]


# ---------------------------------------------------------------------------
# synthesize
# ---------------------------------------------------------------------------
class _FakeAudio:
    def __init__(self, samples):
        self.samples = samples


class _FakeTts:
    def __init__(self, fail=False):
        self.sample_rate = 100
        self.calls = []
        self.fail = fail

    def generate(self, text, sid=0, speed=1.0):
        self.calls.append((text, sid, speed))
        if self.fail:
            raise RuntimeError("boom")
        return _FakeAudio([0.1, -0.1])


def _ready_env(tmp_path):
    root = tmp_path / "models"
    _install_ready_assets(str(root))
    _write_tts(root)
    return root


def test_synthesize_concatenates_sentences_with_gap(tmp_path, monkeypatch):
    _ready_env(tmp_path)
    fake = _FakeTts()
    monkeypatch.setattr(local_speech, "_get_tts", lambda base, threads: fake)
    monkeypatch.setattr(local_speech, "TTS_GAP_SECONDS", 0.05)

    wav = local_speech.synthesize("你好。世界。", "zh-CN", "female")
    assert [c[0] for c in fake.calls] == ["你好。", "世界。"]
    assert all(c[1] == 47 and c[2] == 1.0 for c in fake.calls)
    with wave.open(io.BytesIO(wav), "rb") as reader:
        assert reader.getframerate() == 100
        assert reader.getnchannels() == 1
        assert reader.getnframes() == 2 + 5 + 2  # 2 采样 + 5 静音 + 2 采样

    fake.calls.clear()
    wav = local_speech.synthesize("Hello world", "en", "male")
    assert fake.calls == [("Hello world", 16, 1.0)]
    with wave.open(io.BytesIO(wav), "rb") as reader:
        assert reader.getnframes() == 2


def test_synthesize_truncates_to_max_chars(tmp_path, monkeypatch):
    _ready_env(tmp_path)
    fake = _FakeTts()
    monkeypatch.setattr(local_speech, "_get_tts", lambda base, threads: fake)
    text = "a" * (local_speech.TTS_MAX_CHARS + 50)
    local_speech.synthesize(text, "en", "female")
    assert sum(len(c[0]) for c in fake.calls) == local_speech.TTS_MAX_CHARS
    assert all(c[1] == 3 for c in fake.calls)


def test_synthesize_errors(tmp_path, monkeypatch):
    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech.synthesize("   ", "en", "female")
    assert str(excinfo.value) == i18n.t("voice.tts.err_empty")

    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech.synthesize("hello", "fr", "female")
    assert str(excinfo.value) == i18n.t("voice.tts.err_lang")

    # 模型未就绪
    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech.synthesize("hello", "en", "female")
    assert str(excinfo.value) == i18n.t("voice.tts.err_not_ready")

    # 合成失败
    _ready_env(tmp_path)
    monkeypatch.setattr(local_speech, "_get_tts", lambda base, threads: _FakeTts(fail=True))
    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech.synthesize("hello", "en", "female")
    assert "boom" in str(excinfo.value)


# ---------------------------------------------------------------------------
# _get_tts / _rule_fsts_for
# ---------------------------------------------------------------------------
class _Cfg:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


def _fake_sherpa(engines_list, fail=False):
    def _make(cfg):
        if fail:
            raise RuntimeError("load failed")
        engines_list.append(cfg)
        return types.SimpleNamespace(cfg=cfg, sample_rate=24000)

    return types.SimpleNamespace(
        OfflineTtsConfig=_Cfg,
        OfflineTtsModelConfig=_Cfg,
        OfflineTtsKokoroModelConfig=_Cfg,
        OfflineTts=_make,
    )


def test_get_tts_builds_kokoro_config_and_copies_rules(tmp_path, monkeypatch):
    root = _ready_env(tmp_path)
    md = local_speech.tts_model_dir(str(root))
    monkeypatch.setattr(local_speech.tempfile, "gettempdir", lambda: str(tmp_path))
    made = []
    monkeypatch.setattr(local_speech, "load_sherpa", lambda base: _fake_sherpa(made))

    engine = local_speech._get_tts(str(root), 3)
    assert len(made) == 1
    cfg = made[0].kwargs
    assert cfg["max_num_sentences"] == 1
    rule_parts = cfg["rule_fsts"].split(",")
    assert len(rule_parts) == 3
    rule_dir = tmp_path / "deltos-tts-rules"
    for part in rule_parts:
        assert os.path.dirname(part) == str(rule_dir)
        assert os.path.isfile(part)
    assert open(rule_parts[0], "rb").read() == TTS_DATA["phone-zh.fst"]

    model_cfg = cfg["model"].kwargs
    assert model_cfg["num_threads"] == 3
    assert model_cfg["provider"] == "cpu"
    assert model_cfg["debug"] is False
    kokoro = model_cfg["kokoro"].kwargs
    assert kokoro["model"] == os.path.join(md, "model.onnx")
    assert kokoro["voices"] == os.path.join(md, "voices.bin")
    assert kokoro["tokens"] == os.path.join(md, "tokens.txt")
    assert kokoro["lexicon"] == os.path.join(md, "lexicon-us-en.txt") + "," + os.path.join(md, "lexicon-zh.txt")
    assert kokoro["data_dir"] == os.path.join(md, "espeak-ng-data")
    assert kokoro["dict_dir"] == os.path.join(md, "dict")

    # 缓存：同一目录与线程数只加载一次
    assert local_speech._get_tts(str(root), 3) is engine
    assert len(made) == 1
    local_speech._get_tts(str(root), 4)
    assert len(made) == 2


def test_get_tts_not_ready_and_failure(tmp_path, monkeypatch):
    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech._get_tts(str(tmp_path / "missing"), 2)
    assert str(excinfo.value) == i18n.t("voice.tts.err_not_ready")

    root = _ready_env(tmp_path)
    monkeypatch.setattr(local_speech.tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(local_speech, "load_sherpa", lambda base: _fake_sherpa([], fail=True))
    with pytest.raises(local_speech.LocalSpeechError) as excinfo:
        local_speech._get_tts(str(root), 2)
    assert "load failed" in str(excinfo.value)
    assert local_speech._TTS_ENGINES == {}


def test_rule_fsts_falls_back_to_relative_when_temp_not_ascii(tmp_path, monkeypatch):
    root = _ready_env(tmp_path)
    md = local_speech.tts_model_dir(str(root))
    chinese_temp = tmp_path / "临时目录"
    chinese_temp.mkdir()
    monkeypatch.setattr(local_speech.tempfile, "gettempdir", lambda: str(chinese_temp))
    rule_fsts, switch_dir = local_speech._rule_fsts_for(md)
    assert rule_fsts == ",".join(TTS_RULES)
    assert switch_dir == md


# ---------------------------------------------------------------------------
# 安装器 include_tts
# ---------------------------------------------------------------------------
def _tts_tar(entries=None, traversal=False, symlink=False) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tf:
        if traversal:
            info = tarfile.TarInfo("../evil.txt")
            data = b"evil"
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        elif symlink:
            info = tarfile.TarInfo(local_speech.TTS_MODEL_NAME + "/link")
            info.type = tarfile.SYMTYPE
            info.linkname = "target"
            tf.addfile(info)
        else:
            payload = {
                local_speech.TTS_MODEL_NAME + "/" + name: data
                for name, data in (entries or TTS_DATA).items()
            }
            payload[local_speech.TTS_MODEL_NAME + "/dict/placeholder"] = b"1"
            payload[local_speech.TTS_MODEL_NAME + "/espeak-ng-data/placeholder"] = b"2"
            for name, data in payload.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - BaseHTTPRequestHandler 接口
        server = self.server
        server.requested.append(self.path)  # type: ignore[attr-defined]
        data = server.files.get(self.path)  # type: ignore[attr-defined]
        if data is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_args):
        return


@pytest.fixture
def http_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.files = {}  # type: ignore[attr-defined]
    server.requested = []  # type: ignore[attr-defined]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


def _prepare_installer_env(monkeypatch, http_server):
    rt = _fake_runtime_zip()
    monkeypatch.setattr(local_speech, "RUNTIME_SIZE", len(rt))
    monkeypatch.setattr(local_speech, "RUNTIME_SHA256", hashlib.sha256(rt).hexdigest())
    base = "http://127.0.0.1:%d" % http_server.server_port
    http_server.files["/rt.zip"] = rt
    for name, data in _MODEL_DATA.items():
        http_server.files["/m/" + name] = data
    return base


def test_installer_include_tts_downloads_and_extracts(monkeypatch, http_server):
    base = _prepare_installer_env(monkeypatch, http_server)
    tts_tar = _tts_tar()
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SIZE", len(tts_tar))
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SHA256", hashlib.sha256(tts_tar).hexdigest())
    http_server.files["/tts.tar.bz2"] = tts_tar

    events = []
    installer = local_speech.SpeechAssetsInstaller(
        progress=events.append,
        runtime_urls=[base + "/rt.zip"],
        model_urls=[base + "/m/{name}"],
        include_tts=True,
        tts_urls=[base + "/tts.tar.bz2"],
    )
    st = installer.run()
    assert st["ready"] is True
    assert st["tts_ready"] is True
    root = local_speech.models_root()
    assert local_speech.tts_ready(root) is True
    md = local_speech.tts_model_dir(root)
    assert open(os.path.join(md, "model.onnx"), "rb").read() == TTS_DATA["model.onnx"]
    assert os.path.isdir(os.path.join(md, "dict"))
    assert not os.path.exists(os.path.join(root, local_speech.TTS_ARCHIVE_NAME))
    assert not os.path.exists(md + ".tmp")
    assert any(
        e["phase"] == "extract" and e["filename"] == local_speech.TTS_ARCHIVE_NAME for e in events
    )
    assert events[-1]["done"] == events[-1]["total"]
    assert events[-1]["total"] == len(http_server.files["/rt.zip"]) + sum(
        len(d) for d in _MODEL_DATA.values()
    ) + len(tts_tar)


def test_installer_without_include_tts_skips_tts(monkeypatch, http_server):
    base = _prepare_installer_env(monkeypatch, http_server)
    tts_tar = _tts_tar()
    http_server.files["/tts.tar.bz2"] = tts_tar
    installer = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/rt.zip"],
        model_urls=[base + "/m/{name}"],
        tts_urls=[base + "/tts.tar.bz2"],
    )
    st = installer.run()
    assert st["ready"] is True
    assert st["tts_ready"] is False
    assert "/tts.tar.bz2" not in http_server.requested


def test_installer_skips_tts_when_already_ready(monkeypatch, http_server):
    base = _prepare_installer_env(monkeypatch, http_server)
    root = local_speech.models_root()
    _install_ready_assets(root)
    _write_tts(root)
    http_server.files["/tts.tar.bz2"] = _tts_tar()
    installer = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/missing.zip"],
        model_urls=[base + "/missing/{name}"],
        include_tts=True,
        tts_urls=[base + "/tts.tar.bz2"],
    )
    st = installer.run()
    assert st["tts_ready"] is True
    assert "/tts.tar.bz2" not in http_server.requested


@pytest.mark.parametrize("bad", ["traversal", "symlink"])
def test_installer_rejects_unsafe_tts_archive(monkeypatch, http_server, bad):
    base = _prepare_installer_env(monkeypatch, http_server)
    tts_tar = _tts_tar(traversal=(bad == "traversal"), symlink=(bad == "symlink"))
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SIZE", len(tts_tar))
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SHA256", hashlib.sha256(tts_tar).hexdigest())
    http_server.files["/tts.tar.bz2"] = tts_tar
    installer = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/rt.zip"],
        model_urls=[base + "/m/{name}"],
        include_tts=True,
        tts_urls=[base + "/tts.tar.bz2"],
    )
    with pytest.raises(local_speech.DownloadError) as excinfo:
        installer.run()
    assert str(excinfo.value) == i18n.t("voice.local.err_layout")
    root = local_speech.models_root()
    assert not os.path.exists(os.path.join(str(root), "evil.txt"))
    assert not os.path.exists(local_speech.tts_model_dir(str(root)))
    assert not os.path.exists(os.path.join(str(root), local_speech.TTS_ARCHIVE_NAME))


def test_installer_rejects_tts_archive_missing_model_dir(monkeypatch, http_server):
    base = _prepare_installer_env(monkeypatch, http_server)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tf:
        info = tarfile.TarInfo("wrong-dir/file.txt")
        data = b"x"
        info.size = len(data)
        tf.addfile(info, io.BytesIO(data))
    tts_tar = buf.getvalue()
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SIZE", len(tts_tar))
    monkeypatch.setattr(local_speech, "TTS_ARCHIVE_SHA256", hashlib.sha256(tts_tar).hexdigest())
    http_server.files["/tts.tar.bz2"] = tts_tar
    installer = local_speech.SpeechAssetsInstaller(
        runtime_urls=[base + "/rt.zip"],
        model_urls=[base + "/m/{name}"],
        include_tts=True,
        tts_urls=[base + "/tts.tar.bz2"],
    )
    with pytest.raises(local_speech.DownloadError) as excinfo:
        installer.run()
    assert str(excinfo.value) == i18n.t("voice.local.err_layout")


# ---------------------------------------------------------------------------
# speech：合成封装与 PlaySoundW 播放
# ---------------------------------------------------------------------------
def test_speech_synthesize_speech_delegates_and_wraps(monkeypatch):
    calls = []
    monkeypatch.setattr(
        local_speech,
        "synthesize",
        lambda text, lang, voice, local_cfg: (calls.append((text, lang, voice, local_cfg)), b"WAV")[1],
    )
    out = speech.synthesize_speech("hello", "en", "male", {"local": {"threads": 3}})
    assert out == b"WAV"
    assert calls == [("hello", "en", "male", {"threads": 3})]

    speech.synthesize_speech("hi", "en", "female", None)
    assert calls[-1] == ("hi", "en", "female", {})

    def _fail(*_a):
        raise local_speech.LocalSpeechError("未安装")

    monkeypatch.setattr(local_speech, "synthesize", _fail)
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.synthesize_speech("hello", "en", "female", {})
    assert str(excinfo.value) == "未安装"


class _FakeWinmm:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def PlaySoundW(self, sound, module, flags):
        self.calls.append((sound, module, flags))
        return 1 if self.ok else 0


def test_play_wav_and_stop_playback(monkeypatch):
    fake = _FakeWinmm()
    monkeypatch.setattr(speech, "_winmm", lambda: fake)
    speech._PLAY_BUFFER = None

    speech.play_wav(b"")
    assert fake.calls == []

    speech.play_wav(b"RIFF1234")
    assert len(fake.calls) == 2
    assert fake.calls[0] == (None, None, 0)
    sound, module, flags = fake.calls[1]
    assert sound is not None and module is None
    assert flags == (speech._SND_MEMORY | speech._SND_ASYNC | speech._SND_NODEFAULT)
    assert speech._PLAY_BUFFER is not None

    speech.stop_playback()
    assert fake.calls[-1] == (None, None, 0)
    assert speech._PLAY_BUFFER is None


def test_play_wav_failure_raises(monkeypatch):
    monkeypatch.setattr(speech, "_winmm", lambda: _FakeWinmm(ok=False))
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.play_wav(b"RIFF1234")
    assert i18n.t("voice.tts.err_failed", error="PlaySoundW failed") == str(excinfo.value)
    speech._PLAY_BUFFER = None


# ---------------------------------------------------------------------------
# 语音设置对话框：朗读分组
# ---------------------------------------------------------------------------
def _speech_cfg(tts=None):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG["speech"])
    if tts is not None:
        cfg["tts"] = dict(tts)
    return cfg


def test_settings_dialog_tts_controls_and_save(qapp, tmp_path):
    dialog = ui_speech.SpeechSettingsDialog(None, _speech_cfg({"enabled": True, "voice": "female"}), "apple")
    assert dialog._tts_enabled.isChecked() is True
    assert [dialog._voice_combo.itemData(i) for i in range(dialog._voice_combo.count())] == ["female", "male"]
    assert dialog._voice_combo.currentData() == "female"
    assert dialog._tts_status.text() == i18n.t(
        "voice.tts.missing", size=local_speech.format_size(local_speech.TTS_ARCHIVE_SIZE)
    )

    dialog._tts_enabled.setChecked(False)
    dialog._voice_combo.setCurrentIndex(dialog._voice_combo.findData("male"))
    assert dialog.save() is True
    result = dialog.result_settings()
    assert result["tts"] == {"enabled": False, "voice": "male"}
    assert result["local"] == dialog._local_settings()
    dialog.deleteLater()
    qapp.processEvents()


def test_settings_dialog_loads_tts_pref(qapp):
    dialog = ui_speech.SpeechSettingsDialog(None, _speech_cfg({"enabled": False, "voice": "male"}), "apple")
    assert dialog._tts_enabled.isChecked() is False
    assert dialog._voice_combo.currentData() == "male"
    dialog.deleteLater()
    qapp.processEvents()


def test_settings_dialog_refreshes_tts_ready_and_remove_button(qapp, tmp_path):
    root = tmp_path / "models"
    _write_tts(root)  # 仅朗读模型就绪，运行时与识别模型缺失
    dialog = ui_speech.SpeechSettingsDialog(None, _speech_cfg(), "apple")
    assert dialog._tts_status.text() == i18n.t("voice.tts.ready", model=local_speech.TTS_MODEL_NAME)
    assert dialog._rm_btn.isEnabled() is True
    assert dialog._local_status.text() == i18n.t(
        "voice.settings.local_missing", size=local_speech.format_size(local_speech.TOTAL_DOWNLOAD_SIZE)
    )
    dialog.deleteLater()
    qapp.processEvents()


class _FakeSignal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)


class _FakeWorker:
    instances = []

    def __init__(self, installer, parent=None):
        self.installer = installer
        self.progressed = _FakeSignal()
        self.succeeded = _FakeSignal()
        self.failed = _FakeSignal()
        self.cancelled = _FakeSignal()
        self.started = False
        _FakeWorker.instances.append(self)

    def start(self):
        self.started = True

    def isRunning(self):
        return False

    def cancel(self):
        pass

    def wait(self, timeout=None):
        return True


def test_settings_dialog_download_requests_tts(qapp, tmp_path, monkeypatch):
    _FakeWorker.instances = []
    monkeypatch.setattr(ui_speech, "_InstallWorker", _FakeWorker)
    dialog = ui_speech.SpeechSettingsDialog(None, _speech_cfg(), "apple")
    dialog._on_download_clicked()
    assert len(_FakeWorker.instances) == 1
    worker = _FakeWorker.instances[0]
    assert worker.started is True
    assert worker.installer._include_tts is True
    assert dialog._dl_progress.isHidden() is False
    dialog._worker = None
    dialog.deleteLater()
    qapp.processEvents()


def test_setup_dialog_download_requests_tts(qapp, tmp_path, monkeypatch):
    _FakeWorker.instances = []
    monkeypatch.setattr(ui_speech, "_InstallWorker", _FakeWorker)
    dialog = ui_speech.SpeechSetupDialog(None, _speech_cfg(), "apple")
    dialog._on_download_clicked()
    assert len(_FakeWorker.instances) == 1
    assert _FakeWorker.instances[0].installer._include_tts is True
    dialog._worker = None
    dialog.deleteLater()
    qapp.processEvents()


def test_apply_progress_updates_bar_and_label(qapp):
    bar = QProgressBar()
    bar.setRange(0, ui_speech._PROGRESS_MAX)
    label = QLabel("")
    ui_speech._apply_progress(
        bar,
        label,
        "voice.setup",
        {"phase": "tts", "filename": "kokoro.tar.bz2", "done": 500, "total": 1000, "speed": 10},
    )
    assert bar.value() == 500
    assert "kokoro.tar.bz2" in label.text()
    ui_speech._apply_progress(bar, label, "voice.setup", {"phase": "extract"})
    assert label.text() == i18n.t("voice.setup.extract")
    ui_speech._apply_progress(bar, label, "voice.setup", {"phase": "done"})
    assert bar.value() == ui_speech._PROGRESS_MAX
    assert label.text() == i18n.t("voice.setup.done")
    bar.deleteLater()
    label.deleteLater()
    qapp.processEvents()
