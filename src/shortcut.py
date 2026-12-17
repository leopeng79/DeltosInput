"""桌面快捷方式工具（纯 Python，不依赖 Qt；绿色软件：只写 .lnk 文件，不写注册表）。

被两处复用：
- ``main.py`` 菜单「创建桌面快捷方式」：按当前运行形态（绿色版 exe / 源码 pythonw）建快捷方式，
  名称与图标可在 ``config.json`` 的 ``shortcut`` 段自定义（默认 ``CC输入法`` + 程序自带图标）；
- ``create_shortcut.py`` 命令行：默认创建「当前这个快捷方式」（桌面 ``CC输入法.lnk`` →
  绿色版 ``dist/CC输入法/CC输入法.exe``），可用参数自定义名称 / 目标 / 图标 / 位置。
"""

from __future__ import annotations

import ctypes
import os
import sys
from typing import Any, Dict, Optional

import i18n

#: 默认快捷方式名（不含 .lnk）
DEFAULT_NAME = "CC输入法"
#: 默认快捷方式描述
DEFAULT_DESC = "CC 输入法 - 边写边译 / 划词翻译"

#: CSIDL_DESKTOPDIRECTORY：当前用户桌面目录
_CSIDL_DESKTOPDIRECTORY = 0x10

#: Windows 文件名里不允许出现的字符
_INVALID_NAME_CHARS = '<>:"/\\|?*'


def desktop_dir() -> str:
    """返回当前用户桌面目录。

    Returns:
        桌面目录绝对路径（SHGetFolderPathW 失败时回退 ``~/Desktop``）。
    """
    buffer = ctypes.create_unicode_buffer(260)
    try:
        if (
            ctypes.windll.shell32.SHGetFolderPathW(
                None, _CSIDL_DESKTOPDIRECTORY, None, 0, buffer
            )
            == 0
            and buffer.value
        ):
            return buffer.value
    except Exception:  # noqa: BLE001 - 拿不到就退回约定路径
        pass
    return os.path.join(os.path.expanduser("~"), "Desktop")


def sanitize_name(name: Optional[str]) -> str:
    """规范化快捷方式名（不含 .lnk）：去非法字符、去首尾空白与点；为空时回退默认名。

    Args:
        name: 用户输入的名称，可带或不带 ``.lnk`` 后缀。

    Returns:
        可安全用作文件名的快捷方式名（不含扩展名）。
    """
    text = str(name or "").strip()
    if text.lower().endswith(".lnk"):
        text = text[:-4]
    cleaned = "".join(
        ch for ch in text if ch not in _INVALID_NAME_CHARS and ord(ch) >= 32
    ).strip(" .")
    return cleaned or DEFAULT_NAME


def create_lnk(
    lnk_path: str,
    target: str,
    arguments: str = "",
    work_dir: str = "",
    icon_file: str = "",
    description: str = "",
) -> bool:
    """用 pylnk3 生成带 LinkTargetIDList 的标准 .lnk 文件（重复运行覆盖同名文件）。

    Args:
        lnk_path: 快捷方式完整路径（``...\\xxx.lnk``）。
        target: 目标程序（exe 绝对路径）。
        arguments: 命令行参数。
        work_dir: 工作目录。
        icon_file: 图标文件（.ico / .exe）；为空则用目标程序自带图标。
        description: 快捷方式描述（空则用当前界面语言的默认描述）。

    Returns:
        生成成功返回 True；缺少 pylnk3 或写文件失败返回 False。
    """
    if not description:
        description = i18n.t("shortcut.desc")
    try:
        import pylnk3
    except ImportError:  # pragma: no cover - 环境缺依赖时按失败处理
        return False
    try:
        os.makedirs(os.path.dirname(os.path.abspath(lnk_path)), exist_ok=True)
        kwargs: Dict[str, Any] = {
            "lnk_name": lnk_path,
            "arguments": arguments,
            "description": description,
            "work_dir": work_dir,
            "window_mode": pylnk3.WINDOW_NORMAL,
        }
        if icon_file and os.path.isfile(icon_file):
            kwargs["icon_file"] = icon_file
            kwargs["icon_index"] = 0
        pylnk3.for_file(target, **kwargs)
    except Exception:  # noqa: BLE001 - 任何失败都按「创建失败」处理
        return False
    return os.path.isfile(lnk_path)


def app_shortcut_spec() -> Dict[str, str]:
    """返回「当前正在运行的这个程序」对应的快捷方式参数。

    - 绿色版（frozen）：目标 = exe 自身，无参数，工作目录 = exe 所在目录，图标 = 内置 cc.ico（找不到则用 exe 自带）；
    - 源码运行：目标 = ``pythonw.exe``，参数 = ``"main.py"``，工作目录 = 代码目录，图标 = ``assets/cc.ico``。

    Returns:
        ``{"target", "arguments", "work_dir", "icon_file"}``。
    """
    if getattr(sys, "frozen", False):
        exe = os.path.abspath(sys.executable)
        exe_dir = os.path.dirname(exe)
        icon = ""
        for candidate in (
            os.path.join(exe_dir, "_internal", "assets", "cc.ico"),
            os.path.join(exe_dir, "assets", "cc.ico"),
        ):
            if os.path.isfile(candidate):
                icon = candidate
                break
        return {
            "target": exe,
            "arguments": "",
            "work_dir": exe_dir,
            "icon_file": icon,
        }

    code_dir = os.path.dirname(os.path.abspath(__file__))
    python = sys.executable or "python.exe"
    pythonw = os.path.join(os.path.dirname(python), "pythonw.exe")
    launcher = pythonw if os.path.isfile(pythonw) else python
    icon = os.path.join(code_dir, "assets", "cc.ico")
    return {
        "target": launcher,
        "arguments": '"%s"' % os.path.join(code_dir, "main.py"),
        "work_dir": code_dir,
        "icon_file": icon if os.path.isfile(icon) else "",
    }


def create_desktop_lnk(
    name: str = DEFAULT_NAME,
    target: str = "",
    arguments: str = "",
    work_dir: str = "",
    icon_file: str = "",
    directory: str = "",
    description: str = "",
) -> str:
    """在桌面（或指定目录）创建快捷方式。

    Args:
        name: 快捷方式名（不含 .lnk，自动规范化）。
        target: 目标程序绝对路径。
        arguments: 命令行参数。
        work_dir: 工作目录。
        icon_file: 图标文件，空则用目标程序自带图标。
        directory: 输出目录，空则当前用户桌面。
        description: 快捷方式描述（空则用当前界面语言的默认描述）。

    Returns:
        生成的 .lnk 绝对路径。

    Raises:
        OSError: 生成失败（缺 pylnk3、目录不可写、目标为空等）。
    """
    if not target:
        raise OSError(i18n.t("shortcut.err_no_target"))
    folder = directory or desktop_dir()
    lnk = os.path.join(folder, sanitize_name(name) + ".lnk")
    if not create_lnk(
        lnk,
        target,
        arguments=arguments,
        work_dir=work_dir,
        icon_file=icon_file,
        description=description,
    ):
        raise OSError(i18n.t("shortcut.err_write", lnk=lnk))
    return lnk
