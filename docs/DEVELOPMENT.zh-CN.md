# CC 输入法（边写边译 · 划词翻译 · 多引擎）v0.1.0

一个 Windows 桌面小工具：**打中文的同时在右侧实时看到译文**，按 Enter 一键把译文上屏发送；
**选中任意文本按快捷键，弹窗显示译文**。带托盘、共享右键菜单、多引擎自动回退。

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
| ① 桌面快捷方式（推荐） | 双击桌面 `CC输入法.lnk` | 目标 `pythonw.exe "…\src\main.py"`，工作目录 = 代码目录，图标 `assets/cc.ico`，**无控制台窗口** |
| ② 批处理 | 双击 `src/start.bat` | 窗口标题 `CC 输入法`，等价于 `python main.py`（会留一个控制台窗口） |
| ③ 命令行 | 在 `src/` 目录执行 `python main.py` | 开发 / 排查时用，日志直接打在终端 |

**重建桌面快捷方式**（快捷方式丢了、或把项目挪了目录之后）：

```bash
python -m pip install pylnk3          # 只有重建快捷方式需要它（纯 Python 库）
cd "…/任务/2026-12-16-边写边译输入法/代码"
python create_shortcut.py             # 重新生成 %USERPROFILE%\Desktop\CC输入法.lnk
```

脚本 `create_shortcut.py` 会用**当前解释器同目录的 `pythonw.exe`** 作目标，工作目录固定为代码目录，图标固定为 `assets/cc.ico`，重复运行会覆盖同名快捷方式；输出会打印生成的 `.lnk` 路径、目标解释器与文件大小。

> **环境说明**：本机系统 PATH 上的 `python` 是 `C:\Python314\python.exe`（Python 3.14），Git Bash 里的 `python` 是 3.13；**两套解释器都已装好** PySide6 6.12.1 / requests / pywin32 / pylnk3，所以 `start.bat`、桌面快捷方式与命令行三种方式都能直接跑。
> 换一台机器时：`python -m pip install -r requirements.txt` 安装运行依赖；要重建快捷方式再额外 `python -m pip install pylnk3`（不重建快捷方式则不需要）。

启动后：

- 系统托盘出现 **CC** 图标（`assets/cc.ico`）；
- 首次启动会直接弹出浮窗（方便看到界面）；
- 托盘气泡提示「CC 输入法已启动：F9 唤起浮窗，F8 划词翻译」（若发生回退则显示实际生效的键）；
- 托盘 tooltip 为 `CC 输入法（F9 / F8）`；
- 托盘右键菜单与浮窗右键菜单是**同一份**（见下文「右键菜单」）；双击托盘图标也能打开浮窗。

离屏自检（不显示界面，只验证图标/菜单/UI 对象能否正常构造）：

```bash
QT_QPA_PLATFORM=offscreen python main.py --check   # 退出码 0 表示通过
# 可选联网探针：额外真实翻译一句（zh-CN -> ms，走 MyMemory），验证引擎与网络栈
CC_CHECK_TRANSLATE=1 QT_QPA_PLATFORM=offscreen python main.py --check
```

绿色版 / 安装版同样支持（`set CC_CHECK_TRANSLATE=1 && CC输入法.exe --check`），会多打印一行
`[check] translate: mymemory | Helo, selamat menggunakan kaedah input CC. | <耗时>ms`。

## 二·补、绿色版与安装版（不写注册表、不装 Python）

给普通用户的两个「拿到就能用」的产物，都在 `任务/2026-12-16-边写边译输入法/dist/` 下：

| 产物 | 路径 | 怎么用 | 体积 |
| --- | --- | --- | --- |
| **绿色版**（文件夹） | `dist/CC输入法/` | 双击 `CC输入法.exe`；**整个文件夹拷到任意 Windows 电脑即可直接用**，不装 Python、不装依赖 | 124.51 MB（其中 `CC输入法.exe` 4.82 MB） |
| **安装版**（单文件安装器） | `dist/CC输入法-安装版.exe` | 双击 → 选目录 → 安装 → 完成；默认装到 `%LOCALAPPDATA%\Programs\CC输入法` | 83.05 MB |

