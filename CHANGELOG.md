# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Documentation

- Added a **Platform support** section to `README.md` and `README.zh-CN.md`: only Windows 10/11
  (x64) is supported today; macOS and Linux are not supported yet (macOS port is on the roadmap).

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

[0.2.0]: https://github.com/leopeng79/cc-input/releases/tag/v0.2.0
[0.1.0]: https://github.com/leopeng79/cc-input/releases/tag/v0.1.0
