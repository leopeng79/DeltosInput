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
_ENGINE_LABELS: Dict[str, Dict[str, str]] = {
    ZH: {
        "auto": "自动（智能回退）",
        "caiyun": "彩云小译",
        "mymemory": "MyMemory",
        "google": "Google",
        "openai": "OpenAI 兼容",
    },
    EN: {
        "auto": "Auto (smart fallback)",
        "caiyun": "Caiyun",
        "mymemory": "MyMemory",
        "google": "Google",
        "openai": "OpenAI-compatible",
    },
}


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
    return _ENGINE_LABELS[_current].get(key, fallback or key)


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
    "app.title": ("CC · 边写边译", "CC · Write & Translate"),
    "app.name": ("CC 输入法", "CC Input"),
    "app.name_input": ("{app} 输入法", "{app} Input"),
    "notify.already_running": (
        "{app} 输入法已经在运行中，请查看系统托盘图标。",
        "{app} Input is already running — check the system tray icon.",
    ),
    # ---- 右键菜单 ----------------------------------------------------------
    "menu.open_float": ("打开边写边译浮窗（{key}）", "Open Floating Window ({key})"),
    "menu.select": ("划词翻译（{key}）", "Translate Selection ({key})"),
    "menu.voice": ("语音输入（{key}）", "Voice Input ({key})"),
    "menu.swap": ("⇄ 交换源语言/目标语言", "⇄ Swap Source / Target Language"),
    "menu.engine": ("翻译引擎", "Translation Engine"),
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
    "menu.history": ("历史记录…", "History…"),
    "menu.help": ("使用帮助", "Help"),
    "menu.config": ("打开配置文件", "Open config.json"),
    "menu.about": ("关于 CC", "About CC"),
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
        "CC 输入法（{float_key} 浮窗 / {select_key} 划词 / {voice_key} 语音）",
        "CC Input ({float_key} window / {select_key} selection / {voice_key} voice)",
    ),
    "notify.started": (
        "CC 输入法已启动：{float_key} 唤起浮窗，{select_key} 划词翻译，{voice_key} 语音输入",
        "CC Input is running: {float_key} opens the floating window, {select_key} translates selected text, {voice_key} starts voice input",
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
        "CC 输入法 - 边写边译 / 划词翻译",
        "CC Input - write & translate / selection translation",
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
    "hotkey.select": ("划词翻译", "Translate selection"),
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
        "两个功能不能使用同一个快捷键",
        "The two actions cannot share the same shortcut",
    ),
    "hotkey.err_occupied": (
        "快捷键 {key} 无法注册（可能已被其他程序占用），未保存修改",
        "Could not register {key} (likely already in use by another program); changes were not saved",
    ),
    "hotkey.err_invalid": ("无法识别的快捷键：{key}", "Unrecognized shortcut: {key}"),
    "hotkey.saved": (
        "快捷键已更新：{float_key} 浮窗 / {select_key} 划词 / {voice_key} 语音",
        "Hotkeys updated: {float_key} floating window / {select_key} translate selection / {voice_key} voice input",
    ),
    # ---- 历史记录对话框 ----------------------------------------------------
    "history.title": ("翻译历史记录", "Translation History"),
    "history.desc": (
        "以前翻译过的文本会自动保存在这里（最多 100 条）。双击或点「填入原文」可重新调用并翻译。",
        "Texts you have translated are saved here automatically (up to 100). Double-click or click “Use Original” to load and translate again.",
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
    "voice.status.recording": (
        "● 聆听中 {elapsed} / {max} — 再按 {key} 结束",
        "● Listening {elapsed} / {max} — press {key} to stop",
    ),
    "voice.hint": (
        "再按 {key} 结束并识别 · Esc 取消",
        "Press {key} again to stop · Esc cancels",
    ),
    "voice.status.recognizing": ("语音识别中…", "Recognizing speech…"),
    "voice.err.not_configured": (
        "未配置语音识别引擎：请在 config.json 的 speech 段填写语音接口（详见 README）",
        'No speech engine configured: fill in the "speech" section of config.json (see README)',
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
    # ---- 帮助 / 关于 / 配置 ------------------------------------------------
    "help.title": ("使用帮助", "Help"),
    "help.body": (
        "<b>快捷键</b><br>"
        "{float_key}&nbsp;&nbsp;显示 / 隐藏浮窗<br>"
        "{select_key}&nbsp;&nbsp;划词翻译（先选中文字再按）<br>"
        "{voice_key}&nbsp;&nbsp;语音输入（再按一次结束并识别，自动翻译并发送）<br><br>"
        "<b>浮窗内</b><br>"
        "Enter&nbsp;&nbsp;上屏并发送<br>"
        "Ctrl+Enter&nbsp;&nbsp;仅上屏<br>"
        "Shift+Enter&nbsp;&nbsp;换行<br>"
        "Esc&nbsp;&nbsp;取消并隐藏<br>"
        "点击标题栏「简体中文 ⇄ English」&nbsp;&nbsp;交换源语言/目标语言<br>"
        "标题栏图标（悬停显示作用）：地球 选语言 · 笑脸 插入 Emoji · 图钉 始终置顶 · 箭头 收起/展开 · 时钟 历史记录 · ☰ 菜单 · ✕ 关闭<br>"
        "菜单「历史记录…」&nbsp;&nbsp;查看以前翻译过的文本，双击或点「填入原文」重新调用<br>"
        "菜单「快捷键设置…」&nbsp;&nbsp;录制并修改浮窗 / 划词 / 语音热键（即时生效）<br>"
        "拖动窗口边框 / 四角&nbsp;&nbsp;调整大小；输入变多窗口自动增高，删减自动回落<br><br>"
        "<b>免费引擎</b><br>"
        "彩云小译 → MyMemory → Google，自动模式按此顺序回退，前一个失败自动换下一个。<br>"
        "彩云免费 token 短时限流（约 1 分钟），此时会自动回退 MyMemory。<br>"
        "可选付费：OpenAI 兼容（在 config.json 填 base_url / api_key / model 后启用）。<br><br>"
        "<b>语音输入</b><br>"
        "按 {voice_key} 开始录音（浮窗实时显示计时），再按一次结束并识别，识别文本填入输入框后自动翻译；开启「自动发送」时译文会直接上屏并回车。<br>"
        "最长录音时长由语音引擎的 max_seconds 决定；语音引擎在 config.json → speech 配置（OpenAI 兼容 /audio/transcriptions，或自定义第三方语音引擎）。<br><br>"
        "<b>绿色软件</b><br>"
        "不写注册表，配置写在程序同目录的 config.json，整个目录拷走即可在另一台电脑使用。<br>"
        "「开机自启动」= 在系统「启动」文件夹创建快捷方式（不写注册表），取消勾选即删除该快捷方式。<br>"
        "「创建桌面快捷方式」= 在桌面创建快捷方式；名称 / 图标可在 config.json 的 shortcut 段自定义。",
        "<b>Shortcuts</b><br>"
        "{float_key}&nbsp;&nbsp;Show / hide the floating window<br>"
        "{select_key}&nbsp;&nbsp;Translate selected text (select text first)<br>"
        "{voice_key}&nbsp;&nbsp;Voice input (press again to stop & recognize; translates and sends automatically)<br><br>"
        "<b>In the floating window</b><br>"
        "Enter&nbsp;&nbsp;Paste translation and send<br>"
        "Ctrl+Enter&nbsp;&nbsp;Paste only<br>"
        "Shift+Enter&nbsp;&nbsp;New line<br>"
        "Esc&nbsp;&nbsp;Cancel and hide<br>"
        'Click the "Chinese (Simplified) ⇄ English" badge in the title bar&nbsp;&nbsp;Swap source / target language<br>'
        "Title-bar icons (hover to see what they do): globe = languages · smiley = insert emoji · pin = always on top · chevron = collapse / expand · clock = history · ☰ = menu · ✕ = close<br>"
        'Menu "History…"&nbsp;&nbsp;Browse texts you translated before; double-click or click "Use Original" to load one again<br>'
        'Menu "Hotkey Settings…"&nbsp;&nbsp;Record and change the floating-window / selection / voice hotkeys (applied instantly)<br>'
        "Drag the window border / corners&nbsp;&nbsp;Resize; the window grows as you type more lines and shrinks back when you delete<br><br>"
        "<b>Free engines</b><br>"
        "Caiyun → MyMemory → Google: Auto mode falls back in this order, moving to the next engine when one fails.<br>"
        "The free Caiyun token is rate-limited for short periods (about 1 minute); CC then falls back to MyMemory automatically.<br>"
        "Optional paid engine: OpenAI-compatible (fill base_url / api_key / model in config.json to enable).<br><br>"
        "<b>Voice input</b><br>"
        "Press {voice_key} to start recording (the window shows a live timer), press it again to stop and recognize; the recognized text fills the input box and is translated automatically, and when Auto-send is on the translation is pasted and sent with Enter.<br>"
        "The maximum recording length is set by the speech engine's max_seconds; configure speech engines under \"speech\" in config.json (OpenAI-compatible /audio/transcriptions, or custom third-party speech engines).<br><br>"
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
        "边写边译 · 划词翻译 · 多引擎\n"
        "当前引擎：{engine}\n"
        "翻译方向：{source} → {target}\n"
        "热键：{float_key} 浮窗 / {select_key} 划词 / {voice_key} 语音\n"
        "绿色软件：不写注册表，配置在程序同目录 config.json",
        "Write & translate · selection translation · multi-engine\n"
        "Current engine: {engine}\n"
        "Direction: {source} → {target}\n"
        "Hotkeys: {float_key} floating window / {select_key} translate selection / {voice_key} voice input\n"
        "Portable: no registry entries; settings live in config.json next to the program",
    ),
    # ---- 划词弹窗 ----------------------------------------------------------
    "select.no_text": ("未检测到选中的文本", "No selected text detected"),
    "select.failed": ("翻译失败：{error}", "Translation failed: {error}"),
    "select.footer": (
        "{engine} · {seconds:.1f}s · {seconds_left} 秒后自动关闭",
        "{engine} · {seconds:.1f}s · closes in {seconds_left}s",
    ),
    "popup.title": ("划词翻译", "Selection Translation"),
    "popup.source": ("原文：{text}", "Source: {text}"),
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
    "float.tip.pin": ("始终置顶", "Always on top"),
    "float.tip.collapse": ("收起为标题栏", "Collapse to title bar"),
    "float.tip.expand": ("展开输入区", "Expand input area"),
    "float.tip.close": ("关闭（Esc）", "Close (Esc)"),
    "float.tip.history": ("历史记录", "History"),
    "float.tip.emoji": ("插入 Emoji 表情", "Insert emoji"),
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
    "float.engine.auto_short": ("自动", "Auto"),
    # ---- 引擎显示名 --------------------------------------------------------
    "engine.label.auto": ("自动（智能回退）", "Auto (smart fallback)"),
    "engine.label.caiyun": ("彩云小译", "Caiyun"),
    "engine.label.mymemory": ("MyMemory", "MyMemory"),
    "engine.label.google": ("Google", "Google"),
    "engine.label.openai": ("OpenAI 兼容", "OpenAI-compatible"),
    # ---- 引擎错误消息 ------------------------------------------------------
    "engine.err.request": ("翻译请求失败", "Translation request failed"),
    "engine.err.parse": ("翻译响应无法解析", "Could not parse translation response"),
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
    # ---- 安装器（Tkinter 向导） --------------------------------------------
    "installer.title": ("CC 输入法 安装程序", "CC Input Setup"),
    "installer.subtitle": (
        "绿色安装：不写注册表 · 不装 Python · 解压即用",
        "Portable install: no registry entries · no Python needed · ready to use",
    ),
    "installer.dir_label": ("安装目录：", "Install folder:"),
    "installer.browse": ("浏览…", "Browse…"),
    "installer.dir_hint": (
        "将把 CC 输入法安装到该目录（约 {size}）。重复安装会覆盖程序文件，但保留已有 config.json。",
        "CC Input will be installed to this folder (about {size}). Reinstalling overwrites program files but keeps your existing config.json.",
    ),
    "installer.lnk_label": (
        "快捷方式名称（可自定义，默认 CC输入法；桌面与开始菜单都用这个名字）：",
        "Shortcut name (customizable, default CC输入法; used for both Desktop and Start Menu):",
    ),
    "installer.chk_shortcuts": (
        "创建桌面快捷方式与开始菜单快捷方式",
        "Create Desktop and Start Menu shortcuts",
    ),
    "installer.chk_launch": (
        "安装完成后立即启动 CC 输入法",
        "Launch CC Input after installation",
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
        "安装未能完成：\n{error}\n\n如果提示文件被占用，请先退出正在运行的 CC 输入法再重试。",
        "Installation could not be completed:\n{error}\n\nIf a file is in use, please quit any running CC Input first and try again.",
    ),
    "installer.done_header": ("CC 输入法 已安装到：", "CC Input has been installed to:"),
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
