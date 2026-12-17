<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg" />
  <img src="docs/images/logo.svg" alt="CC 输入法 logo" width="120" />
</picture>

# CC 输入法

**边写边译，一键上屏。**

一款轻量、绿色（不写注册表）的 Windows 输入辅助工具：打字时在旁边实时显示译文，选中任意文字按一下热键即可划词翻译，按 `F10` 说一段话即可语音输入并翻译发送。支持 18 种语言任意互译、翻译历史记录、Emoji 表情面板、7 套界面风格（默认 Apple 专业面板风格）、毛玻璃菜单、可插拔翻译引擎。

[English](README.md) · [功能特点](#功能特点) · [快速开始](#快速开始) · [使用方法](#使用方法) · [翻译引擎](#翻译引擎) · [自定义引擎](#自定义引擎) · [配置](#配置) · [从源码构建](#从源码构建) · [更新日志](CHANGELOG.md)

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-2563EB)
![Python](https://img.shields.io/badge/python-3.13%2B-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt%206)-41CD52?logo=qt&logoColor=white)
![Portable](https://img.shields.io/badge/portable-no%20registry-6B7280)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

![CC 输入法浮窗](docs/images/float-zh.png)

## 为什么是 CC 输入法

用第二语言写作时，最打断思路的是「切到翻译网站 → 复制 → 粘贴 → 再切回来」。CC 输入法把译文直接放在**光标旁边**：

- **不用来回切窗口** —— 浮窗在鼠标附近弹出，左边输入，右边实时出现译文；
- **不用复制粘贴** —— 按 `Enter` 译文直接上屏到原来的窗口，并可自动发送回车；
- **不挡页面** —— 默认只有两行输入区高，输入变多自动长高、删减自动回落；可一键收起成标题栏、可钉住置顶、可拖边框缩放；
- **不写注册表** —— 绿色软件：配置就在程序同目录的 `config.json`，整个文件夹拷走即可在另一台电脑使用。

## 功能特点

| | |
| --- | --- |
| **实时并排翻译** | 在浮窗里输入，停顿片刻右侧即显示译文。 |
| **一键上屏** | `Enter` 上屏并发送，`Ctrl+Enter` 仅上屏。 |
| **划词翻译** | 任意程序中选中文字按 `F8`，鼠标附近弹出译文，数秒后自动关闭。 |
| **语音输入** | 按 `F10` 开始录音（状态栏实时计时），再按一次结束并识别，识别文本自动填入输入框并翻译；开启「自动发送」时译文直接上屏并回车。最长录音时长由语音引擎的 `max_seconds` 决定，到达上限自动结束。支持 OpenAI 兼容接口（OpenAI / Groq / SiliconFlow / 本机 whisper 服务等）与自定义语音引擎，失败自动回退。 |
| **18 种语言任意互译** | 菜单按英文语言名首字母 A–Z 排列：العربية（阿拉伯语）、বাংলা（孟加拉语）、简体中文、繁體中文、English、Filipino（菲律宾语）、Français（法语）、Deutsch（德语）、हिन्दी（印地语）、Bahasa Indonesia（印尼语）、日本語、한국어、Bahasa Melayu（马来语）、Português（葡萄牙语）、Español（西班牙语）、ไทย（泰语）、Türkçe（土耳其语）、Tiếng Việt（越南语），源语言与目标语言可任选（306 个方向）。阿拉伯语等 RTL 语言自动右对齐。 |
| **翻译历史记录** | 以前翻译过的文本自动保存到 `history.json`（最多 100 条），菜单「历史记录…」或标题栏时钟图标打开，可搜索、重新填入原文并立即重译、复制译文、删除或清空。 |
| **Emoji 表情面板** | 标题栏笑脸图标弹出 4 个分类（笑脸 / 手势 / 爱心与庆祝 / 符号与日常）× 24 个彩色 Emoji，点击插入光标处并参与翻译（翻译引擎保留 emoji）。 |
| **多引擎自动回退** | 彩云小译 → MyMemory → Google 自动依次回退；可选 OpenAI 兼容接口；还可在配置里自行添加 LibreTranslate、DeepL、Ollama、任意 HTTP 接口等自定义引擎。 |
| **7 套界面风格** | 默认 **Apple 风格**（浅灰专业面板 + 白色输入区 + 系统蓝点缀），另有跟随系统深浅色、马卡龙色、莫兰迪色、赛博风、GTA6 风、像素风，托盘菜单实时切换。 |
| **毛玻璃菜单** | 主菜单与全部子菜单（翻译引擎、翻译语言、源/目标语言、界面语言、界面风格等）采用 Windows 亚克力背景模糊 + 半透明圆角面板，文字清晰可读。 |
| **中英文界面** | 简体中文 / English，默认跟随系统语言，可在托盘右键菜单实时切换。 |
| **首次启动按系统语言定方向** | 中文 Windows → 简体中文 → English；法语系统 → Français → English；English 系统 → English → 简体中文。手动选过方向后永久记住，不再被系统覆盖。 |
| **不挡页面的窗口形态** | 2~8 行自适应高度、收起为标题栏、钉住置顶（默认不置顶）、拖边框 / 四角缩放。 |
| **纯图标标题栏** | 地球（选择语言）、笑脸（Emoji）、图钉（始终置顶）、箭头（收起 / 展开）、时钟（历史记录）、☰ 菜单、✕（关闭），悬停显示简洁提示；引擎下拉也有提示。点 ☰ 即可弹出与托盘相同的菜单。 |
| **快捷键可录制修改** | 菜单「快捷键设置…」：三行分别录制浮窗 / 划词 / 语音热键，校验冲突、一键恢复默认，保存即时生效；被占用自动回滚并提示。 |
| **快捷方式可自定义** | 菜单一键创建桌面快捷方式，名称 / 图标可在配置里改。 |
| **绿色隐私** | 不写注册表、不装 Python，配置只存在本地 JSON。 |

<p align="center">
  <img src="docs/images/float-en.png" alt="English interface" width="49%" />
  <img src="docs/images/float-emoji.png" alt="Emoji 与翻译" width="49%" />
</p>
<p align="center">
  <img src="docs/images/emoji-panel.png" alt="Emoji 面板" width="38%" />
  <img src="docs/images/history-dialog.png" alt="翻译历史记录" width="56%" />
</p>

## 平台支持

| 平台 | 状态 | 说明 |
| --- | --- | --- |
| Windows 10 / 11（x64） | 支持 | [Releases](https://github.com/leopeng79/cc-input/releases) 提供绿色版 zip 与安装版 exe；源码运行需 Python 3.13+。 |
| macOS | 暂不支持 | 暂无 macOS 版本。输入层（`win_input.py`、`hotkey.py`、`autostart.py`、`shortcut.py`、`installer.py`）依赖 Win32 剪贴板、`SendInput`、`RegisterHotKey`、`.lnk` 快捷方式与 `.bat` 卸载器，需要重写 macOS 后端（NSPasteboard / CGEventTap + 辅助功能授权、LaunchAgents、签名公证的 `.app`）后才能支持，已列入 Roadmap。 |
| Linux | 暂不支持 | 同样依赖 Windows 专属输入层，暂无计划。 |

## 快速开始

### 方式 A — 直接下载（推荐普通用户）

到 [Releases](https://github.com/leopeng79/cc-input/releases) 页面下载最新版本：

| 安装包 | 说明 |
| --- | --- |
| `CC-Input-v0.4.0-win64-portable.zip` | 绿色版压缩包 —— 解压到任意目录，双击 `CC输入法.exe` 即用，无需安装。 |
| `CC-Input-Setup-v0.4.0.exe` | 单文件安装向导（同样不写注册表），支持静默安装 / 卸载。 |

> 支持 Windows 10 / 11（64 位）；翻译需要联网。

### 方式 B — 从源码运行

```bash
git clone https://github.com/leopeng79/cc-input.git
cd cc-input/src
pip install -r requirements.txt
python main.py
```

需要 Python 3.13+，依赖 PySide6（Qt 6）、`requests`、`pywin32`、`pylnk3`（见 `src/requirements.txt`）。

## 使用方法

| 热键 | 作用 |
| --- | --- |
| `F9` | 显示 / 隐藏浮窗 |
| `F8` | 划词翻译（先选中文字再按） |
| `F10` | 语音输入：按一下开始录音，再按一下结束并识别（识别文本自动填入并翻译，开启自动发送时直接上屏并回车） |
| `Enter` | 上屏并发送 |
| `Ctrl+Enter` | 仅上屏 |
| `Shift+Enter` | 输入框内换行 |
| `Esc` | 取消并隐藏（录音 / 识别中同样取消语音） |

**浮窗小技巧**

- 点击标题栏语言徽标（如 **`简体中文 ⇄ English`**）可一键反向；点击 **地球** 图标可分别选择 **源语言** 与 **目标语言**（18 种语言任意互译，共 306 个方向；阿拉伯语等 RTL 语言自动右对齐）；
- 点击标题栏 **笑脸** 图标弹出 Emoji 面板，点表情即可插入输入框光标处；点击 **时钟** 图标打开翻译历史记录；
- 按 **`F10`** 开始语音输入（状态栏显示「● 聆听中 m:ss / m:ss — 再按 F10 结束」），再按一次结束并识别；最长录音秒数由语音引擎的 `max_seconds` 决定，到达上限会自动结束；
- 点击标题栏 **☰ 菜单** 图标（时钟图标与 ✕ 之间）可直接在窗口内弹出完整菜单，不用再去找右下角托盘图标；浮窗收起成标题栏时该按钮仍在；
- **图钉** 勾选后始终置顶；不勾选（默认）时点到浏览器会自动退到后面，不挡页面；
- **箭头** 把窗口收起为一条标题栏，再点恢复；拖动任意边框或四角可调整大小；
- 窗口高度随输入行数自动在 2~8 行之间增减。

**托盘右键菜单**（按功能分组；托盘右键、浮窗标题栏 ☰ 按钮、浮窗空白处右键三处共用同一份菜单）：打开浮窗、划词翻译、**语音输入（F10）**、**历史记录…**、交换源语言/目标语言 ｜ 翻译引擎、翻译语言（源语言 / 目标语言，以及「自动选择方向（跟随系统）」）、**界面语言**、**界面风格** ｜ **快捷键设置…** ｜ 自动发送、开机自启动、创建桌面快捷方式 ｜ 使用帮助、打开配置文件、关于 CC ｜ 退出。

**快捷键设置**：菜单「快捷键设置…」打开对话框，三行分别为「边写边译浮窗」「划词翻译」「语音输入」；点击按键框后直接按下新的组合键即可录制（单键仅支持 `F1`–`F24`，字母 / 数字 / 空格等需搭配 `Ctrl` / `Alt` / `Shift` / `Win`；录制中按 `Esc` 取消）。三个热键不能重复，点「保存」立即重新注册全局热键；若该键已被其他程序占用，会回滚到原热键并给出提示。对话框配色跟随当前界面风格。

<p align="center">
  <img src="docs/images/hotkeys.png" alt="快捷键设置对话框" width="460" />
</p>

## 语音输入 · 历史记录 · Emoji

### 语音输入（默认热键 `F10`）

1. 先在 `config.json` 的 `speech` 段配置语音识别引擎（见下文「语音识别引擎」；默认走 OpenAI 兼容的 `/audio/transcriptions` 接口）；
2. 按 `F10`（或菜单「语音输入」）：浮窗出现并开始录音，状态栏显示「● 聆听中 m:ss / m:ss — 再按 F10 结束」，底部提示「再按 F10 结束并识别 · Esc 取消」；
3. 再按一次 `F10`（或到达语音引擎 `max_seconds` 上限自动结束）：状态栏显示「语音识别中…」，识别文本自动填入输入框并立即翻译；
4. `auto_send = true`（默认）时译文直接上屏到唤起前的窗口并回车发送；`auto_send = false` 时只把识别文本与译文显示在浮窗里，由你确认后按 Enter 上屏。

<p align="center">
  <img src="docs/images/voice-recording.png" alt="语音录音中" width="640" />
</p>

- 录音中按 Enter 不提交、按 Esc 取消并丢弃录音；识别中再按 `F10` 不重复触发；识别中按 Esc 取消会让结果作废（不回填、不上屏）。
- 录音格式 16 kHz / 16-bit / 单声道 WAV，使用 Windows 自带 `winmm`（`waveIn`）录制，不引入额外依赖。
- **最长录音时长由语音引擎决定**：每个语音引擎可配 `max_seconds`（5~300 秒，默认 60），录音到达上限自动结束并识别。
- 识别语言提示按当前源语言自动映射（`zh-CN` / `zh-TW` → `zh`、`fil` → `tl`，其余同码如 `ar` / `hi` / `tr` / `bn`），引擎的 `language` 字段可覆盖；留空表示自动检测。
- 支持多个语音引擎并自动回退：`speech.openai`（OpenAI / Groq / SiliconFlow / 本机 whisper 服务等任意 OpenAI 兼容接口）与 `speech.custom_engines`（`type = openai` 或 `generic` 通用 HTTP），`speech.engine` 指定首选，失败自动尝试下一个可用引擎。

### 历史记录

- 每次成功翻译（浮窗输入翻译、划词翻译）都会把「原文 / 译文 / 语言方向 / 引擎 / 时间」保存到 `history.json`（与 `config.json` 同目录，UTF-8 不转义中文，原子写入）。
- 最多保留 100 条；相同原文 + 相同方向只保留最新一条并置顶；原文或译文为空不记录。
- 菜单「历史记录…」或浮窗标题栏时钟图标打开对话框：支持搜索原文 / 译文；双击条目或点「填入原文」把该条原文填回浮窗（自动切换回当时的语言方向）并立即重新翻译；「复制译文」复制到剪贴板；「删除」删除选中条目；「清空全部」清空历史。
- 历史文件损坏时按空历史处理，不影响翻译；删除 `history.json` 即可重置历史。

### Emoji 表情

- 点击浮窗标题栏笑脸图标弹出 Emoji 面板：笑脸 / 手势 / 爱心与庆祝 / 符号与日常 4 个分类，每类 24 个（8 列 × 3 行）；点击任意表情插入输入框光标处并立即触发翻译。
- 翻译引擎（彩云小译 / MyMemory / Google 等）实测会保留 emoji 原样输出；若某个自定义引擎丢弃 emoji，属于该引擎自身行为。
- 面板使用 Windows 自带的 `Segoe UI Emoji` 彩色字体，系统缺少该字体时可能显示为单色或方框。

## 翻译引擎

| key | 引擎 | 说明 |
| --- | --- | --- |
| `caiyun` | 彩云小译 | 默认首选，免费、免注册、速度快；仅支持 中 / 英 / 日 / 韩 互译；短时限流时自动回退下一个引擎。 |
| `mymemory` | MyMemory | 免费，支持全部 18 种语言。 |
| `google` | Google 免费 gtx 接口 | 免费，但视网络情况可能超时，保留为可选。 |
| `openai` | OpenAI 兼容 | 自带接口：在 `config.json` 填 `openai.base_url` / `api_key` / `model` 后启用。 |
| *自定义* | 用户自行添加的引擎 | 在 `config.json` → `custom_engines` 里配置（见下文）。 |

`engine: "auto"` 会按上表顺序自动尝试，某个引擎失败或不支持该语言方向时静默换下一个
（例如彩云只支持 中 / 英 / 日 / 韩，泰语、法语等会直接走 MyMemory）。

速度细节：失败过的引擎会**冷却 60 秒**并排到健康引擎之后，`auto` 模式不会每次输入都重复等它超时；长文本按句切块后**并发翻译**（最多 3 块同时进行、结果按原顺序拼接；彩云为尊重免费 token 限流仍顺序逐块）；重复内容命中内存 LRU 缓存（200 条）直接返回，不发网络请求。

## 自定义引擎

不用改代码就能接入开源的或第三方翻译引擎：在 `config.json` 的 `custom_engines` 里加一项并重启即可。
每项包含唯一的 `key`（小写字母开头，可含数字和下划线）、显示名 `name`、类型 `type` 以及该类型所需字段；
非法项或与内置引擎重名的项会被忽略。注册成功的引擎会出现在引擎菜单里，并排在 `auto` 回退链末尾。

| `type` | 对接对象 | 必填字段 |
| --- | --- | --- |
| `libretranslate` | [LibreTranslate](https://github.com/LibreTranslate/LibreTranslate)（开源，可自建或公共实例） | `url`（如 `http://localhost:5000`），可选 `api_key` |
| `deepl` | DeepL 官方 API（Free / Pro） | `api_key`；可选 `url`（不填则按 `:fx` 后缀自动选 Free / Pro 地址） |
| `openai` | 任意 OpenAI 兼容 `/chat/completions`：Ollama、LM Studio、vLLM、DeepSeek、OpenRouter 等 | `url`、`model`；可选 `api_key`（本地服务可留空） |
| `generic` | 任意 HTTP JSON 接口 | `url`、`method`（`GET`/`POST`），可选 `headers`、`body`、`response_path`、`lang_map` |

```json
{
  "custom_engines": [
    {
      "key": "libretranslate",
      "name": "LibreTranslate（本地）",
      "type": "libretranslate",
      "url": "http://localhost:5000"
    },
    {
      "key": "ollama",
      "name": "Ollama · Qwen2.5",
      "type": "openai",
      "url": "http://localhost:11434/v1",
      "model": "qwen2.5:7b"
    },
    {
      "key": "deepl",
      "name": "DeepL",
      "type": "deepl",
      "api_key": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx:fx"
    },
    {
      "key": "myapi",
      "name": "我的翻译接口",
      "type": "generic",
      "method": "POST",
      "url": "https://api.example.com/translate",
      "headers": { "Authorization": "Bearer {api_key}" },
      "body": { "q": "{text}", "source": "{src}", "target": "{tgt}" },
      "response_path": "data.translations.0.text",
      "api_key": "sk-xxx",
      "lang_map": { "zh-CN": "zh-CN", "zh-TW": "zh-TW" },
      "timeout": 8
    }
  ]
}
```

- **模板占位符**（`generic` 以及任意类型的 `url` / `headers` / `body`）：`{text}`、`{src}`、`{tgt}`、`{api_key}` 在发请求时替换；`response_path` 是响应 JSON 的点分路径（如 `translations.0.text`），省略时依次尝试 `translatedText` / `translation`。
- **语言代码**：`libretranslate` 自动映射 `zh-CN → zh`、`zh-TW → zt`、`fil → tl`；`deepl` 自动映射 `ZH-HANS` / `ZH-HANT` / `PT-BR` / `EN-US` 等，并在马来语、菲律宾语时自动跳过。任何引擎都可用 `lang_map` 覆盖语言代码。
- **超时**：可选 `timeout`（秒，默认 8，最大 60）。
- **安全提示**：`api_key` 以明文保存在 `config.json`，请勿把带密钥的配置提交到公开仓库。

## 语音识别引擎

语音输入（`F10`）的识别在 `config.json` 的 `speech` 段配置，支持内置 OpenAI 兼容引擎与多个自定义语音引擎：

```json
{
  "speech": {
    "engine": "auto",
    "openai": {
      "base_url": "https://api.openai.com/v1",
      "api_key": "",
      "model": "whisper-1",
      "language": "",
      "max_seconds": 60,
      "timeout": 60
    },
    "custom_engines": [
      {
        "key": "groq",
        "name": "Groq Whisper",
        "type": "openai",
        "url": "https://api.groq.com/openai/v1",
        "api_key": "gsk_xxx",
        "model": "whisper-large-v3",
        "max_seconds": 30
      },
      {
        "key": "funasr",
        "name": "本机 FunASR",
        "type": "generic",
        "url": "http://127.0.0.1:9000/asr",
        "fields": { "lang": "{language}" },
        "file_field": "audio",
        "response_path": "data.text",
        "max_seconds": 120
      }
    ]
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `speech.engine` | 首选语音引擎：`auto`（默认，按注册顺序选第一个可用）/ `openai` / 自定义引擎 `key`。 |
| `speech.openai.base_url` | OpenAI 兼容接口基址，自动补 `/audio/transcriptions`；`base_url` 指向本机（`127.0.0.1` / `localhost`）时可不填 `api_key`。 |
| `speech.openai.api_key` / `model` | API Key 与识别模型名（默认 `whisper-1`）。 |
| `speech.openai.language` | 识别语言提示（ISO 639-1，如 `zh` / `en`），空 = 自动检测；运行时优先用源语言映射值。 |
| `speech.openai.max_seconds` / `timeout` | 最长录音秒数（5~300，默认 60，到达上限自动结束并识别）与识别请求超时秒数（5~600，默认 60）。 |
| `custom_engines[].key` / `name` / `type` | 唯一标识（小写字母开头，`a-z0-9_`，2~32 位，不能与 `openai` 重名）/ 显示名 / `openai` 或 `generic`。 |
| `custom_engines[].url` / `api_key` / `model` | 接口地址（`http://` 或 `https://` 开头）；`openai` 类型需 `url` + `model` + `api_key` 或本机地址。 |
| `custom_engines[].headers` / `fields` / `file_field` / `response_path` | 仅 `generic`：自定义请求头、附加表单字段（值里的 `{language}` 替换为识别语言代码）、文件字段名（默认 `file`）、响应 JSON 取文本的点分路径（默认 `text`；响应不是 JSON 时按纯文本处理）。 |
| `custom_engines[].max_seconds` / `timeout` / `language` | 同内置引擎。 |

- 识别请求以 `multipart/form-data` 上传 `speech.wav`（`audio/wav`）；失败自动尝试下一个可用语音引擎。
- `api_key` 以明文保存在 `config.json`，请勿把带密钥的配置提交到公开仓库；云端语音识别会产生相应服务商费用，录音数据会上传到所配置的语音引擎。

## 配置

`config.json` 位于程序同目录（源码运行在 `src/`），首次运行自动生成：

```json
{
  "float_hotkey": "F9",
  "select_hotkey": "F8",
  "voice_hotkey": "F10",
  "source_lang": "zh-CN",
  "target_lang": "en",
  "direction_auto": true,
  "engine": "auto",
  "auto_send": true,
  "debounce_ms": 350,
  "popup_timeout_ms": 6000,
  "openai": { "base_url": "", "api_key": "", "model": "" },
  "window": { "width": 640, "pinned": false },
  "shortcut": { "name": "CC输入法", "icon": "" },
  "ui": { "lang": "auto", "theme": "apple" },
  "custom_engines": [],
  "speech": {
    "engine": "auto",
    "openai": {
      "base_url": "https://api.openai.com/v1",
      "api_key": "",
      "model": "whisper-1",
      "language": "",
      "max_seconds": 60,
      "timeout": 60
    },
    "custom_engines": []
  }
}
```

| 配置项 | 说明 |
| --- | --- |
| `float_hotkey` / `select_hotkey` | 浮窗 / 划词热键，默认 `F9` / `F8`，支持 `Ctrl+Alt+F9` 等组合键；也可在菜单「快捷键设置…」里录制修改。 |
| `voice_hotkey` | 语音输入热键，默认 `F10`：按一次开始录音、再按一次结束并识别；也可在「快捷键设置…」里修改（三个热键不能重复）。 |
| `source_lang` / `target_lang` | 翻译方向：`zh-CN` / `zh-TW` / `en` / `ja` / `ko` / `ms` / `fil` / `th` / `id` / `vi` / `fr` / `de` / `es` / `pt` / `ar` / `hi` / `tr` / `bn`（任意两种不同语言）。 |
| `direction_auto` | `true`（默认）：首次启动按 Windows 显示语言自动选翻译方向；手动选过方向后自动变为 `false` 并记住用户方向，可在菜单「翻译语言 ▸ 自动选择方向（跟随系统）」重新开启。 |
| `engine` | `auto` / `caiyun` / `mymemory` / `google` / `openai`，或任意 `custom_engines` 的 key。 |
| `auto_send` | 上屏后是否自动发送回车；也控制语音输入识别并翻译完成后是否自动上屏并回车。 |
| `debounce_ms` | 输入防抖毫秒数。 |
| `popup_timeout_ms` | 划词弹窗自动关闭毫秒数。 |
| `openai.*` | OpenAI 兼容接口配置，三项填齐才启用。 |
| `window.width` / `window.pinned` | 上次窗口宽度、是否钉住置顶。 |
| `shortcut.name` / `shortcut.icon` | 菜单创建的桌面快捷方式名称（不含 `.lnk`）与图标文件。 |
| `ui.lang` | 界面语言：`auto`（默认，跟随系统）/ `zh` / `en`。 |
| `ui.theme` | 界面风格：`apple`（默认，Apple 专业面板）/ `system`（跟随系统深浅色）/ `macaron` / `morandi` / `cyberpunk` / `gta6` / `pixel`。 |
| `custom_engines` | 用户自定义翻译引擎列表（见[自定义引擎](#自定义引擎)）。 |
| `speech.engine` | 首选语音引擎：`auto` 或 `openai` / 自定义语音引擎 key。 |
| `speech.openai.*` | OpenAI 兼容语音识别配置：`base_url`、`api_key`、`model`、`language`、`max_seconds`（5~300，默认 60）、`timeout`（5~600 秒，默认 60）。 |
| `speech.custom_engines` | 自定义语音引擎列表（`type = openai` 或 `generic`，见[语音识别引擎](#语音识别引擎)）。 |

## 界面风格

在托盘菜单 / 浮窗 ☰ 菜单的「界面风格」里选择，或直接改 `config.json` 的 `ui.theme`；浮窗与划词弹窗会立即切换并记住选择。菜单（含所有子菜单）统一为毛玻璃效果，会随所选风格切换配色（浅色 / 深色亚克力）。

![七套界面风格总览：Apple、跟随系统、马卡龙、莫兰迪、赛博朋克、GTA6、像素](docs/images/themes.png)

| 风格 | 外观 |
| --- | --- |
| `apple` | **Apple 风格（默认）** —— 浅灰专业面板 `#F5F5F7`、白色输入区、系统蓝 `#0071E3` 点缀、12px 圆角、Segoe UI 字体。 |
| `system` | **跟随系统** —— Windows 浅色时同 Apple 风格，深色时自动切换为 Apple 深色面板（`#1C1C1E` + `#0A84FF`），系统切换深浅色时实时跟随。 |
| `macaron` | 奶油粉白底、覆盆子色点缀、16px 大圆角。 |
| `morandi` | 暖灰米底、鼠尾草绿点缀、低饱和克制风。 |
| `cyberpunk` | 深空藏青底、霓虹青描边、荧光粉徽标。 |
| `gta6` | 落日渐变卡片（粉 → 橙 → 紫）、奶油色输入框、琥珀强调色。 |
| `pixel` | 8-bit 深蓝底、2px 硬边直角、NES 复古配色、等宽字体。 |

## 更新说明

1. 到 [Releases](https://github.com/leopeng79/cc-input/releases) 下载新版绿色版 zip 或安装版 exe；
2. 绿色版：解压覆盖旧目录（或解压到新目录），**保留原来的 `config.json`** 即可沿用全部设置、自定义引擎与主题；安装版：直接覆盖安装，已有 `config.json` 不会被覆盖；
3. 每个版本改了什么见 [CHANGELOG.md](CHANGELOG.md)。

## 路线图

- macOS / Linux 支持（需重写输入层，见[平台支持](#平台支持)）；
- 自定义引擎的图形化管理界面（目前改 `config.json`）；
- 更多界面风格与社区主题。

## 从源码构建

```bash
pip install -r src/requirements.txt pyinstaller
python src/build_green.py        # -> dist/CC输入法/        绿色版目录（PyInstaller onedir）
python src/build_installer.py    # -> dist/CC输入法-安装版.exe   单文件安装器（Tkinter 向导）
```

- 绿色版目录包含 `CC输入法.exe`、`config.json`、`使用说明.txt`（中文）、`Usage_EN.txt`（英文）；
- 安装器静默模式：`CC输入法-安装版.exe --silent --dir D:\CC输入法 [--shortcut-name 名称] [--no-shortcuts] [--no-launch]`，
  卸载：`CC输入法-安装版.exe --silent --uninstall [--dir D:\CC输入法]`；`--lang zh|en` 指定向导语言。

## 测试

```bash
cd src
python -m pytest tests -q                              # 单元测试 + 离屏 GUI 测试（网络用例自动跳过）
QA_LIVE=1 python -m pytest tests/test_live.py -q -s    # 可选：真实网络测试
python main.py --check                                 # 离屏自检（加 CC_CHECK_TRANSLATE=1 附带一次真实翻译探针）
```

## 项目结构

```text
cc-input/
├─ src/                     应用源码（纯 Python 核心 + PySide6 界面）
│  ├─ main.py               入口：托盘、菜单、热键、控制器
│  ├─ ui_float.py           浮窗（自绘图标、Emoji 面板、语音状态机、自适应高度、边框缩放）
│  ├─ ui_popup.py           划词弹窗
│  ├─ ui_history.py         翻译历史记录对话框（搜索 / 填入原文 / 复制译文 / 删除 / 清空）
│  ├─ ui_emoji.py           Emoji 表情选择面板（4 分类 × 24 个，8 列网格）
│  ├─ ui_hotkeys.py         快捷键设置对话框（浮窗 / 划词 / 语音）
│  ├─ engines.py            翻译引擎、语言注册表（18 种语言）、回退与缓存
│  ├─ speech.py             语音输入：winmm 录音 + OpenAI 兼容 / 自定义语音引擎识别
│  ├─ history.py            翻译历史记录存储（history.json 去重、上限 100、原子写）
│  ├─ i18n.py               中英文文案表与语言解析
│  ├─ config.py             默认配置与 JSON 读写
│  ├─ hotkey.py             全局热键线程（带候选回退链）
│  ├─ win_input.py          Windows 输入辅助（取词、粘贴、光标位置）
│  ├─ shortcut.py           .lnk 快捷方式创建（pylnk3）
│  ├─ autostart.py          启动文件夹快捷方式（不写注册表）
│  ├─ installer.py          Tkinter 安装向导 + 静默模式
│  ├─ build_green.py / build_installer.py
│  ├─ create_shortcut.py    命令行快捷方式工具
│  ├─ assets/               图标资源
│  └─ tests/                pytest 测试集（核心、引擎、离屏 GUI、i18n、语音、历史、live）
├─ docs/
│  ├─ DEVELOPMENT.zh-CN.md  开发者详细文档（中文）
│  └─ images/               README 截图
├─ .github/workflows/ci.yml Windows CI：pyflakes、pytest、--check
├─ CHANGELOG.md
└─ LICENSE (MIT)
```

## 说明与限制

- **仅支持 Windows** — 见[平台支持](#平台支持)。全局热键、剪贴板上屏、光标位置均依赖 Win32 API；macOS 与 Linux 暂不支持。
- **免费翻译接口由第三方提供**，可能限流或变更；`auto` 模式会自动回退到下一个引擎。
- **管理员权限窗口**：若目标窗口以管理员身份运行，Windows UIPI 可能阻止粘贴，此时请以相同权限运行 CC 输入法。
- **默认名称**：默认快捷方式与可执行文件使用中文产品名 `CC输入法`，可通过 `shortcut.name`、`--shortcut-name` 自定义。
- **语音输入需要先配置语音识别引擎**：在 `speech` 段填写 `api_key` 或指向本机识别服务，并保证麦克风与网络可用（本机服务除外）。本版本不自带离线语音识别模型，也不附带任何 API Key；云端识别可能产生服务商费用，录音数据会上传到所配置的语音引擎。
- **历史记录文件**：与 `config.json` 同目录的 `history.json` 保存你翻译过的原文与译文（最多 100 条），请勿把含敏感内容的目录分享给他人；删除该文件即可重置历史。
- **Emoji 显示**：面板使用 Windows 自带的 `Segoe UI Emoji` 字体，系统缺少该字体时可能显示为单色或方框。

## 版本与更新日志

版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)，每个版本的变更都记录在 [CHANGELOG.md](CHANGELOG.md)（Keep a Changelog 格式）；GitHub [Releases](https://github.com/leopeng79/cc-input/releases) 附带对应的版本说明与可下载安装包。

## 参与贡献

欢迎提 Issue 与 Pull Request。提交代码前请在 `src/` 下运行 `python -m pyflakes *.py tests/*.py` 与
`python -m pytest tests -q`；新增界面文案请同时补齐中文与英文（`src/i18n.py`）。

## 许可证

[MIT](LICENSE) © 2026 leopeng79
