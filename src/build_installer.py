#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一键构建「DeltosInput-安装版」：绿色版（payload）+ 单文件 Tkinter 安装器。

流程：
1. 调用 :mod:`build_green` 生成 ``dist/DeltosInput/``（若已存在且未加 ``--rebuild-green`` 则跳过）；
2. 用 PyInstaller ``--onefile --windowed`` 把 ``代码/installer.py`` 打成单文件 exe，
   并把整个绿色版目录作为 ``payload`` 内嵌进去；
3. 产物：``dist/DeltosInput-安装版.exe``（双击安装，不写注册表）。

用法::

    C:\\Python314\\python.exe 代码\\build_installer.py
    C:\\Python314\\python.exe 代码\\build_installer.py --rebuild-green   # 先重新打包绿色版

中间文件（work / spec）放在 ``代码/build_tmp/``，构建成功后清理。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

CODE_DIR: str = os.path.dirname(os.path.abspath(__file__))
if CODE_DIR not in sys.path:
    sys.path.insert(0, CODE_DIR)

import build_green  # noqa: E402  - 需要先把 CODE_DIR 放进 sys.path

#: 安装器 exe 名（不含扩展名）
INSTALLER_NAME: str = "DeltosInput-安装版"
#: 安装器入口脚本
INSTALLER_ENTRY: str = os.path.join(CODE_DIR, "installer.py")
#: 安装器产物路径
INSTALLER_EXE: str = os.path.join(build_green.DIST_DIR, INSTALLER_NAME + ".exe")
#: 安装器专用的中间目录
INSTALLER_WORK: str = os.path.join(build_green.BUILD_TMP, "installer")

#: 安装器不需要的模块（注意：**不能**排除 tkinter，安装器界面要用）
INSTALLER_EXCLUDES: tuple = (
    "PySide6",
    "shiboken6",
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


def build_installer_argv(python: str) -> list:
    """拼装安装器的 PyInstaller 命令行。

    Args:
        python: 执行 ``-m PyInstaller`` 的解释器。

    Returns:
        命令行参数列表。
    """
    argv = [
        python,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",  # 无控制台窗口
        "--onefile",  # 单文件安装器（内嵌绿色版 payload）
        "--name",
        INSTALLER_NAME,
        "--icon",
        build_green.ICON_FILE,
        "--add-data",
        "%s;payload" % build_green.GREEN_DIR,
        "--paths",
        CODE_DIR,
        "--hidden-import",
        "pylnk3",
        "--distpath",
        build_green.DIST_DIR,
        "--workpath",
        INSTALLER_WORK,
        "--specpath",
        build_green.BUILD_TMP,
    ]
    for module in INSTALLER_EXCLUDES:
        argv += ["--exclude-module", module]
    argv.append(INSTALLER_ENTRY)
    return argv


def build_installer(rebuild_green: bool = False) -> int:
    """构建安装版 exe。

    Args:
        rebuild_green: 是否先重新构建绿色版。

    Returns:
        进程退出码（0 成功）。
    """
    started = time.time()
    python = build_green.pick_python()
    print("[build_installer] 使用解释器: %s" % python)

    green_exe = os.path.join(build_green.GREEN_DIR, build_green.APP_NAME + ".exe")
    if rebuild_green or not os.path.isfile(green_exe):
        print("[build_installer] 先构建绿色版…")
        code = build_green.build_green(keep_tmp=True)
        if code != 0:
            return code
    else:
        print("[build_installer] 复用已有绿色版: %s" % build_green.GREEN_DIR)

    os.makedirs(build_green.BUILD_TMP, exist_ok=True)
    if os.path.isfile(INSTALLER_EXE):
        os.remove(INSTALLER_EXE)

    argv = build_installer_argv(python)
    print("[build_installer] 执行: %s" % " ".join('"%s"' % a if " " in a else a for a in argv))
    completed = subprocess.run(argv, cwd=CODE_DIR)
    if completed.returncode != 0:
        print("[build_installer] FAILED: PyInstaller 退出码 %d" % completed.returncode)
        return completed.returncode

    if not os.path.isfile(INSTALLER_EXE):
        print("[build_installer] FAILED: 未找到产物 %s" % INSTALLER_EXE)
        return 1

    size = os.path.getsize(INSTALLER_EXE)
    print("[build_installer] 完成，耗时 %.1fs" % (time.time() - started))
    print("[build_installer] 产物: %s (%s)" % (INSTALLER_EXE, build_green._mb(size)))
    print(
        "[build_installer] 绿色版目录: %s (%s)"
        % (build_green.GREEN_DIR, build_green._mb(build_green._dir_size(build_green.GREEN_DIR)))
    )

    # 清理中间文件（改名留存到 _build_stale/，不直接删除）
    retired = build_green.retire_dir(INSTALLER_WORK)
    if retired:
        print("[build_installer] 旧中间目录已改名留存: %s" % retired)
    build_green._clean_tmp()
    print("[build_installer] 已清理中间目录: %s" % build_green.BUILD_TMP)
    return 0


def main() -> int:
    """命令行入口。

    Returns:
        退出码。
    """
    import i18n  # noqa: PLC0415 - 仅命令行入口需要

    i18n.ensure_utf8_streams()
    parser = argparse.ArgumentParser(description="构建 DeltosInput安装版（绿色安装器）")
    parser.add_argument(
        "--rebuild-green",
        action="store_true",
        help="先重新打包绿色版（默认复用已有的 dist/DeltosInput）",
    )
    args = parser.parse_args()
    try:
        return build_installer(rebuild_green=bool(args.rebuild_green))
    except RuntimeError as exc:
        print("[build_installer] FAILED: %s" % exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
