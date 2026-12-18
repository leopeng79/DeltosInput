"""Create / customize the ``DeltosInput.lnk`` desktop shortcut (portable: only writes a .lnk, no registry).

Run with **no arguments** and it reproduces the current shortcut:
``DeltosInput.lnk`` on the desktop pointing to the portable build
``dist/DeltosInput/DeltosInput.exe`` (falls back to source mode ``pythonw.exe "src/main.py"``
when the portable build is not present).

Customize via command-line flags (values in ``config.json`` -> ``shortcut`` act as defaults;
command-line flags win):

    python create_shortcut.py                               # default: Desktop DeltosInput.lnk -> portable exe
    python create_shortcut.py --name "CC翻译"                # custom shortcut name
    python create_shortcut.py --target source               # point to source mode (pythonw + main.py)
    python create_shortcut.py --target installer            # point to the installer exe
    python create_shortcut.py --target "D:\\Apps\\DeltosInput\\DeltosInput.exe"
    python create_shortcut.py --icon "D:\\icons\\my.ico"     # custom icon (.ico or .exe)
    python create_shortcut.py --dir "D:\\Shortcuts"          # output folder (default: current user's Desktop)

Optional ``shortcut`` section in ``config.json`` (all keys optional)::

    "shortcut": {"name": "DeltosInput", "icon": "", "target": ""}
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Dict, List, Optional, Tuple

import i18n
import shortcut

#: 代码目录（本文件所在目录）
CODE_DIR: str = os.path.dirname(os.path.abspath(__file__))
#: 项目根目录（src/ 的上一级）
PROJECT_DIR: str = os.path.dirname(CODE_DIR)
#: 绿色版 exe
GREEN_EXE: str = os.path.join(PROJECT_DIR, "dist", "DeltosInput", "DeltosInput.exe")
#: 安装版 exe
INSTALLER_EXE: str = os.path.join(PROJECT_DIR, "dist", "DeltosInput-安装版.exe")


def _config_shortcut_defaults() -> Dict[str, str]:
    """读取 config.json 的 shortcut 段作为默认值（缺失或非法时返回空字典）。"""
    try:
        with open(os.path.join(CODE_DIR, "config.json"), "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError):
        return {}
    section = data.get("shortcut") if isinstance(data, dict) else None
    return section if isinstance(section, dict) else {}


def resolve_target(kind: str) -> Dict[str, str]:
    """把 ``--target`` 的取值解析成 ``{"target","arguments","work_dir","icon_file"}``。

    Args:
        kind: ``green``（默认，绿色版 exe）/ ``source``（源码）/ ``installer``（安装版）/ exe 路径。

    Returns:
        快捷方式参数；绿色版不存在时自动回退到源码方式。
    """
    value = (kind or "green").strip()
    lowered = value.lower()
    if lowered in ("green", "绿色版"):
        if os.path.isfile(GREEN_EXE):
            return {
                "target": GREEN_EXE,
                "arguments": "",
                "work_dir": os.path.dirname(GREEN_EXE),
                "icon_file": "",
            }
        return shortcut.app_shortcut_spec()
    if lowered in ("source", "源码"):
        return shortcut.app_shortcut_spec()
    if lowered in ("installer", "安装版"):
        if not os.path.isfile(INSTALLER_EXE):
            raise FileNotFoundError(i18n.t("cli.err_installer_missing", path=INSTALLER_EXE))
        return {
            "target": INSTALLER_EXE,
            "arguments": "",
            "work_dir": os.path.dirname(INSTALLER_EXE),
            "icon_file": "",
        }
    path = os.path.abspath(os.path.expanduser(value))
    if not os.path.isfile(path):
        raise FileNotFoundError(i18n.t("cli.err_target_missing", path=path))
    return {
        "target": path,
        "arguments": "",
        "work_dir": os.path.dirname(path),
        "icon_file": "",
    }


def _effective_options(
    name: Optional[str], target: str, icon: Optional[str]
) -> Tuple[str, str, str]:
    """合并「命令行参数 > config.json shortcut 段 > 默认值」。

    Args:
        name: 命令行 --name（None 表示未指定）。
        target: 命令行 --target（默认 green）。
        icon: 命令行 --icon（None 表示未指定）。

    Returns:
        ``(快捷方式名, 目标取值, 图标路径)``。
    """
    defaults = _config_shortcut_defaults()
    final_name = shortcut.sanitize_name(
        name if name is not None else defaults.get("name") or shortcut.DEFAULT_NAME
    )
    final_target = target
    if (not final_target or final_target == "green") and defaults.get("target"):
        final_target = str(defaults["target"])
    final_icon = icon if icon is not None else str(defaults.get("icon") or "")
    return final_name, final_target, final_icon


def create_desktop_shortcut(
    name: Optional[str] = None,
    target: str = "green",
    icon: Optional[str] = None,
    directory: Optional[str] = None,
    description: str = "",
) -> str:
    """创建桌面快捷方式并返回 .lnk 绝对路径（默认参数 = 当前这个快捷方式）。

    Args:
        name: 快捷方式名（不含 .lnk）；None 时取 config.json 的 shortcut.name，再退回默认名。
        target: ``green`` / ``source`` / ``installer`` / exe 路径。
        icon: 图标文件（.ico / .exe）；None 时取 config.json 的 shortcut.icon，空则用目标程序自带图标。
        directory: 输出目录；None 时输出到当前用户桌面。
        description: 快捷方式描述（空则用当前界面语言的默认描述）。

    Returns:
        生成的 .lnk 绝对路径。
    """
    final_name, final_target, final_icon = _effective_options(name, target, icon)
    spec = resolve_target(final_target)
    if final_icon:
        icon_path = os.path.abspath(os.path.expanduser(final_icon))
        if not os.path.isfile(icon_path):
            raise FileNotFoundError(i18n.t("cli.err_icon_missing", path=icon_path))
        spec["icon_file"] = icon_path
    return shortcut.create_desktop_lnk(
        name=final_name,
        target=spec["target"],
        arguments=spec["arguments"],
        work_dir=spec["work_dir"],
        icon_file=spec["icon_file"],
        directory=os.path.abspath(os.path.expanduser(directory)) if directory else "",
        description=description,
    )


def build_parser() -> argparse.ArgumentParser:
    """构造命令行参数解析器。"""
    parser = argparse.ArgumentParser(
        prog="create_shortcut.py",
        description=(
            "在桌面创建 / 自定义「DeltosInput.lnk」快捷方式（默认 = 当前快捷方式：指向绿色版 exe）"
            " / Create or customize the DeltosInput.lnk desktop shortcut (default: portable exe)"
        ),
    )
    parser.add_argument("--name", default=None, help="快捷方式名称（默认 DeltosInput）/ Shortcut name")
    parser.add_argument(
        "--target",
        default="green",
        help="目标：green（默认，绿色版 exe）/ source（源码运行）/ installer（安装版）/ exe 路径",
    )
    parser.add_argument(
        "--icon", default=None, help="图标文件（.ico 或 .exe；默认用目标程序自带图标）"
    )
    parser.add_argument("--dir", default=None, help="输出目录（默认当前用户桌面）")
    parser.add_argument("--desc", default=None, help="快捷方式描述 / Shortcut description")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """命令行入口。

    Args:
        argv: 参数列表（不含脚本名），默认取 sys.argv[1:]。

    Returns:
        进程退出码（0 成功）。
    """
    i18n.ensure_utf8_streams()
    i18n.set_language(os.environ.get("CC_UI_LANG", "auto"))
    args = build_parser().parse_args(argv)
    try:
        final_name, final_target, final_icon = _effective_options(args.name, args.target, args.icon)
        spec = resolve_target(final_target)
        if final_icon:
            spec["icon_file"] = os.path.abspath(os.path.expanduser(final_icon))
        lnk = create_desktop_shortcut(
            name=args.name,
            target=args.target,
            icon=args.icon,
            directory=args.dir,
            description=args.desc or "",
        )
    except (OSError, FileNotFoundError) as exc:
        print(i18n.t("cli.failed", error=exc), file=sys.stderr)
        return 1
    print(i18n.t("cli.created", path=lnk))
    print(i18n.t("cli.name", name=final_name))
    print(i18n.t("cli.size", size=os.path.getsize(lnk)))
    print(i18n.t("cli.target", target=spec["target"]))
    if spec["arguments"]:
        print(i18n.t("cli.args", args=spec["arguments"]))
    print(i18n.t("cli.workdir", workdir=spec["work_dir"]))
    print(i18n.t("cli.icon", icon=spec["icon_file"] or i18n.t("cli.icon_default")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
