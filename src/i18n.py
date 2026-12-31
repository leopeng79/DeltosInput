"""轻量国际化模块（简体中文 / English）。

设计目标：
- **纯 Python、零依赖**：不导入 Qt，可被引擎层、安装器（Tkinter）与命令行脚本共用；
- **极省资源**：只有一份 ``(中文, English)`` 字符串表与一个模块级当前语言变量；
- **可实时切换**：界面层在切换语言后调用各自的 ``retranslate_ui()`` 即可刷新文案；
- **默认跟随系统**：配置项 ``ui.lang`` 取 ``auto``（默认）/ ``zh`` / ``en``，
  ``auto`` 时按系统界面语言决定（中文系统 → 中文，其余 → English），
  环境变量 ``CC_UI_LANG=zh|en`` 可临时强制覆盖（便于测试与排查）。

用法::

    import i18n
    i18n.set_language(cfg.get("ui", {}).get("lang", "auto"))
    i18n.t("menu.open_float", key="F9")   # -> "打开边写边译浮窗（F9）" / "Open Floating Window (F9)"
"""

from __future__ import annotations

import os
import sys
from typing import Dict, Tuple

#: 语言代码：简体中文 / English
ZH = "zh"
EN = "en"
#: 跟随系统
AUTO = "auto"

#: 当前生效的界面语言（模块级状态，切换后全局立即生效）
_current: str = ZH


# ---------------------------------------------------------------------------
# 语言名 / 引擎名
# ---------------------------------------------------------------------------
#: 语言代码 -> 界面显示名（中文界面 / English 界面）
_LANG_NAMES: Dict[str, Dict[str, str]] = {
    ZH: {
        "zh-CN": "简体中文",
        "zh-TW": "繁體中文",
        "en": "English",
        "ja": "日本語",
        "ko": "韩语",
        "ms": "马来语",
        "fil": "菲律宾语",
        "th": "泰语",
        "id": "印尼语",
        "vi": "越南语",
        "fr": "法语",
        "de": "德语",
        "es": "西班牙语",
        "pt": "葡萄牙语",
        "ar": "阿拉伯语",
        "hi": "印地语",
        "tr": "土耳其语",
        "bn": "孟加拉语",
    },
    EN: {
        "zh-CN": "Chinese (Simplified)",
        "zh-TW": "Chinese (Traditional)",
        "en": "English",
        "ja": "Japanese",
        "ko": "Korean",
        "ms": "Malay",
        "fil": "Filipino",
        "th": "Thai",
        "id": "Indonesian",
        "vi": "Vietnamese",
        "fr": "French",
        "de": "German",
        "es": "Spanish",
        "pt": "Portuguese",
        "ar": "Arabic",
        "hi": "Hindi",
        "tr": "Turkish",
        "bn": "Bengali",
    },
}

#: 引擎 key -> 界面显示名（中文界面 / English 界面）
#: 说明：与文案表 ``engine.label.<key>`` 保持一致（唯一来源为 ``_STRINGS``，
#: 这里仅保留给需要一次性取整张表的调用方；:func:`engine_label` 直接查文案表）。



def lang_name(code: str) -> str:
    """返回语言代码在当前界面语言下的显示名。

    Args:
        code: 应用层语言代码，例如 ``zh-CN`` / ``ms``。

    Returns:
        显示名；未知代码原样返回。
    """
    return _LANG_NAMES[_current].get(code, code)


def engine_label(key: str, fallback: str = "") -> str:
    """返回引擎 key 在当前界面语言下的显示名。

    Args:
        key: 引擎 key，例如 ``caiyun`` / ``auto``。
        fallback: 表中没有该 key 时使用的名字（通常是引擎自带的 ``label``）。

    Returns:
        显示名。
    """
    name = key or ""
    if name.startswith("custom:") or name.startswith("c_"):
        # 自定义引擎的显示名由调用方通过 fallback 传入
        return fallback or name
    pair = _STRINGS.get("engine.label." + name)
    if pair is None:
        return fallback or name
    return pair[1] if _current == EN else pair[0]


# ---------------------------------------------------------------------------
# 语言解析与切换
# ---------------------------------------------------------------------------
def system_language() -> str:
    """探测系统界面语言。

    Windows 下读取 ``GetUserDefaultUILanguage`` 的主语言 ID（0x04 = 中文），
    其他平台退回 ``locale``；任何异常都安全回退为 English。

    Returns:
        ``"zh"`` 或 ``"en"``。
    """
    try:
        import ctypes

        langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage()) & 0x3FF
        return ZH if langid == 0x04 else EN
    except Exception:  # noqa: BLE001 - 非 Windows 或调用失败时退回 locale
        pass
    try:
        import locale

        name = (locale.getlocale()[0] or "").lower()
        return ZH if name.startswith("zh") else EN
    except Exception:  # noqa: BLE001
        return EN


#: Windows 主语言 ID（LANGID & 0x3FF）-> 应用支持的翻译语言代码
_PRIMARY_LANG_CODES: Dict[int, str] = {
    0x04: "zh-CN",  # 中文（简体 / 繁体 / 香港的主语言 ID 都是 0x04）
    0x09: "en",
    0x11: "ja",
    0x12: "ko",
    0x3E: "ms",
    0x64: "fil",
    0x1E: "th",
    0x21: "id",
    0x2A: "vi",
    0x0C: "fr",
    0x07: "de",
    0x0A: "es",
    0x16: "pt",
    0x01: "ar",  # 阿拉伯语
    0x39: "hi",  # 印地语
    0x1F: "tr",  # 土耳其语
    0x45: "bn",  # 孟加拉语
}

#: locale 名称前缀 -> 应用支持的翻译语言代码（非 Windows 回退用，按顺序匹配）
_LOCALE_PREFIX_CODES: Tuple[Tuple[str, str], ...] = (
    ("zh", "zh-CN"),
    ("en", "en"),
    ("ja", "ja"),
    ("ko", "ko"),
    ("ms", "ms"),
    ("fil", "fil"),
    ("tl", "fil"),
    ("th", "th"),
    ("id", "id"),
    ("in", "id"),
    ("vi", "vi"),
    ("fr", "fr"),
    ("de", "de"),
    ("es", "es"),
    ("pt", "pt"),
    ("ar", "ar"),
    ("hi", "hi"),
    ("tr", "tr"),
    ("bn", "bn"),
)


def language_code_from_langid(langid: int) -> str:
    """把 Windows LANGID 映射为应用支持的翻译语言代码。

    Args:
        langid: ``GetUserDefaultUILanguage()`` 的返回值，例如 ``0x0804``（zh-CN）。

    Returns:
        18 种语言代码之一；不支持的语言返回 ``"en"``。
    """
    return _PRIMARY_LANG_CODES.get(int(langid) & 0x3FF, EN)


def language_code_from_locale(name: str) -> str:
    """把 locale 名称映射为应用支持的翻译语言代码。

    Args:
        name: locale 名称，例如 ``fr_FR`` / ``ja_JP``。

    Returns:
        18 种语言代码之一；无法识别时返回 ``"en"``。
    """
    lowered = str(name or "").strip().lower()
    for prefix, code in _LOCALE_PREFIX_CODES:
        if lowered.startswith(prefix):
            return code
    return EN


def system_language_code() -> str:
    """探测系统界面语言对应的翻译语言代码（18 种之一）。

    Windows 下读取 ``GetUserDefaultUILanguage`` 的完整 LANGID 再按主语言 ID 映射；
    其他平台退回 ``locale``；不支持的语言与任何异常都安全回退为 ``"en"``。

    Returns:
        18 种语言代码之一，例如 ``zh-CN`` / ``ja`` / ``fr`` / ``en``。
    """
    try:
        import ctypes

        langid = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
        return language_code_from_langid(langid)
    except Exception:  # noqa: BLE001 - 非 Windows 或调用失败时退回 locale
        pass
    try:
        import locale

        return language_code_from_locale(locale.getlocale()[0] or "")
    except Exception:  # noqa: BLE001
        return EN


def resolve(pref: object) -> str:
    """把配置值解析为实际语言。

    优先级：显式 ``zh`` / ``en`` > 环境变量 ``CC_UI_LANG`` > 系统界面语言。

    Args:
        pref: 配置值，``"auto"`` / ``"zh"`` / ``"en"``（大小写与空白不敏感）。

    Returns:
        ``"zh"`` 或 ``"en"``。
    """
    value = str(pref or AUTO).strip().lower()
    if value in (ZH, EN):
        return value
    env = os.environ.get("CC_UI_LANG", "").strip().lower()
    if env in (ZH, EN):
        return env
    return system_language()


