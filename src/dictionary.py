"""单词词典查询（即时翻译「悬停取词」用）。

数据源：有道词典网页版 JSON 接口 ``https://dict.youdao.com/jsonapi?q=<word>``
（无需 API Key，约 0.1~0.2 秒返回）。提供：

- 英文单词：美式 / 英式音标 + 词性释义（``ec.word[0]``）；
- 中文词语：拼音 + 英文释义（``ce.word[0]``）；
- 查不到时回退到 :func:`engines.translate_with_fallback` 走在线翻译引擎。

本模块为纯 Python 实现（仅依赖 requests），不依赖 Qt，便于单元测试。
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests

import engines
import i18n

YOUDAO_JSONAPI = "https://dict.youdao.com/jsonapi"
#: 查询超时 (连接超时, 读取超时)
DEFAULT_TIMEOUT: Tuple[float, float] = (2.0, 4.0)
#: 释义最多展示的行数（弹窗主体高度有限）
MAX_MEANING_LINES = 4
#: 单行释义最大字符数（超出截断）
MAX_LINE_CHARS = 160
#: 查询缓存条数上限
CACHE_MAX_SIZE = 256

_SESSION_LOCAL = threading.local()


@dataclass
class WordInfo:
    """一次单词查询的结果。

    Attributes:
        word: 查询的词。
        phonetic: 音标 / 拼音（例如 ``美 /həˈloʊ/  英 /həˈləʊ/`` 或 ``fān yì``）。
        translation: 译文主体（多行释义或翻译结果）。
        source: 结果来源：``youdao`` 或翻译引擎 key。
        engine_label: 来源显示名（弹窗底部展示）。
        elapsed_ms: 查询耗时（毫秒）。
    """

    word: str = ""
    phonetic: str = ""
    translation: str = ""
    source: str = ""
    engine_label: str = ""
    elapsed_ms: float = 0.0


def _session() -> requests.Session:
    """返回当前线程专属的 Session（连接复用且线程安全）。"""
    session = getattr(_SESSION_LOCAL, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"User-Agent": engines.USER_AGENT})
        session.trust_env = False  # 词典接口直连，避免系统代理干扰
        _SESSION_LOCAL.session = session
    return session


# ---------------------------------------------------------------------------
# 有道响应解析（纯函数，便于测试）
# ---------------------------------------------------------------------------
def _text_of(value: Any) -> str:
    """把有道响应里的文本节点（字符串 / 字典 / 列表）压成纯文本。"""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if "#text" in value:
            return str(value.get("#text") or "")
        return str(value.get("#tran") or "")
    if isinstance(value, list):
        return "".join(_text_of(item) for item in value)
    return ""


def _clean_line(text: str) -> str:
    """压缩空白并截断过长的释义行。"""
    cleaned = " ".join(str(text or "").split())
    if len(cleaned) > MAX_LINE_CHARS:
        cleaned = cleaned[: MAX_LINE_CHARS - 1] + "…"
    return cleaned


def _phonetic_from(entry: Dict[str, Any]) -> str:
    """从 ``ec.word[0]`` 取音标，拼成 ``美 /.../  英 /.../`` 形式。"""
    parts: List[str] = []
    us = str(entry.get("usphone") or "").strip()
    uk = str(entry.get("ukphone") or "").strip()
    if us:
        parts.append("美 /%s/" % us)
    if uk and uk != us:
        parts.append("英 /%s/" % uk)
    if not parts and uk:
        parts.append("/%s/" % uk)
    return "  ".join(parts)


def _parse_english_word(data: Dict[str, Any]) -> Tuple[str, List[str]]:
    """解析英文单词：返回 ``(音标, 释义行列表)``。"""
    ec = data.get("ec")
    words = ec.get("word") if isinstance(ec, dict) else None
    if not isinstance(words, list) or not words:
        return "", []
    entry = words[0] if isinstance(words[0], dict) else {}
    phonetic = _phonetic_from(entry)
    lines: List[str] = []
    for item in entry.get("trs") or []:
        if not isinstance(item, dict):
            continue
        for tr in item.get("tr") or []:
            if not isinstance(tr, dict):
                continue
            label = tr.get("l")
            if not isinstance(label, dict):
                continue
            text = _text_of(label.get("i")) or _text_of(label.get("#tran"))
            text = _clean_line(text)
            if text and text not in lines:
                lines.append(text)
    return phonetic, lines[:MAX_MEANING_LINES]


def _parse_chinese_word(data: Dict[str, Any]) -> Tuple[str, List[str]]:
    """解析中文词语：返回 ``(拼音, 英文释义行列表)``。"""
    ce = data.get("ce")
    words = ce.get("word") if isinstance(ce, dict) else None
    if not isinstance(words, list) or not words:
        return "", []
    entry = words[0] if isinstance(words[0], dict) else {}
    phonetic = str(entry.get("phone") or "").strip()
    lines: List[str] = []
    for item in entry.get("trs") or []:
        if not isinstance(item, dict):
            continue
        for tr in item.get("tr") or []:
            if not isinstance(tr, dict):
                continue
            label = tr.get("l")
            if not isinstance(label, dict):
                continue
            pos = str(label.get("pos") or "").strip()
            words_text = _clean_line(_text_of(label.get("i")))
            if not words_text:
                # 取 #tran 的前几个义项作为替代
                tran = _text_of(label.get("#tran"))
                words_text = _clean_line("；".join(tran.split("；")[:3]))
            if not words_text:
                continue
            line = ("%s %s" % (pos, words_text)).strip()
            if line not in lines:
                lines.append(line)
    return phonetic, lines[:MAX_MEANING_LINES]


# ---------------------------------------------------------------------------
# 查询（带 LRU 缓存）
# ---------------------------------------------------------------------------
_CACHE: "OrderedDict[Tuple[str, str], WordInfo]" = OrderedDict()
_CACHE_LOCK = threading.Lock()


def clear_cache() -> None:
    """清空查询缓存（测试用）。"""
    with _CACHE_LOCK:
        _CACHE.clear()


def _cache_get(key: Tuple[str, str]) -> Optional[WordInfo]:
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached is not None:
            _CACHE.move_to_end(key)
        return cached


def _cache_put(key: Tuple[str, str], value: WordInfo) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        while len(_CACHE) > CACHE_MAX_SIZE:
            _CACHE.popitem(last=False)


def _fetch_youdao(word: str) -> Optional[Dict[str, Any]]:
    """请求有道词典接口；网络失败或响应异常返回 None（由调用方回退引擎）。"""
    try:
        response = _session().get(
            YOUDAO_JSONAPI, params={"q": word}, timeout=DEFAULT_TIMEOUT
        )
    except requests.RequestException:
        return None
    if response.status_code < 200 or response.status_code >= 300:
        return None
    try:
        data = response.json()
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def lookup(
    word: str,
    source_lang: str = "",
    target_lang: str = "zh-CN",
    preferred: str = "auto",
) -> WordInfo:
    """查询一个单词 / 词语的译文与音标。

    Args:
        word: 待查询的词（例如 ``hello`` / ``翻译``）。
        source_lang: 源语言代码；空串或 ``auto`` 时按是否含 CJK 字符自动判断。
        target_lang: 目标语言代码，例如 ``zh-CN`` / ``en``。
        preferred: 回退到翻译引擎时的首选引擎（``auto`` 表示自动）。

    Returns:
        :class:`WordInfo`；单词为空时返回空结果。
    """
    cleaned = " ".join(str(word or "").split())
    if not cleaned:
        return WordInfo()
    src = source_lang if source_lang and source_lang != "auto" else engines.detect_lang(cleaned)
    tgt = target_lang or ("en" if src == "zh-CN" else "zh-CN")
    key = (cleaned.lower() + "|" + src + ">" + tgt, preferred or "auto")
    cached = _cache_get(key)
    if cached is not None:
        return cached

    started = time.perf_counter()
    info: Optional[WordInfo] = None
    is_cjk = bool(engines.CJK_PATTERN.search(cleaned))
    # 有道词典只覆盖「英→中」与「中→英」两个方向
    if is_cjk and tgt == "en":
        data = _fetch_youdao(cleaned)
        if data is not None:
            phonetic, lines = _parse_chinese_word(data)
            if lines:
                info = WordInfo(
                    word=cleaned,
                    phonetic=phonetic,
                    translation="\n".join(lines),
                    source="youdao",
                    engine_label=i18n.t("dict.source"),
                    elapsed_ms=(time.perf_counter() - started) * 1000.0,
                )
    elif not is_cjk and tgt in ("zh-CN", "zh-TW"):
        data = _fetch_youdao(cleaned)
        if data is not None:
            phonetic, lines = _parse_english_word(data)
            if lines:
                info = WordInfo(
                    word=cleaned,
                    phonetic=phonetic,
                    translation="\n".join(lines),
                    source="youdao",
                    engine_label=i18n.t("dict.source"),
                    elapsed_ms=(time.perf_counter() - started) * 1000.0,
                )
    if info is None:
        result = engines.translate_with_fallback(cleaned, src, tgt, preferred or "auto")
        info = WordInfo(
            word=cleaned,
            phonetic="",
            translation=result.text,
            source=result.engine_key,
            engine_label=result.engine_label,
            elapsed_ms=(time.perf_counter() - started) * 1000.0,
        )
    _cache_put(key, info)
    return info
