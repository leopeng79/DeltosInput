# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.7.0] - 2026-12-31

**Instant translation** arrives: press `F8` to turn it on, hover any word for a dictionary card with
phonetics and read-aloud, or drag-select a sentence for a full translation that stays on screen while
you read. Speech recognition moves up to **Whisper small** and gains offline **Kokoro read-aloud**
with female / male voices; a free **Tencent Hunyuan** engine joins the front of the automatic
fallback chain; and the popup is rebuilt as a white card with pin, close and dynamic sizing.

### Added

- **Instant translation (`F8` toggle)** — replaces the old "select text then press F8" flow:
  - `F8` (or the tray / ☰ menu entry **Instant translation**) turns instant translation on or off;
    a centre-screen toast (`ui_toast.ToastWindow`, white card + soft shadow, fade-in-up / fade-out-down,
    about 1 s) confirms `Instant translation is on` / `off`. State is saved to
    `config.json → instant_enabled` (default `false`); `instant_hotkey` defaults to `F8` and an older
    `select_hotkey` is migrated automatically on first start.
  - **Hover word lookup** — resting the mouse on an English word or Chinese term for
    `instant_hover_ms` (default 450 ms) opens a card beside the cursor with the word, US / UK phonetics
    and definitions from Youdao Dictionary (`dictionary.py`, free, no key). Text is read with Windows
    UI Automation (`win_uia.word_at_point`), with a Win32 `Edit` fallback (`EM_CHARFROMPOS` +
    `EM_POSFROMCHAR` character-cell check); UIA results are validated against the text's bounding
    rectangles so blank areas no longer return the "nearest" word.
  - **Drag-select sentence translation** — releasing the mouse after a drag (> 6 px) translates the
    selected text with the active engine and fallback chain, shows the translation in a card and
    records it in History. A click without dragging dismisses unpinned cards.
  - **Mouse watcher** (`win_mouse.MouseWatcher`) — background polling (40 ms while instant
    translation is on, 150 ms while off), hover / drag-select / click / leave events, no low-level
    mouse hook. Moving the mouse > 80 px away from the trigger point raises a leave event.
- **Popup redesign (`ui_popup.PopupWindow`)** — white floating card with 16 px radius and a soft
  drop shadow (18 px transparent margin so the shadow is never clipped), dynamic width (220–420 px
  by content) and body height (up to 240 px, then a thin scrollbar). Title row gains **pin** (stays
  open, footer `Pinned · drag anywhere`, drag the card anywhere on screen) and **×** close buttons;
  pinned cards are not overwritten by new results (new results open in an extra card) and are reset
  when instant translation is hidden.
- **Read-aloud (offline TTS)** — a speaker button on every card reads the word or translation aloud
  with **Kokoro v1.0** (`kokoro-multi-lang-v1_0`, multi-language female / male voices, `speech.tts.voice`
  = `female` / `male`, switchable right on the card); `speech.tts.enabled` turns it off. Synthesis runs
  asynchronously and a second click interrupts the previous utterance; without the model a toast
  explains why.
- **Tencent Hunyuan engine (`hunyuan`)** — free anonymous endpoint (`translate.hunyuan.tencent.com`:
  anonymous login → SSE streaming translate, parsed in pure Python, no key); maps `zh-CN` / `zh-TW`
  and skips Bengali; becomes the first engine of `auto`:
  **Tencent Hunyuan → Caiyun → Mozhi (Yandex) → MyMemory → Google** (then OpenAI-compatible and
  custom engines).
- **Whisper small + Kokoro model downloader** — the local engine now runs **Whisper small** int8
  (encoder 107.2 MB + decoder 250.1 MB + tokens 0.8 MB ≈ 358 MB, `csukuangfj/sherpa-onnx-whisper-small`,
  SHA256 pinned); the one-click first-use download fetches runtime + recognition model + the Kokoro
  read-aloud archive (≈ 720 MB total, resumable, SHA256 verified, safe tar.bz2 extraction with path
  traversal and symlink checks). The offline packages bundle all three under `models/runtime/`,
  `models/whisper-small/` and `models/kokoro-multi-lang-v1_0/`.
- **Speech Input Settings** gains read-aloud on/off and voice selection; the first-use guide shows
  the new download size.
- **Tests** — new `tests/test_instant.py` (88 cases: popup kind lifecycle, dynamic sizing, pin /
  unpin timers, dragging, extra popups, theme / language / voice sync, UIA bounding-box checks, Edit
  character-cell checks, click / leave events, controller flows with the real thread pool),
  `tests/test_hunyuan.py` (20 cases) and `tests/test_tts.py` (28 cases).

