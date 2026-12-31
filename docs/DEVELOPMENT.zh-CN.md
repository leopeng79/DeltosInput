# DeltosInput（边写边译 · 即时翻译 · 语音输入 · 离线朗读 · 多引擎）v0.7.0

一个 Windows 桌面小工具：**打中文的同时在右侧实时看到译文**，按 Enter 一键把译文上屏发送；
**即时翻译**（默认 `F8` 开关）：鼠标悬停在英文单词 / 中文词语上约 0.45 秒，鼠标旁立即弹出翻译窗口显示原文、音标与释义；划选一段文字松开左键立即弹出译文；弹窗底部有小喇叭图标可朗读，声音可选女声 / 男声；开关时屏幕中央弹出约 1 秒的丝滑提示；
**按语音热键或点小麦克风说一段话（录音时显示倒计时），识别文本自动填入输入框并翻译发送**（内置**离线 Whisper small 语音识别 + Kokoro 离线朗读**：首次使用一键下载运行时与模型约 700 MB，之后断网可用、录音与朗读不出本机；也可改用云端 / 自建引擎，菜单「语音输入设置…」里检测麦克风、切换引擎与朗读声音）；
**一键清空长文本、按顺序恢复最近 10 次输入、历史记录单击回填**，按钮操作不会清空已输入的文字；
支持 **18 种语言**任意互译、**翻译历史记录**、**Emoji 表情面板**、带托盘、共享右键菜单、多引擎自动回退（新增免费 **腾讯混元** 引擎）；
**输入与译文两侧都随文本自动增高并保留一行空余**；**可在界面里添加自定义翻译引擎**（11 个模板 + 通用 HTTP，保存前可测试连接）。

> 说明：本版本是「按 `F9` 唤起浮窗输入」形态的 MVP（独立浮窗 + 全局热键），不是系统级 TSF 输入法。

---

## 一、环境要求

| 项目 | 要求 |
| --- | --- |
| 系统 | Windows 10 / 11（x64） |
| Python | 3.10 及以上（实测 3.13 与 3.14） |
| 依赖 | PySide6 ≥ 6.8、requests、pywin32、pylnk3（开机自启动与桌面快捷方式用） |

安装依赖：

```bash
python -m pip install -r requirements.txt
```

> **不想装 Python？** 直接用绿色版或安装版（见下一节），运行环境已打进 exe 里。

## 二、启动方式

三种方式任选其一，效果完全一样：

| 方式 | 操作 | 说明 |
| --- | --- | --- |
| ① 桌面快捷方式（推荐） | 双击桌面 `DeltosInput.lnk` | 目标 `pythonw.exe "…\src\main.py"`，工作目录 = 代码目录，图标 `assets/deltos.ico`，**无控制台窗口** |
| ② 批处理 | 双击 `src/start.bat` | 窗口标题 `DeltosInput`，等价于 `python main.py`（会留一个控制台窗口） |
| ③ 命令行 | 在 `src/` 目录执行 `python main.py` | 开发 / 排查时用，日志直接打在终端 |

**重建桌面快捷方式**（快捷方式丢了、或把项目挪了目录之后）：

```bash
python -m pip install pylnk3          # 只有重建快捷方式需要它（纯 Python 库）
cd "…/任务/2026-12-16-边写边译输入法/代码"
python create_shortcut.py             # 重新生成 %USERPROFILE%\Desktop\DeltosInput.lnk
```

脚本 `create_shortcut.py` 会用**当前解释器同目录的 `pythonw.exe`** 作目标，工作目录固定为代码目录，图标固定为 `assets/deltos.ico`，重复运行会覆盖同名快捷方式；输出会打印生成的 `.lnk` 路径、目标解释器与文件大小。

> **环境说明**：本机系统 PATH 上的 `python` 是 `C:\Python314\python.exe`（Python 3.14），Git Bash 里的 `python` 是 3.13；**两套解释器都已装好** PySide6 6.12.1 / requests / pywin32 / pylnk3，所以 `start.bat`、桌面快捷方式与命令行三种方式都能直接跑。
> 换一台机器时：`python -m pip install -r requirements.txt` 安装运行依赖；要重建快捷方式再额外 `python -m pip install pylnk3`（不重建快捷方式则不需要）。

启动后：

- 系统托盘出现 **DeltosInput** 图标（`assets/deltos.ico`）；
- 首次启动会直接弹出浮窗（方便看到界面）；
- 托盘气泡提示「DeltosInput已启动：F9 唤起浮窗，F8 即时翻译，F10 语音输入」（若发生回退则显示实际生效的键）；
- 托盘 tooltip 为 `DeltosInput（F9 浮窗 / F8 即时翻译 / F10 语音）`；
- 托盘右键菜单与浮窗右键菜单是**同一份**（见下文「右键菜单」）；双击托盘图标也能打开浮窗。

离屏自检（不显示界面，只验证图标/菜单/UI 对象能否正常构造）：

```bash
QT_QPA_PLATFORM=offscreen python main.py --check   # 退出码 0 表示通过
# 可选联网探针：额外真实翻译一句（zh-CN -> ms，走 MyMemory），验证引擎与网络栈
CC_CHECK_TRANSLATE=1 QT_QPA_PLATFORM=offscreen python main.py --check
```

绿色版 / 安装版同样支持（`set CC_CHECK_TRANSLATE=1 && DeltosInput.exe --check`），会多打印一行
`[check] translate: mymemory | <译文> | <耗时>ms`。

`--check` 同时做本地语音自检：检查菜单项「语音输入设置…」、`speech.list_microphones()`、`local_speech.status()` 字段与引导 / 设置对话框的构造与保存校验；若本机 `models/`（或 `DELTOS_MODELS_DIR` 指向的目录）已就绪，还会合成 0.2 秒静音 WAV 真实调用一次本地引擎，打印
`[check] local speech engine OK (model=whisper-small, silence_text=...)`；若朗读模型也就绪，还会合成一句「你好，欢迎使用。」并打印 `[check] local read-aloud OK (model=kokoro-multi-lang-v1_0, wav_bytes=...)`。想验证模型而不想放进程序目录，可临时指定 `DELTOS_MODELS_DIR=输出/qa_v080/models_test`。

## 二·补、绿色版与安装版（不写注册表、不装 Python）

给普通用户的两个「拿到就能用」的产物，都在 `任务/2026-12-16-边写边译输入法/dist/` 下：

| 产物 | 路径 | 怎么用 | 体积 |
| --- | --- | --- | --- |
| **绿色版**（文件夹） | `dist/DeltosInput/` | 双击 `DeltosInput.exe`；**整个文件夹拷到任意 Windows 电脑即可直接用**，不装 Python、不装依赖 | 124.51 MB（其中 `DeltosInput.exe` 4.82 MB） |
| **安装版**（单文件安装器） | `dist/DeltosInput-安装版.exe` | 双击 → 选目录 → 安装 → 完成；默认装到 `%LOCALAPPDATA%\Programs\DeltosInput` | 83.05 MB |

绿色版目录内容：

```
dist/DeltosInput/
  DeltosInput.exe        双击运行（窗口程序，无控制台）
  _internal/          PyInstaller 运行时：Python 解释器 + PySide6 + requests + 资源（含 assets/deltos.ico）
  config.json         默认配置（用户改配置就写这里，跟着文件夹走）
  使用说明.txt         给普通用户的使用说明（启动 / 配置 / 自启动 / 卸载）
```

- **便携**：配置写在 exe 同目录的 `config.json`（`config.py` 里 `sys.frozen` 时取 `os.path.dirname(sys.executable)`），拷走整个文件夹就连配置一起带走。
- **卸载**：删除整个 `dist/DeltosInput/` 文件夹即卸载；不写注册表、不写 `%APPDATA%`、不在系统目录留任何文件。
- **安装版**（`installer.py`，Tkinter 向导，纯标准库）做四件事：解压内嵌的绿色版到目标目录 → 在桌面和开始菜单建 `DeltosInput.lnk`（目标 = 安装目录的 `DeltosInput.exe`，图标 = exe 自带内嵌图标，工作目录 = 安装目录）→ 写一份 `卸载.bat` 到安装目录 → 可选「安装完成后立即启动」。
  - 覆盖安装会**保留已有的 `config.json`**（不覆盖用户配置）；
  - 不请求管理员权限（默认装到 `%LOCALAPPDATA%\Programs\DeltosInput`，当前用户可写）；
  - `卸载.bat` 只删除**目标指向本安装目录**的快捷方式（用 PowerShell 检查 `.lnk` 的 TargetPath，避免误删源码运行方式的快捷方式），然后延迟删除安装目录；
  - 也支持命令行静默：

    ```bat
    DeltosInput-安装版.exe --silent --dir D:\DeltosInput --no-shortcuts --no-launch
    DeltosInput-安装版.exe --silent --uninstall --dir D:\DeltosInput
    ```

- **开机自启动（两种形态都适用）**：菜单勾选「开机自启动（启动文件夹快捷方式）」，等价于在
  `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\DeltosInput.lnk` 创建快捷方式（绿色版目标 = `DeltosInput.exe` 自身；源码运行目标 = `pythonw.exe "main.py"`），取消勾选即删除该 `.lnk`。
  **全程不写注册表**（`autostart.py` 里已无 `winreg`，`grep -rn "winreg\|HKCU" src/*.py` 为 0 命中）。

### 自定义快捷方式（默认 = 当前的 `DeltosInput.lnk` → 绿色版 exe）

| 场景 | 怎么做 |
| --- | --- |
| 应用内一键创建（默认） | 托盘 / 浮窗右键菜单 → `创建桌面快捷方式`：按当前运行形态（绿色版 = `DeltosInput.exe`，图标 = exe 内嵌图标；源码 = `pythonw main.py`，图标 `assets/deltos.ico`）在桌面建 `DeltosInput.lnk` |
| 应用内自定义名称 / 图标 | 改 `config.json` 的 `shortcut` 段：`"shortcut": {"name": "CC翻译", "icon": "D:/icons/my.ico"}`，再点菜单 `创建桌面快捷方式` |
| 命令行完全自定义 | `python create_shortcut.py [--name 名称] [--target green\|source\|installer\|<exe路径>] [--icon 图标.ico] [--dir 输出目录]`；**不带参数 = 默认**：桌面 `DeltosInput.lnk` → `dist/DeltosInput/DeltosInput.exe` |
| 安装版自定义 | 安装向导「快捷方式名称」一栏可改（桌面与开始菜单都用它）；静默：`DeltosInput-安装版.exe --silent --dir D://DeltosInput --shortcut-name "CC翻译"`；卸载自动沿用安装时的名字（记录在安装目录 `.cc_install.json`），默认名 `DeltosInput` 不变 |

> 绿色软件：快捷方式只写 `.lnk` 文件（`pylnk3`），不写注册表。桌面原有的 `DeltosInput.lnk`（指向绿色版 exe）就是默认值，不会被任何操作改写，除非你自己用上面的方式覆盖。
>
> 绿色版 / 安装版的快捷方式**不写 `IconLocation`**，图标直接取 `DeltosInput.exe` 内嵌的新 logo：这样升级换图标后快捷方式跟着变，不会因为 Windows 图标缓存记住了 `_internal/assets/deltos.ico` 这个旧路径而继续显示旧图。若升级后桌面仍显示旧图，在桌面按 `F5` 刷新，或注销 / 重启资源管理器即可（或重新执行一次 `python create_shortcut.py`）。

### 如何重新构建（一条命令）

```bash
# 绿色版 → dist/DeltosInput/（约 38s）
C:\Python314\python.exe src\build_green.py

# 安装版 → dist/DeltosInput-安装版.exe（复用已有绿色版，约 19s；加 --rebuild-green 则先重打绿色版）
C:\Python314\python.exe src\build_installer.py
```

- 打包用 `C:\Python314\python.exe`（本机只有它装了 PyInstaller 6.22.3）；脚本会自动挑选装了 PyInstaller 的解释器，也可用环境变量 `CC_BUILD_PYTHON` 指定。
- 中间文件（work / spec）全部落在 `src/build_tmp/`，构建成功后自动清理，不污染 `src/` 根目录。
- 绿色版构建参数：`--windowed --onedir --name DeltosInput --icon assets/deltos.ico --add-data "assets;assets" --paths 代码 --hidden-import pylnk3` + 排除一堆用不到的 Qt 大件（QtWebEngine / QtQuick / QtQml / Qt3D / QtCharts / QtMultimedia / QtPdf / QtBluetooth 等）与标准库测试件。

### 发布包（GitHub Release 资产，两种形态 × 轻量 / 离线完整）

`GitHub发布/build_release.py` 一条命令产出 6 个 Release 资产到 `GitHub发布/release/`（中间产物在 `GitHub发布/release_build/`，不覆盖用户正在用的 `dist/DeltosInput`）：

