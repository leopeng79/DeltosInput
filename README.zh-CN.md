<div align="center">

<img src="docs/images/logo.png" alt="CC 输入法 logo" width="88" />

# CC 输入法

**边写边译，一键上屏。**

一款轻量、绿色（不写注册表）的 Windows 输入辅助工具：打字时在旁边实时显示译文，选中任意文字按一下热键即可划词翻译。

[English](README.md) · [功能特点](#功能特点) · [快速开始](#快速开始) · [使用方法](#使用方法) · [配置](#配置) · [从源码构建](#从源码构建)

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
| **6 种语言、10 个方向** | 中文、English、日本語、한국어、Bahasa Melayu、Filipino，以中文为中心互译。 |
| **多引擎自动回退** | 彩云小译 → MyMemory → Google 自动依次回退；可选 OpenAI 兼容接口。 |
| **中英文界面** | 简体中文 / English，默认跟随系统语言，可在托盘右键菜单实时切换。 |
| **不挡页面的窗口形态** | 2~8 行自适应高度、收起为标题栏、钉住置顶（默认不置顶）、拖边框 / 四角缩放。 |
| **纯图标标题栏** | 地球（语言菜单）、图钉（钉住）、箭头（收起 / 展开）、✕（关闭），悬停显示名称。 |
| **快捷方式可自定义** | 菜单一键创建桌面快捷方式，名称 / 图标可在配置里改。 |
| **绿色隐私** | 不写注册表、不装 Python，配置只存在本地 JSON。 |

<p align="center">
  <img src="docs/images/float-en.png" alt="English interface" width="49%" />
  <img src="docs/images/collapsed.png" alt="收起为标题栏" width="49%" />
</p>

## 平台支持

| 平台 | 状态 | 说明 |
| --- | --- | --- |
| Windows 10 / 11（x64） | 支持 | [Releases](../../releases) 提供绿色版 zip 与安装版 exe；源码运行需 Python 3.13+。 |
| macOS | 暂不支持 | 暂无 macOS 版本。输入层（`win_input.py`、`hotkey.py`、`autostart.py`、`shortcut.py`、`installer.py`）依赖 Win32 剪贴板、`SendInput`、`RegisterHotKey`、`.lnk` 快捷方式与 `.bat` 卸载器，需要重写 macOS 后端（NSPasteboard / CGEventTap + 辅助功能授权、LaunchAgents、签名公证的 `.app`）后才能支持，已列入 Roadmap。 |
| Linux | 暂不支持 | 同样依赖 Windows 专属输入层，暂无计划。 |

## 快速开始

### 方式 A — 直接下载（推荐普通用户）

到 [Releases](../../releases) 页面下载最新版本：

| 安装包 | 说明 |
| --- | --- |
| `CC-Input-v0.1.0-win64-portable.zip` | 绿色版压缩包 —— 解压到任意目录，双击 `CC输入法.exe` 即用，无需安装。 |
| `CC-Input-Setup-v0.1.0.exe` | 单文件安装向导（同样不写注册表），支持静默安装 / 卸载。 |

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

- 点击标题栏的 **`中文 ⇄ English`** 徽标可一键反向；点击 **地球** 图标可选全部 10 个语言方向；
- **图钉** 勾选后始终置顶；不勾选（默认）时点到浏览器会自动退到后面，不挡页面；
- **箭头** 把窗口收起为一条标题栏，再点恢复；拖动任意边框或四角可调整大小；
- 窗口高度随输入行数自动在 2~8 行之间增减。

**托盘右键菜单**：打开浮窗、划词翻译、交换源语言/目标语言、翻译引擎、翻译语言、自动发送、开机自启动、创建桌面快捷方式、使用帮助、打开配置文件、关于 CC、**界面语言**、退出。

## 翻译引擎

| key | 引擎 | 说明 |
| --- | --- | --- |
| `caiyun` | 彩云小译 | 默认首选，免费、免注册、速度快；仅支持 中 / 英 / 日 / 韩 互译；短时限流时自动回退下一个引擎。 |
| `mymemory` | MyMemory | 免费，支持全部 6 种语言（含马来语、菲律宾语）。 |
| `google` | Google 免费 gtx 接口 | 免费，但视网络情况可能超时，保留为可选。 |
| `openai` | OpenAI 兼容 | 自带接口：在 `config.json` 填 `openai.base_url` / `api_key` / `model` 后启用。 |

`engine: "auto"` 会按上表顺序自动尝试，某个引擎失败或不支持该语言方向时静默换下一个。

## 配置

`config.json` 位于程序同目录（源码运行在 `src/`），首次运行自动生成：

```json
{
  "float_hotkey": "F9",
  "select_hotkey": "F8",
  "source_lang": "zh-CN",
  "target_lang": "en",
  "engine": "auto",
  "auto_send": true,
  "debounce_ms": 350,
  "popup_timeout_ms": 6000,
  "openai": { "base_url": "", "api_key": "", "model": "" },
  "window": { "width": 640, "pinned": false },
  "shortcut": { "name": "CC输入法", "icon": "" },
  "ui": { "lang": "auto" }
}
```

| 配置项 | 说明 |
| --- | --- |
| `float_hotkey` / `select_hotkey` | 浮窗 / 划词热键，默认 `F9` / `F8`，支持 `Ctrl+Alt+F9` 等组合键。 |
| `source_lang` / `target_lang` | 翻译方向：`zh-CN` / `en` / `ja` / `ko` / `ms` / `fil`。 |
| `engine` | `auto` / `caiyun` / `mymemory` / `google` / `openai`。 |
| `auto_send` | 上屏后是否自动发送回车。 |
| `debounce_ms` | 输入防抖毫秒数。 |
| `popup_timeout_ms` | 划词弹窗自动关闭毫秒数。 |
| `openai.*` | OpenAI 兼容接口配置，三项填齐才启用。 |
| `window.width` / `window.pinned` | 上次窗口宽度、是否钉住置顶。 |
| `shortcut.name` / `shortcut.icon` | 菜单创建的桌面快捷方式名称（不含 `.lnk`）与图标文件。 |
| `ui.lang` | 界面语言：`auto`（默认，跟随系统）/ `zh` / `en`。 |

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

## 参与贡献

欢迎提 Issue 与 Pull Request。提交代码前请在 `src/` 下运行 `python -m pyflakes *.py tests/*.py` 与
`python -m pytest tests -q`；新增界面文案请同时补齐中文与英文（`src/i18n.py`）。

## 许可证

[MIT](LICENSE) © 2026 leopeng79
