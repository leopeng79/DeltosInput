#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一键构建「DeltosInput」绿色版（PyInstaller onedir：免安装、不写注册表、拷走即用）。

用法（在任意目录执行均可）::

    C:\\Python314\\python.exe 代码\\build_green.py
    C:\\Python314\\python.exe 代码\\build_green.py --keep-tmp   # 保留 build_tmp 便于排查

产物::

    任务/2026-12-16-边写边译输入法/dist/DeltosInput/
        DeltosInput.exe        # 双击即可运行（绿色版，配置写在同目录 config.json）
        _internal/          # PyInstaller 运行时（Python 解释器 + PySide6 + 资源）
        config.json         # 默认配置
        使用说明.txt

约定：
- 中间文件（work / spec）全部放在 ``代码/build_tmp/``，构建成功后默认清理，不污染 ``代码/`` 根目录；
- 只依赖 PyInstaller（``python -m PyInstaller``）。当前解释器没有 PyInstaller 时，
  自动改用 ``C:\\Python314\\python.exe``（可用环境变量 ``CC_BUILD_PYTHON`` 覆盖）；
- 构建完成后会把绿色版目录复制为 ``dist/DeltosInput-便携版/`` 之外的任何东西都不做，
  安装版（``dist/DeltosInput-安装版.exe``）由 ``build_installer.py`` 另行构建。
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
APP_NAME: str = "DeltosInput"
#: 绿色版目录完整路径
GREEN_DIR: str = os.path.join(DIST_DIR, APP_NAME)
#: 中间文件目录（work / spec 都放这里）
BUILD_TMP: str = os.path.join(CODE_DIR, "build_tmp")
#: 图标文件
ICON_FILE: str = os.path.join(CODE_DIR, "assets", "deltos.ico")
#: 入口脚本
ENTRY_FILE: str = os.path.join(CODE_DIR, "main.py")
#: 兜底的解释器（当前解释器缺 PyInstaller 时使用）
FALLBACK_PYTHON: str = r"C:\Python314\python.exe"

