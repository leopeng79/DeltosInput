# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Documentation

- Added a **Platform support** section to `README.md` and `README.zh-CN.md`: only Windows 10/11
  (x64) is supported today; macOS and Linux are not supported yet (macOS port is on the roadmap).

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

[0.1.0]: https://github.com/leopeng79/cc-input/releases/tag/v0.1.0