### Changed

- **Sentence translations stay while you read** — a sentence card is protected: while a sentence
  translation is in flight or an unpinned sentence card is visible, hover lookup is ignored, moving
  the mouse away keeps the card, and clicking elsewhere dismisses it and restores hover lookup.
  Stale in-flight results (after a click or a new trigger) are dropped via a trigger sequence number.
  A pinned sentence card no longer blocks hover lookup.
- **Reading time scales with text length** — word cards use `popup_timeout_ms` (default 6 s);
  sentence cards use `base + 0.1 s per character` (longer of source / translation), capped at 30 s,
  and the footer shows the remaining seconds.
- **Hotkey Settings** third row renamed from "selection translation" to "instant translation toggle";
  tray / ☰ menu entry is now a checkable **Instant translation (F8)**.
- **Speech engines** — `speech.local.models_dir` layout now expects `whisper-small/` and
  `kokoro-multi-lang-v1_0/`; `models/whisper-base/` is no longer used.
- **Build scripts** — `build_green.py`, `build_installer.py`, `build_release.py` and the demo GIF
  script now move stale build output to `_build_stale/` instead of deleting it in bulk (same-drive
  rename, instant and reversible).
- **Demo GIF** regenerated (960×600, 379 frames, 30.3 s) with two new scenes: F8 → toast → hover a
  word → dictionary card, and drag-select a sentence → card stays while hovering other words → pin
  and drag. Captions, engine menu (Tencent Hunyuan) and brand chips updated.
- **README (EN / zh-CN)** rewritten for v0.7.0: instant translation section, download sizes
  (57 / 89 / 642 / 690 MB), Whisper small + Kokoro, Tencent Hunyuan, new configuration keys and
  screenshots (`docs/images/instant-*.png`).

### Fixed

- Hover lookup no longer pops up "nearest word" garbage on blank areas (UIA bounding rectangles and
  Edit character-cell validation).
- Cards no longer stay on screen after clicking the desktop or moving the mouse away (click / leave
  events → `dismiss_popups`), while pinned cards are kept.
- Hovering another word no longer replaces a sentence translation that is being read, and moving the
  mouse no longer closes it.
- Long sentence translations no longer auto-close after a flat 6 seconds.
- Hunyuan SSE responses with non-UTF-8 charset no longer garble Chinese text.
- Read-aloud text no longer swallows line breaks (kept as paragraph boundaries), and the downloaded
  read-aloud archive / `.tmp` folder is cleaned up after extraction.

### Docs

- `README.md`, `README.zh-CN.md`, `docs/DEVELOPMENT.zh-CN.md`, the in-app `使用说明.txt` /
  `Usage_EN.txt` and the demo GIF updated for v0.7.0.
- Test suite: **511 passed** (unit + offscreen GUI), `pyflakes` clean, `main.py --check` OK; both
  release packages extracted and verified with `DeltosInput.exe --check` (offline: Whisper small +
  Kokoro loaded; lightweight: models missing as expected).

## [0.6.0] - 2026-12-18

The window now grows on **both** sides (input *and* translated preview), translation engines can be
added from the UI without editing JSON, a new key-free engine (Mozhi / Yandex) joins the automatic
fallback chain, voice input gains a **free offline engine** (sherpa-onnx + Whisper base) with a
one-click in-app model download and an optional offline package, and the project is renamed to
**DeltosInput** with a new logo.

### Added

- **Custom translation engines in the UI** — a `＋ Custom translation engine…` entry at the bottom
  of the engine drop-down in the title bar *and* `Translation Engine ▸ Custom translation engine…` at
  the bottom of the tray menu both open the new **Engine Manager** dialog:
  - add from **11 ready-made templates** (DeepL Free, LibreTranslate, Ollama, OpenAI, Gemini, Groq,
    Mistral, OpenRouter, DeepSeek, Azure Translator, Google Cloud Translation) or start from a blank
    entry; duplicate / remove entries;
  - edit `key`, display name, type (`libretranslate` / `deepl` / `openai` / `generic`), URL, API key,
    model, timeout, method, headers, body template, `response_path` and `lang_map`, with inline
    validation (key format, reserved built-in keys, duplicates, URL scheme, timeout range, JSON);
  - **Test connection** translates a real sample sentence (`Hello, how are you today?`, en → zh-CN)
    with the values currently in the form before you save;
  - saved to `config.json` → `custom_engines`; new engines appear immediately in the drop-down and
    the tray menu, and can be selected as the active engine or used by `auto` fallback. Manual JSON
    configuration keeps working.
