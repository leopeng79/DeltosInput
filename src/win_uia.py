"""UI Automation 屏幕取词（即时翻译「悬停取词」用）。

通过 Windows UI Automation 的 TextPattern 读取鼠标位置处的单词：

1. ``IUIAutomation::ElementFromPoint`` 取坐标处的控件；
2. ``GetCurrentPatternAs(UIA_TextPatternId)`` 取文本模式；
3. ``RangeFromPoint`` 取坐标处的文本范围，``ExpandToEnclosingUnit(Word)`` 扩展为单词；
4. ``GetText`` 读出单词文本。

纯 ctypes 实现（不依赖 comtypes / pywin32 的 UIA 封装）；任何一步失败（控件不支持
TextPattern、COM 未初始化、非 Windows 等）都返回空串，由调用方安静跳过。

回退：普通 Win32 ``Edit`` 控件（以及许多对话框输入框）不提供 UIA TextPattern，
此时改用 ``EM_CHARFROMPOS`` 定位鼠标处的字符，再用 ``WM_GETTEXT`` 取文本并按词边界
截取；带 ``ES_PASSWORD`` 的密码框一律跳过。RichEdit / 浏览器 / Word 等控件走
TextPattern 主路径。

注意：本模块的 COM 对象按线程缓存，必须在同一个线程内调用（鼠标监听线程）。
"""

from __future__ import annotations

import ctypes
import re
import sys
import threading
from ctypes import wintypes
from typing import Any, Optional

#: UIA_TextPatternId
UIA_TEXT_PATTERN_ID = 10014
#: TextUnit_Word
TEXT_UNIT_WORD = 2
#: 取词结果的最大字符数（超过视为异常，丢弃）
MAX_WORD_CHARS = 48

_CLSID_CUIAUTOMATION = "{ff48dba4-60ef-4201-aa87-54103eef594e}"
_IID_IUIAUTOMATION = "{30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}"
_IID_IUIAUTOMATION_TEXT_PATTERN = "{32eba289-3583-42c9-9c59-3b6d9a1e9b6a}"

#: 需要从单词两端剔除的标点 / 空白
_TRIM_CHARS = " \t\r\n\u3000.,;:!?\"'()[]{}<>`~@#$%^&*+=|\\/“”‘’《》〈〉「」『』【】、，。；：！？…—·"


class _GUID(ctypes.Structure):
    """Windows GUID 结构（供 CoCreateInstance / QueryInterface 使用）。"""

    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(text: str) -> _GUID:
    """把 ``{xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx}`` 形式的字符串转成 GUID 结构。"""
    raw = text.strip("{}")
    parts = raw.split("-")
    data4 = bytes.fromhex(parts[3] + parts[4])
    return _GUID(
        int(parts[0], 16),
        int(parts[1], 16),
        int(parts[2], 16),
        (ctypes.c_ubyte * 8)(*data4),
    )


