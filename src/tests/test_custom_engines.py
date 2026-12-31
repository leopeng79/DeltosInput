"""自定义引擎（config.json → custom_engines）单元测试（完全离线）。

覆盖：四种类型（libretranslate / deepl / openai / generic）的请求构造与响应解析、
配置校验与非法项忽略、自动回退顺序（内置 → openai → 自定义）、语言代码映射、
重新配置时旧引擎被清理。
"""

from __future__ import annotations

import pytest
import requests

import engines


class FakeResponse:
    def __init__(self, data=None, status_code=200):
        self._data = data
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("HTTP %d" % self.status_code)

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, *responses):
        self.calls = []
        self._responses = list(responses)

    def _next(self):
        if not self._responses:
            raise AssertionError("未预期的网络请求：%r" % (self.calls[-1],))
        return self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]

    def post(self, url, **kwargs):
        self.calls.append(dict(kwargs, method="post", url=url))
        return self._next()

    def get(self, url, **kwargs):
        self.calls.append(dict(kwargs, method="get", url=url))
        return self._next()


@pytest.fixture(autouse=True)
def _isolate():
    engines.clear_cache()
    engines.configure_custom_engines([])
    yield
    engines.clear_cache()
    engines.configure_custom_engines([])


@pytest.fixture
def fake_session(monkeypatch):
    def _install(*responses):
        session = FakeSession(*responses)
        monkeypatch.setattr(engines, "_session", lambda: session)
        return session

    return _install


def test_configure_registers_valid_and_ignores_invalid():
    added = engines.configure_custom_engines(
        [
            {"key": "libre", "name": "LibreTranslate", "type": "libretranslate", "url": "http://localhost:5000"},
            {"key": "ollama", "name": "Ollama Qwen", "type": "openai", "url": "http://localhost:11434/v1", "model": "qwen2.5"},
            {"key": "deepl", "name": "DeepL", "type": "deepl", "api_key": "abc:fx"},
            {"key": "caiyun", "name": "dup builtin", "type": "generic", "url": "http://x"},  # 与内置冲突
            {"key": "Bad Key!", "name": "bad", "type": "generic", "url": "http://x"},        # key 不合规
            {"key": "unknown", "name": "u", "type": "nope", "url": "http://x"},             # 未知类型
            "not-a-dict",
        ]
    )
    assert added == ["libre", "ollama", "deepl"]
    assert [engines.ENGINE_LABELS[k] for k in ("libre", "ollama", "deepl")] == [
        "LibreTranslate", "Ollama Qwen", "DeepL",
    ]
    assert engines.engine_label("libre") == "LibreTranslate"
    assert engines.ENGINES["libre"].available() is True
    assert engines.ENGINES["caiyun"].__class__ is engines.CaiyunEngine
    # 再次配置：旧自定义引擎必须被清掉
    assert engines.configure_custom_engines([]) == []
    assert "libre" not in engines.ENGINES and "libre" not in engines.ENGINE_LABELS
    assert list(engines.ENGINE_LABELS) == ["auto", "caiyun", "hunyuan", "mymemory", "google", "mozhi", "openai"]


def test_custom_engine_availability_and_supports():
    engines.configure_custom_engines(
        [
            {"key": "ollama", "type": "openai", "url": "http://localhost:11434/v1"},  # 缺 model → 不可用
            {"key": "deepl", "name": "DeepL", "type": "deepl", "api_key": "k:fx"},
            {"key": "nourl", "type": "generic"},
        ]
    )
    assert engines.ENGINES["ollama"].available() is False
    assert engines.ENGINES["nourl"].available() is False
    deepl = engines.ENGINES["deepl"]
    assert deepl.available() is True
    assert deepl.supports("zh-CN", "en") is True
    assert deepl.supports("zh-TW", "pt") is True
    assert deepl.supports("zh-CN", "ms") is False   # DeepL 不支持马来语
    assert deepl.supports("zh-CN", "fil") is False  # DeepL 不支持菲律宾语
    assert deepl.supports("en", "en") is False
    with pytest.raises(engines.EngineError, match="缺少 url 或 model"):
        engines.ENGINES["nourl"].translate("hello", "en", "zh-CN")


