"""腾讯混元翻译引擎（engines.HunyuanEngine）单元测试（完全离线）。

覆盖：注册表与支持语言、匿名登录与凭证缓存、SSE / JSON 响应解析、
UTF-8 响应体解码、401 重新登录重试、错误包装与长文本分块。
"""

from __future__ import annotations

import json

import pytest
import requests

import engines
import i18n


class Resp:
    """最小化的 requests.Response 替身（支持 content / text / json）。"""

    def __init__(self, content=b"", status_code=200, json_data=None, json_exc=None, text=None):
        if not content and json_data is not None:
            content = json.dumps(json_data, ensure_ascii=False).encode("utf-8")
        self.content = content
        self.status_code = status_code
        self._json_data = json_data
        self._json_exc = json_exc
        if text is None:
            if isinstance(content, bytes):
                text = content.decode("utf-8", errors="replace")
            else:
                text = ""
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("HTTP %d" % self.status_code)

    def json(self):
        if self._json_exc is not None:
            raise self._json_exc
        if self._json_data is not None:
            return self._json_data
        return json.loads(self.content.decode("utf-8"))


class Session:
    """记录请求并按顺序返回响应的 requests.Session 替身。"""

    def __init__(self, *responses):
        self.calls = []
        self._responses = list(responses)

    def _next(self, call):
        if not self._responses:
            raise AssertionError("未预期的请求：%r" % (call,))
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]

    def post(self, url, **kwargs):
        call = dict(kwargs, method="post", url=url)
        self.calls.append(call)
        result = self._next(call)
        if isinstance(result, BaseException):
            raise result
        return result

    def get(self, url, **kwargs):
        call = dict(kwargs, method="get", url=url)
        self.calls.append(call)
        result = self._next(call)
        if isinstance(result, BaseException):
            raise result
        return result


def sse_response(*pieces, status_code=200, raw=None):
    """构造 SSE 响应：每段文本一条 data 事件，末尾带 [DONE]。"""
    if raw is None:
        lines = []
        for piece in pieces:
            event = {"choices": [{"delta": {"content": piece}}]}
            lines.append("data: " + json.dumps(event, ensure_ascii=False))
        lines.append("data: [DONE]")
        raw = "\n\n".join(lines) + "\n"
    content = raw.encode("utf-8")
    # 模拟 requests 对无 charset 的 SSE 响应误用 latin-1 解码的 .text
    wrong_text = content.decode("latin-1")
    return Resp(content=content, status_code=status_code, text=wrong_text)


LOGIN_OK = lambda: Resp(json_data={"userId": "u-1", "token": "t-1"})  # noqa: E731


@pytest.fixture(autouse=True)
def _reset_state():
    engines.clear_cache()
    engines.reset_engine_health()
    engines._HUNYUAN_AUTH.update({"user_id": "", "token": ""})
    yield
    engines.clear_cache()
    engines.reset_engine_health()
    engines._HUNYUAN_AUTH.update({"user_id": "", "token": ""})


@pytest.fixture
def install_session(monkeypatch):
    def _install(*responses):
        session = Session(*responses)
        monkeypatch.setattr(engines, "_session", lambda: session)
        return session

    return _install


def test_hunyuan_registered_and_supports():
    engine = engines.ENGINES["hunyuan"]
    assert isinstance(engine, engines.HunyuanEngine)
    assert engines.ENGINE_LABELS["hunyuan"] == "腾讯混元"
    assert engines.AUTO_ORDER[0] == "hunyuan"
    assert engine.supports("zh-CN", "en") is True
    assert engine.supports("en", "zh-CN") is True
    assert engine.supports("zh-TW", "en") is True
    assert engine.supports("bn", "zh-CN") is False
    assert engine.supports("zh-CN", "bn") is False