class _UiaSession:
    """单个线程内的 UIA 会话：持有 IUIAutomation 指针并封装 vtable 调用。"""

    def __init__(self) -> None:
        if not sys.platform.startswith("win"):
            raise OSError("UI Automation is only available on Windows")
        self._ole32 = ctypes.WinDLL("ole32", use_last_error=True)
        self._oleaut32 = ctypes.WinDLL("oleaut32", use_last_error=True)
        self._ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
        self._ole32.CoInitializeEx.restype = ctypes.c_long
        self._ole32.CoCreateInstance.argtypes = [
            ctypes.POINTER(_GUID),
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(_GUID),
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._ole32.CoCreateInstance.restype = ctypes.c_long
        self._oleaut32.SysFreeString.argtypes = [ctypes.c_void_p]
        self._oleaut32.SysFreeString.restype = None
        self._oleaut32.SafeArrayGetLBound.argtypes = [
            ctypes.c_void_p,
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_long),
        ]
        self._oleaut32.SafeArrayGetLBound.restype = ctypes.c_long
        self._oleaut32.SafeArrayGetUBound.argtypes = [
            ctypes.c_void_p,
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_long),
        ]
        self._oleaut32.SafeArrayGetUBound.restype = ctypes.c_long
        self._oleaut32.SafeArrayAccessData.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._oleaut32.SafeArrayAccessData.restype = ctypes.c_long
        self._oleaut32.SafeArrayUnaccessData.argtypes = [ctypes.c_void_p]
        self._oleaut32.SafeArrayUnaccessData.restype = ctypes.c_long
        self._oleaut32.SafeArrayDestroy.argtypes = [ctypes.c_void_p]
        self._oleaut32.SafeArrayDestroy.restype = ctypes.c_long
        # COINIT_APARTMENTTHREADED = 0x2；重复初始化返回 S_FALSE/RPC_E_CHANGED_MODE，都无妨
        self._ole32.CoInitializeEx(None, 0x2)
        automation = ctypes.c_void_p()
        hr = self._ole32.CoCreateInstance(
            ctypes.byref(_guid(_CLSID_CUIAUTOMATION)),
            None,
            1,  # CLSCTX_INPROC_SERVER
            ctypes.byref(_guid(_IID_IUIAUTOMATION)),
            ctypes.byref(automation),
        )
        if hr != 0 or not automation.value:
            raise OSError("CoCreateInstance(CUIAutomation) failed: 0x%08x" % (hr & 0xFFFFFFFF))
        self._automation: Any = automation
        self._text_pattern_iid = _guid(_IID_IUIAUTOMATION_TEXT_PATTERN)

    # -- 底层 vtable 调用 -------------------------------------------------
    @staticmethod
    def _invoke(ptr: Any, index: int, restype: Any, argtypes: list, *args: Any) -> Any:
        """按虚表下标调用 COM 方法（第一个隐式参数为接口指针）。"""
        address = ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0]
        vtable = ctypes.cast(address, ctypes.POINTER(ctypes.c_void_p))
        fn_ptr = vtable[index]
        prototype = ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)
        return prototype(fn_ptr)(ptr, *args)

    def _release(self, ptr: Any) -> None:
        """调用 COM 接口的 Release（虚表下标 2）。"""
        if ptr is None:
            return
        value = ptr.value if isinstance(ptr, ctypes.c_void_p) else ptr
        if not value:
            return
        try:
            self._invoke(ctypes.c_void_p(value), 2, ctypes.c_ulong, [])
        except Exception:  # noqa: BLE001 - 释放失败不影响取词结果
            pass

    def _range_rects(self, text_range: Any) -> list:
        """取文本范围的屏幕坐标矩形列表 ``[(left, top, width, height), ...]``。"""
        psa = ctypes.c_void_p()
        try:
            hr = self._invoke(
                text_range,
                10,  # IUIAutomationTextRange::GetBoundingRectangles
                ctypes.c_long,
                [ctypes.POINTER(ctypes.c_void_p)],
                ctypes.byref(psa),
            )
            if hr != 0 or not psa.value:
                return []
            lb = ctypes.c_long(0)
            ub = ctypes.c_long(0)
            if self._oleaut32.SafeArrayGetLBound(psa, 1, ctypes.byref(lb)) != 0:
                return []
            if self._oleaut32.SafeArrayGetUBound(psa, 1, ctypes.byref(ub)) != 0:
                return []
            count = int(ub.value) - int(lb.value) + 1
            if count < 4:
                return []
            data = ctypes.c_void_p()
            if self._oleaut32.SafeArrayAccessData(psa, ctypes.byref(data)) != 0:
                return []
            rects = []
            try:
                values = ctypes.cast(data, ctypes.POINTER(ctypes.c_double))
                for i in range(count // 4):
                    left = float(values[i * 4])
                    top = float(values[i * 4 + 1])
                    width = float(values[i * 4 + 2])
                    height = float(values[i * 4 + 3])
                    rects.append((left, top, width, height))
            finally:
                self._oleaut32.SafeArrayUnaccessData(psa)
            return rects
        finally:
            if psa.value:
                try:
                    self._oleaut32.SafeArrayDestroy(psa)
                except Exception:  # noqa: BLE001 - 释放失败不影响取词
                    pass

    # -- 对外接口 ---------------------------------------------------------
    def word_at(self, x: int, y: int) -> str:
        """返回屏幕坐标 ``(x, y)`` 处的单词；取不到返回空串。"""
        point = wintypes.POINT(int(x), int(y))
        element = ctypes.c_void_p()
        try:
            hr = self._invoke(
                self._automation,
                7,  # IUIAutomation::ElementFromPoint
                ctypes.c_long,
                [wintypes.POINT, ctypes.POINTER(ctypes.c_void_p)],
                point,
                ctypes.byref(element),
            )
            if hr != 0 or not element.value:
                return ""
            pattern = ctypes.c_void_p()
            try:
                hr = self._invoke(
                    element,
                    14,  # IUIAutomationElement::GetCurrentPatternAs
                    ctypes.c_long,
                    [ctypes.c_int, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)],
                    UIA_TEXT_PATTERN_ID,
                    ctypes.byref(self._text_pattern_iid),
                    ctypes.byref(pattern),
                )
                if hr != 0 or not pattern.value:
                    return ""
                text_range = ctypes.c_void_p()
                try:
                    hr = self._invoke(
                        pattern,
                        3,  # IUIAutomationTextPattern::RangeFromPoint
                        ctypes.c_long,
                        [wintypes.POINT, ctypes.POINTER(ctypes.c_void_p)],
                        point,
                        ctypes.byref(text_range),
                    )
                    if hr != 0 or not text_range.value:
                        return ""
                    hr = self._invoke(
                        text_range,
                        6,  # IUIAutomationTextRange::ExpandToEnclosingUnit
                        ctypes.c_long,
                        [ctypes.c_int],
                        TEXT_UNIT_WORD,
                    )
                    if hr != 0:
                        return ""
                    # 关键校验：RangeFromPoint 在 Chromium / Electron 等控件上对空白区域
                    # 会返回「最近的文字」，ExpandToEnclosingUnit 后得到并不在鼠标下的词。
                    # 用单词范围的屏幕包围盒确认鼠标确实落在词上，空白处一律返回空串。
                    rects = self._range_rects(text_range)
                    if rects and not _point_in_rects(x, y, rects):
                        return ""
                    bstr = ctypes.c_void_p()
                    hr = self._invoke(
                        text_range,
                        12,  # IUIAutomationTextRange::GetText
                        ctypes.c_long,
                        [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)],
                        -1,
                        ctypes.byref(bstr),
                    )
                    if hr != 0 or not bstr.value:
                        return ""
                    try:
                        text = ctypes.wstring_at(bstr.value)
                    finally:
                        self._oleaut32.SysFreeString(bstr)
                    return _normalize_word(text)
                finally:
                    self._release(text_range)
            finally:
                self._release(pattern)
        finally:
            self._release(element)


