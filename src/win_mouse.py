"""全局鼠标监听（即时翻译用）：悬停取词 + 划选松手触发。

采用轮询实现（``GetCursorPos`` + ``GetAsyncKeyState``），不使用 ``WH_MOUSE_LL``
低级钩子：轮询不会阻塞系统输入、不会被系统超时强制摘钩，也不会影响其他程序的
鼠标操作，实现简单且易于在测试中替换时钟与取词函数。

回调都在监听线程中执行，调用方需自行转到界面线程（例如通过 Qt 信号）：

- ``on_hover(word, x, y)``：鼠标在同一个位置停留超过 ``hover_ms`` 且下方有单词；
- ``on_select(x, y)``：按住左键拖动后松开（划选文字）。

纯 Python 实现（ctypes），不依赖 Qt。
"""

from __future__ import annotations

import ctypes
import os
import threading
import time
from ctypes import wintypes
from typing import Callable, Optional, Tuple

import win_input

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

VK_LBUTTON = 0x01
#: 鼠标移动超过该像素距离视为「位置改变」，重新开始悬停计时
MOVE_TOLERANCE = 3
#: 按下左键后移动超过该像素距离视为「划选」而不是单击
DRAG_THRESHOLD = 6
#: 单击 / 划选后暂停悬停取词的秒数（避免松手瞬间又弹出悬停弹窗）
SUPPRESS_AFTER_CLICK = 0.45
#: 鼠标离开触发点超过该像素距离视为「移开」，通知隐藏弹窗
LEAVE_DISTANCE = 80

_user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
_user32.GetAsyncKeyState.restype = ctypes.c_short
_user32.WindowFromPoint.argtypes = [wintypes.POINT]
_user32.WindowFromPoint.restype = wintypes.HWND
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_kernel32.GetCurrentProcessId.argtypes = []
_kernel32.GetCurrentProcessId.restype = wintypes.DWORD

HoverCallback = Callable[[str, int, int], None]
SelectCallback = Callable[[int, int], None]
ClickCallback = Callable[[int, int], None]
LeaveCallback = Callable[[int, int], None]
WordProvider = Callable[[int, int], str]


def is_left_button_down() -> bool:
    """左键当前是否按下。"""
    return bool(_user32.GetAsyncKeyState(VK_LBUTTON) & 0x8000)


