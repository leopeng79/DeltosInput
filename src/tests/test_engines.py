"""翻译引擎层单元测试（完全离线，用 FakeSession 伪造 requests）。

覆盖：四个引擎的请求构造与响应解析、错误分支、语言检测、分句切块、
translate_with_fallback 的自动回退与 LRU 缓存。
"""

from __future__ import annotations

import time

import pytest
import requests

import engines
import i18n


# ---------------------------------------------------------------------------
# 测试替身
# ---------------------------------------------------------------------------
class FakeResponse:
    """最小化的 requests.Response 替身。"""

    def __init__(self, data=None, status_code=200, json_exc=None):
        self._data = data
        self.status_code = status_code
        self._json_exc = json_exc

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("HTTP %d" % self.status_code)

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        return self._data


class FakeSession:
    """记录调用并按顺序返回预置响应的 requests.Session 替身。"""

    def __init__(self, *responses):
        self.calls = []
        self._responses = list(responses)

    def _next(self):
        if not self._responses:
            raise AssertionError("未预期的网络请求：%r" % (self.calls[-1],))
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]

    def post(self, url, **kwargs):
        self.calls.append(dict(kwargs, method="post", url=url))
        result = self._next()
        if isinstance(result, BaseException):
            raise result
        return result

    def get(self, url, **kwargs):
        self.calls.append(dict(kwargs, method="get", url=url))
        result = self._next()
        if isinstance(result, BaseException):
            raise result
        return result


class FakeEngine:
    """可控的翻译引擎替身（用于回退 / 缓存 / GUI 测试）。"""

    def __init__(self, key, label, result="", exc=None, delay=0.0, available=True):
        self.key = key
        self.label = label
        self._result = result
        self._exc = exc
        self._delay = delay
        self._available = available
        self.calls = []

    def available(self):
        return self._available

    def translate(self, text, src, tgt):
        self.calls.append((text, src, tgt))
        if self._delay:
            time.sleep(self._delay)
        if self._exc is not None:
            raise self._exc
        if callable(self._result):
            return self._result(text)
        return self._result


@pytest.fixture(autouse=True)
def _isolate_engine_state():
    """每个用例前后清空缓存并重置 OpenAI 配置，避免用例间串味。"""
    engines.clear_cache()
    engines.reset_engine_health()
    engines.configure_openai(None)
    yield
    engines.clear_cache()
    engines.reset_engine_health()
    engines.configure_openai(None)


@pytest.fixture
def fake_session(monkeypatch):
    """安装 FakeSession 的工厂函数。"""

    def _install(*responses):
        session = FakeSession(*responses)
        monkeypatch.setattr(engines, "_session", lambda: session)
        return session

    return _install


# ---------------------------------------------------------------------------
# detect_lang
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "text, expected",
    [
        ("你好世界", "zh-CN"),
        ("Hello world", "en"),
        ("", "en"),
        ("   ", "en"),
        ("Hello 世界", "zh-CN"),
        ("123456", "en"),
        ("翻译", "zh-CN"),
    ],
)
def test_detect_lang(text, expected):
    assert engines.detect_lang(text) == expected


def test_detect_lang_none_safe():
    assert engines.detect_lang(None) == "en"


# ---------------------------------------------------------------------------
# split_sentences / chunk_text
# ---------------------------------------------------------------------------
def test_split_sentences_chinese_and_english():
    assert engines.split_sentences("你好。世界！") == ["你好。", "世界！"]
    assert engines.split_sentences("Hello world. Nice day.") == [
        "Hello world.",
        "Nice day.",
    ]
    assert engines.split_sentences("第一行\n第二行") == ["第一行\n", "第二行"]
    assert engines.split_sentences("") == []
    assert engines.split_sentences("   ") == []


def test_chunk_text_empty_input_returns_empty_list():
    assert engines.chunk_text("") == []
    assert engines.chunk_text("   \n  ") == []


def test_chunk_text_merges_sentences_and_keeps_punctuation():
    text = "第一句。第二句！第三句？"
    chunks = engines.chunk_text(text, limit=100)
    assert chunks == [text]


def test_chunk_text_respects_char_limit():
    text = "。".join("这是第%d句话" % i for i in range(1, 21)) + "。"
    chunks = engines.chunk_text(text, limit=40)
    assert "".join(chunks) == text
    assert all(len(chunk) <= 40 for chunk in chunks)
    assert len(chunks) > 1


def test_chunk_text_mymemory_byte_limit_long_chinese_sentences():
    text = "".join("第%d句话说明了一个事实。" % i for i in range(1, 41))
    chunks = engines.chunk_text(
        text, limit=engines.MYMEMORY_CHUNK_LIMIT, by_bytes=True
    )
    assert "".join(chunks) == text
    assert all(len(chunk.encode("utf-8")) <= 450 for chunk in chunks)
    assert len(chunks) > 1


def test_chunk_text_hard_cuts_unpunctuated_overlong_text():
    text = "啊" * 400  # 1200 字节，且没有任何标点
    chunks = engines.chunk_text(text, limit=450, by_bytes=True)
    assert "".join(chunks) == text
    assert all(len(chunk.encode("utf-8")) <= 450 for chunk in chunks)
    assert len(chunks) == 3


