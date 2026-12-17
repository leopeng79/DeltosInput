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