绿色版目录内容：

```
dist/CC输入法/
  CC输入法.exe        双击运行（窗口程序，无控制台）
  _internal/          PyInstaller 运行时：Python 解释器 + PySide6 + requests + 资源（含 assets/cc.ico）
  config.json         默认配置（用户改配置就写这里，跟着文件夹走）
  使用说明.txt         给普通用户的使用说明（启动 / 配置 / 自启动 / 卸载）
```

- **便携**：配置写在 exe 同目录的 `config.json`（`config.py` 里 `sys.frozen` 时取 `os.path.dirname(sys.executable)`），拷走整个文件夹就连配置一起带走。
- **卸载**：删除整个 `dist/CC输入法/` 文件夹即卸载；不写注册表、不写 `%APPDATA%`、不在系统目录留任何文件。
- **安装版**（`installer.py`，Tkinter 向导，纯标准库）做四件事：解压内嵌的绿色版到目标目录 → 在桌面和开始菜单建 `CC输入法.lnk`（目标 = 安装目录的 `CC输入法.exe`，图标 `_internal/assets/cc.ico`，工作目录 = 安装目录）→ 写一份 `卸载.bat` 到安装目录 → 可选「安装完成后立即启动」。
  - 覆盖安装会**保留已有的 `config.json`**（不覆盖用户配置）；
  - 不请求管理员权限（默认装到 `%LOCALAPPDATA%\Programs\CC输入法`，当前用户可写）；
  - `卸载.bat` 只删除**目标指向本安装目录**的快捷方式（用 PowerShell 检查 `.lnk` 的 TargetPath，避免误删源码运行方式的快捷方式），然后延迟删除安装目录；
  - 也支持命令行静默：

    ```bat
    CC输入法-安装版.exe --silent --dir D:\CC输入法 --no-shortcuts --no-launch
    CC输入法-安装版.exe --silent --uninstall --dir D:\CC输入法
    ```

- **开机自启动（两种形态都适用）**：菜单勾选「开机自启动（启动文件夹快捷方式）」，等价于在
  `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\CC输入法.lnk` 创建快捷方式（绿色版目标 = `CC输入法.exe` 自身；源码运行目标 = `pythonw.exe "main.py"`），取消勾选即删除该 `.lnk`。
  **全程不写注册表**（`autostart.py` 里已无 `winreg`，`grep -rn "winreg\|HKCU" src/*.py` 为 0 命中）。

### 自定义快捷方式（默认 = 当前的 `CC输入法.lnk` → 绿色版 exe）

| 场景 | 怎么做 |
| --- | --- |
| 应用内一键创建（默认） | 托盘 / 浮窗右键菜单 → `创建桌面快捷方式`：按当前运行形态（绿色版 = `CC输入法.exe`；源码 = `pythonw main.py`）在桌面建 `CC输入法.lnk` |
| 应用内自定义名称 / 图标 | 改 `config.json` 的 `shortcut` 段：`"shortcut": {"name": "CC翻译", "icon": "D:/icons/my.ico"}`，再点菜单 `创建桌面快捷方式` |
| 命令行完全自定义 | `python create_shortcut.py [--name 名称] [--target green\|source\|installer\|<exe路径>] [--icon 图标.ico] [--dir 输出目录]`；**不带参数 = 默认**：桌面 `CC输入法.lnk` → `dist/CC输入法/CC输入法.exe` |
| 安装版自定义 | 安装向导「快捷方式名称」一栏可改（桌面与开始菜单都用它）；静默：`CC输入法-安装版.exe --silent --dir D://CC输入法 --shortcut-name "CC翻译"`；卸载自动沿用安装时的名字（记录在安装目录 `.cc_install.json`），默认名 `CC输入法` 不变 |

> 绿色软件：快捷方式只写 `.lnk` 文件（`pylnk3`），不写注册表。桌面原有的 `CC输入法.lnk`（指向绿色版 exe）就是默认值，不会被任何操作改写，除非你自己用上面的方式覆盖。

