"""翻译引擎层。

统一封装多个免费/可选翻译后端（含用户自定义引擎），并提供：

- 语言检测 :func:`detect_lang`
- 分句与切块 :func:`split_sentences` / :func:`chunk_text`
- 引擎注册表 :data:`ENGINES` / :data:`AUTO_ORDER`
- 自动回退 :func:`translate_with_fallback`
- LRU 缓存 :func:`clear_cache`

本模块为纯 Python 实现（仅依赖 requests），不引入任何 Qt 组件，
可以在无头环境中直接进行单元测试。
"""

from __future__ import annotations

import html
import json
import os
import re
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

import i18n

CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]")

# ---------------------------------------------------------------------------
# 语言注册表（新增语言：在 LANGUAGES 加一行，再在 i18n._LANG_NAMES 补中英文显示名）
# ---------------------------------------------------------------------------
#: 语言注册表：应用层语言代码 -> 英文名（OpenAI 提示词与顺序遍历使用）
#: 共 18 种语言；任意两种不同语言之间均可互译（共 18×17 = 306 个方向），
#: 能力受限的引擎由 :meth:`BaseEngine.supports` 跳过、自动回退到下一个引擎
#: （彩云仅支持 zh-CN / en / ja / ko 之间的互译）。
LANGUAGES: Dict[str, str] = {
    "zh-CN": "Chinese (Simplified)",
    "zh-TW": "Chinese (Traditional)",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "ms": "Malay",
    "fil": "Filipino",
    "th": "Thai",
    "id": "Indonesian",
    "vi": "Vietnamese",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
    "pt": "Portuguese",
    "ar": "Arabic",
    "hi": "Hindi",
    "tr": "Turkish",
    "bn": "Bengali",
}

#: 语言菜单的展示顺序：按英文语言名首字母（A–Z）排序；界面显示名随界面语言变化，
#: 但排列顺序始终一致（阿拉伯语 / 孟加拉语 / 简体中文 / 繁體中文 / English / … / 越南语）
LANGUAGE_MENU_ORDER: Tuple[str, ...] = tuple(
    sorted(LANGUAGES, key=lambda code: (LANGUAGES[code].lower(), code))
)

#: 从右到左书写的语言（RTL）：浮窗输入框与译文预览按右对齐显示
RTL_LANGUAGES = frozenset({"ar"})


def is_rtl(code: str) -> bool:
    """判断语言代码是否为从右到左（RTL）书写。

    Args:
        code: 应用层语言代码，例如 ``ar`` / ``en``。

    Returns:
        是 RTL 语言返回 True。
    """
    return code in RTL_LANGUAGES

#: 语言方向分隔符（菜单项文案，例如「中文 → English」）
PAIR_ARROW = " → "
#: 浮窗徽标上的双向切换符号（U+21C4）
SWAP_SYMBOL = " ⇄ "


def pair_label(src: str, tgt: str) -> str:
    """生成菜单项用的语言方向文案，例如 ``中文 → English``。

    Args:
        src: 源语言代码。
        tgt: 目标语言代码。

    Returns:
        方向文案；未知代码原样显示。
    """
    return "%s%s%s" % (i18n.lang_name(src), PAIR_ARROW, i18n.lang_name(tgt))


def badge_label(src: str, tgt: str) -> str:
    """生成浮窗语言徽标文案，例如 ``中文 ⇄ English``。

    Args:
        src: 源语言代码。
        tgt: 目标语言代码。

    Returns:
        徽标文案；未知代码原样显示。
    """
    return "%s%s%s" % (i18n.lang_name(src), SWAP_SYMBOL, i18n.lang_name(tgt))


def auto_direction_pair() -> Tuple[str, str]:
    """按系统界面语言给出首次启动的默认翻译方向。

    - 中文系统：``("zh-CN", "en")``（中文界面：写中文看英文）；
    - 其他系统且本机语言在支持列表内：``(本机语言, "en")``，例如法语系统 → ``("fr", "en")``；
    - 本机语言为 English 或不在支持列表内：``("en", "zh-CN")``（写英文看中文）。

    Returns:
        ``(源语言代码, 目标语言代码)``，两者不同且都在 :data:`LANGUAGES` 内。
    """
    code = i18n.system_language_code()
    if code == "zh-CN":
        return "zh-CN", "en"
    if code == "en" or code not in LANGUAGES:
        return "en", "zh-CN"
    return code, "en"

#: 引擎显示名（``auto`` 为自动模式），全项目唯一来源：
#: 浮窗下拉框、托盘菜单、关于对话框都从这里取名字。
ENGINE_LABELS: Dict[str, str] = {
    "auto": "自动（智能回退）",
    "caiyun": "彩云小译",
    "hunyuan": "腾讯混元",
    "mymemory": "MyMemory",
    "google": "Google",
    "mozhi": "Mozhi（Yandex）",
    "openai": "OpenAI 兼容",
}


def engine_label(key: str, fallback: str = "") -> str:
    """返回引擎 key 在当前界面语言下的显示名（中文：彩云小译；English：Caiyun）。

    Args:
        key: 引擎 key，例如 ``caiyun`` / ``auto``。
        fallback: 表里没有该 key 时使用的名字（通常是引擎实例的 ``label``）。

    Returns:
        显示名。
    """
    if not fallback:
        fallback = ENGINE_LABELS.get(key, key)
    return i18n.engine_label(key, fallback)


#: 默认超时 (连接超时, 读取超时)
DEFAULT_TIMEOUT: Tuple[float, float] = (3.5, 8.0)
#: Google 读取超时更短
GOOGLE_TIMEOUT: Tuple[float, float] = (3.5, 6.0)
DEFAULT_CHUNK_LIMIT = 1500
MYMEMORY_CHUNK_LIMIT = 450

CACHE_MAX_SIZE = 200

#: 彩云被限流（HTTP 403/429）后的退避秒数，只重试一次
RETRY_BACKOFF_SECONDS = 0.6

#: 应用版本号（唯一来源：User-Agent、关于框、--version 均取自这里）
APP_VERSION = "0.7.0"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 DeltosInput/" + APP_VERSION
)

_session_local = threading.local()


def _session() -> requests.Session:
    """返回当前线程专属的 requests.Session（连接复用且线程安全）。

    Returns:
        已配置好 User-Agent 的 Session 实例。
    """
    session = getattr(_session_local, "session", None)
    if session is None:
        session = requests.Session()
        session.headers.update({"User-Agent": USER_AGENT})
        _session_local.session = session
    return session


def _http_json(
    method: str,
    url: str,
    timeout: Any,
    err_request: str,
    err_parse: str,
    retry_statuses: Tuple[int, ...] = (),
    **kwargs: Any,
) -> Tuple[int, Any]:
    """发送一次 HTTP 请求并解析 JSON，统一网络/解析异常包装。

    Args:
        method: ``"get"`` 或 ``"post"``。
        url: 请求地址。
        timeout: requests 的 timeout，例如 ``(3.5, 8.0)``。
        err_request: 网络/HTTP 失败时的消息前缀，例如 ``"彩云小译请求失败"``。
        err_parse: 响应无法解析为 JSON 时的消息前缀。
        retry_statuses: 需要交给调用方自行处理的状态码（例如限流 403/429）；
            命中时直接返回 ``(状态码, None)`` 而不抛异常。
        **kwargs: 透传给 requests 的参数（params / json / headers）。

    Returns:
        ``(HTTP 状态码, 解析后的 JSON)``；命中 ``retry_statuses`` 时 JSON 为 None。

    Raises:
        EngineError: 网络异常、HTTP 错误状态或响应不是合法 JSON。
    """
    session = _session()
    try:
        if method == "post":
            response = session.post(url, timeout=timeout, **kwargs)
        else:
            response = session.get(url, timeout=timeout, **kwargs)
    except requests.RequestException as exc:
        raise EngineError("%s: %s" % (err_request, _brief(exc))) from exc

    status = int(getattr(response, "status_code", 0) or 0)
    if status in retry_statuses:
        return status, None
    try:
        response.raise_for_status()
    except requests.RequestException as exc:
        raise EngineError("%s: %s" % (err_request, _brief(exc))) from exc
    try:
        return status, response.json()
    except ValueError as exc:
        raise EngineError("%s: %s" % (err_parse, _brief(exc))) from exc


