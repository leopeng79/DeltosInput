"""翻译引擎层。

统一封装多个免费/可选翻译后端，并提供：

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
import re
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import requests

import i18n

CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]")

# ---------------------------------------------------------------------------
# 语言注册表（新增语言：在 LANGUAGES / LANG_CODE 各加一行，再在 LANG_PAIRS 加方向）
# ---------------------------------------------------------------------------
#: 语言注册表：应用层语言代码 -> 显示名
#: （ms / fil 彩云不支持，由 :meth:`CaiyunEngine.supports` 跳过、自动走 MyMemory）
LANGUAGES: Dict[str, str] = {
    "zh-CN": "中文",
    "en": "English",
    "ja": "日本語",
    "ko": "韩语",
    "ms": "马来语",
    "fil": "菲律宾语",
}

#: 语言代码 -> 显示名（界面菜单、浮窗徽标、OpenAI 提示词共用），等价于 :data:`LANGUAGES`
LANG_NAMES: Dict[str, str] = LANGUAGES

#: 兼容旧名（等价于 :data:`LANG_NAMES`）
LANG_NAME: Dict[str, str] = LANG_NAMES

#: 应用层语言代码 -> 引擎层语言短码（彩云 / Google / MyMemory 使用）
LANG_CODE: Dict[str, str] = {
    "zh-CN": "zh",
    "en": "en",
    "ja": "ja",
    "ko": "ko",
    "ms": "ms",
    "fil": "fil",
}

#: 菜单可选的语言方向：(源语言, 目标语言)；菜单「翻译语言 ▸」按此顺序生成
LANG_PAIRS: List[Tuple[str, str]] = [
    ("zh-CN", "en"),
    ("en", "zh-CN"),
    ("zh-CN", "ja"),
    ("ja", "zh-CN"),
    ("zh-CN", "ko"),
    ("ko", "zh-CN"),
    ("zh-CN", "ms"),
    ("ms", "zh-CN"),
    ("zh-CN", "fil"),
    ("fil", "zh-CN"),
]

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

#: 引擎显示名（``auto`` 为自动模式），全项目唯一来源：
#: 浮窗下拉框、托盘菜单、关于对话框都从这里取名字。
ENGINE_LABELS: Dict[str, str] = {
    "auto": "自动（智能回退）",
    "caiyun": "彩云小译",
    "mymemory": "MyMemory",
    "google": "Google",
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

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 CC-IME/0.1.0"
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
    chunk_limit = DEFAULT_CHUNK_LIMIT
    err_request = "彩云小译请求失败"
    err_parse = "彩云小译响应无法解析"
    #: 彩云只支持 zh / en / ja / ko 互译（ms / fil 会返回 rc=-1「Unsupported trans_type」）
    supported_languages = frozenset({"zh-CN", "en", "ja", "ko"})

    def supports(self, src: str, tgt: str) -> bool:
        """彩云只支持 zh-CN / en / ja / ko 之间的互译。

        Args:
            src: 源语言代码。
            tgt: 目标语言代码。

        Returns:
            两端都在支持列表内返回 True；否则返回 False（调用方会跳过本引擎）。
        """
        return src in self.supported_languages and tgt in self.supported_languages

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
        src_code = LANG_CODE.get(resolved_src, "zh")
        tgt_code = LANG_CODE.get(resolved_tgt, "en")
        trans_type = "%s2%s" % (src_code, tgt_code)

        results: List[str] = []
        for chunk in chunk_text(cleaned, limit=self.chunk_limit):
            results.append(self._translate_chunk(chunk, trans_type))
        return "".join(results)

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

        results: List[str] = []
        for chunk in chunk_text(cleaned, limit=self.chunk_limit, by_bytes=True):
            results.append(self._translate_chunk(chunk, langpair))
        return "".join(results)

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

        results: List[str] = []
        for chunk in chunk_text(cleaned, limit=self.chunk_limit):
            results.append(self._translate_chunk(chunk, resolved_src, resolved_tgt))
        return "".join(results)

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
        src_name = LANG_NAMES.get(resolved_src, resolved_src)
        tgt_name = LANG_NAMES.get(resolved_tgt, resolved_tgt)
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
# 注册表
# ---------------------------------------------------------------------------
ENGINES: Dict[str, BaseEngine] = {
    "caiyun": CaiyunEngine(),
    "mymemory": MyMemoryEngine(),
    "google": GoogleEngine(),
    "openai": OpenAICompatEngine(),
}

#: auto 模式下的尝试顺序（openai 排在最后，避免免费链路未测就产生费用）
AUTO_ORDER: List[str] = ["caiyun", "mymemory", "google"]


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
    if not preferred or preferred == "auto" or preferred not in ENGINES:
        return chain
    return [preferred] + [key for key in chain if key != preferred]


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
        src: 源语言，``zh-CN`` / ``en`` / ``ja`` / ``ko`` / ``ms`` / ``fil`` / ``auto``。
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
            errors.append(
                "%s: %s" % (engine_label(engine.key, engine.label), _brief(exc))
            )
            continue
        if not translated or not translated.strip():
            errors.append(
                i18n.t(
                    "engine.fallback.empty_result",
                    label=engine_label(engine.key, engine.label),
                )
            )
            continue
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
    print(translate_with_fallback("你好世界，今天天气不错", "zh-CN", "en", "auto"))
    print(translate_with_fallback("Hello world, nice to meet you", "en", "zh-CN", "auto"))