| 资产 | 说明 |
| --- | --- |
| `DeltosInput-v{ver}-win64-portable.zip` | **轻量绿色版**：翻译在线；语音 / 朗读首次使用时引导一键下载运行时 + Whisper small + Kokoro 模型（约 700 MB）到 `models/` |
| `DeltosInput-Setup-v{ver}.exe` | **轻量安装版**：单文件安装器，同上，语音首次使用时下载 |
| `DeltosInput-v{ver}-win64-portable-offline.zip` | **离线完整绿色版**：内置 `models/runtime/`（sherpa-onnx 2.0.4）、`models/whisper-small/`（int8 三文件）与 `models/kokoro-multi-lang-v1_0/`（离线朗读模型），解压即用、断网可语音与朗读 |
| `DeltosInput-Setup-v{ver}-offline.exe` | **离线完整安装版**：内嵌运行时 + 模型的单文件安装器 |
| `DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip` | 本地语音运行时（PyPI 两个 wheel 的 `sherpa_onnx/` 运行文件合并，约 11.9 MB；轻量包首次下载用） |
| `SHA256SUMS.txt` | 以上资产的 SHA256 清单（`sha256sum -c` 兼容格式） |

```bash
# 准备/校验运行时 zip 与模型缓存（识别模型来自 csukuangfj/sherpa-onnx-whisper-small，int8 三文件，SHA256 校验；朗读模型为 k2-fsa/sherpa-onnx 的 kokoro-multi-lang-v1_0.tar.bz2 解压目录）
C:\Python314\python.exe GitHub发布\build_speech_assets.py

# 全量构建：轻量绿色版 → 轻量安装版 → 离线绿色版 → 离线安装版 → SHA256SUMS.txt
C:\Python314\python.exe GitHub发布\build_release.py
C:\Python314\python.exe GitHub发布\build_release.py --skip-offline   # 只出轻量包（调试用）
```

- 模型缓存：`GitHub发布/release_build/speech/whisper-small/`（`small-encoder.int8.onnx` 107.2 MB、`small-decoder.int8.onnx` 250.1 MB、`small-tokens.txt` 0.8 MB；`huggingface.co` 不通时从 `hf-mirror.com` 下载）、`GitHub发布/release_build/speech/kokoro-multi-lang-v1_0/`（离线朗读模型目录）；wheel 缓存在 `GitHub发布/release_build/speech/wheels/`。
- 离线包的 `models/` 结构 = `models/runtime/sherpa_onnx/…` + `models/whisper-small/small-*.onnx + small-tokens.txt` + `models/kokoro-multi-lang-v1_0/…`，与轻量包一键下载后的目录结构完全一致；`local_speech.status()` 只看这些文件是否存在且大小 / SHA256 对得上。
- `GitHub发布/upload_to_github.py` 的 `ASSETS` 列表与上述 6 个资产一一对应；`REPO_INFO.md` 记录每个版本的精确大小与 SHA256。

## 三、使用方法

### 1. 浮窗（默认热键 `F9`，单键）

标题栏从左到右：`DeltosInput · 边写边译` → **可点击的语言方向徽标**（如 `简体中文 ⇄ English`，点击即交换源语言/目标语言）→ 🌐 **语言**（地球图标，点开是「源语言 ▸ / 目标语言 ▸」两个子菜单，各列 18 种语言，当前项带勾）→ 😊 **Emoji**（笑脸图标，点开表情面板）→ 🎤 **语音输入**（小麦克风图标，录音时旁显红色倒计时徽标）→ **清空**（退格带叉图标）→ **恢复**（回旋箭头图标）→ 右侧 引擎下拉框 / 🕘 **历史记录**（时钟图标）/ 📌 **钉住**（图钉图标）/ **收起**（箭头图标）/ **菜单**（☰ 三条横线图标）/ **关闭**（✕ 图标）。所有功能按钮都用矢量图标、不占文字，鼠标悬停才显示简短提示（tooltip：`选择语言` / `插入 Emoji 表情` / `语音输入（F10）`（录音中变为 `结束录音并识别（F10）`）/ `清空输入` / `恢复上一次文本（可恢复 N 条，最多 10 条）` / `翻译引擎` / `历史记录` / `钉住（置顶并锁定位置）`（已钉住时 `取消钉住（已置顶并锁定位置）`）/ `收起为标题栏` / `菜单` / `关闭（Esc）`）。

> **菜单入口**：除了屏幕右下角托盘图标和窗口右键，标题栏的 **☰** 按钮也能直接弹出与托盘共用的那份菜单（菜单右对齐按钮右缘弹出，超出屏幕时由 Qt 自动收回；浮窗收起成细条时该按钮仍在）。

| 按键 | 作用 |
| --- | --- |
| `F9` | 显示 / 隐藏浮窗（显示时出现在鼠标附近，清空上一次内容） |
| 点击标题栏 `简体中文 ⇄ English` | 交换源语言 ↔ 目标语言（`⇄` 是双向箭头，鼠标悬停有高亮、手型光标），写回 `config.json` 并立即按新方向重译 |
| 点击标题栏 ☰（菜单图标） | 悬停提示「菜单」；在按钮下方弹出与托盘共用的菜单（常用操作 / 翻译引擎 ▸ / 翻译语言 ▸ / 界面语言 ▸ / 界面风格 ▸ / 快捷键设置… / 常规开关 / 帮助 / 退出） |
| 点击标题栏 🌐（地球图标） | 悬停提示「翻译语言（选择源语言 / 目标语言）」；点开是「源语言 ▸」「目标语言 ▸」两个子菜单，各自列出全部 18 种语言（按英文语言名首字母 A–Z 排列：阿拉伯语 / 孟加拉语 / 简体中文 / 繁體中文 / English / 菲律宾语 / 法语 / 德语 / 印地语 / 印尼语 / 日本語 / 韩语 / 马来语 / 葡萄牙语 / 西班牙语 / 泰语 / 土耳其语 / 越南语），当前项带勾；选到与另一侧相同的语言时两侧自动对调。选到阿拉伯语时输入框或预览区自动右对齐（RTL） |
| 点击标题栏 😊（笑脸图标） | 悬停提示「插入 Emoji 表情」；在按钮下方弹出 Emoji 面板（笑脸 / 手势 / 爱心与庆祝 / 符号与日常 4 个分类，每类 24 个），点任意表情插入输入框光标处并立即参与翻译（翻译引擎通常保留 emoji） |
| 点击标题栏 🕘（时钟图标） | 悬停提示「历史记录」；打开翻译历史记录对话框，可搜索并重新调用以前翻译过的文本；**单击任意一条即可填回浮窗并重新翻译**（对话框保持打开），双击或「填入原文」则填入后关闭（见下文「语音输入 · 清空与恢复 · 历史记录 · Emoji」） |
| 点击标题栏 🎤（小麦克风图标） | 悬停提示「语音输入（F10）」，录音中提示变为「结束录音并识别（F10）」；点击开始录音，麦克风高亮，旁边出现**红色倒计时徽标**（如 `0:17`，悬停提示「剩余录音时间 0:17（最长 0:20）」），再点一次结束并识别，与按 `F10` 等价 |
| 点击标题栏 清空（退格带叉图标） | 悬停提示「清空输入」；一键清空输入框与右侧译文，清空前文本自动存入恢复栈，状态栏提示「已清空 · 点「恢复」可找回刚才的文本」 |
| 点击标题栏 恢复（回旋箭头图标） | 悬停提示「恢复上一次文本（可恢复 N 条，最多 10 条）」，栈空时「恢复（暂无可恢复的文本）」；按输入顺序找回最近 10 次文本，可连续点击逐步往前翻；切换前当前草稿先存档，来回切换不丢内容；状态栏提示「已恢复上一次文本」 |
| `F10` | 语音输入：按一下开始录音（状态栏显示「● 聆听中 · 剩余 m:ss（最长 m:ss）— 再按 F10 或点麦克风结束」，麦克风旁显示红色倒计时徽标），再按一下结束并识别 → 识别文本**追加**到已输入文字之后并翻译（已有文字时追加、不覆盖）；`auto_send` 开启时译文直接上屏并回车。最长录音秒数由语音引擎的 `max_seconds` 决定，到达上限自动结束 |
| 点击 ︿ / ﹀（收起 / 展开图标） | 悬停提示「收起为标题栏」/「展开输入区」；点一下折叠成只剩标题栏的细条（高约 56px，不挡页面），再点还原 |
| 点击 📌（图钉图标，可勾选） | 悬停提示「钉住（置顶并锁定位置）」，已钉住时「取消钉住（已置顶并锁定位置）」；勾选 = 窗口**始终置顶并锁定位置与大小**（图钉变蓝，不能拖动窗口、也不能拖边框缩放）；不勾选（默认）= 点到浏览器等窗口后 DeltosInput 自动退到后面，不挡页面，可自由拖动与缩放；状态记入 `config.json` 的 `window.pinned` |
| 拖动窗口**边框 / 四角** | 未钉住时鼠标移到边缘会变成双向箭头，按住拖动即可自由调整宽高；宽度会记进 `config.json` 的 `window.width`；钉住（锁定）状态下禁用 |
| 直接输入文字 | 停手 350ms 后自动翻译，右侧实时出现译文 |
| `Enter` | 把译文粘贴回「唤起浮窗前的那个窗口」，并自动回车发送 |
| `Ctrl+Enter` | 仅粘贴译文，不发送回车 |
| `Shift+Enter` | 输入框内换行 |
| `Esc` | 隐藏浮窗，不上屏 |

要点：

- 浮窗**无边框、不占任务栏**；拖动顶部标题栏可以移动窗口。
- **默认只有两行输入的紧凑高度**（宽 640、高约 142px），不再一上来就占一大块屏幕；**输入侧与译文侧都参与自适应**（`_doc_height()` 统一量文档高度，`_fit_body()` 取 `max(输入所需, 译文所需)`，并在文字下方固定留 **1 行空余**）：输入变多（自动换行或 `Shift+Enter` 换行）或译文变长时窗口自动增高，任一侧清空后自动回落，最多显示 8 行（再多在各自区域内滚动）。输入区与预览区等高。
- **首次启动按系统语言给默认翻译方向**（`config.json` 的 `direction_auto`，默认 `true`）：中文 Windows → `简体中文 → English`；其他语言系统且本机语言在 18 种支持语言内 → `本机语言 → English`（如法语系统 `Français → English`、日语系统 `日本語 → English`、阿拉伯语系统 `العربية → English`）；English 系统或不在支持列表内的语言 → `English → 简体中文`。Windows 下读 `GetUserDefaultUILanguage()` 的完整 LANGID 按主语言 ID 映射（`i18n.language_code_from_langid`），非 Windows 退回 `locale`（`i18n.language_code_from_locale`）。**用户一旦手动改过方向**（点徽标交换、地球图标选语言、菜单里选源/目标语言或交换），`direction_auto` 自动变为 `false` 并一直沿用用户的方向，不再被系统语言覆盖；想恢复跟随系统，在菜单「翻译语言 ▸ 自动选择方向（跟随系统）」重新勾选即可。旧版配置（没有 `direction_auto` 字段）自动迁移：文件里已经是非默认方向的视为手动保留，否则视为跟随系统。
- **翻译方向可一键反向**：徽标默认 `简体中文 ⇄ English`；点一下变成 `English ⇄ 简体中文`（此时输入框占位文案变成 `Type English → Chinese on the right`，输入英文右侧出中文）；再点一下切回。18 种语言**任意两种互译**（18×17=306 个方向），语言显示名统一用中文表达（`阿拉伯语` / `孟加拉语` / `简体中文` / `繁體中文` / `English` / `菲律宾语` / `法语` / `德语` / `印地语` / `印尼语` / `日本語` / `韩语` / `马来语` / `葡萄牙语` / `西班牙语` / `泰语` / `土耳其语` / `越南语`），方便在菜单里一眼选择。**阿拉伯语（RTL）**：源语言或目标语言为阿拉伯语时，对应输入框 / 预览区自动右对齐，切回其他语言自动恢复左对齐。占位文案（精简到默认宽度与最小窗口宽度下都能完整显示）：`zh-CN → en` 为「输入中文，右侧显示英文…」（英文界面 `Type Chinese → English on the right`），`zh-CN → 其他` 为「输入中文，右侧显示译文…」（`Type Chinese → translation on right`），`en → zh-CN` 为「输入英文，右侧显示中文…」（`Type English → Chinese on the right`），其余方向为通用的「输入文本，右侧显示译文…」（`Type here → translation on the right`）；窗口被拖得更窄时 `_fit_placeholder_text()` 自动右侧省略（以 `…` 结尾），不会出现硬截断；底部状态栏超长文案同样省略并把完整内容放进悬停提示，提示栏放不下时自动隐藏。输入为空时点徽标只刷新徽标与状态「就绪」，不会发请求。
- 标题栏右侧下拉框可切换引擎（自动 / 腾讯混元 / 彩云小译 / Mozhi（Yandex） / MyMemory / Google / OpenAI 兼容 / 已配置的自定义引擎），**最底部是「＋ 自定义翻译引擎…」入口**（选中后还原原引擎并弹出自定义引擎管理对话框，`custom_engine_requested` 信号），切换后立刻用新引擎重译当前内容，并写回 `config.json`。
- 中文输入法**组词过程中**按 Enter 不会误触发上屏（用 `inputMethodEvent` 记录的 preedit 文本判断组词态，不依赖 `QInputMethod.isVisible()`——Windows 上中文输入法常驻时它恒为 True）。
- 状态栏右侧显示：`<实际命中的引擎> · <耗时>s`，失败时红色显示「翻译失败：<原因>」。
- 上屏时会临时占用剪贴板，粘贴完成后自动还原你原来的剪贴板文本。
- 目标语言与源语言相同时不请求翻译：预览直接显示原文，状态栏提示「目标语言与源语言相同」。

