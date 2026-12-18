"""语音输入模块（speech.py）单元测试：语言映射、引擎配置、识别请求、WAV 封装、录音器。"""

from __future__ import annotations

import ctypes
import io
import wave

import pytest
import requests

import i18n
import speech


@pytest.fixture(autouse=True)
def _reset_speech(tmp_path, monkeypatch):
    """每个用例前后都恢复默认语音引擎配置，并把模型目录指向空临时目录，避免互相污染。"""
    monkeypatch.setenv("DELTOS_MODELS_DIR", str(tmp_path / "no-models"))
    speech.reset_speech_engines()
    yield
    speech.reset_speech_engines()


# ---------------------------------------------------------------------------
# 语言映射
# ---------------------------------------------------------------------------
def test_language_for_maps_all_app_languages():
    assert speech.language_for("zh-CN") == "zh"
    assert speech.language_for("zh-TW") == "zh"
    assert speech.language_for("fil") == "tl"
    assert speech.language_for("ar") == "ar"
    assert speech.language_for("hi") == "hi"
    assert speech.language_for("tr") == "tr"
    assert speech.language_for("bn") == "bn"
    assert speech.language_for("") == ""
    assert speech.language_for("  ") == ""
    # 未知代码原样返回
    assert speech.language_for("xx") == "xx"


def test_every_engine_language_has_speech_code():
    import engines

    for code in engines.LANGUAGES:
        mapped = speech.language_for(code)
        assert mapped and len(mapped) == 2, (code, mapped)


# ---------------------------------------------------------------------------
# 引擎配置
# ---------------------------------------------------------------------------
def test_configure_defaults_has_local_and_openai_but_unavailable():
    warnings = speech.configure_speech({})
    assert warnings == []
    assert list(speech.SPEECH_ENGINES) == ["local", "openai"]
    engine = speech.SPEECH_ENGINES["openai"]
    assert engine.available() is False  # 默认 api.openai.com 且没填 api_key
    local = speech.SPEECH_ENGINES["local"]
    assert local.available() is False  # 模型目录为空：本地引擎不可用
    assert speech.available_engines() == []
    assert speech.max_record_seconds() == 0


def test_openai_available_with_key_or_local_url():
    speech.configure_speech({"openai": {"api_key": "sk-test", "model": "whisper-1"}})
    assert speech.SPEECH_ENGINES["openai"].available() is True
    speech.configure_speech(
        {"openai": {"base_url": "http://127.0.0.1:8080/v1", "model": "whisper-1"}}
    )
    assert speech.SPEECH_ENGINES["openai"].available() is True
    speech.configure_speech(
        {"openai": {"base_url": "http://localhost:8080/v1", "model": ""}}
    )
    assert speech.SPEECH_ENGINES["openai"].available() is False  # 缺 model
    speech.configure_speech({"openai": {"base_url": "", "api_key": "k", "model": "m"}})
    assert speech.SPEECH_ENGINES["openai"].available() is False  # 缺 base_url


def test_openai_endpoint_appends_transcriptions_once():
    engine = speech.OpenAISpeechEngine({"base_url": "https://api.example.com/v1/"})
    assert engine.endpoint() == "https://api.example.com/v1/audio/transcriptions"
    engine.apply_settings({"base_url": "https://api.example.com/v1/audio/transcriptions"})
    assert engine.endpoint() == "https://api.example.com/v1/audio/transcriptions"


def test_max_seconds_is_clamped_and_used_by_max_record_seconds():
    speech.configure_speech(
        {"openai": {"api_key": "k", "model": "m", "max_seconds": 1}}
    )
    assert speech.max_record_seconds() == speech.MIN_MAX_SECONDS == 5
    speech.configure_speech(
        {"openai": {"api_key": "k", "model": "m", "max_seconds": 999}}
    )
    assert speech.max_record_seconds() == speech.MAX_MAX_SECONDS == 300
    speech.configure_speech(
        {"openai": {"api_key": "k", "model": "m", "max_seconds": "abc"}}
    )
    assert speech.max_record_seconds() == speech.DEFAULT_MAX_SECONDS == 60
    speech.configure_speech(
        {"openai": {"api_key": "k", "model": "m", "max_seconds": 25}}
    )
    assert speech.max_record_seconds() == 25