def test_hunyuan_login_and_sse_translate(install_session):
    session = install_session(LOGIN_OK(), sse_response("你好", "，世界"))
    engine = engines.HunyuanEngine()
    result = engine.translate("hello world", "en", "zh-CN")
    assert result == "你好，世界"

    assert len(session.calls) == 2
    login_call, translate_call = session.calls
    assert login_call["url"] == engine.LOGIN_URL
    assert login_call["headers"]["x-source"] == "pc_plugin"
    assert login_call["json"]["deviceId"]

    assert translate_call["url"] == engine.TRANSLATE_URL
    assert translate_call["headers"]["x-id"] == "u-1"
    assert translate_call["headers"]["x-token"] == "t-1"
    assert translate_call["headers"]["accept"] == "text/event-stream"
    assert translate_call["json"] == {
        "source_text": "hello world",
        "source_language": "en",
        "target_language": "zh",
        "scene": "web_selection",
    }


def test_hunyuan_auth_cached_between_calls(install_session):
    session = install_session(LOGIN_OK(), sse_response("一"), sse_response("二"))
    engine = engines.HunyuanEngine()
    assert engine.translate("one", "en", "zh-CN") == "一"
    assert engine.translate("two", "en", "zh-CN") == "二"
    urls = [call["url"] for call in session.calls]
    assert urls == [engine.LOGIN_URL, engine.TRANSLATE_URL, engine.TRANSLATE_URL]


def test_hunyuan_401_relogin_and_retry(install_session):
    session = install_session(
        LOGIN_OK(),
        Resp(status_code=401, content=b'{"message":"token expired"}'),
        Resp(json_data={"userId": "u-2", "token": "t-2"}),
        sse_response("重试成功"),
    )
    engine = engines.HunyuanEngine()
    result = engine.translate("hello", "en", "zh-CN")
    assert result == "重试成功"
    assert len(session.calls) == 4
    assert session.calls[0]["url"] == engine.LOGIN_URL
    assert session.calls[2]["url"] == engine.LOGIN_URL
    assert session.calls[3]["headers"]["x-token"] == "t-2"
    assert session.calls[3]["headers"]["x-id"] == "u-2"


def test_hunyuan_401_twice_raises(install_session):
    install_session(LOGIN_OK(), Resp(status_code=401), Resp(status_code=401))
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert "HTTP 401" in str(excinfo.value)


def test_hunyuan_decodes_utf8_content_not_latin1_text(install_session):
    resp = sse_response("今天天气不错")
    assert "今天天气不错" not in resp.text  # .text 是 latin-1 乱码
    install_session(LOGIN_OK(), resp)
    assert engines.HunyuanEngine().translate("Nice weather", "en", "zh-CN") == "今天天气不错"


def test_hunyuan_json_response_variants(install_session):
    install_session(LOGIN_OK(), Resp(json_data={"translated_text": "直接译文"}))
    assert engines.HunyuanEngine().translate("a", "en", "zh-CN") == "直接译文"

    engines._HUNYUAN_AUTH.update({"user_id": "", "token": ""})
    install_session(
        LOGIN_OK(),
        Resp(json_data={"choices": [{"delta": {"content": "增"}}, {"text": "量"}]}),
    )
    assert engines.HunyuanEngine().translate("b", "en", "zh-CN") == "增量"

    # JSON 响应含中文时同样优先按 UTF-8 解码 content
    engines._HUNYUAN_AUTH.update({"user_id": "", "token": ""})
    raw = json.dumps({"translated_text": "你好"}, ensure_ascii=False).encode("utf-8")
    install_session(LOGIN_OK(), Resp(content=raw, text=raw.decode("latin-1")))
    assert engines.HunyuanEngine().translate("c", "en", "zh-CN") == "你好"


def test_hunyuan_language_code_mapping(install_session):
    session = install_session(LOGIN_OK(), sse_response("ok"))
    engines.HunyuanEngine().translate("你好", "zh-CN", "en")
    payload = session.calls[-1]["json"]
    assert payload["source_language"] == "zh"
    assert payload["target_language"] == "en"

    engines._HUNYUAN_AUTH.update({"user_id": "", "token": ""})
    session = install_session(LOGIN_OK(), sse_response("ok"))
    engines.HunyuanEngine().translate("你好", "zh-TW", "en")
    assert session.calls[-1]["json"]["source_language"] == "zh-TW"