> ⚠️ **默认热键都是单键**，并且各自带「单键优先」的回退链：
> 浮窗 `F9 → F6 → F11 → Ctrl+Alt+F9`，即时翻译 `F8 → F7 → F4 → Ctrl+Alt+T`，语音 `F10 → F5 → Ctrl+Alt+V`。
> 某个键被其他程序占用（Win32 错误 1409）时，程序自动顺延到下一个候选，并在控制台与托盘气泡提示；
> 托盘菜单与 tooltip 也会刷新为实际生效的键。
> 本机实测：`F1 / F3 / F12` 已被占用，`F9 / F8 / F10` 可正常注册。
> 想换键改 `config.json` 的 `float_hotkey` / `instant_hotkey` / `voice_hotkey` 即可（例如 `F9`、`F10`、`Win+Shift+S`），也可在菜单「快捷键设置…」里录制（三行：浮窗 / 即时翻译 / 语音，三者不能重复）。旧版配置里的 `select_hotkey` 启动时自动迁移为 `instant_hotkey`。

### 2. 即时翻译（默认热键 `F8`，单键开关）

`F8`（或托盘 / 右键菜单勾选「即时翻译」）打开 / 关闭即时翻译功能；打开时屏幕中央弹出「即时翻译已打开」，关闭时弹出「即时翻译已关闭」，停留约 1 秒后淡出（淡入 + 轻微上浮，淡出 + 轻微下沉，`ui_toast.ToastWindow`）。状态保存在 `config.json` 的 `instant_enabled`（默认 `false`）。

打开后有两种触发方式：

1. **悬停取词**：把鼠标停在任意程序里的英文单词 / 中文词语上约 `instant_hover_ms`（默认 450ms），鼠标旁立即弹出翻译窗口：
   - 原文小字 + **音标行**（英文单词为 `美 /…/  英 /…/`，中文词语为拼音）+ 释义（多行，可滚动、可复制）；
   - 单词 / 中文词释义来自有道词典 JSON 接口（`dictionary.py`，无需 Key）；查不到时自动回退到当前翻译引擎（`translate_with_fallback`）；
   - 底部工具条：**小喇叭图标**（点击朗读该单词 / 原文）+ **「女声 / 男声」按钮**（点击切换朗读声音并保存到 `speech.tts.voice`，屏幕中央提示当前声音）。
   - 取词通过 Windows UI Automation 的 TextPattern（`win_uia.py`：RichEdit / 记事本 / 浏览器 / Office 等）；普通 Win32 `Edit` 控件（UIA 不提供 TextPattern）自动改用 `EM_CHARFROMPOS + WM_GETTEXT` 回退取词；带 `ES_PASSWORD` 的密码框一律跳过；取不到词时安静跳过，不弹窗。
2. **划选翻译**：用鼠标划选一段文字后松开左键（按下后移动超过 6 像素才算划选，单击不触发），立即弹出翻译窗口：
   - 程序模拟 `Ctrl+C` 取选中文本（会还原剪贴板），自动判断语言：中文 → 英文，其他语言 → 中文；
   - 主体大字号译文（可选中复制）+ 底部「<引擎> · <耗时>s · N 秒后自动关闭」+ 同样的喇叭朗读与女声 / 男声按钮；同时写入翻译历史记录；自动关闭时长随文本长度增加（见下方要点）。

要点：

- 弹窗**不抢焦点**（`WindowDoesNotAcceptFocus` + `WA_ShowWithoutActivating` + `WS_EX_NOACTIVATE`），不会打断你正在输入的位置。
- **外观与动态尺寸**：白色浮层卡片 + 柔和投影（`QGraphicsDropShadowEffect`，卡片四周留 18px 透明投影边距），16px 大圆角，滚动条为 6px 细条；宽度按内容在 220~420px 之间自适应（单个单词约 220px 宽、约 170px 高），正文高度随文本增长、超过 240px 后滚动。
- **固定与拖动**：标题行右侧有「图钉」按钮（固定后停止自动关闭、底部显示「已固定 · 可拖动到任意位置」，按钮高亮）和「×」关闭按钮；固定状态下按住卡片即可拖动到桌面任意位置；固定时来新的翻译结果会改用另一个弹窗显示（固定弹窗保持原内容不动），取消固定后恢复倒计时；隐藏弹窗时自动复位固定状态。
- **自动关闭**：单词悬停弹窗默认 6 秒后自动关闭（`popup_timeout_ms` 可调）；**划选整段翻译**按文本长度给足阅读时间：`popup_timeout_ms + max(原文长度, 译文长度) × 100ms`，上限 30 秒（`main._selection_timeout_ms`），底部显示对应的「N 秒后自动关闭」。
- **关闭规则**：单词悬停弹窗在鼠标单击别处（未在自身窗口上）或离开触发点约 80px 后立即收起；**未固定的整段翻译弹窗只在鼠标单击别处（或点「×」/ 按 F8 / 超时）时收起**，鼠标移开不会关闭，方便阅读。`MouseWatcher` 的 `on_click` / `on_leave` 分别发 `dismiss_popups("click")` / `dismiss_popups("leave")`，主控 `_on_dismiss_popups(reason)` 调 `_hide_unpinned_popups(keep_kind=...)`（`leave` 时保留 `select` 弹窗），固定弹窗不受影响。
- **整段翻译保护**：整段翻译进行中（`_selection_pending`）或未固定的整段翻译弹窗仍在显示时，悬停取词被忽略（`_hover_blocked()`），鼠标划过其他单词不会把整段译文替换成单词释义；单击别处取消当前整段翻译后，悬停取词才恢复。每次取词 / 划选 / 关闭都会递增 `_instant_seq`，过期或已被取消的在途结果直接丢弃；弹窗内容类型由 `PopupWindow.kind()`（`word` / `select`）标记，隐藏时复位。固定后的整段翻译弹窗不再屏蔽悬停取词（新结果照常进另一个弹窗）。
- 未固定时悬停取词与划选翻译共用同一个弹窗，新结果会覆盖旧内容；弹窗被固定时，新结果改在另一个弹窗显示，固定弹窗保持不动。
- **取词位置校验**：Chromium / Electron 控件的 UIA `TextRange::RangeFromPoint` 在空白处会返回「最近的文字」，因此 UIA 取词后用 `GetBoundingRectangles` 校验鼠标点是否落在文字包围盒内（容差 3px），不在则视为未命中；Win32 `Edit` 回退的 `EM_CHARFROMPOS` 同理，用 `EM_POSFROMCHAR` + 字体度量算出字符格再校验鼠标位置。
- 没取到选中文本时显示「未检测到选中的文本」，1.5 秒后自动关。
- 方向固定为「中文→英文 / 其他→中文」，**不受**菜单里「目标语言」设置影响。
- 朗读使用本地 Kokoro 离线模型（与语音输入共用 `models/` 目录；未安装时点小喇叭会在屏幕中央提示原因）；可在「语音输入设置…」里关闭朗读（`speech.tts.enabled`）或选择默认声音（女声 / 男声）。
- 鼠标监听由 `win_mouse.MouseWatcher` 后台线程轮询实现（40ms 一次；关闭即时翻译时降为 150ms 且不取词），不使用低级鼠标钩子，不阻塞系统输入。

### 3. 右键菜单（托盘右键 / 浮窗标题栏 ☰ 按钮 / 浮窗空白处右键共用）

输入框和预览区保留 QTextEdit 默认的编辑右键菜单；在标题栏或窗口空白处右键、或点标题栏的 **☰** 菜单按钮，弹出下面这份菜单（三处是**同一个** `QMenu` 实例，状态实时同步）。