#: 单词里出现空白 / 控制字符时视为取词异常（例如整行文本）
_SPACE_PATTERN = re.compile(r"[\s\u3000]")
#: 鼠标点是否落在单词包围盒内的容差（像素）
_RECT_TOLERANCE = 3.0


def _point_in_rects(x: float, y: float, rects: list) -> bool:
    """判断点 ``(x, y)`` 是否落在任一屏幕矩形 ``(left, top, width, height)`` 内。"""
    tol = _RECT_TOLERANCE
    for left, top, width, height in rects:
        if width <= 0 or height <= 0:
            continue
        if left - tol <= x <= left + width + tol and top - tol <= y <= top + height + tol:
            return True
    return False


def _normalize_word(text: str) -> str:
    """清理取词结果：去掉两端空白与标点，过滤明显异常的长文本。"""
    word = (text or "").strip(_TRIM_CHARS)
    if not word or len(word) > MAX_WORD_CHARS:
        return ""
    if _SPACE_PATTERN.search(word):
        return ""
    if not any(ch.isalpha() or "\u4e00" <= ch <= "\u9fff" for ch in word):
        return ""
    return word


_THREAD_LOCAL = threading.local()

# -- 普通 Win32 Edit 控件回退 ---------------------------------------------
_WM_GETTEXT = 0x000D
_WM_GETTEXTLENGTH = 0x000E
_WM_GETFONT = 0x0031
_EM_CHARFROMPOS = 0x00D7
_EM_POSFROMCHAR = 0x00D6
_GWL_STYLE = -16
_ES_PASSWORD = 0x0020
_MAX_EDIT_TEXT = 100_000
#: Edit 回退判断鼠标是否落在字符上的容差（像素）
_EDIT_RECT_TOLERANCE = 3