# ---------------------------------------------------------------------------
# 异常与结果类型
# ---------------------------------------------------------------------------
class EngineError(Exception):
    """单个翻译引擎调用失败。"""


class AllEnginesFailed(Exception):
    """所有候选引擎均失败。"""


@dataclass
class TranslateResult:
    """一次成功翻译的结果。

    Attributes:
        text: 译文。
        engine_key: 实际成功的引擎 key，例如 ``caiyun``。
        engine_label: 实际成功的引擎中文显示名，例如 ``彩云小译``。
        elapsed_ms: 本次翻译耗时（毫秒）；缓存命中时为 0。
    """

    text: str = ""
    engine_key: str = ""
    engine_label: str = ""
    elapsed_ms: float = 0.0


# ---------------------------------------------------------------------------
# 语言检测与分句切块
# ---------------------------------------------------------------------------
def detect_lang(text: str) -> str:
    """根据是否包含 CJK 字符判断语言。

    Args:
        text: 待检测文本。

    Returns:
        ``"zh-CN"`` 或 ``"en"``。
    """
    return "zh-CN" if CJK_PATTERN.search(text or "") else "en"


def _resolve_pair(src: str, tgt: str, text: str) -> Tuple[str, str]:
    """把可能为 ``auto`` 的源语言解析为具体语言代码。

    Args:
        src: 源语言，可为 ``auto``。
        tgt: 目标语言。
        text: 原文，用于在 src 为 auto 时做语言检测。

    Returns:
        ``(src, tgt)`` 具体语言代码。
    """
    resolved_src = src
    if not resolved_src or resolved_src == "auto":
        resolved_src = detect_lang(text)
    resolved_tgt = tgt or ("en" if resolved_src == "zh-CN" else "zh-CN")
    return resolved_src, resolved_tgt


def split_sentences(text: str) -> List[str]:
    """按中英文句末标点与换行切句，保留标点。

    切分依据：``[。！？!?；;\\n]`` 以及「英文句号 + 空白」。

    Args:
        text: 原始文本。

    Returns:
        句子列表（已过滤纯空白片段）。
    """
    if not text:
        return []
    pieces = re.split(r"(?<=[。！？!?；;\n])|(?<=\.)\s+", text)
    return [piece for piece in pieces if piece and piece.strip()]


def _measure(text: str, by_bytes: bool) -> int:
    """按字符数或 UTF-8 字节数度量文本长度。

    Args:
        text: 文本。
        by_bytes: True 表示按 UTF-8 字节计。

    Returns:
        长度值。
    """
    return len(text.encode("utf-8")) if by_bytes else len(text)


def chunk_text(text: str, limit: int = DEFAULT_CHUNK_LIMIT, by_bytes: bool = False) -> List[str]:
    """把长文本按句子贪心合并成不超过限额的块。

    单句超限时按字符硬切，保证每块都不超过限额。

    Args:
        text: 原始文本。
        limit: 单块上限（字符数或 UTF-8 字节数）。
        by_bytes: True 表示 limit 以 UTF-8 字节为单位。

    Returns:
        分块列表；文本为空时返回空列表。
    """
    if not text or not text.strip():
        return []
    safe_limit = max(int(limit), 16)
    sentences = split_sentences(text)
    if not sentences:
        sentences = [text]

    chunks: List[str] = []
    buffer = ""
    for sentence in sentences:
        if _measure(buffer, by_bytes) + _measure(sentence, by_bytes) <= safe_limit:
            buffer += sentence
            continue
        if buffer.strip():
            chunks.append(buffer)
        buffer = ""
        if _measure(sentence, by_bytes) <= safe_limit:
            buffer = sentence
            continue
        # 单句超限：按字符硬切
        current = ""
        for char in sentence:
            if _measure(current, by_bytes) + _measure(char, by_bytes) > safe_limit:
                chunks.append(current)
                current = char
            else:
                current += char
        buffer = current

    if buffer.strip():
        chunks.append(buffer)
    return chunks or [text]


# ---------------------------------------------------------------------------
# 引擎基类
# ---------------------------------------------------------------------------
class BaseEngine:
    """翻译引擎基类。"""

    key: str = "base"
    label: str = "基础引擎"
    timeout: Any = DEFAULT_TIMEOUT
    #: 网络/HTTP 失败时的错误消息前缀（各引擎既有文案不同，逐一声明以保持兼容）
    err_request: str = "翻译请求失败"
    #: 响应无法解析为 JSON 时的错误消息前缀
    err_parse: str = "翻译响应无法解析"
    #: 长文本分块翻译时的最大并发数（1 = 顺序逐块；受免费接口限流约束的引擎会调小）
    max_chunk_workers: int = 3

    def _run_chunks(self, chunks: List[str], func: Callable[[str], str]) -> str:
        """把分块结果按原顺序拼成完整译文；多块时并发请求以降低长文本延迟。

        Args:
            chunks: :func:`chunk_text` 切好的文本块列表。
            func: 单块翻译函数（接收文本块，返回该块译文）。

        Returns:
            按分块原顺序拼接的完整译文。

        Raises:
            EngineError: 任一块翻译失败时向上抛出（与顺序执行时的异常一致）。
        """
        if not chunks:
            return ""
        workers = max(1, min(int(self.max_chunk_workers), len(chunks)))
        if workers <= 1:
            return "".join(func(chunk) for chunk in chunks)
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="cc-chunk") as pool:
            return "".join(pool.map(func, chunks))

    def available(self) -> bool:
        """该引擎当前是否可用（例如是否已完成配置）。

        Returns:
            可用返回 True。
        """
        return True

    def supports(self, src: str, tgt: str) -> bool:
        """该引擎是否支持 ``src -> tgt`` 这个语言方向。

        默认所有方向都支持；语言能力受限的引擎（如彩云只支持 zh/en/ja/ko）
        覆盖此方法，``translate_with_fallback`` 会静默跳过不支持的引擎。

        Args:
            src: 源语言代码（已归一化，不会是 ``auto``）。
            tgt: 目标语言代码。

        Returns:
            支持返回 True。
        """
        return True

    def translate(self, text: str, src: str, tgt: str) -> str:
        """把文本从 src 翻译到 tgt。

        Args:
            text: 原文。
            src: 源语言，``zh-CN`` / ``en`` / ``auto``。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 调用失败。
        """
        raise NotImplementedError

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return "<%s key=%s label=%s>" % (
            self.__class__.__name__,
            self.key,
            self.label,
        )