| 菜单项 | 说明 |
| --- | --- |
| `打开边写边译浮窗（F9）` | 显示 / 隐藏浮窗，括号里是**实际生效**的热键 |
| `即时翻译（F8）` | 可勾选；打开 / 关闭即时翻译（悬停取词 + 划选翻译），括号里是实际生效的热键 |
| `⇄ 交换源语言/目标语言` | 与点击浮窗语言徽标等价 |
| `翻译引擎` ▸ | 互斥勾选：自动（智能回退）/ 腾讯混元 / 彩云小译 / Mozhi（Yandex） / MyMemory / Google / OpenAI 兼容 / 已配置的自定义引擎；分隔线下方是 `自定义翻译引擎…`（打开 `ui_engines.EngineManagerDialog`，保存后重建本子菜单并刷新浮窗下拉框） |
| `翻译语言` ▸ | 「源语言 ▸」「目标语言 ▸」两个子菜单，各自互斥勾选 **18 种语言**（按英文语言名首字母 A–Z 排列：阿拉伯语 / 孟加拉语 / 简体中文 / 繁體中文 / English / 菲律宾语 / 法语 / 德语 / 印地语 / 印尼语 / 日本語 / 韩语 / 马来语 / 葡萄牙语 / 西班牙语 / 泰语 / 土耳其语 / 越南语）；选到与另一侧相同的语言时两侧自动对调。分隔线下方是可勾选的 `自动选择方向（跟随系统）`：勾选后立即按系统语言套用默认方向（`engines.auto_direction_pair()`），手动改方向会自动取消勾选 |
| `界面语言` ▸ | 互斥勾选 `跟随系统` / `简体中文` / `English` |
| `界面风格` ▸ | 互斥勾选 `Apple 风格`（默认）/ `跟随系统` / `马卡龙色` / `莫兰迪色` / `赛博风` / `GTA6 风` / `像素风`，立即生效并写回 `config.json` 的 `ui.theme`；`跟随系统` 在 Windows 浅色时用 Apple 浅色、深色时自动切换为 Apple 深色 |
| `快捷键设置…` | 打开快捷键设置对话框：三行分别为「边写边译浮窗」「即时翻译开关」「语音输入」；点击按键框后直接按下新组合键录制（单键仅 F1–F24，其余需搭配 Ctrl / Alt / Shift / Win），Esc 取消录制，「恢复默认」回到 F9 / F8 / F10；保存后立即重新注册全局热键，若被占用或三者重复则**回滚并提示**（见下） |
| `语音输入设置…` | 打开 `ui_speech.SpeechSettingsDialog`：检测麦克风、查看 / 启用本地离线语音模型（Whisper small + Kokoro 朗读模型，显示就绪或缺失，支持下载 / 重新安装 / 取消 / 删除模型 / 打开模型文件夹）、朗读开关与声音（女声 / 男声）、切换首选语音引擎（自动 / 本地 / 云端 / 自定义），以及编辑云端语音接口（`base_url` / `api_key` / `model` / `language` / `max_seconds` / `timeout`）；保存即写回 `config.json` 并重新注册语音引擎，无需重启 |
| `语音输入（F10）` | 开始 / 结束语音输入，与按 `voice_hotkey` 等价；括号里是实际生效的语音热键。尚无任何可用语音引擎（轻量包首次使用）时，会先弹出「启用语音输入」引导对话框，一键下载并启用后自动开始录音 |
| `历史记录…` | 打开翻译历史记录对话框（见下文「语音输入 · 历史记录 · Emoji」） |
| `自动发送（上屏后按回车）` | 可勾选；关闭后 Enter 只上屏不发送回车 |
| `开机自启动（启动文件夹快捷方式）` | 可勾选；在 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\` 创建 / 删除 `DeltosInput.lnk`（**不写注册表**；绿色版目标 = `DeltosInput.exe`，源码运行目标 = `pythonw.exe "main.py"`） |
| `创建桌面快捷方式` | 立即在桌面创建指向当前程序的快捷方式：默认名 `DeltosInput.lnk`、用程序自带图标；名称 / 图标可在 `config.json` 的 `shortcut` 段自定义（`name` / `icon`），成功后托盘气泡提示。只写 `.lnk` 文件，不写注册表 |
| `使用帮助` | 列出全部快捷键与免费引擎说明 |
| `打开配置文件` | 用系统默认程序打开 `config.json` |
| `关于 DeltosInput` | 带 logo 的关于框：版本、当前引擎、翻译方向、热键 |
| `退出` | 停止热键线程并退出 |

菜单按功能分组并用分隔线隔开：常用操作 → 翻译与界面设置（子菜单）→ 快捷键设置 / 语音输入设置 → 常规开关 → 帮助 → 退出。

**毛玻璃菜单（`menu_glass.py` + `win_blur.py` + `themes.menu_qss`）**：主菜单与全部子菜单（翻译引擎 / 翻译语言 / 源语言 / 目标语言 / 界面语言 / 界面风格，以及浮窗地球图标的语言菜单、输入框与预览区的标准右键菜单）在创建后由 `menu_glass.install(menu, theme_getter)` 递归挂接：给每个 `QMenu` 设 `WA_TranslucentBackground` 并套上 `themes.menu_qss(风格)` 的半透明圆角样式（`rgba` 底色、1px 细描边、选中蓝底白字、分隔线、勾选项加粗）；每次弹出前（`aboutToShow`）按当时风格刷新样式表，并通过 `win_blur.enable_acrylic(int(menu.winId()), themes.glass_tint(风格))` 调用 `SetWindowCompositionAttribute(ACCENT_ENABLE_ACRYLICBLURBEHIND)` 开启 Windows 亚克力背景模糊（失败退回 `ACCENT_ENABLE_BLURBEHIND`；Win11 再请求系统圆角）。`win_blur.py` 为纯 ctypes、不依赖 Qt，可无头单测；离屏 / 非 Windows 下 `enable_acrylic` 返回 `False`，菜单仍保留半透明圆角样式。切换主题时 `menu_glass.refresh_style()` 递归刷新主菜单与浮窗语言菜单的样式表。`win_blur.py` 与 `themes.py` 不依赖 PySide6，可无头单测；`menu_glass.py` 负责 Qt 侧挂接。当前 Apple 风格菜单采用「极透 H」档：QSS 底色与亚克力着色全部透明（`rgba(..., 0)`，浅色 `248,248,250` / 深色 `30,30,32`），只保留纯亚克力模糊与 1px 描边，不叠加任何白色/深色蒙层；透明度档位实测对比图见 `输出/毛玻璃透明度对比/`。

**快捷键设置对话框（`ui_hotkeys.py`）**：模态对话框，样式跟随当前界面风格（`themes.dialog_qss`）。三行分别为「边写边译浮窗」「即时翻译开关」与「语音输入」；点击按键框进入录制态（蓝框高亮 + 「请按下快捷键…」），按下组合键即写入，`Esc` 取消录制；裸字母 / 数字 / 空格等单键会被拒绝并提示需搭配修饰键（避免抢占正常打字），与其它项重复也会提示。保存时 `AppController.apply_hotkeys()` 先校验 → 写配置 → 用**无回退链**方式重新注册（保证保存的键 = 生效的键）；若 `RegisterHotKey` 失败则恢复旧配置、按启动时的回退链重新注册并返回错误文案，对话框保持打开并弹窗提示。

切换引擎 / 翻译语言 / 界面语言 / 界面风格 / 点击徽标交换方向，都会立刻写回 `config.json`、同步浮窗的下拉框、语言徽标、主题与占位文案；浮窗可见且输入非空时**立即重译**。

### 4. 语音输入 · 清空与恢复 · 历史记录 · Emoji（v0.5.0 增强）

> 标题栏按钮（钉住、折叠展开、清空、恢复、历史记录、Emoji、语言、引擎等）都不会清空或重置已输入的文本；只有 **清空**、`Esc` 与关闭窗口会清空输入，且被清空的文本仍会被「恢复」记住（`_suppress_hide_reset` 控制程序化隐藏不触发输入清空）。

#### 语音输入（默认热键 `F10`）

1. **首次使用（轻量包）**：默认启用**本地离线语音**（`speech.local`，sherpa-onnx + Whisper small 多语言 int8 识别模型 + Kokoro 离线朗读模型）。轻量包未内置模型，首次按 `F10` 或点小麦克风时会弹出「启用语音输入」引导（`ui_speech.SpeechSetupDialog`）：自动检测麦克风（无麦克风时提示检查）、显示模型目录与约 700 MB 的体积，点「一键下载并启用」即在后台下载运行时与模型（进度条 + 速度、断点续传、逐文件 SHA256 校验、失败可重试 / 取消，也可手动把 `models/` 放到程序目录或点「打开模型文件夹」）；完成后自动开始录音。离线完整包的 `models/` 已内置，开箱即用；也可在引导里点「语音设置…」改用云端 / 自建引擎，或选「暂不启用」。
2. 按 `F10` 或点击标题栏 **小麦克风** 图标（或菜单「语音输入」）：浮窗出现并开始录音，麦克风高亮，旁边显示**红色倒计时徽标**（`_voice_countdown`，显示剩余秒数如 `0:17`，悬停提示「剩余录音时间 0:17（最长 0:20）」，由 `_tick_voice()` 每 100ms 计算 `remaining = ceil(max_seconds - elapsed)` 刷新），状态栏显示「● 聆听中 · 剩余 m:ss（最长 m:ss）— 再按 F10 或点麦克风结束」，底部提示「再按 F10 或点麦克风结束并识别 · Esc 取消」；
3. 再按一次 `F10`、再点一次麦克风（或到达语音引擎 `max_seconds` 上限自动结束）：状态栏显示「语音识别中…」，识别文本自动填入输入框（已有文字时由 `_merge_dictation` **追加**在后面，不覆盖用户已输入的内容）并立即翻译；
4. `auto_send = true`（默认）时译文直接上屏到唤起前的窗口并回车发送；`auto_send = false` 时只把识别文本与译文显示在浮窗里，由你确认后按 Enter 上屏。

要点：

- 录音中 Enter 不提交、Esc 取消并丢弃录音；识别中再按 `F10` 不重复触发；识别中按 Esc 取消会让结果作废（不回填、不上屏）。
- 录音格式 16 kHz / 16-bit / 单声道 WAV，通过 Windows 自带 `winmm`（`waveIn`，ctypes）录制，不引入额外依赖；麦克风打不开（未插入 / 被占用 / 隐私权限）时弹窗提示检查清单，并可直接点「打开语音设置…」重新检测。
- **最长录音时长由语音引擎决定**：每个语音引擎可配 `max_seconds`（5~300 秒，默认 60），录音到达上限自动结束并识别；没有任何可用语音引擎时按 `F10` 先弹引导对话框（见上），不会只在状态栏报错。
- 识别语言提示按当前源语言自动映射 ISO 639-1（`zh-CN` / `zh-TW` → `zh`、`fil` → `tl`，其余同码，如 `ar` / `hi` / `tr` / `bn`），引擎的 `language` 字段可覆盖；留空表示自动检测。本地引擎通过 `language_candidates` 传入提示语言（Whisper 支持的语言才传，未知语言自动跳过，交给模型自动检测）。
- **本地离线引擎优先**：`speech.engine = auto`（默认）时 `local` 排在 `openai` 与自定义引擎之前，本地模型未就绪或未启用时自动跳过，回退到已配置的云端 / 自建引擎；也可在「语音输入设置…」里固定首选引擎。
- 支持多个语音引擎与自动回退：`speech.local`（离线 Whisper）、`speech.openai`（OpenAI / Groq / SiliconFlow / 本机 whisper 服务等任意 OpenAI 兼容接口）与 `speech.custom_engines`（`type = openai` 或 `generic` 通用 HTTP），`speech.engine` 指定首选，失败自动尝试下一个可用引擎。
- 本地识别：Whisper small 比 base 明显更准（中英文短句 / 长句识别率更高）；首次加载模型约 1~2 秒（按模型目录 + 线程数缓存识别器，同一进程内只加载一次），录音与识别全程在本机完成，不联网、不需要 API Key。
- 本地朗读：`speech.tts` 控制是否启用与默认声音（`female` 女声 / `male` 男声）；Kokoro 模型首次加载约 5~6 秒（按模型目录 + 线程数缓存），之后每句合成约 1~2 秒；弹窗上的喇叭按当前弹窗的朗读文本合成并异步播放（`speech.play_wav`，Windows `PlaySoundW`），再次点击会打断上一段；失败时屏幕中央提示原因。

#### 清空与恢复（v0.5.0 新增）

- **清空**（标题栏退格带叉图标，`clear_input()`）：一键清空输入框与右侧译文；清空前文本自动存入恢复栈（`_remember_text`），状态栏提示「已清空 · 点「恢复」可找回刚才的文本」。
- **恢复**（标题栏回旋箭头图标，`restore_recent()`）：按输入顺序找回上一次文本——可连续点击逐步往前翻；恢复栈 `_recent_texts` 最多保存最近 **10** 次（相同文本不重复入栈，去重置顶），`_restore_index` 记录当前翻到的位置；切换前会把当前正在输入的草稿先存档，来回切换不丢内容；状态栏提示「已恢复上一次文本」。
- 恢复栈为空时状态栏提示「没有可恢复的文本（更早的记录请到「历史记录」查看）」；超过 10 次的更早文本在历史记录里找。
- 恢复按钮悬停提示随可恢复条数变化：`float.tip.restore_count`（如「恢复上一次文本（可恢复 2 条，最多 10 条）」）、`float.tip.restore_empty`（「恢复（暂无可恢复的文本）」）。
- 上屏（`Enter` / `Ctrl+Enter`）与清空前的文本同样会进入恢复栈；测试见 `tests/test_text_tools.py`。

#### 历史记录

- 每次成功翻译（浮窗输入翻译、即时翻译划选）都会把「原文 / 译文 / 语言方向 / 引擎 / 时间」保存到 `history.json`（与 `config.json` 同目录，绿色便携；UTF-8 不转义中文，原子写入）。
- 最多保留 100 条；相同原文 + 相同方向只保留最新一条并置顶；原文或译文为空不记录。
- 入口：菜单「历史记录…」或浮窗标题栏 🕘 时钟图标。对话框支持搜索原文 / 译文；**单击任意一条记录**（`HistoryDialog.entry_activated` 信号，`main._on_menu_history` 接住）即把该条原文填回浮窗（自动切换回当时的语言方向）并立即重新翻译，对话框保持打开便于继续挑选；双击条目或点「填入原文」则填入后关闭对话框；「复制译文」把译文复制到剪贴板（按钮短暂显示「已复制」）；「删除」删除选中条目；「清空全部」清空历史。
- 历史文件损坏或格式不识别时按空历史处理，不影响翻译功能；删除 `history.json` 即可重置历史。

#### Emoji 表情

- 点击浮窗标题栏 😊 笑脸图标弹出 Emoji 面板：笑脸 / 手势 / 爱心与庆祝 / 符号与日常 4 个分类，每类 24 个（8 列 × 3 行）；点击任意表情插入输入框光标处并立即触发翻译。
- 翻译引擎（彩云小译 / MyMemory / Google 等）实测会保留 emoji 原样输出；若某个自定义引擎丢弃 emoji，属于该引擎自身行为。
- 面板使用 Windows 自带的 `Segoe UI Emoji` 彩色字体，系统缺少该字体时可能显示为单色或方框。

## 四、配置（`src/config.json`）

首次运行自动生成；缺失字段一律用默认值补齐。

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
  "openai": {"base_url": "", "api_key": "", "model": ""},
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
    "tts": {"enabled": true, "voice": "female"},
    "openai": {
      "base_url": "https://api.openai.com/v1",
      "api_key": "",
      "model": "whisper-1",
      "language": "",
      "max_seconds": 60,
      "timeout": 60
    },
    "custom_engines": []
  },
  "window": {"width": 640, "pinned": false},
  "shortcut": {"name": "DeltosInput", "icon": ""},
  "ui": {"lang": "auto", "theme": "apple"}
}
```

