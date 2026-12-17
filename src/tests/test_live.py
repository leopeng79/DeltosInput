"""真实网络用例（默认跳过；``QA_LIVE=1 python -m pytest tests -q -m live`` 运行）。

这些用例会真实访问彩云小译 / MyMemory，受网络与免费配额影响，
因此不纳入默认回归。
"""

from __future__ import annotations

import pytest

import engines

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def _clear_cache():
    engines.clear_cache()
    yield
    engines.clear_cache()


def test_live_caiyun_zh_to_en():
    result = engines.translate_with_fallback("你好世界，今天天气不错。", "zh-CN", "en", "caiyun")
    assert result.engine_key == "caiyun"
    assert result.text.strip()
    assert any(word in result.text.lower() for word in ("hello", "world", "weather"))
    print("\n[caiyun zh->en] %.1fms %s" % (result.elapsed_ms, result.text))


def test_live_caiyun_en_to_zh():
    result = engines.translate_with_fallback("Hello world, nice to meet you.", "en", "zh-CN", "caiyun")
    assert result.engine_key == "caiyun"
    assert engines.detect_lang(result.text) == "zh-CN"
    print("\n[caiyun en->zh] %.1fms %s" % (result.elapsed_ms, result.text))


def test_live_mymemory_long_text_chunking():
    text = "".join("第%d句话说明了一个事实。" % i for i in range(1, 21))
    assert len(text.encode("utf-8")) > 450
    result = engines.translate_with_fallback(text, "zh-CN", "en", "mymemory")
    assert result.engine_key == "mymemory"
    assert result.text.strip()
    print("\n[mymemory long] %.1fms %s" % (result.elapsed_ms, result.text[:200]))


def test_live_auto_mode_returns_actual_engine():
    result = engines.translate_with_fallback("实时翻译测试", "zh-CN", "en", "auto")
    assert result.engine_key in engines.ENGINES
    assert result.text.strip()
    print("\n[auto] %s %.1fms %s" % (result.engine_label, result.elapsed_ms, result.text))


#: v0.2.0 新增语言的双向探针：(语言代码, 该语言的一句话, 中文回译应包含的关键字)
_NEW_LANG_SAMPLES = [
    ("zh-TW", "今天天氣很好，我們去公園散步吧。", ("天氣", "公园", "公園")),
    ("th", "วันนี้อากาศดีมาก", ("天气", "今天")),
    ("id", "Terima kasih banyak", ("谢谢",)),
    ("vi", "Xin chào, bạn khỏe không?", ("你好", "您好", "还好", "健康")),
    ("fr", "Le temps est très beau aujourd'hui", ("天气",)),
    ("de", "Guten Morgen, wie geht es Ihnen?", ("早上好", "早安", "你好")),
    ("es", "Buenos días, ¿cómo estás?", ("早上好", "早安", "你好")),
    ("pt", "Bom dia, tudo bem?", ("早上好", "早安", "你好", "一切都好")),
]


@pytest.mark.parametrize("code,phrase,keywords", _NEW_LANG_SAMPLES, ids=[s[0] for s in _NEW_LANG_SAMPLES])
def test_live_new_language_round_trip(code, phrase, keywords):
    """新增语言：外文 -> 中文（应命中中文关键字），中文 -> 外文（应产出非空外文）。"""
    to_zh = engines.translate_with_fallback(phrase, code, "zh-CN", "auto")
    assert to_zh.engine_key in engines.ENGINES
    assert to_zh.text.strip()
    print("\n[%s->zh-CN] %s %.1fms %s" % (code, to_zh.engine_key, to_zh.elapsed_ms, to_zh.text))
    assert any(k in to_zh.text for k in keywords), "回译未命中关键字: %r" % to_zh.text

    zh_text = "今天天气很好。"
    to_foreign = engines.translate_with_fallback(zh_text, "zh-CN", code, "auto")
    assert to_foreign.engine_key in engines.ENGINES
    out = to_foreign.text.strip()
    print("[zh-CN->%s] %s %.1fms %s" % (code, to_foreign.engine_key, to_foreign.elapsed_ms, out))
    assert out, "译文为空"
    if code != "zh-TW":  # 简繁互转可能原样返回，不做差异断言
        assert out != zh_text
        assert not any("\u4e00" <= ch <= "\u9fff" for ch in out), "译文仍为中文: %r" % out