_USER32: Any = None
_GDI32: Any = None


def _gdi32() -> Any:
    """返回配置好参数类型的 gdi32（首次调用时初始化）。"""
    global _GDI32
    if _GDI32 is None:
        lib = ctypes.WinDLL("gdi32", use_last_error=True)
        lib.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        lib.SelectObject.restype = wintypes.HGDIOBJ
        lib.GetTextExtentPoint32W.argtypes = [
            wintypes.HDC,
            wintypes.LPCWSTR,
            ctypes.c_int,
            ctypes.POINTER(wintypes.SIZE),
        ]
        lib.GetTextExtentPoint32W.restype = wintypes.BOOL
        _GDI32 = lib
    return _GDI32


def _user32() -> Any:
    """返回配置好参数类型的 user32（首次调用时初始化）。"""
    global _USER32
    if _USER32 is None:
        if not sys.platform.startswith("win"):
            raise OSError("Win32 Edit fallback is only available on Windows")
        lib = ctypes.WinDLL("user32", use_last_error=True)
        lib.WindowFromPoint.argtypes = [wintypes.POINT]
        lib.WindowFromPoint.restype = wintypes.HWND
        lib.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        lib.GetClassNameW.restype = ctypes.c_int
        lib.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        lib.SendMessageW.restype = ctypes.c_ssize_t
        lib.ScreenToClient.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        lib.ScreenToClient.restype = wintypes.BOOL
        lib.GetDC.argtypes = [wintypes.HWND]
        lib.GetDC.restype = wintypes.HDC
        lib.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        lib.ReleaseDC.restype = ctypes.c_int
        get_long = getattr(lib, "GetWindowLongPtrW", None) or lib.GetWindowLongW
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_ssize_t
        lib._deltos_get_long = get_long
        _USER32 = lib
    return _USER32


def _is_word_char(ch: str) -> bool:
    """判断字符是否属于「单词」内部（字母、数字、汉字、连字符与撇号）。"""
    return ch.isalnum() or ch in "'’_-"


def _word_around(text: str, index: int) -> str:
    """从 ``text`` 中截取包含 ``index`` 的单词并清洗。"""
    if not text:
        return ""
    n = len(text)
    if index >= n:
        index = n - 1
    if index < 0:
        return ""
    if not _is_word_char(text[index]):
        if index > 0 and _is_word_char(text[index - 1]):
            index -= 1
        else:
            return ""
    start = index
    while start > 0 and _is_word_char(text[start - 1]):
        start -= 1
    end = index + 1
    while end < n and _is_word_char(text[end]):
        end += 1
    return _normalize_word(text[start:end])


def _edit_char_cell(hwnd: Any, index: int, text: str) -> Optional[tuple]:
    """返回 Edit 控件中第 ``index`` 个字符的客户区矩形 ``(x, y, w, h)``。"""
    if index < 0 or index >= len(text):
        return None
    ch = text[index]
    if ch in "\r\n":
        return None
    pos = int(_user32().SendMessageW(hwnd, _EM_POSFROMCHAR, index, 0))
    if pos == -1:
        return None
    x = ctypes.c_short(pos & 0xFFFF).value
    y = ctypes.c_short((pos >> 16) & 0xFFFF).value
    width, height = 0, 0
    user32 = _user32()
    gdi32 = _gdi32()
    hdc = user32.GetDC(hwnd)
    try:
        hfont = user32.SendMessageW(hwnd, _WM_GETFONT, 0, 0)
        old = None
        if hdc and hfont:
            old = gdi32.SelectObject(hdc, hfont)
        try:
            size = wintypes.SIZE()
            if hdc and gdi32.GetTextExtentPoint32W(hdc, ch, 1, ctypes.byref(size)):
                width, height = int(size.cx), int(size.cy)
        finally:
            if old:
                gdi32.SelectObject(hdc, old)
    finally:
        if hdc:
            user32.ReleaseDC(hwnd, hdc)
    if width <= 0:
        width = max(8, height)
    if height <= 0:
        height = 16
    return x, y, width, height