| 字段 | 说明 |
| --- | --- |
| `float_hotkey` | 浮窗热键，默认 `F9`（单键）；也可写 `F10`、`Ctrl+Alt+F9`、`Win+Shift+S`；可在菜单「快捷键设置…」里录制修改 |
| `instant_hotkey` | 即时翻译开关热键，默认 `F8`（单键）；可在菜单「快捷键设置…」里录制修改。旧版配置里的 `select_hotkey` 启动时自动迁移为 `instant_hotkey` |
| `instant_enabled` | 即时翻译是否默认开启，默认 `false`；按 `F8` 或菜单勾选「即时翻译」会实时切换并写回 |
| `instant_hover_ms` | 悬停取词延迟毫秒数，默认 `450`（鼠标在同一位置停留超过该时长才取词） |
| `voice_hotkey` | 语音输入热键，默认 `F10`（单键）；按一次开始录音、再按一次结束并识别；可在菜单「快捷键设置…」里录制修改（三个热键不能重复） |
| `source_lang` | 浮窗的源语言，默认 `zh-CN`（与 `target_lang` 组成翻译方向，点徽标或菜单「⇄ 交换源语言/目标语言」可互换） |
| `target_lang` | 浮窗的目标语言，默认 `en`；可选 `zh-CN` / `zh-TW` / `en` / `ja` / `ko` / `ms` / `fil` / `th` / `id` / `vi` / `fr` / `de` / `es` / `pt` / `ar` / `hi` / `tr` / `bn` |
| `direction_auto` | 是否按系统语言自动选默认翻译方向，默认 `true`（首次启动生效；手动改过方向后自动写为 `false` 并保留用户方向）。旧版配置没有该字段时自动迁移：非默认方向视为 `false`，默认方向 / 未写方向视为 `true` |
| `engine` | `auto` / `hunyuan` / `caiyun` / `mozhi` / `mymemory` / `google` / `openai`，或 `custom_engines` 中自定义引擎的 `key` |
| `auto_send` | Enter 上屏后是否自动发送回车；也控制语音输入识别并翻译完成后是否自动上屏并回车 |
| `debounce_ms` | 输入防抖毫秒数 |
| `popup_timeout_ms` | 即时翻译弹窗基础自动关闭毫秒数（默认 6000）：悬停取词直接使用；划选整段翻译在此基础上按文本长度增加（每字符 +100ms，上限 30 秒） |
| `openai.*` | OpenAI 兼容翻译接口配置，三项都填齐才会启用 |
| `custom_engines` | 自定义翻译引擎列表（LibreTranslate / DeepL / OpenAI 兼容 / 通用 HTTP），见「五·补、自定义引擎」 |
| `speech.engine` | 首选语音识别引擎：`auto`（默认，按注册顺序选第一个可用：`local` 本地离线 → `openai` → 自定义引擎）/ `local` / `openai` / 自定义语音引擎的 `key` |
| `speech.local.enabled` | 是否启用本地离线语音引擎，默认 `true`（模型就绪才可用；在「语音输入设置…」里勾选即写回此项） |
| `speech.local.models_dir` | 模型根目录，空 = 程序目录下的 `models/`（绿色版 = exe 同目录，源码运行 = `src/models/`）；相对路径相对程序目录；环境变量 `DELTOS_MODELS_DIR` 优先级最高（调试 / 测试用）。目录下需有 `runtime/sherpa_onnx/…`、`whisper-small/small-encoder.int8.onnx`、`small-decoder.int8.onnx`、`small-tokens.txt`，朗读还需 `kokoro-multi-lang-v1_0/…` |
| `speech.local.language` | 识别语言提示（ISO 639-1），空 = 跟随当前源语言自动映射 / 自动检测；只接受 Whisper 支持的语言代码 |
| `speech.local.max_seconds` | 本地引擎最长录音秒数 5~300，默认 60 |
| `speech.local.threads` | 本地推理线程数：`0` = 自动（`min(4, CPU 核数)`），1~16 手动指定；实际生效值由 `local_speech.resolve_threads()` 计算 |
| `speech.local.mirror` | 下载镜像前缀（如 `https://ghproxy.net/`），空 = 默认（运行时走 GitHub Releases，模型走 `hf-mirror.com` 失败再回退 `huggingface.co`）；环境变量 `DELTOS_SPEECH_MIRROR` 优先于该项 |
| `speech.tts.enabled` | 是否启用翻译朗读（弹窗小喇叭），默认 `true`；在「语音输入设置…」里勾选即写回 |
| `speech.tts.voice` | 朗读声音：`female`（女声，默认）或 `male`（男声）；弹窗「女声 / 男声」按钮会实时切换并写回 |
| `speech.openai.*` | OpenAI 兼容语音识别接口：`base_url`（默认 `https://api.openai.com/v1`，自动补 `/audio/transcriptions`）、`api_key`、`model`（默认 `whisper-1`）、`language`（识别语言提示，空 = 自动）、`max_seconds`（最长录音秒数 5~300，默认 60）、`timeout`（识别请求超时秒数 5~600，默认 60）。填了 `api_key` 或 `base_url` 指向本机（`127.0.0.1` / `localhost`）时可用 |
| `speech.custom_engines` | 自定义语音引擎列表（`type = openai` 或 `generic`），见「五·补二、语音识别引擎」 |
| `window.width` | 浮窗宽度，默认 `640`；用鼠标拖过边框后会自动更新为上次宽度 |
| `window.pinned` | 是否钉住（始终置顶），默认 `false`；对应标题栏图钉按钮 |
| （高度不落盘） | 浮窗高度始终按输入行数自动决定：最少 2 行、最多 8 行，见 `ui_float.FloatWindow._fit_body` |
| `shortcut.name` | 桌面快捷方式名称（不含 `.lnk`），默认 `DeltosInput`；菜单「创建桌面快捷方式」按它命名 |
| `shortcut.icon` | 快捷方式图标文件（`.ico` / `.exe`），空 = 用程序自带图标（绿色版 / 安装版 = exe 内嵌图标；源码运行 = `assets/deltos.ico`） |
| `ui.lang` | 界面语言：`auto`（默认，跟随系统：中文系统 → 简体中文，其余 → English）/ `zh` / `en`；也可在右键菜单「界面语言」里实时切换 |
| `ui.theme` | 界面风格：`apple`（默认，Apple 专业面板：浅灰底 `#F5F5F7` + 白色输入区 + 系统蓝 `#0071E3`）/ `system`（跟随系统深浅色：浅色 Apple 浅色、深色 Apple 深色 `#1C1C1E` + `#0A84FF`）/ `macaron`（马卡龙）/ `morandi`（莫兰迪）/ `cyberpunk`（赛博朋克）/ `gta6`（GTA6）/ `pixel`（像素）；也可在右键菜单「界面风格」里实时切换，未知值回退 `apple` |

热键写法：修饰键 `Ctrl` / `Alt` / `Shift` / `Win`（顺序任意，用 `+` 连接），主键支持 `A~Z`、`0~9`、`F1~F24` 以及 `Space`、`Enter`、`Tab`、`Esc` 等。

## 五、翻译引擎

| key | 显示名 | 说明 |
| --- | --- | --- |
| `hunyuan` | 腾讯混元 | 免费匿名接口（`translate.hunyuan.tencent.com`：`/api/login/anon` 取匿名 token → `/api/v1/translate` SSE 流式返回，纯 Python 解析，无需 Key）；实测响应快、质量好，是 `auto` 模式首选；`zh-CN` / `zh-TW` 映射为 `zh` / `zh-TW`，不支持孟加拉语 `bn`（能力路由自动跳过）；接口为网页端匿名端点，若上游变更需等待适配 |
| `caiyun` | 彩云小译 | 免注册 token，实测约 0.2~1.1s；**只支持 `zh-CN` / `en` / `ja` / `ko` 四种语言互译**（其余语言或 `zh-TW` 会被能力路由跳过；直接指定它时返回本地化报错「彩云小译不支持 简体中文 → 繁體中文 方向」） |
| `mymemory` | MyMemory | 免费接口，单次请求按 450 字节（UTF-8）切块；**支持全部 18 种语言的任意方向**（直接透传应用语言代码，如 `zh-CN\|th`、`pt\|zh-TW`、`zh-CN\|ar`） |
| `google` | Google | 免费 gtx 接口，超时 6s；当前网络环境常超时，作为备选保留（新语言代码直接透传） |
| `mozhi` | Mozhi（Yandex） | 免费免注册的公共引擎代理（`https://mozhi.pussthecat.org/api/translate`，`engine=yandex`，GET；`CC_MOZHI_URL` 可覆盖地址）；**支持全部 18 种语言任意方向**，代码映射 `zh-CN` / `zh-TW` → `zh`、`fil` → `tl`；`timeout=(3.5, 8.0)`，失败按 `EngineError` 回退 |
| `openai` | OpenAI 兼容 | 需在 `config.json` 配置 `base_url` / `api_key` / `model`，未配置时自动跳过；支持全部 18 种语言（提示词用英文语言名） |
| `custom_engines` | 用户自定义 | LibreTranslate / DeepL / OpenAI 兼容 / 通用 HTTP，界面里即可添加，见下节 |

`engine = auto` 时的尝试顺序（`AUTO_ORDER`）：**腾讯混元 → 彩云小译 → Mozhi（Yandex）→ MyMemory → Google →（若已配置）OpenAI 兼容 →（已配置且可用的）自定义引擎**，其中**不支持当前语言方向的引擎会被静默跳过**（不发请求、不计入失败）。
指定了某个引擎时，先试它，失败再按上面的顺序回退；状态栏/弹窗里显示的是**实际成功**的那个引擎。

> **2026-12 实测**：Lingva、公共 LibreTranslate 实例均已失效（403/502/503）；Google gtx 在本机网络超时；彩云短时内容易限流；Mozhi（Yandex）与 MyMemory 稳定（约 0.5~1.5s，覆盖全部 18 种语言），因此把 Mozhi 放进回退链第二位。Mozhi 为社区维护、无 SLA，且 `zh-TW` 会映射为 `zh`（简体）；需要繁体或稳定质量请配置 DeepL / Azure / Google Cloud / OpenAI 兼容等带 Key 的引擎。

> **新语言大多走 MyMemory**：彩云不支持 `zh-TW`、东南亚、欧洲以及 `ar` / `hi` / `tr` / `bn` 等语言，这些方向由 MyMemory 免费接口承担（实测 0.6~2.6s，双向可用；`zh-CN → ar` 约 2.6s，`zh-CN → hi/tr/bn` 约 0.8s）。其中部分语言对（如 `ms` / `fil` 与中文互译）的**免费记忆库质量不稳定**（个别句子会错译），属免费源限制；需要稳定质量请配置 OpenAI 兼容接口或自定义引擎（LibreTranslate / DeepL 等）。

语言短码：应用层统一用 18 个代码 `zh-CN / zh-TW / en / ja / ko / ms / fil / th / id / vi / fr / de / es / pt / ar / hi / tr / bn`；彩云用 `trans_type=zh2ja` 这类方向串（`CaiyunEngine.CODE_MAP` 映射为 `zh/en/ja/ko`）；MyMemory 用 `langpair=zh-CN|ja`（直接透传应用代码）；Google 用 `sl`/`tl`（直接透传）；OpenAI 用 `engines.LANGUAGES` 里的英文语言名拼提示词；自定义引擎可另配 `lang_map` 覆盖代码（如 LibreTranslate 的 `zh-CN→zh`、`zh-TW→zt`、`fil→tl`）。阿拉伯语等 RTL 语言由 `engines.RTL_LANGUAGES` / `engines.is_rtl()` 标记，浮窗据此切换输入框 / 预览区对齐。

### 五·补、自定义引擎（`custom_engines` + `ui_engines.py`）

用户可以在界面里添加任意多个自定义引擎（无需改代码，也无需手写 JSON）：标题栏引擎下拉框最底部的 **「＋ 自定义翻译引擎…」** 或托盘菜单 **「翻译引擎 ▸ 自定义翻译引擎…」** 打开 `ui_engines.EngineManagerDialog`（`main.AppController._on_menu_custom_engines`），保存后写回 `config.json` 的 `custom_engines`、调用 `engines.configure_custom_engines(specs)` 注册，并立即重建菜单 / 刷新下拉框；引擎出现在引擎下拉框与右键菜单里，并参与 `auto` 回退。手动编辑 `config.json` 的 `custom_engines` 仍然有效（启动时加载）。

**对话框（`ui_engines.py`）**：左侧引擎列表（添加 / 复制 / 删除），右侧表单按 `type` 显示字段（`key` / `name` / `type` / `url` / `api_key` / `model` / `timeout` / `method` / `headers` / `body` / `response_path` / `lang_map`）；顶部模板下拉 `_tpl_combo` + 「从模板添加…」`_add_from_template()`；`validate_spec(spec, existing_keys, builtin_keys)` 做模块级校验（key 格式、保留字、重复、URL 协议、model、timeout 1~60、JSON 语法）；「测试连接」`_on_test_clicked` 在后台线程用 `engines.CustomEngine` 真实翻译 `Hello, how are you today?`（en → zh-CN）并把结果 / 错误显示在表单下方。

**内置模板 `engines.CUSTOM_ENGINE_PRESETS`（11 个）**：`deepl_free`（DeepL Free，`:fx`）、`libretranslate`（`http://127.0.0.1:5000`）、`ollama`（`http://127.0.0.1:11434/v1` + `qwen2.5:7b`）、`openai`（`gpt-4o-mini`）、`gemini`（OpenAI 兼容端点 + `gemini-2.5-flash`）、`groq`（`llama-3.3-70b-versatile`）、`mistral`（`mistral-small-latest`）、`openrouter`（`openai/gpt-4o-mini`）、`deepseek`（`deepseek-chat`）、`azure`（`generic`，`api.cognitive.microsofttranslator.com/translate?api-version=3.0`，`Ocp-Apim-Subscription-Key`，body `[{"Text":"{text}"}]`，`response_path=0.translations.0.text`，`lang_map` 把 `zh-CN/zh-TW` 映射为 `zh-Hans/zh-Hant`）、`google_cloud`（`generic`，`translation.googleapis.com/language/translate/v2?key={api_key}`，`response_path=data.translations.0.translatedText`）。

