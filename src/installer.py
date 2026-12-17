# -*- coding: utf-8 -*-
"""CC 输入法 绿色安装器（Tkinter 向导，**不写注册表**）。

它把自己内嵌的「绿色版」文件解压到用户选定目录，然后：
- 在桌面、开始菜单各建一个 ``CC输入法.lnk`` 快捷方式（pylnk3；失败时回退 PowerShell）；
- 在安装目录写一份 ``卸载.bat``（删快捷方式 + 删安装目录）；
- 可选「安装完成后立即启动」。

全过程不写注册表、不装 Python、不装依赖、不请求管理员权限（默认装到
``%LOCALAPPDATA%\\Programs\\CC输入法``，当前用户可写）。

命令行（静默）用法::

    CC输入法-安装版.exe --silent --dir D:\\CC输入法 [--shortcut-name CC翻译] [--no-shortcuts] [--no-launch]
    CC输入法-安装版.exe --silent --uninstall [--dir D:\\CC输入法]

直接双击（不带参数）则打开图形向导。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from typing import Callable, Dict, List, Optional

import i18n

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
APP_NAME = "CC输入法"
APP_EXE = "CC输入法.exe"
INSTALLER_TITLE = "CC 输入法 安装程序"
UNINSTALL_BAT = "卸载.bat"

#: 桌面 / 开始菜单里的默认快捷方式文件名（可用 --shortcut-name 自定义）
LNK_NAME = "CC输入法.lnk"

#: 安装目录里的安装信息文件（记录自定义快捷方式名，卸载时据此查找）
INSTALL_INFO = ".cc_install.json"

#: SHGetFolderPathW 的 CSIDL：桌面目录
_CSIDL_DESKTOPDIRECTORY = 0x10

#: 进度回调：(提示文字, 0.0~1.0 的进度)
ProgressFn = Callable[[str, float], None]

#: 卸载批处理模板（写入安装目录，双击即可卸载）
UNINSTALL_BAT_TEMPLATE = """@echo off
chcp 65001 >nul
setlocal
title CC 输入法 卸载
set "APPDIR=%~dp0"
if "%APPDIR:~-1%"=="\\" set "APPDIR=%APPDIR:~0,-1%"
echo 正在卸载 CC 输入法 ...
rem 1) 结束正在运行的 CC 输入法
taskkill /f /im "CC输入法.exe" >nul 2>nul
rem 2) 只删除「目标指向本安装目录」的快捷方式（桌面 / 开始菜单 / 启动文件夹），不写注册表
powershell -NoProfile -NonInteractive -Command "$ErrorActionPreference='SilentlyContinue'; $ws=New-Object -ComObject WScript.Shell; $prefix='%APPDIR%'.ToLower(); foreach ($p in @('%USERPROFILE%\\Desktop\\__LNK__','%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\__LNK__','%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\__LNK__')) { if (Test-Path -LiteralPath $p) { $t=$ws.CreateShortcut($p).TargetPath; if ($t -and $t.ToLower().StartsWith($prefix)) { Remove-Item -LiteralPath $p -Force } } }"
if errorlevel 1 (
  rem PowerShell 不可用时退回直接删除
  del /f /q "%USERPROFILE%\\Desktop\\__LNK__" >nul 2>nul
  del /f /q "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\__LNK__" >nul 2>nul
  del /f /q "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\__LNK__" >nul 2>nul
)
rem 3) 删除安装目录（用临时批处理延迟执行，避免文件被自身占用）
cd /d "%TEMP%"
set "TMPBAT=%TEMP%\\cc_uninstall_%RANDOM%.bat"
> "%TMPBAT%" echo @echo off
>> "%TMPBAT%" echo ping 127.0.0.1 -n 3 >nul
>> "%TMPBAT%" echo rd /s /q "%APPDIR%"
>> "%TMPBAT%" echo del /f /q "%%~f0"
start "" /b cmd /c "%TMPBAT% >nul 2>nul"
echo 卸载完成，安装目录即将被删除。
exit /b 0
"""


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------
def _shell_folder(csidl: int, fallback: str) -> str:
    """用 SHGetFolderPathW 取系统文件夹，失败时退回 fallback。

    Args:
        csidl: CSIDL 常量。
        fallback: 取不到时的兜底路径。

    Returns:
        文件夹路径。
    """
    try:
        buffer = ctypes.create_unicode_buffer(260)
        result = ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buffer)
        if result == 0 and buffer.value:
            return buffer.value
    except Exception:  # noqa: BLE001 - 取不到就用兜底路径
        pass
    return fallback


def desktop_dir() -> str:
    """返回当前用户桌面目录。

    Returns:
        桌面目录绝对路径。
    """
    return _shell_folder(
        _CSIDL_DESKTOPDIRECTORY, os.path.join(os.path.expanduser("~"), "Desktop")
    )


def start_menu_programs_dir() -> str:
    """返回开始菜单「程序」目录。

    Returns:
        目录绝对路径。
    """
    appdata = os.environ.get("APPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Roaming"
    )
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs")


def startup_dir() -> str:
    """返回当前用户的「启动」文件夹（开机自启动快捷方式所在处）。

    Returns:
        目录绝对路径。
    """
    appdata = os.environ.get("APPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Roaming"
    )
    return os.path.join(
        appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup"
    )


def default_install_dir() -> str:
    """默认安装目录：``%LOCALAPPDATA%\\Programs\\CC输入法``（当前用户可写，无需管理员）。

    Returns:
        目录绝对路径。
    """
    local = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Local"
    )
    return os.path.join(local, "Programs", APP_NAME)


def payload_dir() -> str:
    """返回内嵌绿色版的目录。

    打包成单文件安装器时在 ``sys._MEIPASS/payload``；源码运行时取
    ``<项目>/dist/CC输入法``（方便开发期直接调试安装器）。

    Returns:
        绿色版目录路径。
    """
    meipass = getattr(sys, "_MEIPASS", "")
    if meipass:
        candidate = os.path.join(meipass, "payload")
        if os.path.isdir(candidate):
            return candidate
    project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_dir, "dist", APP_NAME)


def normalize_lnk_name(name: Optional[str]) -> str:
    """把用户输入的快捷方式名规范成文件名（含 ``.lnk``）。

    Args:
        name: 用户输入，可带或不带 ``.lnk``，可含空格 / 中文；非法字符会被去掉。

    Returns:
        安全的快捷方式文件名，例如 ``CC翻译.lnk``；为空时回退 :data:`LNK_NAME`。
    """
    text = str(name or "").strip()
    if text.lower().endswith(".lnk"):
        text = text[:-4]
    cleaned = "".join(
        ch for ch in text if ch not in '<>:"/\\|?*' and ord(ch) >= 32
    ).strip(" .")
    return (cleaned or APP_NAME) + ".lnk"


def _write_install_info(target_dir: str, lnk_name: str) -> None:
    """把安装信息（自定义快捷方式名）写进安装目录，供卸载时定位快捷方式。

    Args:
        target_dir: 安装目录。
        lnk_name: 快捷方式文件名（含 .lnk）。
    """
    try:
        with open(os.path.join(target_dir, INSTALL_INFO), "w", encoding="utf-8") as fp:
            json.dump({"shortcut_name": lnk_name}, fp, ensure_ascii=False)
    except OSError:
        pass


def _read_install_info(target_dir: str) -> Dict[str, str]:
    """读取安装目录里的安装信息（不存在或损坏时返回空字典）。

    Args:
        target_dir: 安装目录。

    Returns:
        安装信息字典。
    """
    try:
        with open(os.path.join(target_dir, INSTALL_INFO), "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _shortcut_targets(target_dir: str, lnk_name: str = LNK_NAME) -> Dict[str, str]:
    """计算三个快捷方式路径（桌面 / 开始菜单 / 启动文件夹）。

    Args:
        target_dir: 安装目录。
        lnk_name: 快捷方式文件名（含 .lnk），默认 :data:`LNK_NAME`。

    Returns:
        ``{"desktop": ..., "startmenu": ..., "startup": ...}``。
    """
    del target_dir
    lnk_name = normalize_lnk_name(lnk_name)
    return {
        "desktop": os.path.join(desktop_dir(), lnk_name),
        "startmenu": os.path.join(start_menu_programs_dir(), lnk_name),
        "startup": os.path.join(startup_dir(), lnk_name),
    }


def icon_path_for(target_dir: str) -> str:
    """返回安装目录里的图标文件路径（找不到返回空串）。

    Args:
        target_dir: 安装目录。

    Returns:
        图标路径或空串。
    """
    candidates = [
        os.path.join(target_dir, "_internal", "assets", "cc.ico"),
        os.path.join(target_dir, "assets", "cc.ico"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return ""


# ---------------------------------------------------------------------------
# 快捷方式
# ---------------------------------------------------------------------------
def _shortcut_via_powershell(
    lnk_path: str,
    target: str,
    arguments: str,
    work_dir: str,
    icon_file: str,
    description: str,
) -> bool:
    """用 PowerShell 的 WScript.Shell 兜底创建快捷方式。

    Args:
        lnk_path: 快捷方式路径。
        target: 目标程序。
        arguments: 参数。
        work_dir: 工作目录。
        icon_file: 图标文件。
        description: 描述。

    Returns:
        成功返回 True。
    """

    def _quote(text: str) -> str:
        return str(text).replace("'", "''")

    icon_location = icon_file if icon_file else target
    script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        "$s = $ws.CreateShortcut('%s'); "
        "$s.TargetPath = '%s'; "
        "$s.Arguments = '%s'; "
        "$s.WorkingDirectory = '%s'; "
        "$s.IconLocation = '%s,0'; "
        "$s.Description = '%s'; "
        "$s.Save()"
        % (
            _quote(lnk_path),
            _quote(target),
            _quote(arguments),
            _quote(work_dir),
            _quote(icon_location),
            _quote(description),
        )
    )
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0 and os.path.isfile(lnk_path)


def create_shortcut(
    lnk_path: str,
    target: str,
    arguments: str = "",
    work_dir: str = "",
    icon_file: str = "",
    description: str = "",
) -> bool:
    """创建一个 .lnk 快捷方式（pylnk3 优先，失败回退 PowerShell）。

    Args:
        lnk_path: 快捷方式路径。
        target: 目标程序（exe 绝对路径）。
        arguments: 命令行参数。
        work_dir: 工作目录。
        icon_file: 图标文件（为空则用目标程序自带图标）。
        description: 快捷方式描述。

    Returns:
        成功返回 True。
    """
    try:
        os.makedirs(os.path.dirname(lnk_path), exist_ok=True)
    except OSError:
        return False

    try:
        import pylnk3
    except ImportError:
        pylnk3 = None  # type: ignore[assignment]

    if pylnk3 is not None:
        try:
            kwargs = {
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
            if os.path.isfile(lnk_path):
                return True
        except Exception:  # noqa: BLE001 - 失败就走 PowerShell 兜底
            pass

    return _shortcut_via_powershell(
        lnk_path, target, arguments, work_dir, icon_file, description
    )


def create_shortcuts(target_dir: str, lnk_name: str = LNK_NAME) -> List[str]:
    """在桌面与开始菜单创建 CC 输入法快捷方式（不建「启动」文件夹的，那是自启动开关）。

    Args:
        target_dir: 安装目录。
        lnk_name: 快捷方式文件名（含 .lnk），默认 :data:`LNK_NAME`。

    Returns:
        实际创建成功的快捷方式路径列表。
    """
    exe = os.path.join(target_dir, APP_EXE)
    icon = icon_path_for(target_dir)
    paths = _shortcut_targets(target_dir, lnk_name)
    created: List[str] = []
    for key in ("desktop", "startmenu"):
        lnk = paths[key]
        ok = create_shortcut(
            lnk,
            exe,
            arguments="",
            work_dir=target_dir,
            icon_file=icon,
            description=i18n.t("shortcut.desc"),
        )
        if ok:
            created.append(lnk)
    return created


def _remove_shortcuts_by_powershell(
    lnk_paths: Dict[str, str], target_dir: str
) -> Optional[List[str]]:
    """只删除「目标指向 target_dir」的快捷方式（PowerShell 检查 TargetPath）。

    避免卸载时误删属于其它安装方式（例如源码运行的 ``pythonw.exe main.py``）的快捷方式。

    Args:
        lnk_paths: ``{"desktop": ..., "startmenu": ..., "startup": ...}``。
        target_dir: 安装目录（快捷方式目标必须位于该目录下才删除）。

    Returns:
        被删除的快捷方式路径列表；PowerShell 不可用或执行失败时返回 None。
    """

    def _quote(text: str) -> str:
        return str(text).replace("'", "''")

    array = ",".join("'%s'" % _quote(p) for p in lnk_paths.values())
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "$ws=New-Object -ComObject WScript.Shell; "
        "$prefix='%s'.ToLower(); "
        "$removed=@(); "
        "foreach ($p in @(%s)) { "
        "if (Test-Path -LiteralPath $p) { "
        "$t=$ws.CreateShortcut($p).TargetPath; "
        "if ($t -and $t.ToLower().StartsWith($prefix)) { "
        "Remove-Item -LiteralPath $p -Force; $removed += $p } } }; "
        "foreach ($r in $removed) { Write-Output $r }"
        % (_quote(target_dir), array)
    )
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                script,
            ],
            capture_output=True,
            text=True,
            timeout=90,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    removed: List[str] = []
    for line in (completed.stdout or "").splitlines():
        text = line.strip()
        if text:
            removed.append(text)
    return removed


def remove_shortcuts(target_dir: str = "", lnk_name: str = LNK_NAME) -> List[str]:
    """删除桌面 / 开始菜单 / 启动文件夹里的 CC 输入法快捷方式。

    Args:
        target_dir: 给出时只删除「目标指向该目录」的快捷方式（推荐，避免误删
            源码运行方式创建的快捷方式）；为空则不做判断，全部删除。
        lnk_name: 快捷方式文件名（含 .lnk），默认 :data:`LNK_NAME`。

    Returns:
        实际删除的快捷方式路径列表。
    """
    paths = _shortcut_targets("", lnk_name)
    if target_dir:
        filtered = _remove_shortcuts_by_powershell(paths, os.path.abspath(target_dir))
        if filtered is not None:
            return filtered
    removed: List[str] = []
    for lnk in paths.values():
        try:
            os.remove(lnk)
            removed.append(lnk)
        except OSError:
            continue
    return removed


# ---------------------------------------------------------------------------
# 安装 / 卸载
# ---------------------------------------------------------------------------
def write_uninstall_bat(target_dir: str, lnk_name: str = LNK_NAME) -> str:
    """在安装目录写出 ``卸载.bat``（其中记录的快捷方式名与安装时一致）。

    Args:
        target_dir: 安装目录。
        lnk_name: 快捷方式文件名（含 .lnk），默认 :data:`LNK_NAME`。

    Returns:
        写出的批处理路径。
    """
    path = os.path.join(target_dir, i18n.t("installer.uninstall_bat"))
    content = UNINSTALL_BAT_TEMPLATE.replace("__LNK__", normalize_lnk_name(lnk_name))
    with open(path, "w", encoding="utf-8", newline="\r\n") as fp:
        fp.write(content)
    return path


def _collect_files(source_dir: str) -> List[str]:
    """列出绿色版目录内全部文件的相对路径。

    Args:
        source_dir: 绿色版目录。

    Returns:
        相对路径列表（已排序）。
    """
    result: List[str] = []
    for root, _dirs, names in os.walk(source_dir):
        for name in names:
            full = os.path.join(root, name)
            result.append(os.path.relpath(full, source_dir))
    result.sort()
    return result


def install(
    source_dir: str,
    target_dir: str,
    shortcuts: bool = True,
    progress: Optional[ProgressFn] = None,
    shortcut_name: str = LNK_NAME,
) -> Dict[str, object]:
    """把绿色版复制到安装目录并完成安装后处理。

    覆盖安装时保留目标目录已有的 ``config.json``（不覆盖用户配置）。

    Args:
        source_dir: 绿色版（payload）目录。
        target_dir: 安装目录。
        shortcuts: 是否创建桌面 / 开始菜单快捷方式。
        progress: 进度回调 ``(提示文字, 进度0~1)``。
        shortcut_name: 快捷方式名称（可自定义，默认 ``CC输入法``；自动规范为 .lnk 文件名）。

    Returns:
        安装结果信息：``target`` / ``files`` / ``bytes`` / ``shortcuts`` / ``uninstall``。

    Raises:
        OSError: 复制文件失败（例如文件被占用、无写权限）。
    """

    def report(text: str, fraction: float) -> None:
        if progress is not None:
            progress(text, max(0.0, min(1.0, fraction)))

    if not os.path.isdir(source_dir):
        raise OSError(i18n.t("installer.err_payload_missing", dir=source_dir))
    target_abs = os.path.abspath(target_dir)
    if os.path.abspath(source_dir) == target_abs:
        raise OSError(i18n.t("installer.err_target_is_source"))

    report(i18n.t("installer.progress_prepare"), 0.02)
    os.makedirs(target_abs, exist_ok=True)

    rel_files = _collect_files(source_dir)
    total = max(1, len(rel_files))
    copied = 0
    total_bytes = 0
    for index, rel in enumerate(rel_files):
        src = os.path.join(source_dir, rel)
        dst = os.path.join(target_abs, rel)
        if rel.replace("\\", "/") == "config.json" and os.path.exists(dst):
            # 覆盖安装：保留用户已有配置
            continue
        parent = os.path.dirname(dst)
        if parent:
            os.makedirs(parent, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
        try:
            total_bytes += os.path.getsize(dst)
        except OSError:
            pass
        if index % 15 == 0 or index == total - 1:
            report(
                i18n.t("installer.progress_copy", done=index + 1, total=total),
                0.05 + 0.80 * index / total,
            )

    lnk_name = normalize_lnk_name(shortcut_name)
    report(i18n.t("installer.progress_bat"), 0.90)
    bat_path = write_uninstall_bat(target_abs, lnk_name)
    _write_install_info(target_abs, lnk_name)

    created: List[str] = []
    if shortcuts:
        report(i18n.t("installer.progress_shortcuts"), 0.95)
        created = create_shortcuts(target_abs, lnk_name)

    report(i18n.t("installer.progress_done"), 1.0)
    return {
        "target": target_abs,
        "files": copied,
        "bytes": total_bytes,
        "shortcuts": created,
        "uninstall": bat_path,
    }


def launch(target_dir: str) -> bool:
    """启动已安装的 CC 输入法。

    Args:
        target_dir: 安装目录。

    Returns:
        成功拉起进程返回 True。
    """
    exe = os.path.join(target_dir, APP_EXE)
    if not os.path.isfile(exe):
        return False
    try:
        subprocess.Popen([exe], cwd=target_dir, close_fds=True)
        return True
    except OSError:
        return False


def _kill_running() -> None:
    """结束正在运行的 CC 输入法进程（卸载前调用）。"""
    try:
        subprocess.run(
            ["taskkill", "/f", "/im", APP_EXE],
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _rmtree_with_retry(path: str, attempts: int = 6) -> bool:
    """带重试地删除目录。

    Args:
        path: 目录路径。
        attempts: 最大尝试次数。

    Returns:
        目录已不存在返回 True。
    """
    for index in range(attempts):
        if not os.path.isdir(path):
            return True
        shutil.rmtree(path, ignore_errors=True)
        if not os.path.isdir(path):
            return True
        time.sleep(0.4 * (index + 1))
    return not os.path.isdir(path)


def _schedule_dir_delete(path: str) -> None:
    """安排一个延迟批处理删除目录（用于文件被占用时兜底）。

    Args:
        path: 待删除目录。
    """

    def _quote(text: str) -> str:
        return str(text).replace("'", "''")

    script = (
        "Start-Sleep -Seconds 2; "
        "Remove-Item -LiteralPath '%s' -Recurse -Force -ErrorAction SilentlyContinue"
        % _quote(path)
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            close_fds=True,
        )
    except OSError:
        pass


def uninstall(
    target_dir: str, shortcuts: bool = True, shortcut_name: Optional[str] = None
) -> bool:
    """卸载：结束进程 → 删快捷方式 → 删安装目录。

    Args:
        target_dir: 安装目录。
        shortcuts: 是否同时删除桌面 / 开始菜单 / 启动文件夹的快捷方式。
        shortcut_name: 安装时自定义的快捷方式名；为空时自动读安装目录里的安装信息
            （``.cc_install.json``），读不到再用默认 ``CC输入法.lnk``。

    Returns:
        安装目录已被删除返回 True。
    """
    target_abs = os.path.abspath(target_dir)
    if shortcut_name:
        lnk_name = normalize_lnk_name(shortcut_name)
    else:
        lnk_name = normalize_lnk_name(
            _read_install_info(target_abs).get("shortcut_name") or LNK_NAME
        )
    _kill_running()
    if shortcuts:
        remove_shortcuts(target_abs, lnk_name)
    time.sleep(0.3)
    ok = _rmtree_with_retry(target_abs)
    if not ok:
        _schedule_dir_delete(target_abs)
    return ok


# ---------------------------------------------------------------------------
# 图形向导
# ---------------------------------------------------------------------------
def _center_window(root, width: int, height: int) -> None:
    """把窗口居中显示。

    Args:
        root: Tk 根窗口。
        width: 宽。
        height: 高。
    """
    try:
        screen_w = root.winfo_screenwidth()
        screen_h = root.winfo_screenheight()
        left = max(0, int((screen_w - width) / 2))
        top = max(0, int((screen_h - height) / 3))
        root.geometry("%dx%d+%d+%d" % (width, height, left, top))
    except Exception:  # noqa: BLE001 - 取不到屏幕尺寸就用默认位置
        root.geometry("%dx%d" % (width, height))


def _human_size(num_bytes: float) -> str:
    """把字节数格式化为可读文本。

    Args:
        num_bytes: 字节数。

    Returns:
        形如 ``"124.5 MB"`` 的字符串。
    """
    mb = float(num_bytes) / (1024.0 * 1024.0)
    return "%.1f MB" % mb


class InstallerWizard:
    """Tkinter 安装向导窗口。"""

    def __init__(self, root, default_dir: Optional[str] = None) -> None:
        """构造向导界面。

        Args:
            root: Tk 根窗口。
            default_dir: 默认安装目录，默认 :func:`default_install_dir`。
        """
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.root = root
        self.installed_dir: Optional[str] = None

        root.title(i18n.t("installer.title"))
        root.configure(bg="#FFFFFF")
        _center_window(root, 560, 400)
        try:
            root.resizable(False, False)
        except Exception:  # noqa: BLE001
            pass

        header = tk.Frame(root, bg="#2563EB", height=72)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header,
            text=i18n.t("installer.title"),
            bg="#2563EB",
            fg="#FFFFFF",
            font=("Microsoft YaHei UI", 16, "bold"),
        ).pack(anchor="w", padx=22, pady=(14, 0))
        tk.Label(
            header,
            text=i18n.t("installer.subtitle"),
            bg="#2563EB",
            fg="#DBEAFE",
            font=("Microsoft YaHei UI", 9),
        ).pack(anchor="w", padx=22)

        body = tk.Frame(root, bg="#FFFFFF")
        body.pack(fill="both", expand=True, padx=22, pady=16)

        tk.Label(
            body, text=i18n.t("installer.dir_label"), bg="#FFFFFF", font=("Microsoft YaHei UI", 10)
        ).pack(anchor="w")
        row = tk.Frame(body, bg="#FFFFFF")
        row.pack(fill="x", pady=(4, 6))
        self.dir_var = tk.StringVar(value=default_dir or default_install_dir())
        self.entry = tk.Entry(
            row,
            textvariable=self.dir_var,
            font=("Microsoft YaHei UI", 10),
            relief="solid",
            bd=1,
        )
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.btn_browse = tk.Button(
            row,
            text=i18n.t("installer.browse"),
            command=self._on_browse,
            font=("Microsoft YaHei UI", 9),
            relief="groove",
            padx=10,
        )
        self.btn_browse.pack(side="left", padx=(8, 0))

        tk.Label(
            body,
            text=i18n.t(
                "installer.dir_hint", size=_human_size(self._payload_bytes())
            ),
            bg="#FFFFFF",
            fg="#6B7280",
            font=("Microsoft YaHei UI", 8),
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(0, 10))

        tk.Label(
            body,
            text=i18n.t("installer.lnk_label"),
            bg="#FFFFFF",
            font=("Microsoft YaHei UI", 10),
        ).pack(anchor="w", pady=(0, 2))
        self.lnk_var = tk.StringVar(value=APP_NAME)
        self.lnk_entry = tk.Entry(
            body,
            textvariable=self.lnk_var,
            font=("Microsoft YaHei UI", 10),
            relief="solid",
            bd=1,
        )
        self.lnk_entry.pack(fill="x", ipady=4, pady=(0, 10))

        self.shortcuts_var = tk.IntVar(value=1)
        self.launch_var = tk.IntVar(value=1)
        tk.Checkbutton(
            body,
            text=i18n.t("installer.chk_shortcuts"),
            variable=self.shortcuts_var,
            bg="#FFFFFF",
            font=("Microsoft YaHei UI", 10),
            anchor="w",
        ).pack(anchor="w")
        tk.Checkbutton(
            body,
            text=i18n.t("installer.chk_launch"),
            variable=self.launch_var,
            bg="#FFFFFF",
            font=("Microsoft YaHei UI", 10),
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        self.status_var = tk.StringVar(value=i18n.t("installer.status_ready"))
        tk.Label(
            body,
            textvariable=self.status_var,
            bg="#FFFFFF",
            fg="#374151",
            font=("Microsoft YaHei UI", 9),
            anchor="w",
            wraplength=500,
            justify="left",
        ).pack(anchor="w", pady=(16, 4))

        self.progress = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.progress.pack(fill="x")

        footer = tk.Frame(root, bg="#F3F4F6")
        footer.pack(fill="x", side="bottom")
        self.btn_cancel = tk.Button(
            footer,
            text=i18n.t("installer.btn_cancel"),
            command=self._on_cancel,
            font=("Microsoft YaHei UI", 10),
            width=10,
            relief="groove",
        )
        self.btn_cancel.pack(side="right", padx=(6, 18), pady=12)
        self.btn_install = tk.Button(
            footer,
            text=i18n.t("installer.btn_install"),
            command=self._on_install,
            font=("Microsoft YaHei UI", 10, "bold"),
            width=12,
            relief="flat",
            bg="#2563EB",
            fg="#FFFFFF",
            activebackground="#1D4ED8",
            activeforeground="#FFFFFF",
        )
        self.btn_install.pack(side="right", padx=6, pady=12)

        root.protocol("WM_DELETE_WINDOW", self._on_cancel)

    # -- 辅助 ---------------------------------------------------------------
    def _payload_bytes(self) -> int:
        """统计内嵌绿色版的总字节数（用于界面提示）。

        Returns:
            字节数；统计失败返回 0。
        """
        total = 0
        source = payload_dir()
        for root_dir, _dirs, names in os.walk(source):
            for name in names:
                try:
                    total += os.path.getsize(os.path.join(root_dir, name))
                except OSError:
                    continue
        return total

    def _set_progress(self, text: str, fraction: float) -> None:
        """更新状态文字与进度条并刷新界面。

        Args:
            text: 状态文字。
            fraction: 0~1 进度。
        """
        self.status_var.set(text)
        self.progress["value"] = int(max(0.0, min(1.0, fraction)) * 100)
        try:
            self.root.update()
        except Exception:  # noqa: BLE001 - 界面已销毁时忽略
            pass

    # -- 事件 ---------------------------------------------------------------
    def _on_browse(self) -> None:
        """「浏览…」：选择安装目录。"""
        from tkinter import filedialog

        chosen = filedialog.askdirectory(
            title=i18n.t("installer.dlg_choose_dir"),
            initialdir=self.dir_var.get() or os.path.expanduser("~"),
        )
        if chosen:
            self.dir_var.set(os.path.normpath(chosen))

    def _on_cancel(self) -> None:
        """「退出」/ 关闭窗口。"""
        if self.installed_dir:
            self.root.destroy()
            return
        self.root.destroy()

    def _on_install(self) -> None:
        """「开始安装」：执行安装流程。"""
        from tkinter import messagebox

        target = self.dir_var.get().strip().strip('"')
        if not target:
            messagebox.showwarning(
                i18n.t("installer.warn_dir_title"), i18n.t("installer.warn_dir_empty"), parent=self.root
            )
            return
        target = os.path.abspath(os.path.expanduser(target))
        if len(target) < 4 or target == os.path.splitdrive(target)[0] + os.sep:
            messagebox.showwarning(
                i18n.t("installer.warn_dir_title"),
                i18n.t("installer.warn_dir_root"),
                parent=self.root,
            )
            return

        self.btn_install.configure(state="disabled")
        self.btn_browse.configure(state="disabled")
        try:
            result = install(
                payload_dir(),
                target,
                shortcuts=bool(self.shortcuts_var.get()),
                progress=self._set_progress,
                shortcut_name=self.lnk_var.get() or APP_NAME,
            )
        except Exception as exc:  # noqa: BLE001 - 安装失败要给用户明确提示
            self.btn_install.configure(state="normal")
            self.btn_browse.configure(state="normal")
            self.status_var.set(i18n.t("installer.fail_status", error=exc))
            messagebox.showerror(
                i18n.t("installer.fail_title"),
                i18n.t("installer.fail_msg", error=exc),
                parent=self.root,
            )
            return

        self.installed_dir = str(result["target"])
        created = result["shortcuts"] or []
        lines = [
            i18n.t("installer.done_header"),
            self.installed_dir,
            "",
            i18n.t(
                "installer.done_files",
                files=int(result["files"]),
                size=_human_size(float(result["bytes"])),
            ),
        ]
        if created:
            lines.append(i18n.t("installer.done_shortcuts"))
            for lnk in created:  # type: ignore[union-attr]
                lines.append("  · " + str(lnk))
        else:
            lines.append(i18n.t("installer.done_no_shortcuts"))
        lines.append("")
        lines.append(
            i18n.t("installer.done_uninstall", bat=i18n.t("installer.uninstall_bat"))
        )
        lines.append(i18n.t("installer.done_portable"))
        self.status_var.set(i18n.t("installer.done_status"))
        messagebox.showinfo(i18n.t("installer.done_title"), "\n".join(lines), parent=self.root)

        if int(self.launch_var.get()) == 1:
            launch(self.installed_dir)
        self.root.destroy()


# ---------------------------------------------------------------------------
# 命令行
# ---------------------------------------------------------------------------
def _ensure_streams() -> None:
    """windowed 模式下 stdout/stderr 为 None，替换成空设备避免报错。"""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器。

    Returns:
        解析器。
    """
    parser = argparse.ArgumentParser(
        prog="CC输入法-安装版",
        description="CC 输入法 绿色安装器（不写注册表） / CC Input portable installer (no registry)",
    )
    parser.add_argument(
        "--lang",
        default="auto",
        choices=("auto", "zh", "en"),
        help="界面语言：auto（默认，跟随系统）/ zh / en — UI language",
    )
    parser.add_argument("--silent", action="store_true", help="静默安装 / 卸载（不显示界面）")
    parser.add_argument("--dir", default="", help="安装目录（默认 %%LOCALAPPDATA%%\\Programs\\CC输入法）")
    parser.add_argument(
        "--shortcut-name",
        default=None,
        help="快捷方式名称（默认 CC输入法；桌面与开始菜单都用这个名字；卸载时不填则自动沿用安装时的名字）",
    )
    parser.add_argument("--no-shortcuts", action="store_true", help="不创建桌面 / 开始菜单快捷方式")
    parser.add_argument("--no-launch", action="store_true", help="安装完成后不自动启动")
    parser.add_argument("--uninstall", action="store_true", help="卸载（删除快捷方式与安装目录）")
    return parser