### 如何重新构建（一条命令）

```bash
# 绿色版 → dist/CC输入法/（约 38s）
C:\Python314\python.exe src\build_green.py

# 安装版 → dist/CC输入法-安装版.exe（复用已有绿色版，约 19s；加 --rebuild-green 则先重打绿色版）
C:\Python314\python.exe src\build_installer.py
```

- 打包用 `C:\Python314\python.exe`（本机只有它装了 PyInstaller 6.22.3）；脚本会自动挑选装了 PyInstaller 的解释器，也可用环境变量 `CC_BUILD_PYTHON` 指定。
- 中间文件（work / spec）全部落在 `src/build_tmp/`，构建成功后自动清理，不污染 `src/` 根目录。
- 绿色版构建参数：`--windowed --onedir --name CC输入法 --icon assets/cc.ico --add-data "assets;assets" --paths 代码 --hidden-import pylnk3` + 排除一堆用不到的 Qt 大件（QtWebEngine / QtQuick / QtQml / Qt3D / QtCharts / QtMultimedia / QtPdf / QtBluetooth 等）与标准库测试件。

## 三、使用方法

### 1. 浮窗（默认热键 `F9`，单键）

标题栏从左到右：`CC · 边写边译` → **可点击的语言方向徽标**（如 `中文 ⇄ English`，点击即交换源语言/目标语言）→ 🌐 **语言**（地球图标，点开列出全部 10 个方向，点选即切换，当前方向带勾）→ 右侧 **钉住**（图钉图标）/ **收起**（向上箭头）/ 引擎下拉框 / **关闭**（✕ 图标）。所有功能按钮都用矢量图标、不占文字，鼠标悬停才显示名称提示（tooltip）。

| 按键 | 作用 |
| --- | --- |
| `F9` | 显示 / 隐藏浮窗（显示时出现在鼠标附近，清空上一次内容） |
| 点击标题栏 `中文 ⇄ English` | 交换源语言 ↔ 目标语言（`⇄` 是双向箭头，鼠标悬停有高亮、手型光标），写回 `config.json` 并立即按新方向重译 |
| 点击标题栏 🌐（地球图标） | 悬停提示「翻译语言（点击选择方向）」；点开列出全部翻译方向（`中文 → English` / `English → 中文` / `中文 → 日本語` / `日本語 → 中文` / `中文 → 韩语` / `韩语 → 中文` / `中文 → 马来语` / `马来语 → 中文` / `中文 → 菲律宾语` / `菲律宾语 → 中文`），当前方向带勾，点选即切换并重译 |
| 点击 ︿ / ﹀（收起 / 展开图标） | 悬停提示「收起为标题栏（不挡页面）」/「展开输入区」；点一下折叠成只剩标题栏的细条（高约 56px，不挡页面），再点还原 |
| 点击 📌（图钉图标，可勾选） | 悬停提示「钉住（始终置顶）」；勾选 = 窗口**始终置顶**（钉在最前，图钉变蓝）；不勾选（默认）= 点到浏览器等窗口后 CC 自动退到后面，不挡页面；状态记入 `config.json` 的 `window.pinned` |
| 拖动窗口**边框 / 四角** | 鼠标移到边缘会变成双向箭头，按住拖动即可自由调整宽高；宽度会记进 `config.json` 的 `window.width` |
| 直接输入文字 | 停手 350ms 后自动翻译，右侧实时出现译文 |
| `Enter` | 把译文粘贴回「唤起浮窗前的那个窗口」，并自动回车发送 |
| `Ctrl+Enter` | 仅粘贴译文，不发送回车 |
| `Shift+Enter` | 输入框内换行 |
| `Esc` | 隐藏浮窗，不上屏 |

要点：