def test_libretranslate_request_and_parse(fake_session):
    engines.configure_custom_engines(
        [{"key": "libre", "name": "LibreTranslate", "type": "libretranslate", "url": "http://localhost:5000", "api_key": "secret"}]
    )
    session = fake_session(FakeResponse({"translatedText": "Hello world"}))
    out = engines.ENGINES["libre"].translate("你好世界", "zh-CN", "en")
    assert out == "Hello world"
    call = session.calls[0]
    assert call["url"] == "http://localhost:5000/translate"
    assert call["json"] == {"q": "你好世界", "source": "zh", "target": "en", "format": "text", "api_key": "secret"}
    # 繁中 / 菲律宾语代码映射
    engines.configure_custom_engines(
        [{"key": "libre", "name": "LibreTranslate", "type": "libretranslate", "url": "http://localhost:5000/translate"}]
    )
    session = fake_session(FakeResponse({"translatedText": "您好"}))
    engines.ENGINES["libre"].translate("Hello", "en", "zh-TW")
    assert session.calls[0]["json"]["target"] == "zt"
    assert "api_key" not in session.calls[0]["json"]


def test_deepl_request_and_parse(fake_session):
    engines.configure_custom_engines(
        [{"key": "deepl", "name": "DeepL", "type": "deepl", "api_key": "abc:fx"}]
    )
    session = fake_session(FakeResponse({"translations": [{"text": "Bonjour"}]}))
    assert engines.ENGINES["deepl"].translate("你好", "zh-CN", "fr") == "Bonjour"
    call = session.calls[0]
    assert call["url"] == "https://api-free.deepl.com/v2/translate"
    assert call["headers"]["Authorization"] == "DeepL-Auth-Key abc:fx"
    assert call["json"] == {"text": ["你好"], "target_lang": "FR", "source_lang": "ZH"}
    # 目标语言映射：zh-CN → ZH-HANS、pt → PT-BR、en → EN-US；Pro key 走 api.deepl.com
    engines.configure_custom_engines(
        [{"key": "deepl", "name": "DeepL", "type": "deepl", "api_key": "pro-key"}]
    )
    session = fake_session(FakeResponse({"translations": [{"text": "Olá"}]}))
    engines.ENGINES["deepl"].translate("你好", "zh-CN", "pt")
    assert session.calls[0]["url"] == "https://api.deepl.com/v2/translate"
    assert session.calls[0]["json"]["target_lang"] == "PT-BR"


def test_custom_openai_allows_empty_api_key_and_model_prompt(fake_session):
    engines.configure_custom_engines(
        [{"key": "ollama", "name": "Ollama", "type": "openai", "url": "http://localhost:11434/v1", "model": "qwen2.5"}]
    )
    session = fake_session(FakeResponse({"choices": [{"message": {"content": " Hola "}}]}))
    assert engines.ENGINES["ollama"].translate("Hello", "en", "es") == "Hola"
    call = session.calls[0]
    assert call["url"] == "http://localhost:11434/v1/chat/completions"
    assert "Authorization" not in call["headers"]
    assert call["json"]["model"] == "qwen2.5"
    prompt = call["json"]["messages"][0]["content"]
    assert "English" in prompt and "Spanish" in prompt