```json
"custom_engines": [
  {
    "key": "libre",
    "name": "LibreTranslate",
    "type": "libretranslate",
    "url": "http://127.0.0.1:5000",
    "api_key": ""
  },
  {
    "key": "deepl",
    "name": "DeepL",
    "type": "deepl",
    "api_key": "xxxxxxxx:fx"
  },
  {
    "key": "ollama",
    "name": "Ollama Qwen",
    "type": "openai",
    "url": "http://127.0.0.1:11434/v1/chat/completions",
    "model": "qwen2.5:7b"
  },
  {
    "key": "myapi",
    "name": "My API",
    "type": "generic",
    "url": "https://example.com/translate?q={text}&from={src}&to={tgt}",
    "method": "GET",
    "response_path": "data.translation",
    "lang_map": {"zh-CN": "zh"}
  }
]
```

| 字段 | 说明 |
| --- | --- |
| `key` | 唯一标识，小写字母开头、仅 `a-z0-9_`，长度 2~32；不能与内置引擎（`hunyuan` / `caiyun` / `mymemory` / `google` / `mozhi` / `openai`）重名；非法项被忽略并告警 |
| `name` | 下拉框与菜单里的显示名（可省，缺省用 `key`） |
| `type` | `libretranslate` / `deepl` / `openai` / `generic` |
| `url` | 接口地址（`deepl` 可省，按 `api_key` 的 `:fx` 后缀自动选 `api-free.deepl.com` 或 `api.deepl.com`；`openai` 需 `url` + `model`；其余需 `url`） |
| `api_key` | 可选；`deepl` 放进 `DeepL-Auth-Key` 请求头，`libretranslate` 放进请求体 `api_key`，`openai` 放进 `Authorization: Bearer`，`generic` 可填在 URL 模板 `{api_key}` 占位符里 |
| `model` | 仅 `openai` 类型使用 |
| `method` | 仅 `generic` 类型：`GET`（默认，`params`）或 `POST`（`json`） |
| `body` | 仅 `generic` 类型：请求体模板，可含 `{text}` / `{src}` / `{tgt}` / `{api_key}` |
| `response_path` | 响应取值路径（点分，列表用数字下标，如 `data.translations.0.translatedText`）；省略时依次尝试 `translatedText` / `translation` |
| `lang_map` | 可选：把应用语言代码映射成该引擎要求的代码 |
| `timeout` | 单次请求超时秒数，默认 8，最大 60 |

- `deepl` 类型仅支持 DeepL 覆盖的语言（`ms` / `fil` 会跳过），其余类型默认支持任意方向。
- 请求异常统一包装为 `EngineError`，错误文案走 `i18n` 的 `engine.custom.*`，`auto` 模式下自动回退到下一个引擎。
- 自定义引擎的 `api_key` 明文存在 `config.json` 里，请不要把含密钥的配置分享到公开仓库。

### 五·补二、语音识别与朗读（`speech`）

语音输入（`F10`）的识别与弹窗朗读走 `config.json` 的 `speech` 段，由 `speech.configure_speech()` 在启动时注册；内置引擎 `BUILTIN_SPEECH_KEYS = ("local", "openai")`（本地离线 Whisper 识别 + Kokoro 朗读，与 OpenAI 兼容接口），并支持任意多个自定义语音引擎，`auto` 模式按注册顺序回退（`local` 在最前，未就绪时自动跳过）。

```json
"speech": {
  "engine": "auto",
  "tts": {"enabled": true, "voice": "female"},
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
      "headers": {"X-Token": "xxx"},
      "fields": {"lang": "{language}", "mode": "fast"},
      "file_field": "audio",
      "response_path": "data.text",
      "max_seconds": 120
    }
  ]
}
```

| 字段 | 说明 |
| --- | --- |
| `speech.engine` | 首选语音引擎：`auto`（默认，按注册顺序选第一个可用）/ `local` / `openai` / 自定义引擎 `key`；不存在时回退 `auto` |
| `speech.tts.enabled` | 是否启用翻译朗读（即时翻译弹窗上的小喇叭），默认 `true` |
| `speech.tts.voice` | 朗读默认声音：`female`（女声，默认）或 `male`（男声）；弹窗上的「女声 / 男声」按钮会实时切换并写回 |
| `speech.local.enabled` | 是否启用本地离线语音引擎，默认 `true`；`available()` = 启用 且 `local_speech.status()["ready"]` |
| `speech.local.models_dir` | 模型根目录，空 = 程序目录下的 `models/`；相对路径相对程序目录；`DELTOS_MODELS_DIR` 环境变量优先级最高 |
| `speech.local.language` | 识别语言提示（ISO 639-1），空 = 按当前源语言自动映射（`speech.SPEECH_LANGUAGE_CODES`）或自动检测 |
| `speech.local.max_seconds` | 最长录音秒数，5~300，默认 60 |
| `speech.local.threads` | 推理线程数：`0` 自动（`min(4, CPU 核数)`），1~16 手动；`local_speech.resolve_threads()` |
| `speech.local.mirror` | 下载镜像前缀，空 = 默认；`DELTOS_SPEECH_MIRROR` 环境变量优先 |
| `speech.openai.base_url` | OpenAI 兼容接口基址（自动补 `/audio/transcriptions`；直接写到 `/audio/transcriptions` 也可） |
| `speech.openai.api_key` | API Key（`Authorization: Bearer`）；`base_url` 指向本机时可不填 |
| `speech.openai.model` | 识别模型名，默认 `whisper-1` |
| `speech.openai.language` | 识别语言提示（ISO 639-1，如 `zh` / `en`），空 = 自动检测；运行时优先用源语言映射值 |
| `speech.openai.max_seconds` | 最长录音秒数，5~300，默认 60（到达上限自动结束并识别） |
| `speech.openai.timeout` | 识别请求超时秒数，5~600，默认 60 |
| `custom_engines[].key` | 唯一标识：小写字母开头，仅 `a-z0-9_`，2~32 位；不能与内置 `local` / `openai` 重名；非法项被忽略并告警 |
| `custom_engines[].name` | 显示名（缺省用 `key`） |
| `custom_engines[].type` | `openai`（自动补 `/audio/transcriptions`，需 `url` + `model` + `api_key` 或本机地址）或 `generic`（通用 HTTP multipart 接口，有 `url` 即可用） |
| `custom_engines[].url` | 接口地址，必须以 `http://` 或 `https://` 开头 |
| `custom_engines[].api_key` / `model` / `language` | 同内置引擎；`openai` 类型下 `api_key` 自动放进 `Authorization: Bearer`（`headers` 里已写 `Authorization` 时不覆盖） |
| `custom_engines[].max_seconds` / `timeout` | 同上，分别限制 5~300 秒与 5~600 秒 |
| `custom_engines[].headers` | 仅 `generic`：自定义请求头字典 |
| `custom_engines[].fields` | 仅 `generic`：附加表单字段字典，值里的 `{language}` 会替换为当前识别语言代码 |
| `custom_engines[].file_field` | 仅 `generic`：文件字段名，默认 `file` |
| `custom_engines[].response_path` | 仅 `generic`：响应 JSON 取文本的点分路径（列表用数字下标，如 `data.result.0.text`），默认 `text`；取不到时回退 `text` 字段，响应不是 JSON 时按纯文本处理 |

**本地离线语音（`local_speech.py` + `speech.LocalSpeechEngine`）**

- 模型与运行时目录（`local_speech.status(settings)` 返回 `{"ready", "runtime_ready", "model_ready", "models_dir", "runtime_dir", "model_dir", "tts_ready", "tts_model_dir", ...}`，`tts_status(settings)` 单独返回朗读模型状态）：

  ```
  models/
    runtime/sherpa_onnx/            sherpa-onnx 2.0.4 运行时（__init__.py + _sherpa_onnx.cp314-win_amd64.pyd + lib/onnxruntime.dll 等 13 个文件）
    whisper-small/                  Whisper small 多语言 int8 量化模型（csukuangfj/sherpa-onnx-whisper-small）
      small-encoder.int8.onnx       112,442,483 B sha256 4cbe7b22…f33a9
      small-decoder.int8.onnx       262,226,114 B sha256 acad50b5…a8ee
      small-tokens.txt              816,730 B     sha256 b34b360d…a126
    kokoro-multi-lang-v1_0/         Kokoro 离线朗读模型（中英文多声线，k2-fsa/sherpa-onnx tts-models）
      model.onnx (325.6 MB) / voices.bin / tokens.txt / lexicon-us-en.txt / lexicon-zh.txt
      phone-zh.fst / date-zh.fst / number-zh.fst / dict/ / espeak-ng-data/
  ```

  首次下载总量约 720 MB（运行时 11.9 MB + 识别模型约 357 MB + 朗读模型压缩包约 334 MB / 解压约 470 MB）。

- `local_speech.load_sherpa(runtime_dir)`：把 `runtime/` 加进 `sys.path`、`os.add_dll_directory(runtime/sherpa_onnx/lib)` 后 `importlib` 导入 `sherpa_onnx`（结果按目录缓存；先 `import sherpa_onnx` 失败再清理 `sys.modules` 重试）；PyInstaller 绿色版不打包 sherpa-onnx，运行时完全从 `models/runtime/` 加载，所以轻量包体积不受影响。
- `local_speech.transcribe(wav_bytes, language, settings)`：16 kHz / 16-bit PCM WAV 解码（多声道取平均、非 16k 线性重采样、大端 byteswap）→ `OfflineRecognizer.from_whisper(encoder=, decoder=, tokens=, language="", task="transcribe", num_threads=)`（按 `(models_dir, threads)` 缓存识别器）→ `stream.accept_waveform(16000, samples)` → `decode_stream(stream)` → `stream.result.text`。`language` 在 `WHISPER_LANGUAGES` 白名单内时通过 `stream.set_option("language_candidates", code)` 传入；旧版运行时无该方法或语言未知时跳过（交给自动检测）。
- `local_speech.SpeechAssetsInstaller`（一键下载器，纯 Python）：`progress` 回调形如 `{"phase": "download"|"extract"|"done"|"model"|"runtime", "filename", "done", "total", "speed"}`；`cancel()` 可随时中止。流程：
  1. **运行时**：下载 `https://github.com/leopeng79/DeltosInput/releases/download/v{APP_VERSION}/DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip`（按当前版本 tag）→ 校验大小（11,874,427 B）与 SHA256（`c94d7382…b2f4`；`build_speech_assets.py` 固定 zip 时间戳，重复构建字节级一致）→ 解压到 `runtime.tmp/`（zip-slip 校验、必须含 `sherpa_onnx/__init__.py`）→ `os.replace` 原子替换到 `models/runtime/` → 删除 zip；异常时清理 `runtime.tmp`。
  2. **识别模型**：逐个下载 `whisper-small/` 三个文件到 `models/whisper-small/`（先写 `.part`，支持 HTTP `Range` 断点续传；服务端忽略 Range 返回 200 / 416 时从头重下；每个文件校验大小 + SHA256，校验失败删除 `.part` 并报错）。
  3. **朗读模型**（`include_tts=True` 时，界面「一键下载」默认开启）：下载 `kokoro-multi-lang-v1_0.tar.bz2`（校验 349,894,751 B 与 SHA256 `554078e5…c25c`）→ 逐成员安全解压到 `models/kokoro-multi-lang-v1_0.tmp/`（拒绝绝对路径 / `..` 路径穿越 / 符号链接，必须包含 `model.onnx` 等 8 个关键文件与 `dict/`、`espeak-ng-data/` 两个目录，布局不符抛 `DownloadError`）→ 校验通过后 `os.replace` 原子替换到 `models/kokoro-multi-lang-v1_0/` 并清理 `.tmp` 与压缩包；已就绪则跳过。
  4. **镜像回退**：`runtime_urls()/model_urls()/tts_urls()` 生成候选列表——`mirror` 前缀（`DELTOS_SPEECH_MIRROR` > `speech.local.mirror`）优先；运行时默认 GitHub Releases，识别模型默认 `https://hf-mirror.com` 失败再回退 `https://huggingface.co`，朗读模型默认 GitHub Releases；某个镜像连接失败 / 超时 / 5xx 时自动换下一个。
  5. `remove_local_assets(settings, runtime=False, tts=True)` 删除识别模型（`runtime=True` 连同运行时，`tts=True` 连同朗读模型），供「语音输入设置…」里的「删除模型」使用。