- 浮窗**无边框、不占任务栏**；拖动顶部标题栏可以移动窗口。
- **默认只有两行输入的紧凑高度**（宽 640、高约 146px），不再一上来就占一大块屏幕；输入文字变多（自动换行或 `Shift+Enter` 换行）时窗口自动增高，删减文字自动回落，最多显示 8 行（再多就在输入框内滚动）。输入区高度与窗口高度实时联动，右侧预览区等高。
- **翻译方向可一键反向**：徽标默认 `中文 ⇄ English`；点一下变成 `English ⇄ 中文`（此时输入框占位文案变成 `Type English here…`，输入英文右侧出中文）；再点一下切回。语言显示名统一用中文表达（`中文` / `English` / `日本語` / `韩语` / `马来语` / `菲律宾语`），方便在菜单里一眼选择。源语言是中文、目标语言不是英文时（如 `中文 ⇄ 日本語` / `中文 ⇄ 马来语` / `中文 ⇄ 菲律宾语` / `中文 ⇄ 韩语`）占位文案为「在这里输入中文，右侧实时显示译文…」；其他源语言（如 `马来语 ⇄ 中文`）为通用的「在这里输入文本，右侧实时显示译文…」。输入为空时点徽标只刷新徽标与状态「就绪」，不会发请求。
- 标题栏右侧下拉框可切换引擎（自动 / 彩云小译 / MyMemory / Google / OpenAI 兼容），切换后立刻用新引擎重译当前内容，并写回 `config.json`。
- 中文输入法**组词过程中**按 Enter 不会误触发上屏（用 `inputMethodEvent` 记录的 preedit 文本判断组词态，不依赖 `QInputMethod.isVisible()`——Windows 上中文输入法常驻时它恒为 True）。
- 状态栏右侧显示：`<实际命中的引擎> · <耗时>s`，失败时红色显示「翻译失败：<原因>」。
- 上屏时会临时占用剪贴板，粘贴完成后自动还原你原来的剪贴板文本。
- 目标语言与源语言相同时不请求翻译：预览直接显示原文，状态栏提示「目标语言与源语言相同」。

> ⚠️ **默认热键都是单键**，并且各自带「单键优先」的回退链：
> 浮窗 `F9 → F10 → F6 → Ctrl+Alt+F9`，划词 `F8 → F7 → F4 → Ctrl+Alt+T`。
> 某个键被其他程序占用（Win32 错误 1409）时，程序自动顺延到下一个候选，并在控制台与托盘气泡提示；
> 托盘菜单与 tooltip 也会刷新为实际生效的键。
> 本机实测：`F1 / F3 / F12` 已被占用，`F9 / F8` 可正常注册。
> 想换键改 `config.json` 的 `float_hotkey` / `select_hotkey` 即可（例如 `F9`、`F10`、`Win+Shift+S`）。

### 2. 划词翻译（默认热键 `F8`，单键）

1. 在任意程序里选中一段文字；
2. 按 `F8`；
3. 程序模拟 `Ctrl+C` 取词（会还原你的剪贴板），自动判断语言：
   - 中文 → 译成英文；
   - 其他（英文等）→ 译成中文；
4. 鼠标附近弹出卡片：顶部小字「原文：…」+ 主体大字号译文（可选中复制）+ 底部「<引擎> · <耗时>s · 6 秒后自动关闭」。

> 划词方向固定为「中文→英文 / 其他→中文」，**不受**菜单里「目标语言」设置影响。

要点：

- 弹窗**不抢焦点**（`WindowDoesNotAcceptFocus` + `WA_ShowWithoutActivating` + `WS_EX_NOACTIVATE`），不会打断你正在输入的位置。
- 默认 6 秒后自动关闭（`popup_timeout_ms` 可调）；再次按热键会先关掉旧弹窗。
- 没取到选中文本时显示「未检测到选中的文本」，1.5 秒后自动关。

### 3. 右键菜单（托盘右键 / 浮窗标题栏与空白处右键共用）

输入框和预览区保留 QTextEdit 默认的编辑右键菜单；在标题栏或窗口空白处右键弹出下面这份菜单。