# ---------------------------------------------------------------------------
# 彩云小译（默认首选）
# ---------------------------------------------------------------------------
class CaiyunEngine(BaseEngine):
    """彩云小译引擎（免费 token，实测约 1.1s 可用）。"""

    key = "caiyun"
    label = "彩云小译"
    url = "https://api.interpreter.caiyunai.com/v1/translator"
    token = "token 3975l6lr5pcbvidl6jl2"
    # 免费 token 有短时限流，长文本保持顺序逐块翻译
    max_chunk_workers = 1
    chunk_limit = DEFAULT_CHUNK_LIMIT
    err_request = "彩云小译请求失败"
    err_parse = "彩云小译响应无法解析"
    #: 应用层语言代码 -> 彩云语言短码；彩云只支持 zh / en / ja / ko 互译
    #: （其余语言会返回 rc=-1「Unsupported trans_type」，由 supports() 提前拦下）
    CODE_MAP: Dict[str, str] = {"zh-CN": "zh", "en": "en", "ja": "ja", "ko": "ko"}
    supported_languages = frozenset(CODE_MAP)

    def supports(self, src: str, tgt: str) -> bool:
        """彩云只支持 zh-CN / en / ja / ko 之间的互译。

        Args:
            src: 源语言代码。
            tgt: 目标语言代码。

        Returns:
            两端都在支持列表内返回 True；否则返回 False（调用方会跳过本引擎）。
        """
        return src != tgt and src in self.supported_languages and tgt in self.supported_languages

    def translate(self, text: str, src: str, tgt: str) -> str:
        """调用彩云小译接口翻译，超长文本先分块再逐块请求。

        Args:
            text: 原文。
            src: 源语言。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 接口返回错误或网络异常。
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)
        if not self.supports(resolved_src, resolved_tgt):
            raise EngineError(
                i18n.t("engine.caiyun.unsupported", pair=pair_label(resolved_src, resolved_tgt))
            )
        trans_type = "%s2%s" % (self.CODE_MAP[resolved_src], self.CODE_MAP[resolved_tgt])

        return self._run_chunks(
            chunk_text(cleaned, limit=self.chunk_limit),
            lambda chunk: self._translate_chunk(chunk, trans_type),
        )

    def _translate_chunk(self, text: str, trans_type: str) -> str:
        """翻译单个文本块；遇到限流（403/429）短退避后重试一次。

        Args:
            text: 文本块。
            trans_type: 彩云的翻译方向，例如 ``zh2en``。

        Returns:
            该块的译文。

        Raises:
            EngineError: 接口返回非 0 状态码、缺少 target 字段、限流或响应格式异常。
        """
        payload = {
            "source": [text],
            "trans_type": trans_type,
            "request_id": "bxby-%s" % uuid.uuid4().hex,
            "detect": True,
        }
        headers = {
            "Content-Type": "application/json",
            "x-authorization": self.token,
        }

        data: Any = None
        for attempt in range(2):
            status, data = _http_json(
                "post",
                self.url,
                self.timeout,
                i18n.t("engine.caiyun.err_request"),
                i18n.t("engine.caiyun.err_parse"),
                retry_statuses=(403, 429),
                json=payload,
                headers=headers,
            )
            if status in (403, 429):
                if attempt == 0:
                    # 免费 token 短时限流：等 0.6s 重试一次
                    time.sleep(RETRY_BACKOFF_SECONDS)
                    continue
                raise EngineError(i18n.t("engine.caiyun.rate_limited"))
            break

        if not isinstance(data, dict):
            raise EngineError(i18n.t("engine.caiyun.bad_format"))

        if int(data.get("rc", 0) or 0) != 0:
            raise EngineError(i18n.t("engine.caiyun.rc", rc=data.get("rc")))
        target = data.get("target")
        if not target:
            raise EngineError(i18n.t("engine.caiyun.empty"))
        if isinstance(target, str):
            return target
        items = [str(item) for item in target]
        # 单行结果直接拼接；多行结果保留换行，避免不同行被黏在一起
        return "".join(items) if len(items) == 1 else "\n".join(items)


# ---------------------------------------------------------------------------
# MyMemory（免费）
# ---------------------------------------------------------------------------
class MyMemoryEngine(BaseEngine):
    """MyMemory 免费翻译接口（单次请求 q 不超过 450 字节）。"""

    key = "mymemory"
    label = "MyMemory"
    url = "https://api.mymemory.translated.net/get"
    chunk_limit = MYMEMORY_CHUNK_LIMIT
    err_request = "MyMemory 请求失败"
    err_parse = "MyMemory 响应无法解析"

    def translate(self, text: str, src: str, tgt: str) -> str:
        """调用 MyMemory 接口翻译，按 450 字节切块后逐块请求。

        Args:
            text: 原文。
            src: 源语言。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 接口返回错误、配额用尽或返回警告文本。
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)
        langpair = "%s|%s" % (resolved_src, resolved_tgt)

        return self._run_chunks(
            chunk_text(cleaned, limit=self.chunk_limit, by_bytes=True),
            lambda chunk: self._translate_chunk(chunk, langpair),
        )

    def _translate_chunk(self, text: str, langpair: str) -> str:
        """翻译单个文本块。

        Args:
            text: 文本块（UTF-8 字节数已受控）。
            langpair: 语言对，例如 ``zh-CN|en``。

        Returns:
            该块的译文。

        Raises:
            EngineError: 状态码异常、配额用尽或返回警告文本。
        """
        _status, data = _http_json(
            "get",
            self.url,
            self.timeout,
            i18n.t("engine.mymemory.err_request"),
            i18n.t("engine.mymemory.err_parse"),
            params={"q": text, "langpair": langpair},
        )
        if not isinstance(data, dict):
            raise EngineError(i18n.t("engine.mymemory.bad_format"))

        status = data.get("responseStatus", 200)
        try:
            status_code = int(status)
        except (TypeError, ValueError):
            status_code = 500
        if status_code != 200:
            detail = str(data.get("responseDetails", "") or "").strip()
            raise EngineError(
                i18n.t(
                    "engine.mymemory.status",
                    code=status_code,
                    detail=(" " + detail) if detail else "",
                )
            )
        if data.get("quotaFinished"):
            raise EngineError(i18n.t("engine.mymemory.quota"))

        response_data = data.get("responseData") or {}
        translated = str(response_data.get("translatedText", "") or "")
        if not translated.strip():
            raise EngineError(i18n.t("engine.mymemory.empty"))
        upper = translated.upper()
        if upper.startswith("MYMEMORY WARNING") or upper.startswith(
            "QUERY LENGTH LIMIT"
        ):
            raise EngineError(i18n.t("engine.mymemory.warning", text=translated[:60]))
        return html.unescape(translated)