- **Mozhi (Yandex) built-in engine** (`mozhi`, label `Mozhi (Yandex)`) — key-free, no quota
  sign-up; joins the automatic chain as `Caiyun → Mozhi (Yandex) → MyMemory → Google`. Maps
  `zh-CN` / `zh-TW` → `zh` and `fil` → `tl` as required by the Mozhi API; the endpoint can be
  overridden with the `CC_MOZHI_URL` environment variable.
- **Translated preview grows too** — the floating window's height now follows the taller of the
  input and the translated preview, always keeping **one spare blank line** at the bottom (2–8
  lines), and shrinks back when either side is cleared. Applies to streaming results, final
  results and failures alike.
- **DeltosInput rename & identity** — project, repository, app name, executable
  (`DeltosInput.exe`), installer (`DeltosInput-Setup-v0.6.0.exe`), shortcut (`DeltosInput.lnk`),
  single-instance mutex and all docs renamed from "CC Input" to **DeltosInput**. New logo and app
  icon (folded wax tablet with two columns, a glowing stylus, Δ on the left and λ on the right) in
  every size (`deltos_256.png` … `deltos.ico`), and the demo GIF, screenshots and README were
  regenerated with the new name and logo.
- **README: why "DeltosInput"?** — a short note on the etymology: *deltos* (Greek δέλτος), the
  hinged wax tablet of the ancient Mediterranean, carries three metaphors that fit the app: instant
  scratchpad (write, erase, rewrite), two facing panels (source / translation), and a tool-first
  gesture (stylus + tablet = type + convert).
- **Offline speech input + one-click model download** — voice input no longer requires a cloud API
  key:
  - new built-in **local engine** (`speech.local`, label `Local Speech (offline Whisper)`) that runs
    the multilingual **Whisper base int8** quantized model on the **sherpa-onnx 2.0.4** runtime on the
    CPU — no network, no API key, audio never leaves the PC (a 6.6 s clip takes about 0.6 s);
    `speech.engine = auto` prefers a ready local model and then configured cloud engines;
    `speech.local` configures `enabled`, `models_dir`, `language`, `max_seconds`, `threads`,
    `mirror`; `local` is reserved and cannot be used as a custom engine key;
  - **"Enable Voice Input" first-use guide** — clicking the mic (or pressing `F10`) when no speech
    engine is available no longer just shows an error: a guide checks the microphone and offers a
    **one-click download** of the runtime (`DeltosInput-speech-runtime-sherpa-onnx-2.0.4-win64.zip`,
    about 12 MB) and the Whisper base model (3 files, about 160 MB) into `models/`, with progress bar
    and speed, resume (HTTP Range + `.part`), per-file SHA256 verification, mirror fallback
    (`hf-mirror.com` → `huggingface.co`, optional mirror prefix), cancel, and open-folder / manual
    placement. Recording starts automatically once the model is installed;
  - **Speech Input Settings** (menu → `Speech Input Settings…`) — microphone list and check, local
    model status / download / reinstall / remove / open folder, preferred speech engine, and the
    OpenAI-compatible cloud engine (`base_url`, `api_key`, `model`, `language`, `max_seconds`,
    `timeout`); applied immediately on save;
  - **Microphone detection and guidance** — recording devices are listed via winmm
    `waveInGetDevCapsW`; if the microphone cannot be opened while recording, a checklist dialog
    explains what to check (plugged in, Windows privacy permission, exclusive use) and links to
    Speech Settings;
  - **Lightweight and offline packages** — the portable zip / installer stay lightweight (voice
    downloads the model on first use); new **offline** packages
    `DeltosInput-v0.6.0-win64-portable-offline.zip` and `DeltosInput-Setup-v0.6.0-offline.exe` bundle
    `models/` (runtime + Whisper base) so voice works out of the box without internet; every release
    asset is listed in `SHA256SUMS.txt`; the READMEs compare the packages (size, offline voice,
    network needs, who it is for) and document the caveats.
- **Tests & self-check** — new `tests/test_ui_engines.py` (18 cases) covering presets, validation,
  the Engine Manager dialog, the drop-down entry, controller save/refresh, two-sided auto-height and
  Mozhi; new `tests/test_local_speech.py` (25 cases: model status, WAV decoding/resampling, local
  engine delegation and auto-fallback order, downloader resume / mirror fallback / checksum / cancel
  / bad-zip handling against a local HTTP server) and `tests/test_ui_speech.py` (15 cases: first-use
  guide, speech settings, controller integration); `--check` now also verifies the custom-engine
  dialog, menu/drop-down entries, Mozhi registration, preview-side growth, the speech guide /
  settings dialogs, the menu entry, microphone detection and — when a local model is present — a
  real local transcription.

