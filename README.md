<div align="center">

<img src="docs/images/logo.png" alt="CC Input logo" width="88" />

# CC Input

**Type in Chinese. See the English instantly. Press Enter to paste it.**

A lightweight, portable Windows input companion that shows a live translation beside what you type — and translates any selected text with a single hotkey.

[简体中文](README.zh-CN.md) · [Features](#features) · [Quick start](#quick-start) · [Usage](#usage) · [Configuration](#configuration) · [Build from source](#build-from-source)

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-2563EB)
![Python](https://img.shields.io/badge/python-3.13%2B-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt%206)-41CD52?logo=qt&logoColor=white)
![Portable](https://img.shields.io/badge/portable-no%20registry-6B7280)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

![CC Input floating window](docs/images/float-en.png)

## Why CC Input

Writing in a second language is slow when you have to switch to a translator, copy, paste, and
switch back. CC Input keeps the translation **next to your cursor**:

- **No extra window juggling** — a compact floating window opens near the mouse; the translation
  appears on the right as you type.
- **No copy-paste dance** — press `Enter` and the translation is pasted straight into the app you
  were typing in (and optionally sends Enter for you).
- **No clutter** — the window starts at two lines high, grows only as you type, and collapses to
  its title bar when you need the screen space back.
- **No installation footprint** — portable by design: no registry writes, no Python needed,
  settings live in `config.json` next to the executable.

## Features

| | |
| --- | --- |
| **Live side-by-side translation** | Type in the floating window; the translation updates as you pause typing. |
| **One-key paste** | `Enter` pastes the translation and sends; `Ctrl+Enter` pastes only. |
| **Selection translation** | Select text in any app and press `F8`; a popup appears near the cursor and auto-closes. |
| **Six languages, ten directions** | 中文, English, 日本語, 한국어, Bahasa Melayu, Filipino — with Chinese as the hub. |
| **Multi-engine fallback** | Caiyun → MyMemory → Google automatically; optional OpenAI-compatible engine. |
| **Bilingual UI** | 简体中文 / English, follows the system language, switchable live from the tray menu. |
| **Unobtrusive window** | Auto height (2–8 lines), collapse to title bar, pin on top (off by default), drag borders/corners to resize. |
| **Icon-only title bar** | Globe (language menu), pin, collapse/expand, close — hover for tooltips. |
| **Customizable shortcut** | Create a desktop shortcut from the menu; customize its name and icon. |
| **Portable & private** | No registry entries; config stays in a local JSON file. |

<p align="center">
  <img src="docs/images/float-zh.png" alt="Chinese interface" width="49%" />
  <img src="docs/images/collapsed.png" alt="Collapsed to title bar" width="49%" />
</p>

## Platform support

| Platform | Status | Notes |
| --- | --- | --- |
| Windows 10 / 11 (x64) | Supported | Prebuilt portable zip and installer on the [Releases](../../releases) page; run from source with Python 3.13+. |
| macOS | Not supported yet | No macOS build. The input layer (`win_input.py`, `hotkey.py`, `autostart.py`, `shortcut.py`, `installer.py`) is Windows-specific — Win32 clipboard, `SendInput`, `RegisterHotKey`, `.lnk` shortcuts, `.bat` uninstaller — so a macOS port needs a new backend (NSPasteboard / CGEventTap with Accessibility permission, LaunchAgents, a signed and notarized `.app`). On the roadmap. |
| Linux | Not supported | Depends on the same Windows-specific input layer; no plan yet. |

## Quick start

### Option A — Download a build

Grab the latest release from the [Releases](../../releases) page:

| Package | Description |
| --- | --- |
| `CC-Input-v0.1.0-win64-portable.zip` | Portable folder — unzip anywhere and run `CC输入法.exe`. Nothing else to install. |
| `CC-Input-Setup-v0.1.0.exe` | Single-file installer wizard (still portable: no registry entries). Supports silent install / uninstall. |

> Windows 10 / 11 (64-bit). Translation requires an internet connection.

### Option B — Run from source

```bash
git clone https://github.com/leopeng79/cc-input.git
cd cc-input/src
pip install -r requirements.txt
python main.py
```

Requires Python 3.13+ with PySide6 (Qt 6), `requests`, `pywin32` and `pylnk3` (see `src/requirements.txt`).

## Usage

| Hotkey | Action |
| --- | --- |
| `F9` | Show / hide the floating window |
| `F8` | Translate the selected text (select first, then press) |
| `Enter` | Paste the translation and send |
| `Ctrl+Enter` | Paste the translation only |
| `Shift+Enter` | New line in the input box |
| `Esc` | Cancel and hide |

**Floating window tips**

- Click the **`中文 ⇄ English`** badge to swap the translation direction.
- Click the **globe** icon in the title bar to pick any of the 10 language directions.
- **Pin** keeps the window always on top; unpinned (default), it steps behind your browser when
  you click away. **Collapse** shrinks it to the title bar. Drag any border or corner to resize.
- The window grows as you type more lines and shrinks back when you delete (2–8 lines visible).

**Tray menu** (right-click the tray icon): open window, translate selection, swap languages,
translation engine, translation language, auto-send, launch at startup, create desktop shortcut,
help, open `config.json`, about, **interface language**, quit.

## Translation engines

| Key | Engine | Notes |
| --- | --- | --- |
| `caiyun` | Caiyun (彩云小译) | Default. Free, fast, no sign-up. Chinese / English / Japanese / Korean only. Short rate-limit windows fall back automatically. |
| `mymemory` | MyMemory | Free. Supports all six languages, including Malay and Filipino. |
| `google` | Google (free gtx endpoint) | Free, but may be slow or unreachable depending on your network. Optional. |
| `openai` | OpenAI-compatible | Bring your own endpoint: fill `openai.base_url`, `api_key`, `model` in `config.json`. |

`engine: "auto"` tries the engines in the order above and silently moves to the next one when an
engine fails or does not support the chosen language pair.

## Configuration

`config.json` lives next to the executable (or in `src/` when running from source) and is created
with defaults on first run:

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

| Key | Description |
| --- | --- |
| `float_hotkey` / `select_hotkey` | Global hotkeys for the floating window / selection translation. Default `F9` / `F8`; combos such as `Ctrl+Alt+F9` are supported. |
| `source_lang` / `target_lang` | Translation direction: `zh-CN`, `en`, `ja`, `ko`, `ms`, `fil`. |
| `engine` | `auto` / `caiyun` / `mymemory` / `google` / `openai`. |
| `auto_send` | Send Enter after pasting the translation. |
| `debounce_ms` | Pause before translating while typing. |
| `popup_timeout_ms` | Auto-close delay of the selection popup. |
| `openai.*` | OpenAI-compatible endpoint settings (all three required to enable). |
| `window.width` / `window.pinned` | Last window width and whether the window is pinned on top. |
| `shortcut.name` / `shortcut.icon` | Name (without `.lnk`) and icon file for the desktop shortcut created from the menu. |
| `ui.lang` | Interface language: `auto` (follow system) / `zh` / `en`. |

## Build from source

```bash
pip install -r src/requirements.txt pyinstaller
python src/build_green.py        # -> dist/CC输入法/        portable folder (PyInstaller onedir)
python src/build_installer.py    # -> dist/CC输入法-安装版.exe   single-file installer (Tkinter wizard)
```

- `build_green.py` writes the portable folder with `CC输入法.exe`, `config.json`,
  `使用说明.txt` (Chinese) and `Usage_EN.txt` (English).
- `build_installer.py` embeds the portable folder into one installer executable. Silent mode:
  `CC输入法-安装版.exe --silent --dir D:\CC输入法 [--shortcut-name NAME] [--no-shortcuts] [--no-launch]`,
  uninstall: `CC输入法-安装版.exe --silent --uninstall [--dir D:\CC输入法]`. `--lang zh|en` selects the
  wizard language.

## Testing

```bash
cd src
python -m pytest tests -q                 # unit + offscreen GUI tests; network tests are skipped
QA_LIVE=1 python -m pytest tests/test_live.py -q -s   # real-network tests (optional)
python main.py --check                    # offscreen smoke check (add CC_CHECK_TRANSLATE=1 for a live probe)
```

Tests run with `QT_QPA_PLATFORM=offscreen`; the suite fixes the interface to Chinese for
deterministic assertions and covers English / live language switching separately.

## Project structure

```text
cc-input/
├─ src/                     application source (pure-Python core + PySide6 UI)
│  ├─ main.py               entry point: tray, menu, hotkeys, controller
│  ├─ ui_float.py           floating window (custom-painted icons, auto height, resize)
│  ├─ ui_popup.py           selection translation popup
│  ├─ engines.py            translation engines, language registry, fallback & cache
│  ├─ i18n.py               zh / en string table and language resolution
│  ├─ config.py             default config and JSON persistence
│  ├─ hotkey.py             global hotkey thread with fallback chains
│  ├─ win_input.py          Windows input helpers (copy selection, paste, cursor)
│  ├─ shortcut.py           .lnk creation (pylnk3)
│  ├─ autostart.py          Startup-folder shortcut (no registry)
│  ├─ installer.py          Tkinter installer wizard + silent mode
│  ├─ build_green.py / build_installer.py
│  ├─ create_shortcut.py    CLI shortcut creator
│  ├─ assets/               icon set
│  └─ tests/                pytest suite (core, engines, offscreen GUI, i18n, live)
├─ docs/
│  ├─ DEVELOPMENT.zh-CN.md  detailed developer notes (Chinese)
│  └─ images/               screenshots used in the READMEs
├─ .github/workflows/ci.yml Windows CI: pyflakes, pytest, --check
├─ CHANGELOG.md
└─ LICENSE (MIT)
```

## Notes & limitations

- **Windows only** — see [Platform support](#platform-support). Uses Win32 APIs for global hotkeys,
  clipboard paste and cursor position; macOS and Linux are not supported yet.
- **Free translation endpoints are third-party services** — they may rate-limit or change without
  notice; `auto` mode falls back to the next engine when one fails.
- **Elevated windows** — if the target window runs as administrator, pasting may be blocked by
  Windows UIPI; run CC Input at the same privilege level if you need this.
- **Shortcut name** — the default shortcut and executable names use the Chinese product name
  (`CC输入法`); both are customizable (`shortcut.name`, `--shortcut-name`).

## Contributing

Issues and pull requests are welcome. For code changes, please run `python -m pyflakes *.py tests/*.py`
and `python -m pytest tests -q` in `src/` before opening a PR, and keep new user-facing text in both
Chinese and English (`src/i18n.py`).

## License

[MIT](LICENSE) © 2026 leopeng79
