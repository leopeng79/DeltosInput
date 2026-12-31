"""翻译历史记录模块（纯 Python，不依赖 Qt）。

把每次成功翻译的「原文 / 译文 / 语言方向 / 引擎」保存到 ``history.json``
（与 ``config.json`` 同目录，绿色便携：整个目录拷走即带走历史），供浮窗与
主菜单的「历史记录」对话框重新调用历史文本。

设计要点：
- 文件格式 ``{"version": 1, "entries": [...]}``，UTF-8 不转义中文，原子写入
  （先写 ``history.json.tmp`` 再 ``os.replace``），损坏或缺失时按空历史处理；
- 同一 (原文, 源语言, 目标语言) 只保留最新一条并置顶（去重）；
- 最多保留 :data:`MAX_ENTRIES` 条，超出截断最旧的；
- 所有读写加模块级可重入锁，允许后台翻译线程（即时翻译）与主线程（浮窗）并发调用。
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

import config

#: 历史记录最多保留的条数
MAX_ENTRIES = 100

#: 历史文件名（与 config.json 同目录）
HISTORY_FILENAME = "history.json"

_LOCK = threading.RLock()


def default_history_path() -> str:
    """计算 history.json 的默认路径：与当前 ``config.CONFIG_PATH`` 同目录。

    Returns:
        历史文件绝对路径。
    """
    base_dir = os.path.dirname(os.path.abspath(config.CONFIG_PATH))
    return os.path.join(base_dir, HISTORY_FILENAME)


def _resolve_path(path: Optional[str]) -> str:
    """返回实际使用的历史文件路径。"""
    return path or default_history_path()


def _normalize_entry(raw: Any) -> Optional[Dict[str, Any]]:
    """把文件里的一条原始记录规范化为标准结构；无效记录返回 None。

    Args:
        raw: 从 JSON 读到的原始对象。

    Returns:
        标准记录字典，或 None（记录无效）。
    """
    if not isinstance(raw, dict):
        return None
    text = str(raw.get("text", "") or "")
    translated = str(raw.get("translated", "") or "")
    if not text.strip() or not translated.strip():
        return None
    try:
        ts = int(raw.get("ts", 0) or 0)
    except (TypeError, ValueError):
        ts = 0
    entry_id = str(raw.get("id", "") or "") or uuid.uuid4().hex[:12]
    return {
        "id": entry_id,
        "ts": ts,
        "src": str(raw.get("src", "") or ""),
        "tgt": str(raw.get("tgt", "") or ""),
        "text": text,
        "translated": translated,
        "engine": str(raw.get("engine", "") or ""),
    }


def _read_entries(path: str) -> List[Dict[str, Any]]:
    """读取并校验历史文件（不加锁，调用方负责加锁）。"""
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError):
        return []
    raw_entries: Any = data.get("entries") if isinstance(data, dict) else data
    if not isinstance(raw_entries, list):
        return []
    entries: List[Dict[str, Any]] = []
    for raw in raw_entries:
        entry = _normalize_entry(raw)
        if entry is not None:
            entries.append(entry)
    return entries[:MAX_ENTRIES]


def _write_entries(path: str, entries: List[Dict[str, Any]]) -> bool:
    """原子写入历史文件（不加锁，调用方负责加锁）。

    Args:
        path: 目标路径。
        entries: 记录列表。

    Returns:
        成功返回 True，失败返回 False。
    """
    tmp_path = path + ".tmp"
    payload = {"version": 1, "entries": entries}
    try:
        with open(tmp_path, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=1)
        os.replace(tmp_path, path)
        return True
    except OSError:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
        return False


def load(path: Optional[str] = None) -> List[Dict[str, Any]]:
    """读取全部历史记录（最新在前）。

    Args:
        path: 历史文件路径，默认 :func:`default_history_path`。

    Returns:
        记录列表；文件不存在或损坏时返回空列表。
    """
    target = _resolve_path(path)
    with _LOCK:
        return _read_entries(target)


def record(
    text: str,
    translated: str,
    src: str = "",
    tgt: str = "",
    engine: str = "",
    path: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """新增一条历史记录（最新在前；相同原文 + 方向去重并置顶）。

    Args:
        text: 原文。
        translated: 译文。
        src: 源语言代码。
        tgt: 目标语言代码。
        engine: 引擎 key，例如 ``caiyun``。
        path: 历史文件路径，默认 :func:`default_history_path`。

    Returns:
        新记录字典；原文或译文为空时不记录并返回 None。
    """
    original = (text or "").strip()
    result = (translated or "").strip()
    if not original or not result:
        return None
    entry: Dict[str, Any] = {
        "id": uuid.uuid4().hex[:12],
        "ts": int(time.time()),
        "src": str(src or ""),
        "tgt": str(tgt or ""),
        "text": original,
        "translated": result,
        "engine": str(engine or ""),
    }
    target = _resolve_path(path)
    with _LOCK:
        entries = [
            item
            for item in _read_entries(target)
            if not (item["text"] == original and item["src"] == entry["src"] and item["tgt"] == entry["tgt"])
        ]
        entries.insert(0, entry)
        _write_entries(target, entries[:MAX_ENTRIES])
    return entry


def remove(entry_id: str, path: Optional[str] = None) -> bool:
    """按 id 删除一条历史记录。

    Args:
        entry_id: 记录 id。
        path: 历史文件路径。

    Returns:
        找到并删除返回 True，否则 False。
    """
    target = _resolve_path(path)
    with _LOCK:
        entries = _read_entries(target)
        kept = [item for item in entries if item["id"] != entry_id]
        if len(kept) == len(entries):
            return False
        _write_entries(target, kept)
        return True


def clear(path: Optional[str] = None) -> bool:
    """清空全部历史记录（保留空的历史文件）。

    Args:
        path: 历史文件路径。

    Returns:
        写入成功返回 True。
    """
    target = _resolve_path(path)
    with _LOCK:
        return _write_entries(target, [])