### Changed

- Engine drop-down and tray submenu order: `Auto`, `Caiyun`, `MyMemory`, `Google`, `Mozhi (Yandex)`,
  `OpenAI`, custom engines, then the custom-engine entry.
- `AUTO_ORDER` is now `["caiyun", "mozhi", "mymemory", "google"]`.
- `使用说明.txt` / `Usage_EN.txt` in the portable package describe the two-sided auto-height, the
  custom-engine entry and Mozhi.

### Fixed

- The translated preview no longer clips long translations while the window stays at input height;
  short inputs with long translations now expand the window (and the spare line is always kept).
- Long custom-engine labels no longer stretch the title-bar drop-down or clip the engine badge.

### Notes

- Mozhi is a free community-run proxy of public translation engines (currently Yandex); it is
  best-effort with no SLA. If an instance is down or rate-limited, `auto` falls back to MyMemory
  and Google, or configure DeepL / Azure / Google Cloud / an LLM engine under Custom engines.
- The source-language list and `zh-TW` output through Mozhi map to `zh` (Simplified) because the
  upstream Yandex endpoint does not accept `zh-CN` / `zh-TW`; use DeepL, Google Cloud or an LLM
  engine when you need Traditional Chinese output.
- The local speech model is third-party open-source weights: sherpa-onnx runtime (Apache-2.0) and
  the Whisper base multilingual int8 model from `csukuangfj/sherpa-onnx-whisper-base` (MIT). The
  lightweight package downloads about 165 MB on first use (internet required once); the offline
  package bundles it and should be replaced as a whole when upgrading. Cloud speech engines still
  need your own API key and an internet connection.

## [0.5.0] - 2026-12-17

Focused on keeping your text safe and making the new tools reachable from the title bar: a
countdown voice button, one-click clear and restore, single-click history refill, and a pin
that really locks the window.

### Added

- **Mic button with countdown** — a small microphone icon in the title bar (tooltip `Voice input
  (F10)`; while recording `Stop & recognize (F10)`) starts / stops voice input like `F10`. While
  recording, a red countdown badge beside the mic shows the remaining seconds (`0:17`), the status
  bar reads `● Listening · 0:17 left (max 0:20) — press F10 or click the mic to stop` and the
  hint reads `Press F10 or click the mic to stop & recognize · Esc cancels`. Recognized text is
  **appended** after anything already typed instead of replacing it.
- **Clear button** — backspace-with-X icon in the title bar empties the input box and preview in
  one click; the text is saved to the restore stack first and the status bar shows `Cleared ·
  click Restore to get it back`.
- **Restore button** — curved-arrow icon brings back the last **10** inputs in input order; click
  repeatedly to step further back. A draft you are typing is preserved before switching, identical
  texts are not repeated, and the hover tooltip shows how many texts are available. When the stack
  is empty the status bar points to History for older texts.
- **Single-click history refill** — clicking any entry in the History dialog loads it straight back
  into the floating window (switching back to its language pair) and re-translates immediately;
  the dialog stays open so you can compare entries. Double-click or **Use Original** still loads
  and closes.
- **Docs & demo** — a 25-second animated demo (`docs/images/deltosinput-demo.gif`) at the top of both
  READMEs, placed before the new **Why DeltosInput** section, plus a rewritten feature list covering
  voice countdown, clear & restore, and history refill.

### Changed

- **Pin now locks the window** — pinning keeps the window always on top *and* locks its position
  and size (dragging and border/corner resizing are disabled while pinned); unpin to move or resize
  freely again. Tooltip: `Pin (always on top, lock position)` / `Unpin (pinned on top, position
  locked)`.
- **Title bar reorganized** — globe, smiley, mic (voice), clear, restore, engine drop-down, clock
  (history), pin, collapse/expand, ☰ menu, close; new vector icons for mic / clear / restore follow
  every interface theme.
- **Voice status texts** — the recording status now shows the remaining time (`0:17 left (max
  0:20)`) instead of elapsed / total, and the hint mentions clicking the mic.
- README (English and Chinese), the portable edition's `使用说明.txt` / `Usage_EN.txt`, in-app help
  and developer notes updated for the new buttons, restore stack and pin behaviour.

### Fixed

