"""配置管理模块。

负责默认配置的定义与 config.json 的读写。

本模块为纯 Python 实现，不依赖任何 Qt 组件，便于在无头环境中进行单元测试。
config.json 的位置随运行形态自动适配（绿色软件原则：配置永远跟随程序本身）：
- 源码运行：与 config.py 同目录（代码/）；
- 打包运行（PyInstaller，``sys.frozen`` 为真）：与可执行文件同目录（便携，拷贝目录即带走配置）。
"""

from __future__ import annotations

import copy
import json
import os
import sys
from typing import Any, Dict, Optional


def _default_config_path() -> str:
    """计算 config.json 的默认路径。

    打包成绿色版时 ``sys.executable`` 指向 ``DeltosInput.exe``，配置写在 exe 同目录，
    这样整个目录拷走就能带走配置；源码运行时仍写在 ``config.py`` 同目录。

    Returns:
        配置文件绝对路径。
    """
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, "config.json")


#: config.json 的绝对路径（源码运行与 config.py 同目录；打包运行与 exe 同目录）
CONFIG_PATH: str = _default_config_path()

#: 默认配置：缺失字段一律用这里的值补齐
DEFAULT_CONFIG: Dict[str, Any] = {
    "float_hotkey": "F9",
    # 即时翻译开关热键（默认 F8）：按一次打开、再按一次关闭，屏幕中央提示已打开 / 已关闭
    "instant_hotkey": "F8",
    # 即时翻译是否开启（默认关闭，按热键或菜单开关切换）：开启后悬停单词 / 划选文字松手即弹出译文
    "instant_enabled": False,
    # 悬停取词延迟（毫秒）：鼠标在单词上停留多久后弹出翻译窗口
    "instant_hover_ms": 450,
    # 语音输入热键：按一次开始录音，再按一次结束并识别，识别文本自动翻译（自动发送开启时上屏并回车）
    "voice_hotkey": "F10",
    "source_lang": "zh-CN",
    "target_lang": "en",
    # 翻译方向是否跟随系统自动选择：True = 首次启动按系统语言选默认方向
    # （中文系统 简体中文→English；其他系统 本机语言→English，English 系统 English→简体中文）；
    # 用户手动改过方向（徽标 / 地球图标 / 菜单 / 交换）后自动变为 False 并一直沿用。
    "direction_auto": True,
    "engine": "auto",
    "auto_send": True,
    "debounce_ms": 350,
    "popup_timeout_ms": 6000,
    "openai": {"base_url": "", "api_key": "", "model": ""},
    # 自定义翻译引擎（可选）：见 engines.configure_custom_engines / README「自定义引擎」
    "custom_engines": [],
    # 语音输入（可选）：
    # - local：本地离线语音（sherpa-onnx + Whisper small 多语言 int8 模型，免 API Key）；
    #   models_dir 留空 = 程序目录下 models/（可用环境变量 DELTOS_MODELS_DIR 覆盖）；
    #   mirror 为可选下载镜像前缀（例如 https://ghproxy.net/）；threads=0 表示自动。
    # - openai：OpenAI 兼容 /audio/transcriptions（OpenAI / Groq / SiliconFlow / 本机 whisper 服务等）；
    # - custom_engines：自定义第三方语音引擎；max_seconds = 单次最长录音秒数（5~300）；
    # - tts：翻译朗读（离线语音合成 Kokoro 多语言模型）：enabled 开关、voice = female / male。
    "speech": {
        "engine": "auto",
        "local": {
            "enabled": True,
            "models_dir": "",
            "language": "",
            "max_seconds": 60,
            "threads": 0,
            "mirror": "",
        },
        "openai": {
            "base_url": "https://api.openai.com/v1",
            "api_key": "",
            "model": "whisper-1",
            "language": "",
            "max_seconds": 60,
            "timeout": 60,
        },
        "custom_engines": [],
        "tts": {"enabled": True, "voice": "female"},
    },
    # width：上次手动调整的宽度（默认 640）；pinned：是否钉住（始终置顶并锁定位置与大小）。
    # 高度不落盘：始终由输入行数自动决定（2~8 行，见 ui_float.FloatWindow）。
    "window": {"width": 640, "pinned": False},
    # 桌面快捷方式自定义：name = 快捷方式名（不含 .lnk）；icon = 图标文件（.ico/.exe，空 = 用程序自带图标）
    "shortcut": {"name": "DeltosInput", "icon": ""},
    # 界面语言：auto = 跟随系统（中文系统 → 简体中文，其余 → English）；zh = 简体中文；en = English
    # 界面风格：见 themes.THEME_ORDER（apple / system / macaron / morandi / cyberpunk / gta6 / pixel）
    # 默认 apple（Apple 专业面板风格）；system = 跟随系统深浅色（浅色 Apple 浅色 / 深色 Apple 深色）
    "ui": {"lang": "auto", "theme": "apple"},
}