def run_silent(args: argparse.Namespace) -> int:
    """静默模式：安装或卸载。

    Args:
        args: 解析后的命令行参数。

    Returns:
        退出码（0 成功）。
    """
    target = os.path.abspath(os.path.expanduser(args.dir)) if args.dir else default_install_dir()
    if args.uninstall:
        ok = uninstall(
            target,
            shortcuts=not args.no_shortcuts,
            shortcut_name=args.shortcut_name or None,
        )
        return 0 if ok else 1
    try:
        result = install(
            payload_dir(),
            target,
            shortcuts=not args.no_shortcuts,
            progress=None,
            shortcut_name=args.shortcut_name or APP_NAME,
        )
    except Exception as exc:  # noqa: BLE001 - 静默模式用退出码表达失败
        print("[installer] 安装失败 / failed: %s" % exc)
        return 1
    print("[installer] 已安装到: %s" % result["target"])
    print("[installer] 文件数: %s" % result["files"])
    for lnk in result["shortcuts"] or []:  # type: ignore[union-attr]
        print("[installer] 快捷方式: %s" % lnk)
    if not args.no_launch:
        launch(str(result["target"]))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    """程序入口。

    Args:
        argv: 命令行参数列表（不含程序名），默认取 sys.argv[1:]。

    Returns:
        进程退出码。
    """
    _ensure_streams()
    parser = build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    i18n.set_language(getattr(args, "lang", "auto"))

    if args.silent or args.uninstall:
        return run_silent(args)

    try:
        import tkinter as tk
    except ImportError:
        # 极端情况下（缺 Tk）退回静默安装，保证还能装上
        return run_silent(args)

    root = tk.Tk()
    InstallerWizard(root, default_dir=args.dir or None)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