- 线程与耗时：Whisper small 首次加载约 1~2s（缓存后 0）；Kokoro 朗读模型首次加载约 5~6s（按模型目录 + 线程数缓存），之后每句合成约 1~2s；`--check` 自检见「二、启动方式」。
- **离线朗读（TTS）**：`local_speech.synthesize(text, voice="female", settings=None, lang=None)` 使用 `OfflineTts`（Kokoro v1.0）合成 24 kHz 单声道 WAV：
  - 声线（`TTS_VOICES`）：`female` 英文 3 / 中文 47，`male` 英文 16 / 中文 50；中英文按文本自动判断（`_tts_lang`，含中文用 `zh`，否则 `en`）。
  - 长文本按 `_split_tts_text`（每段 ≤120 字，保留换行分段）切分后逐段合成并在段间插入 `TTS_GAP_SECONDS` 静音；单次最多 `TTS_MAX_CHARS=600` 字符。
  - kaldifst 不能打开含中文的路径，`_rule_fsts_for` 会把 `phone-zh.fst` / `date-zh.fst` / `number-zh.fst` 复制到 `%TEMP%\deltos-tts-rules`（或在纯 ASCII 路径下直接用相对路径）再加载。
  - `speech.synthesize_speech(text, voice=None, settings=None)` 包装合成并返回 WAV 字节；`speech.play_wav(wav_bytes)` 用 `winmm.PlaySoundW`（`SND_MEMORY | SND_ASYNC | SND_NODEFAULT`，并保留 buffer 引用防 GC）异步播放，`speech.stop_playback()` 打断上一段；失败返回错误文案。
- 相关异常：`LocalSpeechError` / `DownloadCancelled` / `DownloadError`，文案走 `i18n` 的 `voice.local.err_*` / `voice.setup.*` / `voice.settings.*`。

**界面（`ui_speech.py`）**

- `SpeechSetupDialog`（首次使用引导，`main._show_speech_setup()` 调用）：标题 / 说明（含体积估算）/ 麦克风检测结果 +「重新检测」/ 模型目录 / 进度条（0~1000）/ 状态 / 错误提示 / 按钮「打开模型文件夹」「语音设置…」「取消下载」「暂不启用」「完成」「一键下载并启用」；下载在 `_InstallWorker(QThread)` 里跑（`progressed/succeeded/failed/cancelled` 信号），完成后发 `installed` 并自动关闭，返回 True 时调用方随即开始录音。
- `SpeechSettingsDialog`（菜单「语音输入设置…」）：麦克风区（检测结果 / 重新检测）、本地模型区（识别与朗读模型就绪状态、启用勾选、下载 / 重新安装 / 取消 / 删除模型 / 打开模型文件夹、进度条）、朗读分组（「启用朗读」勾选 + 默认声音下拉 女声 / 男声）、首选引擎下拉（自动 / 本地 / 云端 / 自定义引擎）、云端表单（`base_url` / `api_key` / `model` / `language` / `max_seconds` / `timeout`）；`result_settings()` 返回新的 `speech` 配置字典（含 `tts`），`main._apply_speech_settings()` 写回 `config.json` 并 `speech.configure_speech()` 重新注册。
- 麦克风检测：`speech.list_microphones()`（`waveInGetNumDevs` / `waveInGetDevCapsW`）返回设备名列表；录音启动失败时 `FloatWindow.mic_error_occurred` 信号触发 `main._on_mic_error()` 弹窗（检查清单 +「打开语音设置…」）。

- 识别请求为 `multipart/form-data` 上传 `speech.wav`（`audio/wav`，云端引擎）；错误文案走 `i18n` 的 `voice.err.*`（超时、HTTP 状态码、空结果、未配置等），失败自动尝试下一个可用语音引擎。
- `speech.openai.api_key` 明文存在 `config.json` 里，请不要把含密钥的配置分享到公开仓库。
- 本地模型权重为第三方开源（sherpa-onnx 运行时 Apache-2.0、Whisper small 模型 MIT、Kokoro 朗读模型 Apache-2.0）；下载源与哈希见 `local_speech.py` 顶部常量与 `GitHub发布/build_speech_assets.py`。

### 如何新增内置语言（语言注册表）

所有语言都集中在 `engines.py` 顶部的 `LANGUAGES` 表里，界面（徽标、双子菜单、占位文案）与所有引擎都自动适配，**不需要改 UI 代码**：

| 常量 | 作用 |
| --- | --- |
| `engines.LANGUAGES: Dict[str, str]` | 语言注册表：`语言代码 -> 英文名`（用于 OpenAI 提示词与任意方向组合） |
| `i18n._LANG_NAMES` | 语言代码 -> 中/英显示名（界面展示用） |

新增一种语言（以 `nl` 荷兰语为例）只需两步：

```python
# engines.py
LANGUAGES["nl"] = "Dutch"          # 1. 注册语言（自动参与全部任意方向互译）
# i18n.py
_LANG_NAMES["zh"]["nl"] = "荷兰语"
_LANG_NAMES["en"]["nl"] = "Dutch"
```

- 菜单是「源语言 / 目标语言」各列全部语言（自动生成 18×17 个方向），无需维护方向列表。
- 从右向左书写的语言（如阿拉伯语 `ar`）加入 `engines.RTL_LANGUAGES`（`frozenset`），`engines.is_rtl(code)` 为真时浮窗自动把输入框 / 预览区右对齐。
- 语音识别语言代码在 `speech.SPEECH_LANGUAGE_CODES` 里补映射（ISO 639-1，如 `nl → nl`），新语言的语音输入即可自动带语言提示。
- 系统默认方向：`i18n._PRIMARY_LANG_CODES`（Windows LANGID 主语言 ID）与 `i18n._LOCALE_PREFIX_CODES`（locale 前缀）各补一行。
- 彩云：`CaiyunEngine.CODE_MAP` 只含 `zh-CN` / `en` / `ja` / `ko` 四个代码，新语言不在 `supports` 内时 `translate_with_fallback()` 的**引擎能力路由**会自动跳过它、直接走 MyMemory（不发无效请求、也不把彩云算作失败）；若所有引擎都不支持，则抛 `AllEnginesFailed("没有支持 <源语言> → <目标语言> 的可用引擎")`。
- MyMemory / Google 直接透传语言代码（若某代码对方不认，会走失败回退）；OpenAI 取 `LANGUAGES` 里的英文名。
- 浮窗徽标/菜单文案由 `engines.badge_label(src, tgt)` / `engines.pair_label(src, tgt)` 生成，新语言自动生效。
- 也可以直接在 `config.json` 里手写 `"source_lang": "fr", "target_lang": "zh-CN"`（任意已注册方向均可用）。

引擎能力接口（`engines.BaseEngine`）：

| 方法 | 默认 | 说明 |
| --- | --- | --- |
| `available()` | `True` | 引擎当前是否可用（如 OpenAI 兼容未配置时为 `False`，自定义引擎缺 `url`/`model` 时为 `False`） |
| `supports(src, tgt)` | `True` | 是否支持该语言方向；`CaiyunEngine` 覆盖为「两端都在 `{zh-CN, en, ja, ko}` 内且不相同」，`CustomEngine` 的 `deepl` 类型按 DeepL 语言表判断 |

其他特性：

- 请求超时统一为 `(连接 3.5s, 读取 8s)`（Google 读取 6s）；长文本先按 `[。！？!?；;\n]` 和「英文句号+空格」分句，再贪心合并成块后逐块请求。
- 结果做 LRU 缓存（上限 200 条），命中时耗时记为 0.0s；浮窗在把任务丢进线程池**之前**先查缓存（`engines.cached_result()`），命中直接出译文，不占线程、不发请求。
- 空文本直接返回，不发请求。
- **彩云限流**：免费 token 短时限流（约 1 分钟），遇到 HTTP 403/429 会退避 0.6s 重试一次，仍失败则抛 `彩云小译：请求被限流，请稍后再试`，`auto` 模式会自动回退 MyMemory。
- **失败冷却（避免反复等超时）**：某引擎在回退链中失败（异常或空结果）后进入 `ENGINE_COOLDOWN_SECONDS = 60` 秒冷却期，`_build_order()` 经 `_healthy_first()` 把冷却中的引擎排到候选链末尾，下一次 `auto` 请求直接先走健康引擎，不再每次都重新等它超时/重试；成功一次即解除冷却，`engines.reset_engine_health()` 可手动复位；用户显式指定某引擎时仍优先尝试它。
- **长文本分块并发**：`BaseEngine._run_chunks()` 在文本被切成多块时用 `ThreadPoolExecutor` 并发翻译（默认最多 3 块并发，结果按原分块顺序拼接）；彩云因免费 token 限流保持 `max_chunk_workers = 1` 顺序逐块，MyMemory（450 字节/块）等长文本耗时约降一半。
- 响应格式异常（非 JSON 对象/数组）统一抛 `EngineError("...响应格式异常")`，不会把 `KeyError`/`AttributeError` 漏到上层。

## 六、文件结构

```
src/
  main.py           入口：单实例、图标、托盘、共享右键菜单、热键线程、信号桥、调度、--check 自检
  autostart.py      开机自启动开关（「启动」文件夹快捷方式，不写注册表，纯 Python）
  config.py         默认配置 + config.json 读写（纯 Python；frozen 时配置文件在 exe 同目录）
  hotkey.py         ctypes 全局热键消息循环线程（纯 Python）
  win_input.py      剪贴板 / SendInput / 前台窗口 / 光标位置（纯 Python）
  engines.py        翻译引擎层：内置引擎 + 自定义引擎 + 语言注册表(18 语言，含 RTL 标记) + 回退 + 缓存 + 分句（纯 Python）
  speech.py         语音层：winmm 录音（ctypes）+ 麦克风枚举 + 内置 local（本地离线 Whisper 识别 / Kokoro 朗读）/ openai 与自定义语音引擎识别 + 回退 + 朗读合成与播放（纯 Python）
  local_speech.py   本地离线语音：models/ 目录与状态、加载 sherpa-onnx 运行时、WAV 解码/重采样、Whisper small 推理封装、Kokoro 朗读合成（声线 / 分句 / 规则文件复制）、一键下载器（运行时 + 识别模型 + 朗读模型，断点续传 / SHA256 / 镜像回退 / 安全解压）（纯 Python，不依赖 PySide6）
  history.py        翻译历史记录存储：history.json 去重 / 上限 100 / 原子写（纯 Python）
  themes.py         界面风格：7 套可选主题 + Apple 浅色/深色调色板 + QSS 模板（浮窗/弹窗/对话框/毛玻璃菜单，带 lru_cache）+ 图标四态配色 + 系统深浅色检测（纯 Python）
  win_blur.py       Windows 亚克力毛玻璃 / 窗口圆角（ctypes，不依赖 Qt，可无头单测）
  menu_glass.py     菜单毛玻璃接入：QMenu（含子菜单）透明属性 + aboutToShow 时刷新 QSS 并开启亚克力模糊
  ui_float.py       F9 浮窗（PySide6）：标题栏图标（地球/Emoji/小麦克风/清空/恢复/历史记录/图钉/折叠/菜单/关闭）、语言徽标、语音状态机与倒计时徽标、恢复栈、动态最小宽度、底部提示自适应
  ui_popup.py       即时翻译弹窗（PySide6）：白色浮层卡片 + 柔和投影，按内容动态调整宽高；悬停取词（音标 + 释义 + 喇叭 + 女声/男声）与划选翻译（大字号译文 + 喇叭）；右上角固定（可拖动到任意位置）与关闭按钮，不抢焦点、定时自动关闭
  ui_toast.py       屏幕中央提示弹窗（PySide6）：白色浮层卡片 + 柔和投影，淡入上浮 / 淡出下沉，约 1 秒自动消失（开关功能、切换声音、朗读失败等）
  dictionary.py     词典查询（纯 Python）：有道 jsonapi 单词释义 / 音标 / 拼音，带 LRU 缓存与回退
  win_uia.py        Windows UI Automation 取词（ctypes + comtypes）：TextPattern 取光标处单词，普通 Win32 Edit 用 EM_CHARFROMPOS + WM_GETTEXT 回退，跳过密码框
  win_mouse.py      鼠标监听（ctypes 轮询线程）：悬停取词、划选松手检测、暂停降频，向主线程发信号
  ui_history.py     翻译历史记录对话框（搜索 / 填入原文 / 复制译文 / 删除 / 清空全部，跟随主题）
  ui_emoji.py       Emoji 表情选择面板（4 分类 × 24 个，8 列网格，跟随主题）
  ui_hotkeys.py     快捷键设置对话框（浮窗 / 即时翻译 / 语音三热键录制 / 校验 / 恢复默认，跟随主题）
  ui_engines.py     自定义翻译引擎管理对话框（模板添加 / 表单校验 / 测试连接 / 复制 / 删除，跟随主题）
  ui_speech.py      语音界面：「启用语音输入」首次引导对话框（麦克风检测 / 一键下载 / 进度条 / 取消 / 打开模型文件夹）+「语音输入设置」对话框（本地模型管理 / 朗读开关与声音 / 引擎选择 / 云端表单）
  build_green.py    构建绿色版：PyInstaller onedir → ../dist/DeltosInput/（同时写出使用说明.txt / Usage_EN.txt）
  installer.py      绿色安装器（Tkinter 向导 + 静默模式，不写注册表）
  build_installer.py 构建安装版：PyInstaller onefile（内嵌绿色版 payload）→ ../dist/DeltosInput-安装版.exe
  assets/           产品图标：deltos.ico / deltos_256.png / deltos_logo.png / deltos_64.png / deltos_32.png（深色圆角方 + 折叠蜡版双栏 + 中央发光尖笔 + 左 Δ 右 λ）+ logo_source.png（1024×1024 原图）
  tests/            QA 测试（pytest）：核心/引擎/界面/国际化/主题/自定义引擎（test_ui_engines.py）/快捷键/语音（test_speech.py）/本地语音与下载器（test_local_speech.py）/语音界面（test_ui_speech.py）/历史记录/Emoji/RTL/清空与恢复（test_text_tools.py）/即时翻译与弹窗与鼠标监听（test_instant.py）/腾讯混元引擎（test_hunyuan.py）/离线朗读与朗读界面（test_tts.py）
  requirements.txt  依赖
  config.json       运行时配置（首次运行生成）
  start.bat          双击启动
  create_shortcut.py  在桌面生成 DeltosInput.lnk（源码运行方式用）
```