def test_hunyuan_empty_text_skips_network(install_session):
    session = install_session()
    assert engines.HunyuanEngine().translate("   ", "en", "zh-CN") == ""
    assert session.calls == []


def test_hunyuan_empty_translation_raises(install_session):
    install_session(LOGIN_OK(), Resp(content=b"", text=""))
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert str(excinfo.value) == i18n.t("engine.hunyuan.empty")


def test_hunyuan_bad_sse_raises_parse_error(install_session):
    bad = Resp(content=b"data: {not json}\n\n", text="data: {not json}\n\n")
    install_session(LOGIN_OK(), bad)
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert str(excinfo.value) == i18n.t("engine.hunyuan.err_parse")


def test_hunyuan_non_sse_plain_text_returns_empty_and_raises(install_session):
    plain = Resp(content=b"plain text", text="plain text")
    install_session(LOGIN_OK(), plain)
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert str(excinfo.value) == i18n.t("engine.hunyuan.empty")


def test_hunyuan_http_error_includes_detail(install_session):
    err = Resp(status_code=500, content=b'{"error":{"message":"server busy"}}')
    install_session(LOGIN_OK(), err)
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    message = str(excinfo.value)
    assert "HTTP 500" in message
    assert "server busy" in message


def test_hunyuan_http_error_plain_detail(install_session):
    err = Resp(status_code=429, content=b"too many requests")
    install_session(LOGIN_OK(), err)
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    message = str(excinfo.value)
    assert "HTTP 429" in message
    assert "too many requests" in message


def test_hunyuan_login_missing_token_raises(install_session):
    install_session(Resp(json_data={"userId": "u-1"}))
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert str(excinfo.value) == i18n.t("engine.hunyuan.login_failed")


def test_hunyuan_login_bad_payload_raises(install_session):
    install_session(Resp(json_data=["not", "dict"]))
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert str(excinfo.value) == i18n.t("engine.hunyuan.bad_response")


def test_hunyuan_login_network_error_wrapped(install_session):
    install_session(requests.ConnectionError("no route"))
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert i18n.t("engine.hunyuan.err_request") in str(excinfo.value)


def test_hunyuan_translate_network_error_wrapped(install_session):
    install_session(LOGIN_OK(), requests.Timeout("slow"))
    with pytest.raises(engines.EngineError) as excinfo:
        engines.HunyuanEngine().translate("hello", "en", "zh-CN")
    assert i18n.t("engine.hunyuan.err_request") in str(excinfo.value)


def test_hunyuan_chunks_long_text(install_session):
    session = install_session(LOGIN_OK(), sse_response("译"))
    text = "你好。" * 800  # 2400 字，超过 chunk_limit=2000
    result = engines.HunyuanEngine().translate(text, "zh-CN", "en")
    assert result
    translate_calls = [c for c in session.calls if c["url"] == engines.HunyuanEngine.TRANSLATE_URL]
    assert len(translate_calls) >= 2


def test_hunyuan_response_text_and_extract_helpers():
    class _OnlyContent:
        content = "中文".encode("utf-8")
        text = "涓枃"

    assert engines.HunyuanEngine._response_text(_OnlyContent()) == "中文"

    class _OnlyText:
        text = "plain"

    assert engines.HunyuanEngine._response_text(_OnlyText()) == "plain"
    assert engines.HunyuanEngine._response_text(object()) == ""
    assert engines.HunyuanEngine._extract_content(None) == ""
    assert engines.HunyuanEngine._extract_content({"translated_text": "x"}) == "x"
    assert engines.HunyuanEngine._extract_content({"choices": ["bad", {"delta": {"content": "y"}}]}) == "y"
    assert engines.HunyuanEngine._extract_content({"choices": [{"delta": {"content": 1}}]}) == ""
