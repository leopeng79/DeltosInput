#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一键构建「CC 输入法」绿色版（PyInstaller onedir：免安装、不写注册表、拷走即用）。

用法（在任意目录执行均可）::

    C:\\Python314\\python.exe 代码\\build_green.py
    C:\\Python314\\python.exe 代码\\build_green.py --keep-tmp   # 保留 build_tmp 便于排查

产物::

    任务/2026-12-16-边写边译输入法/dist/CC输入法/
        CC输入法.exe        # 双击即可运行（绿色版，配置写在同目录 config.json）
        _internal/          # PyInstaller 运行时（Python 解释器 + PySide6 + 资源）
        config.json         # 默认配置
        使用说明.txt

约定：
- 中间文件（work / spec）全部放在 ``代码/build_tmp/``，构建成功后默认清理，不污染 ``代码/`` 根目录；
- 只依赖 PyInstaller（``python -m PyInstaller``）。当前解释器没有 PyInstaller 时，
  自动改用 ``C:\\Python314\\python.exe``（可用环境变量 ``CC_BUILD_PYTHON`` 覆盖）；
- 构建完成后会把绿色版目录复制为 ``dist/CC输入法-便携版/`` 之外的任何东西都不做，
  安装版（``dist/CC输入法-安装版.exe``）由 ``build_installer.py`` 另行构建。
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

#: 代码目录（本文件所在目录）
CODE_DIR: str = os.path.dirname(os.path.abspath(__file__))
#: 项目根目录（代码/ 的上一级）
PROJECT_DIR: str = os.path.dirname(CODE_DIR)
#: 构建产物输出目录
DIST_DIR: str = os.path.join(PROJECT_DIR, "dist")
#: 绿色版目录名（= exe 名，不含扩展名）
APP_NAME: str = "CC输入法"
#: 绿色版目录完整路径
GREEN_DIR: str = os.path.join(DIST_DIR, APP_NAME)
#: 中间文件目录（work / spec 都放这里）
BUILD_TMP: str = os.path.join(CODE_DIR, "build_tmp")
#: 图标文件
ICON_FILE: str = os.path.join(CODE_DIR, "assets", "cc.ico")
#: 入口脚本
ENTRY_FILE: str = os.path.join(CODE_DIR, "main.py")
#: 兜底的解释器（当前解释器缺 PyInstaller 时使用）
FALLBACK_PYTHON: str = r"C:\Python314\python.exe"

#: 明确排除的模块：绿色版用不到的 Qt 大件与标准库测试件，减小体积
EXCLUDES: tuple = (
    # --- Qt 大件（CC 只用 QtCore / QtGui / QtWidgets）---
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "PySide6.QtQuick",
    "PySide6.QtQuick3D",
    "PySide6.QtQuickWidgets",
    "PySide6.QtQml",
    "PySide6.QtQmlModels",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.Qt3DInput",
    "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras",
    "PySide6.Qt3DAnimation",
    "PySide6.QtCharts",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtDataVisualization",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtBluetooth",
    "PySide6.QtPositioning",
    "PySide6.QtNfc",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtSerialBus",
    "PySide6.QtSql",
    "PySide6.QtTest",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtUiTools",
    # --- 标准库测试 / 开发件 ---
    "tkinter",
    "unittest",
    "pydoc",
    "pydoc_data",
    "doctest",
    "test",
    "lib2to3",
    "xmlrpc",
    "sqlite3",
    "pytest",
    "_pytest",
)