Logo 源图为 `src/assets/logo_source.png`（1024×1024，深色圆角方图标：折叠蜡版双栏 + 中央发光尖笔 + 左 Δ 右 λ）；`GitHub发布/make_logo.py` 读取源图套圆角蒙版（半径 232，四角透明），生成 `assets/` 下全部图标（`deltos_logo.png` 1024 / `deltos_256.png` / `deltos_64.png` / `deltos_32.png` / `deltos.ico` 多尺寸 16–256），并同步写出发布仓库 `docs/images/` 的 `logo.png`、`logo.svg`、`logo-dark.svg`、`icon.svg`（SVG 内嵌 256px PNG，README 的 `<picture>` 自动切换可直接使用）。

构建产物（在项目根，不在 `src/` 里）：

```
任务/2026-12-16-边写边译输入法/
  dist/
    DeltosInput/               绿色版目录（DeltosInput.exe + _internal/ + config.json + 使用说明.txt）
    DeltosInput-安装版.exe       单文件绿色安装器
  输出/                     交付文档、验证记录与截图
```

`config.py` / `hotkey.py` / `win_input.py` / `engines.py` / `autostart.py` / `themes.py` / `win_blur.py` / `speech.py` / `local_speech.py` / `history.py` **不依赖 PySide6**，可以在无头环境下直接单测；`create_shortcut.py` / `installer.py` / `build_green.py` / `build_installer.py` 同样不依赖 PySide6（安装器只用标准库 + pylnk3）。

图标加载顺序：`sys._MEIPASS/assets/deltos.ico`（打包后即 `_internal/assets/deltos.ico`）→ exe 同目录 `assets/deltos.ico` → 源码目录 `assets/deltos.ico` → `deltos_256.png` → 现场用 QPainter 画一个蓝底白字「D」的圆角图标（任何一步都不会让程序起不来）。

## 七、资源占用与性能设计

- **一个线程池**：浮窗翻译与即时翻译共用 `QThreadPool.globalInstance()`，`configure_pool(2)` 把并发限制为 2，不再每次请求新建线程；正在收尾的过期慢请求不会阻塞下一次输入的新请求，排队中的过期任务（`generation` 已变）在真正发请求前直接跳过。
- **隐藏即停**：浮窗隐藏 / Esc / 上屏后立即停掉防抖 `QTimer`、`generation + 1` 作废在途结果，并清空输入框与预览文本；语音录音 / 识别在隐藏、Esc 或再次唤起浮窗时自动取消（释放麦克风、作废识别结果）；即时翻译弹窗隐藏时停掉自动关闭定时器并清空原文/译文引用。
- **轻量轮询**：即时翻译开启时 `win_mouse.MouseWatcher` 后台线程每 40ms 轮询一次鼠标位置 / 按键状态（仅比较坐标与按键位，不取词）；关闭即时翻译时降为 150ms 且不取词，空闲 CPU 增量≈0；语音录音期间才有 100ms 计时刷新，结束即停。
- **防重入**：即时翻译用 `_hover_busy` / `_select_busy` 防止上一次取词 / 划选翻译未结束时重复触发。
- **只查一次缓存**：命中缓存不进线程池。
- **轻量导入**：只 import 用到的 Qt 符号；`config / hotkey / win_input / engines / autostart` 纯 Python 模块不依赖 PySide6。
- **单份常量**：引擎显示名统一来自 `engines.ENGINE_LABELS`，语言注册表来自 `engines.LANGUAGES`（显示名来自 `i18n._LANG_NAMES`），主题调色板来自 `themes.THEMES`（Apple 深色在 `themes._EXTRA_PALETTES["apple_dark"]`，`system` 由 `themes.resolve()` 按系统深浅色解析），HTTP 调用/超时/异常包装统一走 `engines._http_json()`，剪贴板重试参数统一为 `win_input._CLIPBOARD_RETRIES / _CLIPBOARD_RETRY_DELAY`。
- **控制台输出编码**：命令行入口（`create_shortcut.py`、`installer.py`、`main.py`、`build_green.py`、`build_installer.py` 以及 `engines.py` / `autostart.py` 的自测块）开头调用 `i18n.ensure_utf8_streams()`，把 `stdout` / `stderr` 重配置为 UTF-8（`errors="replace"`），windowed 模式下流为 `None` 时替换为空设备——避免英文系统 / GitHub Windows runner（cp1252 代码页）下 `print` 中文抛 `UnicodeEncodeError`。
- **缓存重绘**：工具栏矢量图标 `_icon_for(kind, colors)` 带 `lru_cache(maxsize=64)`，主题 QSS `themes.float_qss/popup_qss/dialog_qss/menu_qss/emoji_qss` 按解析后的调色板名带 `lru_cache`（切换主题只换样式表与 10 个按钮图标（globe / emoji / mic / clear / restore / pin / chevron / history / menu / close）以及 Emoji 面板样式，不重建窗口；菜单样式在下次弹出时刷新）；状态栏文案/错误态未变不重复重绘，译文未变不重复 `setPlainText`。
- 托盘图标、菜单只在启动时构建一次；所有路径基于 `__file__`。

实测（本机 Windows 11 / Python 3.13，`pythonw.exe main.py` 后台运行）：

| 指标 | 空闲（启动 6s 后） | 空闲 +5s | 说明 |
| --- | --- | --- | --- |
| 工作集 WS | 136.61 MB | 136.72 MB | 5 秒内几乎无变化 |
| CPU 累计 | 0.453 s | 0.469 s | 5 秒只增加 0.016s（≈0.3% 单核） |
| 句柄 Handles | 1152 | 1144 | 无句柄泄漏 |
| 线程 Threads | 18 | 18 | 无新增线程 |

完成 6 次真实翻译后，进程工作集稳定在 **125~126 MB**（浮窗构造完成时空闲 118.4 MB → 首次翻译 124.8 MB → 6 次后 125.5 MB，之后不再增长）。

## 八、已知限制

1. 仅支持 Windows；不是系统级输入法，需要按 `F9` 唤起浮窗。
2. 依赖「模拟 Ctrl+C / Ctrl+V」，在以管理员身份运行的窗口（如任务管理器、部分游戏）中可能因 UIPI 权限隔离而失效——请让本程序与目标程序权限一致。
3. 部分应用（浏览器地址栏、终端、部分 Electron 应用）对模拟粘贴/回车响应略有差异。
4. Google gtx 接口在当前网络环境下超时（已自动回退，不影响使用）。
5. 彩云 / Mozhi / MyMemory 为公共免费端点，可能限流或变更：彩云免费 token 短时限流（约 1 分钟），此时 `auto` 模式会自动回退；Mozhi（Yandex）为社区代理、无 SLA，且 `zh-TW` 会映射为简体 `zh`；MyMemory 对短句质量不稳定。**除 `zh-CN/en/ja/ko` 之外的 14 种语言（含 `zh-TW`、泰语、印尼语、越南语、法语、德语、西班牙语、葡萄牙语、马来语、菲律宾语、阿拉伯语、印地语、土耳其语、孟加拉语）由 Mozhi 与 MyMemory 承担（彩云不支持）**，其中 `fil` / `vi` / `th` 等语言对的免费质量偏弱，个别句子会错译。需要稳定质量或繁体输出请配置 OpenAI 兼容接口，或在界面「自定义翻译引擎…」里用模板接入 DeepL / Azure / Google Cloud / Gemini 等带 Key 的引擎。
6. 极少数情况下剪贴板被其他程序长时间占用，会导致本次粘贴失败（不影响程序运行）。
7. 「开机自启动」是在当前用户的「启动」文件夹里创建 / 删除 `DeltosInput.lnk` 快捷方式（**不写注册表**，不需要管理员权限）；若启动文件夹不可写会弹窗提示并自动取消勾选。
8. 桌面快捷方式 `DeltosInput.lnk` 里写的是**生成时那台机器**的 `pythonw.exe` 绝对路径与代码目录绝对路径：换机器或换了 Python 版本后，请重新执行一次 `python create_shortcut.py`（需 `pip install pylnk3`）。绿色版 / 安装版没有这个问题——它们的快捷方式指向安装目录里的 `DeltosInput.exe`，图标也取 exe 内嵌图标。升级换 logo 后若桌面快捷方式仍显示旧图标，是 Windows 图标缓存未刷新——桌面按 `F5` 刷新或注销一次即可（快捷方式本身已指向新 exe）。
9. 全局热键的单键仅允许 `F1`–`F24`；字母、数字、空格等普通按键必须搭配 `Ctrl` / `Alt` / `Shift` / `Win`（快捷键设置对话框会直接拦截，避免抢占正常打字）。启动时若配置的热键被占用会按候选链自动顺延（浮窗 `F9 → F6 → F11 → Ctrl+Alt+F9`，即时翻译 `F8 → F7 → F4 → Ctrl+Alt+T`，语音 `F10 → F5 → Ctrl+Alt+V`）；在快捷键设置里保存的新键被占用时会回滚并提示，不会静默换键。
10. **语音输入与朗读**：默认使用本地离线引擎（`speech.local`，sherpa-onnx + Whisper small int8 识别 + Kokoro v1.0 离线朗读），需要先下载 / 放置 `models/`（轻量包首次点击时引导一键下载约 720 MB，离线完整包已内置）；也可以改用云端 / 自建引擎（`speech.openai` / `speech.custom_engines`，需自备 API Key 或本机服务）。需要可用麦克风（无麦克风或打不开时弹窗提示检查清单）；云端语音识别会产生相应服务商费用，录音数据会上传到所配置的语音引擎，本地引擎则全程不联网。本地识别质量取决于 Whisper small 量化模型（安静环境下中英文短句效果好，嘈杂环境 / 长句 / 罕见口音可能出错）；Whisper small 首次加载约 1~2 秒、Kokoro 朗读模型首次加载约 5~6 秒（之后缓存），识别速度与 CPU 核数有关（可用 `speech.local.threads` 调整）。离线朗读仅支持中英文，其他语言会按英文声线朗读或失败。
11. 历史记录保存在与 `config.json` 同目录的 `history.json`（最多 100 条），其中包含你翻译过的原文与译文，请勿把含敏感内容的目录分享给他人。
12. 绿色版目录约 125 MB（PySide6 运行时占绝大部分：Qt6Core/Gui/Widgets、`opengl32sw.dll` 20.6 MB、Qt 翻译 7 MB 等）；离线完整包另含 `models/` 约 820 MB（Whisper small 约 357 MB + Kokoro 约 470 MB）。为稳妥起见没有删 `opengl32sw.dll` 与 Qt 自带翻译，如需极致瘦身可手工删掉 `_internal/PySide6/opengl32sw.dll`（仅影响无显卡驱动的虚拟机回退渲染）。
13. **即时翻译取词**：悬停取词依赖 Windows UI Automation TextPattern（RichEdit / 记事本 / 浏览器 / Office 等），普通 Win32 `Edit` 控件走 `EM_CHARFROMPOS + WM_GETTEXT` 回退；自绘控件、游戏、终端、部分 Electron 应用以及以管理员身份运行的窗口（UIPI 隔离）可能取不到词，此时静默跳过不弹窗；密码框（`ES_PASSWORD`）一律跳过。中文词语在部分控件中只取到单个汉字（按控件分词能力而定），可改用划选翻译。
14. **即时翻译弹窗**：划选翻译通过模拟 `Ctrl+C` 取词并还原剪贴板，在管理员窗口 / 部分终端中可能失效；悬停与划选共用同一个弹窗，新结果会覆盖旧内容；弹窗不抢焦点，但极少数全屏独占程序可能仍会关闭弹窗。
15. **腾讯混元引擎**：使用网页端匿名登录接口（非官方公开 API），可能随时限流、要求验证或变更端点；`auto` 模式失败后会自动回退到彩云 / Mozhi / MyMemory 等，不影响使用。