| 菜单项 | 说明 |
| --- | --- |
| `打开边写边译浮窗（F9）` | 显示 / 隐藏浮窗，括号里是**实际生效**的热键 |
| `划词翻译（F8）` | 立即执行一次划词翻译 |
| `⇄ 交换源语言/目标语言` | 与点击浮窗语言徽标等价 |
| `翻译引擎` ▸ | 互斥勾选：自动（智能回退）/ 彩云小译 / MyMemory / Google / OpenAI 兼容 |
| `翻译语言` ▸ | 互斥勾选 **10 个方向（6 种语言）**：`中文 → English` / `English → 中文` / `中文 → 日本語` / `日本語 → 中文` / `中文 → 韩语` / `韩语 → 中文` / `中文 → 马来语` / `马来语 → 中文` / `中文 → 菲律宾语` / `菲律宾语 → 中文`；勾选 = 当前 `(source_lang, target_lang)`。子菜单末尾有一条分隔线 + 禁用项 `更多语言（后续版本支持）` |
| `自动发送（上屏后按回车）` | 可勾选；关闭后 Enter 只上屏不发送回车 |
| `开机自启动（启动文件夹快捷方式）` | 可勾选；在 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\` 创建 / 删除 `CC输入法.lnk`（**不写注册表**；绿色版目标 = `CC输入法.exe`，源码运行目标 = `pythonw.exe "main.py"`） |
| `创建桌面快捷方式` | 立即在桌面创建指向当前程序的快捷方式：默认名 `CC输入法.lnk`、用程序自带图标；名称 / 图标可在 `config.json` 的 `shortcut` 段自定义（`name` / `icon`），成功后托盘气泡提示。只写 `.lnk` 文件，不写注册表 |
| `使用帮助` | 列出全部快捷键与免费引擎说明 |
| `打开配置文件` | 用系统默认程序打开 `config.json` |
| `关于 CC` | 带 logo 的关于框：版本、当前引擎、翻译方向、热键 |
| `退出` | 停止热键线程并退出 |

切换引擎 / 翻译语言 / 点击徽标交换方向，都会立刻写回 `config.json`、同步浮窗的下拉框、语言徽标与占位文案；浮窗可见且输入非空时**立即重译**。

## 四、配置（`src/config.json`）

首次运行自动生成；缺失字段一律用默认值补齐。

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
  "openai": {"base_url": "", "api_key": "", "model": ""},
  "window": {"width": 640, "pinned": false},
  "shortcut": {"name": "CC输入法", "icon": ""}
}
```

| 字段 | 说明 |
| --- | --- |
| `float_hotkey` | 浮窗热键，默认 `F9`（单键）；也可写 `F10`、`Ctrl+Alt+F9`、`Win+Shift+S` |
| `select_hotkey` | 划词翻译热键，默认 `F8`（单键） |
| `source_lang` | 浮窗的源语言，默认 `zh-CN`（与 `target_lang` 组成翻译方向，点徽标或菜单「⇄ 交换源语言/目标语言」可互换） |
| `target_lang` | 浮窗的目标语言，默认 `en`；可选 `en` / `zh-CN` / `ja` / `ko` / `ms` / `fil` |
| `engine` | `auto` / `caiyun` / `mymemory` / `google` / `openai` |
| `auto_send` | Enter 上屏后是否自动发送回车 |
| `debounce_ms` | 输入防抖毫秒数 |
| `popup_timeout_ms` | 划词弹窗自动关闭毫秒数 |
| `openai.*` | OpenAI 兼容接口配置，三项都填齐才会启用 |
| `window.width` | 浮窗宽度，默认 `640`；用鼠标拖过边框后会自动更新为上次宽度 |
| `window.pinned` | 是否钉住（始终置顶），默认 `false`；对应标题栏图钉按钮 |
| （高度不落盘） | 浮窗高度始终按输入行数自动决定：最少 2 行、最多 8 行，见 `ui_float.FloatWindow._fit_body` |
| `shortcut.name` | 桌面快捷方式名称（不含 `.lnk`），默认 `CC输入法`；菜单「创建桌面快捷方式」按它命名 |
| `shortcut.icon` | 快捷方式图标文件（`.ico` / `.exe`），空 = 用程序自带图标（`assets/cc.ico`） |
| `ui.lang` | 界面语言：`auto`（默认，跟随系统：中文系统 → 简体中文，其余 → English）/ `zh` / `en`；也可在右键菜单「界面语言」里实时切换 |

