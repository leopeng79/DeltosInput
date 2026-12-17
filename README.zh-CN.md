<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg" />
  <img src="docs/images/logo.svg" alt="CC 输入法 logo" width="120" />
</picture>

# CC 输入法

**边写边译，一键上屏。**

一款轻量、绿色（不写注册表）的 Windows 输入辅助工具：打字时在旁边实时显示译文，选中任意文字按一下热键即可划词翻译。支持 14 种语言任意互译、7 套界面风格（默认 Apple 专业面板风格）、毛玻璃菜单、可插拔翻译引擎。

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
| **14 种语言任意互译** | 简体中文、繁體中文、English、日本語、한국어、Bahasa Melayu、Filipino、ไทย、Bahasa Indonesia、Tiếng Việt、Français、Deutsch、Español、Português，源语言与目标语言可任选（182 个方向）。 |
| **多引擎自动回退** | 彩云小译 → MyMemory → Google 自动依次回退；可选 OpenAI 兼容接口；还可在配置里自行添加 LibreTranslate、DeepL、Ollama、任意 HTTP 接口等自定义引擎。 |
| **7 套界面风格** | 默认 **Apple 风格**（浅灰专业面板 + 白色输入区 + 系统蓝点缀），另有跟随系统深浅色、马卡龙色、莫兰迪色、赛博风、GTA6 风、像素风，托盘菜单实时切换。 |
| **毛玻璃菜单** | 主菜单与全部子菜单（翻译引擎、翻译语言、源/目标语言、界面语言、界面风格等）采用 Windows 亚克力背景模糊 + 半透明圆角面板，文字清晰可读。 |
| **中英文界面** | 简体中文 / English，默认跟随系统语言，可在托盘右键菜单实时切换。 |
| **首次启动按系统语言定方向** | 中文 Windows → 简体中文 → English；法语系统 → Français → English；English 系统 → English → 简体中文。手动选过方向后永久记住，不再被系统覆盖。 |
| **不挡页面的窗口形态** | 2~8 行自适应高度、收起为标题栏、钉住置顶（默认不置顶）、拖边框 / 四角缩放。 |
| **纯图标标题栏** | 地球（选择语言）、图钉（始终置顶）、箭头（收起 / 展开）、☰ 菜单、✕（关闭），悬停显示简洁提示；引擎下拉也有提示。点 ☰ 即可弹出与托盘相同的菜单。 |
| **快捷键可录制修改** | 菜单「快捷键设置…」：点击按键框直接按下新组合键录制，校验冲突、一键恢复默认，保存即时生效；被占用自动回滚并提示。 |
| **快捷方式可自定义** | 菜单一键创建桌面快捷方式，名称 / 图标可在配置里改。 |
| **绿色隐私** | 不写注册表、不装 Python，配置只存在本地 JSON。 |

<p align="center">
  <img src="docs/images/float-en.png" alt="English interface" width="49%" />
  <img src="docs/images/collapsed.png" alt="收起为标题栏" width="49%" />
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
| `CC-Input-v0.3.1-win64-portable.zip` | 绿色版压缩包 —— 解压到任意目录，双击 `CC输入法.exe` 即用，无需安装。 |
| `CC-Input-Setup-v0.3.1.exe` | 单文件安装向导（同样不写注册表），支持静默安装 / 卸载。 |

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
| `Enter` | 上屏并发送 |
| `Ctrl+Enter` | 仅上屏 |
| `Shift+Enter` | 输入框内换行 |
| `Esc` | 取消并隐藏 |

**浮窗小技巧**

- 点击标题栏语言徽标（如 **`简体中文 ⇄ English`**）可一键反向；点击 **地球** 图标可分别选择 **源语言** 与 **目标语言**（14 种语言任意互译，共 182 个方向）；
- 点击标题栏 **☰ 菜单** 图标（引擎下拉框与 ✕ 之间）可直接在窗口内弹出完整菜单，不用再去找右下角托盘图标；浮窗收起成标题栏时该按钮仍在；
- **图钉** 勾选后始终置顶；不勾选（默认）时点到浏览器会自动退到后面，不挡页面；
- **箭头** 把窗口收起为一条标题栏，再点恢复；拖动任意边框或四角可调整大小；
- 窗口高度随输入行数自动在 2~8 行之间增减。