def test_chunk_text_limit_floor_is_safe():
    """limit 过小时会被抬到 16，保证不会死循环或产出空块。"""
    chunks = engines.chunk_text("一句话。" * 5, limit=1)
    assert all(chunk for chunk in chunks)
    assert "".join(chunks) == "一句话。" * 5


# ---------------------------------------------------------------------------
# 彩云小译
# ---------------------------------------------------------------------------
def test_caiyun_request_construction(fake_session):
    session = fake_session(FakeResponse({"rc": 0, "target": ["Hello world"]}))
    result = engines.CaiyunEngine().translate("你好世界", "zh-CN", "en")

    assert result == "Hello world"
    assert len(session.calls) == 1
    call = session.calls[0]
    assert call["method"] == "post"
    assert call["url"] == engines.CaiyunEngine.url
    assert call["json"]["source"] == ["你好世界"]
    assert call["json"]["trans_type"] == "zh2en"
    assert call["json"]["detect"] is True
    assert call["json"]["request_id"].startswith("bxby-")
    assert call["headers"]["x-authorization"] == engines.CaiyunEngine.token
    assert call["headers"]["Content-Type"] == "application/json"


def test_caiyun_english_to_chinese_trans_type(fake_session):
    session = fake_session(FakeResponse({"rc": 0, "target": ["你好世界"]}))
    assert engines.CaiyunEngine().translate("Hello world", "en", "zh-CN") == "你好世界"
    assert session.calls[0]["json"]["trans_type"] == "en2zh"


def test_caiyun_auto_source_detection(fake_session):
    session = fake_session(FakeResponse({"rc": 0, "target": ["Hello"]}))
    engines.CaiyunEngine().translate("你好", "auto", "en")
    assert session.calls[0]["json"]["trans_type"] == "zh2en"


def test_caiyun_multiline_target_joined_with_newline(fake_session):
    fake_session(FakeResponse({"rc": 0, "target": ["line one", "line two"]}))
    assert engines.CaiyunEngine().translate("第一行\n第二行", "zh-CN", "en") == (
        "line one\nline two"
    )