热键写法：修饰键 `Ctrl` / `Alt` / `Shift` / `Win`（顺序任意，用 `+` 连接），主键支持 `A~Z`、`0~9`、`F1~F24` 以及 `Space`、`Enter`、`Tab`、`Esc` 等。

## 五、翻译引擎

| key | 显示名 | 说明 |
| --- | --- | --- |
| `caiyun` | 彩云小译 | 默认首选，免注册 token，实测约 0.2~1.1s；**只支持 zh / en / ja / ko 互译**（ms / fil 会返回 `rc=-1 error_code=491000 Unsupported trans_type`，程序会自动跳过它） |
| `mymemory` | MyMemory | 免费接口，单次请求按 450 字节（UTF-8）切块；**支持 ms / fil**（实测 `zh-CN\|ms`、`zh-CN\|fil`、`fil\|zh-CN` 可用） |
| `google` | Google | 免费 gtx 接口，超时 6s；当前网络环境常超时，作为备选保留 |
| `openai` | OpenAI 兼容 | 需在 `config.json` 配置 `base_url` / `api_key` / `model`，未配置时自动跳过 |

`engine = auto` 时的尝试顺序：**彩云小译 → MyMemory → Google →（若已配置）OpenAI 兼容**，其中**不支持当前语言方向的引擎会被静默跳过**（不发请求、不计入失败）。
指定了某个引擎时，先试它，失败再按上面的顺序回退；状态栏/弹窗里显示的是**实际成功**的那个引擎。

> **马来语 / 菲律宾语走 MyMemory**：彩云不支持 `ms` / `fil`，`中文 → Bahasa Melayu`、`中文 → Filipino`、`Filipino → 中文`、`Bahasa Melayu → 中文` 四个方向由 MyMemory 免费接口承担（实测 0.6~1.9s）。其中 **`Bahasa Melayu → 中文` 的免费记忆库质量不稳定**（部分句子会错译），属免费源限制；需要稳定质量请配置 OpenAI 兼容接口或改用其他引擎。

语言短码：`zh-CN→zh`、`en→en`、`ja→ja`、`ko→ko`、`ms→ms`、`fil→fil`；彩云用 `trans_type=zh2ja` 这类方向串，MyMemory 用 `langpair=zh-CN|ja`（马来语 `zh-CN|ms`、菲律宾语 `zh-CN|fil`），Google 用 `sl`/`tl`，OpenAI 用语言全名拼提示词。目标语言若不被某个引擎支持（例如彩云返回 `rc != 0`），会自动回退到下一个引擎。

### 如何新增语言（语言注册表）

所有语言都集中在 `engines.py` 顶部的三张表里，界面（徽标、菜单、占位文案）与四个引擎都自动适配，**不需要改 UI 代码**：

| 常量 | 作用 |
| --- | --- |
| `LANGUAGES: Dict[str, str]` | 语言注册表：`语言代码 -> 显示名`（`LANG_NAMES` 就是它，`LANG_NAME` 是兼容别名） |
| `LANG_CODE: Dict[str, str]` | 语言代码 -> 引擎层短码（彩云 `trans_type`、Google `sl/tl` 用） |
| `LANG_PAIRS: List[Tuple[str, str]]` | 菜单「翻译语言 ▸」的可选方向 `(源语言, 目标语言)` |

新增一种语言（以法语 `fr` 为例）只需三步：

```python
# engines.py
LANGUAGES["fr"] = "Français"                       # 1. 显示名
LANG_CODE["fr"] = "fr"                             # 2. 引擎短码（彩云/Google 用）
LANG_PAIRS += [("zh-CN", "fr"), ("fr", "zh-CN")]   # 3. 菜单里出现的方向
```