#: 绿色版随附的「使用说明.txt」内容
USAGE_TEXT = """CC 输入法（绿色版）
===================

一、这是什么
  边写边译 / 划词翻译小工具，绿色软件：不写注册表、不装 Python、不装依赖。
  整个「CC输入法」文件夹拷到任意电脑（Windows 10/11 64 位）双击 CC输入法.exe 即可使用。

二、怎么启动
  1. 双击本目录下的 CC输入法.exe；
  2. 系统托盘出现蓝色「CC」图标即启动成功（首次启动 Windows 可能提示防火墙，选择「允许」或直接关闭均可）；
  3. 按 F9 显示/隐藏浮窗，在浮窗里输入中文，右侧实时显示英文译文，Enter 上屏并发送；
  4. 选中任意文字后按 F8 划词翻译，结果弹窗 6 秒后自动消失；
  5. 按 F10 语音输入：按一下开始录音（状态栏显示「● 聆听中 m:ss / m:ss」），再按一下结束并识别，
     识别文本自动填入输入框并翻译（开启「自动发送」时译文直接上屏并回车）；
     最长录音秒数由 config.json 的 speech 里配置的语音引擎 max_seconds 决定（需先配置语音引擎，见「三、配置」）。

二·补、浮窗怎么用更顺手（不挡页面）
  - 浮窗默认只有两行输入区的紧凑高度，输入文字变多会自动增高，删减自动回落（最多 8 行）；
  - 标题栏按钮都是图标，鼠标悬停会显示名称：
      地球图标 = 翻译语言（点开选 源语言/目标语言，18 种语言按首字母顺序排列，含阿拉伯语/印地语/土耳其语/孟加拉语）
      笑脸图标 = 插入 Emoji 表情（笑脸 / 手势 / 爱心与庆祝 / 符号与日常 4 个分类）
      图钉图标 = 钉住（勾选后始终置顶；不勾选时点到浏览器会自动退到后面）
      箭头图标 = 收起 / 展开（收起后只剩一条标题栏，不挡页面）
      时钟图标 = 历史记录（以前翻译过的文本，可搜索、重新填入原文并翻译、复制译文、删除/清空）
      ☰ 图标  = 菜单（与托盘右键同一份菜单，含「语音输入」「历史记录…」「快捷键设置…」等）
      X 图标   = 关闭
  - 点徽标「简体中文 ⇄ English」可一键反向；拖标题栏可移动窗口；
  - 把鼠标移到窗口边框或四角，指针变成双向箭头时按住拖动即可调整大小；
  - 阿拉伯语等从右向左书写的语言会自动右对齐显示。

三、配置
  config.json 就在本目录（exe 旁边），改完保存即可生效（热键需重启程序）。
  - float_hotkey / select_hotkey / voice_hotkey：浮窗 / 划词 / 语音输入热键，默认 F9 / F8 / F10；
  - source_lang / target_lang：翻译方向，默认 zh-CN -> en；
  - engine：auto（默认，自动回退）/ caiyun / mymemory / google / openai；
  - 使用 OpenAI 兼容接口：填 openai.base_url / api_key / model；
  - 语音输入（可选）：填 speech.openai.base_url / api_key / model（默认 https://api.openai.com/v1、whisper-1），
    也可在 speech.custom_engines 里添加其它 OpenAI 兼容或通用 HTTP 语音引擎；
    speech.openai.max_seconds 为单次最长录音秒数（5~300，默认 60）。
  - 翻译历史记录保存在本目录的 history.json（最多 100 条，删除该文件即清空历史）。

四、开机自启动
  右键托盘图标 -> 勾选「开机自启动（启动文件夹快捷方式）」。
  实现方式是在系统「启动」文件夹创建一个快捷方式（不写注册表），取消勾选即删除该快捷方式。

五、卸载
  本软件不写注册表、不在系统目录留文件：
  - 直接删除整个「CC输入法」文件夹即卸载完成；
  - 若开过开机自启动，请先在菜单里取消勾选（或手动删除
    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\CC输入法.lnk）。

六、说明
  - 翻译走网络（彩云小译 / MyMemory / Google 免费接口自动回退），首次使用需联网；
  - 免费接口偶尔限流，此时会自动切换到下一个引擎，稍等片刻即可。
"""