def test_caiyun_nonzero_rc_raises(fake_session):
    fake_session(FakeResponse({"rc": 1001, "target": ["ignored"]}))
    with pytest.raises(engines.EngineError, match="rc=1001"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")


def test_caiyun_missing_target_raises(fake_session):
    fake_session(FakeResponse({"rc": 0}))
    with pytest.raises(engines.EngineError, match="未返回译文"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")


def test_caiyun_http_error_wrapped(fake_session):
    fake_session(FakeResponse(status_code=500))
    with pytest.raises(engines.EngineError, match="彩云小译请求失败"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")


def test_caiyun_invalid_json_wrapped(fake_session):
    fake_session(FakeResponse(json_exc=ValueError("no json")))
    with pytest.raises(engines.EngineError, match="响应无法解析"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")


def test_caiyun_network_exception_wrapped(fake_session):
    fake_session(requests.ConnectionError("connection aborted"))
    with pytest.raises(engines.EngineError, match="彩云小译请求失败"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")


def test_caiyun_chunks_long_text(monkeypatch, fake_session):
    monkeypatch.setattr(engines.CaiyunEngine, "chunk_limit", 40)
    text = "。".join("第%d句话" % i for i in range(1, 13)) + "。"
    session = fake_session(
        FakeResponse({"rc": 0, "target": ["A"]}),
        FakeResponse({"rc": 0, "target": ["B"]}),
    )
    result = engines.CaiyunEngine().translate(text, "zh-CN", "en")
    assert len(session.calls) == 2
    assert result == "AB"


def test_empty_text_never_hits_network(fake_session):
    session = fake_session()  # 没有任何预置响应，一旦发请求就会抛 AssertionError
    assert engines.CaiyunEngine().translate("   ", "zh-CN", "en") == ""
    assert engines.MyMemoryEngine().translate("", "zh-CN", "en") == ""
    assert engines.GoogleEngine().translate("\n\t ", "zh-CN", "en") == ""
    engines.configure_openai({"base_url": "https://x/v1", "api_key": "k", "model": "m"})
    assert engines.OpenAICompatEngine().translate("  ", "zh-CN", "en") == ""
    assert session.calls == []


# ---------------------------------------------------------------------------
# MyMemory
# ---------------------------------------------------------------------------
def test_mymemory_request_and_parse(fake_session):
    session = fake_session(
        FakeResponse(
            {
                "responseStatus": 200,
                "responseData": {"translatedText": "Hello world"},
                "quotaFinished": False,
            }
        )
    )
    result = engines.MyMemoryEngine().translate("你好世界", "zh-CN", "en")

    assert result == "Hello world"
    call = session.calls[0]
    assert call["method"] == "get"
    assert call["url"] == engines.MyMemoryEngine.url
    assert call["params"] == {"q": "你好世界", "langpair": "zh-CN|en"}


def test_mymemory_auto_source_langpair(fake_session):
    session = fake_session(
        FakeResponse({"responseStatus": 200, "responseData": {"translatedText": "Hi"}})
    )
    engines.MyMemoryEngine().translate("你好", "auto", "en")
    assert session.calls[0]["params"]["langpair"] == "zh-CN|en"


def test_mymemory_unescapes_html_entities(fake_session):
    fake_session(
        FakeResponse(
            {
                "responseStatus": 200,
                "responseData": {"translatedText": "Tom &amp; Jerry&#39;s"},
            }
        )
    )
    assert engines.MyMemoryEngine().translate("汤姆和杰瑞", "zh-CN", "en") == (
        "Tom & Jerry's"
    )


def test_mymemory_status_error_raises(fake_session):
    fake_session(
        FakeResponse(
            {
                "responseStatus": 403,
                "responseDetails": "MYMEMORY WARNING: YOU USED ALL AVAILABLE FREE TRANSLATIONS FOR TODAY",
                "responseData": {"translatedText": ""},
            }
        )
    )
    with pytest.raises(engines.EngineError, match="返回状态 403"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


def test_mymemory_quota_finished_raises(fake_session):
    fake_session(
        FakeResponse(
            {
                "responseStatus": 200,
                "quotaFinished": True,
                "responseData": {"translatedText": "Hello"},
            }
        )
    )
    with pytest.raises(engines.EngineError, match="配额已用尽"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


@pytest.mark.parametrize(
    "warning",
    [
        "MYMEMORY WARNING: YOU USED ALL AVAILABLE FREE TRANSLATIONS FOR TODAY",
        "QUERY LENGTH LIMIT EXCEEDED. MAX ALLOWED QUERY : 500 CHARS",
        "mymemory warning: something",
    ],
)
def test_mymemory_warning_text_raises(fake_session, warning):
    fake_session(
        FakeResponse(
            {"responseStatus": 200, "responseData": {"translatedText": warning}}
        )
    )
    with pytest.raises(engines.EngineError, match="MyMemory 返回警告"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


def test_mymemory_empty_translation_raises(fake_session):
    fake_session(
        FakeResponse({"responseStatus": 200, "responseData": {"translatedText": "  "}})
    )
    with pytest.raises(engines.EngineError, match="未返回译文"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


def test_mymemory_chunks_long_text_under_450_bytes(fake_session, monkeypatch):
    monkeypatch.setattr(engines.MyMemoryEngine, "max_chunk_workers", 1)
    text = "".join("第%d句话说明了一个事实。" % i for i in range(1, 41))
    assert len(text.encode("utf-8")) > 450

    session = fake_session(
        FakeResponse({"responseStatus": 200, "responseData": {"translatedText": "X"}})
    )
    result = engines.MyMemoryEngine().translate(text, "zh-CN", "en")

    assert len(session.calls) > 1
    sent = [call["params"]["q"] for call in session.calls]
    assert "".join(sent) == text
    assert all(len(item.encode("utf-8")) <= 450 for item in sent)
    assert result == "X" * len(session.calls)


def test_mymemory_http_error_wrapped(fake_session):
    fake_session(FakeResponse(status_code=429))
    with pytest.raises(engines.EngineError, match="MyMemory 请求失败"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


# ---------------------------------------------------------------------------
# Google
# ---------------------------------------------------------------------------
def test_google_request_construction(fake_session):
    session = fake_session(
        FakeResponse([[["Hello ", "你好", None, None, 10], ["world", "世界"]], None, "zh-CN"])
    )
    result = engines.GoogleEngine().translate("你好世界", "zh-CN", "en")

    assert result == "Hello world"
    call = session.calls[0]
    assert call["method"] == "get"
    assert call["url"] == engines.GoogleEngine.url
    assert call["params"] == {
        "client": "gtx",
        "sl": "zh-CN",
        "tl": "en",
        "dt": "t",
        "q": "你好世界",
    }


def test_google_nested_array_parsing_skips_bad_segments(fake_session):
    fake_session(
        FakeResponse([[["A", "a"], [], "junk", ["B", "b"]], None, "en"])
    )
    assert engines.GoogleEngine().translate("AB", "en", "zh-CN") == "AB"


def test_google_empty_result_raises(fake_session):
    fake_session(FakeResponse([[], None, "zh-CN"]))
    with pytest.raises(engines.EngineError, match="Google 未返回译文"):
        engines.GoogleEngine().translate("你好", "zh-CN", "en")


def test_google_malformed_payload_raises(fake_session):
    fake_session(FakeResponse([]))
    with pytest.raises(engines.EngineError, match="响应结构异常"):
        engines.GoogleEngine().translate("你好", "zh-CN", "en")


def test_google_timeout_wrapped(fake_session):
    fake_session(requests.Timeout("read timed out"))
    with pytest.raises(engines.EngineError, match="Google 请求失败"):
        engines.GoogleEngine().translate("你好", "zh-CN", "en")


def test_google_dict_payload_should_raise_engine_error(fake_session):
    """非 list 的 JSON 必须抛 EngineError 而不是 KeyError（P2-1 回归）。"""
    fake_session(FakeResponse({"unexpected": "payload"}))
    with pytest.raises(engines.EngineError, match="响应格式异常"):
        engines.GoogleEngine().translate("你好", "zh-CN", "en")


# ---------------------------------------------------------------------------
# OpenAI 兼容
# ---------------------------------------------------------------------------
def test_openai_unavailable_by_default():
    engine = engines.OpenAICompatEngine()
    assert engine.available() is False
    with pytest.raises(engines.EngineError, match="尚未配置"):
        engine.translate("你好", "zh-CN", "en")


def test_openai_available_requires_all_three_fields():
    engine = engines.OpenAICompatEngine()

    engines.configure_openai({"base_url": "https://api.example.com/v1"})
    assert engine.available() is False

    engines.configure_openai(
        {"base_url": "https://api.example.com/v1", "api_key": "sk-test"}
    )
    assert engine.available() is False

    engines.configure_openai(
        {
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-test",
            "model": "gpt-4o-mini",
        }
    )
    assert engine.available() is True


def test_openai_request_and_response(fake_session):
    engines.configure_openai(
        {
            "base_url": "https://api.example.com/v1/",
            "api_key": "sk-test",
            "model": "gpt-4o-mini",
        }
    )
    session = fake_session(
        FakeResponse({"choices": [{"message": {"content": "  Hello world \n"}}]})
    )
    result = engines.OpenAICompatEngine().translate("你好世界", "zh-CN", "en")

    assert result == "Hello world"
    call = session.calls[0]
    assert call["url"] == "https://api.example.com/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer sk-test"
    assert call["json"]["model"] == "gpt-4o-mini"
    assert call["json"]["temperature"] == 0.2
    messages = call["json"]["messages"]
    assert messages[0]["role"] == "system"
    assert "Chinese (Simplified)" in messages[0]["content"] and "English" in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": "你好世界"}


def test_openai_bad_response_structure_raises(fake_session):
    engines.configure_openai(
        {"base_url": "https://api.example.com/v1", "api_key": "sk-test", "model": "m"}
    )
    fake_session(FakeResponse({"choices": []}))
    with pytest.raises(engines.EngineError, match="choices"):
        engines.OpenAICompatEngine().translate("你好", "zh-CN", "en")


def test_openai_empty_content_raises(fake_session):
    engines.configure_openai(
        {"base_url": "https://api.example.com/v1", "api_key": "sk-test", "model": "m"}
    )
    fake_session(FakeResponse({"choices": [{"message": {"content": "   "}}]}))
    with pytest.raises(engines.EngineError, match="未返回译文"):
        engines.OpenAICompatEngine().translate("你好", "zh-CN", "en")


# ---------------------------------------------------------------------------
# 注册表与顺序
# ---------------------------------------------------------------------------
def test_registry_contains_all_engines():
    assert set(engines.ENGINES) == {"caiyun", "hunyuan", "mymemory", "google", "mozhi", "openai"}
    assert engines.AUTO_ORDER == ["hunyuan", "caiyun", "mozhi", "mymemory", "google"]
    assert engines.CACHE_MAX_SIZE == 200


def test_build_order_auto_prefers_hunyuan_first():
    assert engines._build_order("auto")[0] == "hunyuan"
    assert engines._build_order("mymemory")[0] == "mymemory"
    assert engines._build_order("unknown")[0] == "hunyuan"


# ---------------------------------------------------------------------------
# translate_with_fallback
# ---------------------------------------------------------------------------
def test_parallel_chunks_keep_order_and_run_concurrently():
    """多块翻译并发执行、结果按原顺序拼接（长文本延迟从 N×RTT 降到约 1×RTT）。"""
    import threading

    class SlowChunkEngine(engines.BaseEngine):
        key = "slow"
        label = "Slow"
        max_chunk_workers = 3

        def __init__(self):
            self.active = 0
            self.peak = 0
            self.lock = threading.Lock()

        def translate(self, text, src, tgt):
            return self._run_chunks(["A", "B", "C"], self._one)

        def _one(self, chunk):
            with self.lock:
                self.active += 1
                self.peak = max(self.peak, self.active)
            time.sleep(0.15)
            with self.lock:
                self.active -= 1
            return chunk.lower()

    engine = SlowChunkEngine()
    started = time.perf_counter()
    result = engine.translate("x", "zh-CN", "en")
    elapsed = time.perf_counter() - started
    assert result == "abc"
    assert engine.peak >= 2
    assert elapsed < 0.35


def test_failed_engine_is_demoted_for_later_auto_requests(monkeypatch):
    """引擎失败后进入冷却期：下一次 auto 请求先走健康引擎，不再重复等它失败。"""
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    caiyun = FakeEngine("caiyun", "彩云小译", exc=engines.EngineError("timeout"))
    mymemory = FakeEngine("mymemory", "MyMemory", result="MM")
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "mymemory", mymemory)

    first = engines.translate_with_fallback("你好", "zh-CN", "en", "auto")
    assert first.engine_key == "mymemory"
    assert len(caiyun.calls) == 1

    second = engines.translate_with_fallback("再见", "zh-CN", "en", "auto")
    assert second.engine_key == "mymemory"
    assert len(caiyun.calls) == 1  # 冷却期内不再尝试彩云
    assert len(mymemory.calls) == 2

    # 用户显式指定彩云时仍优先尝试彩云
    explicit = engines.translate_with_fallback("晚安", "zh-CN", "en", "caiyun")
    assert explicit.engine_key == "mymemory"
    assert len(caiyun.calls) == 2


def test_engine_success_clears_cooldown(monkeypatch):
    caiyun = FakeEngine("caiyun", "彩云小译", result="CY")
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    engines._mark_engine_failure("caiyun")
    assert engines._healthy_first(["caiyun", "mymemory"]) == ["mymemory", "caiyun"]

    engines.translate_with_fallback("你好", "zh-CN", "en", "caiyun")
    assert engines._healthy_first(["caiyun", "mymemory"]) == ["caiyun", "mymemory"]


def test_fallback_uses_next_engine_when_first_fails(monkeypatch):
    caiyun = FakeEngine("caiyun", "彩云小译", exc=engines.EngineError("彩云 rc=500"))
    mymemory = FakeEngine("mymemory", "MyMemory", result="Hello world")
    google = FakeEngine("google", "Google", result="SHOULD NOT BE USED")
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "mymemory", mymemory)
    monkeypatch.setitem(engines.ENGINES, "google", google)

    result = engines.translate_with_fallback("你好世界", "zh-CN", "en", "auto")

    assert result.text == "Hello world"
    assert result.engine_key == "mymemory"
    assert result.engine_label == "MyMemory"
    assert result.elapsed_ms >= 0.0
    assert len(caiyun.calls) == 1
    assert len(mymemory.calls) == 1
    assert google.calls == []


def test_fallback_all_fail_raises_with_details(monkeypatch):
    monkeypatch.setattr(engines, "AUTO_ORDER", ["hunyuan", "caiyun", "mymemory", "google", "mozhi"])
    monkeypatch.setitem(
        engines.ENGINES,
        "hunyuan",
        FakeEngine("hunyuan", "腾讯混元", exc=engines.EngineError("HTTP 500")),
    )
    monkeypatch.setitem(
        engines.ENGINES,
        "caiyun",
        FakeEngine("caiyun", "彩云小译", exc=engines.EngineError("rc=1001")),
    )
    monkeypatch.setitem(
        engines.ENGINES,
        "mymemory",
        FakeEngine("mymemory", "MyMemory", exc=engines.EngineError("配额已用尽")),
    )
    monkeypatch.setitem(
        engines.ENGINES,
        "google",
        FakeEngine("google", "Google", exc=engines.EngineError("超时")),
    )
    monkeypatch.setitem(
        engines.ENGINES,
        "mozhi",
        FakeEngine("mozhi", "Mozhi (Yandex)", exc=engines.EngineError("超时")),
    )

    with pytest.raises(engines.AllEnginesFailed) as excinfo:
        engines.translate_with_fallback("你好", "zh-CN", "en", "auto")

    message = str(excinfo.value)
    assert "腾讯混元" in message
    assert "彩云小译" in message
    assert "MyMemory" in message
    assert "Google" in message
    assert "Mozhi" in message


def test_fallback_preferred_engine_goes_first(monkeypatch):
    caiyun = FakeEngine("caiyun", "彩云小译", result="CAIYUN")
    google = FakeEngine("google", "Google", result="GOOGLE")
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "google", google)
    monkeypatch.setitem(
        engines.ENGINES, "mymemory", FakeEngine("mymemory", "MyMemory", result="MM")
    )

    result = engines.translate_with_fallback("你好", "zh-CN", "en", "google")

    assert result.engine_key == "google"
    assert result.text == "GOOGLE"
    assert caiyun.calls == []


def test_fallback_skips_unavailable_engine(monkeypatch):
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun"])
    caiyun = FakeEngine("caiyun", "彩云小译", result="CAIYUN")
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)

    # 未配置 openai，应被跳过并回退到 caiyun
    result = engines.translate_with_fallback("你好", "zh-CN", "en", "openai")

    assert result.engine_key == "caiyun"
    assert result.text == "CAIYUN"


def test_fallback_treats_blank_result_as_failure(monkeypatch):
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    monkeypatch.setitem(
        engines.ENGINES, "caiyun", FakeEngine("caiyun", "彩云小译", result="   ")
    )
    monkeypatch.setitem(
        engines.ENGINES, "mymemory", FakeEngine("mymemory", "MyMemory", result="OK")
    )
    result = engines.translate_with_fallback("你好", "zh-CN", "en", "auto")
    assert result.engine_key == "mymemory"
    assert result.text == "OK"


def test_fallback_returns_empty_result_for_blank_input(monkeypatch):
    engine = FakeEngine("caiyun", "彩云小译", result="NEVER")
    monkeypatch.setitem(engines.ENGINES, "caiyun", engine)

    result = engines.translate_with_fallback("   ", "zh-CN", "en", "auto")

    assert result.text == ""
    assert result.engine_key == "none"
    assert result.elapsed_ms == 0.0
    assert engine.calls == []


# ---------------------------------------------------------------------------
# 缓存
# ---------------------------------------------------------------------------
def test_cache_hit_skips_engine(monkeypatch):
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun"])
    engine = FakeEngine("caiyun", "彩云小译", result="Hello")
    monkeypatch.setitem(engines.ENGINES, "caiyun", engine)

    first = engines.translate_with_fallback("你好", "zh-CN", "en", "auto")
    second = engines.translate_with_fallback("你好", "zh-CN", "en", "auto")

    assert len(engine.calls) == 1
    assert first.text == second.text == "Hello"
    assert second.engine_key == "caiyun"
    assert second.elapsed_ms == 0.0


def test_cache_key_includes_preferred_engine(monkeypatch):
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun"])
    engine = FakeEngine("caiyun", "彩云小译", result="Hello")
    monkeypatch.setitem(engines.ENGINES, "caiyun", engine)

    engines.translate_with_fallback("你好", "zh-CN", "en", "auto")
    engines.translate_with_fallback("你好", "zh-CN", "en", "caiyun")

    assert len(engine.calls) == 2


def test_cache_lru_eviction_at_200_entries(monkeypatch):
    engine = FakeEngine("caiyun", "彩云小译", result="X")
    monkeypatch.setitem(engines.ENGINES, "caiyun", engine)

    for index in range(201):
        engines.translate_with_fallback("文本%d" % index, "zh-CN", "en", "caiyun")

    assert len(engines._CACHE) == engines.CACHE_MAX_SIZE == 200
    first_key = ("caiyun", "zh-CN", "en", "文本0")
    last_key = ("caiyun", "zh-CN", "en", "文本200")
    assert first_key not in engines._CACHE
    assert last_key in engines._CACHE

    # 被淘汰的条目需要重新请求，仍在缓存里的不请求
    calls_before = len(engine.calls)
    engines.translate_with_fallback("文本200", "zh-CN", "en", "caiyun")
    assert len(engine.calls) == calls_before
    engines.translate_with_fallback("文本0", "zh-CN", "en", "caiyun")
    assert len(engine.calls) == calls_before + 1


def test_cache_hit_refreshes_recency(monkeypatch):
    engine = FakeEngine("caiyun", "彩云小译", result="X")
    monkeypatch.setitem(engines.ENGINES, "caiyun", engine)

    for index in range(200):
        engines.translate_with_fallback("文本%d" % index, "zh-CN", "en", "caiyun")

    # 访问最老的条目，使其变成最新
    engines.translate_with_fallback("文本0", "zh-CN", "en", "caiyun")
    # 再插入一条，应淘汰「文本1」而不是「文本0」
    engines.translate_with_fallback("新文本", "zh-CN", "en", "caiyun")

    assert ("caiyun", "zh-CN", "en", "文本0") in engines._CACHE
    assert ("caiyun", "zh-CN", "en", "文本1") not in engines._CACHE


def test_clear_cache_empties_store(monkeypatch):
    engine = FakeEngine("caiyun", "彩云小译", result="X")
    monkeypatch.setitem(engines.ENGINES, "caiyun", engine)
    engines.translate_with_fallback("你好", "zh-CN", "en", "auto")
    assert engines._CACHE
    engines.clear_cache()
    assert len(engines._CACHE) == 0


# ---------------------------------------------------------------------------
# 多语言支持（18 种语言，任意两种语言互译，共 306 个方向）
# ---------------------------------------------------------------------------
def _all_pairs():
    return [(a, b) for a in engines.LANGUAGES for b in engines.LANGUAGES if a != b]


def test_lang_tables_cover_eighteen_languages():
    assert list(engines.LANGUAGES) == [
        "zh-CN", "zh-TW", "en", "ja", "ko", "ms", "fil", "th", "id", "vi", "fr", "de", "es", "pt",
        "ar", "hi", "tr", "bn",
    ]
    assert len(_all_pairs()) == 18 * 17 == 306
    # 语言菜单顺序：覆盖全部语言，且按英文语言名首字母（A–Z）排列
    assert set(engines.LANGUAGE_MENU_ORDER) == set(engines.LANGUAGES)
    assert len(engines.LANGUAGE_MENU_ORDER) == 18
    assert list(engines.LANGUAGE_MENU_ORDER) == sorted(
        engines.LANGUAGES, key=lambda code: engines.LANGUAGES[code].lower()
    )
    assert engines.LANGUAGE_MENU_ORDER[0] == "ar" and engines.LANGUAGE_MENU_ORDER[-1] == "vi"
    # 界面显示名必须覆盖全部语言（中文 / 英文两套）
    i18n.set_language("zh")
    for code in engines.LANGUAGES:
        assert i18n.lang_name(code) != code
    i18n.set_language("en")
    for code in engines.LANGUAGES:
        assert i18n.lang_name(code) != code
    i18n.set_language("zh")


def test_lang_labels_for_new_languages():
    i18n.set_language("zh")
    assert engines.badge_label("zh-CN", "ms") == "简体中文%s马来语" % engines.SWAP_SYMBOL
    assert engines.badge_label("zh-CN", "fil") == "简体中文%s菲律宾语" % engines.SWAP_SYMBOL
    assert engines.badge_label("zh-TW", "en") == "繁體中文%sEnglish" % engines.SWAP_SYMBOL
    assert engines.pair_label("fil", "zh-CN") == "菲律宾语%s简体中文" % engines.PAIR_ARROW
    assert engines.pair_label("zh-CN", "th") == "简体中文%s泰语" % engines.PAIR_ARROW
    assert engines.pair_label("zh-CN", "pt") == "简体中文%s葡萄牙语" % engines.PAIR_ARROW
    assert engines.pair_label("de", "fr") == "德语%s法语" % engines.PAIR_ARROW
    assert engines.pair_label("zh-CN", "ar") == "简体中文%s阿拉伯语" % engines.PAIR_ARROW
    assert engines.pair_label("zh-CN", "hi") == "简体中文%s印地语" % engines.PAIR_ARROW
    assert engines.pair_label("tr", "bn") == "土耳其语%s孟加拉语" % engines.PAIR_ARROW
    i18n.set_language("en")
    assert engines.badge_label("zh-CN", "ar") == "Chinese (Simplified)%sArabic" % engines.SWAP_SYMBOL
    assert engines.pair_label("hi", "tr") == "Hindi%sTurkish" % engines.PAIR_ARROW
    assert engines.pair_label("bn", "en") == "Bengali%sEnglish" % engines.PAIR_ARROW
    i18n.set_language("zh")
    for src, tgt in _all_pairs():
        label = engines.pair_label(src, tgt)
        assert "Bahasa" not in label and "Filipino" not in label and "한국어" not in label


def test_caiyun_supports_only_four_core_languages():
    caiyun = engines.CaiyunEngine()
    assert caiyun.supports("zh-CN", "en") is True
    assert caiyun.supports("ja", "ko") is True
    assert caiyun.supports("zh-CN", "ms") is False
    assert caiyun.supports("ms", "zh-CN") is False
    assert caiyun.supports("zh-CN", "fil") is False
    assert caiyun.supports("fil", "zh-CN") is False
    assert caiyun.supports("zh-CN", "zh-TW") is False
    assert caiyun.supports("zh-CN", "th") is False
    assert caiyun.supports("en", "fr") is False
    assert caiyun.supports("en", "en") is False


def test_caiyun_rejects_unsupported_pair_with_localized_error():
    i18n.set_language("zh")
    with pytest.raises(engines.EngineError, match="不支持该语言方向"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "th")
    i18n.set_language("en")
    with pytest.raises(engines.EngineError, match="does not support"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "th")
    i18n.set_language("zh")


def test_caiyun_skipped_for_zh_tw_and_european_languages(monkeypatch):
    """zh-TW / 泰语 / 法语等不在彩云能力内：自动模式必须跳过彩云，直接走 MyMemory。"""
    caiyun = FakeEngine("caiyun", "彩云小译", result="SHOULD NOT BE USED")
    mymemory = FakeEngine("mymemory", "MyMemory", result="Bonjour")
    google = FakeEngine("google", "Google", result="SHOULD NOT BE USED")
    caiyun.supports = lambda src, tgt: (
        src != tgt and src in {"zh-CN", "en", "ja", "ko"} and tgt in {"zh-CN", "en", "ja", "ko"}
    )
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "mymemory", mymemory)
    monkeypatch.setitem(engines.ENGINES, "google", google)
    for src, tgt in [("zh-CN", "th"), ("zh-TW", "en"), ("en", "fr"), ("zh-CN", "zh-TW")]:
        engines.clear_cache()
        result = engines.translate_with_fallback("你好", src, tgt, "auto")
        assert result.engine_key == "mymemory"
        assert result.text == "Bonjour"
    assert caiyun.calls == []


def test_mymemory_supports_all_registered_pairs():
    mymemory = engines.MyMemoryEngine()
    for src, tgt in _all_pairs():
        assert mymemory.supports(src, tgt) is True


def test_mymemory_passes_new_language_codes_directly(fake_session):
    session = fake_session(FakeResponse({"responseStatus": 200, "responseData": {"translatedText": "Bonjour"}}))
    assert engines.MyMemoryEngine().translate("你好", "zh-CN", "fr") == "Bonjour"
    assert session.calls[0]["params"]["langpair"] == "zh-CN|fr"
    assert session.calls[0]["params"]["q"] == "你好"


def test_fallback_skips_caiyun_for_ms_and_fil(monkeypatch):
    """彩云不支持 ms/fil：即便可用也必须被静默跳过，直接走 MyMemory。"""
    caiyun = FakeEngine("caiyun", "彩云小译", result="SHOULD NOT BE USED")
    mymemory = FakeEngine("mymemory", "MyMemory", result="Helo dunia")
    google = FakeEngine("google", "Google", result="SHOULD NOT BE USED")
    # 用真实 supports() 规则约束替身：彩云只支持 zh/en/ja/ko
    caiyun.supports = lambda src, tgt: src in {"zh-CN", "en", "ja", "ko"} and tgt in {"zh-CN", "en", "ja", "ko"}
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "mymemory", mymemory)
    monkeypatch.setitem(engines.ENGINES, "google", google)

    result = engines.translate_with_fallback("你好世界", "zh-CN", "ms", "auto")

    assert result.text == "Helo dunia"
    assert result.engine_key == "mymemory"
    assert caiyun.calls == []
    assert len(mymemory.calls) == 1
    assert google.calls == []


def test_fallback_skips_caiyun_for_fil_when_user_prefers_it(monkeypatch):
    """用户首选彩云但方向是 fil：彩云被跳过，回退到支持该方向的引擎。"""
    caiyun = FakeEngine("caiyun", "彩云小译", result="SHOULD NOT BE USED")
    mymemory = FakeEngine("mymemory", "MyMemory", result="Kumusta")
    caiyun.supports = lambda src, tgt: src in {"zh-CN", "en", "ja", "ko"} and tgt in {"zh-CN", "en", "ja", "ko"}
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "mymemory", mymemory)

    result = engines.translate_with_fallback("你好", "zh-CN", "fil", "caiyun")

    assert result.text == "Kumusta"
    assert result.engine_key == "mymemory"
    assert caiyun.calls == []


@pytest.mark.parametrize(
    "tgt, expected",
    [("en", "zh2en"), ("ja", "zh2ja"), ("ko", "zh2ko")],
)
def test_caiyun_trans_type_for_multiple_targets(fake_session, tgt, expected):
    session = fake_session(FakeResponse({"rc": 0, "target": ["translated"]}))
    assert engines.CaiyunEngine().translate("你好", "zh-CN", tgt) == "translated"
    assert session.calls[0]["json"]["trans_type"] == expected


def test_openai_prompt_uses_language_names(fake_session):
    engines.configure_openai(
        {"base_url": "https://api.example.com/v1", "api_key": "sk-test", "model": "m"}
    )
    session = fake_session(
        FakeResponse({"choices": [{"message": {"content": "こんにちは"}}]})
    )
    assert engines.OpenAICompatEngine().translate("你好", "zh-CN", "ja") == "こんにちは"
    system_prompt = session.calls[0]["json"]["messages"][0]["content"]
    assert "Chinese (Simplified)" in system_prompt and "Japanese" in system_prompt


# ---------------------------------------------------------------------------
# 彩云限流（403/429）退避重试一次
# ---------------------------------------------------------------------------
def test_caiyun_retries_once_on_403_then_succeeds(monkeypatch, fake_session):
    sleeps = []
    monkeypatch.setattr(engines.time, "sleep", lambda seconds: sleeps.append(seconds))
    session = fake_session(
        FakeResponse(status_code=403),
        FakeResponse({"rc": 0, "target": ["Hello"]}),
    )

    assert engines.CaiyunEngine().translate("你好", "zh-CN", "en") == "Hello"
    assert len(session.calls) == 2
    assert sleeps == [0.6]


def test_caiyun_429_twice_raises_rate_limit_error(monkeypatch, fake_session):
    sleeps = []
    monkeypatch.setattr(engines.time, "sleep", lambda seconds: sleeps.append(seconds))
    session = fake_session(FakeResponse(status_code=429), FakeResponse(status_code=429))

    with pytest.raises(engines.EngineError, match="请求被限流"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")
    assert len(session.calls) == 2
    assert sleeps == [0.6]


def test_caiyun_500_is_not_retried(monkeypatch, fake_session):
    sleeps = []
    monkeypatch.setattr(engines.time, "sleep", lambda seconds: sleeps.append(seconds))
    session = fake_session(FakeResponse(status_code=500))

    with pytest.raises(engines.EngineError, match="彩云小译请求失败"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")
    assert len(session.calls) == 1
    assert sleeps == []


def test_caiyun_rate_limit_falls_back_to_next_engine(monkeypatch):
    """彩云被限流时 auto 模式应自动回退 MyMemory，并如实返回实际引擎。"""
    caiyun = FakeEngine(
        "caiyun", "彩云小译", exc=engines.EngineError("彩云小译：请求被限流，请稍后再试")
    )
    mymemory = FakeEngine("mymemory", "MyMemory", result="Hello")
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun", "mymemory", "google"])
    monkeypatch.setitem(engines.ENGINES, "caiyun", caiyun)
    monkeypatch.setitem(engines.ENGINES, "mymemory", mymemory)

    result = engines.translate_with_fallback("你好", "zh-CN", "en", "auto")

    assert result.engine_key == "mymemory"
    assert result.engine_label == "MyMemory"
    assert result.text == "Hello"


# ---------------------------------------------------------------------------
# 非 dict / 非 list 的异常 JSON（P2-1 回归）
# ---------------------------------------------------------------------------
def test_caiyun_list_json_raises_engine_error(fake_session):
    fake_session(FakeResponse(["not", "a", "dict"]))
    with pytest.raises(engines.EngineError, match="响应格式异常"):
        engines.CaiyunEngine().translate("你好", "zh-CN", "en")


def test_mymemory_list_json_raises_engine_error(fake_session):
    fake_session(FakeResponse(["not", "a", "dict"]))
    with pytest.raises(engines.EngineError, match="响应格式异常"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


def test_mymemory_string_json_raises_engine_error(fake_session):
    fake_session(FakeResponse("plain text"))
    with pytest.raises(engines.EngineError, match="响应格式异常"):
        engines.MyMemoryEngine().translate("你好", "zh-CN", "en")


def test_google_string_json_raises_engine_error(fake_session):
    fake_session(FakeResponse("plain text"))
    with pytest.raises(engines.EngineError, match="响应格式异常"):
        engines.GoogleEngine().translate("你好", "zh-CN", "en")