def set_language(pref: object) -> str:
    """设置当前界面语言（全局立即生效）。

    Args:
        pref: ``"auto"`` / ``"zh"`` / ``"en"``。

    Returns:
        实际生效的语言代码。
    """
    global _current
    _current = resolve(pref)
    return _current


def ensure_utf8_streams() -> None:
    """让 ``stdout`` / ``stderr`` 以 UTF-8 输出，避免非 UTF-8 控制台代码页下打印中文报错。

    Windows 控制台 / 管道在非 UTF-8 区域（如英文系统 cp1252）下，Python 默认用
    ``locale.getpreferredencoding()`` 编码输出，``print`` 中文会抛 ``UnicodeEncodeError``。
    命令行入口在开始输出前调用本函数，把流重新配置为 ``utf-8``（不可编码字符用 ``?``
    替换而不是抛异常）；windowed 模式下流为 ``None`` 时替换成空设备，保证 ``print`` 安全。
    """
    for name in ("stdout", "stderr"):
        stream = getattr(sys, name, None)
        if stream is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
            continue
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def t(key: str, /, **kwargs: object) -> str:
    """按当前界面语言取文案。

    Args:
        key: 文案 key，见 :data:`_STRINGS`。
        **kwargs: 占位符参数（文案中用 ``{name}`` 引用）。

    Returns:
        本地化后的文案；key 不存在时原样返回 key。
    """
    pair = _STRINGS.get(key)
    if pair is None:
        return key
    text = pair[1] if _current == EN else pair[0]
    if kwargs:
        try:
            return text.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text
    return text


