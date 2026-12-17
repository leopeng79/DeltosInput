"""全局热键模块（ctypes 实现）。

在独立线程中调用 RegisterHotKey 注册全局热键，并运行 Win32 消息循环；
收到 WM_HOTKEY 后调用对应回调（回调在热键线程中执行，调用方需自行
把事件转到目标线程，例如通过 Qt 信号）。

本模块为纯 Python 实现，不依赖任何 Qt 组件。
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable, Dict, List, Optional, Sequence, Tuple, Union

# ---------------------------------------------------------------------------
# Win32 常量
# ---------------------------------------------------------------------------
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

_MOD_ALIASES: Dict[str, int] = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
    "meta": MOD_WIN,
    "super": MOD_WIN,
    "cmd": MOD_WIN,
}

_NAMED_VK: Dict[str, int] = {
    "enter": 0x0D,
    "return": 0x0D,
    "space": 0x20,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "insert": 0x2D,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
}

# ---------------------------------------------------------------------------
# Win32 API 绑定
# ---------------------------------------------------------------------------
_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_user32.RegisterHotKey.argtypes = [
    wintypes.HWND,
    ctypes.c_int,
    wintypes.UINT,
    wintypes.UINT,
]
_user32.RegisterHotKey.restype = wintypes.BOOL

_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL

_user32.GetMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
]
_user32.GetMessageW.restype = ctypes.c_int

_user32.PostThreadMessageW.argtypes = [
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
_user32.PostThreadMessageW.restype = wintypes.BOOL

_kernel32.GetCurrentThreadId.argtypes = []
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD


# ---------------------------------------------------------------------------
# 热键字符串解析
# ---------------------------------------------------------------------------
def _parse_key_token(token: str, origin: str) -> int:
    """把按键名转换为虚拟键码。

    Args:
        token: 按键名，例如 ``F3`` / ``T`` / ``Space``。
        origin: 原始热键字符串，仅用于错误提示。

    Returns:
        虚拟键码。

    Raises:
        ValueError: 无法识别的按键名。
    """
    upper = token.upper()
    if len(upper) == 1 and ("A" <= upper <= "Z" or "0" <= upper <= "9"):
        return ord(upper)
    if upper.startswith("F") and upper[1:].isdigit():
        number = int(upper[1:])
        if 1 <= number <= 24:
            # F1 = 0x70 ... F12 = 0x7B
            return 0x70 + number - 1
    vk = _NAMED_VK.get(token.lower())
    if vk is not None:
        return vk
    raise ValueError("无法识别的按键 %r（来自 %r）" % (token, origin))


def parse_hotkey(spec: str) -> Tuple[int, int]:
    """把热键描述解析为 ``(modifiers, vk)``。

    支持 ``F3``、``Ctrl+Alt+T``、``Win+Shift+S`` 这类写法，修饰键顺序无关。

    Args:
        spec: 热键描述字符串。

    Returns:
        ``(modifiers, vk)`` 二元组，modifiers 可直接与 MOD_NOREPEAT 按位或。

    Raises:
        ValueError: 描述为空、格式非法或含未知修饰键/按键。
    """
    if not isinstance(spec, str):
        raise ValueError("热键描述必须是字符串: %r" % (spec,))
    raw = spec.strip()
    if not raw:
        raise ValueError("热键描述不能为空")
    parts = [part.strip() for part in raw.split("+")]
    if any(not part for part in parts):
        raise ValueError("热键描述格式错误: %r" % (spec,))

    modifiers = 0
    for part in parts[:-1]:
        modifier = _MOD_ALIASES.get(part.lower())
        if modifier is None:
            raise ValueError("未知的修饰键 %r（来自 %r）" % (part, spec))
        modifiers |= modifier

    vk = _parse_key_token(parts[-1], spec)
    return modifiers, vk


# ---------------------------------------------------------------------------
# 热键线程
# ---------------------------------------------------------------------------
HotkeyCallback = Callable[[], None]
#: (候选热键列表, 回调)；候选按顺序尝试，第一个注册成功的生效。
HotkeyBinding = Tuple[Union[str, Sequence[str]], HotkeyCallback]


class HotkeyThread(threading.Thread):
    """在独立线程中注册全局热键并运行消息循环。

    支持「候选链」：同一个功能可给出多个候选热键（例如 ``["F9", "F10", "Ctrl+Alt+F9"]``），
    依次尝试注册，第一个成功的生效。这样在主热键被占用时可以自动回退。
    """

    def __init__(
        self,
        bindings: Sequence[HotkeyBinding],
        on_bound: Optional[Callable[[str, str], None]] = None,
        on_error: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        """初始化热键线程。

        Args:
            bindings: 绑定列表，每项为 ``(候选热键或候选列表, 回调)``。
            on_bound: 注册成功回调 ``on_bound(主热键, 实际生效热键)``。
            on_error: 全部候选都失败时回调 ``on_error(主热键, 错误描述)``。
        """
        super().__init__(name="HotkeyThread", daemon=True)
        self._bindings: List[HotkeyBinding] = list(bindings)
        self._on_bound = on_bound
        self._on_error = on_error
        self._id_to_callback: Dict[int, HotkeyCallback] = {}
        self._thread_id: int = 0
        self._stop_requested: bool = False

        #: 主热键 -> 实际生效热键
        self.bound: Dict[str, str] = {}
        #: 主热键 -> 失败原因
        self.failed: Dict[str, str] = {}
        #: 注册流程结束（线程可以开始接收消息）后置位
        self.ready = threading.Event()

    # -- 生命周期 ---------------------------------------------------------
    def run(self) -> None:
        """线程主体：注册热键 -> 消息循环 -> 注销热键。"""
        self._thread_id = int(_kernel32.GetCurrentThreadId())

        for index, (candidates, callback) in enumerate(self._bindings, start=1):
            if isinstance(candidates, str):
                candidate_list = [candidates]
            else:
                candidate_list = list(candidates)
            if not candidate_list:
                continue
            primary = candidate_list[0]
            last_error = ""
            for candidate in candidate_list:
                try:
                    modifiers, vk = parse_hotkey(candidate)
                except ValueError as exc:
                    last_error = str(exc)
                    continue
                ctypes.set_last_error(0)
                if _user32.RegisterHotKey(
                    None, index, modifiers | MOD_NOREPEAT, vk
                ):
                    self._id_to_callback[index] = callback
                    self.bound[primary] = candidate
                    if self._on_bound is not None:
                        self._on_bound(primary, candidate)
                    break
                last_error = "RegisterHotKey 失败，WinError=%d" % ctypes.get_last_error()
            else:
                self.failed[primary] = last_error or "注册失败"
                if self._on_error is not None:
                    self._on_error(primary, self.failed[primary])

        self.ready.set()

        # stop() 可能在注册阶段就被调用，此时消息循环还没开始，需要补发退出消息
        if self._stop_requested and self._thread_id:
            _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)

        msg = wintypes.MSG()
        while True:
            result = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result <= 0:
                break
            if msg.message == WM_HOTKEY:
                callback = self._id_to_callback.get(int(msg.wParam))
                if callback is not None:
                    try:
                        callback()
                    except Exception:  # noqa: BLE001 - 热键线程不能因回调异常退出
                        pass

        for hotkey_id in list(self._id_to_callback.keys()):
            try:
                _user32.UnregisterHotKey(None, hotkey_id)
            except Exception:  # noqa: BLE001 - 注销失败无需中断退出流程
                pass
        self._id_to_callback.clear()

    def stop(self) -> None:
        """请求线程退出（向热键线程投递 WM_QUIT）。"""
        self._stop_requested = True
        if self._thread_id:
            _user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)


if __name__ == "__main__":  # pragma: no cover - 手工自测入口
    print("F3        ->", parse_hotkey("F3"))
    print("Ctrl+Alt+T->", parse_hotkey("Ctrl+Alt+T"))
    print("Ctrl+Alt+F3 ->", parse_hotkey("Ctrl+Alt+F3"))