def test_configure_speech_custom_engine_validation_warnings():
    custom = [
        "not-a-dict",
        {"key": "BadKey", "type": "openai", "url": "https://x.test", "model": "m"},
        {"key": "openai", "type": "openai", "url": "https://x.test", "model": "m"},
        {"key": "a", "type": "openai", "url": "https://x.test", "model": "m"},
        {"key": "dup", "type": "openai", "url": "https://x.test", "model": "m"},
        {"key": "dup", "type": "openai", "url": "https://x.test", "model": "m"},
        {"key": "bad_type", "type": "grpc", "url": "https://x.test"},
        {"key": "bad_url", "type": "generic", "url": "ftp://x.test"},
        {"key": "no_model", "type": "openai", "url": "https://x.test"},
        {"key": "good_openai", "name": "自建 Whisper", "type": "openai",
         "url": "https://x.test/v1", "model": "whisper-1", "api_key": "k", "max_seconds": 40},
        {"key": "good_generic", "name": "FunASR", "type": "generic",
         "url": "http://127.0.0.1:9000/asr", "fields": {"hotword": "CC"}},
    ]
    warnings = speech.configure_speech({"engine": "good_openai", "custom_engines": custom})
    assert len(warnings) == 8
    assert list(speech.SPEECH_ENGINES) == ["local", "openai", "dup", "good_openai", "good_generic"]
    assert speech.available_engines() == ["good_openai", "good_generic"]
    assert speech.max_record_seconds() == 40
    assert speech.speech_engine_label("good_openai") == "自建 Whisper"
    assert speech.speech_engine_label("missing", "fallback") == "fallback"


def test_unknown_preferred_engine_falls_back_to_auto():
    warnings = speech.configure_speech(
        {"engine": "no_such_engine", "openai": {"api_key": "k", "model": "m"}}
    )
    assert warnings == []
    assert speech.available_engines() == ["openai"]


def test_speech_engine_label_follows_ui_language():
    assert speech.speech_engine_label("openai") == "OpenAI 语音"
    i18n.set_language("en")
    assert speech.speech_engine_label("openai") == "OpenAI Speech"


# ---------------------------------------------------------------------------
# 识别请求（替身 Session，不联网）
# ---------------------------------------------------------------------------
class FakeResponse:
    def __init__(self, status=200, payload=None, text="", json_error=False):
        self.status_code = status
        self._payload = payload
        self.text = text
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise ValueError("not json")
        return self._payload


class FakeSession:
    def __init__(self, response=None, exc=None):
        self.response = response
        self.exc = exc
        self.calls = []
        self.trust_env = True

    def post(self, url, **kwargs):
        self.calls.append({"url": url, "kwargs": kwargs})
        if self.exc is not None:
            raise self.exc
        return self.response


def install_session(monkeypatch, session):
    monkeypatch.setattr(speech, "_speech_session", lambda: session)
    return session


WAV = b"RIFF" + b"\x00" * 60


def test_transcribe_openai_posts_multipart_with_auth_and_fields(monkeypatch):
    session = install_session(
        monkeypatch, FakeSession(FakeResponse(200, {"text": "  你好世界  "}))
    )
    speech.configure_speech(
        {
            "openai": {
                "base_url": "https://api.example.com/v1",
                "api_key": "sk-abc",
                "model": "whisper-1",
                "language": "zh",
                "timeout": 30,
            }
        }
    )
    result = speech.transcribe(WAV)
    assert result.text == "你好世界"
    assert result.engine_key == "openai"
    assert result.engine_label == "OpenAI 语音"
    assert result.elapsed_ms >= 0
    call = session.calls[0]
    assert call["url"] == "https://api.example.com/v1/audio/transcriptions"
    kwargs = call["kwargs"]
    assert kwargs["headers"] == {"Authorization": "Bearer sk-abc"}
    assert kwargs["data"] == {
        "model": "whisper-1",
        "response_format": "json",
        "language": "zh",
    }
    assert kwargs["timeout"] == 30.0
    filename, payload, mimetype = kwargs["files"]["file"]
    assert filename == "speech.wav" and payload == WAV and mimetype == "audio/wav"


def test_transcribe_language_argument_overrides_config(monkeypatch):
    session = install_session(monkeypatch, FakeSession(FakeResponse(200, {"text": "hi"})))
    speech.configure_speech(
        {"openai": {"api_key": "k", "model": "m", "language": "zh"}}
    )
    speech.transcribe(WAV, language="en")
    assert session.calls[0]["kwargs"]["data"]["language"] == "en"


def test_transcribe_without_language_omits_field(monkeypatch):
    session = install_session(monkeypatch, FakeSession(FakeResponse(200, {"text": "hi"})))
    speech.configure_speech({"openai": {"api_key": "k", "model": "m", "language": ""}})
    speech.transcribe(WAV)
    assert "language" not in session.calls[0]["kwargs"]["data"]


def test_local_openai_engine_needs_no_authorization_header(monkeypatch):
    session = install_session(monkeypatch, FakeSession(FakeResponse(200, {"text": "ok"})))
    speech.configure_speech(
        {"openai": {"base_url": "http://127.0.0.1:8080/v1", "model": "whisper-1"}}
    )
    assert speech.transcribe(WAV).text == "ok"
    assert session.calls[0]["kwargs"]["headers"] == {}