- **Pinning no longer clears typed text** — toggling the pin switches window flags, which made Qt
  hide and re-show the window and triggered the hide-time cleanup. The hide handler now skips the
  reset while the window is only being re-flagged (`_suppress_hide_reset`), and toolbar buttons
  (pin, collapse/expand, clear, restore, history, emoji, language, engine) never reset the text you
  have typed.
- Restoring or refilling a history entry moves the cursor to the end so you can keep typing.

## [0.4.0] - 2026-12-17

Voice input, four new languages with RTL support, translation history, an emoji panel, and
alphabetically sorted language menus.

### Added

- **Voice input (`F10`)** — press `F10` to start recording (the status bar shows a live timer,
  `● Listening m:ss / m:ss — press F10 to stop`), press again to stop and recognize; the
  recognized text is filled into the input box and translated immediately. With `auto_send` on
  (default) the translation is pasted into the target window and Enter is sent. Enter is ignored
  while recording, Esc cancels recording / recognition and discards the result. Audio is captured
  as 16 kHz / 16-bit / mono WAV through the built-in Windows `winmm` (`waveIn`, ctypes) — no
  extra dependencies. The longest recording is determined by the speech engine's `max_seconds`
  (5–300 s, default 60) and stops automatically at the limit.
- **Speech recognition engines** — new `speech` section in `config.json`: a built-in
  OpenAI-compatible `/audio/transcriptions` engine (`speech.openai`: OpenAI, Groq, SiliconFlow,
  local whisper servers — localhost needs no API key) plus any number of `speech.custom_engines`
  (`type = openai` or `generic` multipart HTTP with custom headers, form fields, file field and
  response path). Preferred engine selection, automatic fallback, recognition language hint
  mapped from the source language, and dedicated error messages.
- **Four new languages: Arabic (`ar`), Hindi (`hi`), Turkish (`tr`), Bengali (`bn`)** — 18
  languages and 306 translation directions in total; system default-direction detection (Windows
  LANGID and locale) covers them too. **Right-to-left support**: with Arabic as source or target
  the input box / preview pane is right-aligned automatically (`engines.RTL_LANGUAGES` /
  `is_rtl()`).
- **Language menus sorted alphabetically** — the source / target language menus (floating window
  and tray menu) list languages A–Z by English name, identically in both interface languages
  (`engines.LANGUAGE_MENU_ORDER`).
- **Translation history** — every successful translation (floating window and selection
  translation) is saved to `history.json` next to `config.json` (UTF-8, atomic writes, deduped by
  text + direction, capped at 100 entries, corrupt files tolerated). Open it from the menu
  (**History…**) or the new clock icon in the title bar: search source / translation,
  double-click or **Use Original** to refill and retranslate, **Copy Translation**, **Delete**,
  **Clear All**.
- **Emoji panel** — a new smiley button in the title bar opens a popup with 4 categories
  (Smileys, Gestures, Hearts & celebration, Symbols & everyday) × 24 full-color emoji in an
  8-column grid; clicking inserts the emoji at the cursor and triggers translation. Emoji are
  preserved through translation (verified with Caiyun, MyMemory and Google).
- **Third configurable hotkey** — `voice_hotkey` (default `F10`, fallback chain
  `F5 → Ctrl+Alt+V`). The Hotkey Settings dialog now has three rows (window `F9`, selection `F8`,
  voice `F10`) with duplicate detection and reset; the tray tooltip, startup notification, help
  and about dialog show all three keys.

### Changed

- Tray menu: new **Voice Input (F10)** and **History…** entries.
- Floating window title bar: new emoji (smiley) and history (clock) icon buttons with tooltips;
  theme switching refreshes their icons and the emoji panel style; new `themes.emoji_qss()` and
  history dialog styles.
- `config.json`: new `voice_hotkey` and `speech` defaults (existing configs are completed
  automatically on load).
- Chinese / English UI strings, help text and documentation updated for voice input, history,
  emoji and the 18 languages; placeholder fitting now covers all 306 directions.

### Fixed

- Changing text alignment for RTL languages no longer emits `textChanged` and retriggers
  translation (signals are blocked while applying alignment).
- Voice input with identical source and target languages pastes the recognized text directly
  instead of leaving auto-send armed for a later translation.

## [0.3.1] - 2026-12-17

Default Apple-style interface with frosted-glass menus, system-aware default direction, an
in-window menu button, and a CI fix.

### Added