#: 绿色版随附的英文使用说明（Usage_EN.txt），与中文「使用说明.txt」内容对应
USAGE_TEXT_EN = """CC Input (Portable Edition)
===========================

1. What is this
  A tiny "write & translate" / "translate selection" tool for Windows 10/11 (64-bit).
  Portable: no registry entries, no Python, no dependencies. Copy the whole folder
  to any PC and double-click CC输入法.exe.

2. Getting started
  1) Double-click CC输入法.exe in this folder.
  2) A blue "CC" icon appears in the system tray (Windows Firewall may ask once on
     first launch - "Allow" or simply close the prompt).
  3) Press F9 to show/hide the floating window. Type Chinese in the box; the English
     translation appears on the right in real time. Press Enter to paste it and send.
  4) Select any text and press F8 to translate the selection; the popup closes by itself
     after 6 seconds.
  5) Press F10 for voice input: press once to record (the status bar shows a live timer),
     press again to stop and recognize; the recognized text is filled in and translated
     (with auto-send on, the translation is pasted with Enter). The longest recording is
     set by the speech engine's max_seconds in config.json (configure speech first, see
     section 4).

3. Floating window tips (stays out of your way)
  - Starts at a compact two-line height; grows as you type more lines and shrinks back
    when you delete (up to 8 lines).
  - Title-bar buttons are icons; hover to see their names:
      Globe   = translation language (18 languages listed A-Z, incl. Arabic / Hindi / Turkish / Bengali)
      Smiley  = insert emoji (Smileys / Gestures / Hearts & celebration / Symbols & everyday)
      Pin     = pin on top (when unpinned, CC steps behind your browser automatically)
      Chevron = collapse to / expand from the title bar
      Clock   = translation history (search, refill and retranslate, copy, delete, clear all)
      Menu    = same menu as the tray icon (Voice Input, History..., Hotkey Settings...)
      X       = close
  - Click the "Chinese (Simplified) ⇄ English" badge to swap source / target language instantly.
  - Drag the title bar to move the window; drag any border or corner to resize.
  - Right-to-left languages such as Arabic are right-aligned automatically.

4. Configuration
  config.json sits next to the exe. Edit and save; hotkeys take effect after a restart.
  - float_hotkey / select_hotkey / voice_hotkey : hotkeys, default F9 / F8 / F10
  - source_lang / target_lang     : translation direction, default zh-CN -> en
  - engine                        : auto (default, smart fallback) / caiyun / mymemory / google / openai
  - ui.lang                       : auto (default, follow system) / zh / en  (interface language)
  - OpenAI-compatible engine      : fill openai.base_url / api_key / model
  - Voice input (optional)        : fill speech.openai.base_url / api_key / model
    (default https://api.openai.com/v1, whisper-1), or add other OpenAI-compatible / generic
    HTTP speech engines under speech.custom_engines. speech.openai.max_seconds sets the longest
    recording in seconds (5-300, default 60).
  - Translation history is saved to history.json next to the exe (up to 100 entries;
    delete the file to reset).

5. Launch at startup
  Right-click the tray icon -> "Launch at Startup (Startup folder shortcut)".
  It creates a shortcut in the Windows Startup folder (no registry). Uncheck to remove it.

6. Uninstall
  This app writes no registry entries and leaves no files in system folders:
  - Simply delete this whole folder, and
  - if you enabled "Launch at Startup", uncheck it first in the menu (or delete
    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\CC输入法.lnk).

7. Notes
  - Translation needs the internet (free Caiyun / MyMemory / Google endpoints with
    automatic fallback); the first use requires a connection.
  - Free endpoints are occasionally rate-limited; CC switches to the next engine
    automatically - just wait a moment.
"""