# ---------------------------------------------------------------------------
# 文案表：(key, (简体中文, English))
# ---------------------------------------------------------------------------
_STRINGS: Dict[str, Tuple[str, str]] = {
    # ---- 产品 / 通用 -------------------------------------------------------
    "app.title": ("DeltosInput · 边写边译", "DeltosInput · Write & Translate"),
    "app.name": ("DeltosInput", "DeltosInput"),
    "notify.already_running": (
        "{app} 输入法已经在运行中，请查看系统托盘图标。",
        "{app} Input is already running — check the system tray icon.",
    ),
    # ---- 右键菜单 ----------------------------------------------------------
    "menu.open_float": ("打开边写边译浮窗（{key}）", "Open Floating Window ({key})"),
    "menu.instant": ("即时翻译（{key}）", "Instant Translate ({key})"),
    "menu.voice": ("语音输入（{key}）", "Voice Input ({key})"),
    "menu.swap": ("⇄ 交换源语言/目标语言", "⇄ Swap Source / Target Language"),
    "menu.engine": ("翻译引擎", "Translation Engine"),
    "menu.engine_custom": ("自定义翻译引擎…", "Custom Translation Engines…"),
    "menu.lang": ("翻译语言", "Translation Language"),
    "menu.src_lang": ("源语言", "Source Language"),
    "menu.tgt_lang": ("目标语言", "Target Language"),
    "menu.direction_auto": ("自动选择方向（跟随系统）", "Auto direction (follow system)"),
    "menu.theme": ("界面风格", "Interface Style"),
    "menu.theme_switched": ("界面风格已切换：{name}", "Interface style changed: {name}"),
    "theme.apple": ("Apple 风格", "Apple Style"),
    "theme.system": ("跟随系统", "Follow System"),
    "theme.macaron": ("马卡龙色", "Macaron"),
    "theme.morandi": ("莫兰迪色", "Morandi"),
    "theme.cyberpunk": ("赛博风", "Cyberpunk"),
    "theme.gta6": ("GTA6 风", "GTA6 Sunset"),
    "theme.pixel": ("像素风", "Pixel"),
    "menu.auto_send": ("自动发送（上屏后按回车）", "Auto-send (press Enter after pasting)"),
    "menu.autostart": (
        "开机自启动（启动文件夹快捷方式）",
        "Launch at Startup (Startup folder shortcut)",
    ),
    "menu.shortcut": ("创建桌面快捷方式", "Create Desktop Shortcut"),
    "menu.ui_lang": ("界面语言", "Interface Language"),
    "menu.ui_lang_auto": ("跟随系统", "Follow System"),
    "menu.ui_lang_zh": ("简体中文", "简体中文"),
    "menu.ui_lang_en": ("English", "English"),
    "menu.ui_lang_switched": (
        "界面语言已切换为简体中文",
        "Interface language switched to English",
    ),
    "menu.hotkeys": ("快捷键设置…", "Hotkey Settings…"),
    "menu.speech_settings": ("语音输入设置…", "Speech Input Settings…"),
    "menu.history": ("历史记录…", "History…"),
    "menu.help": ("使用帮助", "Help"),
    "menu.config": ("打开配置文件", "Open config.json"),
    "menu.about": ("关于 DeltosInput", "About DeltosInput"),
    "menu.quit": ("退出", "Quit"),
    "tip.autostart": (
        "开机自启动（启动文件夹快捷方式，不写注册表）",
        "Launch at startup via a Startup folder shortcut (no registry entries)",
    ),
    "tip.shortcut": (
        "在桌面创建快捷方式（名称 / 图标可在 config.json 的 shortcut 段自定义）",
        'Create a desktop shortcut (customize name / icon in the "shortcut" section of config.json)',
    ),
    # ---- 托盘 / 通知 -------------------------------------------------------
    "tray.tooltip": (
        "DeltosInput（{float_key} 浮窗 / {select_key} 即时翻译 / {voice_key} 语音）",
        "DeltosInput ({float_key} window / {select_key} instant translate / {voice_key} voice)",
    ),
    "notify.started": (
        "DeltosInput已启动：{float_key} 唤起浮窗，{select_key} 开关即时翻译，{voice_key} 语音输入",
        "DeltosInput is running: {float_key} opens the floating window, {select_key} toggles instant translation, {voice_key} starts voice input",
    ),
    "notify.hotkey_fallback": (
        "{primary} 已被其他程序占用，已自动改用 {actual}",
        "{primary} is occupied by another program; switched to {actual}",
    ),
    "notify.hotkey_failed": (
        "热键 {primary} 注册失败：{error}",
        "Failed to register hotkey {primary}: {error}",
    ),
    # ---- 开机自启动 --------------------------------------------------------
    "autostart.fail_title": ("开机自启动", "Launch at Startup"),
    "autostart.fail_msg": (
        "设置开机自启动失败：无法在启动文件夹创建或删除快捷方式，请检查「{path}」目录的写入权限。",
        'Could not update launch-at-startup: failed to create or remove the shortcut in the Startup folder. Please check write permission for "{path}".',
    ),
    # ---- 桌面快捷方式 ------------------------------------------------------
    "shortcut.desc": (
        "DeltosInput - 边写边译 / 即时翻译",
        "DeltosInput - write & translate / instant translation",
    ),
    "shortcut.failed": ("创建桌面快捷方式失败：{error}", "Failed to create desktop shortcut: {error}"),
    "shortcut.created": ("已创建桌面快捷方式：{name}", "Desktop shortcut created: {name}"),
    "shortcut.err_no_target": ("缺少快捷方式目标程序", "Shortcut target program is missing"),
    "shortcut.err_write": ("无法写入快捷方式：{lnk}", "Could not write shortcut: {lnk}"),
    # ---- 快捷键设置对话框 --------------------------------------------------
    "hotkey.title": ("快捷键设置", "Hotkey Settings"),
    "hotkey.desc": (
        "点击按键框后按下新的组合键；录制中按 Esc 取消。",
        "Click a key box and press the new shortcut; press Esc to cancel while recording.",
    ),
    "hotkey.float": ("边写边译浮窗", "Floating window"),
    "hotkey.select": ("即时翻译开关", "Instant translate toggle"),
    "hotkey.voice": ("语音输入", "Voice input"),
    "hotkey.recording": ("请按下快捷键…", "Press shortcut…"),
    "hotkey.rules": (
        "单键仅支持 F1–F24；字母、数字等普通按键需搭配 Ctrl / Alt / Shift / Win。",
        "Single keys are limited to F1–F24; letters, digits and other regular keys must be combined with Ctrl / Alt / Shift / Win.",
    ),
    "hotkey.reset": ("恢复默认", "Reset to Defaults"),
    "hotkey.cancel": ("取消", "Cancel"),
    "hotkey.save": ("保存", "Save"),
    "hotkey.err_modifier": (
        "字母、数字等普通按键需要搭配 Ctrl / Alt / Shift / Win 使用",
        "Letters, digits and other regular keys need Ctrl / Alt / Shift / Win",
    ),
    "hotkey.err_same": (
        "不同功能不能使用同一个快捷键",
        "Different actions cannot share the same shortcut",
    ),
    "hotkey.err_occupied": (
        "快捷键 {key} 无法注册（可能已被其他程序占用），未保存修改",
        "Could not register {key} (likely already in use by another program); changes were not saved",
    ),
    "hotkey.err_invalid": ("无法识别的快捷键：{key}", "Unrecognized shortcut: {key}"),
    "hotkey.saved": (
        "快捷键已更新：{float_key} 浮窗 / {select_key} 即时翻译 / {voice_key} 语音",
        "Hotkeys updated: {float_key} floating window / {select_key} instant translate / {voice_key} voice input",
    ),
    # ---- 历史记录对话框 ----------------------------------------------------
    "history.title": ("翻译历史记录", "Translation History"),
    "history.desc": (
        "以前翻译过的文本会自动保存在这里（最多 100 条）。单击任意记录可直接填入输入窗口并翻译，双击或点「填入原文」也会填入并关闭。",
        "Texts you have translated are saved here automatically (up to 100). Click any entry to load it into the input window and translate it right away; double-click or click “Use Original” to load and close.",
    ),
    "history.search_placeholder": ("搜索原文或译文…", "Search source or translation…"),
    "history.empty": ("暂无历史记录", "No history yet"),
    "history.count": ("共 {n} 条记录", "{n} entries"),
    "history.use_source": ("填入原文", "Use Original"),
    "history.copy_translation": ("复制译文", "Copy Translation"),
    "history.copied": ("已复制译文", "Copied"),
    "history.delete": ("删除", "Delete"),
    "history.clear_all": ("清空全部", "Clear All"),
    "history.close": ("关闭", "Close"),
    # ---- Emoji 表情面板 ----------------------------------------------------
    "emoji.title": ("Emoji", "Emoji"),
    "emoji.cat.smileys": ("笑脸", "Smileys"),
    "emoji.cat.gestures": ("手势", "Gestures"),
    "emoji.cat.hearts": ("爱心与庆祝", "Hearts & celebration"),
    "emoji.cat.symbols": ("符号与日常", "Symbols & everyday"),
    # ---- 语音输入 ----------------------------------------------------------
    "voice.engine.openai": ("OpenAI 语音", "OpenAI Speech"),
    "voice.engine.local": ("本地语音（离线 Whisper）", "Local Speech (offline Whisper)"),
    "voice.status.recording": (
        "● 聆听中 · 剩余 {remaining}（最长 {max}）— 再按 {key} 或点麦克风结束",
        "● Listening · {remaining} left (max {max}) — press {key} or click the mic to stop",
    ),
    "voice.hint": (
        "再按 {key} 或点麦克风结束并识别 · Esc 取消",
        "Press {key} or click the mic to stop & recognize · Esc cancels",
    ),
    "voice.countdown.tip": (
        "剩余录音时间 {remaining}（最长 {max}）",
        "Time remaining {remaining} (max {max})",
    ),
    "voice.status.recognizing": ("语音识别中…", "Recognizing speech…"),
    "voice.err.not_configured": (
        "尚未配置语音识别引擎：点麦克风可一键下载本地语音模型（离线、免费），或在菜单「语音输入设置…」中配置云端引擎",
        "No speech engine configured: click the mic to download the local speech model (offline, free), or set up a cloud engine in “Speech Input Settings…”",
    ),
    "voice.err.device": (
        "无法打开麦克风（错误码 {code}），请检查录音设备",
        "Could not open the microphone (error {code}) — check your recording device",
    ),
    "voice.err.no_device_platform": (
        "当前系统不支持录音",
        "Audio recording is not supported on this system",
    ),
    "voice.err.no_audio": (
        "没有录到声音，请检查麦克风后重试",
        "No audio captured — check your microphone and try again",
    ),
    "voice.err.empty": (
        "未识别到语音内容，请重试",
        "No speech recognized — please try again",
    ),
    "voice.err.unavailable": ("语音引擎不可用", "Speech engine is not available"),
    "voice.err.timeout": ("语音识别超时", "Speech recognition timed out"),
    "voice.err.request": ("语音识别请求失败", "Speech recognition request failed"),
    "voice.err.http": ("语音识别失败（HTTP {status}）", "Speech recognition failed (HTTP {status})"),
    # ---- 本地离线语音：错误 / 状态 ------------------------------------------
    "voice.local.err_not_ready": (
        "本地语音模型尚未安装，请先在「语音输入设置…」中下载（约 {size}）",
        "The local speech model is not installed yet — download it (about {size}) in Speech Input Settings",
    ),
    "voice.local.err_load": (
        "本地语音运行时加载失败：{error}",
        "Failed to load the local speech runtime: {error}",
    ),
    "voice.local.err_checksum": (
        "文件校验失败（SHA256 不匹配）：{file}，请重试下载",
        "Checksum mismatch (SHA256) for {file} — please download again",
    ),
    "voice.local.err_download": (
        "下载失败：{error}",
        "Download failed: {error}",
    ),
    "voice.local.err_layout": (
        "运行时分发包内容异常，请重试下载",
        "Unexpected contents in the runtime package — please download again",
    ),
    # ---- 首次使用引导（一键下载本地语音） ----------------------------------
    "voice.setup.title": ("启用语音输入", "Enable Voice Input"),
    "voice.setup.desc": (
        "当前是轻量安装包，未内置语音模型。点「一键下载并启用」会自动下载本地语音运行时、多语言 Whisper small 量化识别模型与离线朗读模型（约 {size}），完成后即可离线语音输入与朗读——免费、无需 API Key、录音不离开本机。\n"
        "也可以改用云端 / 自建语音引擎（OpenAI、Groq、SiliconFlow、本机 whisper 服务等），在「语音设置」中配置。",
        "This lightweight package does not include speech models. Click “Download & Enable” to fetch the local speech runtime, the multilingual Whisper small quantized model and the offline read-aloud model (about {size}). After that, voice input and read-aloud work offline — free, no API key, and your audio never leaves this PC.\n"
        "You can also use a cloud or self-hosted speech engine (OpenAI, Groq, SiliconFlow, a local whisper server…) in Speech Settings.",
    ),
    "voice.setup.mic_ok": (
        "已检测到 {count} 个录音设备：{names}",
        "Detected {count} recording device(s): {names}",
    ),
    "voice.setup.mic_none": (
        "未检测到麦克风：请插入麦克风，并在系统「声音设置」中确认输入设备已启用",
        "No microphone detected — plug one in and make sure it is enabled in Windows Sound settings",
    ),
    "voice.setup.mic_recheck": ("重新检测", "Check Again"),
    "voice.setup.dir": ("模型保存位置：{dir}", "Models folder: {dir}"),
    "voice.setup.download": ("一键下载并启用（约 {size}）", "Download & Enable (about {size})"),
    "voice.setup.downloading": (
        "正在下载 {file}… {done} / {total}（{speed}/s）",
        "Downloading {file}… {done} / {total} ({speed}/s)",
    ),
    "voice.setup.extract": ("正在解压模型文件…", "Extracting model files…"),
    "voice.setup.done": (
        "本地语音已就绪，可以开始语音输入了",
        "Local speech is ready — you can start voice input now",
    ),
    "voice.setup.cancelled": (
        "已取消下载，已下载的部分会保留，下次可继续",
        "Download cancelled — partial data is kept so you can resume next time",
    ),
    "voice.setup.skip": ("暂不启用", "Not Now"),
    "voice.setup.settings": ("语音设置…", "Speech Settings…"),
    "voice.setup.open_dir": ("打开模型文件夹", "Open Models Folder"),
    "voice.setup.cancel": ("取消下载", "Cancel Download"),
    "voice.setup.finish": ("完成", "Done"),
    "voice.setup.err_mkdir": ("无法创建模型目录：{error}", "Could not create the models folder: {error}"),
    "voice.mic.err_title": ("无法打开麦克风", "Could not open the microphone"),
    "voice.mic.err_guide": (
        "请检查：\n1. 麦克风已插入并被系统识别（Windows 设置 → 系统 → 声音 → 输入）；\n2. 设置 → 隐私和安全性 → 麦克风 中已允许桌面应用访问麦克风；\n3. 麦克风未被其他程序独占占用。\n\n错误详情：{error}",
        "Please check://n1. A microphone is plugged in and recognized (Windows Settings → System → Sound → Input);\n2. Settings → Privacy & security → Microphone allows desktop apps to access the microphone;\n3. The microphone is not exclusively used by another app.\n\nDetails: {error}",
    ),
    "voice.mic.open_settings": ("打开语音设置…", "Open Speech Settings…"),
    "voice.mic.dismiss": ("知道了", "OK"),
    # ---- 语音输入设置对话框 ------------------------------------------------
    "voice.settings.title": ("语音输入设置", "Speech Input Settings"),
    "voice.settings.desc": (
        "选择语音识别引擎、管理本地离线模型，并检查麦克风。保存后立即生效。",
        "Choose the speech engine, manage the local offline model, and check your microphone. Changes apply as soon as you save.",
    ),
    "voice.settings.mic_section": ("麦克风", "Microphone"),
    "voice.settings.local_section": (
        "本地离线语音（Whisper small 多语言量化模型 + 离线朗读，免 API Key）",
        "Local offline speech (Whisper small multilingual quantized model + offline read-aloud, no API key)",
    ),
    "voice.settings.local_ready": (
        "已就绪 · sherpa-onnx {version} · 模型约 {size}",
        "Ready · sherpa-onnx {version} · model about {size}",
    ),
    "voice.settings.local_missing": (
        "未安装（首次下载约 {size}）",
        "Not installed (about {size} to download)",
    ),
    "voice.settings.local_enable": ("启用本地语音引擎", "Enable the local speech engine"),
    "voice.settings.local_download": ("下载 / 重新安装", "Download / Reinstall"),
    "voice.settings.local_remove": ("删除模型", "Remove Model"),
    "voice.settings.local_removed": ("已删除本地语音模型", "Local speech model removed"),
    "voice.settings.local_remove_title": ("删除本地语音模型", "Remove Local Speech Model"),
    "voice.settings.local_remove_confirm": (
        "确定删除本地 Whisper 模型（约 {size}）吗？删除后需要重新下载才能使用本地语音。",
        "Remove the local Whisper model (about {size})? You will need to download it again to use local speech.",
    ),
    "voice.settings.engine_section": ("首选语音引擎", "Preferred Speech Engine"),
    "voice.settings.engine_auto": (
        "自动（本地优先，其次已配置的云端引擎）",
        "Auto (local first, then configured cloud engines)",
    ),
    "voice.settings.engine_note": (
        "本地模型就绪后，「自动」会优先使用本地离线识别；云端 / 自建引擎需填写 API Key 或指向本机服务。",
        "When the local model is ready, Auto prefers offline recognition. Cloud / self-hosted engines need an API key or a localhost URL.",
    ),
    "voice.settings.cloud_section": (
        "云端 / 自建引擎（OpenAI 兼容 /audio/transcriptions）",
        "Cloud / Self-hosted Engine (OpenAI-compatible /audio/transcriptions)",
    ),
    "voice.settings.field.base_url": ("接口地址 Base URL", "Base URL"),
    "voice.settings.field.api_key": ("API Key（本机服务可留空）", "API Key (empty for localhost)"),
    "voice.settings.field.model": ("模型 Model", "Model"),
    "voice.settings.field.language": ("识别语言（留空自动）", "Language hint (empty = auto)"),
    "voice.settings.field.max_seconds": ("最长录音秒数（5~300）", "Max recording seconds (5–300)"),
    "voice.settings.field.timeout": ("超时秒数（5~600）", "Timeout seconds (5–600)"),
    "voice.settings.err_seconds": (
        "最长录音秒数需为 5~300 的整数，超时需为 5~600 的数字",
        "Max recording seconds must be an integer from 5 to 300, and timeout a number from 5 to 600",
    ),
    "voice.settings.save": ("保存", "Save"),
    "voice.settings.cancel": ("取消", "Cancel"),
    "voice.settings.downloading": (
        "正在下载 {file}… {done} / {total}（{speed}/s）",
        "Downloading {file}… {done} / {total} ({speed}/s)",
    ),
    "voice.settings.extract": ("正在解压模型文件…", "Extracting model files…"),
    "voice.settings.done": ("本地语音已就绪", "Local speech is ready"),
    # ---- 翻译朗读（离线语音合成） ------------------------------------------
    "voice.tts.section": ("翻译朗读（离线语音合成）", "Read Aloud (offline text-to-speech)"),
    "voice.tts.enable": ("启用朗读", "Enable read-aloud"),
    "voice.tts.voice": ("朗读声音", "Read-aloud voice"),
    "voice.tts.voice_female": ("女声", "Female"),
    "voice.tts.voice_male": ("男声", "Male"),
    "voice.tts.ready": (
        "朗读模型已就绪（{model}，中英文多声线）",
        "Read-aloud model ready ({model}, multi-voice Chinese & English)",
    ),
    "voice.tts.missing": (
        "朗读模型未安装：下载后即可朗读单词与译文（约 {size}）",
        "Read-aloud model not installed: download it to read words and translations aloud (about {size})",
    ),
    "voice.tts.err_not_ready": (
        "朗读模型尚未安装，请先在「语音输入设置…」中下载",
        "The read-aloud model is not installed yet — download it in “Speech Input Settings…”",
    ),
    "voice.tts.err_empty": ("没有可朗读的文本", "Nothing to read aloud"),
    "voice.tts.err_lang": (
        "当前语言暂不支持离线朗读（支持中文 / 英文）",
        "Offline read-aloud does not support this language yet (Chinese / English only)",
    ),
    "voice.tts.err_failed": ("朗读失败：{error}", "Read aloud failed: {error}"),
    # ---- 帮助 / 关于 / 配置 ------------------------------------------------
    "help.title": ("使用帮助", "Help"),
    "help.body": (
        "<b>快捷键</b><br>"
        "{float_key}&nbsp;&nbsp;显示 / 隐藏浮窗<br>"
        "{select_key}&nbsp;&nbsp;打开 / 关闭即时翻译（屏幕中央会提示已打开 / 已关闭）<br>"
        "{voice_key}&nbsp;&nbsp;语音输入（再按一次结束并识别，自动翻译并发送）<br><br>"
        "<b>即时翻译</b><br>"
        "开启后：鼠标在单词上停留片刻，旁边立即弹出译文、音标与朗读按钮；用鼠标划选一段文字后松开，立即弹出译文与朗读按钮。<br>"
        "弹窗上的小喇叭图标可朗读单词 / 原文，旁边的「女声 / 男声」按钮可切换朗读声音；朗读使用本地离线语音合成模型。<br><br>"
        "<b>浮窗内</b><br>"
        "Enter&nbsp;&nbsp;上屏并发送<br>"
        "Ctrl+Enter&nbsp;&nbsp;仅上屏<br>"
        "Shift+Enter&nbsp;&nbsp;换行<br>"
        "Esc&nbsp;&nbsp;取消并隐藏<br>"
        "点击标题栏「简体中文 ⇄ English」&nbsp;&nbsp;交换源语言/目标语言<br>"
        "标题栏图标（悬停显示作用）：地球 选语言 · 笑脸 插入 Emoji · 麦克风 语音输入（录音时旁边显示剩余时间倒计时） · 退格 清空输入 · 撤销箭头 恢复最近 10 条文本 · 图钉 钉住（置顶并锁定位置，不能再拖动/缩放） · 箭头 收起/展开 · 时钟 历史记录 · ☰ 菜单 · ✕ 关闭<br>"
        "「清空」「恢复」&nbsp;&nbsp;清空后点「恢复」可找回刚才的文本；连续点「恢复」按输入顺序在最近 10 条文本之间循环，更早的记录请到「历史记录」查看<br>"
        "菜单「历史记录…」&nbsp;&nbsp;查看以前翻译过的文本，单击任意记录直接填入输入窗口并翻译（双击或点「填入原文」同样填入并关闭）<br>"
        "菜单「快捷键设置…」&nbsp;&nbsp;录制并修改浮窗 / 即时翻译 / 语音热键（即时生效）<br>"
        "拖动窗口边框 / 四角&nbsp;&nbsp;调整大小（钉住后锁定位置与大小）；输入变多窗口自动增高，删减自动回落<br><br>"
        "<b>免费引擎</b><br>"
        "腾讯混元 → 彩云小译 → Mozhi（Yandex）→ MyMemory → Google，自动模式按此顺序回退，前一个失败自动换下一个。<br>"
        "腾讯混元使用腾讯翻译君网页端匿名接口（无需 API Key，约 0.8 秒返回，支持除孟加拉语外的全部语言）；彩云免费 token 短时限流（约 1 分钟），此时会自动回退下一个引擎。<br>"
        "可选付费：OpenAI 兼容（在 config.json 填 base_url / api_key / model 后启用）。<br><br>"
        "<b>语音输入</b><br>"
        "按 {voice_key} 开始录音（标题栏麦克风高亮并显示剩余时间倒计时，状态栏同步显示），再按一次或点麦克风结束并识别，识别文本填入输入框后自动翻译（输入框已有文字时追加在后面）；开启「自动发送」时译文会直接上屏并回车。<br>"
        "最长录音时长由语音引擎的 max_seconds 决定；语音引擎在 config.json → speech 配置（OpenAI 兼容 /audio/transcriptions，或自定义第三方语音引擎）。<br>"
        "朗读（即时翻译弹窗的小喇叭）使用本地离线语音合成模型（Kokoro 多语言，支持中英文），可在「语音输入设置…」中切换女声 / 男声。<br><br>"
        "<b>绿色软件</b><br>"
        "不写注册表，配置写在程序同目录的 config.json，整个目录拷走即可在另一台电脑使用。<br>"
        "「开机自启动」= 在系统「启动」文件夹创建快捷方式（不写注册表），取消勾选即删除该快捷方式。<br>"
        "「创建桌面快捷方式」= 在桌面创建快捷方式；名称 / 图标可在 config.json 的 shortcut 段自定义。",
        "<b>Shortcuts</b><br>"
        "{float_key}&nbsp;&nbsp;Show / hide the floating window<br>"
        "{select_key}&nbsp;&nbsp;Turn instant translation on / off (a toast appears in the centre of the screen)<br>"
        "{voice_key}&nbsp;&nbsp;Voice input (press again to stop & recognize; translates and sends automatically)<br><br>"
        "<b>Instant translation</b><br>"
        "When on: rest the mouse on a word and a popup appears next to the cursor with its translation, phonetic and a read-aloud button; drag-select a piece of text and release the mouse button to see the translation and read-aloud button right away.<br>"
        "The speaker icon reads the word / source text aloud; the Female / Male button switches the voice. Read-aloud uses the local offline text-to-speech model.<br><br>"
        "<b>In the floating window</b><br>"
        "Enter&nbsp;&nbsp;Paste translation and send<br>"
        "Ctrl+Enter&nbsp;&nbsp;Paste only<br>"
        "Shift+Enter&nbsp;&nbsp;New line<br>"
        "Esc&nbsp;&nbsp;Cancel and hide<br>"
        'Click the "Chinese (Simplified) ⇄ English" badge in the title bar&nbsp;&nbsp;Swap source / target language<br>'
        "Title-bar icons (hover to see what they do): globe = languages · smiley = insert emoji · mic = voice input (a countdown badge next to it shows the time left while recording) · backspace = clear input · undo arrow = restore the last 10 texts · pin = pin (always on top, locks position — dragging / resizing disabled) · chevron = collapse / expand · clock = history · ☰ = menu · ✕ = close<br>"
        "“Clear” / “Restore”&nbsp;&nbsp;Clear wipes the input; click Restore to get the text back. Keep clicking Restore to cycle through the last 10 texts in input order; older texts live in History<br>"
        'Menu "History…"&nbsp;&nbsp;Browse texts you translated before; click any entry to load it into the input window and translate it right away (double-click or click "Use Original" to load and close)<br>'
        'Menu "Hotkey Settings…"&nbsp;&nbsp;Record and change the floating-window / instant-translate / voice hotkeys (applied instantly)<br>'
        "Drag the window border / corners&nbsp;&nbsp;Resize (pinning locks position and size); the window grows as you type more lines and shrinks back when you delete<br><br>"
        "<b>Free engines</b><br>"
        "Tencent Hunyuan → Caiyun → Mozhi (Yandex) → MyMemory → Google: Auto mode falls back in this order, moving to the next engine when one fails.<br>"
        "Tencent Hunyuan uses the Tencent Translate web anonymous endpoint (no API key, about 0.8s, supports every language except Bengali); the free Caiyun token is rate-limited for short periods (about 1 minute), and DeltosInput then falls back to the next engine automatically.<br>"
        "Optional paid engine: OpenAI-compatible (fill base_url / api_key / model in config.json to enable).<br><br>"
        "<b>Voice input</b><br>"
        "Press {voice_key} to start recording (the mic in the title bar lights up with a countdown of the time left, mirrored in the status bar), press it again or click the mic to stop and recognize; the recognized text fills the input box and is translated automatically (appended after any text already typed), and when Auto-send is on the translation is pasted and sent with Enter.<br>"
        "The maximum recording length is set by the speech engine's max_seconds; configure speech engines under \"speech\" in config.json (OpenAI-compatible /audio/transcriptions, or custom third-party speech engines).<br>"
        "Read-aloud (the speaker button in the instant-translation popup) uses the local offline text-to-speech model (Kokoro multi-language, Chinese & English); switch between female / male in “Speech Input Settings…”.<br><br>"
        "<b>Portable app</b><br>"
        "No registry entries; settings live in config.json next to the program — copy the whole folder to use it on another PC.<br>"
        '"Launch at Startup" creates a shortcut in the Windows Startup folder (no registry); uncheck it to remove the shortcut.<br>'
        '"Create Desktop Shortcut" creates a desktop shortcut; customize its name / icon in the "shortcut" section of config.json.',
    ),
    "config.open_title": ("打开配置文件", "Open config.json"),
    "config.open_failed": ("无法打开配置文件：{error}", "Could not open config.json: {error}"),
    "about.title": ("关于 {app}", "About {app}"),
    "about.headline": ("{app} 输入法 v{version}", "{app} Input v{version}"),
    "about.body": (
        "边写边译 · 即时翻译 · 多引擎\n"
        "当前引擎：{engine}\n"
        "翻译方向：{source} → {target}\n"
        "热键：{float_key} 浮窗 / {select_key} 即时翻译 / {voice_key} 语音\n"
        "绿色软件：不写注册表，配置在程序同目录 config.json",
        "Write & translate · instant translation · multi-engine\n"
        "Current engine: {engine}\n"
        "Direction: {source} → {target}\n"
        "Hotkeys: {float_key} floating window / {select_key} instant translate / {voice_key} voice input\n"
        "Portable: no registry entries; settings live in config.json next to the program",
    ),
    # ---- 即时翻译弹窗 ------------------------------------------------------
    "instant.no_text": ("未检测到选中的文本", "No selected text detected"),
    "instant.failed": ("翻译失败：{error}", "Translation failed: {error}"),
    "instant.footer": (
        "{engine} · {seconds:.1f}s · {seconds_left} 秒后自动关闭",
        "{engine} · {seconds:.1f}s · closes in {seconds_left}s",
    ),
    "popup.title": ("即时翻译", "Instant Translation"),
    "popup.source": ("原文：{text}", "Source: {text}"),
    "popup.speak": ("朗读", "Read aloud"),
    "popup.speak_tip": ("朗读（{voice}）", "Read aloud ({voice})"),
    "popup.voice_female": ("女声", "Female"),
    "popup.voice_male": ("男声", "Male"),
    "popup.voice_tip": ("切换朗读声音：女声 / 男声", "Switch read-aloud voice: female / male"),
    "popup.pin_tip": ("固定窗口（固定后可拖动到任意位置）", "Pin window (drag it anywhere)"),
    "popup.unpin_tip": ("取消固定（恢复自动关闭）", "Unpin (resume auto-close)"),
    "popup.close_tip": ("关闭", "Close"),
    "popup.pinned_footer": ("已固定 · 可拖动到任意位置", "Pinned · drag anywhere"),
    # ---- 词典 / 屏幕中央提示 ----------------------------------------------
    "dict.source": ("有道词典", "Youdao Dictionary"),
    "toast.feature_on": ("{name}已打开", "{name} is on"),
    "toast.feature_off": ("{name}已关闭", "{name} is off"),
    "toast.voice": ("朗读声音：{voice}", "Read-aloud voice: {voice}"),
    "feature.instant": ("即时翻译", "Instant translation"),
    "feature.auto_send": ("自动发送", "Auto-send"),
    # ---- 浮窗 --------------------------------------------------------------
    "float.placeholder.zh_to_en": (
        "输入中文，右侧显示英文…",
        "Type Chinese → English on the right",
    ),
    "float.placeholder.zh_to_other": (
        "输入中文，右侧显示译文…",
        "Type Chinese → translation on right",
    ),
    "float.placeholder.en_to_zh": (
        "输入英文，右侧显示中文…",
        "Type English → Chinese on the right",
    ),
    "float.placeholder.generic": (
        "输入文本，右侧显示译文…",
        "Type here → translation on the right",
    ),
    "float.placeholder.preview": ("译文将在这里实时出现", "Translation appears here in real time"),
    "float.tip.badge": ("交换源语言 / 目标语言", "Swap source / target language"),
    "float.tip.lang": ("选择语言", "Choose languages"),
    "float.tip.engine": ("翻译引擎", "Translation engine"),
    "float.tip.menu": ("菜单", "Menu"),
    "float.tip.pin": ("钉住（置顶并锁定位置）", "Pin (always on top, lock position)"),
    "float.tip.pinned": ("取消钉住（已置顶并锁定位置）", "Unpin (pinned on top, position locked)"),
    "float.tip.collapse": ("收起为标题栏", "Collapse to title bar"),
    "float.tip.expand": ("展开输入区", "Expand input area"),
    "float.tip.close": ("关闭（Esc）", "Close (Esc)"),
    "float.tip.history": ("历史记录", "History"),
    "float.tip.emoji": ("插入 Emoji 表情", "Insert emoji"),
    "float.tip.voice": ("语音输入（{key}）", "Voice input ({key})"),
    "float.tip.voice_stop": ("结束录音并识别（{key}）", "Stop & recognize ({key})"),
    "float.tip.clear": ("清空输入", "Clear input"),
    "float.tip.restore": ("恢复上一次文本（最多 10 次）", "Restore previous text (up to 10)"),
    "float.tip.restore_count": (
        "恢复上一次文本（可恢复 {n} 条，最多 10 条）",
        "Restore previous text ({n} available, up to 10)",
    ),
    "float.tip.restore_empty": ("恢复（暂无可恢复的文本）", "Restore (nothing to restore)"),
    "float.hint": (
        "Enter 上屏并发送 · Ctrl+Enter 仅上屏 · Shift+Enter 换行 · Esc 取消",
        "Enter paste & send · Ctrl+Enter paste only · Shift+Enter newline · Esc cancel",
    ),
    "float.status.ready": ("就绪", "Ready"),
    "float.status.hint": (
        "提示：在下方输入{lang}，译文会实时出现在右侧",
        "Tip: type {lang} below — the translation appears on the right in real time",
    ),
    "float.status.same_lang": (
        "目标语言与源语言相同",
        "Target language is the same as the source language",
    ),
    "float.status.translating": ("翻译中…", "Translating…"),
    "float.status.translating_wait": ("翻译中，请稍候…", "Translating, please wait…"),
    "float.status.failed": ("翻译失败：{error}", "Translation failed: {error}"),
    "float.status.cleared": (
        "已清空 · 点「恢复」可找回刚才的文本",
        "Cleared · click Restore to get it back",
    ),
    "float.status.restored": ("已恢复上一次文本", "Restored previous text"),
    "float.status.restore_empty": (
        "没有可恢复的文本（更早的记录请到「历史记录」查看）",
        "Nothing to restore (see History for older texts)",
    ),
    "float.engine.auto_short": ("自动", "Auto"),
    # ---- 引擎显示名 --------------------------------------------------------
    "engine.label.auto": ("自动（智能回退）", "Auto (smart fallback)"),
    "engine.label.caiyun": ("彩云小译", "Caiyun"),
    "engine.label.hunyuan": ("腾讯混元", "Tencent Hunyuan"),
    "engine.label.mymemory": ("MyMemory", "MyMemory"),
    "engine.label.google": ("Google", "Google"),
    "engine.label.mozhi": ("Mozhi（Yandex）", "Mozhi (Yandex)"),
    "engine.label.openai": ("OpenAI 兼容", "OpenAI-compatible"),
    # ---- 引擎错误消息 ------------------------------------------------------
    "engine.caiyun.err_request": ("彩云小译请求失败", "Caiyun request failed"),
    "engine.caiyun.err_parse": ("彩云小译响应无法解析", "Could not parse Caiyun response"),
    "engine.caiyun.rate_limited": (
        "彩云小译：请求被限流，请稍后再试",
        "Caiyun: rate limited, please try again later",
    ),
    "engine.caiyun.bad_format": (
        "彩云小译响应格式异常",
        "Caiyun returned an unexpected response format",
    ),
    "engine.caiyun.unsupported": (
        "彩云小译不支持该语言方向（{pair}）",
        "Caiyun does not support this language pair ({pair})",
    ),
    "engine.caiyun.rc": ("彩云小译返回 rc={rc}", "Caiyun returned rc={rc}"),
    "engine.caiyun.empty": ("彩云小译未返回译文", "Caiyun returned no translation"),
    "engine.hunyuan.err_request": ("腾讯混元请求失败", "Tencent Hunyuan request failed"),
    "engine.hunyuan.err_parse": (
        "腾讯混元响应无法解析",
        "Could not parse Tencent Hunyuan response",
    ),
    "engine.hunyuan.bad_response": (
        "腾讯混元响应格式异常",
        "Tencent Hunyuan returned an unexpected response",
    ),
    "engine.hunyuan.login_failed": (
        "腾讯混元匿名登录失败",
        "Tencent Hunyuan anonymous login failed",
    ),
    "engine.hunyuan.empty": ("腾讯混元未返回译文", "Tencent Hunyuan returned no translation"),
    "engine.mymemory.err_request": ("MyMemory 请求失败", "MyMemory request failed"),
    "engine.mymemory.err_parse": (
        "MyMemory 响应无法解析",
        "Could not parse MyMemory response",
    ),
    "engine.mymemory.bad_format": (
        "MyMemory 响应格式异常",
        "MyMemory returned an unexpected response format",
    ),
    "engine.mymemory.status": (
        "MyMemory 返回状态 {code}{detail}",
        "MyMemory returned status {code}{detail}",
    ),
    "engine.mymemory.quota": ("MyMemory 配额已用尽", "MyMemory quota exhausted"),
    "engine.mymemory.empty": ("MyMemory 未返回译文", "MyMemory returned no translation"),
    "engine.mymemory.warning": ("MyMemory 返回警告: {text}", "MyMemory warning: {text}"),
    "engine.google.err_request": ("Google 请求失败", "Google request failed"),
    "engine.google.err_parse": ("Google 响应无法解析", "Could not parse Google response"),
    "engine.google.bad_format": (
        "Google 响应格式异常",
        "Google returned an unexpected response format",
    ),
    "engine.google.bad_structure": (
        "Google 响应结构异常",
        "Google returned an unexpected response structure",
    ),
    "engine.google.empty": ("Google 未返回译文", "Google returned no translation"),
    "engine.mozhi.err_request": ("Mozhi 请求失败", "Mozhi request failed"),
    "engine.mozhi.err_parse": ("Mozhi 响应无法解析", "Could not parse Mozhi response"),
    "engine.mozhi.bad_response": (
        "Mozhi 响应格式异常",
        "Mozhi returned an unexpected response",
    ),
    "engine.mozhi.empty": ("Mozhi 未返回译文", "Mozhi returned no translation"),
    "engine.openai.err_request": (
        "OpenAI 兼容请求失败",
        "OpenAI-compatible request failed",
    ),
    "engine.openai.err_parse": (
        "OpenAI 兼容响应无法解析",
        "Could not parse OpenAI-compatible response",
    ),
    "engine.openai.not_configured": (
        "OpenAI 兼容引擎尚未配置",
        "OpenAI-compatible engine is not configured",
    ),
    "engine.openai.missing_field": (
        "OpenAI 兼容响应缺少 choices[0].message.content",
        "OpenAI-compatible response is missing choices[0].message.content",
    ),
    "engine.custom.not_configured": (
        "自定义引擎「{name}」配置不完整（缺少 url 或 model）",
        'Custom engine "{name}" is not configured (missing url or model)',
    ),
    "engine.custom.unsupported": (
        "{name} 不支持该语言方向（{pair}）",
        "{name} does not support this language pair ({pair})",
    ),
    "engine.custom.err_request": ("{name} 请求失败", "{name} request failed"),
    "engine.custom.err_parse": ("{name} 响应无法解析", "{name} response could not be parsed"),
    "engine.custom.bad_response": (
        "{name} 响应格式异常或缺少译文",
        "{name} returned an unexpected response or no translation",
    ),
    "engine.custom.empty": ("{name} 返回了空译文", "{name} returned an empty translation"),
    "engine.openai.empty": (
        "OpenAI 兼容未返回译文",
        "OpenAI-compatible engine returned no translation",
    ),
    "engine.fallback.no_engine_for_pair": (
        "没有支持 {pair} 的可用引擎",
        "No available engine supports {pair}",
    ),
    "engine.fallback.empty_result": ("{label}: 返回空结果", "{label}: empty result"),
    "engine.fallback.sep": ("；", "; "),
    "engine.fallback.none": ("没有可用的翻译引擎", "No translation engine available"),
    # ---- 自定义翻译引擎对话框 ----------------------------------------------
    "float.engine.custom_item": ("＋ 自定义翻译引擎…", "＋ Custom translation engine…"),
    "engine.custom.title": ("自定义翻译引擎", "Custom Translation Engines"),
    "engine.custom.desc": (
        "接入任意 OpenAI 兼容接口（OpenAI / Gemini / Groq / Ollama 等）、DeepL、"
        "LibreTranslate 或通用 HTTP 翻译接口。配置保存在 config.json 的 custom_engines 中，"
        "保存后立即出现在引擎列表里。",
        "Connect any OpenAI-compatible API (OpenAI, Gemini, Groq, Ollama…), DeepL, "
        "LibreTranslate or a generic HTTP translation endpoint. Saved to custom_engines "
        "in config.json and available in the engine list right away.",
    ),
    "engine.custom.list_title": ("已添加的引擎", "Your engines"),
    "engine.custom.add": ("添加", "Add"),
    "engine.custom.duplicate": ("复制", "Duplicate"),
    "engine.custom.remove": ("删除", "Remove"),
    "engine.custom.template": ("从模板添加…", "Add from template…"),
    "engine.custom.template_placeholder": ("选择常见服务模板…", "Pick a service template…"),
    "engine.custom.template_note": ("模板会预填地址与参数，只需补上你的 API Key。", "Templates prefill the endpoint; just add your API key."),
    "engine.custom.field.key": ("唯一标识（key）", "Unique key"),
    "engine.custom.field.key_placeholder": ("例如 deepl_free", "e.g. deepl_free"),
    "engine.custom.field.name": ("显示名称", "Display name"),
    "engine.custom.field.name_placeholder": ("例如 DeepL Free", "e.g. DeepL Free"),
    "engine.custom.field.type": ("接口类型", "API type"),
    "engine.custom.field.url": ("服务地址（URL）", "Endpoint URL"),
    "engine.custom.field.url_placeholder": ("https://… 或 http://127.0.0.1:…", "https://… or http://127.0.0.1:…"),
    "engine.custom.field.api_key": ("API Key", "API Key"),
    "engine.custom.field.api_key_placeholder": ("留空表示无需密钥", "Leave empty if no key is required"),
    "engine.custom.field.model": ("模型", "Model"),
    "engine.custom.field.model_placeholder": ("例如 gpt-4o-mini / qwen2.5:7b", "e.g. gpt-4o-mini / qwen2.5:7b"),
    "engine.custom.field.timeout": ("超时（秒）", "Timeout (s)"),
    "engine.custom.field.lang_map": ("语言代码映射（JSON，可选）", "Language code map (JSON, optional)"),
    "engine.custom.field.lang_map_placeholder": ('例如 {"zh-CN": "zh", "fil": "tl"}', 'e.g. {"zh-CN": "zh", "fil": "tl"}'),
    "engine.custom.field.method": ("请求方法", "HTTP method"),
    "engine.custom.field.headers": ("请求头（JSON，可选）", "Headers (JSON, optional)"),
    "engine.custom.field.headers_placeholder": ('例如 {"Ocp-Apim-Subscription-Key": "{api_key}"}', 'e.g. {"Ocp-Apim-Subscription-Key": "{api_key}"}'),
    "engine.custom.field.body": ("请求体（JSON 模板）", "Request body (JSON template)"),
    "engine.custom.field.body_placeholder": ('例如 {"q": "{text}", "source": "{src}", "target": "{tgt}"}', 'e.g. {"q": "{text}", "source": "{src}", "target": "{tgt}"}'),
    "engine.custom.field.response_path": ("响应取值路径", "Response path"),
    "engine.custom.field.response_path_placeholder": ("例如 data.translations.0.translatedText", "e.g. data.translations.0.translatedText"),
    "engine.custom.type.libretranslate": ("LibreTranslate（开源 / 自建）", "LibreTranslate (open source / self-hosted)"),
    "engine.custom.type.deepl": ("DeepL 官方 API（Free / Pro）", "DeepL API (Free / Pro)"),
    "engine.custom.type.openai": ("OpenAI 兼容（/chat/completions）", "OpenAI-compatible (/chat/completions)"),
    "engine.custom.type.generic": ("通用 HTTP JSON 接口", "Generic HTTP JSON API"),
    "engine.custom.hint.libretranslate": (
        "LibreTranslate 是开源自建翻译服务：填实例地址（如 http://127.0.0.1:5000），"
        "公共实例可在设置里填 api_key。",
        "LibreTranslate is an open-source, self-hostable service: enter your instance URL "
        "(e.g. http://127.0.0.1:5000) and an API key if your instance requires one.",
    ),
    "engine.custom.hint.deepl": (
        "DeepL 免费版 API Key 以 :fx 结尾（每月 50 万字符免费）；服务地址留空会自动选择 Free / Pro 官方端点。",
        "DeepL API Free keys end with :fx (500k characters/month free); leave the URL empty "
        "to auto-select the Free or Pro endpoint.",
    ),
    "engine.custom.hint.openai": (
        "任何兼容 /chat/completions 的服务：OpenAI、Google Gemini（OpenAI 兼容端点）、Groq、"
        "OpenRouter、DeepSeek、本机 Ollama / LM Studio 等。",
        "Any /chat/completions-compatible service: OpenAI, Google Gemini (OpenAI-compatible "
        "endpoint), Groq, OpenRouter, DeepSeek, local Ollama / LM Studio and more.",
    ),
    "engine.custom.hint.generic": (
        "通用 HTTP JSON 接口：请求体与请求头支持 {text} {src} {tgt} {api_key} 占位符，"
        "响应取值路径用点号分隔（列表用数字下标，如 translations.0.text）。",
        "Generic HTTP JSON API: the body and headers support {text} {src} {tgt} {api_key} "
        "placeholders; the response path is dot-separated (use numeric indexes for lists, "
        "e.g. translations.0.text).",
    ),
    "engine.custom.test": ("测试连接", "Test connection"),
    "engine.custom.testing": ("正在测试…", "Testing…"),
    "engine.custom.test_ok": ("连接成功：{text}（{seconds:.1f}s）", "Works: {text} ({seconds:.1f}s)"),
    "engine.custom.test_fail": ("测试失败：{error}", "Test failed: {error}"),
    "engine.custom.save": ("保存", "Save"),
    "engine.custom.cancel": ("取消", "Cancel"),
    "engine.custom.list_empty": (
        "还没有自定义引擎。点「从模板添加…」或「添加」开始。",
        "No custom engines yet. Start with “Add from template…” or “Add”.",
    ),
    "engine.custom.err_key_format": (
        "key 必须以小写字母开头，只能包含小写字母、数字、下划线，长度 2–32 位。",
        "Key must start with a lowercase letter and contain only lowercase letters, digits and underscores (2–32 characters).",
    ),
    "engine.custom.err_key_builtin": ("key「{key}」是内置引擎，请换一个名字。", 'Key "{key}" is a built-in engine — please choose another one.'),
    "engine.custom.err_key_dup": ("key「{key}」重复，请保持唯一。", 'Duplicate key "{key}" — keys must be unique.'),
    "engine.custom.err_name": ("请填写显示名称。", "Please enter a display name."),
    "engine.custom.err_url": ("请填写服务地址（URL）。", "Please enter the endpoint URL."),
    "engine.custom.err_url_scheme": ("服务地址需以 http:// 或 https:// 开头。", "The URL must start with http:// or https://."),
    "engine.custom.err_model": ("OpenAI 兼容类型需要填写模型名称。", "OpenAI-compatible engines need a model name."),
    "engine.custom.err_timeout": ("超时需为 1–60 之间的数字。", "Timeout must be a number between 1 and 60."),
    "engine.custom.err_json": ("{field} 不是合法的 JSON：{error}", "{field} is not valid JSON: {error}"),
    "engine.custom.err_body_object": ("{field} 需为 JSON 对象。", "{field} must be a JSON object."),
    "engine.custom.err_template": ("请先在上方选择一个模板。", "Please pick a template above first."),
    "engine.custom.preset.deepl_free": (
        "DeepL 官方 API 免费版，每月 50 万字符免费；注册后在 DeepL 后台复制以 :fx 结尾的 Key 填入即可。",
        "Official DeepL API Free — 500k characters/month free. Paste the key ending in :fx from your DeepL account.",
    ),
    "engine.custom.preset.libretranslate": (
        "开源自建 LibreTranslate 实例（Docker 一行部署）；公共实例可在 URL 中填入并配 api_key。",
        "Self-hosted open-source LibreTranslate (one-line Docker deploy); you can also point to a public instance and add its API key.",
    ),
    "engine.custom.preset.ollama": (
        "本机 Ollama（完全离线）：先 ollama pull 一个模型，再把「模型」改成对应名称即可。",
        "Local Ollama (fully offline): run ollama pull <model> and set Model to the same name.",
    ),
    "engine.custom.preset.openai": (
        "OpenAI 官方接口，按用量计费；也可换 base_url 指向任意兼容服务。",
        "Official OpenAI API (pay as you go); change the URL to target any compatible service.",
    ),
    "engine.custom.preset.gemini": (
        "Google Gemini 的 OpenAI 兼容端点，有免费额度（Google AI Studio 申请 API Key）。",
        "Google Gemini's OpenAI-compatible endpoint with a free tier (get a key from Google AI Studio).",
    ),
    "engine.custom.preset.groq": (
        "Groq 高速推理，有免费额度（console.groq.com 申请 API Key）。",
        "Groq fast inference with a free tier (get a key at console.groq.com).",
    ),
    "engine.custom.preset.mistral": (
        "Mistral AI 的 OpenAI 兼容接口，有免费实验额度（console.mistral.ai 申请 Key）。",
        "Mistral AI's OpenAI-compatible API with a free experiment tier (get a key at console.mistral.ai).",
    ),
    "engine.custom.preset.openrouter": (
        "OpenRouter 聚合多家模型（部分 :free 模型免费），一个 Key 通用。",
        "OpenRouter aggregates many models (some :free models are free) with one key.",
    ),
    "engine.custom.preset.deepseek": (
        "DeepSeek 官方接口（OpenAI 兼容），中文质量好、价格低。",
        "Official DeepSeek API (OpenAI-compatible), strong Chinese quality at low cost.",
    ),
    "engine.custom.preset.azure": (
        "Microsoft Azure AI Translator 免费层 F0 每月 200 万字符；Key 与区域（Ocp-Apim-Subscription-Region）按 Azure 门户填写。",
        "Microsoft Azure AI Translator free tier F0 (2M characters/month); fill the key and region (Ocp-Apim-Subscription-Region) from the Azure portal.",
    ),
    "engine.custom.preset.google_cloud": (
        "Google Cloud Translation 基础版每月 50 万字符免费；在 Google Cloud Console 创建 API Key 后填入。",
        "Google Cloud Translation Basic offers 500k characters/month free; create an API key in Google Cloud Console.",
    ),
    # ---- 安装器（Tkinter 向导） --------------------------------------------
    "installer.title": ("DeltosInput 安装程序", "DeltosInput Setup"),
    "installer.subtitle": (
        "绿色安装：不写注册表 · 不装 Python · 解压即用",
        "Portable install: no registry entries · no Python needed · ready to use",
    ),
    "installer.dir_label": ("安装目录：", "Install folder:"),
    "installer.browse": ("浏览…", "Browse…"),
    "installer.dir_hint": (
        "将把 DeltosInput安装到该目录（约 {size}）。重复安装会覆盖程序文件，但保留已有 config.json。",
        "DeltosInput will be installed to this folder (about {size}). Reinstalling overwrites program files but keeps your existing config.json.",
    ),
    "installer.lnk_label": (
        "快捷方式名称（可自定义，默认 DeltosInput；桌面与开始菜单都用这个名字）：",
        "Shortcut name (customizable, default DeltosInput; used for both Desktop and Start Menu):",
    ),
    "installer.chk_shortcuts": (
        "创建桌面快捷方式与开始菜单快捷方式",
        "Create Desktop and Start Menu shortcuts",
    ),
    "installer.chk_launch": (
        "安装完成后立即启动 DeltosInput",
        "Launch DeltosInput after installation",
    ),
    "installer.status_ready": ("准备就绪，点击「开始安装」。", 'Ready — click "Install" to begin.'),
    "installer.btn_cancel": ("退出", "Exit"),
    "installer.btn_install": ("开始安装", "Install"),
    "installer.dlg_choose_dir": ("选择安装目录", "Choose install folder"),
    "installer.warn_dir_title": ("安装目录", "Install folder"),
    "installer.warn_dir_empty": ("请先填写安装目录。", "Please enter an install folder."),
    "installer.warn_dir_root": (
        "请不要直接安装到磁盘根目录，换一个子目录。",
        "Please do not install directly into a drive root — choose a subfolder.",
    ),
    "installer.fail_status": ("安装失败：{error}", "Installation failed: {error}"),
    "installer.fail_title": ("安装失败", "Installation Failed"),
    "installer.fail_msg": (
        "安装未能完成：\n{error}\n\n如果提示文件被占用，请先退出正在运行的 DeltosInput再重试。",
        "Installation could not be completed:\n{error}\n\nIf a file is in use, please quit any running DeltosInput first and try again.",
    ),
    "installer.done_header": ("DeltosInput 已安装到：", "DeltosInput has been installed to:"),
    "installer.done_files": ("文件数：{files}（{size}）", "Files: {files} ({size})"),
    "installer.done_shortcuts": ("已创建快捷方式：", "Shortcuts created:"),
    "installer.done_no_shortcuts": ("未创建快捷方式。", "No shortcuts were created."),
    "installer.done_uninstall": (
        "卸载：双击安装目录里的「{bat}」，或直接删除安装目录。",
        'Uninstall: double-click "{bat}" in the install folder, or simply delete the folder.',
    ),
    "installer.done_portable": (
        "本程序不写注册表、不装 Python。",
        "No registry entries are written and no Python is required.",
    ),
    "installer.done_status": ("安装完成。", "Installation complete."),
    "installer.done_title": ("安装完成", "Installation Complete"),
    "installer.progress_prepare": ("正在准备安装目录…", "Preparing install folder…"),
    "installer.progress_copy": (
        "正在复制文件…（{done}/{total}）",
        "Copying files… ({done}/{total})",
    ),
    "installer.progress_bat": ("正在写入卸载程序…", "Writing uninstaller…"),
    "installer.progress_shortcuts": ("正在创建快捷方式…", "Creating shortcuts…"),
    "installer.progress_done": ("安装完成", "Installation complete"),
    "installer.err_payload_missing": ("安装包内容缺失：{dir}", "Installer payload is missing: {dir}"),
    "installer.err_target_is_source": (
        "安装目录不能是安装包自身所在目录",
        "The install folder cannot be the installer's own folder",
    ),
    "installer.uninstall_bat": ("卸载.bat", "Uninstall.bat"),
    # ---- 命令行脚本（create_shortcut.py） ----------------------------------
    "cli.created": ("已创建快捷方式：{path}", "Shortcut created: {path}"),
    "cli.name": ("名称：{name}", "Name: {name}"),
    "cli.size": ("大小：{size} 字节", "Size: {size} bytes"),
    "cli.target": ("目标程序：{target}", "Target: {target}"),
    "cli.args": ("参数：{args}", "Arguments: {args}"),
    "cli.workdir": ("工作目录：{workdir}", "Working folder: {workdir}"),
    "cli.icon": ("图标：{icon}", "Icon: {icon}"),
    "cli.icon_default": ("（使用目标程序自带图标）", "(uses the target program's built-in icon)"),
    "cli.failed": ("[失败] {error}", "[FAILED] {error}"),
    "cli.err_installer_missing": ("未找到安装版：{path}", "Installer not found: {path}"),
    "cli.err_target_missing": (
        "--target 指向的文件不存在：{path}",
        "File given to --target does not exist: {path}",
    ),
    "cli.err_icon_missing": (
        "--icon 指向的文件不存在：{path}",
        "Icon file given to --icon does not exist: {path}",
    ),
}