- 彩云：`trans_type` 自动拼成 `zh2fr` / `fr2zh`；MyMemory：`langpair` 自动拼成 `zh-CN|fr`；Google：`sl`/`tl` 自动取 `LANG_CODE`；OpenAI 提示词自动取 `LANG_NAMES` 里的名字。
- **若新语言彩云不支持**（如 `ms` / `fil`）：同样只需在 `LANGUAGES` / `LANG_CODE` / `LANG_PAIRS` 各加条目——`CaiyunEngine.supports(src, tgt)` 只认 zh/en/ja/ko，`translate_with_fallback()` 的**引擎能力路由**会自动跳过彩云、直接走 MyMemory（不发无效请求、也不把彩云算作失败）；若某个新语言所有引擎都不支持，则抛 `AllEnginesFailed("没有支持 <源语言> → <目标语言> 的可用引擎")`。
- 浮窗徽标/菜单文案由 `engines.badge_label(src, tgt)` / `engines.pair_label(src, tgt)` 生成，新语言自动生效。
- 若某引擎支持但调用失败（返回错误码 / 超时），`auto` 模式会自动回退到下一个引擎；都不支持则状态栏/弹窗如实报错。
- 也可以直接在 `config.json` 里手写 `"source_lang": "fr", "target_lang": "zh-CN"`（菜单里没有的方向同样可用）。

引擎能力接口（`engines.BaseEngine`）：

| 方法 | 默认 | 说明 |
| --- | --- | --- |
| `available()` | `True` | 引擎当前是否可用（如 OpenAI 兼容未配置时为 `False`） |
| `supports(src, tgt)` | `True` | 是否支持该语言方向；`CaiyunEngine` 覆盖为「两端都在 `{zh-CN, en, ja, ko}` 内」 |

其他特性：

- 请求超时统一为 `(连接 3.5s, 读取 8s)`（Google 读取 6s）；长文本先按 `[。！？!?；;\n]` 和「英文句号+空格」分句，再贪心合并成块后逐块请求。
- 结果做 LRU 缓存（上限 200 条），命中时耗时记为 0.0s；浮窗在把任务丢进线程池**之前**先查缓存（`engines.cached_result()`），命中直接出译文，不占线程、不发请求。
- 空文本直接返回，不发请求。
- **彩云限流**：免费 token 短时限流（约 1 分钟），遇到 HTTP 403/429 会退避 0.6s 重试一次，仍失败则抛 `彩云小译：请求被限流，请稍后再试`，`auto` 模式会自动回退 MyMemory。
- 响应格式异常（非 JSON 对象/数组）统一抛 `EngineError("...响应格式异常")`，不会把 `KeyError`/`AttributeError` 漏到上层。

## 六、文件结构

```
src/
  main.py           入口：单实例、图标、托盘、共享右键菜单、热键线程、信号桥、调度、--check 自检
  autostart.py      开机自启动开关（「启动」文件夹快捷方式，不写注册表，纯 Python）
  config.py         默认配置 + config.json 读写（纯 Python；frozen 时配置文件在 exe 同目录）
  hotkey.py         ctypes 全局热键消息循环线程（纯 Python）
  win_input.py      剪贴板 / SendInput / 前台窗口 / 光标位置（纯 Python）
  engines.py        翻译引擎层：四个引擎 + 注册表 + 回退 + 缓存 + 分句 + 语言表（纯 Python）
  ui_float.py       F9 浮窗（PySide6）
  ui_popup.py       划词弹窗（PySide6）
  build_green.py    构建绿色版：PyInstaller onedir → ../dist/CC输入法/
  installer.py      绿色安装器（Tkinter 向导 + 静默模式，不写注册表）
  build_installer.py 构建安装版：PyInstaller onefile（内嵌绿色版 payload）→ ../dist/CC输入法-安装版.exe
  assets/           产品图标：cc.ico / cc_256.png / cc_logo.png / cc_64.png / cc_32.png
  tests/            QA 测试（pytest）
  requirements.txt  依赖
  config.json       运行时配置（首次运行生成）
  start.bat          双击启动
  create_shortcut.py  在桌面生成 CC输入法.lnk（源码运行方式用）
```

构建产物（在项目根，不在 `src/` 里）：