def window_pid_at(x: int, y: int) -> int:
    """返回屏幕坐标 ``(x, y)`` 处窗口所属进程 ID（取不到返回 0）。"""
    try:
        hwnd = _user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
        if not hwnd:
            return 0
        pid = wintypes.DWORD(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:  # noqa: BLE001 - 查询失败按未知处理
        return 0


def is_own_window_at(x: int, y: int) -> bool:
    """屏幕坐标处是否是本程序自己的窗口（浮窗 / 弹窗 / 提示条）。"""
    return window_pid_at(x, y) == int(_kernel32.GetCurrentProcessId())


class MouseWatcher(threading.Thread):
    """后台鼠标监听线程：检测悬停取词与划选松手。

    Args:
        on_hover: 悬停取词回调 ``(word, x, y)``。
        on_select: 划选松手回调 ``(x, y)``。
        on_click: 在其它程序窗口内单击（未拖动）回调 ``(x, y)``，用于关闭弹窗。
        on_leave: 鼠标离开触发点超过 ``LEAVE_DISTANCE`` 回调 ``(x, y)``。
        hover_ms: 悬停触发延迟（毫秒）。
        poll_ms: 轮询间隔（毫秒）。
        word_provider: 取词函数，默认 :func:`win_uia.word_at_point`（测试可注入）。
        cursor_provider: 光标位置函数，默认 :func:`win_input.get_cursor_pos`。
        button_provider: 左键状态函数，默认 :func:`is_left_button_down`。
    """

    def __init__(
        self,
        on_hover: Optional[HoverCallback] = None,
        on_select: Optional[SelectCallback] = None,
        hover_ms: int = 450,
        poll_ms: int = 40,
        word_provider: Optional[WordProvider] = None,
        cursor_provider: Optional[Callable[[], Tuple[int, int]]] = None,
        button_provider: Optional[Callable[[], bool]] = None,
        own_window_provider: Optional[Callable[[int, int], bool]] = None,
        on_click: Optional[ClickCallback] = None,
        on_leave: Optional[LeaveCallback] = None,
    ) -> None:
        super().__init__(name="MouseWatcher", daemon=True)
        self._on_hover = on_hover
        self._on_select = on_select
        self._on_click = on_click
        self._on_leave = on_leave
        self._hover_seconds = max(0.05, float(hover_ms) / 1000.0)
        self._poll_seconds = max(0.01, float(poll_ms) / 1000.0)
        if word_provider is None:
            import win_uia  # noqa: PLC0415 - 延迟导入，便于测试替换

            word_provider = win_uia.word_at_point
        self._word_provider = word_provider
        self._cursor_provider = cursor_provider or win_input.get_cursor_pos
        self._button_provider = button_provider or is_left_button_down
        self._own_window_provider = own_window_provider or is_own_window_at
        self._stop_event = threading.Event()
        self._paused = threading.Event()

    # -- 生命周期 ---------------------------------------------------------
    def stop(self) -> None:
        """请求线程退出。"""
        self._stop_event.set()

    def pause(self, paused: bool = True) -> None:
        """暂停 / 恢复监听（例如弹窗显示期间暂停悬停取词）。"""
        if paused:
            self._paused.set()
        else:
            self._paused.clear()

    # -- 线程主体 ---------------------------------------------------------
    def run(self) -> None:
        """轮询鼠标位置与左键状态，按状态机触发回调。"""
        try:
            last_x, last_y = self._cursor_provider()
        except Exception:  # noqa: BLE001 - 启动时取不到坐标按 (0, 0) 处理
            last_x, last_y = 0, 0
        anchor_x, anchor_y = last_x, last_y
        hover_since = time.monotonic()
        hover_checked = False
        was_down = False
        press_x, press_y = last_x, last_y
        dragging = False
        suppress_until = 0.0
        #: 弹窗触发点（悬停取词 / 划选松手的位置），鼠标远离后通知关闭弹窗
        leave_anchor: Optional[Tuple[int, int]] = None

        while not self._stop_event.wait(
            self._poll_seconds if not self._paused.is_set() else max(self._poll_seconds, 0.15)
        ):
            now = time.monotonic()
            try:
                x, y = self._cursor_provider()
                down = bool(self._button_provider())
            except Exception:  # noqa: BLE001 - 单次查询失败跳过本轮
                continue

            # ---- 左键状态机：划选松手 / 单击抑制 ----
            if down and not was_down:
                press_x, press_y = x, y
                dragging = False
            elif down and was_down:
                if abs(x - press_x) + abs(y - press_y) > DRAG_THRESHOLD:
                    dragging = True
            elif was_down and not down:
                if dragging:
                    leave_anchor = (x, y)
                    if self._on_select is not None:
                        self._safe_call(self._on_select, x, y)
                else:
                    # 在其它程序窗口内单击（未拖动）：通知关闭未固定的弹窗
                    if self._on_click is not None and not self._is_own_window(x, y):
                        self._safe_call(self._on_click, x, y)
                    leave_anchor = None
                dragging = False
                suppress_until = now + SUPPRESS_AFTER_CLICK
            was_down = down

            # ---- 悬停取词 ----
            if abs(x - anchor_x) > MOVE_TOLERANCE or abs(y - anchor_y) > MOVE_TOLERANCE:
                anchor_x, anchor_y = x, y
                hover_since = now
                hover_checked = False
            if (
                not down
                and not self._paused.is_set()
                and not hover_checked
                and now >= suppress_until
                and now - hover_since >= self._hover_seconds
            ):
                hover_checked = True
                if self._on_hover is not None and not self._is_own_window(x, y):
                    word = self._safe_word(x, y)
                    if word:
                        leave_anchor = (x, y)
                        self._safe_call(self._on_hover, word, x, y)

            # ---- 鼠标远离触发点：通知关闭弹窗（鼠标在本程序弹窗内时不触发） ----
            if leave_anchor is not None and not self._paused.is_set():
                ax, ay = leave_anchor
                if abs(x - ax) > LEAVE_DISTANCE or abs(y - ay) > LEAVE_DISTANCE:
                    if not self._is_own_window(x, y):
                        leave_anchor = None
                        if self._on_leave is not None:
                            self._safe_call(self._on_leave, x, y)

            last_x, last_y = x, y

    # -- 内部工具 ---------------------------------------------------------
    def _is_own_window(self, x: int, y: int) -> bool:
        try:
            return bool(self._own_window_provider(x, y))
        except Exception:  # noqa: BLE001
            return False

    def _safe_word(self, x: int, y: int) -> str:
        try:
            return str(self._word_provider(x, y) or "").strip()
        except Exception:  # noqa: BLE001 - 取词异常按无单词处理
            return ""

    @staticmethod
    def _safe_call(callback: Callable, *args) -> None:
        try:
            callback(*args)
        except Exception:  # noqa: BLE001 - 回调异常不能让监听线程退出
            pass


if __name__ == "__main__":  # pragma: no cover - 手工自测入口
    print("pid:", os.getpid(), "cursor:", win_input.get_cursor_pos(), "down:", is_left_button_down())
