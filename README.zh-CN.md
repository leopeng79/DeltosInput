<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg" />
  <img src="docs/images/logo.svg" alt="DeltosInput logo" width="120" />
</picture>

# DeltosInput

**边写边译，一键上屏。**

一款轻量、绿色（不写注册表）的 Windows 写作伴侣：打字时在旁边实时显示译文，按 `F8` 打开**即时翻译**（鼠标悬停单词弹出带音标的词典卡片，划选整句松手即出整句译文，支持**离线朗读**、女声 / 男声），按 `F10` 或点小麦克风说一段话（带倒计时）即可语音输入并翻译发送；一键清空、按顺序恢复最近 10 次文本、历史记录单击回填，让输入的内容不丢失。支持 18 种语言任意互译、Emoji 表情面板、7 套界面风格（默认 Apple 专业面板风格）、毛玻璃菜单、可插拔翻译与语音引擎（新增免费 **腾讯混元** 引擎）、离线 **Whisper small** 语音识别与 **Kokoro** 朗读——还可以在界面里几步添加自己的翻译引擎。

[English](README.md) · [功能特点](#功能特点) · [快速开始](#快速开始) · [使用方法](#使用方法) · [翻译引擎](#翻译引擎) · [自定义引擎](#自定义引擎) · [配置](#配置) · [从源码构建](#从源码构建) · [更新日志](CHANGELOG.md)

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-2563EB)
![Python](https://img.shields.io/badge/python-3.13%2B-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt%206)-41CD52?logo=qt&logoColor=white)
![Portable](https://img.shields.io/badge/portable-no%20registry-6B7280)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

![DeltosInput功能演示：边写边译、语音输入、清空与恢复、历史记录、即时翻译（悬停取词与划选整句）](docs/images/deltosinput-demo.gif)

## 为什么是 DeltosInput

用第二语言写作，思路常常断在「切到翻译网站 → 复制 → 粘贴 → 再切回来」这几步上。DeltosInput把翻译放回你正在打字的地方，并补上收尾所需的工具——全程不必离开键盘，也不必离开当前窗口。

**解决的痛点**

- **来回切窗口** —— 浮窗在光标旁弹出，左边输入、右边实时出译文，18 种语言任意方向互译。
- **复制粘贴的往返** —— 按 `Enter` 译文直接上屏到原窗口并可自动发送；按 `F8` 打开**即时翻译**后，鼠标悬停单词即出词典卡片（带音标），划选整句松手即出整句译文，任意程序里都能用。
- **不方便打字时** —— 按 `F10` 或点标题栏小麦克风开口说，红色倒计时提示剩余时间，识别结果自动填入并翻译。
- **想听发音** —— 弹窗上的小喇叭可朗读单词或译文（离线 Kokoro 声音，女声 / 男声可切换）。
- **误删、清空后的损失** —— 一键清空长文本；「恢复」按输入顺序找回最近 10 次文本；每次翻译都进历史记录，单击任意一条即可填回窗口重译。
- **免费引擎不稳定** —— 多引擎自动回退（腾讯混元 → 彩云 → Mozhi（Yandex）→ MyMemory → Google），也可从引擎下拉栏底部直接添加自己的引擎（DeepL、Azure Translator、Google Cloud Translation、LibreTranslate、Ollama、任意 OpenAI 兼容接口）。
- **安装与遮挡** —— 绿色免安装、不写注册表；窗口默认仅两行高，输入与译文两侧都会随内容自动增高（底部始终保留一行空余），可收起为标题栏，可钉住置顶并锁定位置与大小，不会被误拖动。

**一句话** —— 一款轻量的 Windows 写作伴侣：边写边译、开口即成文、文本不丢失。

## 为什么叫 DeltosInput

*Deltos*（古希腊语 **δέλτος**）是古希腊及后续地中海世界使用的可折叠书写板：在木板凹槽中涂抹蜂蜡（有时掺入颜料或植物油），用金属、骨质或木质尖笔刻写，再用平端刮平复用；合页一折，就是两块相对的书写面。放进「DeltosInput」的语境里，它自带三层贴切的隐喻：

- **即时草稿感** —— 像蜡版一样低成本试写、改写、涂抹重来；按下 Enter 之前，一切都可以推翻。
- **双面对照感** —— 合页开合的两块板面，正对应「原文 / 译文」「输入 / 预览」的左右双栏。
- **工具本位** —— 尖笔与板面构成的极简交互，比抽象图标更直接地讲清「输入 + 转换」这件事。

Logo 延续了同一幅画面：深色圆角板面上并列双栏、中央一支发光的尖笔，左侧是 **Δ**、右侧是 **λ**——*Deltos* 的首字母与中间字母。

## 功能特点

| | |
| --- | --- |
| **实时并排翻译** | 在浮窗里输入，停顿片刻右侧即显示译文。 |
| **一键上屏** | `Enter` 上屏并发送，`Ctrl+Enter` 仅上屏。 |
| **即时翻译（`F8`）** | 按 `F8` 打开 / 关闭即时翻译（屏幕中央 Toast 提示已打开 / 已关闭）。**悬停取词**：鼠标在任意程序的英文单词 / 中文词语上停留约 0.45 秒，光标旁弹出白色卡片，显示原文、音标与释义（Windows UI Automation 取词 + Win32 `Edit` 回退，并校验文字包围盒避免空白处误取词）；**划选整句**：拖选文字松手即弹出整句译文（同时写入历史记录）。卡片不抢焦点、宽度与高度随内容自适应，带**图钉**（固定后不自动关闭，可拖到屏幕任意位置）、**×** 关闭、**小喇叭朗读**与**女声 / 男声**切换；单词卡片 6 秒自动关闭，整句卡片按文本长度加时（基础 + 每字符 0.1 秒，最高 30 秒）。整句翻译显示期间悬停其他单词不会替换它、鼠标移开也不会关闭，单击别处才收起并恢复悬停取词。 |
| **离线朗读** | 弹窗上的小喇叭用内置 Kokoro 多语言模型朗读单词或译文（女声 / 男声，可在弹窗上直接切换并记住）。 |
| **语音输入（离线 / 云端）** | 点标题栏**小麦克风**图标或按 `F10` 开始录音——麦克风旁红色倒计时徽标实时显示剩余时间——再点一次或再按 `F10` 结束并识别。识别文本自动填入输入框（追加在已输入文字之后，不覆盖）并翻译；开启「自动发送」时译文直接上屏并回车。**本地离线**：内置 sherpa-onnx 运行时 + **Whisper small** 多语言量化识别模型 + **Kokoro** 朗读模型（离线完整包开箱即用；轻量包首次点麦克风弹出一键下载引导，约 720 MB，断点续传 + SHA256 校验），免费、免 API Key、录音不离开本机；**云端 / 自建**：任意 OpenAI 兼容接口（OpenAI / Groq / SiliconFlow / 本机 whisper 服务等）与自定义语音引擎，失败自动回退。最长录音时长由语音引擎的 `max_seconds` 决定，到达上限自动结束。 |
| **清空与恢复** | 标题栏**清空**图标一键清空输入框与译文，清空前文本自动存档；**恢复**图标按输入顺序找回最近 10 次文本，可连续点击逐步往前翻，当前正在输入的草稿会先存档、来回切换不丢内容；超过 10 次的更早记录到历史记录里找。每一步状态栏都有明确提示。 |
| **18 种语言任意互译** | 菜单按英文语言名首字母 A–Z 排列：العربية（阿拉伯语）、বাংলা（孟加拉语）、简体中文、繁體中文、English、Filipino（菲律宾语）、Français（法语）、Deutsch（德语）、हिन्दी（印地语）、Bahasa Indonesia（印尼语）、日本語、한국어、Bahasa Melayu（马来语）、Português（葡萄牙语）、Español（西班牙语）、ไทย（泰语）、Türkçe（土耳其语）、Tiếng Việt（越南语），源语言与目标语言可任选（306 个方向）。阿拉伯语等 RTL 语言自动右对齐。 |
| **翻译历史记录** | 以前翻译过的文本自动保存到 `history.json`（最多 100 条），菜单「历史记录…」或标题栏时钟图标打开：可搜索；**单击任意一条记录即可直接填回输入窗口并重新翻译**（对话框保持打开，便于继续挑选）；双击或点「填入原文」则填入后关闭；还可复制译文、删除单条或清空全部。 |
| **Emoji 表情面板** | 标题栏笑脸图标弹出 4 个分类（笑脸 / 手势 / 爱心与庆祝 / 符号与日常）× 24 个彩色 Emoji，点击插入光标处并参与翻译（翻译引擎保留 emoji）。 |
| **多引擎自动回退** | 腾讯混元 → 彩云小译 → Mozhi（Yandex）→ MyMemory → Google 自动依次回退；可选 OpenAI 兼容接口。 |
| **界面内添加自定义引擎** | 标题栏引擎下拉栏最底部（以及托盘菜单「翻译引擎」最底部）有 **＋ 自定义翻译引擎…**：从 11 个模板一键添加（DeepL Free、LibreTranslate、Ollama、OpenAI、Gemini、Groq、Mistral、OpenRouter、DeepSeek、Azure Translator、Google Cloud Translation），也可填写通用 HTTP 接口，点「测试连接」验证后保存即可生效——无需改 JSON，无需重启。 |
| **7 套界面风格** | 默认 **Apple 风格**（浅灰专业面板 + 白色输入区 + 系统蓝点缀），另有跟随系统深浅色、马卡龙色、莫兰迪色、赛博风、GTA6 风、像素风，托盘菜单实时切换。 |
| **毛玻璃菜单** | 主菜单与全部子菜单（翻译引擎、翻译语言、源/目标语言、界面语言、界面风格等）采用 Windows 亚克力背景模糊 + 半透明圆角面板，文字清晰可读。 |
| **中英文界面** | 简体中文 / English，默认跟随系统语言，可在托盘右键菜单实时切换。 |
| **首次启动按系统语言定方向** | 中文 Windows → 简体中文 → English；法语系统 → Français → English；English 系统 → English → 简体中文。手动选过方向后永久记住，不再被系统覆盖。 |
| **不挡页面的窗口形态** | **输入与译文两侧**都自适应高度：随输入行数 *和* 译文行数自动增高，底部始终保留 **一行空余**（2~8 行），任一侧清空即回落；可收起为标题栏、**钉住**置顶并锁定位置与大小（不会被误拖动）、取消钉住后可拖边框 / 四角缩放。标题栏按钮（钉住、折叠展开、清空、恢复、历史记录等）都不会影响你已输入的文本。 |
| **纯图标标题栏** | 地球（选择语言）、笑脸（Emoji）、小麦克风（语音输入，录音时旁显红色倒计时）、清空、恢复、引擎下拉、时钟（历史记录）、图钉（置顶并锁定位置）、收起 / 展开、☰ 菜单、✕（关闭），每个按钮悬停都有简洁提示。点 ☰ 即可弹出与托盘相同的菜单。 |
| **快捷键可录制修改** | 菜单「快捷键设置…」：三行分别录制浮窗 / 即时翻译开关 / 语音热键，校验冲突、一键恢复默认，保存即时生效；被占用自动回滚并提示（旧版配置里的 `select_hotkey` 启动时自动迁移为 `instant_hotkey`）。 |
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
<p align="center">
  <img src="docs/images/instant-word.png" alt="即时翻译：悬停单词弹出带音标与朗读的词典卡片" width="30%" />
  <img src="docs/images/instant-sentence.png" alt="即时翻译：划选整句弹出整句译文" width="38%" />
  <img src="docs/images/instant-pinned.png" alt="固定的即时翻译弹窗" width="30%" />
</p>

## 平台支持

| 平台 | 状态 | 说明 |
| --- | --- | --- |
| Windows 10 / 11（x64） | 支持 | [Releases](https://github.com/leopeng79/DeltosInput/releases) 提供绿色版 zip 与安装版 exe；源码运行需 Python 3.13+。 |
| macOS | 暂不支持 | 暂无 macOS 版本。输入层（`win_input.py`、`hotkey.py`、`autostart.py`、`shortcut.py`、`installer.py`）依赖 Win32 剪贴板、`SendInput`、`RegisterHotKey`、`.lnk` 快捷方式与 `.bat` 卸载器，需要重写 macOS 后端（NSPasteboard / CGEventTap + 辅助功能授权、LaunchAgents、签名公证的 `.app`）后才能支持，已列入 Roadmap。 |
| Linux | 暂不支持 | 同样依赖 Windows 专属输入层，暂无计划。 |

## 快速开始

### 方式 A — 直接下载（推荐普通用户）

到 [Releases](https://github.com/leopeng79/DeltosInput/releases) 页面下载最新版本，按需要选择一种安装包：

| 安装包 | 体积（约） | 语音输入与朗读是否开箱可用 | 需要联网 | 适合谁 |
| --- | --- | --- | --- | --- |
| `DeltosInput-v0.7.0-win64-portable.zip`<br>轻量绿色版 | 57 MB | 否 —— 首次点麦克风弹出一键下载本地语音运行时 + Whisper small 识别模型 + Kokoro 朗读模型（约 720 MB，之后离线可用）；也可改用云端 / 自建引擎 | 翻译需要；首次下载本地模型需要 | 想快速上手、在意体积、或主要用来翻译的用户（**推荐大多数用户**） |
| `DeltosInput-Setup-v0.7.0.exe`<br>轻量安装版 | 89 MB | 同上 | 同上 | 喜欢安装向导、开始菜单 / 桌面快捷方式的用户 |
| `DeltosInput-v0.7.0-win64-portable-offline.zip`<br>离线完整绿色版 | 642 MB | **是** —— 已内置 sherpa-onnx 运行时 + Whisper small 多语言量化模型 + Kokoro 朗读模型，解压即用 | 仅翻译需要；语音识别与朗读完全离线 | 需要开箱即用离线语音与朗读，或在内网 / 弱网环境使用的用户 |
| `DeltosInput-Setup-v0.7.0-offline.exe`<br>离线完整安装版 | 690 MB | **是**（同上） | 同上 | 需要离线语音与朗读 + 安装向导的用户 |

> 体积为压缩包近似值（精确大小与 SHA256 见 Release 页的 `SHA256SUMS.txt`）；支持 Windows 10 / 11（64 位）。
> Release 里的 `DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip`（约 11 MB）是轻量包首次下载本地语音时使用的运行时组件，由应用自动下载，**无需手动安装**。

**两种包怎么选？**

- **轻量包（推荐）**：下载小、启动快；翻译在线；语音输入第一次使用时在应用内一键下载本地语音运行时与模型（进度条、断点续传、SHA256 校验），下载完成后体验与离线包完全一致。
- **离线完整包**：运行时、识别模型与朗读模型直接打进压缩包 / 安装包，**解压即用、无需联网即可离线语音识别与朗读**；代价是包体大约多 585 MB，升级时需整包替换。

**注意事项**

- 语音模型为第三方开源权重：`sherpa-onnx` 运行时（Apache-2.0）、**Whisper small** 多语言 int8 量化模型（MIT，来源 `csukuangfj/sherpa-onnx-whisper-small`）与 **Kokoro v1.0** 多语言朗读模型（来源 `k2-fsa/sherpa-onnx`）。模型保存在程序目录 `models/` 下（可用 `speech.local.models_dir` 或环境变量 `DELTOS_MODELS_DIR` 更改位置），删除 `models/` 即移除本地模型。
- 轻量包首次下载模型需联网：识别模型默认从 `hf-mirror.com` 下载（失败自动回退 `huggingface.co`）、朗读模型来自 GitHub（`k2-fsa/sherpa-onnx` Releases）、运行时来自 GitHub Release；网络受限时可在 `config.json → speech.local.mirror` 填写镜像前缀（例如 `https://ghproxy.net/`），已下载的 `.part` 文件会自动续传。
- 离线完整包**升级时请整包替换**（保留自己的 `config.json` 即可沿用设置）；云端 / 自建语音引擎仍需自备 API Key 并联网。

### 方式 B — 从源码运行

```bash
git clone https://github.com/leopeng79/DeltosInput.git
cd DeltosInput/src
pip install -r requirements.txt
python main.py
```

需要 Python 3.13+，依赖 PySide6（Qt 6）、`requests`、`pywin32`、`pylnk3`（见 `src/requirements.txt`）。

## 使用方法

| 热键 | 作用 |
| --- | --- |
| `F9` | 显示 / 隐藏浮窗 |
| `F8` | 打开 / 关闭**即时翻译**（悬停单词弹出词典卡片，拖选文字松手弹出整句译文） |
| `F10` | 语音输入：按一下开始录音，再按一下结束并识别（识别文本自动填入并翻译，开启自动发送时直接上屏并回车） |
| `Enter` | 上屏并发送 |
| `Ctrl+Enter` | 仅上屏 |
| `Shift+Enter` | 输入框内换行 |
| `Esc` | 取消并隐藏（录音 / 识别中同样取消语音） |

**浮窗小技巧**

- 点击标题栏语言徽标（如 **`简体中文 ⇄ English`**）可一键反向；点击 **地球** 图标可分别选择 **源语言** 与 **目标语言**（18 种语言任意互译，共 306 个方向，按英文语言名首字母排列；阿拉伯语等 RTL 语言自动右对齐）；
- 点击标题栏 **笑脸** 图标弹出 Emoji 面板，点表情即可插入输入框光标处；点击 **时钟** 图标打开翻译历史记录；
- 点击标题栏 **小麦克风** 图标（或按 **`F10`**）开始语音输入：麦克风高亮，旁边红色倒计时徽标实时显示剩余时间（如 `0:17`），状态栏显示「● 聆听中 · 剩余 0:17（最长 0:20）— 再按 F10 或点麦克风结束」；再点一次麦克风或再按 `F10` 结束并识别，最长录音秒数由语音引擎的 `max_seconds` 决定，到达上限自动结束；如果已经输入了文字，识别结果会追加在后面而不是覆盖；
- 点 **清空**（退格带叉图标）一键清空长文本，点 **恢复**（回旋箭头图标）按输入顺序找回最近 10 次文本——可连续点击逐步往前翻，超过 10 条的更早记录到历史记录里找；
- 在历史记录里 **单击任意一条** 即可直接填回输入窗口并重新翻译（对话框保持打开，方便继续挑选）；双击或点「填入原文」则填入后关闭对话框；
- 点击标题栏 **☰ 菜单** 图标（时钟图标与 ✕ 之间）可直接在窗口内弹出完整菜单，不用再去找右下角托盘图标；浮窗收起成标题栏时该按钮仍在；
- **图钉** 勾选后始终置顶 **并锁定位置与大小**（不会被误拖动，也不能拖边框缩放）；再次点击取消钉住即可自由拖动和缩放；不勾选（默认）时点到浏览器会自动退到后面，不挡页面；
- **箭头** 把窗口收起为一条标题栏，再点恢复；未钉住时拖动任意边框或四角可调整大小；
- 标题栏上的按钮（钉住、折叠展开、清空、恢复、历史记录、Emoji、语言、引擎）都不会清空或重置你已输入的文本；只有 **清空**、`Esc` 和关闭窗口会清空输入（且文本仍会被「恢复」记住）；
- 窗口高度随输入行数 **和译文行数** 自动在 2~8 行之间增减，文字下方始终保留一行空余；任一侧清空后自动回落；
- 标题栏的 **引擎下拉栏** 可随时切换引擎，最后一项 **＋ 自定义翻译引擎…** 打开自定义引擎管理对话框（与托盘菜单「翻译引擎 ▸ 自定义翻译引擎…」相同）。

**托盘右键菜单**（按功能分组；托盘右键、浮窗标题栏 ☰ 按钮、浮窗空白处右键三处共用同一份菜单）：打开浮窗、**即时翻译（F8）**（可勾选）、**语音输入（F10）**、**历史记录…**、交换源语言/目标语言 ｜ 翻译引擎、翻译语言（源语言 / 目标语言，以及「自动选择方向（跟随系统）」）、**界面语言**、**界面风格** ｜ **快捷键设置…** ｜ 自动发送、开机自启动、创建桌面快捷方式 ｜ 使用帮助、打开配置文件、关于 DeltosInput ｜ 退出。

**快捷键设置**：菜单「快捷键设置…」打开对话框，三行分别为「边写边译浮窗」「即时翻译开关」「语音输入」；点击按键框后直接按下新的组合键即可录制（单键仅支持 `F1`–`F24`，字母 / 数字 / 空格等需搭配 `Ctrl` / `Alt` / `Shift` / `Win`；录制中按 `Esc` 取消）。三个热键不能重复，点「保存」立即重新注册全局热键；若该键已被其他程序占用，会回滚到原热键并给出提示。对话框配色跟随当前界面风格。

<p align="center">
  <img src="docs/images/hotkeys.png" alt="快捷键设置对话框" width="460" />
</p>

## 即时翻译（默认热键 `F8`）

按 `F8`（或勾选托盘 / ☰ 菜单里的「即时翻译」）打开或关闭即时翻译，屏幕中央会弹出约 1 秒的 Toast 提示「即时翻译已打开 / 已关闭」；状态保存在 `config.json → instant_enabled`（默认 `false`）。

- **悬停取词** —— 鼠标在任意程序的英文单词或中文词语上停留约 `instant_hover_ms`（默认 450 毫秒），光标旁弹出白色卡片：原文、音标（美 / 英）、释义，底部有**小喇叭**（朗读）与**女声 / 男声**切换。浏览器、邮件、PDF、聊天软件、编辑器均可使用（Windows UI Automation 取词 + Win32 `Edit` 回退；并用文字包围盒校验鼠标位置，空白处不会误取「最近的文字」）；点击别处或鼠标移开后卡片自动收起。
- **划选整句** —— 拖选一段文字松开左键，弹出整句译文卡片（同时写入历史记录）；卡片不抢焦点，译文可选中复制。
- **查看时间** —— 单词卡片按 `popup_timeout_ms`（默认 6 秒）自动关闭；整句卡片按文本长度加时：`基础 + 每字符 0.1 秒`，最高 30 秒（如 30 字约 9 秒、100 字约 16 秒），底部显示剩余秒数。
- **阅读时不被打断** —— 整句翻译进行中或未固定的整句卡片显示期间，悬停取词会被暂停：鼠标划过其他单词不会把整句译文替换成单词释义，鼠标移开也不会关闭整句卡片；单击别处才收起整句卡片并恢复悬停取词。点击取消后或新触发之后才到达的过期结果会被直接丢弃。
- **固定、拖动、关闭** —— 卡片右上角**图钉**可固定（不再自动关闭，底部显示「已固定 · 可拖动到任意位置」，按住卡片可拖到屏幕任意位置）；**×** 关闭。固定后的整句卡片不再屏蔽悬停取词，新结果会开在另一张卡片里。
- **朗读** —— 小喇叭用本地 Kokoro 模型朗读单词或译文（女声 / 男声，在卡片上切换并保存到 `speech.tts.voice`）；未安装朗读模型时会在屏幕中央提示原因。
- **引擎** —— 悬停取词使用有道词典免费接口（免 Key）；整句翻译使用当前翻译引擎及自动回退链。

<p align="center">
  <img src="docs/images/instant-word.png" alt="即时翻译单词卡片：音标、释义与朗读" width="300" />
  <img src="docs/images/instant-sentence.png" alt="即时翻译整句卡片" width="380" />
  <img src="docs/images/instant-toast.png" alt="即时翻译开关提示" width="200" />
</p>

> 再按一次 `F8` 关闭即时翻译会收起所有卡片。鼠标监听由后台线程轮询实现（开启时 40 ms 一次、关闭时 150 ms 一次），不使用低级鼠标钩子，不拖慢系统输入。

## 语音输入 · 清空与恢复 · 历史记录 · Emoji

### 语音输入（默认热键 `F10`）

1. **首次使用（轻量包）**：按 `F10` 或点标题栏 **小麦克风** 图标，会弹出「启用语音输入」引导——检测麦克风并显示状态，点「一键下载并启用（约 720 MB）」即可自动下载本地语音运行时、**Whisper small** 多语言量化识别模型与 **Kokoro** 朗读模型（进度条、断点续传、SHA256 校验、可取消），下载完成后自动开始录音；离线完整包已内置模型，直接可用。也可在引导或菜单「语音输入设置…」中改用云端 / 自建语音引擎（见下文「语音识别引擎」）；
2. 按 `F10` 或点击标题栏 **小麦克风** 图标：浮窗出现并开始录音，麦克风高亮，旁边红色倒计时徽标显示剩余时间（如 `0:17`），状态栏显示「● 聆听中 · 剩余 0:17（最长 0:20）— 再按 F10 或点麦克风结束」，底部提示「再按 F10 或点麦克风结束并识别 · Esc 取消」；
3. 再按一次 `F10`、再点一次麦克风，或到达语音引擎 `max_seconds` 上限自动结束：状态栏显示「语音识别中…」，识别文本自动填入输入框（追加在已输入文字之后，不覆盖）并立即翻译；
4. `auto_send = true`（默认）时译文直接上屏到唤起前的窗口并回车发送；`auto_send = false` 时只把识别文本与译文显示在浮窗里，由你确认后按 Enter 上屏。

<p align="center">
  <img src="docs/images/voice-recording.png" alt="语音录音中（小麦克风高亮并显示红色倒计时）" width="640" />
</p>

- 录音中按 Enter 不提交、按 Esc 取消并丢弃录音；识别中再按 `F10` 不重复触发；识别中按 Esc 取消会让结果作废（不回填、不上屏）。
- 录音格式 16 kHz / 16-bit / 单声道 WAV，使用 Windows 自带 `winmm`（`waveIn`）录制，不引入额外依赖。
- **最长录音时长由语音引擎决定**：每个语音引擎可配 `max_seconds`（5~300 秒，默认 60），录音到达上限自动结束并识别。
- 识别语言提示按当前源语言自动映射（`zh-CN` / `zh-TW` → `zh`、`fil` → `tl`，其余同码如 `ar` / `hi` / `tr` / `bn`），引擎的 `language` 字段可覆盖；留空表示自动检测。
- 支持多个语音引擎并自动回退：`speech.local`（本地离线 Whisper，免费、免 Key）、`speech.openai`（OpenAI / Groq / SiliconFlow / 本机 whisper 服务等任意 OpenAI 兼容接口）与 `speech.custom_engines`（`type = openai` 或 `generic` 通用 HTTP）；`speech.engine = auto` 时本地就绪则优先本地，其次已配置的云端引擎，失败自动尝试下一个可用引擎。
- **麦克风检测引导**：打开「启用语音输入」或菜单「语音输入设置…」会列出系统录音设备；如果录音时打不开麦克风，会弹出检查清单（麦克风是否插入并被系统识别、Windows 隐私设置是否允许桌面应用访问麦克风、是否被其他程序独占）并可直接跳到语音设置。
- **语音输入设置**（菜单「语音输入设置…」）：麦克风检测、本地模型状态 / 下载 / 删除 / 打开模型目录、朗读开关与声音（女声 / 男声）、首选语音引擎、OpenAI 兼容云端引擎的 `base_url` / `api_key` / `model` / `language` / `max_seconds` / `timeout`，保存即生效。

### 清空与恢复

- **清空**（标题栏退格带叉图标）：一键清空输入框与右侧译文；清空前文本自动存入恢复栈，状态栏提示「已清空 · 点「恢复」可找回刚才的文本」。
- **恢复**（标题栏回旋箭头图标）：按输入顺序找回上一次文本——可连续点击逐步往前翻；最多记住最近 **10** 次（相同文本不重复入栈）；切换前会把当前正在输入的草稿先存档，来回切换不丢内容；状态栏提示「已恢复上一次文本」。
- 恢复栈为空时，状态栏提示「没有可恢复的文本（更早的记录请到「历史记录」查看）」——超过 10 次的更早文本请到历史记录里找。
- 鼠标悬停在恢复按钮上，提示会显示当前可恢复条数（如「恢复上一次文本（可恢复 2 条，最多 10 条）」）。
- 任何标题栏按钮（钉住、折叠展开、清空、恢复、历史记录、Emoji、语言、引擎）都不会清空或重置你已输入的文本；只有 **清空**、`Esc` 与关闭窗口会清空输入（且文本仍会被「恢复」记住）。

### 历史记录

- 每次成功翻译（浮窗输入翻译、即时翻译划选整句）都会把「原文 / 译文 / 语言方向 / 引擎 / 时间」保存到 `history.json`（与 `config.json` 同目录，UTF-8 不转义中文，原子写入）。
- 最多保留 100 条；相同原文 + 相同方向只保留最新一条并置顶；原文或译文为空不记录。
- 菜单「历史记录…」或浮窗标题栏时钟图标打开对话框：支持搜索原文 / 译文；**单击任意一条记录**即可把该条原文填回浮窗（自动切换回当时的语言方向）并立即重新翻译，对话框保持打开便于继续挑选；双击条目或点「填入原文」则填入后关闭对话框；「复制译文」复制到剪贴板；「删除」删除选中条目；「清空全部」清空历史。
- 历史文件损坏时按空历史处理，不影响翻译；删除 `history.json` 即可重置历史。

### Emoji 表情

- 点击浮窗标题栏笑脸图标弹出 Emoji 面板：笑脸 / 手势 / 爱心与庆祝 / 符号与日常 4 个分类，每类 24 个（8 列 × 3 行）；点击任意表情插入输入框光标处并立即触发翻译。
- 翻译引擎（腾讯混元 / 彩云小译 / Mozhi / MyMemory / Google 等）实测会保留 emoji 原样输出；若某个自定义引擎丢弃 emoji，属于该引擎自身行为。
- 面板使用 Windows 自带的 `Segoe UI Emoji` 彩色字体，系统缺少该字体时可能显示为单色或方框。

## 翻译引擎

| key | 引擎 | 说明 |
| --- | --- | --- |
| `hunyuan` | 腾讯混元 | `auto` 首选。免费匿名网页接口（`translate.hunyuan.tencent.com`：匿名登录 → SSE 流式翻译），免注册、免 Key；`zh-CN` / `zh-TW` 映射为 `zh` / `zh-TW`，不支持孟加拉语 `bn`（按能力自动跳过）。第三方匿名接口，若上游变更会自动回退到下一个引擎。 |
| `caiyun` | 彩云小译 | 免费、免注册、速度快；仅支持 中 / 英 / 日 / 韩 互译；短时限流时自动回退下一个引擎。 |
| `mymemory` | MyMemory | 免费、免注册，支持全部 18 种语言。 |
| `google` | Google 免费 gtx 接口 | 免费、免注册，但视网络情况可能超时。 |
| `mozhi` | Mozhi（Yandex） | 免费、免注册，社区维护的公共引擎代理（当前为 Yandex）。支持全部 18 种语言任意方向；`zh-CN` / `zh-TW` 映射为 `zh`，`fil` → `tl`。尽力而为、无 SLA，实例不可用时 `auto` 自动回退。 |
| `openai` | OpenAI 兼容 | 自带接口：在 `config.json` 填 `openai.base_url` / `api_key` / `model` 后启用。 |
| *自定义* | 用户自行添加的引擎 | 在自定义引擎管理对话框里添加（引擎下拉栏 → **＋ 自定义翻译引擎…**），或在 `config.json` → `custom_engines` 里配置（见下文）。 |

`engine: "auto"` 会按 **腾讯混元 → 彩云 → Mozhi（Yandex）→ MyMemory → Google**（随后是自定义引擎）的顺序自动尝试，某个引擎失败或不支持该语言方向时静默换下一个
（例如彩云只支持 中 / 英 / 日 / 韩，泰语、法语等会直接走 Mozhi；混元会跳过孟加拉语）。

为什么是这些引擎？2026 年 12 月实测：Lingva 与公共 LibreTranslate 实例均已失效或被拒，Google gtx 在部分网络下超时，彩云短时内容易限流；而 MyMemory 与 Mozhi（Yandex）在全部 18 种语言上都能在约 0.5~1.5 秒内返回。若需要稳定质量或大用量，可在自定义引擎里用模板接入带 Key 的引擎（DeepL Free、Azure Translator F0、Google Cloud Translation、Gemini、Groq、Mistral、OpenRouter、DeepSeek 等），见[自定义引擎](#自定义引擎)。

速度细节：失败过的引擎会**冷却 60 秒**并排到健康引擎之后，`auto` 模式不会每次输入都重复等它超时；长文本按句切块后**并发翻译**（最多 3 块同时进行、结果按原顺序拼接；彩云为尊重免费 token 限流仍顺序逐块）；重复内容命中内存 LRU 缓存（200 条）直接返回，不发网络请求。

## 自定义引擎

**不需要手动改 JSON**。有两个入口可以打开自定义引擎管理对话框：

- 标题栏 **引擎下拉栏** 最底部的 **＋ 自定义翻译引擎…**；
- 托盘菜单（或 ☰ 菜单）→ **翻译引擎** → 最底部的 **自定义翻译引擎…**。

<p align="center">
  <img src="docs/images/engine-dialog.png" alt="自定义引擎管理对话框（DeepL Free 模板）" width="720" />
</p>

对话框用法：

1. **从模板添加** —— 在顶部模板栏选择一个模板，点「从模板添加」。接口地址、请求格式和语言映射都会自动填好，你只需补上自己的部分（API Key、模型名或本地地址）：
   | 模板 | 类型 | 免费额度（截至 2026-12，以服务商为准） |
   | --- | --- | --- |
   | DeepL Free | `deepl` | 每月 50 万字符，需绑卡，Key 以 `:fx` 结尾 |
   | LibreTranslate | `libretranslate` | 开源；可本机自建或指向自己的实例 |
   | Ollama | `openai` | 完全本地、免费，如 `http://127.0.0.1:11434/v1` + `qwen2.5:7b` |
   | OpenAI | `openai` | 按量付费（或任意兼容网关） |
   | Gemini | `openai` | 有免费层（带速率限制，Google AI Studio Key） |
   | Groq | `openai` | 有免费层（带速率限制） |
   | Mistral | `openai` | 有免费实验层（带速率限制） |
   | OpenRouter | `openai` | 带 `:free` 标签的模型（如 `openai/gpt-4o-mini` 或 `:free` 模型） |
   | DeepSeek | `openai` | 低价按量付费 |
   | Azure Translator | `generic` | F0 层：每月 200 万字符 |
   | Google Cloud Translation | `generic` | 每月 50 万字符免费额度 |
2. 或点 **＋** 新建空白项并选择类型：`libretranslate`、`deepl`、`openai`（任意 OpenAI 兼容 `/chat/completions`）或 `generic`（任意 HTTP JSON 接口）。
3. 按类型填写表单：`key`（唯一，小写字母 / 数字 / 下划线，不能与内置引擎重名）、显示名 `name`、`url`、`api_key`、`model`、`timeout`，`generic` 类型另有 `method`、`headers`、`body`、`response_path`、`lang_map`。
4. 点 **测试连接**：用表单里当前填写的值真实翻译一句 `Hello, how are you today?`（en → zh-CN），成功显示译文、失败给出具体原因，保存前就能确认配置可用。
5. 点 **保存**：写入 `config.json` → `custom_engines`，新引擎立即出现在引擎下拉栏和托盘菜单里；若它正是当前选中的引擎，会立刻生效并重新翻译。

**手动改 JSON** 仍然完全支持：`custom_engines` 里的配置在启动时加载。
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

语音输入（`F10`）的识别在 `config.json` 的 `speech` 段配置，支持**本地离线引擎**（`local`）、内置 OpenAI 兼容引擎（`openai`）与多个自定义语音引擎（日常使用推荐直接用菜单「语音输入设置…」修改，保存即生效）：

```json
{
  "speech": {
    "engine": "auto",
    "local": {
      "enabled": true,
      "models_dir": "",
      "language": "",
      "max_seconds": 60,
      "threads": 0,
      "mirror": ""
    },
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
    ],
    "tts": { "enabled": true, "voice": "female" }
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `speech.engine` | 首选语音引擎：`auto`（默认：本地就绪则优先 `local`，其次已配置的云端引擎）/ `local` / `openai` / 自定义引擎 `key`。 |
| `speech.local.enabled` | 是否启用本地离线语音引擎（默认 `true`；模型就绪时可用）。 |
| `speech.local.models_dir` | 模型根目录，空 = 程序目录下 `models/`（运行时在 `models/runtime/`，识别模型在 `models/whisper-small/`，朗读模型在 `models/kokoro-multi-lang-v1_0/`）；也可用环境变量 `DELTOS_MODELS_DIR` 覆盖。 |
| `speech.local.language` / `max_seconds` / `threads` | 识别语言提示（空 = 跟随源语言 / 自动检测）/ 最长录音秒数（5~300，默认 60）/ 识别线程数（`0` = `min(4, CPU 核数)`，1~16）。 |
| `speech.local.mirror` | 可选下载镜像前缀（如 `https://ghproxy.net/`），优先于默认下载源；也支持环境变量 `DELTOS_SPEECH_MIRROR`。 |
| `speech.tts.enabled` | 是否启用即时翻译弹窗朗读（小喇叭），默认 `true`。 |
| `speech.tts.voice` | 朗读默认声音：`female`（女声，默认）或 `male`（男声）；弹窗上的「女声 / 男声」按钮会实时切换并写回。 |
| `speech.openai.base_url` | OpenAI 兼容接口基址，自动补 `/audio/transcriptions`；`base_url` 指向本机（`127.0.0.1` / `localhost`）时可不填 `api_key`。 |
| `speech.openai.api_key` / `model` | API Key 与识别模型名（默认 `whisper-1`）。 |
| `speech.openai.language` | 识别语言提示（ISO 639-1，如 `zh` / `en`），空 = 自动检测；运行时优先用源语言映射值。 |
| `speech.openai.max_seconds` / `timeout` | 最长录音秒数（5~300，默认 60，到达上限自动结束并识别）与识别请求超时秒数（5~600，默认 60）。 |
| `custom_engines[].key` / `name` / `type` | 唯一标识（小写字母开头，`a-z0-9_`，2~32 位，不能与内置引擎 `local` / `openai` 重名）/ 显示名 / `openai` 或 `generic`。 |
| `custom_engines[].url` / `api_key` / `model` | 接口地址（`http://` 或 `https://` 开头）；`openai` 类型需 `url` + `model` + `api_key` 或本机地址。 |
| `custom_engines[].headers` / `fields` / `file_field` / `response_path` | 仅 `generic`：自定义请求头、附加表单字段（值里的 `{language}` 替换为识别语言代码）、文件字段名（默认 `file`）、响应 JSON 取文本的点分路径（默认 `text`；响应不是 JSON 时按纯文本处理）。 |
| `custom_engines[].max_seconds` / `timeout` / `language` | 同内置引擎。 |

- 识别请求以 `multipart/form-data` 上传 `speech.wav`（`audio/wav`）；失败自动尝试下一个可用语音引擎。
- **本地离线引擎**（`local`）：使用 sherpa-onnx 的 **Whisper small** 多语言 int8 量化模型（编码器 107.2 MB + 解码器 250.1 MB + 词表 0.8 MB，共约 358 MB；运行时约 12 MB），16 kHz 单声道 PCM 直接送入识别器，CPU 即可运行；完全离线、免 API Key、录音不上传。模型文件按固定 SHA256 校验，运行时与模型都存放在 `models/` 目录。
- **朗读**（`speech.tts`）：使用 **Kokoro v1.0** 多语言模型（`kokoro-multi-lang-v1_0`，压缩包约 334 MB / 解压约 470 MB，含中英文女声 / 男声），位于 `models/kokoro-multi-lang-v1_0/`。首次加载约 5~6 秒，之后每句合成约 1~2 秒；弹窗小喇叭异步播放，再次点击会打断上一段。首次下载总量（运行时 + 识别模型 + 朗读模型）约 720 MB。
- `api_key` 以明文保存在 `config.json`，请勿把带密钥的配置提交到公开仓库；云端语音识别会产生相应服务商费用，录音数据会上传到所配置的语音引擎。

## 配置

`config.json` 位于程序同目录（源码运行在 `src/`），首次运行自动生成：

```json
{
  "float_hotkey": "F9",
  "instant_hotkey": "F8",
  "instant_enabled": false,
  "instant_hover_ms": 450,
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
  "shortcut": { "name": "DeltosInput", "icon": "" },
  "ui": { "lang": "auto", "theme": "apple" },
  "custom_engines": [],
  "speech": {
    "engine": "auto",
    "local": {
      "enabled": true,
      "models_dir": "",
      "language": "",
      "max_seconds": 60,
      "threads": 0,
      "mirror": ""
    },
    "openai": {
      "base_url": "https://api.openai.com/v1",
      "api_key": "",
      "model": "whisper-1",
      "language": "",
      "max_seconds": 60,
      "timeout": 60
    },
    "custom_engines": [],
    "tts": { "enabled": true, "voice": "female" }
  }
}
```

| 配置项 | 说明 |
| --- | --- |
| `float_hotkey` / `instant_hotkey` | 浮窗 / 即时翻译开关热键，默认 `F9` / `F8`，支持 `Ctrl+Alt+F9` 等组合键；也可在菜单「快捷键设置…」里录制修改。旧版配置里的 `select_hotkey` 启动时自动迁移为 `instant_hotkey`。 |
| `instant_enabled` | 即时翻译是否开启（默认 `false`）；按 `F8` 或菜单勾选「即时翻译」实时切换并写回。 |
| `instant_hover_ms` | 悬停取词延迟毫秒数，默认 `450`（鼠标在同一位置停留超过该时长才取词）。 |
| `voice_hotkey` | 语音输入热键，默认 `F10`：按一次开始录音、再按一次结束并识别；也可在「快捷键设置…」里修改（三个热键不能重复）。 |
| `source_lang` / `target_lang` | 翻译方向：`zh-CN` / `zh-TW` / `en` / `ja` / `ko` / `ms` / `fil` / `th` / `id` / `vi` / `fr` / `de` / `es` / `pt` / `ar` / `hi` / `tr` / `bn`（任意两种不同语言）。 |
| `direction_auto` | `true`（默认）：首次启动按 Windows 显示语言自动选翻译方向；手动选过方向后自动变为 `false` 并记住用户方向，可在菜单「翻译语言 ▸ 自动选择方向（跟随系统）」重新开启。 |
| `engine` | `auto` / `hunyuan` / `caiyun` / `mymemory` / `google` / `mozhi` / `openai`，或任意 `custom_engines` 的 key。 |
| `auto_send` | 上屏后是否自动发送回车；也控制语音输入识别并翻译完成后是否自动上屏并回车。 |
| `debounce_ms` | 输入防抖毫秒数。 |
| `popup_timeout_ms` | 即时翻译弹窗基础自动关闭毫秒数（默认 6000）：悬停取词直接使用；划选整句在此基础上按文本长度增加（每字符 +100 毫秒，上限 30 秒）。 |
| `openai.*` | OpenAI 兼容接口配置，三项填齐才启用。 |
| `window.width` / `window.pinned` | 上次窗口宽度、是否钉住置顶。 |
| `shortcut.name` / `shortcut.icon` | 菜单创建的桌面快捷方式名称（不含 `.lnk`）与图标文件。 |
| `ui.lang` | 界面语言：`auto`（默认，跟随系统）/ `zh` / `en`。 |
| `ui.theme` | 界面风格：`apple`（默认，Apple 专业面板）/ `system`（跟随系统深浅色）/ `macaron` / `morandi` / `cyberpunk` / `gta6` / `pixel`。 |
| `custom_engines` | 用户自定义翻译引擎列表（见[自定义引擎](#自定义引擎)）。 |
| `speech.engine` | 首选语音引擎：`auto`（默认，本地优先）/ `local` / `openai` / 自定义语音引擎 key。 |
| `speech.local.*` | 本地离线语音：`enabled`、`models_dir`、`language`、`max_seconds`（5~300，默认 60）、`threads`、`mirror`（见[语音识别引擎](#语音识别引擎)）。 |
| `speech.openai.*` | OpenAI 兼容语音识别配置：`base_url`、`api_key`、`model`、`language`、`max_seconds`（5~300，默认 60）、`timeout`（5~600 秒，默认 60）。 |
| `speech.custom_engines` | 自定义语音引擎列表（`type = openai` 或 `generic`，见[语音识别引擎](#语音识别引擎)）。 |
| `speech.tts.enabled` / `speech.tts.voice` | 即时翻译弹窗朗读开关（默认 `true`）与默认声音（`female` 女声 / `male` 男声）。 |

## 界面风格

在托盘菜单 / 浮窗 ☰ 菜单的「界面风格」里选择，或直接改 `config.json` 的 `ui.theme`；浮窗与即时翻译弹窗会立即切换并记住选择。菜单（含所有子菜单）统一为毛玻璃效果，会随所选风格切换配色（浅色 / 深色亚克力）。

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

1. 到 [Releases](https://github.com/leopeng79/DeltosInput/releases) 下载新版绿色版 zip 或安装版 exe；
2. 绿色版：解压覆盖旧目录（或解压到新目录），**保留原来的 `config.json`** 即可沿用全部设置、自定义引擎、主题与已下载的 `models/` 本地语音模型；安装版：直接覆盖安装，已有 `config.json` 不会被覆盖；
3. 离线完整包升级时请**整包替换**（保留 `config.json` 即可）；轻量包与离线包可混用，已下载的 `models/` 目录可继续沿用；
4. 每个版本改了什么见 [CHANGELOG.md](CHANGELOG.md)。

## 路线图

- macOS / Linux 支持（需重写输入层，见[平台支持](#平台支持)）；
- 更多本地语音模型选项与流式识别；更多朗读声音与语言；
- 更多界面风格与社区主题。

## 从源码构建

```bash
pip install -r src/requirements.txt pyinstaller
python src/build_green.py        # -> dist/DeltosInput/        绿色版目录（PyInstaller onedir）
python src/build_installer.py    # -> dist/DeltosInput-安装版.exe   单文件安装器（Tkinter 向导）
```

- 绿色版目录包含 `DeltosInput.exe`、`config.json`、`使用说明.txt`（中文）、`Usage_EN.txt`（英文）；
- 安装器静默模式：`DeltosInput-安装版.exe --silent --dir D:\DeltosInput [--shortcut-name 名称] [--no-shortcuts] [--no-launch]`，
  卸载：`DeltosInput-安装版.exe --silent --uninstall [--dir D:\DeltosInput]`；`--lang zh|en` 指定向导语言。

## 测试

```bash
cd src
python -m pytest tests -q                              # 单元测试 + 离屏 GUI 测试（网络用例自动跳过）
QA_LIVE=1 python -m pytest tests/test_live.py -q -s    # 可选：真实网络测试
python main.py --check                                 # 离屏自检（加 CC_CHECK_TRANSLATE=1 附带一次真实翻译探针）
```

## 项目结构

```text
DeltosInput/
├─ src/                     应用源码（纯 Python 核心 + PySide6 界面）
│  ├─ main.py               入口：托盘、菜单、热键、控制器
│  ├─ ui_float.py           浮窗（自绘图标、Emoji 面板、语音状态机、自适应高度、边框缩放）
│  ├─ ui_popup.py           即时翻译卡片（单词 / 整句、固定、关闭、朗读、主题同步）
│  ├─ ui_toast.py           屏幕中央 Toast（即时翻译开关提示、通知）
│  ├─ ui_history.py         翻译历史记录对话框（搜索 / 填入原文 / 复制译文 / 删除 / 清空）
│  ├─ ui_engines.py         自定义引擎管理对话框（模板 / 表单校验 / 测试连接）
│  ├─ ui_speech.py          语音输入引导（一键下载本地模型）与语音设置对话框
│  ├─ ui_emoji.py           Emoji 表情选择面板（4 分类 × 24 个，8 列网格）
│  ├─ ui_hotkeys.py         快捷键设置对话框（浮窗 / 即时翻译开关 / 语音）
│  ├─ engines.py            翻译引擎、语言注册表（18 种语言）、回退与缓存
│  ├─ menu_glass.py         毛玻璃菜单（半透明 QSS + Windows 亚克力模糊）
│  ├─ win_blur.py           Win32 亚克力模糊 / 圆角（ctypes，无 Qt 依赖）
│  ├─ win_uia.py            光标处 UI Automation 取词 + Win32 Edit 回退
│  ├─ win_mouse.py          后台鼠标监听（悬停 / 划选 / 点击 / 移开事件）
│  ├─ dictionary.py         悬停单词的有道词典查询（音标 + 释义）
│  ├─ speech.py             语音输入：winmm 录音 + 麦克风检测 + 本地 / OpenAI 兼容 / 自定义语音引擎 + 朗读
│  ├─ local_speech.py       本地离线语音：sherpa-onnx 运行时、Whisper small 识别、Kokoro 朗读、模型下载器（续传 / 校验 / 镜像）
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
│  └─ tests/                pytest 测试集（核心、引擎、离屏 GUI、i18n、语音、历史、即时翻译、混元、朗读、live）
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
- **管理员权限窗口**：若目标窗口以管理员身份运行，Windows UIPI 可能阻止粘贴，此时请以相同权限运行 DeltosInput。
- **默认名称**：默认快捷方式（`DeltosInput.lnk`）与可执行文件（`DeltosInput.exe`）使用产品名，可通过 `shortcut.name`、`--shortcut-name` 自定义。
- **语音输入与朗读**：轻量包不含语音模型，首次点麦克风会引导一键下载本地模型（约 720 MB：运行时 + Whisper small + Kokoro 朗读，需联网），离线完整包已内置；本地识别完全离线、免费、免 API Key，但准确率取决于 Whisper small 量化模型（安静环境、清晰发音效果更好，背景噪声或口音较重时建议改用云端引擎）。朗读需要 `models/kokoro-multi-lang-v1_0/` 下的 Kokoro 模型，缺失时点小喇叭会提示原因。本软件不附带任何 API Key；云端识别可能产生服务商费用，录音数据会上传到所配置的语音引擎。
- **即时翻译**：悬停取词依赖 Windows UI Automation / Win32 `Edit` 文本接口，浏览器、Electron 应用、Office、PDF 阅读器与标准输入框均可用，但游戏或自绘界面中无可访问文本时无法取词。单词卡片使用有道词典免费接口；整句卡片使用当前翻译引擎。腾讯混元为匿名网页接口，若上游变更会自动回退到下一个引擎。
- **历史记录文件**：与 `config.json` 同目录的 `history.json` 保存你翻译过的原文与译文（最多 100 条），请勿把含敏感内容的目录分享给他人；删除该文件即可重置历史。
- **Emoji 显示**：面板使用 Windows 自带的 `Segoe UI Emoji` 字体，系统缺少该字体时可能显示为单色或方框。

## 版本与更新日志

版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)，每个版本的变更都记录在 [CHANGELOG.md](CHANGELOG.md)（Keep a Changelog 格式）；GitHub [Releases](https://github.com/leopeng79/DeltosInput/releases) 附带对应的版本说明与可下载安装包。

## 参与贡献

欢迎提 Issue 与 Pull Request。提交代码前请在 `src/` 下运行 `python -m pyflakes *.py tests/*.py` 与
`python -m pytest tests -q`；新增界面文案请同时补齐中文与英文（`src/i18n.py`）。

## 许可证

[MIT](LICENSE) © 2026 leopeng79