- **Apple Style is now the default interface** — the floating window, selection popup, settings
  dialog and buttons are restyled as an Apple-style professional panel: `#F5F5F7` light-gray card,
  white input fields with subtle `#D2D2D7` borders, system-blue `#0071E3` accent and solid primary
  buttons, 12 px radius, Segoe UI typography, pill language badge and thin overlay scrollbars.
  **Follow System** stays in the Interface Style menu and now genuinely follows Windows: Apple
  light in light mode, Apple dark (`#1C1C1E` + `#0A84FF`) in dark mode, switching live when Windows
  changes theme. Existing users keep their saved `ui.theme`; unknown values fall back to Apple.
- **Frosted-glass menus** — the shared menu (tray, ☰ button, right-click) and every submenu
  (Engine, Language → Source / Target, Interface Language, Interface Style, plus the globe
  language menu and text-field context menus) now use Windows acrylic background blur with a
  translucent rounded panel, 1 px hairline border and crisp selected/checked/separator styling.
  Menu palettes follow the active style (light and dark acrylic variants); on systems without
  acrylic support the translucent rounded styling still applies.
- **Menu button on the floating window** — a `☰` icon in the title bar (tooltip "Menu") opens
  the same menu as the tray icon and the right-click menu, right-aligned below the button; it
  stays available when the window is collapsed to its title bar. No more hunting for the tray
  icon.
- **First-run translation direction follows the system language** — on first launch the default
  direction is picked from the Windows display language: Chinese → Simplified Chinese → English;
  other supported languages → that language → English (e.g. French → English, Japanese → English);
  English or unsupported languages → English → Simplified Chinese. Once you pick a direction
  yourself (badge, globe menu, tray menu or Swap), your choice is remembered and no longer
  overridden. Menu → Translation Language → **Auto direction (follow system)** turns it back on.
  Older configs are migrated automatically: a non-default direction counts as manual, otherwise
  as auto (`direction_auto` in `config.json`).

### Changed

- **New brand icon** — the app icon, tray icon, installer icon, desktop shortcut icon and
  README logo now use the new glowing purple-to-cyan infinity-loop "CC" mark on a rounded dark
  tile (`assets/logo_source.png` → `GitHub发布/make_logo.py` generates `deltos_logo.png`, `cc_256/64/32.png`,
  multi-size `deltos.ico` and the embedded-PNG `logo.svg` / `logo-dark.svg` / `icon.svg`).

### Fixed

- **Placeholder and status text no longer cut off mid-sentence** — the input placeholder is now
  concise in both languages (`Type Chinese → English on the right` / `输入中文，右侧显示英文…`, etc.)
  and fits at both the default and the minimum window width for all 182 language directions; if the
  window is dragged even narrower, `_fit_placeholder_text()` elides with a trailing `…` instead of
  hard-clipping, the preview placeholder follows the same rule, and long footer status messages are
  elided with the full text in the hover tooltip (the hint bar still hides first when space is
  tight). The theme-switch toast is now localized for English too.
- **GitHub Actions CI** — the lint step failed on every push because the Windows runner's default
  shell (PowerShell) does not expand `*.py` wildcards for native commands, so pyflakes received
  the literal pattern and exited with "Invalid argument". The workflow now runs
  `python -m pyflakes .` (directory recursion, shell-independent).
- **CLI scripts crashed on non-UTF-8 consoles** — on Windows runners / English-locale systems
  (cp1252 console or pipe), `create_shortcut.py`, `installer.py --silent` and `main.py --check`
  raised `UnicodeEncodeError: 'charmap' codec can't encode characters` when printing Chinese
  messages. New `i18n.ensure_utf8_streams()` reconfigures `stdout` / `stderr` to UTF-8 (with
  `errors="replace"`) at every command-line entry point (`create_shortcut.py`, `installer.py`,
  `main.py`, `build_green.py`, `build_installer.py`, and the `engines.py` / `autostart.py` self-test
  blocks) and replaces missing streams with the null device in windowed mode, so output is
  identical on any code page.
- **Stale desktop shortcut icon after a logo upgrade** — the portable build's desktop shortcut
  and the installer's Desktop / Start Menu shortcuts no longer pin `IconLocation` to
  `_internal/assets/deltos.ico`; they leave it empty so Windows takes the icon embedded in
  `DeltosInput.exe` (the in-app "Create Desktop Shortcut" action, `create_shortcut.py` and the
  installer all behave the same). Upgrading the exe with a new logo now updates the shortcut
  icon automatically instead of hitting a stale icon-cache entry for the standalone .ico path.

### Performance

- **Faster auto fallback** — an engine that fails is cooled down for 60 seconds and moved behind
  healthy engines, so `auto` mode stops paying the same timeout / rate-limit retry on every
  keystroke (e.g. Google's 3.5 s connect timeout when it is unreachable, or Caiyun's 0.6 s retry).
  A success clears the cooldown; an explicitly selected engine is still tried first.