def _edit_word_at(x: int, y: int) -> str:
    """普通 Win32 ``Edit`` 控件取词回退（EM_CHARFROMPOS + WM_GETTEXT）。

    与 UIA 路径一样校验鼠标确实落在字符矩形内：``EM_CHARFROMPOS`` 对文字外的
    空白区域也会返回最近的字符，不校验就会在空白处误触发取词。
    """
    if not sys.platform.startswith("win"):
        return ""
    user32 = _user32()
    hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    if not hwnd:
        return ""
    name = ctypes.create_unicode_buffer(64)
    if not user32.GetClassNameW(hwnd, name, 64):
        return ""
    if name.value.lower() != "edit":
        return ""
    try:
        if int(user32._deltos_get_long(hwnd, _GWL_STYLE)) & _ES_PASSWORD:
            return ""
    except Exception:  # noqa: BLE001 - 取样式失败时按普通输入框处理
        pass
    length = int(user32.SendMessageW(hwnd, _WM_GETTEXTLENGTH, 0, 0))
    if length <= 0 or length > _MAX_EDIT_TEXT:
        return ""
    buf = ctypes.create_unicode_buffer(length + 2)
    if int(user32.SendMessageW(hwnd, _WM_GETTEXT, length + 1, ctypes.addressof(buf))) <= 0:
        return ""
    text = buf.value
    point = wintypes.POINT(int(x), int(y))
    if not user32.ScreenToClient(hwnd, ctypes.byref(point)):
        return ""
    if point.x < 0 or point.y < 0:
        return ""
    lparam = ((point.y & 0xFFFF) << 16) | (point.x & 0xFFFF)
    index = int(user32.SendMessageW(hwnd, _EM_CHARFROMPOS, 0, lparam))
    if index < 0 or index > len(text):
        return ""
    if index >= len(text):
        return ""
    # EM_CHARFROMPOS 返回的是离鼠标最近的字符 / 插入位置，可能落在前一个字符的
    # 右半边，因此同时检查 index 与 index-1 两个字符矩形，鼠标真正落在哪个字符上
    # 就用哪个字符取词；两者都不包含鼠标点说明点在空白处，直接放弃。
    tol = _EDIT_RECT_TOLERANCE
    for cand in (index, index - 1):
        if cand < 0 or cand >= len(text):
            continue
        cell = _edit_char_cell(hwnd, cand, text)
        if cell is None:
            continue
        cx, cy, cw, ch = cell
        if cx - tol <= point.x <= cx + cw + tol and cy - tol <= point.y <= cy + ch + tol:
            return _word_around(text, cand)
    return ""


def _session() -> Optional[_UiaSession]:
    """返回当前线程的 UIA 会话（首次调用时创建；失败返回 None）。"""
    if getattr(_THREAD_LOCAL, "failed", False):
        return None
    session = getattr(_THREAD_LOCAL, "session", None)
    if session is None:
        try:
            session = _UiaSession()
        except Exception:  # noqa: BLE001 - 初始化失败后不再重试
            _THREAD_LOCAL.failed = True
            return None
        _THREAD_LOCAL.session = session
    return session


def reset() -> None:
    """清空当前线程缓存的 UIA 会话（测试用）。"""
    _THREAD_LOCAL.session = None
    _THREAD_LOCAL.failed = False


def word_at_point(x: int, y: int) -> str:
    """获取屏幕坐标 ``(x, y)`` 处的单词（UI Automation TextPattern）。

    Args:
        x: 屏幕 X 坐标（像素）。
        y: 屏幕 Y 坐标（像素）。

    Returns:
        取到的单词；目标控件不支持 TextPattern 或取不到时返回空串。
    """
    session = _session()
    if session is not None:
        try:
            word = session.word_at(x, y)
            if word:
                return word
        except Exception:  # noqa: BLE001 - 取词失败不能影响鼠标监听
            pass
    try:
        return _edit_word_at(x, y)
    except Exception:  # noqa: BLE001 - 回退失败同样安静跳过
        return ""


if __name__ == "__main__":  # pragma: no cover - 手工自测入口
    import win_input

    cx, cy = win_input.get_cursor_pos()
    print("cursor:", cx, cy, "word:", repr(word_at_point(cx, cy)))