**托盘右键菜单**（按功能分组；托盘右键、浮窗标题栏 ☰ 按钮、浮窗空白处右键三处共用同一份菜单）：打开浮窗、划词翻译、交换源语言/目标语言 ｜ 翻译引擎、翻译语言（源语言 / 目标语言，以及「自动选择方向（跟随系统）」）、**界面语言**、**界面风格** ｜ **快捷键设置…** ｜ 自动发送、开机自启动、创建桌面快捷方式 ｜ 使用帮助、打开配置文件、关于 CC ｜ 退出。

**快捷键设置**：菜单「快捷键设置…」打开对话框，点击「边写边译浮窗」或「划词翻译」的按键框后直接按下新的组合键即可录制（单键仅支持 `F1`–`F24`，字母 / 数字 / 空格等需搭配 `Ctrl` / `Alt` / `Shift` / `Win`；录制中按 `Esc` 取消）。点「保存」立即重新注册全局热键；若该键已被其他程序占用，会回滚到原热键并给出提示。对话框配色跟随当前界面风格。

<p align="center">
  <img src="docs/images/hotkeys.png" alt="快捷键设置对话框" width="460" />
</p>

## 翻译引擎

| key | 引擎 | 说明 |
| --- | --- | --- |
| `caiyun` | 彩云小译 | 默认首选，免费、免注册、速度快；仅支持 中 / 英 / 日 / 韩 互译；短时限流时自动回退下一个引擎。 |
| `mymemory` | MyMemory | 免费，支持全部 14 种语言。 |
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

## 配置

`config.json` 位于程序同目录（源码运行在 `src/`），首次运行自动生成：

```json
{
  "float_hotkey": "F9",
  "select_hotkey": "F8",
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
  "custom_engines": []
}
```

| 配置项 | 说明 |
| --- | --- |
| `float_hotkey` / `select_hotkey` | 浮窗 / 划词热键，默认 `F9` / `F8`，支持 `Ctrl+Alt+F9` 等组合键；也可在菜单「快捷键设置…」里录制修改。 |
| `source_lang` / `target_lang` | 翻译方向：`zh-CN` / `zh-TW` / `en` / `ja` / `ko` / `ms` / `fil` / `th` / `id` / `vi` / `fr` / `de` / `es` / `pt`（任意两种不同语言）。 |
| `direction_auto` | `true`（默认）：首次启动按 Windows 显示语言自动选翻译方向；手动选过方向后自动变为 `false` 并记住用户方向，可在菜单「翻译语言 ▸ 自动选择方向（跟随系统）」重新开启。 |
| `engine` | `auto` / `caiyun` / `mymemory` / `google` / `openai`，或任意 `custom_engines` 的 key。 |
| `auto_send` | 上屏后是否自动发送回车。 |
| `debounce_ms` | 输入防抖毫秒数。 |
| `popup_timeout_ms` | 划词弹窗自动关闭毫秒数。 |
| `openai.*` | OpenAI 兼容接口配置，三项填齐才启用。 |
| `window.width` / `window.pinned` | 上次窗口宽度、是否钉住置顶。 |
| `shortcut.name` / `shortcut.icon` | 菜单创建的桌面快捷方式名称（不含 `.lnk`）与图标文件。 |
| `ui.lang` | 界面语言：`auto`（默认，跟随系统）/ `zh` / `en`。 |
| `ui.theme` | 界面风格：`apple`（默认，Apple 专业面板）/ `system`（跟随系统深浅色）/ `macaron` / `morandi` / `cyberpunk` / `gta6` / `pixel`。 |
| `custom_engines` | 用户自定义引擎列表（见[自定义引擎](#自定义引擎)）。 |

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
│  ├─ ui_float.py           浮窗（自绘图标、自适应高度、边框缩放）
│  ├─ ui_popup.py           划词弹窗
│  ├─ engines.py            翻译引擎、语言注册表、回退与缓存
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
│  └─ tests/                pytest 测试集（核心、引擎、离屏 GUI、i18n、live）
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

## 版本与更新日志

版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)，每个版本的变更都记录在 [CHANGELOG.md](CHANGELOG.md)（Keep a Changelog 格式）；GitHub [Releases](https://github.com/leopeng79/cc-input/releases) 附带对应的版本说明与可下载安装包。

## 参与贡献

欢迎提 Issue 与 Pull Request。提交代码前请在 `src/` 下运行 `python -m pyflakes *.py tests/*.py` 与
`python -m pytest tests -q`；新增界面文案请同时补齐中文与英文（`src/i18n.py`）。

## 许可证

[MIT](LICENSE) © 2026 leopeng79