- **Long text translated in parallel chunks** — multi-chunk input is translated concurrently
  (up to 3 chunks at a time, results reassembled in order; Caiyun stays sequential to respect its
  free-token rate limit). Measured on a 1,665-character English→Chinese paragraph (5 MyMemory
  chunks): 5.6 s → 2.8 s.
- **Responsive typing** — the shared worker pool now allows 2 concurrent requests so a slow stale
  request no longer blocks the translation of newly typed text; stale results are still discarded
  by generation.
- **Dead code removed** — unused helpers/constants (`i18n.get_language`, `autostart.SHORTCUT_DESC`,
  `shortcut.DEFAULT_DESC`, `installer.INSTALLER_TITLE`, `installer.UNINSTALL_BAT`) deleted.

### Tests

- 254 automated tests (up from 229), adding `tests/test_direction_auto.py` for Windows LANGID /
  locale mapping, system-based default direction, config migration, manual-choice persistence,
  the menu auto-direction toggle and the title-bar menu button, plus `tests/test_win_blur.py` for
  the acrylic helper, glass colour parsing, menu/submenu hooking and dark/light Follow System
  resolution; `tests/test_themes.py` now covers the Apple palette, Follow System dark mode and
  live theme switching of the glass menus; `test_create_shortcut_script_prints_utf8_on_non_utf8_console`
  and `test_ensure_utf8_streams_reconfigures_and_replaces_missing` lock in the UTF-8 console fix.

## [0.3.0] - 2026-12-17

Professional interface polish and editable hotkeys.

### Added

- **Hotkey Settings dialog** — tray / context menu → **Hotkey Settings…** lets you record new
  global hotkeys for the floating window and for selection translation: click a key box and press
  the new combination (`F1`–`F24` as single keys, or any key with `Ctrl` / `Alt` / `Shift` / `Win`),
  press `Esc` to cancel recording, and use **Reset to Defaults** to restore `F9` / `F8`. Invalid
  input (bare letters/digits, duplicate hotkeys) is explained inline; saving re-registers the
  hotkeys immediately and **rolls back** with a clear message if a key is already taken by
  another program.
- **Settings dialog follows the active theme** — the dialog is styled from the same palette as the
  floating window and popup (light, dark and gradient styles all supported).
- **Grouped tray / context menu** — common actions first, then translation & appearance
  sub-menus (Engine, Language → Source / Target, Interface Language, Interface Style), then
  Hotkey Settings, general switches (auto-send, launch at startup, desktop shortcut), Help, Quit.

### Changed

- **Concise hover tooltips** — title-bar icons now show short descriptions
  (Swap source / target language · Choose languages · Always on top · Collapse to title bar ·
  Close), and the engine drop-down has its own tooltip (Translation engine).
- **Footer hint auto-hides** — when the window is too narrow (or the status message is long),
  the shortcut hint line hides so the status text is always shown in full.
- **Selection popup footer wraps** instead of clipping with long engine names.
- Help text updated for the new tooltips, the `Chinese (Simplified) ⇄ English` badge and the
  Hotkey Settings entry.

### Tests

- 229 automated tests (up from 219), adding `tests/test_hotkeys_ui.py` for key capture, dialog
  validation, hotkey apply / rollback, menu structure and footer hint visibility.

## [0.2.0] - 2026-12-17

Language expansion, six interface styles, pluggable engines and a new professional logo.

### Added

- **14 languages, any-to-any translation (182 directions)** — added Traditional Chinese (`zh-TW`),
  Thai (`th`), Indonesian (`id`), Vietnamese (`vi`), French (`fr`), German (`de`), Spanish (`es`)
  and Portuguese (`pt`) alongside Simplified Chinese, English, Japanese, Korean, Malay and
  Filipino. Pick source and target independently from the globe menu (two sub-menus, one per
  side); choosing the same language on both sides swaps them automatically.
- **Six interface styles** — `system` (default, follows light/dark), `macaron`, `morandi`,
  `cyberpunk`, `gta6` and `pixel`. Switch live from the tray menu (**Interface style**) or
  `config.json` → `ui.theme`; the floating window, the selection popup and the toolbar icons
  (normal / hover / checked states) all follow the theme.
- **Pluggable engines (`custom_engines`)** — add your own engines in `config.json` without
  touching code: `libretranslate`, `deepl`, `openai` (OpenAI-compatible endpoints such as Ollama
  or vLLM) and `generic` (template-based HTTP GET/POST with `response_path`, `body`, `lang_map`,
  `timeout`). Custom engines appear in the engine drop-down and tray menu, and join the
  automatic fallback chain after the built-in engines.
