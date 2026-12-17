"""Windows 输入层封装：剪贴板、按键模拟、前台窗口与光标位置。

本模块为纯 Python 实现（pywin32 + ctypes），不依赖任何 Qt 组件。

主要能力：
- :func:`get_clipboard_text` / :func:`set_clipboard_text` / :func:`clear_clipboard`
- :func:`send_ctrl_c` / :func:`send_ctrl_v` / :func:`send_enter`（SendInput 模拟）
- :func:`get_foreground_window` / :func:`restore_foreground` / :func:`get_cursor_pos`
- :func:`paste_to_window`：把译文粘贴到目标窗口（可选自动回车）
- :func:`copy_selection_text`：模拟 Ctrl+C 取走当前选中的文本
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes
from typing import List, Tuple

import win32clipboard
import win32con

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t

# ---------------------------------------------------------------------------
# SendInput 相关结构体
# ---------------------------------------------------------------------------
INPUT_KEYBOARD = 1

KEYEVENTF_KEYUP = 0x0002

VK_CONTROL = 0x11
VK_RETURN = 0x0D
VK_C = 0x43
VK_V = 0x56

SW_RESTORE = 9


class KEYBDINPUT(ctypes.Structure):
    """SendInput 键盘事件结构。"""

    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    """SendInput 鼠标事件结构（仅用于占位，保证 INPUT 联合体大小正确）。"""

    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    """SendInput 硬件事件结构（仅用于占位）。"""

    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    """SendInput 通用事件结构。"""

    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT

_user32.GetForegroundWindow.argtypes = []
_user32.GetForegroundWindow.restype = wintypes.HWND

_user32.SetForegroundWindow.argtypes = [wintypes.HWND]
_user32.SetForegroundWindow.restype = wintypes.BOOL

_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL

_user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.ShowWindow.restype = wintypes.BOOL

_user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_user32.AttachThreadInput.restype = wintypes.BOOL

_user32.BringWindowToTop.argtypes = [wintypes.HWND]
_user32.BringWindowToTop.restype = wintypes.BOOL

_user32.SwitchToThisWindow.argtypes = [wintypes.HWND, wintypes.BOOL]
_user32.SwitchToThisWindow.restype = None

_user32.GetWindowThreadProcessId.argtypes = [
    wintypes.HWND,
    ctypes.POINTER(wintypes.DWORD),
]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD

_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.GetCursorPos.restype = wintypes.BOOL

_kernel32.GetCurrentThreadId.argtypes = []
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD


# ---------------------------------------------------------------------------
# 剪贴板
# ---------------------------------------------------------------------------
#: 打开剪贴板的重试次数与重试间隔（秒），剪贴板常被其他进程短暂占用
_CLIPBOARD_RETRIES = 12
_CLIPBOARD_RETRY_DELAY = 0.03


def _open_clipboard(
    retries: int = _CLIPBOARD_RETRIES, delay: float = _CLIPBOARD_RETRY_DELAY
) -> bool:
    """带重试地打开剪贴板（剪贴板常被其他进程短暂占用）。

    Args:
        retries: 最多重试次数。
        delay: 每次重试之间的等待秒数。

    Returns:
        成功打开返回 True。
    """
    for _ in range(max(1, retries)):
        try:
            win32clipboard.OpenClipboard()
            return True
        except Exception:  # noqa: BLE001 - 占用时继续重试
            time.sleep(delay)
    return False


def get_clipboard_text(
    retries: int = _CLIPBOARD_RETRIES, delay: float = _CLIPBOARD_RETRY_DELAY
) -> str:
    """读取剪贴板中的文本。

    Args:
        retries: 打开剪贴板的重试次数。
        delay: 重试间隔（秒）。

    Returns:
        剪贴板文本；无文本或读取失败时返回空串。
    """
    if not _open_clipboard(retries, delay):
        return ""
    try:
        try:
            data = win32clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
        except Exception:  # noqa: BLE001 - 剪贴板中没有文本格式
            return ""
        return data or ""
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:  # noqa: BLE001 - 关闭失败不影响结果
            pass


def set_clipboard_text(
    text: str,
    retries: int = _CLIPBOARD_RETRIES,
    delay: float = _CLIPBOARD_RETRY_DELAY,
) -> bool:
    """把文本写入剪贴板（覆盖原内容）。

    Args:
        text: 待写入的文本。
        retries: 打开剪贴板的重试次数。
        delay: 重试间隔（秒）。

    Returns:
        写入成功返回 True。
    """
    if not _open_clipboard(retries, delay):
        return False
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(win32con.CF_UNICODETEXT, text or "")
        return True
    except Exception:  # noqa: BLE001 - 写入失败时返回 False 由调用方降级
        return False
    finally:
        try:
            win32clipboard.CloseClipboard()
        except Exception:  # noqa: BLE001
            pass


def clear_clipboard(
    retries: int = _CLIPBOARD_RETRIES, delay: float = _CLIPBOARD_RETRY_DELAY
) -> bool:
    """清空剪贴板文本。

    Args:
        retries: 打开剪贴板的重试次数。
        delay: 重试间隔（秒）。

    Returns:
        成功返回 True。
    """
    return set_clipboard_text("", retries=retries, delay=delay)


# ---------------------------------------------------------------------------
# 按键模拟
# ---------------------------------------------------------------------------
def _key_input(vk: int, key_up: bool = False) -> INPUT:
    """构造一个键盘 INPUT 事件。

    Args:
        vk: 虚拟键码。
        key_up: True 表示抬起，False 表示按下。

    Returns:
        构造好的 INPUT 结构。
    """
    item = INPUT()
    item.type = INPUT_KEYBOARD
    item.ki.wVk = vk
    item.ki.wScan = 0
    item.ki.dwFlags = KEYEVENTF_KEYUP if key_up else 0
    item.ki.time = 0
    item.ki.dwExtraInfo = 0
    return item


def _send_inputs(events: List[INPUT]) -> int:
    """批量发送 INPUT 事件。

    Args:
        events: 事件列表。

    Returns:
        SendInput 实际注入的事件数量。
    """
    if not events:
        return 0
    array = (INPUT * len(events))(*events)
    return int(_user32.SendInput(len(events), array, ctypes.sizeof(INPUT)))


def _press_combo(vk_list: List[int]) -> None:
    """按顺序按下组合键，再逆序抬起。

    Args:
        vk_list: 虚拟键码列表，修饰键在前、主键在后。
    """
    _send_inputs([_key_input(vk, False) for vk in vk_list])
    time.sleep(0.02)
    _send_inputs([_key_input(vk, True) for vk in reversed(vk_list)])


def send_ctrl_c() -> None:
    """模拟按下 Ctrl+C。"""
    _press_combo([VK_CONTROL, VK_C])


def send_ctrl_v() -> None:
    """模拟按下 Ctrl+V。"""
    _press_combo([VK_CONTROL, VK_V])


def send_enter() -> None:
    """模拟按下回车键。"""
    _press_combo([VK_RETURN])


# ---------------------------------------------------------------------------
# 窗口与光标
# ---------------------------------------------------------------------------
def get_foreground_window() -> int:
    """获取当前前台窗口句柄。

    Returns:
        窗口句柄（HWND 的整数值），失败时返回 0。
    """
    return int(_user32.GetForegroundWindow() or 0)


def get_cursor_pos() -> Tuple[int, int]:
    """获取当前鼠标光标的屏幕坐标。

    Returns:
        ``(x, y)``，获取失败时返回 ``(0, 0)``。
    """
    point = wintypes.POINT()
    if _user32.GetCursorPos(ctypes.byref(point)):
        return int(point.x), int(point.y)
    return 0, 0


def restore_foreground(hwnd: int, wait_ms: int = 120) -> bool:
    """把指定窗口恢复为前台窗口，并等待其获得焦点。

    先尝试直接 SetForegroundWindow；失败时用 AttachThreadInput 与
    BringWindowToTop 兜底，再失败则用 SwitchToThisWindow。

    Args:
        hwnd: 目标窗口句柄。
        wait_ms: 激活后等待的毫秒数，给目标窗口留出焦点切换时间。

    Returns:
        目标窗口已成为前台窗口时返回 True。
    """
    if not hwnd:
        return False
    try:
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, SW_RESTORE)
        _user32.SetForegroundWindow(hwnd)
        time.sleep(0.02)
        if int(_user32.GetForegroundWindow() or 0) != int(hwnd):
            foreground = int(_user32.GetForegroundWindow() or 0)
            foreground_tid = int(_user32.GetWindowThreadProcessId(foreground, None))
            current_tid = int(_kernel32.GetCurrentThreadId())
            attached = False
            if foreground_tid and foreground_tid != current_tid:
                attached = bool(
                    _user32.AttachThreadInput(current_tid, foreground_tid, True)
                )
            try:
                _user32.BringWindowToTop(hwnd)
                _user32.SetForegroundWindow(hwnd)
            finally:
                if attached:
                    _user32.AttachThreadInput(current_tid, foreground_tid, False)
            if int(_user32.GetForegroundWindow() or 0) != int(hwnd):
                _user32.SwitchToThisWindow(hwnd, True)
    except Exception:  # noqa: BLE001 - 激活失败时降级为直接粘贴
        pass
    time.sleep(max(0, wait_ms) / 1000.0)
    return int(_user32.GetForegroundWindow() or 0) == int(hwnd)


# ---------------------------------------------------------------------------
# 业务级封装
# ---------------------------------------------------------------------------
def paste_to_window(hwnd: int, text: str, auto_enter: bool = True) -> bool:
    """把文本粘贴到目标窗口（可选随后发送回车）。

    流程：恢复前台焦点 -> 备份剪贴板 -> 写入译文 -> Ctrl+V -> 可选回车
    -> 若剪贴板仍是我们的译文则恢复原内容。

    该函数包含多处 sleep，必须在后台线程调用，不能阻塞 UI 线程。

    Args:
        hwnd: 目标窗口句柄。
        text: 要粘贴的文本。
        auto_enter: 粘贴后是否发送回车。

    Returns:
        成功完成粘贴流程返回 True。
    """
    if not text:
        return False
    original_clipboard = get_clipboard_text()
    restore_foreground(hwnd, wait_ms=120)
    if not set_clipboard_text(text):
        return False
    time.sleep(0.05)
    send_ctrl_v()
    time.sleep(0.12)
    if auto_enter:
        send_enter()
    time.sleep(0.35)
    # 只有在剪贴板仍是我们写入的译文时才恢复，避免覆盖用户新复制的内容
    if get_clipboard_text() == text:
        if original_clipboard:
            set_clipboard_text(original_clipboard)
        else:
            clear_clipboard()
    return True


def copy_selection_text(timeout_ms: int = 500) -> str:
    """模拟 Ctrl+C 取走当前选中的文本，随后恢复原剪贴板内容。

    Args:
        timeout_ms: 等待剪贴板出现文本的最长时间（毫秒）。

    Returns:
        取到的文本；未取到返回空串。
    """
    original_clipboard = get_clipboard_text()
    clear_clipboard()
    time.sleep(0.05)
    send_ctrl_c()

    deadline = time.time() + max(0, timeout_ms) / 1000.0
    captured = ""
    while time.time() < deadline:
        time.sleep(0.03)
        candidate = get_clipboard_text()
        if candidate and candidate.strip():
            captured = candidate
            break

    # 无论是否取到都要恢复原剪贴板
    if original_clipboard:
        set_clipboard_text(original_clipboard)
    else:
        clear_clipboard()
    return captured


if __name__ == "__main__":  # pragma: no cover - 手工自测入口
    print("foreground hwnd:", get_foreground_window())
    print("cursor pos:", get_cursor_pos())
    print("clipboard length:", len(get_clipboard_text()))