#: 明确排除的模块：绿色版用不到的 Qt 大件与标准库测试件，减小体积
EXCLUDES: tuple = (
    # --- Qt 大件（DeltosInput 只用 QtCore / QtGui / QtWidgets）---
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
USAGE_TEXT = """DeltosInput（绿色版）
===================

一、这是什么
  边写边译 / 即时翻译 / 语音输入 / 离线朗读小工具，绿色软件：不写注册表、不装 Python、不装依赖。
  整个「DeltosInput」文件夹拷到任意电脑（Windows 10/11 64 位）双击 DeltosInput.exe 即可使用。

二、怎么启动
  1. 双击本目录下的 DeltosInput.exe；
  2. 系统托盘出现蓝色「DeltosInput」图标即启动成功（首次启动 Windows 可能提示防火墙，选择「允许」或直接关闭均可）；
  3. 按 F9 显示/隐藏浮窗，在浮窗里输入中文，右侧实时显示英文译文，Enter 上屏并发送；
  4. 即时翻译（默认热键 F8 打开 / 关闭，也可在托盘菜单勾选「即时翻译」）：
     · 打开后，把鼠标停在任意应用里的英文单词 / 中文词语上约 0.45 秒，鼠标旁立即弹出翻译窗口，
       显示原文、音标（英文为美式 / 英式音标，中文为拼音）与释义；点弹窗底部的小喇叭图标即可
       朗读该单词，点「女声 / 男声」可随时切换朗读声音；
     · 用鼠标划选一段文字后松开左键，立即弹出翻译窗口翻译所选文本（中文译成英文，其他语言译成中文），
       同样可点小喇叭朗读文本、切换男女声；
     · 弹窗为白色浮层卡片，尺寸随内容自动伸缩（单个单词紧凑，长文本自动变宽变高并出现滚动）；
       点弹窗右上角的图钉按钮可固定窗口（不再自动关闭），固定后按住弹窗即可拖动到桌面任意位置；
       单词弹窗在鼠标单击别处或移开时立即收起，约 6 秒后也会自动关闭；
       整段翻译弹窗不会因为鼠标划过其他单词而被打断（只在单击别处、点「×」、按 F8 或超时后收起），
       且自动关闭时间随文本长度增加（基础 6 秒 + 每字符 0.1 秒，最长 30 秒），给足阅读时间；
       再按 F8 关闭即时翻译时，所有弹窗（含已固定）一起收起；
     · 再按一次 F8 关闭即时翻译；打开 / 关闭时屏幕中央会弹出「即时翻译已打开 / 已关闭」提示，
       约 1 秒后平滑淡出；
  5. 按 F10 或点标题栏小麦克风图标语音输入：按一下开始录音（麦克风旁显示红色倒计时，状态栏显示
     「● 聆听中 · 剩余 m:ss（最长 m:ss）— 再按 F10 或点麦克风结束」），再按一下（或再点麦克风）结束并识别，
     识别文本自动填入输入框（已有文字时追加在后面，不覆盖）并翻译（开启「自动发送」时译文直接上屏并回车）；
     最长录音秒数由 config.json 的 speech 里配置的语音引擎 max_seconds 决定。
     【语音模型】轻量包未内置语音模型：首次点麦克风 / 按 F10 会弹出「启用语音输入」引导，点「一键下载并启用」
     即可自动下载本地离线语音运行时 + Whisper small 多语言量化识别模型 + Kokoro 离线朗读模型
     （合计约 700 MB，支持断点续传与 SHA256 校验），下载完成后即可离线语音输入与翻译朗读
     （免费、无需 API Key、录音与朗读都在本机完成）；若使用「离线完整包」，models/ 文件夹已内置
     运行时与全部模型，开箱即用。也可在菜单「语音输入设置…」中改用云端 / 自建语音引擎（OpenAI、Groq、
     SiliconFlow、本机 whisper 服务等）、选择朗读声音（女声 / 男声）并检测麦克风。
  6. 一键清空 / 恢复 / 历史回填：点标题栏「清空」清空长文本（清空前文本自动存档）；点「恢复」按输入顺序
     找回最近 10 次文本，可连续点击逐步往前翻；更早的到「历史记录」里单击任意一条即可填回输入框重新翻译。

二·补、浮窗怎么用更顺手（不挡页面）
  - 浮窗默认只有两行高度的紧凑形态：输入文字变多、或右侧译文变长时都会自动增高，文字下方始终保留
    一行空余，任一侧清空后自动回落（最多 8 行，再多在各自区域内滚动）；
  - 标题栏引擎下拉栏可切换翻译引擎（自动 / 腾讯混元 / 彩云小译 / Mozhi（Yandex） / MyMemory / Google /
    OpenAI 兼容 / 已添加的自定义引擎），最底部的「＋ 自定义翻译引擎…」可打开自定义引擎管理对话框：
    从 11 个模板（DeepL Free、LibreTranslate、Ollama、OpenAI、Gemini、Groq、Mistral、OpenRouter、
    DeepSeek、Azure Translator、Google Cloud Translation）一键添加，或填写通用 HTTP 接口，
    点「测试连接」确认可用后保存即生效（无需改 JSON、无需重启）；托盘菜单「翻译引擎 ▸ 自定义翻译引擎…」
    是同一个入口；
  - 标题栏按钮都是图标，鼠标悬停会显示名称：
      地球图标   = 翻译语言（点开选 源语言/目标语言，18 种语言按首字母顺序排列，含阿拉伯语/印地语/土耳其语/孟加拉语）
      笑脸图标   = 插入 Emoji 表情（笑脸 / 手势 / 爱心与庆祝 / 符号与日常 4 个分类）
      小麦克风   = 语音输入（提示「语音输入（F10）」；录音时旁显红色倒计时，再点一次结束并识别）
      清空图标   = 清空输入（退格带叉图标，一键清空输入框与译文，清空前文本自动存入恢复栈）
      恢复图标   = 恢复上一次文本（回旋箭头图标，最多 10 次，可连续点击逐步往前翻）
      时钟图标   = 历史记录（以前翻译过的文本，可搜索、单击任意一条填回输入框重新翻译、复制译文、删除/清空）
      图钉图标   = 钉住（勾选后始终置顶并锁定位置与大小，不会被误拖动；不勾选时点到浏览器会自动退到后面）
      箭头图标   = 收起 / 展开（收起后只剩一条标题栏，不挡页面）
      ☰ 图标    = 菜单（与托盘右键同一份菜单，含「即时翻译」「语音输入」「历史记录…」「快捷键设置…」等）
      X 图标     = 关闭
  - 标题栏上的按钮（钉住、折叠展开、清空、恢复、历史记录等）都不会清空或重置你已输入的文本；
  - 点徽标「简体中文 ⇄ English」可一键反向；拖标题栏可移动窗口（钉住锁定后不可拖动）；
  - 未钉住时把鼠标移到窗口边框或四角，指针变成双向箭头时按住拖动即可调整大小；
  - 阿拉伯语等从右向左书写的语言会自动右对齐显示。

三、配置
  config.json 就在本目录（exe 旁边），改完保存即可生效（热键需重启程序）。
  - float_hotkey / instant_hotkey / voice_hotkey：浮窗 / 即时翻译开关 / 语音输入热键，默认 F9 / F8 / F10；
  - instant_enabled / instant_hover_ms：即时翻译是否默认开启（默认 false）/ 悬停取词延迟毫秒（默认 450）；
  - source_lang / target_lang：翻译方向，默认 zh-CN -> en；
  - engine：auto（默认，腾讯混元 → 彩云小译 → Mozhi → MyMemory → Google 自动回退）/
    hunyuan / caiyun / mozhi / mymemory / google / openai，或自定义引擎的 key；
  - 使用 OpenAI 兼容接口：填 openai.base_url / api_key / model；
  - 语音输入（推荐在菜单「语音输入设置…」中配置，保存即生效）：
    · speech.local：本地离线语音（sherpa-onnx + Whisper small 多语言 int8 识别模型 + Kokoro 离线朗读模型），
      enabled=true 且模型就绪时可用；models_dir 留空表示程序目录下的 models/；max_seconds 默认 60（5~300）；
      threads=0 自动；mirror 可填下载镜像前缀（例如 https://ghproxy.net/）；
    · speech.tts：翻译朗读开关与声音（enabled=true / false，voice="female" 女声 或 "male" 男声）；
    · speech.openai：云端 / 自建 OpenAI 兼容 /audio/transcriptions（默认 https://api.openai.com/v1、whisper-1）；
    · speech.custom_engines：其它 OpenAI 兼容或通用 HTTP 语音引擎；
    · speech.engine：auto（默认，本地优先，其次已配置的云端引擎）/ local / openai / 自定义 key。
  - 翻译历史记录保存在本目录的 history.json（最多 100 条，删除该文件即清空历史）。

四、开机自启动
  右键托盘图标 -> 勾选「开机自启动（启动文件夹快捷方式）」。
  实现方式是在系统「启动」文件夹创建一个快捷方式（不写注册表），取消勾选即删除该快捷方式。

五、卸载
  本软件不写注册表、不在系统目录留文件：
  - 直接删除整个「DeltosInput」文件夹即卸载完成；
  - 若开过开机自启动，请先在菜单里取消勾选（或手动删除
    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\DeltosInput.lnk）。

六、说明
  - 翻译走网络（腾讯混元匿名网页接口 / 彩云小译 / Mozhi（Yandex） / MyMemory / Google 免费接口自动回退），
    首次使用需联网；
  - 悬停取词通过 Windows UI Automation 读取屏幕文字（RichEdit / 浏览器 / Office 等）；普通 Win32 输入框
    自动改用 EM_CHARFROMPOS 取词，密码框一律跳过；取不到词时不会弹窗；
  - 本地语音模型为第三方开源权重（sherpa-onnx 运行时 Apache-2.0；Whisper small 模型 MIT；Kokoro v1.0
    朗读模型 Apache-2.0），首次下载需联网，存放于本目录 models/ 文件夹；离线完整包已内置，更新软件时
    整包替换即可；云端语音引擎仍需自备 API Key；
  - 免费接口偶尔限流，此时会自动切换到下一个引擎，稍等片刻即可；Mozhi 为社区维护的免费代理，
    zh-TW 会按简体中文输出，需要繁体或更高质量请添加 DeepL / Azure / Google Cloud 等自定义引擎。
"""

#: 绿色版随附的英文使用说明（Usage_EN.txt），与中文「使用说明.txt」内容对应
USAGE_TEXT_EN = """DeltosInput (Portable Edition)
===========================

1. What is this
  A tiny "write & translate" / instant translation / voice input / offline read-aloud tool for
  Windows 10/11 (64-bit). Portable: no registry entries, no Python, no dependencies. Copy the
  whole folder to any PC and double-click DeltosInput.exe.

2. Getting started
  1) Double-click DeltosInput.exe in this folder.
  2) A blue "DeltosInput" icon appears in the system tray (Windows Firewall may ask once on
     first launch - "Allow" or simply close the prompt).
  3) Press F9 to show/hide the floating window. Type Chinese in the box; the English
     translation appears on the right in real time. Press Enter to paste it and send.
  4) Instant translation (default hotkey F8 toggles it on/off; also in the tray menu):
     - When enabled, hover the mouse over an English word or Chinese term in any app for
       about 0.45 seconds: a popup appears next to the cursor with the original text, its
       phonetic transcription (US/UK IPA for English, pinyin for Chinese) and definitions.
       Click the speaker icon at the bottom of the popup to read the word aloud; click
       "Female / Male" to switch the read-aloud voice at any time.
     - Select some text with the mouse and release the button: a popup immediately translates
       the selected text (Chinese to English, other languages to Chinese). It also has the
       speaker icon and voice switch.
     - The popup is a white floating card that resizes to fit its content (compact for a single
       word, wider and taller with scrolling for long text). Click the pin button at the top-right
       to keep it on screen (no auto-close); when pinned, drag the card anywhere on the desktop.
       A word popup closes when you click elsewhere or move the mouse away (or after 6 seconds).
       A whole-passage translation popup is not replaced when the mouse passes over other words:
       it stays until you click elsewhere, click the x button, press F8 or it times out, and its
       timeout grows with the text length (6 s + 0.1 s per character, up to 30 s).
       Turning instant translation off (F8) closes all popups.
     - Press F8 again to turn instant translation off. When toggled, a toast appears in the
       center of the screen ("Instant translation on / off") and fades out smoothly after
       about 1 second.
  5) Press F10 or click the mic icon in the title bar for voice input: press once to record
     (a red countdown badge beside the mic shows the time left and the status bar shows a
     live timer), press again (or click the mic again) to stop and recognize; the recognized
     text is filled in (appended after anything already typed) and translated (with auto-send
     on, the translation is pasted with Enter). The longest recording is set by the speech
     engine's max_seconds in config.json.
     SPEECH MODELS: the lightweight package does not bundle speech models. The first time you
     click the mic (or press F10) an "Enable Voice Input" guide pops up: click "Download & Enable"
     to fetch the local offline speech runtime + the multilingual Whisper small quantized model
     + the Kokoro offline read-aloud model (about 700 MB in total, resumable download with
     SHA256 verification). After that voice input and read-aloud work offline - free, no API
     key, audio stays on your PC. The "offline" package already includes runtime + models in
     its models/ folder. You can also switch to a cloud / self-hosted engine (OpenAI, Groq,
     SiliconFlow, local whisper server...), pick the read-aloud voice (female / male) and check
     your microphone in "Speech Input Settings..." from the menu.
  6) Clear / Restore / History: click "clear" to empty a long draft in one click (the text is
     saved first); click "restore" to bring back the last 10 inputs in input order - click
     repeatedly to step further back. Older texts are in History: single-click any entry to
     load it back into the input box and re-translate.

3. Floating window tips (stays out of your way)
  - Starts at a compact two-line height: the window grows as you type more lines AND as the
    translation gets longer, always keeping one spare line below the text, and shrinks back
    when either side is cleared (up to 8 lines; longer text scrolls inside its own box).
  - The engine drop-down in the title bar switches engines (Auto / Tencent Hunyuan / Caiyun /
    Mozhi (Yandex) / MyMemory / Google / OpenAI-compatible / your custom engines). Its last
    item, "+ Custom translation engine...", opens the Engine Manager dialog: add one from 11
    templates (DeepL Free, LibreTranslate, Ollama, OpenAI, Gemini, Groq, Mistral, OpenRouter,
    DeepSeek, Azure Translator, Google Cloud Translation) or fill in a generic HTTP API, click
    "Test connection", then Save - no JSON editing, no restart. The tray menu
    "Translation Engine > Custom translation engine..." opens the same dialog.
  - Title-bar buttons are icons; hover to see their names:
      Globe   = translation language (18 languages listed A-Z, incl. Arabic / Hindi / Turkish / Bengali)
      Smiley  = insert emoji (Smileys / Gestures / Hearts & celebration / Symbols & everyday)
      Mic     = voice input (tooltip "Voice input (F10)"; a red countdown badge appears beside it
                while recording; click again to stop and recognize)
      Clear   = clear input (backspace-with-X icon; empties the box and translation, saving the text first)
      Restore = restore previous text (curved-arrow icon; last 10 inputs, click repeatedly to step back)
      Clock   = translation history (search, single-click an entry to refill and retranslate,
                copy, delete, clear all)
      Pin     = pin on top AND lock position and size (not dragged by accident); unpin to move / resize
      Chevron = collapse to / expand from the title bar
      Menu    = same menu as the tray icon (Instant Translate, Voice Input, History..., Hotkey Settings...)
      X       = close
  - Toolbar buttons (pin, collapse/expand, clear, restore, history, ...) never clear or reset
    the text you have typed.
  - Click the "Chinese (Simplified) ⇄ English" badge to swap source / target language instantly.
  - Drag the title bar to move the window (disabled while pinned); drag any border or corner
    to resize when unpinned.
  - Right-to-left languages such as Arabic are right-aligned automatically.

4. Configuration
  config.json sits next to the exe. Edit and save; hotkeys take effect after a restart.
  - float_hotkey / instant_hotkey / voice_hotkey : hotkeys, default F9 / F8 / F10
  - instant_enabled / instant_hover_ms : whether instant translation starts enabled (default false) /
    hover delay in milliseconds (default 450)
  - source_lang / target_lang     : translation direction, default zh-CN -> en
  - engine                        : auto (default: Tencent Hunyuan -> Caiyun -> Mozhi -> MyMemory -> Google) /
                                    hunyuan / caiyun / mozhi / mymemory / google / openai, or a custom engine key
  - ui.lang                       : auto (default, follow system) / zh / en  (interface language)
  - OpenAI-compatible engine      : fill openai.base_url / api_key / model
  - Voice input (best configured in "Speech Input Settings..." from the menu; applies on save):
    * speech.local   : local offline speech (sherpa-onnx + Whisper small multilingual int8 model
                       + Kokoro offline read-aloud model); available when enabled=true and the models
                       are present; models_dir empty means models/ next to the exe; max_seconds default
                       60 (5-300); threads=0 = auto; mirror = optional download mirror prefix
                       (e.g. https://ghproxy.net/).
    * speech.tts     : read-aloud switch and voice (enabled=true / false, voice="female" or "male").
    * speech.openai  : cloud / self-hosted OpenAI-compatible /audio/transcriptions
                       (default https://api.openai.com/v1, whisper-1).
    * speech.custom_engines : other OpenAI-compatible or generic HTTP speech engines.
    * speech.engine  : auto (default: local first, then configured cloud engines) / local / openai / custom key.
  - Translation history is saved to history.json next to the exe (up to 100 entries;
    delete the file to reset).

5. Launch at startup
  Right-click the tray icon -> "Launch at Startup (Startup folder shortcut)".
  It creates a shortcut in the Windows Startup folder (no registry). Uncheck to remove it.

6. Uninstall
  This app writes no registry entries and leaves no files in system folders:
  - Simply delete this whole folder, and
  - if you enabled "Launch at Startup", uncheck it first in the menu (or delete
    %APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\\DeltosInput.lnk).

7. Notes
  - Translation needs the internet (Tencent Hunyuan anonymous web endpoint / Caiyun / Mozhi
    (Yandex) / MyMemory / Google free endpoints with automatic fallback); the first use requires
    a connection.
  - Hover lookup reads on-screen text through Windows UI Automation (RichEdit / browsers / Office,
    etc.); plain Win32 edit boxes fall back to EM_CHARFROMPOS, and password fields are always
    skipped. No popup appears when no word can be read.
  - Local speech models are third-party open-source weights (sherpa-onnx runtime Apache-2.0;
    Whisper small model MIT; Kokoro v1.0 read-aloud model Apache-2.0). The first download needs
    the internet and is stored in models/ next to the exe. The offline package already bundles
    them - replace the whole folder when upgrading. Cloud speech engines still need your own API key.
  - Free endpoints are occasionally rate-limited; DeltosInput switches to the next engine
    automatically - just wait a moment. Mozhi is a community-run free proxy and maps zh-TW to
    Simplified Chinese; add DeepL / Azure / Google Cloud (or another custom engine) for Traditional
    Chinese or higher quality.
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


STALE_DIR: str = os.path.join(PROJECT_DIR, "_build_stale")


def retire_dir(path: str) -> str:
    """把旧构建目录改名移入 ``_build_stale/`` 留存（不删除文件，同盘改名秒完成且可回退）。

    Args:
        path: 需要移走的目录。

    Returns:
        改名后的新路径；目录不存在时返回空字符串。
    """
    if not os.path.isdir(path):
        return ""
    os.makedirs(STALE_DIR, exist_ok=True)
    base = os.path.basename(os.path.normpath(path))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(STALE_DIR, "%s-%s" % (base, stamp))
    suffix = 1
    while os.path.exists(dest):
        suffix += 1
        dest = os.path.join(STALE_DIR, "%s-%s-%d" % (base, stamp, suffix))
    shutil.move(path, dest)
    return dest


def _clean_tmp() -> None:
    """清理 ``代码/build_tmp`` 中间文件（改名留存，不直接删除）。"""
    retired = retire_dir(BUILD_TMP)
    if retired:
        print("[build_green] 旧中间目录已改名留存: %s" % retired)


def _clean_old_dist() -> None:
    """移走上一次构建的绿色版目录，避免残留旧文件（改名留存，不直接删除）。"""
    retired = retire_dir(GREEN_DIR)
    if retired:
        print("[build_green] 旧产物目录已改名留存: %s" % retired)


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
    parser = argparse.ArgumentParser(description="构建 DeltosInput绿色版（PyInstaller onedir）")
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