# ---------------------------------------------------------------------------
# Google 免费 gtx（当前网络常超时，保留为可选）
# ---------------------------------------------------------------------------
class GoogleEngine(BaseEngine):
    """Google 翻译免费 gtx 接口（超时较短，作为备选）。"""

    key = "google"
    label = "Google"
    url = "https://translate.googleapis.com/translate_a/single"
    timeout = GOOGLE_TIMEOUT
    chunk_limit = DEFAULT_CHUNK_LIMIT
    err_request = "Google 请求失败"
    err_parse = "Google 响应无法解析"

    def translate(self, text: str, src: str, tgt: str) -> str:
        """调用 Google gtx 接口翻译。

        Args:
            text: 原文。
            src: 源语言。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 请求失败或响应结构异常。
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)

        return self._run_chunks(
            chunk_text(cleaned, limit=self.chunk_limit),
            lambda chunk: self._translate_chunk(chunk, resolved_src, resolved_tgt),
        )

    def _translate_chunk(self, text: str, src: str, tgt: str) -> str:
        """翻译单个文本块。

        Args:
            text: 文本块。
            src: 源语言代码。
            tgt: 目标语言代码。

        Returns:
            该块的译文。

        Raises:
            EngineError: 请求失败或响应结构异常。
        """
        params = {
            "client": "gtx",
            "sl": src,
            "tl": tgt,
            "dt": "t",
            "q": text,
        }
        _status, data = _http_json(
            "get",
            self.url,
            self.timeout,
            i18n.t("engine.google.err_request"),
            i18n.t("engine.google.err_parse"),
            params=params,
        )
        if not isinstance(data, list):
            raise EngineError(i18n.t("engine.google.bad_format"))

        try:
            segments = data[0]
        except (IndexError, TypeError) as exc:
            raise EngineError(i18n.t("engine.google.bad_structure")) from exc
        pieces: List[str] = []
        if isinstance(segments, list):
            for segment in segments:
                if isinstance(segment, (list, tuple)) and segment:
                    pieces.append(str(segment[0]))
        translated = "".join(pieces)
        if not translated.strip():
            raise EngineError(i18n.t("engine.google.empty"))
        return translated


# ---------------------------------------------------------------------------
# Mozhi 免费聚合接口（开源前端，默认走 Yandex 引擎；无需 Key）
# ---------------------------------------------------------------------------
class MozhiEngine(BaseEngine):
    """Mozhi 公共实例（开源翻译前端，默认使用 Yandex 引擎，无需 API Key）。

    实例地址可用环境变量 ``CC_MOZHI_URL`` 覆盖（自建实例）；语言代码映射：
    ``zh-CN`` / ``zh-TW`` → ``zh``、``fil`` → ``tl``（Yandex 使用 ISO 639-1）。
    对繁体中文目标返回简体中文，质量不足时自动回退到 MyMemory / Google。
    """

    key = "mozhi"
    label = "Mozhi (Yandex)"
    timeout = (3.5, 8.0)
    chunk_limit = DEFAULT_CHUNK_LIMIT
    err_request = "Mozhi 请求失败"
    err_parse = "Mozhi 响应无法解析"
    #: 应用语言代码 → Mozhi / Yandex 语言代码（未列出的原样传递）
    _CODES: Dict[str, str] = {"zh-CN": "zh", "zh-TW": "zh", "fil": "tl"}

    @property
    def url(self) -> str:
        """Mozhi 翻译接口地址（默认公共实例，可用 ``CC_MOZHI_URL`` 指向自建实例）。"""
        base = os.environ.get("CC_MOZHI_URL", "").strip() or "https://mozhi.pussthecat.org"
        base = base.rstrip("/")
        if base.endswith("/api/translate"):
            return base
        return base + "/api/translate"

    def translate(self, text: str, src: str, tgt: str) -> str:
        """调用 Mozhi 接口翻译（超长文本先分块）。

        Args:
            text: 原文。
            src: 源语言。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 请求失败或响应结构异常。
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)
        return self._run_chunks(
            chunk_text(cleaned, limit=self.chunk_limit),
            lambda chunk: self._translate_chunk(chunk, resolved_src, resolved_tgt),
        )

    def _translate_chunk(self, text: str, src: str, tgt: str) -> str:
        """翻译单个文本块。

        Args:
            text: 文本块。
            src: 源语言代码。
            tgt: 目标语言代码。

        Returns:
            该块的译文。

        Raises:
            EngineError: 请求失败或响应结构异常。
        """
        params = {
            "engine": "yandex",
            "from": self._CODES.get(src, src),
            "to": self._CODES.get(tgt, tgt),
            "text": text,
        }
        _status, data = _http_json(
            "get",
            self.url,
            self.timeout,
            i18n.t("engine.mozhi.err_request"),
            i18n.t("engine.mozhi.err_parse"),
            params=params,
        )
        if not isinstance(data, dict):
            raise EngineError(i18n.t("engine.mozhi.bad_response"))
        translated = str(data.get("translated-text") or data.get("translatedText") or "")
        if not translated.strip():
            raise EngineError(i18n.t("engine.mozhi.empty"))
        return translated


# ---------------------------------------------------------------------------
# 腾讯混元翻译（腾讯翻译君网页端匿名接口，SSE 流式返回；无需 API Key）
# ---------------------------------------------------------------------------
#: 混元匿名凭证缓存：{"user_id": ..., "token": ...}，首次请求时自动匿名登录
_HUNYUAN_AUTH: Dict[str, str] = {"user_id": "", "token": ""}
_HUNYUAN_AUTH_LOCK = threading.Lock()