# ---------------------------------------------------------------------------
# 环境
# ---------------------------------------------------------------------------
def _has_pyinstaller(python: str) -> bool:
    """检查给定解释器是否装了 PyInstaller。

    Args:
        python: 解释器路径。

    Returns:
        可用返回 True。
    """
    try:
        completed = subprocess.run(
            [python, "-c", "import PyInstaller; print(PyInstaller.__version__)"],
            capture_output=True,
            text=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def pick_python() -> str:
    """选出可用于打包的解释器。

    优先级：环境变量 ``CC_BUILD_PYTHON`` > 当前解释器（有 PyInstaller 时）
    > ``C:\\Python314\\python.exe``。

    Returns:
        解释器路径。

    Raises:
        RuntimeError: 找不到任何装有 PyInstaller 的解释器。
    """
    candidates = []
    override = os.environ.get("CC_BUILD_PYTHON", "").strip()
    if override:
        candidates.append(override)
    candidates.append(sys.executable)
    candidates.append(FALLBACK_PYTHON)
    for python in candidates:
        if python and os.path.isfile(python) and _has_pyinstaller(python):
            return python
    raise RuntimeError(
        "找不到装有 PyInstaller 的 Python，请先执行："
        r'"C:\Python314\python.exe" -m pip install pyinstaller'
    )


# ---------------------------------------------------------------------------
# 产物整理
# ---------------------------------------------------------------------------
def _dir_size(path: str) -> int:
    """递归统计目录大小（字节）。

    Args:
        path: 目录路径。

    Returns:
        字节数；目录不存在返回 0。
    """
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                continue
    return total


def _mb(num_bytes: int) -> str:
    """把字节数格式化为 MB 文本。

    Args:
        num_bytes: 字节数。

    Returns:
        形如 ``"86.35 MB"`` 的字符串。
    """
    return "%.2f MB" % (num_bytes / (1024.0 * 1024.0))


def write_default_config(target_dir: str) -> str:
    """在绿色版目录写出默认 config.json（已存在则不覆盖，保留用户配置）。

    Args:
        target_dir: 绿色版目录。

    Returns:
        写入（或已存在）的 config.json 路径。
    """
    path = os.path.join(target_dir, "config.json")
    if os.path.exists(path):
        return path
    if CODE_DIR not in sys.path:
        sys.path.insert(0, CODE_DIR)
    import config as config_module  # 纯 Python 模块，无 Qt 依赖

    with open(path, "w", encoding="utf-8") as fp:
        json.dump(config_module.DEFAULT_CONFIG, fp, ensure_ascii=False, indent=2)
    return path


def write_usage(target_dir: str) -> str:
    """在绿色版目录写出中文「使用说明.txt」与英文 ``Usage_EN.txt``。

    Args:
        target_dir: 绿色版目录。

    Returns:
        中文说明的文件路径。
    """
    path = os.path.join(target_dir, "使用说明.txt")
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(USAGE_TEXT)
    with open(os.path.join(target_dir, "Usage_EN.txt"), "w", encoding="utf-8") as fp:
        fp.write(USAGE_TEXT_EN)
    return path


# ---------------------------------------------------------------------------
# 构建
# ---------------------------------------------------------------------------
def build_argv(python: str, keep_tmp: bool) -> list:
    """拼装 PyInstaller 命令行。

    Args:
        python: 用于执行 ``-m PyInstaller`` 的解释器。
        keep_tmp: 是否保留中间文件（仅影响日志输出，参数本身不区分）。

    Returns:
        命令行参数列表。
    """
    del keep_tmp  # 保留参数仅为可读性，命令本身一致
    argv = [
        python,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",  # 无控制台窗口（GUI 程序）
        "--onedir",  # 绿色版：一个目录，拷走即用
        "--name",
        APP_NAME,
        "--icon",
        ICON_FILE,
        "--add-data",
        "%s;assets" % os.path.join(CODE_DIR, "assets"),
        "--paths",
        CODE_DIR,
        "--hidden-import",
        "pylnk3",
        "--distpath",
        DIST_DIR,
        "--workpath",
        os.path.join(BUILD_TMP, "work"),
        "--specpath",
        BUILD_TMP,
    ]
    for module in EXCLUDES:
        argv += ["--exclude-module", module]
    argv.append(ENTRY_FILE)
    return argv


def _clean_tmp() -> None:
    """清理 ``代码/build_tmp`` 中间文件。"""
    if os.path.isdir(BUILD_TMP):
        shutil.rmtree(BUILD_TMP, ignore_errors=True)


def _clean_old_dist() -> None:
    """删除上一次构建的绿色版目录，避免残留旧文件。"""
    if os.path.isdir(GREEN_DIR):
        shutil.rmtree(GREEN_DIR, ignore_errors=True)


def build_green(keep_tmp: bool = False) -> int:
    """构建绿色版并整理产物。

    Args:
        keep_tmp: 构建后是否保留 ``代码/build_tmp``。

    Returns:
        进程退出码（0 成功）。
    """
    started = time.time()
    python = pick_python()
    print("[build_green] 使用解释器: %s" % python)

    _clean_old_dist()
    os.makedirs(BUILD_TMP, exist_ok=True)

    argv = build_argv(python, keep_tmp)
    print("[build_green] 执行: %s" % " ".join('"%s"' % a if " " in a else a for a in argv))
    completed = subprocess.run(argv, cwd=CODE_DIR)
    if completed.returncode != 0:
        print("[build_green] FAILED: PyInstaller 退出码 %d" % completed.returncode)
        return completed.returncode

    exe_path = os.path.join(GREEN_DIR, APP_NAME + ".exe")
    if not os.path.isfile(exe_path):
        print("[build_green] FAILED: 未找到产物 %s" % exe_path)
        return 1

    cfg_path = write_default_config(GREEN_DIR)
    usage_path = write_usage(GREEN_DIR)

    total = _dir_size(GREEN_DIR)
    exe_size = os.path.getsize(exe_path)
    internal_size = _dir_size(os.path.join(GREEN_DIR, "_internal"))
    elapsed = time.time() - started

    print("[build_green] 完成，耗时 %.1fs" % elapsed)
    print("[build_green] 产物目录: %s" % GREEN_DIR)
    print("[build_green]   %s (%s)" % (os.path.basename(exe_path), _mb(exe_size)))
    print("[build_green]   _internal/ (%s)" % _mb(internal_size))
    print("[build_green]   %s" % os.path.basename(cfg_path))
    print("[build_green]   %s" % os.path.basename(usage_path))
    print("[build_green] 目录总大小: %s" % _mb(total))

    if not keep_tmp:
        _clean_tmp()
        print("[build_green] 已清理中间目录: %s" % BUILD_TMP)
    else:
        print("[build_green] 保留中间目录: %s" % BUILD_TMP)
    return 0


def main() -> int:
    """命令行入口。

    Returns:
        退出码。
    """
    import i18n  # noqa: PLC0415 - 仅命令行入口需要

    i18n.ensure_utf8_streams()
    parser = argparse.ArgumentParser(description="构建 CC 输入法绿色版（PyInstaller onedir）")
    parser.add_argument(
        "--keep-tmp",
        action="store_true",
        help="构建后保留 代码/build_tmp 中间文件（默认清理）",
    )
    args = parser.parse_args()
    try:
        return build_green(keep_tmp=bool(args.keep_tmp))
    except RuntimeError as exc:
        print("[build_green] FAILED: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
