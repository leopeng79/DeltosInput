# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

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

[0.3.0]: https://github.com/leopeng79/cc-input/releases/tag/v0.3.0
[0.2.0]: https://github.com/leopeng79/cc-input/releases/tag/v0.2.0
[0.1.0]: https://github.com/leopeng79/cc-input/releases/tag/v0.1.0