class HunyuanEngine(BaseEngine):
    """腾讯混元翻译（腾讯翻译君网页版匿名接口，无需 API Key）。

    流程：``POST /api/login/anon`` 匿名换取 ``userId`` + ``token``（按设备 UUID 缓存），
    再 ``POST /api/v1/translate`` 以 SSE 流式返回译文增量。凭证过期（HTTP 401）时
    自动重新登录并重试一次。该接口为网页端非官方接口，可能随时调整或限流，
    失败时由自动回退切换到其他引擎。

    语言代码映射：``zh-CN`` → ``zh``、``zh-TW`` → ``zh-TW``（其余与 ISO 639-1 一致）；
    不支持孟加拉语（``bn``），由 :meth:`supports` 跳过。
    """

    key = "hunyuan"
    label = "腾讯混元"
    timeout = (3.5, 15.0)
    chunk_limit = 2000
    #: SSE 流式接口 + 匿名令牌：逐块顺序请求，避免并发触发限流
    max_chunk_workers = 1
    err_request = "腾讯混元请求失败"
    err_parse = "腾讯混元响应无法解析"

    LOGIN_URL = "https://translate.hunyuan.tencent.com/api/login/anon"
    TRANSLATE_URL = "https://translate.hunyuan.tencent.com/api/v1/translate"
    #: 应用语言代码 → 混元语言代码
    _CODES: Dict[str, str] = {"zh-CN": "zh", "zh-TW": "zh-TW"}
    #: 混元支持的应用语言代码（未列出的语言不参与自动回退）
    SUPPORTED: frozenset = frozenset(
        {
            "zh-CN", "zh-TW", "en", "ja", "ko", "ms", "fil", "th", "id",
            "vi", "fr", "de", "es", "pt", "ar", "hi", "tr",
        }
    )

    def supports(self, src: str, tgt: str) -> bool:
        """是否支持 ``src -> tgt``（混元不支持孟加拉语等少量语言）。"""
        return src in self.SUPPORTED and tgt in self.SUPPORTED

    # -- 匿名凭证 ---------------------------------------------------------
    def _login(self) -> Dict[str, str]:
        """匿名登录换取 ``userId`` / ``token``（失败抛 :class:`EngineError`）。"""
        headers = {
            "Content-Type": "application/json",
            "x-source": "pc_plugin",
        }
        _status, data = _http_json(
            "post",
            self.LOGIN_URL,
            self.timeout,
            i18n.t("engine.hunyuan.err_request"),
            i18n.t("engine.hunyuan.err_parse"),
            headers=headers,
            json={"deviceId": str(uuid.uuid4())},
        )
        if not isinstance(data, dict):
            raise EngineError(i18n.t("engine.hunyuan.bad_response"))
        user_id = str(data.get("userId") or data.get("user_id") or "").strip()
        token = str(data.get("token") or "").strip()
        if not user_id or not token:
            raise EngineError(i18n.t("engine.hunyuan.login_failed"))
        return {"user_id": user_id, "token": token}

    def _auth(self, force_refresh: bool = False) -> Dict[str, str]:
        """读取缓存的匿名凭证；没有或 ``force_refresh`` 时重新登录。"""
        with _HUNYUAN_AUTH_LOCK:
            if force_refresh or not _HUNYUAN_AUTH.get("token"):
                _HUNYUAN_AUTH.update(self._login())
            return dict(_HUNYUAN_AUTH)

    # -- 翻译 -------------------------------------------------------------
    def translate(self, text: str, src: str, tgt: str) -> str:
        """翻译文本（超长文本分块顺序翻译）。

        Args:
            text: 原文。
            src: 源语言。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 请求失败、凭证无效或响应结构异常。
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)
        return self._run_chunks(
            chunk_text(cleaned, limit=self.chunk_limit),
            lambda chunk: self._translate_chunk(chunk, resolved_src, resolved_tgt),
        )

    def _translate_chunk(self, text: str, src: str, tgt: str) -> str:
        """翻译单个文本块；凭证失效（401）时重新登录重试一次。"""
        payload = {
            "source_text": text,
            "source_language": self._CODES.get(src, src),
            "target_language": self._CODES.get(tgt, tgt),
            "scene": "web_selection",
        }
        for attempt in range(2):
            auth = self._auth(force_refresh=attempt > 0)
            headers = {
                "Content-Type": "application/json",
                "x-source": "pc_plugin",
                "x-id": auth["user_id"],
                "x-token": auth["token"],
                "accept": "text/event-stream",
            }
            try:
                response = _session().post(
                    self.TRANSLATE_URL, headers=headers, json=payload, timeout=self.timeout
                )
            except requests.RequestException as exc:
                raise EngineError(
                    "%s: %s" % (i18n.t("engine.hunyuan.err_request"), _brief(exc))
                ) from exc
            status = int(getattr(response, "status_code", 0) or 0)
            if status == 401 and attempt == 0:
                continue  # 令牌过期：重新匿名登录后再试一次
            if status < 200 or status >= 300:
                detail = self._error_detail(response)
                raise EngineError(
                    "%s: HTTP %d%s"
                    % (
                        i18n.t("engine.hunyuan.err_request"),
                        status,
                        (" " + detail) if detail else "",
                    )
                )
            translated = self._parse_response(response)
            if not translated.strip():
                raise EngineError(i18n.t("engine.hunyuan.empty"))
            return translated
        raise EngineError(i18n.t("engine.hunyuan.err_request"))

    @staticmethod
    def _response_text(response: Any) -> str:
        """按 UTF-8 解码响应体（SSE 响应头常缺 charset，``response.text`` 会误判编码）。"""
        content = getattr(response, "content", None)
        if isinstance(content, (bytes, bytearray)) and content:
            return bytes(content).decode("utf-8", errors="replace")
        return getattr(response, "text", "") or ""

    @staticmethod
    def _error_detail(response: Any) -> str:
        """从错误响应中提取一行简短描述（JSON 错误体或纯文本）。"""
        raw = HunyuanEngine._response_text(response).strip()
        try:
            data = json.loads(raw) if raw else None
        except ValueError:
            return _brief(Exception(raw))
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                return _brief(Exception(str(error.get("message") or error.get("code") or "")))
            return _brief(Exception(str(data.get("message") or data.get("code") or "")))
        return ""

    @staticmethod
    def _parse_response(response: Any) -> str:
        """解析混元响应：SSE 增量拼接，或一次性 JSON（``translated_text`` / choices）。

        Args:
            response: requests 响应对象。

        Returns:
            拼接后的译文（可能为空串，由调用方判断）。

        Raises:
            EngineError: 响应无法解析。
        """
        raw = HunyuanEngine._response_text(response)
        stripped = raw.lstrip()
        if stripped.startswith("{"):
            try:
                data = json.loads(stripped)
            except ValueError as exc:
                raise EngineError(i18n.t("engine.hunyuan.err_parse")) from exc
            return HunyuanEngine._extract_content(data)
        pieces: List[str] = []
        for line in raw.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            body = line[5:].strip()
            if not body:
                continue
            if body == "[DONE]":
                break
            try:
                event = json.loads(body)
            except ValueError:
                continue
            if isinstance(event, dict):
                piece = HunyuanEngine._extract_content(event)
                if piece:
                    pieces.append(piece)
        if not pieces and "data:" in raw:
            raise EngineError(i18n.t("engine.hunyuan.err_parse"))
        return "".join(pieces)

    @staticmethod
    def _extract_content(data: Any) -> str:
        """从单条 JSON 事件中取出文本增量。"""
        if not isinstance(data, dict):
            return ""
        direct = data.get("translated_text")
        if isinstance(direct, str) and direct:
            return direct
        pieces: List[str] = []
        for choice in data.get("choices") or []:
            if not isinstance(choice, dict):
                continue
            delta = choice.get("delta")
            if isinstance(delta, dict) and isinstance(delta.get("content"), str):
                pieces.append(delta["content"])
            elif isinstance(choice.get("text"), str):
                pieces.append(choice["text"])
        return "".join(pieces)


# ---------------------------------------------------------------------------
# OpenAI 兼容接口（需在 config.json 配置）
# ---------------------------------------------------------------------------
_OPENAI_SETTINGS: Dict[str, str] = {"base_url": "", "api_key": "", "model": ""}


def configure_openai(settings: Optional[Dict[str, Any]]) -> None:
    """注入 OpenAI 兼容接口的配置（由 main.py 在加载配置后调用）。

    Args:
        settings: 含 ``base_url`` / ``api_key`` / ``model`` 的字典，可为 None。
    """
    global _OPENAI_SETTINGS
    source = settings or {}
    _OPENAI_SETTINGS = {
        "base_url": str(source.get("base_url", "") or "").strip(),
        "api_key": str(source.get("api_key", "") or "").strip(),
        "model": str(source.get("model", "") or "").strip(),
    }


class OpenAICompatEngine(BaseEngine):
    """OpenAI 兼容的 /chat/completions 引擎（未配置时不可用）。"""

    key = "openai"
    label = "OpenAI 兼容"
    err_request = "OpenAI 兼容请求失败"
    err_parse = "OpenAI 兼容响应无法解析"

    def available(self) -> bool:
        """三项配置齐全时才可用。

        Returns:
            是否已完成配置。
        """
        settings = _OPENAI_SETTINGS
        return bool(
            settings.get("base_url")
            and settings.get("api_key")
            and settings.get("model")
        )

    def translate(self, text: str, src: str, tgt: str) -> str:
        """调用 chat/completions 接口翻译。

        Args:
            text: 原文。
            src: 源语言。
            tgt: 目标语言。

        Returns:
            译文。

        Raises:
            EngineError: 未配置、请求失败或响应结构异常。
        """
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        if not self.available():
            raise EngineError(i18n.t("engine.openai.not_configured"))

        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)
        settings = _OPENAI_SETTINGS
        url = "%s/chat/completions" % settings["base_url"].rstrip("/")
        src_name = LANGUAGES.get(resolved_src, resolved_src)
        tgt_name = LANGUAGES.get(resolved_tgt, resolved_tgt)
        payload = {
            "model": settings["model"],
            "temperature": 0.2,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a professional translator. Translate the user's text "
                        "from %s to %s. Output only the translated text."
                        % (src_name, tgt_name)
                    ),
                },
                {"role": "user", "content": cleaned},
            ],
        }
        headers = {
            "Authorization": "Bearer %s" % settings["api_key"],
            "Content-Type": "application/json",
        }
        _status, data = _http_json(
            "post",
            url,
            self.timeout,
            i18n.t("engine.openai.err_request"),
            i18n.t("engine.openai.err_parse"),
            json=payload,
            headers=headers,
        )

        try:
            translated = str(data["choices"][0]["message"]["content"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise EngineError(i18n.t("engine.openai.missing_field")) from exc
        if not translated:
            raise EngineError(i18n.t("engine.openai.empty"))
        return translated


# ---------------------------------------------------------------------------
# 自定义引擎（用户在 config.json → custom_engines 里自行添加的开源 / 第三方引擎）
# ---------------------------------------------------------------------------
#: 自定义引擎支持的类型：
#: - libretranslate：开源 LibreTranslate（自建或公共实例），POST /translate
#: - deepl：DeepL 官方 API（Free / Pro）
#: - openai：任意 OpenAI 兼容 /chat/completions（Ollama、LM Studio、DeepSeek 等）
#: - generic：通用 HTTP JSON 接口（url / headers / body / response_path 模板）
CUSTOM_ENGINE_TYPES = ("libretranslate", "deepl", "openai", "generic")
#: 内置引擎 key（自定义引擎不得占用）
BUILTIN_ENGINE_KEYS = ("caiyun", "hunyuan", "mymemory", "google", "mozhi", "openai")

#: LibreTranslate 语言代码（应用代码 → LibreTranslate 代码；未列出的原样传递）
_LIBRE_CODES: Dict[str, str] = {"zh-CN": "zh", "zh-TW": "zt", "fil": "tl"}
#: DeepL 语言代码（源语言 / 目标语言）
_DEEPL_SOURCE: Dict[str, str] = {
    "zh-CN": "ZH", "zh-TW": "ZH", "en": "EN", "ja": "JA", "ko": "KO",
    "de": "DE", "fr": "FR", "es": "ES", "pt": "PT", "id": "ID", "vi": "VI", "th": "TH",
}
_DEEPL_TARGET: Dict[str, str] = {
    "zh-CN": "ZH-HANS", "zh-TW": "ZH-HANT", "en": "EN-US", "ja": "JA", "ko": "KO",
    "de": "DE", "fr": "FR", "es": "ES", "pt": "PT-BR", "id": "ID", "vi": "VI", "th": "TH",
}
#: 自定义引擎 key 规则：小写字母开头，仅含小写字母 / 数字 / 下划线，2~32 位
_CUSTOM_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")


def is_valid_custom_key(key: str) -> bool:
    """判断自定义引擎 key 是否合法（小写字母开头，2~32 位，仅小写字母 / 数字 / 下划线）。

    Args:
        key: 待校验的 key。

    Returns:
        合法返回 True。
    """
    return bool(_CUSTOM_KEY_RE.match(str(key or "").strip().lower()))


#: 自定义引擎「从模板添加」的预设（UI 对话框使用；不直接注册为内置引擎）。
#: 每个预设是一份完整的 custom_engines 条目，用户只需补上自己的 API Key。
CUSTOM_ENGINE_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "deepl_free",
        "label": "DeepL API Free",
        "key": "deepl_free",
        "name": "DeepL Free",
        "type": "deepl",
        "url": "",
        "api_key": "",
        "timeout": 10,
    },
    {
        "id": "libretranslate",
        "label": "LibreTranslate (self-hosted)",
        "key": "libretranslate",
        "name": "LibreTranslate",
        "type": "libretranslate",
        "url": "http://127.0.0.1:5000",
        "api_key": "",
        "timeout": 10,
    },
    {
        "id": "ollama",
        "label": "Ollama (local, offline)",
        "key": "ollama",
        "name": "Ollama",
        "type": "openai",
        "url": "http://127.0.0.1:11434/v1",
        "api_key": "",
        "model": "qwen2.5:7b",
        "timeout": 30,
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "key": "openai_api",
        "name": "OpenAI",
        "type": "openai",
        "url": "https://api.openai.com/v1",
        "api_key": "",
        "model": "gpt-4o-mini",
        "timeout": 20,
    },
    {
        "id": "gemini",
        "label": "Google Gemini (OpenAI-compatible, free tier)",
        "key": "gemini",
        "name": "Gemini",
        "type": "openai",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "api_key": "",
        "model": "gemini-2.5-flash",
        "timeout": 20,
    },
    {
        "id": "groq",
        "label": "Groq (free tier)",
        "key": "groq",
        "name": "Groq",
        "type": "openai",
        "url": "https://api.groq.com/openai/v1",
        "api_key": "",
        "model": "llama-3.3-70b-versatile",
        "timeout": 20,
    },
    {
        "id": "mistral",
        "label": "Mistral AI (free tier)",
        "key": "mistral",
        "name": "Mistral",
        "type": "openai",
        "url": "https://api.mistral.ai/v1",
        "api_key": "",
        "model": "mistral-small-latest",
        "timeout": 20,
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "key": "openrouter",
        "name": "OpenRouter",
        "type": "openai",
        "url": "https://openrouter.ai/api/v1",
        "api_key": "",
        "model": "openai/gpt-4o-mini",
        "timeout": 20,
    },
    {
        "id": "deepseek",
        "label": "DeepSeek",
        "key": "deepseek",
        "name": "DeepSeek",
        "type": "openai",
        "url": "https://api.deepseek.com/v1",
        "api_key": "",
        "model": "deepseek-chat",
        "timeout": 20,
    },
    {
        "id": "azure",
        "label": "Microsoft Translator (Azure)",
        "key": "azure",
        "name": "Microsoft Translator",
        "type": "generic",
        "url": "https://api.cognitive.microsofttranslator.com/translate?api-version=3.0&from={src}&to={tgt}",
        "api_key": "",
        "timeout": 10,
        "method": "POST",
        "headers": {
            "Ocp-Apim-Subscription-Key": "{api_key}",
            "Content-Type": "application/json",
        },
        "body": [{"Text": "{text}"}],
        "response_path": "0.translations.0.text",
        "lang_map": {"zh-CN": "zh-Hans", "zh-TW": "zh-Hant"},
    },
    {
        "id": "google_cloud",
        "label": "Google Cloud Translation",
        "key": "google_cloud",
        "name": "Google Cloud",
        "type": "generic",
        "url": "https://translation.googleapis.com/language/translate/v2?key={api_key}",
        "api_key": "",
        "timeout": 10,
        "method": "POST",
        "headers": {"Content-Type": "application/json"},
        "body": {
            "q": "{text}",
            "source": "{src}",
            "target": "{tgt}",
            "format": "text",
        },
        "response_path": "data.translations.0.translatedText",
    },
]


def _fill_template(value: Any, ctx: Dict[str, str]) -> Any:
    """递归替换模板中的 ``{text}`` / ``{src}`` / ``{tgt}`` / ``{api_key}`` 占位符。"""
    if isinstance(value, str):
        out = value
        for key, val in ctx.items():
            out = out.replace("{%s}" % key, str(val))
        return out
    if isinstance(value, list):
        return [_fill_template(item, ctx) for item in value]
    if isinstance(value, dict):
        return {k: _fill_template(v, ctx) for k, v in value.items()}
    return value


def pick_path(data: Any, path: str) -> Any:
    """按点分路径取值（列表用数字下标），例如 ``translations.0.text``。"""
    current = data
    for part in [seg for seg in str(path or "").split(".") if seg]:
        if isinstance(current, list):
            try:
                current = current[int(part)]
            except (ValueError, IndexError):
                return None
        elif isinstance(current, dict):
            if part not in current:
                return None
            current = current[part]
        else:
            return None
    return current


class CustomEngine(BaseEngine):
    """由 config.json 的 ``custom_engines`` 项动态生成的自定义引擎。

    Args:
        spec: 配置字典（key / name / type / url / api_key / model / ...）。
        kind: 引擎类型，见 :data:`CUSTOM_ENGINE_TYPES`。
    """

    def __init__(self, spec: Dict[str, Any], kind: str) -> None:
        self.spec = dict(spec)
        self.kind = kind
        self.key = str(spec.get("key") or "").strip().lower()
        self.label = str(spec.get("name") or self.key).strip() or self.key
        self.url = str(spec.get("url") or spec.get("base_url") or "").strip()
        self.api_key = str(spec.get("api_key") or "").strip()
        self.model = str(spec.get("model") or "").strip()
        try:
            read_timeout = float(spec.get("timeout", 8.0) or 8.0)
        except (TypeError, ValueError):
            read_timeout = 8.0
        self.timeout = (3.5, max(1.0, min(60.0, read_timeout)))
        self.chunk_limit = DEFAULT_CHUNK_LIMIT
        lang_map = spec.get("lang_map")
        self.lang_map: Dict[str, str] = dict(lang_map) if isinstance(lang_map, dict) else {}

    def available(self) -> bool:
        """是否已完成配置：openai 需 url + model；deepl 可省略 url；其余需 url。"""
        if self.kind == "deepl":
            return True  # url 可留空（按 api_key 后缀自动选 Free / Pro 官方地址）
        if self.kind == "openai":
            return bool(self.url and self.model)
        return bool(self.url)

    def supports(self, src: str, tgt: str) -> bool:
        """是否支持 ``src -> tgt``；DeepL 不支持的语言（ms / fil）会被跳过。"""
        if src == tgt:
            return False
        if self.kind == "deepl":
            return src in _DEEPL_SOURCE and tgt in _DEEPL_TARGET
        return True

    def _code(self, app_code: str, target: bool = False) -> str:
        """把应用语言代码映射为当前引擎使用的代码。"""
        mapped = self.lang_map.get(app_code)
        if mapped:
            return str(mapped)
        if self.kind == "libretranslate":
            return _LIBRE_CODES.get(app_code, app_code)
        if self.kind == "deepl":
            return (_DEEPL_TARGET if target else _DEEPL_SOURCE).get(app_code, app_code.upper())
        return app_code

    def translate(self, text: str, src: str, tgt: str) -> str:
        """调用自定义引擎翻译，超长文本先分块再逐块请求。"""
        cleaned = (text or "").strip()
        if not cleaned:
            return ""
        if not self.available():
            raise EngineError(i18n.t("engine.custom.not_configured", name=self.label))
        resolved_src, resolved_tgt = _resolve_pair(src, tgt, cleaned)
        if not self.supports(resolved_src, resolved_tgt):
            raise EngineError(
                i18n.t(
                    "engine.custom.unsupported",
                    name=self.label,
                    pair=pair_label(resolved_src, resolved_tgt),
                )
            )
        return self._run_chunks(
            chunk_text(cleaned, limit=self.chunk_limit),
            lambda chunk: self._translate_chunk(chunk, resolved_src, resolved_tgt),
        )

    def _translate_chunk(self, text: str, src: str, tgt: str) -> str:
        """按引擎类型构造请求并解析译文。"""
        err_request = i18n.t("engine.custom.err_request", name=self.label)
        err_parse = i18n.t("engine.custom.err_parse", name=self.label)
        bad = i18n.t("engine.custom.bad_response", name=self.label)

        if self.kind == "libretranslate":
            url = self.url.rstrip("/")
            if not url.endswith("/translate"):
                url += "/translate"
            payload: Dict[str, Any] = {
                "q": text,
                "source": self._code(src),
                "target": self._code(tgt, True),
                "format": "text",
            }
            if self.api_key:
                payload["api_key"] = self.api_key
            _status, data = _http_json("post", url, self.timeout, err_request, err_parse, json=payload)
            if not isinstance(data, dict):
                raise EngineError(bad)
            translated = str(data.get("translatedText", "") or "")
            if not translated.strip():
                raise EngineError(bad)
            return html.unescape(translated)

        if self.kind == "deepl":
            base = self.url or (
                "https://api-free.deepl.com" if self.api_key.endswith(":fx") else "https://api.deepl.com"
            )
            url = base.rstrip("/")
            if not url.endswith("/v2/translate"):
                url += "/v2/translate"
            payload = {"text": [text], "target_lang": self._code(tgt, True)}
            source_code = self._code(src)
            if source_code:
                payload["source_lang"] = source_code
            headers = {"Authorization": "DeepL-Auth-Key %s" % self.api_key}
            _status, data = _http_json(
                "post", url, self.timeout, err_request, err_parse, json=payload, headers=headers
            )
            try:
                translated = str(data["translations"][0]["text"])
            except (KeyError, IndexError, TypeError) as exc:
                raise EngineError(bad) from exc
            if not translated.strip():
                raise EngineError(bad)
            return translated

        if self.kind == "openai":
            url = self.url.rstrip("/")
            if not url.endswith("/chat/completions"):
                url += "/chat/completions"
            payload = {
                "model": self.model,
                "temperature": 0.2,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a professional translator. Translate the user's text "
                            "from %s to %s. Output only the translated text."
                            % (LANGUAGES.get(src, src), LANGUAGES.get(tgt, tgt))
                        ),
                    },
                    {"role": "user", "content": text},
                ],
            }
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = "Bearer %s" % self.api_key
            _status, data = _http_json(
                "post", url, self.timeout, err_request, err_parse, json=payload, headers=headers
            )
            try:
                translated = str(data["choices"][0]["message"]["content"]).strip()
            except (KeyError, IndexError, TypeError) as exc:
                raise EngineError(bad) from exc
            if not translated:
                raise EngineError(i18n.t("engine.custom.empty", name=self.label))
            return translated

        # generic：通用 HTTP JSON 模板
        method = str(self.spec.get("method") or "POST").strip().upper()
        if method not in ("GET", "POST"):
            method = "POST"
        ctx = {
            "text": text,
            "src": self._code(src),
            "tgt": self._code(tgt, True),
            "api_key": self.api_key,
        }
        url = _fill_template(self.url, ctx)
        raw_headers = self.spec.get("headers")
        headers = _fill_template(raw_headers, ctx) if isinstance(raw_headers, dict) else {}
        body = _fill_template(self.spec.get("body"), ctx)
        kwargs: Dict[str, Any] = {"headers": {str(k): str(v) for k, v in headers.items()}}
        if method == "GET":
            kwargs["params"] = body if isinstance(body, dict) else {}
        elif isinstance(body, str):
            kwargs["data"] = body.encode("utf-8")
        elif body is not None:
            kwargs["json"] = body
        _status, data = _http_json(
            method.lower(), url, self.timeout, err_request, err_parse, **kwargs
        )
        path = str(self.spec.get("response_path") or "").strip()
        value = pick_path(data, path) if path else None
        if value is None and isinstance(data, dict):
            value = data.get("translatedText") or data.get("translation")
        if value is None or not str(value).strip():
            raise EngineError(bad)
        return html.unescape(str(value))


def configure_custom_engines(specs: Any) -> List[str]:
    """注册 / 刷新自定义引擎（先移除上一次注册的自定义引擎，再按配置顺序注册）。

    非法项（缺 key、key 冲突、未知 type、key 不合规）会被静默忽略，不影响内置引擎。

    Args:
        specs: config.json 的 ``custom_engines`` 列表。

    Returns:
        本次成功注册的引擎 key 列表。
    """
    for key in list(ENGINES):
        if key not in BUILTIN_ENGINE_KEYS:
            ENGINES.pop(key, None)
    for key in list(ENGINE_LABELS):
        if key != "auto" and key not in BUILTIN_ENGINE_KEYS:
            ENGINE_LABELS.pop(key, None)
    added: List[str] = []
    if not isinstance(specs, (list, tuple)):
        return added
    used = set(ENGINES) | {"auto"}
    for spec in specs:
        if not isinstance(spec, dict):
            continue
        key = str(spec.get("key") or "").strip().lower()
        kind = str(spec.get("type") or "generic").strip().lower()
        if not _CUSTOM_KEY_RE.match(key) or key in used or kind not in CUSTOM_ENGINE_TYPES:
            continue
        engine = CustomEngine(spec, kind)
        ENGINES[key] = engine
        ENGINE_LABELS[key] = engine.label
        used.add(key)
        added.append(key)
    return added


# ---------------------------------------------------------------------------
# 注册表
# ---------------------------------------------------------------------------
ENGINES: Dict[str, BaseEngine] = {
    "caiyun": CaiyunEngine(),
    "hunyuan": HunyuanEngine(),
    "mymemory": MyMemoryEngine(),
    "google": GoogleEngine(),
    "mozhi": MozhiEngine(),
    "openai": OpenAICompatEngine(),
}

#: auto 模式下的尝试顺序（openai 排在最后，避免免费链路未测就产生费用）
#: 混元（腾讯翻译君匿名接口）质量高、延迟约 0.8s，排在最前；失败会进入冷却并回退。
#: Mozhi（Yandex 引擎）在 MyMemory 之前：无每日字符配额、小语种质量更稳；失败会进入冷却并回退。
AUTO_ORDER: List[str] = ["hunyuan", "caiyun", "mozhi", "mymemory", "google"]

#: 引擎失败后的冷却秒数：冷却期内自动回退把它排到健康引擎之后（避免每次都等它超时）
ENGINE_COOLDOWN_SECONDS = 60.0

#: 引擎 key -> 冷却截止时间（time.monotonic()）
_ENGINE_HEALTH: Dict[str, float] = {}
_HEALTH_LOCK = threading.Lock()


def _mark_engine_failure(key: str) -> None:
    """记录引擎失败：进入冷却期，后续自动请求优先走健康引擎。

    Args:
        key: 引擎 key。
    """
    with _HEALTH_LOCK:
        _ENGINE_HEALTH[key] = time.monotonic() + ENGINE_COOLDOWN_SECONDS


def _mark_engine_success(key: str) -> None:
    """记录引擎成功：立即解除冷却。

    Args:
        key: 引擎 key。
    """
    with _HEALTH_LOCK:
        _ENGINE_HEALTH.pop(key, None)


def reset_engine_health() -> None:
    """清空全部引擎的冷却状态（测试与切换配置后复位用）。"""
    with _HEALTH_LOCK:
        _ENGINE_HEALTH.clear()


def _healthy_first(chain: List[str]) -> List[str]:
    """把仍在冷却期的引擎移到候选链末尾（保持各自原有相对顺序）。

    Args:
        chain: 原候选引擎 key 列表。

    Returns:
        健康引擎在前、冷却引擎在后的新列表；没有引擎在冷却期时原样返回。
    """
    now = time.monotonic()
    with _HEALTH_LOCK:
        cooling = {key for key, until in _ENGINE_HEALTH.items() if until > now}
    if not cooling:
        return chain
    healthy = [key for key in chain if key not in cooling]
    cooled = [key for key in chain if key in cooling]
    return healthy + cooled


# ---------------------------------------------------------------------------
# 缓存
# ---------------------------------------------------------------------------
_CACHE: "OrderedDict[Tuple[str, str, str, str], TranslateResult]" = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _cache_get(key: Tuple[str, str, str, str]) -> Optional[TranslateResult]:
    """读取缓存（命中时把该键移到末尾）。

    Args:
        key: 缓存键。

    Returns:
        命中的结果，未命中返回 None。
    """
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached is not None:
            _CACHE.move_to_end(key)
        return cached


def _cache_put(key: Tuple[str, str, str, str], value: TranslateResult) -> None:
    """写入缓存并淘汰最久未使用的条目。

    Args:
        key: 缓存键。
        value: 翻译结果。
    """
    with _CACHE_LOCK:
        _CACHE[key] = value
        _CACHE.move_to_end(key)
        while len(_CACHE) > CACHE_MAX_SIZE:
            _CACHE.popitem(last=False)


def clear_cache() -> None:
    """清空翻译缓存。"""
    with _CACHE_LOCK:
        _CACHE.clear()


def cached_result(
    text: str, src: str = "zh-CN", tgt: str = "en", preferred: str = "auto"
) -> Optional[TranslateResult]:
    """只查缓存、不发请求（供 UI 在把任务丢进线程池之前做短路）。

    Args:
        text: 原文。
        src: 源语言（``auto`` 时与 :func:`translate_with_fallback` 一样按文本检测）。
        tgt: 目标语言。
        preferred: 优先引擎 key 或 ``auto``。

    Returns:
        命中的结果（``elapsed_ms`` 为 0），未命中返回 None。
    """
    if not (text or "").strip():
        return None
    resolved_src = detect_lang(text) if (not src or src == "auto") else src
    cached = _cache_get((preferred or "auto", resolved_src, tgt, text))
    if cached is None:
        return None
    return TranslateResult(
        text=cached.text,
        engine_key=cached.engine_key,
        engine_label=cached.engine_label,
        elapsed_ms=0.0,
    )


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def _brief(exc: BaseException) -> str:
    """把异常压缩成一行简短描述。

    Args:
        exc: 异常对象。

    Returns:
        不超过 120 字符的描述文本。
    """
    message = str(exc) or exc.__class__.__name__
    message = " ".join(message.split())
    return message[:120]


def _build_order(preferred: str) -> List[str]:
    """根据用户偏好生成引擎尝试顺序（去重保序，不做语言能力过滤）。

    候选链：``preferred``（非 auto 且在注册表内时排最前）+
    ``AUTO_ORDER`` + ``openai``（仅当已配置、``available()`` 为 True 时才排入）。

    Args:
        preferred: 用户选择的引擎 key，``auto`` 表示自动。

    Returns:
        引擎 key 列表。
    """
    chain = list(AUTO_ORDER)
    openai_engine = ENGINES.get("openai")
    if openai_engine is not None and openai_engine.available():
        chain.append("openai")
    # 自定义引擎（按注册顺序）追加在最后，仅在已启用且配置完整时参与自动回退
    for key in ENGINES:
        if key in chain or key == "openai":
            continue
        engine = ENGINES[key]
        if engine.available():
            chain.append(key)
    if not preferred or preferred == "auto" or preferred not in ENGINES:
        return _healthy_first(chain)
    return [preferred] + _healthy_first([key for key in chain if key != preferred])


def _engine_supports(engine: Any, src: str, tgt: str) -> bool:
    """判断引擎是否支持 ``src -> tgt`` 方向。

    没有 ``supports()`` 的替身对象（测试桩）按「支持」处理，保持兼容。

    Args:
        engine: 引擎实例。
        src: 源语言代码（已归一化）。
        tgt: 目标语言代码。

    Returns:
        支持返回 True。
    """
    supports = getattr(engine, "supports", None)
    if callable(supports):
        return bool(supports(src, tgt))
    return True


def translate_with_fallback(
    text: str,
    src: str = "zh-CN",
    tgt: str = "en",
    preferred: str = "auto",
) -> TranslateResult:
    """按顺序尝试引擎完成翻译，并带 LRU 缓存与语言能力路由。

    ``src`` 为 ``auto`` 时先按文本检测语言；候选引擎按
    ``available() and supports(src, tgt)`` 过滤——不支持该语言方向的引擎
    （例如彩云之于 ms / fil）会被静默跳过，不发请求、不计入错误汇总。

    Args:
        text: 原文。
        src: 源语言（见 :data:`LANGUAGES` 的 18 种语言代码，或 ``auto``）。
        tgt: 目标语言。
        preferred: 优先引擎 key 或 ``auto``。

    Returns:
        :class:`TranslateResult`，其中 ``engine_label`` 是实际成功的引擎。

    Raises:
        AllEnginesFailed: 所有候选引擎都失败，或没有任何引擎支持该语言方向。
    """
    source_text = text or ""
    if not source_text.strip():
        return TranslateResult(text="", engine_key="none", engine_label="", elapsed_ms=0.0)

    # src 为 auto 时先归一化，保证能力判断与缓存键一致
    resolved_src = detect_lang(source_text) if (not src or src == "auto") else src

    cache_key = (preferred or "auto", resolved_src, tgt, source_text)
    cached = _cache_get(cache_key)
    if cached is not None:
        return TranslateResult(
            text=cached.text,
            engine_key=cached.engine_key,
            engine_label=cached.engine_label,
            elapsed_ms=0.0,
        )

    # 先按「可用 + 支持该语言方向」筛出候选引擎
    candidates: List[str] = []
    for engine_key in _build_order(preferred or "auto"):
        engine = ENGINES.get(engine_key)
        if engine is None:
            continue
        if not engine.available():
            continue
        if not _engine_supports(engine, resolved_src, tgt):
            continue
        candidates.append(engine_key)
    if not candidates:
        raise AllEnginesFailed(
            i18n.t("engine.fallback.no_engine_for_pair", pair=pair_label(resolved_src, tgt))
        )

    errors: List[str] = []
    started = time.perf_counter()
    for engine_key in candidates:
        engine = ENGINES[engine_key]
        try:
            translated = engine.translate(source_text, resolved_src, tgt)
        except Exception as exc:  # noqa: BLE001 - 逐个引擎回退，需捕获所有异常
            _mark_engine_failure(engine_key)
            errors.append(
                "%s: %s" % (engine_label(engine.key, engine.label), _brief(exc))
            )
            continue
        if not translated or not translated.strip():
            _mark_engine_failure(engine_key)
            errors.append(
                i18n.t(
                    "engine.fallback.empty_result",
                    label=engine_label(engine.key, engine.label),
                )
            )
            continue
        _mark_engine_success(engine_key)
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        result = TranslateResult(
            text=translated,
            engine_key=engine.key,
            engine_label=engine_label(engine.key, engine.label),
            elapsed_ms=elapsed_ms,
        )
        _cache_put(cache_key, result)
        return result

    raise AllEnginesFailed(
        i18n.t("engine.fallback.sep").join(errors) if errors else i18n.t("engine.fallback.none")
    )


if __name__ == "__main__":  # pragma: no cover - 手工自测入口
    i18n.ensure_utf8_streams()
    print(translate_with_fallback("你好世界，今天天气不错", "zh-CN", "en", "auto"))
    print(translate_with_fallback("Hello world, nice to meet you", "en", "zh-CN", "auto"))