def test_generic_engine_templates_and_response_path(fake_session):
    engines.configure_custom_engines(
        [
            {
                "key": "myapi",
                "name": "My API",
                "type": "generic",
                "method": "POST",
                "url": "https://api.example.com/translate?key={api_key}",
                "api_key": "k123",
                "headers": {"X-Lang": "{src}->{tgt}"},
                "body": {"text": "{text}", "from": "{src}", "to": "{tgt}"},
                "response_path": "data.translations.0.text",
                "lang_map": {"zh-CN": "zh-CN", "zh-TW": "zh-TW"},
            }
        ]
    )
    session = fake_session(FakeResponse({"data": {"translations": [{"text": "Hallo"}]}}))
    assert engines.ENGINES["myapi"].translate("你好", "zh-CN", "de") == "Hallo"
    call = session.calls[0]
    assert call["method"] == "post"
    assert call["url"] == "https://api.example.com/translate?key=k123"
    assert call["headers"]["X-Lang"] == "zh-CN->de"
    assert call["json"] == {"text": "你好", "from": "zh-CN", "to": "de"}
    # 响应缺字段 → EngineError
    fake_session(FakeResponse({"data": {}}))
    with pytest.raises(engines.EngineError, match="My API"):
        engines.ENGINES["myapi"].translate("你好", "zh-CN", "de")


def test_generic_engine_get_and_fallback_response_keys(fake_session):
    engines.configure_custom_engines(
        [
            {
                "key": "getapi",
                "name": "GET API",
                "type": "generic",
                "method": "GET",
                "url": "https://api.example.com/t",
                "body": {"q": "{text}", "sl": "{src}", "tl": "{tgt}"},
                "response_path": "translation",
            }
        ]
    )
    session = fake_session(FakeResponse({"translation": "Bonjour"}))
    assert engines.ENGINES["getapi"].translate("Hello", "en", "fr") == "Bonjour"
    call = session.calls[0]
    assert call["method"] == "get"
    assert call["params"] == {"q": "Hello", "sl": "en", "tl": "fr"}


def test_custom_engine_joins_auto_fallback_after_builtin(monkeypatch):
    calls = []

    class Stub:
        def __init__(self, key, label, result=None, exc=None):
            self.key, self.label, self._result, self._exc = key, label, result, exc

        def available(self):
            return True

        def supports(self, src, tgt):
            return True

        def translate(self, text, src, tgt):
            calls.append(self.key)
            if self._exc:
                raise self._exc
            return self._result

    for key, label, result, exc in [
        ("hunyuan", "腾讯混元", None, RuntimeError("hunyuan down")),
        ("caiyun", "彩云小译", None, RuntimeError("caiyun down")),
        ("mymemory", "MyMemory", None, RuntimeError("mymemory down")),
        ("google", "Google", None, RuntimeError("google down")),
        ("mozhi", "Mozhi (Yandex)", None, RuntimeError("mozhi down")),
        ("custom_a", "Custom A", "from custom", None),
    ]:
        monkeypatch.setitem(engines.ENGINES, key, Stub(key, label, result, exc))
    monkeypatch.setattr(engines, "AUTO_ORDER", ["hunyuan", "caiyun", "mymemory", "google", "mozhi"])
    result = engines.translate_with_fallback("你好", "zh-CN", "fr", "auto")
    assert result.engine_key == "custom_a"
    assert result.text == "from custom"
    assert calls == ["hunyuan", "caiyun", "mymemory", "google", "mozhi", "custom_a"]


def test_custom_engine_explicitly_preferred_runs_first(monkeypatch):
    order = []

    class Stub:
        def __init__(self, key, label, ok):
            self.key, self.label, self._ok = key, label, ok

        def available(self):
            return True

        def supports(self, src, tgt):
            return True

        def translate(self, text, src, tgt):
            order.append(self.key)
            if not self._ok:
                raise RuntimeError("nope")
            return "ok-" + self.key

    monkeypatch.setitem(engines.ENGINES, "myeng", Stub("myeng", "MyEng", False))
    monkeypatch.setitem(engines.ENGINES, "caiyun", Stub("caiyun", "彩云小译", True))
    monkeypatch.setattr(engines, "AUTO_ORDER", ["caiyun"])
    engines.clear_cache()
    result = engines.translate_with_fallback("你好", "zh-CN", "en", "myeng")
    assert order == ["myeng", "caiyun"]
    assert result.engine_key == "caiyun"
