<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg" />
  <img src="docs/images/logo.svg" alt="CC Input logo" width="120" />
</picture>

# CC Input

**Type in one language. See another instantly. Press Enter to paste it.**

A lightweight, portable Windows input companion that shows a live translation beside what you type, translates any selected text with a single hotkey, and turns a press of `F10` plus a spoken sentence into translated text pasted into your app. 18 languages, any-to-any direction, translation history, an emoji panel, seven interface styles (Apple-style panel by default), frosted-glass menus, pluggable translation and speech engines.

[简体中文](README.zh-CN.md) · [Features](#features) · [Quick start](#quick-start) · [Usage](#usage) · [Engines](#translation-engines) · [Custom engines](#custom-engines) · [Configuration](#configuration) · [Build from source](#build-from-source) · [Changelog](CHANGELOG.md)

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
| **Voice input** | Press `F10` to start recording (a live timer shows in the status bar), press again to stop and recognize; the recognized text is filled into the input box and translated — with auto-send on, the translation is pasted and Enter is pressed. The maximum recording length is decided by the speech engine's `max_seconds` (auto-stops when reached). Works with any OpenAI-compatible `/audio/transcriptions` endpoint (OpenAI, Groq, SiliconFlow, a local whisper server, …) and custom speech engines, with automatic fallback. |
| **18 languages, any direction** | Menus list languages alphabetically (A–Z by English name): العربية (Arabic), বাংলা (Bengali), 简体中文 (Chinese Simplified), 繁體中文 (Chinese Traditional), English, Filipino, Français (French), Deutsch (German), हिन्दी (Hindi), Bahasa Indonesia (Indonesian), 日本語 (Japanese), 한국어 (Korean), Bahasa Melayu (Malay), Português (Portuguese), Español (Spanish), ไทย (Thai), Türkçe (Turkish), Tiếng Việt (Vietnamese) — pick any source and target (306 directions). RTL languages such as Arabic are right-aligned automatically. |
| **Translation history** | Every successful translation is saved to `history.json` (up to 100 entries). Open it from the menu (**History…**) or the clock icon in the title bar to search, refill an entry into the window and retranslate, copy its translation, delete entries or clear all. |
| **Emoji panel** | The smiley icon in the title bar opens 4 categories (Smileys / Gestures / Hearts & celebration / Symbols & everyday) × 24 full-color emoji; click one to insert it at the cursor and translate (translation engines keep emoji intact). |
| **Multi-engine fallback** | Caiyun → MyMemory → Google automatically; optional OpenAI-compatible engine; add your own engines (LibreTranslate, DeepL, Ollama, any HTTP API). |
| **Seven interface styles** | **Apple Style** by default (light-gray professional panel, white fields, system-blue accent), plus Follow System (light/dark), Macaron, Morandi, Cyberpunk, GTA6 sunset and Pixel — switch live from the tray menu. |
| **Frosted-glass menus** | The main menu and every submenu (engine, languages, interface language, interface style, …) use Windows acrylic blur with a translucent rounded panel and crisp, readable text. |
| **Bilingual UI** | 简体中文 / English, follows the system language, switchable live from the tray menu. |
| **System-aware default direction** | First launch picks the translation direction from your Windows language: Chinese → 简体中文 → English; Français → French → English; English → English → 简体中文. Pick a direction yourself once and it is remembered. |
| **Unobtrusive window** | Auto height (2–8 lines), collapse to title bar, pin on top (off by default), drag borders/corners to resize. |
| **Icon-only title bar** | Globe (choose languages), smiley (emoji), pin (always on top), collapse/expand, clock (history), menu (☰), close — concise hover tooltips; the engine drop-down has one too. The ☰ button opens the same menu as the tray icon. |
| **Editable hotkeys** | Menu → **Hotkey Settings…**: three rows for the floating window / selection translation / voice input; click a key box and press the new combination to record it, with validation, one-click reset and instant apply; rolls back with a message if the key is taken or duplicated. |
| **Customizable shortcut** | Create a desktop shortcut from the menu; customize its name and icon. |
| **Portable & private** | No registry entries; config stays in a local JSON file. |

<p align="center">
  <img src="docs/images/float-zh.png" alt="Chinese interface" width="49%" />
  <img src="docs/images/float-emoji.png" alt="Emoji and translation" width="49%" />
</p>
<p align="center">
  <img src="docs/images/emoji-panel.png" alt="Emoji panel" width="38%" />
  <img src="docs/images/history-dialog.png" alt="Translation history" width="56%" />
</p>

## Platform support

| Platform | Status | Notes |
| --- | --- | --- |
| Windows 10 / 11 (x64) | Supported | Prebuilt portable zip and installer on the [Releases](https://github.com/leopeng79/cc-input/releases) page; run from source with Python 3.13+. |
| macOS | Not supported yet | No macOS build. The input layer (`win_input.py`, `hotkey.py`, `autostart.py`, `shortcut.py`, `installer.py`) is Windows-specific — Win32 clipboard, `SendInput`, `RegisterHotKey`, `.lnk` shortcuts, `.bat` uninstaller — so a macOS port needs a new backend (NSPasteboard / CGEventTap with Accessibility permission, LaunchAgents, a signed and notarized `.app`). On the roadmap. |
| Linux | Not supported | Depends on the same Windows-specific input layer; no plan yet. |

## Quick start

### Option A — Download a build

Grab the latest release from the [Releases](https://github.com/leopeng79/cc-input/releases) page:

| Package | Description |
| --- | --- |
| `CC-Input-v0.4.0-win64-portable.zip` | Portable folder — unzip anywhere and run `CC输入法.exe`. Nothing else to install. |
| `CC-Input-Setup-v0.4.0.exe` | Single-file installer wizard (still portable: no registry entries). Supports silent install / uninstall. |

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
| `F10` | Voice input: press once to record, press again to stop and recognize (text is filled in and translated; with auto-send on it is pasted with Enter) |
| `Enter` | Paste the translation and send |
| `Ctrl+Enter` | Paste the translation only |
| `Shift+Enter` | New line in the input box |
| `Esc` | Cancel and hide (also cancels recording / recognition) |

**Floating window tips**

- Click the language badge (e.g. **`Chinese (Simplified) ⇄ English`**) to swap the translation direction.
- Click the **globe** icon in the title bar to pick the **source** and **target** language from 18 languages (any-to-any, 306 directions; listed alphabetically). RTL languages such as Arabic are right-aligned automatically.
- Click the **smiley** icon to open the emoji panel and insert an emoji at the cursor; click the **clock** icon to open translation history.
- Press **`F10`** to start voice input (the status bar shows `● Listening m:ss / m:ss — press F10 to stop`), press again to stop and recognize; the longest recording is set by the speech engine's `max_seconds` and auto-stops at the limit.
- Click the **☰ menu** icon in the title bar (between the clock icon and ✕) to open the full
  menu right from the window — no need to reach for the tray icon. It stays available when the
  window is collapsed.
- **Pin** keeps the window always on top; unpinned (default), it steps behind your browser when
  you click away. **Collapse** shrinks it to the title bar. Drag any border or corner to resize.
- The window grows as you type more lines and shrinks back when you delete (2–8 lines visible).

**Tray menu** (right-click the tray icon, or click the ☰ button in the floating window; grouped by
function): open window, translate selection, **voice input (F10)**, **history…**, swap languages ｜
translation engine, translation language (source / target, plus **Auto direction (follow system)**),
**interface language**, **interface style** ｜ **Hotkey Settings…** ｜ auto-send, launch at startup,
create desktop shortcut ｜ help, open `config.json`, about ｜ quit.

**Hotkey Settings**: choose **Hotkey Settings…** from the menu; the dialog has three rows — floating
window, selection translation and voice input. Click a key box and press the new combination
(single keys are limited to `F1`–`F24`; letters, digits, Space, etc. need `Ctrl` / `Alt` / `Shift` /
`Win`; press `Esc` to cancel recording). The three hotkeys must be different. **Save** re-registers
the global hotkeys immediately; if a key is already used by another program, the previous hotkeys
are restored and a message explains why. The dialog is styled with the active interface theme.

<p align="center">
  <img src="docs/images/hotkeys.png" alt="Hotkey Settings dialog" width="460" />
</p>

## Voice input · History · Emoji

### Voice input (default hotkey `F10`)

1. Configure a speech engine in the `speech` section of `config.json` (see **Speech recognition engines** below; the default uses an OpenAI-compatible `/audio/transcriptions` endpoint).
2. Press `F10` (or use **Voice Input** in the menu): the floating window appears and starts recording; the status bar shows `● Listening m:ss / m:ss — press F10 to stop` and the hint reads `Press F10 again to stop · Esc cancels`.
3. Press `F10` again (or let it reach the speech engine's `max_seconds` limit): the status bar shows `Recognizing speech…`, then the recognized text is filled into the input box and translated immediately.
4. With `auto_send = true` (default) the translation is pasted into the window you were typing in and Enter is sent; with `auto_send = false` the recognized text and translation stay in the floating window for you to review and press Enter.

<p align="center">
  <img src="docs/images/voice-recording.png" alt="Voice recording in progress" width="640" />
</p>

- While recording, Enter does not submit and Esc cancels and discards the recording; pressing `F10` while recognizing is ignored; Esc while recognizing discards the result (nothing is filled in or pasted).
- Audio is recorded as 16 kHz / 16-bit / mono WAV through the built-in Windows `winmm` (`waveIn`) API — no extra dependencies.
- **The longest recording is decided by the speech engine**: each engine has `max_seconds` (5–300 s, default 60); recording stops and recognition starts automatically at the limit.
- The recognition language hint is derived from the current source language (`zh-CN` / `zh-TW` → `zh`, `fil` → `tl`, otherwise the same code such as `ar` / `hi` / `tr` / `bn`); an engine's `language` field overrides it; empty means auto-detect.
- Multiple speech engines are supported with automatic fallback: `speech.openai` (any OpenAI-compatible endpoint such as OpenAI, Groq, SiliconFlow or a local whisper server) and `speech.custom_engines` (`type = openai` or `generic` HTTP); `speech.engine` picks the preferred one and failures fall back to the next available engine.

### History

- Every successful translation (floating window and selection translation) saves source text, translation, language pair, engine and time to `history.json` next to `config.json` (UTF-8, atomic writes).
- Up to 100 entries; the same source text + same direction keeps only the latest entry on top; empty source or translation is not recorded.
- Open it from **History…** in the menu or the clock icon in the title bar: search source or translation; double-click an entry or press **Use Original** to refill it into the floating window (switching back to its language pair) and translate immediately; **Copy Translation** copies the translation; **Delete** removes the selected entry; **Clear All** empties the history.
- A corrupt history file is treated as empty and never breaks translation; delete `history.json` to reset.

### Emoji

- Click the smiley icon in the title bar to open the emoji panel: Smileys / Gestures / Hearts & celebration / Symbols & everyday, 24 emoji each (8 columns × 3 rows). Clicking an emoji inserts it at the cursor and triggers translation.
- Translation engines (Caiyun / MyMemory / Google, tested) keep emoji intact; if a custom engine drops them, that is the engine's own behavior.
- The panel uses the `Segoe UI Emoji` font that ships with Windows; on systems without it emoji may render monochrome or as boxes.

## Translation engines

| Key | Engine | Notes |
| --- | --- | --- |
| `caiyun` | Caiyun (彩云小译) | Default. Free, fast, no sign-up. Chinese / English / Japanese / Korean only. Short rate-limit windows fall back automatically. |
| `mymemory` | MyMemory | Free. Supports all 18 languages. |
| `google` | Google (free gtx endpoint) | Free, but may be slow or unreachable depending on your network. Optional. |
| `openai` | OpenAI-compatible | Bring your own endpoint: fill `openai.base_url`, `api_key`, `model` in `config.json`. |
| *custom* | Your own engines | Added in `config.json` → `custom_engines` (see below). |

`engine: "auto"` tries the engines in the order above and silently moves to the next one when an
engine fails or does not support the chosen language pair (for example Caiyun only handles
Chinese / English / Japanese / Korean, so Thai or French goes straight to MyMemory).

Speed details: a failed engine is **cooled down for 60 seconds** and moved behind healthy engines,
so `auto` mode does not wait for the same timeout on every keystroke; long texts are split into
chunks and translated **in parallel** (up to 3 at a time, order preserved; Caiyun stays sequential
to respect its free-token rate limit); repeated phrases are served from an in-memory LRU cache
(200 entries) without touching the network.

## Custom engines

You can plug in open-source or third-party engines without touching the code — add entries to
`custom_engines` in `config.json` and restart CC Input. Each entry has a unique `key` (lowercase
letters, digits, underscores), a display `name`, a `type`, and type-specific fields. Invalid or
duplicate entries are ignored; built-in engines cannot be overridden. Registered engines appear in
the engine menu and at the end of the `auto` fallback chain.

| `type` | What it talks to | Required fields |
| --- | --- | --- |
| `libretranslate` | [LibreTranslate](https://github.com/LibreTranslate/LibreTranslate) (self-hosted or public, open source) | `url` (e.g. `http://localhost:5000`), optional `api_key` |
| `deepl` | DeepL API (Free / Pro) | `api_key`; optional `url` (auto-selected from the `:fx` suffix) |
| `openai` | Any OpenAI-compatible `/chat/completions` endpoint: Ollama, LM Studio, vLLM, DeepSeek, OpenRouter… | `url`, `model`; optional `api_key` (not needed for local servers) |
| `generic` | Any HTTP JSON API | `url`, `method` (`GET`/`POST`), optional `headers`, `body`, `response_path`, `lang_map` |

```json
{
  "custom_engines": [
    {
      "key": "libretranslate",
      "name": "LibreTranslate (local)",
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
      "name": "My Translation API",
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

- **Templates** (`generic`, and `url`/`headers`/`body` of any type): `{text}`, `{src}`, `{tgt}`,
  `{api_key}` are replaced at request time. `response_path` is a dot path into the JSON response
  (`translations.0.text`); when omitted, `translatedText` / `translation` are tried.
- **Language codes**: `libretranslate` maps `zh-CN → zh`, `zh-TW → zt`, `fil → tl`; `deepl` maps to
  `ZH-HANS` / `ZH-HANT` / `PT-BR` / `EN-US` … and is skipped automatically for Malay and Filipino.
  Use `lang_map` to override any code for a custom engine.
- **Timeouts**: optional `timeout` (seconds, default 8, max 60).
- **Security note**: `api_key` is stored in plain text in `config.json` — keep the file private and
  never commit your own `config.json` with keys.

## Speech recognition engines

Voice input (`F10`) is configured in the `speech` section of `config.json`: one built-in OpenAI-compatible engine plus any number of custom speech engines.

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
        "name": "Local FunASR",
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

| Key | Description |
| --- | --- |
| `speech.engine` | Preferred speech engine: `auto` (default, first available in registration order) / `openai` / a custom engine `key`. |
| `speech.openai.base_url` | OpenAI-compatible base URL; `/audio/transcriptions` is appended automatically. `api_key` may be omitted when the URL points to localhost (`127.0.0.1` / `localhost`). |
| `speech.openai.api_key` / `model` | API key (`Authorization: Bearer`) and model name (default `whisper-1`). |
| `speech.openai.language` | Recognition language hint (ISO 639-1 such as `zh` / `en`); empty = auto-detect. At runtime the source-language mapping takes precedence. |
| `speech.openai.max_seconds` / `timeout` | Longest recording in seconds (5–300, default 60; auto-stops and recognizes at the limit) and recognition request timeout (5–600 s, default 60). |
| `custom_engines[].key` / `name` / `type` | Unique key (lowercase start, `a-z0-9_`, 2–32 chars, not `openai`) / display name / `openai` or `generic`. |
| `custom_engines[].url` / `api_key` / `model` | Endpoint URL (`http://` or `https://`); `openai` type needs `url` + `model` + `api_key` or a localhost URL. |
| `custom_engines[].headers` / `fields` / `file_field` / `response_path` | `generic` only: custom request headers, extra multipart form fields (`{language}` is replaced by the language code), file field name (default `file`), dot path to the text in the JSON response (default `text`; non-JSON responses are treated as plain text). |
| `custom_engines[].max_seconds` / `timeout` / `language` | Same as the built-in engine. |

- Recognition uploads `speech.wav` (`audio/wav`) as `multipart/form-data`; failures fall back to the next available speech engine.
- `api_key` is stored in plain text in `config.json` — keep it private. Cloud recognition may incur provider fees and sends your audio to the configured engine.

## Configuration

`config.json` lives next to the executable (or in `src/` when running from source) and is created
with defaults on first run:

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

| Key | Description |
| --- | --- |
| `float_hotkey` / `select_hotkey` | Global hotkeys for the floating window / selection translation. Default `F9` / `F8`; combos such as `Ctrl+Alt+F9` are supported. Editable from **Hotkey Settings…** in the menu. |
| `voice_hotkey` | Voice input hotkey, default `F10`; press once to record, press again to stop and recognize. Editable from **Hotkey Settings…** (the three hotkeys must differ). |
| `source_lang` / `target_lang` | Translation direction: `zh-CN`, `zh-TW`, `en`, `ja`, `ko`, `ms`, `fil`, `th`, `id`, `vi`, `fr`, `de`, `es`, `pt`, `ar`, `hi`, `tr`, `bn` (any two different languages). |
| `direction_auto` | `true` (default): first launch picks the direction from your Windows display language. Set to `false` automatically once you choose a direction yourself; re-enable from the menu under Translation Language → Auto direction. |
| `engine` | `auto` / `caiyun` / `mymemory` / `google` / `openai` / any `custom_engines` key. |
| `auto_send` | Send Enter after pasting the translation; also controls whether voice input pastes and sends automatically once recognized and translated. |
| `debounce_ms` | Pause before translating while typing. |
| `popup_timeout_ms` | Auto-close delay of the selection popup. |
| `openai.*` | OpenAI-compatible endpoint settings (all three required to enable). |
| `window.width` / `window.pinned` | Last window width and whether the window is pinned on top. |
| `shortcut.name` / `shortcut.icon` | Name (without `.lnk`) and icon file for the desktop shortcut created from the menu. |
| `ui.lang` | Interface language: `auto` (follow system) / `zh` / `en`. |
| `ui.theme` | Interface style: `apple` (default, Apple professional panel) / `system` (follow OS light/dark) / `macaron` / `morandi` / `cyberpunk` / `gta6` / `pixel`. |
| `custom_engines` | List of user-defined translation engines (see [Custom engines](#custom-engines)). |
| `speech.engine` | Preferred speech engine: `auto` or `openai` / a custom speech engine key. |
| `speech.openai.*` | OpenAI-compatible speech recognition settings: `base_url`, `api_key`, `model`, `language`, `max_seconds` (5–300, default 60), `timeout` (5–600 s, default 60). |
| `speech.custom_engines` | List of custom speech engines (`type = openai` or `generic`; see [Speech recognition engines](#speech-recognition-engines)). |

## Interface styles

Pick a style from the tray menu (or the ☰ menu on the floating window) → **Interface Style**, or
set `ui.theme` in `config.json`. The choice applies instantly to the floating window and the
selection popup and is remembered. All menus and submenus use frosted glass and follow the selected
style (light or dark acrylic).

![Seven interface styles: Apple, Follow System, Macaron, Morandi, Cyberpunk, GTA6, Pixel](docs/images/themes.png)

| Style | Look |
| --- | --- |
| `apple` | **Apple Style (default)** — light-gray professional panel `#F5F5F7`, white input fields, system-blue `#0071E3` accent, 12 px radius, Segoe UI. |
| `system` | **Follow System** — Apple Style when Windows is light; switches to the Apple dark panel (`#1C1C1E` + `#0A84FF`) when Windows is dark, and follows live changes. |
| `macaron` | Cream-pink card, raspberry accent, generous 16 px radius. |
| `morandi` | Warm greige card, sage accent, muted and calm. |
| `cyberpunk` | Deep-space navy, neon-cyan border, hot-pink badge. |
| `gta6` | Sunset gradient card (pink → orange → violet), cream input fields, amber accent. |
| `pixel` | 8-bit navy card, hard 2 px borders, square corners, NES palette, monospace font. |

## Updating

1. Download the newer portable zip or installer from [Releases](https://github.com/leopeng79/cc-input/releases).
2. Portable: unzip over the old folder (or into a new one) and **keep your `config.json`** — all
   settings, custom engines and themes live there. Installer: run it over the existing install; the
   existing `config.json` is preserved.
3. See [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Roadmap

- macOS / Linux support (needs a new input backend; see [Platform support](#platform-support)).
- GUI for managing custom engines (today: `config.json`).
- More interface styles and community themes.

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
│  ├─ ui_float.py           floating window (custom-painted icons, emoji panel, voice state machine)
│  ├─ ui_popup.py           selection translation popup
│  ├─ ui_history.py         translation history dialog (search / refill / copy / delete / clear)
│  ├─ ui_emoji.py           emoji picker panel (4 categories × 24, 8-column grid)
│  ├─ ui_hotkeys.py         hotkey settings dialog (window / selection / voice)
│  ├─ themes.py             seven interface styles, Apple light/dark palettes, QSS templates
│  ├─ menu_glass.py         frosted-glass menu hook (translucent QSS + Windows acrylic blur)
│  ├─ win_blur.py           Win32 acrylic blur / rounded corners via ctypes (Qt-free)
│  ├─ engines.py            translation engines, language registry (18 languages), fallback & cache
│  ├─ speech.py             voice input: winmm recording + OpenAI-compatible / custom speech engines
│  ├─ history.py            translation history store (history.json, dedupe, cap 100, atomic writes)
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
│  └─ tests/                pytest suite (core, engines, offscreen GUI, i18n, speech, history, live)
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
- **Voice input needs a speech engine** — fill in the `speech` section (an API key or a localhost recognition server) and have a working microphone and network (unless local). No offline speech model or API key is bundled; cloud recognition may incur provider fees and uploads your recording to the configured engine.
- **History file** — `history.json` next to `config.json` stores your translated texts (up to 100 entries); keep the folder private. Delete the file to reset.
- **Emoji rendering** — the panel uses Windows' `Segoe UI Emoji`; systems without it may show monochrome glyphs or boxes.

## Changelog & versioning

Releases follow [Semantic Versioning](https://semver.org/) and every version is documented in
[CHANGELOG.md](CHANGELOG.md) (Keep a Changelog format). GitHub [Releases](https://github.com/leopeng79/cc-input/releases) carry the
matching release notes and downloadable builds.

## Contributing

Issues and pull requests are welcome. For code changes, please run `python -m pyflakes *.py tests/*.py`
and `python -m pytest tests -q` in `src/` before opening a PR, and keep new user-facing text in both
Chinese and English (`src/i18n.py`).

## License

[MIT](LICENSE) © 2026 leopeng79