def test_transcribe_error_branches(monkeypatch):
    speech.configure_speech({"openai": {"api_key": "k", "model": "m"}})

    # 超时
    install_session(monkeypatch, FakeSession(exc=requests.Timeout("slow")))
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.transcribe(WAV)
    assert "超时" in str(excinfo.value)

    # 网络错误
    install_session(monkeypatch, FakeSession(exc=requests.ConnectionError("down")))
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.transcribe(WAV)
    assert "请求失败" in str(excinfo.value)

    # HTTP 非 2xx
    install_session(
        monkeypatch, FakeSession(FakeResponse(401, text="invalid api key\nline2"))
    )
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.transcribe(WAV)
    assert "HTTP 401" in str(excinfo.value) and "invalid api key" in str(excinfo.value)

    # 返回空文本
    install_session(monkeypatch, FakeSession(FakeResponse(200, {"text": "   "})))
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.transcribe(WAV)
    assert "未识别到语音内容" in str(excinfo.value)

    # 服务直接返回纯文本
    install_session(
        monkeypatch, FakeSession(FakeResponse(200, text="  plain text result \n", json_error=True))
    )
    assert speech.transcribe(WAV).text == "plain text result"


def test_generic_custom_engine_uses_custom_fields_and_response_path(monkeypatch):
    session = install_session(
        monkeypatch,
        FakeSession(FakeResponse(200, {"data": {"result": [{"text": "识别结果"}]}})),
    )
    speech.configure_speech(
        {
            "custom_engines": [
                {
                    "key": "funasr",
                    "name": "FunASR",
                    "type": "generic",
                    "url": "http://127.0.0.1:9000/asr",
                    "headers": {"X-Token": "t"},
                    "fields": {"lang": "{language}", "mode": "fast"},
                    "file_field": "audio",
                    "response_path": "data.result.0.text",
                    "max_seconds": 30,
                }
            ]
        }
    )
    result = speech.transcribe(WAV, preferred="funasr", language="zh")
    assert result.text == "识别结果"
    assert result.engine_key == "funasr"
    assert result.engine_label == "FunASR"
    kwargs = session.calls[0]["kwargs"]
    assert session.calls[0]["url"] == "http://127.0.0.1:9000/asr"
    assert kwargs["headers"] == {"X-Token": "t"}
    assert kwargs["data"] == {"lang": "zh", "mode": "fast"}
    assert kwargs["files"]["audio"][0] == "speech.wav"


def test_custom_openai_type_appends_path_and_adds_auth(monkeypatch):
    session = install_session(monkeypatch, FakeSession(FakeResponse(200, {"text": "ok"})))
    speech.configure_speech(
        {
            "custom_engines": [
                {
                    "key": "groqish",
                    "type": "openai",
                    "url": "https://api.groq.com/openai/v1/",
                    "api_key": "gk",
                    "model": "whisper-large-v3",
                    "max_seconds": 45,
                }
            ]
        }
    )
    result = speech.transcribe(WAV, preferred="groqish")
    assert result.engine_key == "groqish"
    call = session.calls[0]
    assert call["url"] == "https://api.groq.com/openai/v1/audio/transcriptions"
    assert call["kwargs"]["headers"]["Authorization"] == "Bearer gk"
    assert call["kwargs"]["data"]["model"] == "whisper-large-v3"


def test_transcribe_falls_back_to_next_engine(monkeypatch):
    speech.configure_speech(
        {
            "engine": "primary",
            "custom_engines": [
                {"key": "primary", "type": "generic", "url": "http://127.0.0.1:1/a"},
                {"key": "secondary", "type": "generic", "url": "http://127.0.0.1:1/b"},
            ],
        }
    )
    responses = [
        FakeResponse(500, text="server error"),
        FakeResponse(200, {"text": "来自备用引擎"}),
    ]
    session = FakeSession()
    session.post = lambda url, **kw: (
        session.calls.append({"url": url, "kwargs": kw}) or responses.pop(0)
    )
    install_session(monkeypatch, session)
    result = speech.transcribe(WAV)
    assert result.text == "来自备用引擎"
    assert result.engine_key == "secondary"
    assert [c["url"] for c in session.calls] == [
        "http://127.0.0.1:1/a",
        "http://127.0.0.1:1/b",
    ]