```
任务/2026-12-16-边写边译输入法/
  dist/
    CC输入法/               绿色版目录（CC输入法.exe + _internal/ + config.json + 使用说明.txt）
    CC输入法-安装版.exe       单文件绿色安装器
  输出/                     交付文档、验证记录与截图
```

`config.py` / `hotkey.py` / `win_input.py` / `engines.py` / `autostart.py` **不依赖 PySide6**，可以在无头环境下直接单测；`create_shortcut.py` / `installer.py` / `build_green.py` / `build_installer.py` 同样不依赖 PySide6（安装器只用标准库 + pylnk3）。

图标加载顺序：`sys._MEIPASS/assets/cc.ico`（打包后即 `_internal/assets/cc.ico`）→ exe 同目录 `assets/cc.ico` → 源码目录 `assets/cc.ico` → `cc_256.png` → 现场用 QPainter 画一个蓝底白字「CC」的圆角图标（任何一步都不会让程序起不来）。

## 七、资源占用与性能设计

- **一个线程池**：浮窗翻译与划词翻译共用 `QThreadPool.globalInstance()`，`configure_pool(1)` 把并发限制为 1，不再每次请求新建线程；排队中的过期任务（`generation` 已变）在真正发请求前直接跳过。
- **隐藏即停**：浮窗隐藏 / Esc / 上屏后立即停掉防抖 `QTimer`、`generation + 1` 作废在途结果，并清空输入框与预览文本；划词弹窗隐藏时停掉自动关闭定时器并清空原文/译文引用。
- **无常驻轮询**：全程序没有周期性定时器，空闲时 CPU 增量≈0。
- **防重入**：划词流程用 `_select_busy` 防止上一次取词翻译未结束时重复触发。
- **只查一次缓存**：命中缓存不进线程池。
- **轻量导入**：只 import 用到的 Qt 符号；`config / hotkey / win_input / engines / autostart` 纯 Python 模块不依赖 PySide6。
- **单份常量**：引擎显示名统一来自 `engines.ENGINE_LABELS`，语言名/短码来自 `engines.LANG_NAMES` / `engines.LANG_CODE`，HTTP 调用/超时/异常包装统一走 `engines._http_json()`，剪贴板重试参数统一为 `win_input._CLIPBOARD_RETRIES / _CLIPBOARD_RETRY_DELAY`。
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
5. 彩云/MyMemory 为公共免费端点，可能限流或变更：彩云免费 token 短时限流（约 1 分钟），此时 `auto` 模式会自动回退 MyMemory；MyMemory 对短句质量不稳定。**马来语 / 菲律宾语只有 MyMemory 支持（彩云不支持 ms / fil），其中 `Bahasa Melayu → 中文` 的免费记忆库质量不稳定，部分句子会错译**。需要稳定质量请配置 OpenAI 兼容接口。
6. 极少数情况下剪贴板被其他程序长时间占用，会导致本次粘贴失败（不影响程序运行）。
7. 「开机自启动」是在当前用户的「启动」文件夹里创建 / 删除 `CC输入法.lnk` 快捷方式（**不写注册表**，不需要管理员权限）；若启动文件夹不可写会弹窗提示并自动取消勾选。
8. 桌面快捷方式 `CC输入法.lnk` 里写的是**生成时那台机器**的 `pythonw.exe` 绝对路径与代码目录绝对路径：换机器或换了 Python 版本后，请重新执行一次 `python create_shortcut.py`（需 `pip install pylnk3`）。绿色版 / 安装版没有这个问题——它们的快捷方式指向安装目录里的 `CC输入法.exe`。
9. 绿色版目录 124.51 MB（PySide6 运行时占绝大部分：Qt6Core/Gui/Widgets、`opengl32sw.dll` 20.6 MB、Qt 翻译 7 MB 等）；为稳妥起见没有删 `opengl32sw.dll` 与 Qt 自带翻译，如需极致瘦身可手工删掉 `_internal/PySide6/opengl32sw.dll`（仅影响无显卡驱动的虚拟机回退渲染）。