- **New professional logo** — rounded blue-gradient app icon with two interlocking "C" rings and
  an amber bidirectional arrow; ships as PNG/ICO for the app and as SVG (`docs/images/logo.svg`,
  `logo-dark.svg`, `icon.svg`). The README switches between light and dark variants via
  `<picture>`.
- **README / docs for the GitHub audience** — engine and custom-engine tables with JSON
  examples, configuration reference, interface-style table, updating guide, roadmap and
  changelog/versioning notes in both `README.md` and `README.zh-CN.md`.

### Changed

- **Language menus split** — the old flat "10 directions" menu is replaced by **Source language**
  and **Target language** sub-menus listing all 14 languages; the language badge now reads
  `简体中文 ⇄ English` / `Chinese (Simplified) ⇄ English`.
- **Caiyun capability routing** — Caiyun only serves `zh-CN`, `en`, `ja` and `ko`; other pairs
  (including `zh-TW`) skip it silently in `auto` mode and, when chosen explicitly, return a
  localized "unsupported direction" error instead of a raw API error code.
- **MyMemory** now passes all application language codes through directly (`zh-CN|th`,
  `pt|zh-TW`, …) and was verified in both directions for every newly added language.
- **English placeholder text** for the English → Chinese direction is now fully localized.
- **Version single source** — `APP_VERSION` lives in `engines.py` and feeds the User-Agent,
  About dialog and application version.

### Fixed

- **Language badge no longer clipped in English UI** — the title bar (badge, engine drop-down)
  now drives a dynamic minimum window width: the window widens automatically for longer labels
  such as `Chinese (Simplified) ⇄ English` (640 → ~695 px) and returns to the configured width
  when a shorter label is shown.
- Selecting the same language for source and target no longer leaves an invalid pair (it swaps
  to the previous other-side language).
- OpenAI prompts use English language names for all 14 languages.

### Performance

- Toolbar vector icons (`_icon_for`) and theme stylesheets (`themes.float_qss` /
  `themes.popup_qss`) are cached with `lru_cache`; switching themes swaps the stylesheet and four
  icons only instead of rebuilding the window.
- Status bar text and preview text are only repainted when they actually change.

### Tests

- 219 automated tests (up from 200), adding `tests/test_themes.py` and
  `tests/test_custom_engines.py` and expanding language/engine coverage to all 14 languages.

## [0.1.0] - 2026-12-17

First public release.

### Added

- **Floating translation window** — live side-by-side preview while you type; `Enter` pastes
  the translation into the previous window and optionally sends Enter; `Ctrl+Enter` pastes only.
- **Selection translation popup** — select text anywhere and press `F8`; the popup appears near
  the cursor and closes automatically.
- **Six languages, ten directions** — Chinese ⇄ English, Japanese, Korean, Malay, Filipino.
- **Multi-engine translation with automatic fallback** — Caiyun → MyMemory → Google, plus an
  optional OpenAI-compatible engine.
- **Bilingual interface (简体中文 / English)** — follows the system language by default; switch
  live from the tray menu (`Interface Language`) or via `config.json` → `ui.lang`.
- **Compact, unobtrusive window** — starts at a two-line height, grows/shrinks automatically
  with your input (2–8 lines), collapses to the title bar, can be pinned on top, and can be
  resized by dragging any border or corner.
- **Icon-only title bar** with tooltips — language menu (globe), pin, collapse/expand, close.
- **Customizable desktop shortcut** — in-app menu, `config.json` → `shortcut.name` / `shortcut.icon`,
  or the `src/create_shortcut.py` command-line tool.
- **Portable by design** — no registry writes; settings live in `config.json` next to the exe;
  launch-at-startup uses a Startup-folder shortcut.
- **Two distribution forms** — portable folder (PyInstaller onedir) and a single-file installer
  wizard with silent mode (`--silent`, `--dir`, `--shortcut-name`, `--uninstall`).
- **English and Chinese docs** — `README.md`, `README.zh-CN.md`, and `docs/DEVELOPMENT.zh-CN.md`
  (detailed developer notes).

[0.6.0]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.6.0
[0.5.0]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.5.0
[0.4.0]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.4.0
[0.3.1]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.3.1
[0.3.0]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.3.0
[0.2.0]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.2.0
[0.1.0]: https://github.com/leopeng79/DeltosInput/releases/tag/v0.1.0
