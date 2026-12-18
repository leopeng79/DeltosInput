"""开机自启动开关（启动文件夹快捷方式，**不写注册表**）。

纯 Python 实现（用 pylnk3 生成 .lnk），不依赖任何 Qt 组件，可在无头环境中单测。

做法：在当前用户的「启动」文件夹创建 / 删除一个快捷方式::

    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\DeltosInput.lnk

- **源码运行**：目标 ``pythonw.exe "main.py"``，工作目录 = 代码目录；
- **绿色版（PyInstaller frozen）**：目标 = 绿色版 exe 自身（无参数），工作目录 = exe 所在目录。

``is_enabled()`` 就是「该 .lnk 是否存在」；删除这个 .lnk 即关闭自启动。
全程不触碰注册表，程序拷走或删除都不会留下痕迹。
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Optional

import i18n

#: 快捷方式文件名（不含扩展名），同时也是快捷方式显示名
VALUE_NAME = "DeltosInput"
#: CSIDL_STARTUP：当前用户的「启动」文件夹
_CSIDL_STARTUP = 0x7


def _is_frozen() -> bool:
    """当前是否运行在 PyInstaller 打包出的可执行文件里。

    Returns:
        frozen（绿色版 exe）返回 True，源码运行返回 False。
    """
    return bool(getattr(sys, "frozen", False))


def main_script_path() -> str:
    """返回 main.py 的绝对路径（源码运行时的自启动目标脚本）。

    Returns:
        ``main.py`` 的绝对路径。
    """
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")


def python_executable() -> str:
    """返回用于自启动的解释器路径（源码运行）。

    优先使用与当前解释器同目录的 ``pythonw.exe``（启动时无控制台窗口），
    不存在时退回当前解释器。

    Returns:
        解释器绝对路径。
    """
    executable = sys.executable or "python.exe"
    candidate = os.path.join(os.path.dirname(executable), "pythonw.exe")
    if candidate and os.path.exists(candidate):
        return candidate
    return executable


def build_command() -> str:
    """拼装自启动命令字符串（用于展示 / 排查）。

    Returns:
        源码运行时形如 ``"<pythonw.exe>" "<main.py>"``；
        绿色版（frozen）时形如 ``"<DeltosInput.exe>"``。
    """
    if _is_frozen():
        return '"%s"' % sys.executable
    return '"%s" "%s"' % (python_executable(), main_script_path())


def startup_dir() -> str:
    """返回当前用户的「启动」文件夹路径。

    优先取 ``%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup``，
    环境变量缺失时退回 ``SHGetFolderPathW(CSIDL_STARTUP)``。

    Returns:
        启动文件夹绝对路径（不保证目录已存在）。
    """
    appdata = os.environ.get("APPDATA")
    if appdata:
        return os.path.join(
            appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup"
        )
    try:
        buffer = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, _CSIDL_STARTUP, None, 0, buffer) == 0:
            if buffer.value:
                return buffer.value
    except Exception:  # noqa: BLE001 - 拿不到就退回 ~/AppData 约定路径
        pass
    return os.path.join(
        os.path.expanduser("~"),
        "AppData",
        "Roaming",
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
        "Startup",
    )


def shortcut_path() -> str:
    """返回自启动快捷方式的完整路径。

    Returns:
        ``<启动文件夹>\\DeltosInput.lnk``。
    """
    return os.path.join(startup_dir(), VALUE_NAME + ".lnk")


def _target() -> str:
    """快捷方式的目标程序。

    Returns:
        绿色版为 exe 自身，源码运行为 ``pythonw.exe``。
    """
    return sys.executable if _is_frozen() else python_executable()


def _arguments() -> str:
    """快捷方式的命令行参数。

    Returns:
        绿色版为空串；源码运行为带引号的 ``main.py`` 路径。
    """
    return "" if _is_frozen() else '"%s"' % main_script_path()


def _work_dir() -> str:
    """快捷方式的工作目录。

    Returns:
        绿色版为 exe 所在目录；源码运行为代码目录。
    """
    if _is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _icon_file() -> str:
    """快捷方式图标文件（找不到时返回空串，由 pylnk3 使用目标程序图标）。

    Returns:
        图标绝对路径或空串。
    """
    candidates = []
    if _is_frozen():
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.append(os.path.join(meipass, "assets", "deltos.ico"))
        candidates.append(os.path.join(exe_dir, "assets", "deltos.ico"))
        candidates.append(os.path.join(exe_dir, "_internal", "assets", "deltos.ico"))
    else:
        candidates.append(
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "deltos.ico")
        )
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def is_enabled() -> bool:
    """查询当前是否已开启开机自启动。

    Returns:
        启动文件夹里存在 ``DeltosInput.lnk`` 时返回 True。
    """
    return os.path.isfile(shortcut_path())


def enable() -> bool:
    """开启开机自启动：在启动文件夹创建快捷方式（已存在则覆盖）。

    Returns:
        成功返回 True；缺少 pylnk3 或写文件失败返回 False。
    """
    try:
        import pylnk3
    except ImportError:  # pragma: no cover - 环境缺依赖时按失败处理
        return False

    path = shortcut_path()
    icon = _icon_file()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        kwargs = {
            "lnk_name": path,
            "arguments": _arguments(),
            "description": i18n.t("autostart.desc"),
            "work_dir": _work_dir(),
            "window_mode": pylnk3.WINDOW_NORMAL,
        }
        if icon:
            kwargs["icon_file"] = icon
            kwargs["icon_index"] = 0
        pylnk3.for_file(_target(), **kwargs)
    except Exception:  # noqa: BLE001 - 任何失败都按「开启失败」处理
        return False
    return os.path.isfile(path)


def disable() -> bool:
    """关闭开机自启动：删除启动文件夹里的快捷方式。

    Returns:
        删除成功或本来就不存在时返回 True；删除失败返回 False。
    """
    path = shortcut_path()
    try:
        os.remove(path)
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return True


def set_enabled(flag: bool) -> bool:
    """开启或关闭开机自启动。

    Args:
        flag: True 开启，False 关闭。

    Returns:
        操作成功返回 True。
    """
    return enable() if flag else disable()


def current_value() -> Optional[str]:
    """返回当前生效的自启动命令字符串（调试 / 排查用）。

    Returns:
        已开启时返回 :func:`build_command` 的命令字符串；未开启时返回 None。
    """
    if not is_enabled():
        return None
    return build_command()


if __name__ == "__main__":  # pragma: no cover - 手工自测入口
    i18n.ensure_utf8_streams()
    print("shortcut     :", shortcut_path())
    print("command      :", build_command())
    print("is_enabled   :", is_enabled())
    print("current_value:", current_value())