def test_transcribe_without_available_engine_or_audio_raises():
    with pytest.raises(speech.SpeechError) as excinfo:
        speech.transcribe(WAV)
    assert "未配置语音识别引擎" in str(excinfo.value)

    speech.configure_speech({"openai": {"api_key": "k", "model": "m"}})
    for bad in (b"", b"RIFF" + b"\x00" * 20, b"RIFF" + b"\x00" * 40):
        with pytest.raises(speech.SpeechError) as excinfo:
            speech.transcribe(bad)
        assert "没有录到声音" in str(excinfo.value)


# ---------------------------------------------------------------------------
# WAV 封装
# ---------------------------------------------------------------------------
def test_wav_from_pcm_has_valid_header_and_frames():
    pcm = b"\x01\x00\x02\x00" * 800  # 1600 采样 = 0.1s @ 16kHz
    wav = speech.wav_from_pcm(pcm)
    assert wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav), "rb") as reader:
        assert reader.getnchannels() == speech.CHANNELS == 1
        assert reader.getsampwidth() == speech.SAMPLE_WIDTH == 2
        assert reader.getframerate() == speech.SAMPLE_RATE == 16000
        assert reader.getnframes() == 1600
        assert reader.readframes(1600) == pcm


# ---------------------------------------------------------------------------
# 录音器（替身 winmm）
# ---------------------------------------------------------------------------
class FakeWinmm:
    """模拟 winmm waveIn*：waveInReset 时把 PCM 写进录音缓冲并设置 dwBytesRecorded。"""

    def __init__(self, open_error=0, pcm=b""):
        self.open_error = open_error
        self.pcm = pcm
        self.calls = []
        self.header_ptr = None
        self.header_size = 0

    def waveInOpen(self, phandle, device, fmt, callback, inst, flags):
        self.calls.append("open")
        if self.open_error:
            return self.open_error
        phandle._obj.value = 0x1234
        return 0

    def waveInPrepareHeader(self, handle, pheader, size):
        self.calls.append("prepare")
        self.header_ptr = pheader
        self.header_size = size
        return 0

    def waveInAddBuffer(self, handle, pheader, size):
        self.calls.append("add")
        return 0

    def waveInStart(self, handle):
        self.calls.append("start")
        return 0

    def waveInStop(self, handle):
        self.calls.append("stop")
        return 0

    def waveInReset(self, handle):
        self.calls.append("reset")
        if self.header_ptr is not None and self.pcm:
            _fmt, WAVEHDR = speech._wave_structs()
            header = ctypes.cast(self.header_ptr, ctypes.POINTER(WAVEHDR)).contents
            ctypes.memmove(header.lpData, self.pcm, len(self.pcm))
            header.dwBytesRecorded = len(self.pcm)
        return 0

    def waveInUnprepareHeader(self, handle, pheader, size):
        self.calls.append("unprepare")
        return 0

    def waveInClose(self, handle):
        self.calls.append("close")
        return 0


def test_recorder_records_pcm_and_returns_wav(monkeypatch):
    pcm = b"\x10\x00\x20\x00" * 1600
    fake = FakeWinmm(pcm=pcm)
    monkeypatch.setattr(speech, "_WINMM", fake)

    rec = speech.AudioRecorder()
    assert rec.is_recording is False
    assert rec.elapsed() == 0.0
    rec.start(max_seconds=10)
    assert rec.is_recording is True
    assert rec.elapsed() >= 0.0
    wav = rec.stop()
    assert rec.is_recording is False
    assert wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav), "rb") as reader:
        assert reader.getframerate() == speech.SAMPLE_RATE
        assert reader.readframes(reader.getnframes()) == pcm
    assert fake.calls[:4] == ["open", "prepare", "add", "start"]
    assert fake.calls[-4:] == ["stop", "reset", "unprepare", "close"]
    # 再次 stop 无副作用
    assert rec.stop() == b""


def test_recorder_cancel_discards_audio(monkeypatch):
    fake = FakeWinmm(pcm=b"\x01\x00" * 800)
    monkeypatch.setattr(speech, "_WINMM", fake)
    rec = speech.AudioRecorder()
    rec.start(max_seconds=5)
    rec.cancel()
    assert rec.is_recording is False
    assert rec.stop() == b""
    assert "close" in fake.calls


def test_recorder_without_audio_returns_empty(monkeypatch):
    fake = FakeWinmm(pcm=b"")
    monkeypatch.setattr(speech, "_WINMM", fake)
    rec = speech.AudioRecorder()
    rec.start(max_seconds=5)
    assert rec.stop() == b""


def test_recorder_open_failure_raises_speech_error(monkeypatch):
    monkeypatch.setattr(speech, "_WINMM", FakeWinmm(open_error=5))
    rec = speech.AudioRecorder()
    with pytest.raises(speech.SpeechError) as excinfo:
        rec.start(max_seconds=5)
    assert "错误码 5" in str(excinfo.value)
    assert rec.is_recording is False
