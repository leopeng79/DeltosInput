<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/logo-dark.svg" />
  <img src="docs/images/logo.svg" alt="DeltosInput logo" width="120" />
</picture>

# DeltosInput

**Type in one language. See another instantly. Press Enter to paste it.**

A lightweight, portable Windows writing companion that shows a live translation beside what you type, turns on **instant translation** with `F8` (hover any word for a dictionary card with phonetics, or select a sentence for a full translation — with **read-aloud** in a female or male voice), turns a spoken sentence (`F10` or the mic button, with a live countdown) into translated text pasted into your app, and keeps your text safe with one-click clear, restore and history. 18 languages, any-to-any direction, an emoji panel, seven interface styles (Apple-style panel by default), frosted-glass menus, pluggable translation and speech engines (including the free **Tencent Hunyuan** engine), offline **Whisper small** recognition and **Kokoro** read-aloud — and you can add your own translation engine from the UI in a few clicks.

[简体中文](README.zh-CN.md) · [Features](#features) · [Quick start](#quick-start) · [Usage](#usage) · [Engines](#translation-engines) · [Custom engines](#custom-engines) · [Configuration](#configuration) · [Build from source](#build-from-source) · [Changelog](CHANGELOG.md)

![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-2563EB)
![Python](https://img.shields.io/badge/python-3.13%2B-3776AB?logo=python&logoColor=white)
![UI](https://img.shields.io/badge/UI-PySide6%20(Qt%206)-41CD52?logo=qt&logoColor=white)
![Portable](https://img.shields.io/badge/portable-no%20registry-6B7280)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

![DeltosInput demo — live translation, voice input, clear & restore, history, instant translation (hover word lookup & select a sentence)](docs/images/deltosinput-demo.gif)

## Why DeltosInput

Writing in another language usually means leaving your work: open a translator, copy the text across, paste it back, then fix what broke. DeltosInput removes that detour by keeping translation **where you are typing** — and adds the tools to finish the job without reaching for the mouse.

**What it fixes**

- **Window switching** — a compact floating window opens beside the cursor; the translation appears on the right as you type, across 18 languages in any direction.
- **Copy-paste round trips** — `Enter` pastes the translation into the app you were typing in (and can send it); turn on **instant translation** with `F8` and just hover a word (dictionary card with phonetics) or drag-select a sentence (full translation) in any app.
- **Typing when you could speak** — press `F10` or click the mic; a live countdown shows the time left, and the recognized speech is filled in, translated and ready to send.
- **Reading it out loud** — the popup has a small speaker button that reads the word or translation aloud (offline Kokoro voice, female or male).
- **Losing text you typed** — one click clears a long draft; **Restore** brings back the last 10 inputs in order; **History** keeps every translation and refills the window with a single click.
- **Flaky free translation services** — engines fall back automatically (Tencent Hunyuan → Caiyun → Mozhi (Yandex) → MyMemory → Google), and you can add your own right from the engine drop-down (DeepL, Azure Translator, Google Cloud Translation, LibreTranslate, Ollama, any OpenAI-compatible API).
- **Installation and clutter** — portable, no registry, no Python runtime; the window stays two lines high, grows with both your input and the translation (always one spare line), collapses to its title bar, and can be pinned on top with its position and size locked.

**In one sentence** — a lightweight Windows writing companion that translates as you type, types what you say, and never loses your text.

## Why the name DeltosInput?

*Deltos* (Greek **δέλτος**) is the foldable writing tablet of the ancient Greek and wider Mediterranean world: a wooden frame with recessed wax — sometimes tinted or mixed with oil — scratched with a metal, bone or wood stylus and smoothed flat again to be reused. Folded on its hinge, it held two writing surfaces facing each other. Put next to *Input*, it carries three ideas that describe this app:

- **A scratchpad, not a document** — like wax, text is cheap to try, rewrite and erase; nothing is committed until you press Enter.
- **Two facing panels** — the hinge maps directly onto the side-by-side layout of **source and translation**, **input and preview**.
- **The tool is the gesture** — a stylus on a tablet is the simplest possible "type → convert" interaction: what you write is immediately something else.

The logo keeps the same picture: a dark rounded tablet with two columns, a glowing stylus in the middle, **Δ** on the left and **λ** on the right — the first and the middle letter of *Deltos*.

## Features

| | |
| --- | --- |
| **Live side-by-side translation** | Type in the floating window; the translation updates as you pause typing. |
| **One-key paste** | `Enter` pastes the translation and sends; `Ctrl+Enter` pastes only. |
| **Instant translation (`F8`)** | Press `F8` to turn instant translation on or off (a toast confirms it). **Hover** any word in any app for ~0.45 s: a white card appears beside the cursor with the word, phonetics and definitions (UIA text + Win32 `Edit` fallback). **Drag-select** text and release: a card with the full translation appears. The card never steals focus, adapts its size to the content, has **pin** (stays open, drag it anywhere), **×** (close), **read-aloud** with a female / male voice, and auto-closes after 6 s — longer texts get more time (base + 0.1 s per character, capped at 30 s). A sentence translation stays on screen while you read: hovering other words won't replace it and moving the mouse away won't close it; click elsewhere to dismiss and hover lookup resumes. |
| **Read-aloud (offline)** | The speaker button on the popup reads the word or translation aloud with the bundled Kokoro multi-language model (female or male voice; switch voice right on the popup). |
| **Voice input (offline or cloud)** | Click the **mic** icon in the title bar or press `F10` to start recording — a red countdown badge beside the mic shows the time left — then click it again or press `F10` to stop and recognize. The recognized text is filled into the input box (appended to anything already typed) and translated; with auto-send on, the translation is pasted and Enter is pressed. **Local & offline**: bundles the sherpa-onnx runtime + **Whisper small** multilingual quantized model + **Kokoro** read-aloud model (ready out of the box in the offline package; the lightweight package offers a one-click download, about 720 MB, resumable with SHA256 checks) — free, no API key, audio never leaves your PC. **Cloud / self-hosted**: any OpenAI-compatible `/audio/transcriptions` endpoint (OpenAI, Groq, SiliconFlow, a local whisper server, …) and custom speech engines, with automatic fallback. The maximum recording length is decided by the speech engine's `max_seconds` (auto-stops when reached). |
| **Clear & Restore** | The **clear** icon empties the input in one click and saves the text first; the **restore** icon brings back the last 10 inputs in input order — click repeatedly to step further back. A draft you are typing is preserved before switching; anything older than 10 lives on in History. The status bar confirms every action. |
| **18 languages, any direction** | Menus list languages alphabetically (A–Z by English name): العربية (Arabic), বাংলা (Bengali), 简体中文 (Chinese Simplified), 繁體中文 (Chinese Traditional), English, Filipino, Français (French), Deutsch (German), हिन्दी (Hindi), Bahasa Indonesia (Indonesian), 日本語 (Japanese), 한국어 (Korean), Bahasa Melayu (Malay), Português (Portuguese), Español (Spanish), ไทย (Thai), Türkçe (Turkish), Tiếng Việt (Vietnamese) — pick any source and target (306 directions). RTL languages such as Arabic are right-aligned automatically. |
| **Translation history** | Every successful translation is saved to `history.json` (up to 100 entries). Open it from the menu (**History…**) or the clock icon in the title bar: search, **single-click any entry to load it straight back into the input window and re-translate** (the dialog stays open), double-click or **Use Original** to load and close, copy the translation, delete entries or clear all. |
| **Emoji panel** | The smiley icon in the title bar opens 4 categories (Smileys / Gestures / Hearts & celebration / Symbols & everyday) × 24 full-color emoji; click one to insert it at the cursor and translate (translation engines keep emoji intact). |
| **Multi-engine fallback** | Tencent Hunyuan → Caiyun → Mozhi (Yandex) → MyMemory → Google automatically; optional OpenAI-compatible engine. |
| **Custom engines in the UI** | The bottom of the engine drop-down (and the tray menu under **Translation Engine**) has **＋ Custom translation engine…**. Pick one of 11 templates (DeepL Free, LibreTranslate, Ollama, OpenAI, Gemini, Groq, Mistral, OpenRouter, DeepSeek, Azure Translator, Google Cloud Translation) or fill in a generic HTTP API, **Test connection** with one click, save — the new engine is selectable immediately, no JSON editing and no restart. |
| **Seven interface styles** | **Apple Style** by default (light-gray professional panel, white fields, system-blue accent), plus Follow System (light/dark), Macaron, Morandi, Cyberpunk, GTA6 sunset and Pixel — switch live from the tray menu. |
| **Frosted-glass menus** | The main menu and every submenu (engine, languages, interface language, interface style, …) use Windows acrylic blur with a translucent rounded panel and crisp, readable text. |
| **Bilingual UI** | 简体中文 / English, follows the system language, switchable live from the tray menu. |
| **System-aware default direction** | First launch picks the translation direction from your Windows language: Chinese → 简体中文 → English; Français → French → English; English → English → 简体中文. Pick a direction yourself once and it is remembered. |
| **Unobtrusive window** | Auto height on **both** sides: the window grows with your input *and* with the translated preview, always keeping **one spare line** below the text (2–8 lines), and shrinks back when either side is cleared. Collapse to title bar, **pin** on top with its position and size locked (so it is not dragged by accident), drag borders/corners to resize when unpinned. Toolbar buttons — pin, collapse, clear, restore, history, … — never touch the text you have typed. |
| **Icon-only title bar** | Globe (languages), smiley (emoji), microphone (voice input; shows a red countdown while recording), clear, restore, engine drop-down, clock (history), pin, collapse/expand, ☰ menu, close — concise hover tooltips on each. The ☰ button opens the same menu as the tray icon. |
| **Editable hotkeys** | Menu → **Hotkey Settings…**: three rows for the floating window / instant translation toggle / voice input; click a key box and press the new combination to record it, with validation, one-click reset and instant apply; rolls back with a message if the key is taken or duplicated. (An older `select_hotkey` in `config.json` is migrated to `instant_hotkey` automatically.) |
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
<p align="center">
  <img src="docs/images/instant-word.png" alt="Instant translation: hover a word for a dictionary card with phonetics and read-aloud" width="30%" />
  <img src="docs/images/instant-sentence.png" alt="Instant translation: select a sentence for a full-sentence translation" width="38%" />
  <img src="docs/images/instant-pinned.png" alt="Pinned instant translation popup" width="30%" />
</p>

## Platform support

| Platform | Status | Notes |
| --- | --- | --- |
| Windows 10 / 11 (x64) | Supported | Prebuilt portable zip and installer on the [Releases](https://github.com/leopeng79/DeltosInput/releases) page; run from source with Python 3.13+. |
| macOS | Not supported yet | No macOS build. The input layer (`win_input.py`, `hotkey.py`, `autostart.py`, `shortcut.py`, `installer.py`) is Windows-specific — Win32 clipboard, `SendInput`, `RegisterHotKey`, `.lnk` shortcuts, `.bat` uninstaller — so a macOS port needs a new backend (NSPasteboard / CGEventTap with Accessibility permission, LaunchAgents, a signed and notarized `.app`). On the roadmap. |
| Linux | Not supported | Depends on the same Windows-specific input layer; no plan yet. |

## Quick start

### Option A — Download a build

Grab the latest release from the [Releases](https://github.com/leopeng79/DeltosInput/releases) page and pick the package that suits you:

| Package | Size (approx.) | Voice input & read-aloud out of the box? | Needs internet? | Best for |
| --- | --- | --- | --- | --- |
| `DeltosInput-v0.7.0-win64-portable.zip`<br>Lightweight portable | 57 MB | No — the first click on the mic offers a one-click download of the local speech runtime + Whisper small + Kokoro read-aloud models (about 720 MB; offline afterwards). Cloud / self-hosted engines also work | Translation: yes; first local model download: yes | Most users: fast start, small download, translation-first |
| `DeltosInput-Setup-v0.7.0.exe`<br>Lightweight installer | 89 MB | Same as above | Same as above | Users who prefer an installer wizard with Start-menu / desktop shortcuts |
| `DeltosInput-v0.7.0-win64-portable-offline.zip`<br>Offline portable | 642 MB | **Yes** — ships the sherpa-onnx runtime + Whisper small multilingual quantized model + Kokoro read-aloud model; unzip and go | Translation: yes; speech recognition & read-aloud: fully offline | Users who want offline voice input and read-aloud out of the box, or work on a restricted / slow network |
| `DeltosInput-Setup-v0.7.0-offline.exe`<br>Offline installer | 690 MB | **Yes** (same as above) | Same as above | Offline voice + read-aloud + installer wizard |

> Sizes are approximate zip sizes — see `SHA256SUMS.txt` on the Release page for exact sizes and checksums. Windows 10 / 11 (64-bit).
> `DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip` (about 11 MB) in the Release is the runtime component the lightweight package downloads on first use — it is fetched automatically, **no manual install needed**.

**Which package should I choose?**

- **Lightweight (recommended)** — small download, fast start; translation works online; the first time you use voice input the app offers a one-click download of the local speech runtime and models (progress bar, resume, SHA256 verification). Once installed, the experience is identical to the offline package.
- **Offline** — runtime, recognition model and read-aloud model are packed right into the zip / installer, so **voice input and read-aloud work offline with zero setup**. It costs about 585 MB more, and upgrades mean replacing the whole package.

**Notes**

- The speech models are third-party open-source weights: the `sherpa-onnx` runtime (Apache-2.0), the **Whisper small** multilingual int8 quantized model (MIT, from `csukuangfj/sherpa-onnx-whisper-small`) and the **Kokoro v1.0** multi-language read-aloud model (from `k2-fsa/sherpa-onnx`). Models live in the `models/` folder next to the exe (change it with `speech.local.models_dir` or the `DELTOS_MODELS_DIR` environment variable); delete `models/` to remove the local models.
- The lightweight package needs internet for the first model download: models come from `hf-mirror.com` (falling back to `huggingface.co`), the read-aloud model from GitHub (`k2-fsa/sherpa-onnx` releases) and the runtime from GitHub Releases. On restricted networks set a mirror prefix in `config.json → speech.local.mirror` (e.g. `https://ghproxy.net/`); partial `.part` files resume automatically.
- For the offline package, **replace the whole folder when upgrading** (keep your `config.json`). Cloud / self-hosted speech engines still need your own API key and an internet connection.

### Option B — Run from source

```bash
git clone https://github.com/leopeng79/DeltosInput.git
cd DeltosInput/src
pip install -r requirements.txt
python main.py
```

Requires Python 3.13+ with PySide6 (Qt 6), `requests`, `pywin32` and `pylnk3` (see `src/requirements.txt`).

## Usage

| Hotkey | Action |
| --- | --- |
| `F9` | Show / hide the floating window |
| `F8` | Turn **instant translation** on / off (hover a word for its dictionary card, or drag-select text for a full translation) |
| `F10` | Voice input: press once to record, press again to stop and recognize (text is filled in and translated; with auto-send on it is pasted with Enter) |
| `Enter` | Paste the translation and send |
| `Ctrl+Enter` | Paste the translation only |
| `Shift+Enter` | New line in the input box |
| `Esc` | Cancel and hide (also cancels recording / recognition) |

**Floating window tips**

- Click the language badge (e.g. **`Chinese (Simplified) ⇄ English`**) to swap the translation direction.
- Click the **globe** icon in the title bar to pick the **source** and **target** language from 18 languages (any-to-any, 306 directions; listed alphabetically). RTL languages such as Arabic are right-aligned automatically.
- Click the **smiley** icon to open the emoji panel and insert an emoji at the cursor; click the **clock** icon to open translation history.
- Click the **mic** icon (or press **`F10`**) to start voice input: the mic highlights, a red countdown beside it shows the time left (`0:17`), and the status bar reads `● Listening · 0:17 left (max 0:20) — press F10 or click the mic to stop`. Click the mic again or press `F10` to stop and recognize; the longest recording is set by the speech engine's `max_seconds` and auto-stops at the limit. If you already typed something, the recognized text is appended after it.
- Use **clear** (backspace-with-X icon) to empty a long draft in one click and **restore** (curved-arrow icon) to bring back the last 10 inputs in order — click repeatedly to step further back; older texts are in History.
- In History, **single-click any entry** to load it straight back into the input window and re-translate (the dialog stays open); double-click or **Use Original** loads it and closes the dialog.
- Click the **☰ menu** icon in the title bar (between the clock icon and ✕) to open the full
  menu right from the window — no need to reach for the tray icon. It stays available when the
  window is collapsed.
- **Pin** keeps the window always on top **and locks its position and size** — click again to unpin and drag it freely. **Collapse** shrinks it to the title bar. Drag any border or corner to resize when unpinned.
- Toolbar buttons (pin, collapse/expand, clear, restore, history, emoji, language, engine) never clear or reset the text you have typed.
- The window grows as you type more lines **and** as the translation gets longer, always keeping one spare blank line below the text (2–8 lines), and shrinks back when either side is cleared.
- Open the **engine drop-down** in the title bar to switch engines; the last item, **＋ Custom translation engine…**, opens the Engine Manager dialog (same as the tray menu's **Translation Engine ▸ Custom translation engine…**).

**Tray menu** (right-click the tray icon, or click the ☰ button in the floating window; grouped by
function): open window, **instant translation (F8)** (checkable), **voice input (F10)**, **history…**, swap languages ｜
translation engine, translation language (source / target, plus **Auto direction (follow system)**),
**interface language**, **interface style** ｜ **Hotkey Settings…** ｜ auto-send, launch at startup,
create desktop shortcut ｜ help, open `config.json`, about ｜ quit.

**Hotkey Settings**: choose **Hotkey Settings…** from the menu; the dialog has three rows — floating
window, **instant translation toggle** and voice input. Click a key box and press the new combination
(single keys are limited to `F1`–`F24`; letters, digits, Space, etc. need `Ctrl` / `Alt` / `Shift` /
`Win`; press `Esc` to cancel recording). The three hotkeys must be different. **Save** re-registers
the global hotkeys immediately; if a key is already used by another program, the previous hotkeys
are restored and a message explains why. The dialog is styled with the active interface theme.

<p align="center">
  <img src="docs/images/hotkeys.png" alt="Hotkey Settings dialog" width="460" />
</p>

## Instant translation (default hotkey `F8`)

Press `F8` (or tick **Instant translation** in the tray / ☰ menu) to turn instant translation on or
off — a toast at the centre of the screen confirms `Instant translation is on` / `off` for about a
second. The state is saved in `config.json → instant_enabled` (default `false`).

- **Hover a word** — rest the mouse on an English word or Chinese term for about `instant_hover_ms`
  (default 450 ms) in any app: a white card appears beside the cursor with the word, phonetics
  (US / UK) and definitions, a **speaker** button (read aloud) and a **Female / Male** voice toggle.
  Works in browsers, mail, PDFs, chat apps, editors — via Windows UI Automation text patterns with a
  Win32 `Edit` fallback; a position check against the text's bounding rectangles rejects "nearest
  word" false hits on blank areas, and the card closes when you click elsewhere or move the mouse away.
- **Select a sentence** — drag-select text and release the mouse button: a white card with the full
  translation appears (also written to History). It never steals focus; text is selectable and
  copyable.
- **Reading time** — a word card closes after `popup_timeout_ms` (default 6 s). A sentence card scales
  with its length: `base + 0.1 s per character`, capped at 30 s (e.g. 30 chars → 9 s, 100 chars → 16 s),
  and the footer shows the remaining time.
- **It stays while you read** — while a sentence translation is in progress or displayed (unpinned),
  hover lookup is paused: brushing the mouse over another word will not replace the sentence
  translation, and moving the mouse away will not close it. Click elsewhere to dismiss the sentence
  card and hover lookup resumes. In-flight results that arrive after you clicked away or triggered
  something new are discarded.
- **Pin, drag, close** — the **pin** button keeps the card open (no auto-close; the footer reads
  `Pinned · drag anywhere`) and lets you drag it anywhere on screen; **×** closes it. A pinned
  sentence card no longer blocks hover lookup — new results open in a separate card.
- **Read aloud** — the speaker button reads the word or translation with the local Kokoro model
  (female / male voice, switchable right on the card and saved to `speech.tts.voice`). Without the
  read-aloud model installed a toast explains why.
- **Engines** — word lookup uses Youdao Dictionary (free, no key); sentence translation uses the
  active translation engine and fallback chain.

<p align="center">
  <img src="docs/images/instant-word.png" alt="Instant translation word card with phonetics and read-aloud" width="300" />
  <img src="docs/images/instant-sentence.png" alt="Instant translation sentence card" width="380" />
  <img src="docs/images/instant-toast.png" alt="Instant translation toast" width="200" />
</p>

> Turning instant translation off with `F8` hides every card. The mouse watcher polls in the
> background (40 ms while on, 150 ms while off) — no low-level mouse hook, no input lag.

## Voice input · Clear & Restore · History · Emoji

### Voice input (default hotkey `F10`)

1. **First use (lightweight package)**: press `F10` or click the **mic** icon in the title bar and an "Enable Voice Input" guide appears — it checks your microphone, and "Download & Enable (about 720 MB)" fetches the local speech runtime, the **Whisper small** multilingual quantized model and the **Kokoro** read-aloud model (progress bar, resume, SHA256 verification, cancellable); recording starts automatically once it is ready. The offline package already includes the models. You can also switch to a cloud / self-hosted speech engine in the guide or in **Speech Input Settings…** from the menu (see **Speech recognition engines** below).
2. Press `F10` or click the **mic** icon in the title bar: the floating window appears and starts recording; the mic highlights, a red countdown badge beside it shows the remaining time (`0:17`), the status bar reads `● Listening · 0:17 left (max 0:20) — press F10 or click the mic to stop` and the hint reads `Press F10 or click the mic to stop & recognize · Esc cancels`.
3. Press `F10` again, click the mic, or let it reach the speech engine's `max_seconds` limit: the status bar shows `Recognizing speech…`, then the recognized text is filled into the input box (appended after anything you already typed) and translated immediately.
4. With `auto_send = true` (default) the translation is pasted into the window you were typing in and Enter is sent; with `auto_send = false` the recognized text and translation stay in the floating window for you to review and press Enter.

<p align="center">
  <img src="docs/images/voice-recording.png" alt="Voice recording in progress with countdown badge" width="640" />
</p>

- While recording, Enter does not submit and Esc cancels and discards the recording; pressing `F10` while recognizing is ignored; Esc while recognizing discards the result (nothing is filled in or pasted).
- Audio is recorded as 16 kHz / 16-bit / mono WAV through the built-in Windows `winmm` (`waveIn`) API — no extra dependencies.
- **The longest recording is decided by the speech engine**: each engine has `max_seconds` (5–300 s, default 60); recording stops and recognition starts automatically at the limit.
- The recognition language hint is derived from the current source language (`zh-CN` / `zh-TW` → `zh`, `fil` → `tl`, otherwise the same code such as `ar` / `hi` / `tr` / `bn`); an engine's `language` field overrides it; empty means auto-detect.
- Multiple speech engines are supported with automatic fallback: `speech.local` (offline Whisper — free, no key), `speech.openai` (any OpenAI-compatible endpoint such as OpenAI, Groq, SiliconFlow or a local whisper server) and `speech.custom_engines` (`type = openai` or `generic` HTTP). With `speech.engine = auto`, a ready local model is preferred, then configured cloud engines; failures fall back to the next available engine.
- **Microphone check & guidance**: the "Enable Voice Input" guide and **Speech Input Settings…** list your recording devices. If the microphone cannot be opened when recording, a checklist pops up (is it plugged in and recognized, does Windows privacy allow desktop apps to use the microphone, is another app holding it exclusively) with a shortcut to Speech Settings.
- **Speech Input Settings** (menu → **Speech Input Settings…**): microphone check, local model status / download / remove / open folder, read-aloud on/off and voice (female / male), preferred speech engine, and the OpenAI-compatible cloud engine (`base_url`, `api_key`, `model`, `language`, `max_seconds`, `timeout`) — applied as soon as you save.

### Clear & Restore

- **Clear** (backspace-with-X icon in the title bar): empties the input box and preview in one click; the text is saved to the restore stack first and the status bar shows `Cleared · click Restore to get it back`.
- **Restore** (curved-arrow icon): brings back the previous text in input order — click again to step further back. It remembers the **last 10** inputs (identical texts are not repeated); a draft you are typing is preserved before switching, so you can click back and forth without losing anything. The status bar shows `Restored previous text`.
- When the stack is empty, the status bar shows `Nothing to restore (see History for older texts)` — older texts live on in **History**.
- The restore button's hover tooltip shows how many texts are available (e.g. `Restore previous text (2 available, up to 10)`).
- No toolbar button (pin, collapse/expand, clear, restore, history, emoji, language, engine) clears the text you have typed; only **Clear** and **Esc** / closing the window clear the input (and the text is still remembered for **Restore**).

### History

- Every successful translation (floating window and instant translation sentence cards) saves source text, translation, language pair, engine and time to `history.json` next to `config.json` (UTF-8, atomic writes).
- Up to 100 entries; the same source text + same direction keeps only the latest entry on top; empty source or translation is not recorded.
- Open it from **History…** in the menu or the clock icon in the title bar: search source or translation; **single-click an entry** to load it straight back into the floating window (switching back to its language pair) and translate immediately — the dialog stays open so you can compare entries; double-click an entry or click **Use Original** to load it and close the dialog; **Copy Translation** copies the translation; **Delete** removes the selected entry; **Clear All** empties the history.
- A corrupt history file is treated as empty and never breaks translation; delete `history.json` to reset.

### Emoji

- Click the smiley icon in the title bar to open the emoji panel: Smileys / Gestures / Hearts & celebration / Symbols & everyday, 24 emoji each (8 columns × 3 rows). Clicking an emoji inserts it at the cursor and triggers translation.
- Translation engines (Tencent Hunyuan / Caiyun / Mozhi / MyMemory / Google, tested) keep emoji intact; if a custom engine drops them, that is the engine's own behavior.
- The panel uses the `Segoe UI Emoji` font that ships with Windows; on systems without it emoji may render monochrome or as boxes.

## Translation engines

| Key | Engine | Notes |
| --- | --- | --- |
| `hunyuan` | Tencent Hunyuan (腾讯混元) | Default first choice in `auto`. Free anonymous web endpoint (`translate.hunyuan.tencent.com`: anonymous login → streaming SSE translate), no key or sign-up; `zh-CN` / `zh-TW` → `zh` / `zh-TW`, Bengali (`bn`) is skipped by capability routing. A third-party anonymous endpoint — if it changes, `auto` falls back to the next engine. |
| `caiyun` | Caiyun (彩云小译) | Free, fast, no sign-up. Chinese / English / Japanese / Korean only. Short rate-limit windows fall back automatically. |
| `mymemory` | MyMemory | Free, no sign-up. Supports all 18 languages. |
| `google` | Google (free gtx endpoint) | Free, no sign-up, but may be slow or unreachable depending on your network. |
| `mozhi` | Mozhi (Yandex) | Free, no sign-up, community-run proxy of public engines (currently Yandex). Supports all 18 languages in any direction; `zh-CN` / `zh-TW` map to `zh`, `fil` → `tl`. Best-effort, no SLA — `auto` falls back if the instance is down. |
| `openai` | OpenAI-compatible | Bring your own endpoint: fill `openai.base_url`, `api_key`, `model` in `config.json`. |
| *custom* | Your own engines | Added from the **Engine Manager** dialog (engine drop-down → **＋ Custom translation engine…**) or in `config.json` → `custom_engines` (see below). |

`engine: "auto"` tries the engines in the order **Tencent Hunyuan → Caiyun → Mozhi (Yandex) → MyMemory → Google**
(and then any custom engines) and silently moves to the next one when an engine fails or does not
support the chosen language pair (for example Caiyun only handles Chinese / English / Japanese /
Korean, so Thai or French goes straight to Mozhi; Hunyuan skips Bengali).

Why these engines? They are the ones that still answered reliably without an API key in our
December 2026 checks: Lingva and public LibreTranslate instances were down or forbidden, the Google
gtx endpoint timed out on some networks, Caiyun rate-limits short bursts, while MyMemory and
Mozhi (Yandex) responded in about 0.5–1.5 s across all 18 languages. For guaranteed quality or
volume, add a keyed engine from the templates (DeepL Free, Azure Translator F0, Google Cloud
Translation, Gemini, Groq, Mistral, OpenRouter, DeepSeek, …) — see [Custom engines](#custom-engines).

Speed details: a failed engine is **cooled down for 60 seconds** and moved behind healthy engines,
so `auto` mode does not wait for the same timeout on every keystroke; long texts are split into
chunks and translated **in parallel** (up to 3 at a time, order preserved; Caiyun stays sequential
to respect its free-token rate limit); repeated phrases are served from an in-memory LRU cache
(200 entries) without touching the network.

## Custom engines

You do not need to edit JSON. Open the **Engine Manager** from either place:

- the **engine drop-down** in the title bar → the last item **＋ Custom translation engine…**;
- the tray menu (or ☰ menu) → **Translation Engine** → the last item **Custom translation engine…**.

<p align="center">
  <img src="docs/images/engine-dialog.png" alt="Engine Manager dialog with DeepL Free template" width="720" />
</p>

In the dialog:

1. **Add from a template** — pick one of the templates in the top bar and click **Add from template**.
   The form is pre-filled with the right endpoint, request shape and language mapping; you only
   fill in what is yours (API key, model, local URL):
   | Template | Type | Free tier (as of Dec 2026, check the provider) |
   | --- | --- | --- |
   | DeepL Free | `deepl` | 500,000 characters / month, card required, key ends with `:fx` |
   | LibreTranslate | `libretranslate` | Open source; self-host locally or point to your own instance |
   | Ollama | `openai` | Fully local, free — e.g. `qwen2.5:7b` at `http://127.0.0.1:11434/v1` |
   | OpenAI | `openai` | Pay-as-you-go (or any compatible gateway) |
   | Gemini | `openai` | Free tier with rate limits (Google AI Studio key) |
   | Groq | `openai` | Free tier with rate limits |
   | Mistral | `openai` | Free “experiment” tier with rate limits |
   | OpenRouter | `openai` | Models tagged `:free` (e.g. `openai/gpt-4o-mini` or a `:free` model) |
   | DeepSeek | `openai` | Low-cost pay-as-you-go |
   | Azure Translator | `generic` | F0 tier: 2,000,000 characters / month |
   | Google Cloud Translation | `generic` | 500,000 characters / month credit |
2. Or click **＋** for a blank entry and choose a type: `libretranslate`, `deepl`, `openai`
   (any OpenAI-compatible `/chat/completions` endpoint) or `generic` (any HTTP JSON API).
3. Fill in the form — fields shown depend on the type: `key` (unique, lowercase letters / digits /
   underscores, not a built-in key), display `name`, `url`, `api_key`, `model`, `timeout`, and for
   `generic` the `method`, `headers`, `body`, `response_path` and `lang_map`.
4. Click **Test connection** — DeltosInput translates a real sample sentence (`Hello, how are you
   today?`, en → zh-CN) with the values currently in the form and shows the result or the exact
   error before you save.
5. Click **Save**. The engine is written to `config.json` → `custom_engines`, appears at once in the
   drop-down and the tray menu, and is used immediately if it is the selected engine.

**Manual JSON** still works exactly as before — entries in `custom_engines` are loaded at start-up.
Each entry has a unique `key`, a display `name`, a `type`, and type-specific fields. Invalid or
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

Voice input (`F10`) is configured in the `speech` section of `config.json`: a **local offline engine** (`local`), a built-in OpenAI-compatible engine (`openai`) and any number of custom speech engines. For everyday use, the menu **Speech Input Settings…** edits all of this for you and applies it on save.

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
        "name": "Local FunASR",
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

| Key | Description |
| --- | --- |
| `speech.engine` | Preferred speech engine: `auto` (default: a ready `local` model first, then configured cloud engines) / `local` / `openai` / a custom engine `key`. |
| `speech.local.enabled` | Enable the local offline speech engine (default `true`; available once the model is present). |
| `speech.local.models_dir` | Models root; empty = `models/` next to the exe (runtime in `models/runtime/`, recognition model in `models/whisper-small/`, read-aloud model in `models/kokoro-multi-lang-v1_0/`). The `DELTOS_MODELS_DIR` environment variable overrides it. |
| `speech.local.language` / `max_seconds` / `threads` | Recognition language hint (empty = follow the source language / auto-detect) / longest recording in seconds (5–300, default 60) / recognition threads (`0` = `min(4, CPU cores)`, 1–16). |
| `speech.local.mirror` | Optional download mirror prefix (e.g. `https://ghproxy.net/`) tried before the default sources; also honoured via the `DELTOS_SPEECH_MIRROR` environment variable. |
| `speech.tts.enabled` | Enable read-aloud on instant translation cards (default `true`). |
| `speech.tts.voice` | Default read-aloud voice: `female` (default) or `male`; the Female / Male button on a card switches it live and saves it here. |
| `speech.openai.base_url` | OpenAI-compatible base URL; `/audio/transcriptions` is appended automatically. `api_key` may be omitted when the URL points to localhost (`127.0.0.1` / `localhost`). |
| `speech.openai.api_key` / `model` | API key (`Authorization: Bearer`) and model name (default `whisper-1`). |
| `speech.openai.language` | Recognition language hint (ISO 639-1 such as `zh` / `en`); empty = auto-detect. At runtime the source-language mapping takes precedence. |
| `speech.openai.max_seconds` / `timeout` | Longest recording in seconds (5–300, default 60; auto-stops and recognizes at the limit) and recognition request timeout (5–600 s, default 60). |
| `custom_engines[].key` / `name` / `type` | Unique key (lowercase start, `a-z0-9_`, 2–32 chars, not a built-in engine `local` / `openai`) / display name / `openai` or `generic`. |
| `custom_engines[].url` / `api_key` / `model` | Endpoint URL (`http://` or `https://`); `openai` type needs `url` + `model` + `api_key` or a localhost URL. |
| `custom_engines[].headers` / `fields` / `file_field` / `response_path` | `generic` only: custom request headers, extra multipart form fields (`{language}` is replaced by the language code), file field name (default `file`), dot path to the text in the JSON response (default `text`; non-JSON responses are treated as plain text). |
| `custom_engines[].max_seconds` / `timeout` / `language` | Same as the built-in engine. |

- Recognition uploads `speech.wav` (`audio/wav`) as `multipart/form-data`; failures fall back to the next available speech engine.
- **Local offline engine** (`local`): runs the **Whisper small** multilingual int8 quantized model on sherpa-onnx (encoder 107.2 MB + decoder 250.1 MB + tokens 0.8 MB ≈ 358 MB; runtime ≈ 12 MB). 16 kHz mono PCM goes straight into the recognizer on the CPU; fully offline, no API key, audio never leaves the machine. Model files are pinned by SHA256; runtime and models both live under `models/`.
- **Read-aloud** (`speech.tts`): uses the **Kokoro v1.0** multi-language model (`kokoro-multi-lang-v1_0`, archive ≈ 334 MB / extracted ≈ 470 MB; female / male voices for English and Chinese) in `models/kokoro-multi-lang-v1_0/`. The first model load takes about 5–6 s, then each sentence synthesizes in about 1–2 s; the card's speaker button plays the result asynchronously and a second click interrupts the previous utterance. The total first-time download (runtime + recognition + read-aloud) is about 720 MB.
- `api_key` is stored in plain text in `config.json` — keep it private. Cloud recognition may incur provider fees and sends your audio to the configured engine.

## Configuration

`config.json` lives next to the executable (or in `src/` when running from source) and is created
with defaults on first run:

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

| Key | Description |
| --- | --- |
| `float_hotkey` / `instant_hotkey` | Global hotkeys for the floating window / instant translation toggle. Default `F9` / `F8`; combos such as `Ctrl+Alt+F9` are supported. Editable from **Hotkey Settings…** in the menu. An older `select_hotkey` is migrated to `instant_hotkey` on first start. |
| `instant_enabled` | Whether instant translation is on (default `false`); toggled live with `F8` or the menu and saved. |
| `instant_hover_ms` | Hover delay before the word card appears, in milliseconds (default `450`). |
| `voice_hotkey` | Voice input hotkey, default `F10`; press once to record, press again to stop and recognize. Editable from **Hotkey Settings…** (the three hotkeys must differ). |
| `source_lang` / `target_lang` | Translation direction: `zh-CN`, `zh-TW`, `en`, `ja`, `ko`, `ms`, `fil`, `th`, `id`, `vi`, `fr`, `de`, `es`, `pt`, `ar`, `hi`, `tr`, `bn` (any two different languages). |
| `direction_auto` | `true` (default): first launch picks the direction from your Windows display language. Set to `false` automatically once you choose a direction yourself; re-enable from the menu under Translation Language → Auto direction. |
| `engine` | `auto` / `hunyuan` / `caiyun` / `mymemory` / `google` / `mozhi` / `openai` / any `custom_engines` key. |
| `auto_send` | Send Enter after pasting the translation; also controls whether voice input pastes and sends automatically once recognized and translated. |
| `debounce_ms` | Pause before translating while typing. |
| `popup_timeout_ms` | Base auto-close delay of instant translation cards, in milliseconds (default 6000). Word cards use it directly; sentence cards add 100 ms per character (of the longer of source / translation), capped at 30 s. |
| `openai.*` | OpenAI-compatible endpoint settings (all three required to enable). |
| `window.width` / `window.pinned` | Last window width and whether the window is pinned on top. |
| `shortcut.name` / `shortcut.icon` | Name (without `.lnk`) and icon file for the desktop shortcut created from the menu. |
| `ui.lang` | Interface language: `auto` (follow system) / `zh` / `en`. |
| `ui.theme` | Interface style: `apple` (default, Apple professional panel) / `system` (follow OS light/dark) / `macaron` / `morandi` / `cyberpunk` / `gta6` / `pixel`. |
| `custom_engines` | List of user-defined translation engines (see [Custom engines](#custom-engines)). |
| `speech.engine` | Preferred speech engine: `auto` (default, local first) / `local` / `openai` / a custom speech engine key. |
| `speech.local.*` | Local offline speech: `enabled`, `models_dir`, `language`, `max_seconds` (5–300, default 60), `threads`, `mirror` (see [Speech recognition engines](#speech-recognition-engines)). |
| `speech.openai.*` | OpenAI-compatible speech recognition settings: `base_url`, `api_key`, `model`, `language`, `max_seconds` (5–300, default 60), `timeout` (5–600 s, default 60). |
| `speech.custom_engines` | List of custom speech engines (`type = openai` or `generic`; see [Speech recognition engines](#speech-recognition-engines)). |
| `speech.tts.enabled` / `speech.tts.voice` | Read-aloud on instant translation cards (`true` / `false`, default `true`) and its default voice (`female` / `male`). |

## Interface styles

Pick a style from the tray menu (or the ☰ menu on the floating window) → **Interface Style**, or
set `ui.theme` in `config.json`. The choice applies instantly to the floating window and the
instant translation cards and is remembered. All menus and submenus use frosted glass and follow the selected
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

1. Download the newer portable zip or installer from [Releases](https://github.com/leopeng79/DeltosInput/releases).
2. Portable: unzip over the old folder (or into a new one) and **keep your `config.json`** — all
   settings, custom engines, themes and the downloaded `models/` local speech model live there.
   Installer: run it over the existing install; the existing `config.json` is preserved.
3. For the offline package, **replace the whole folder** when upgrading (keep `config.json`).
   Lightweight and offline packages can be mixed freely; an existing `models/` folder keeps working.
4. See [CHANGELOG.md](CHANGELOG.md) for what changed in each version.

## Roadmap

- macOS / Linux support (needs a new input backend; see [Platform support](#platform-support)).
- More local speech model choices and streaming recognition; more read-aloud voices and languages.
- More interface styles and community themes.

## Build from source

```bash
pip install -r src/requirements.txt pyinstaller
python src/build_green.py        # -> dist/DeltosInput/        portable folder (PyInstaller onedir)
python src/build_installer.py    # -> dist/DeltosInput-安装版.exe   single-file installer (Tkinter wizard)
```

- `build_green.py` writes the portable folder with `DeltosInput.exe`, `config.json`,
  `使用说明.txt` (Chinese) and `Usage_EN.txt` (English).
- `build_installer.py` embeds the portable folder into one installer executable. Silent mode:
  `DeltosInput-安装版.exe --silent --dir D:\DeltosInput [--shortcut-name NAME] [--no-shortcuts] [--no-launch]`,
  uninstall: `DeltosInput-安装版.exe --silent --uninstall [--dir D:\DeltosInput]`. `--lang zh|en` selects the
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
DeltosInput/
├─ src/                     application source (pure-Python core + PySide6 UI)
│  ├─ main.py               entry point: tray, menu, hotkeys, controller
│  ├─ ui_float.py           floating window (custom-painted icons, emoji panel, voice state machine)
│  ├─ ui_popup.py           instant translation card (word / sentence, pin, close, read-aloud, theme)
│  ├─ ui_toast.py           centre-screen toast (instant translation on / off, notices)
│  ├─ ui_history.py         translation history dialog (search / refill / copy / delete / clear)
│  ├─ ui_engines.py         Engine Manager dialog (custom engines, templates, connection test)
│  ├─ ui_speech.py          first-use voice guide (one-click model download) and speech settings dialog
│  ├─ ui_emoji.py           emoji picker panel (4 categories × 24, 8-column grid)
│  ├─ ui_hotkeys.py         hotkey settings dialog (window / instant translation / voice)
│  ├─ themes.py             seven interface styles, Apple light/dark palettes, QSS templates
│  ├─ menu_glass.py         frosted-glass menu hook (translucent QSS + Windows acrylic blur)
│  ├─ win_blur.py           Win32 acrylic blur / rounded corners via ctypes (Qt-free)
│  ├─ win_uia.py            UI Automation text/word lookup under the cursor + Win32 Edit fallback
│  ├─ win_mouse.py          background mouse watcher (hover / drag-select / click / leave events)
│  ├─ dictionary.py         free Youdao dictionary lookup for hovered words (phonetics + definitions)
│  ├─ engines.py            translation engines, language registry (18 languages), fallback & cache
│  ├─ speech.py             voice input: winmm recording + mic detection + local / OpenAI-compatible / custom engines + read-aloud
│  ├─ local_speech.py       offline speech: sherpa-onnx runtime, Whisper small recognition, Kokoro TTS, model downloader (resume / verify / mirror)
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
│  └─ tests/                pytest suite (core, engines, offscreen GUI, i18n, speech, history, instant translation, hunyuan, tts, live)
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
  Windows UIPI; run DeltosInput at the same privilege level if you need this.
- **Shortcut name** — the default shortcut (`DeltosInput.lnk`) and executable (`DeltosInput.exe`) use the product name; both are customizable (`shortcut.name`, `--shortcut-name`).
- **Voice input & read-aloud** — the lightweight package does not bundle the speech models; the first click on the mic offers a one-click download (about 720 MB: runtime + Whisper small + Kokoro read-aloud, needs internet). The offline package ships them. Local recognition is fully offline, free and needs no API key, but accuracy depends on the Whisper small quantized model (best in quiet rooms with clear speech; use a cloud engine for heavy noise or strong accents). Read-aloud needs the Kokoro model in `models/kokoro-multi-lang-v1_0/`; without it the speaker button shows a notice. No API key is bundled; cloud recognition may incur provider fees and uploads your recording to the configured engine.
- **Instant translation** — hover lookup relies on Windows UI Automation / Win32 `Edit` text, so it works in browsers, Electron apps, Office, PDF readers and standard edit controls, but not inside games or custom-drawn canvases without accessible text. The dictionary card uses Youdao Dictionary's free endpoint; sentence cards use the active translation engine. The Tencent Hunyuan engine uses an anonymous web endpoint and may change upstream — `auto` falls back automatically.
- **History file** — `history.json` next to `config.json` stores your translated texts (up to 100 entries); keep the folder private. Delete the file to reset.
- **Emoji rendering** — the panel uses Windows' `Segoe UI Emoji`; systems without it may show monochrome glyphs or boxes.

## Changelog & versioning

Releases follow [Semantic Versioning](https://semver.org/) and every version is documented in
[CHANGELOG.md](CHANGELOG.md) (Keep a Changelog format). GitHub [Releases](https://github.com/leopeng79/DeltosInput/releases) carry the
matching release notes and downloadable builds.

## Contributing

Issues and pull requests are welcome. For code changes, please run `python -m pyflakes *.py tests/*.py`
and `python -m pytest tests -q` in `src/` before opening a PR, and keep new user-facing text in both
Chinese and English (`src/i18n.py`).

## License

[MIT](LICENSE) © 2026 leopeng79