def _merge(base: Dict[str, Any], patch: Dict[str, Any]) -> None:
    """把 patch 中已知的键递归合并进 base（就地修改）。

    只接受 base 中已声明的键，未知键被忽略，避免配置文件中出现脏数据。

    Args:
        base: 目标字典（通常是默认配置的深拷贝）。
        patch: 从 config.json 读到的原始字典。
    """
    for key, value in patch.items():
        if key not in base:
            continue
        if isinstance(base[key], dict):
            if isinstance(value, dict):
                _merge(base[key], value)
        else:
            base[key] = value


def load_config(path: Optional[str] = None) -> Dict[str, Any]:
    """读取配置文件并与默认配置合并。

    Args:
        path: 配置文件路径，默认使用 :data:`CONFIG_PATH`。

    Returns:
        完整的配置字典；文件不存在或内容非法时返回默认配置。
    """
    target = path or CONFIG_PATH
    cfg: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
    try:
        with open(target, "r", encoding="utf-8") as fp:
            data = json.load(fp)
    except (OSError, ValueError):
        return cfg
    if isinstance(data, dict):
        _merge(cfg, data)
        if "instant_hotkey" not in data and "select_hotkey" in data:
            # 旧版配置（v0.6.0 及以前）用 select_hotkey 表示「划词翻译」热键，
            # v0.7.0 起划词翻译升级为即时翻译开关，沿用用户原来的热键设置。
            cfg["instant_hotkey"] = str(data.get("select_hotkey") or "F8")
        if "direction_auto" not in data:
            # 旧版配置没有 direction_auto：文件里已显式改过方向（不是默认 简体中文→English）的
            # 视为手动设置并保留原方向；没写过方向或仍是默认方向的视为「跟随系统」。
            cfg["direction_auto"] = (
                data.get("source_lang", "zh-CN"),
                data.get("target_lang", "en"),
            ) == ("zh-CN", "en")
    return cfg


def save_config(cfg: Dict[str, Any], path: Optional[str] = None) -> bool:
    """把配置写回 config.json（UTF-8，不转义中文，2 空格缩进）。

    Args:
        cfg: 待保存的配置字典。
        path: 目标路径，默认使用 :data:`CONFIG_PATH`。

    Returns:
        保存成功返回 True，失败返回 False。
    """
    target = path or CONFIG_PATH
    payload: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
    if isinstance(cfg, dict):
        _merge(payload, cfg)
    try:
        with open(target, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, ensure_ascii=False, indent=2)
        return True
    except OSError:
        return False


def ensure_config_file(path: Optional[str] = None) -> str:
    """确保配置文件存在；不存在时写出默认配置。

    Args:
        path: 配置文件路径，默认使用 :data:`CONFIG_PATH`。

    Returns:
        实际使用的配置文件路径。
    """
    target = path or CONFIG_PATH
    if not os.path.exists(target):
        save_config(DEFAULT_CONFIG, target)
    return target
