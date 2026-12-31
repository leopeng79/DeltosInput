"""核心纯 Python 模块测试：hotkey / config / win_input / autostart / main 常量。

覆盖：热键解析、配置缺字段补默认与读写往返、剪贴板往返与剪贴板恢复逻辑、
开机自启动启动文件夹快捷方式读写（指向临时目录，绝不碰真实启动文件夹），
以及「纯 Python 模块不得 import PySide6」的约束。
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time

import pytest

import autostart
import config
import engines
import hotkey
import win_input

CODE_DIR = pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# hotkey.parse_hotkey
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "spec, expected",
    [
        ("F3", (0, 0x72)),
        ("F1", (0, 0x70)),
        ("F12", (0, 0x7B)),
        ("F24", (0, 0x87)),
        ("Ctrl+Alt+T", (hotkey.MOD_CONTROL | hotkey.MOD_ALT, ord("T"))),
        ("Ctrl+Shift+F9", (hotkey.MOD_CONTROL | hotkey.MOD_SHIFT, 0x78)),
        ("Win+Shift+S", (hotkey.MOD_WIN | hotkey.MOD_SHIFT, ord("S"))),
        ("Ctrl+Space", (hotkey.MOD_CONTROL, 0x20)),
        ("Ctrl+Alt+F3", (hotkey.MOD_CONTROL | hotkey.MOD_ALT, 0x72)),
        ("Alt+1", (hotkey.MOD_ALT, ord("1"))),
    ],
)
def test_parse_hotkey_valid(spec, expected):
    assert hotkey.parse_hotkey(spec) == expected


@pytest.mark.parametrize(
    "spec",
    [
        "ctrl+alt+t",
        "CTRL+ALT+T",
        "Ctrl+Alt+t",
        "  Ctrl + Alt + T  ",
    ],
)
def test_parse_hotkey_is_case_and_space_insensitive(spec):
    modifiers, vk = hotkey.parse_hotkey(spec)
    assert modifiers == (hotkey.MOD_CONTROL | hotkey.MOD_ALT)
    assert vk == ord("T")


def test_parse_hotkey_single_function_key_is_case_insensitive():
    assert hotkey.parse_hotkey("f9") == hotkey.parse_hotkey("F9")


def test_parse_hotkey_modifier_order_does_not_matter():
    assert hotkey.parse_hotkey("Alt+Ctrl+T") == hotkey.parse_hotkey("Ctrl+Alt+T")


@pytest.mark.parametrize(
    "spec",
    ["", "   ", "Ctrl+", "+T", "Ctrl++T", "Foo+T", "Ctrl+Foo", "F25", "F0", "Ctrl+Alt+"],
)
def test_parse_hotkey_invalid_raises_value_error(spec):
    with pytest.raises(ValueError):
        hotkey.parse_hotkey(spec)


@pytest.mark.parametrize("spec", [None, 123, ["F3"], b"F3"])
def test_parse_hotkey_non_string_raises_value_error(spec):
    with pytest.raises(ValueError):
        hotkey.parse_hotkey(spec)


def test_hotkey_constants():
    assert hotkey.WM_HOTKEY == 0x0312
    assert hotkey.MOD_NOREPEAT == 0x4000


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------
def test_config_path_points_to_code_dir():
    assert pathlib.Path(config.CONFIG_PATH).parent == CODE_DIR
    assert pathlib.Path(config.CONFIG_PATH).name == "config.json"


def test_real_config_file_has_all_default_keys():
    """真实 config.json 必须能解析且字段齐全（只读检查，不改文件）。"""
    cfg = config.load_config()
    for key in config.DEFAULT_CONFIG:
        assert key in cfg
    assert cfg["engine"] in {"auto", "caiyun", "mymemory", "google", "openai"}


def test_load_config_fills_missing_fields(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"engine": "google"}, ensure_ascii=False), encoding="utf-8")

    cfg = config.load_config(str(path))

    assert cfg["engine"] == "google"
    for key, value in config.DEFAULT_CONFIG.items():
        if key == "engine":
            continue
        assert cfg[key] == value, "缺字段 %s 未补默认" % key


def test_default_hotkeys_are_parseable_and_have_combo_fallback():
    """默认热键必须可被 parse_hotkey 解析；回退链末端必须是组合键兜底。"""
    cfg = config.DEFAULT_CONFIG
    hotkey.parse_hotkey(cfg["float_hotkey"])
    hotkey.parse_hotkey(cfg["instant_hotkey"])

    import main as main_module  # 延迟导入：main 会 import PySide6

    for chain in (main_module.FLOAT_FALLBACK_HOTKEYS, main_module.INSTANT_FALLBACK_HOTKEYS):
        assert chain, "回退链不能为空"
        for spec in chain:
            hotkey.parse_hotkey(spec)
        modifiers, _vk = hotkey.parse_hotkey(chain[-1])
        assert modifiers == (hotkey.MOD_CONTROL | hotkey.MOD_ALT), (
            "回退链末端应为 Ctrl+Alt 组合键，实际为 %s" % chain[-1]
        )


def test_config_json_keys_match_defaults():
    """仓库自带的 config.json 字段集合应与 DEFAULT_CONFIG 一致。"""
    on_disk = json.loads(
        pathlib.Path(config.CONFIG_PATH).read_text(encoding="utf-8")
    )
    assert set(on_disk) == set(config.DEFAULT_CONFIG)


def test_load_config_missing_file_returns_defaults(tmp_path):
    cfg = config.load_config(str(tmp_path / "not-exists.json"))
    assert cfg == config.DEFAULT_CONFIG


def test_load_config_invalid_json_returns_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{ this is not json", encoding="utf-8")
    assert config.load_config(str(path)) == config.DEFAULT_CONFIG


def test_load_config_non_dict_json_returns_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("[1, 2, 3]", encoding="utf-8")
    assert config.load_config(str(path)) == config.DEFAULT_CONFIG


def test_load_config_ignores_unknown_keys(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps({"unknown_key": "x", "engine": "caiyun"}, ensure_ascii=False),
        encoding="utf-8",
    )
    cfg = config.load_config(str(path))
    assert "unknown_key" not in cfg
    assert cfg["engine"] == "caiyun"


def test_load_config_merges_nested_dict_partially(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {"openai": {"api_key": "sk-test"}, "window": {"width": 900}},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    cfg = config.load_config(str(path))
    assert cfg["openai"] == {"base_url": "", "api_key": "sk-test", "model": ""}
    # window 只有 width / pinned；高度不落盘（始终按输入行数自动决定）
    assert cfg["window"] == {"width": 900, "pinned": False}
    assert "height" not in config.DEFAULT_CONFIG["window"]


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    cfg = config.load_config(str(path))
    cfg["engine"] = "mymemory"
    cfg["auto_send"] = False
    cfg["openai"]["model"] = "gpt-4o-mini"

    assert config.save_config(cfg, str(path)) is True
    reloaded = config.load_config(str(path))

    assert reloaded == cfg


def test_save_config_writes_defaults_and_drops_unknown_keys(tmp_path):
    path = tmp_path / "config.json"
    assert config.save_config({"engine": "google", "bogus": 1}, str(path)) is True

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["engine"] == "google"
    assert raw["debounce_ms"] == 350
    assert "bogus" not in raw


def test_save_config_keeps_chinese_readable(tmp_path):
    path = tmp_path / "config.json"
    config.save_config({"float_hotkey": "F3"}, str(path))
    text = path.read_text(encoding="utf-8")
    assert "float_hotkey" in text
    assert "\\u" not in text


def test_save_config_returns_false_on_bad_path(tmp_path):
    bad_path = tmp_path / "no-such-dir" / "config.json"
    assert config.save_config({}, str(bad_path)) is False


def test_ensure_config_file_creates_when_missing(tmp_path):
    path = tmp_path / "sub" / "config.json"
    path.parent.mkdir()
    returned = config.ensure_config_file(str(path))
    assert returned == str(path)
    assert path.exists()
    assert config.load_config(str(path)) == config.DEFAULT_CONFIG


def test_ensure_config_file_keeps_existing_content(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"engine": "google"}), encoding="utf-8")
    config.ensure_config_file(str(path))
    assert config.load_config(str(path))["engine"] == "google"


def test_engine_combo_change_does_not_touch_real_config(tmp_path, monkeypatch):
    """save_config 走默认路径时也必须落在 monkeypatch 后的路径上。"""
    fake = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", str(fake))
    config.save_config({"engine": "caiyun"})
    assert fake.exists()


# ---------------------------------------------------------------------------
# win_input：剪贴板
# ---------------------------------------------------------------------------
@pytest.fixture
def clipboard_guard():
    """保存并在用例结束后恢复真实剪贴板内容。"""
    original = win_input.get_clipboard_text()
    yield original
    if original:
        win_input.set_clipboard_text(original)
    else:
        win_input.clear_clipboard()


def put_clipboard(text: str, attempts: int = 8) -> None:
    """写入剪贴板并校验；系统剪贴板被其他进程占用时重试，仍失败则跳过用例。

    剪贴板是进程间共享资源，`set_clipboard_text` 在剪贴板被锁时只返回 False，
    直接断言会偶发失败（与产品逻辑无关）。

    Args:
        text: 要写入的文本。
        attempts: 最多尝试次数。
    """
    for _ in range(max(1, attempts)):
        if win_input.set_clipboard_text(text) and win_input.get_clipboard_text() == text:
            return
        time.sleep(0.05)
    pytest.skip("系统剪贴板被其他进程占用，跳过该用例")


def test_clipboard_roundtrip(clipboard_guard):
    sample = "中文测试 ✅ 第二行\n换行内容"
    assert win_input.set_clipboard_text(sample) is True
    assert win_input.get_clipboard_text() == sample


def test_clipboard_clear(clipboard_guard):
    put_clipboard("待清空")
    assert win_input.clear_clipboard() is True
    assert win_input.get_clipboard_text() == ""


def test_clipboard_overwrite(clipboard_guard):
    put_clipboard("旧内容")
    put_clipboard("新内容")
    assert win_input.get_clipboard_text() == "新内容"


def test_clipboard_empty_string_set(clipboard_guard):
    put_clipboard("")
    assert win_input.get_clipboard_text() == ""


# ---------------------------------------------------------------------------
# win_input：光标 / 前台窗口
# ---------------------------------------------------------------------------
def test_get_cursor_pos_returns_ints():
    x, y = win_input.get_cursor_pos()
    assert isinstance(x, int) and isinstance(y, int)


def test_get_foreground_window_returns_int():
    hwnd = win_input.get_foreground_window()
    assert isinstance(hwnd, int)
    assert hwnd >= 0


# ---------------------------------------------------------------------------
# win_input：copy_selection_text（不注入真实按键，用替身驱动）
# ---------------------------------------------------------------------------
def test_copy_selection_text_captures_and_restores(clipboard_guard, monkeypatch):
    put_clipboard("原始剪贴板内容")

    def fake_send_ctrl_c():
        win_input.set_clipboard_text("被选中的文本")

    monkeypatch.setattr(win_input, "send_ctrl_c", fake_send_ctrl_c)

    captured = win_input.copy_selection_text(timeout_ms=300)

    assert captured == "被选中的文本"
    assert win_input.get_clipboard_text() == "原始剪贴板内容"


def test_copy_selection_text_restores_when_nothing_copied(clipboard_guard, monkeypatch):
    put_clipboard("原始剪贴板内容")
    monkeypatch.setattr(win_input, "send_ctrl_c", lambda: None)

    captured = win_input.copy_selection_text(timeout_ms=150)

    assert captured == ""
    assert win_input.get_clipboard_text() == "原始剪贴板内容"


def test_copy_selection_text_restores_when_original_empty(clipboard_guard, monkeypatch):
    put_clipboard("")

    def fake_send_ctrl_c():
        win_input.set_clipboard_text("选中")

    monkeypatch.setattr(win_input, "send_ctrl_c", fake_send_ctrl_c)

    assert win_input.copy_selection_text(timeout_ms=300) == "选中"
    assert win_input.get_clipboard_text() == ""


# ---------------------------------------------------------------------------
# win_input：paste_to_window（不注入真实按键）
# ---------------------------------------------------------------------------
def test_paste_to_window_rejects_empty_text(clipboard_guard):
    assert win_input.paste_to_window(0, "", True) is False
    assert win_input.paste_to_window(0, "", False) is False


def test_paste_to_window_order_and_clipboard_restore(clipboard_guard, monkeypatch):
    events = []
    put_clipboard("原始剪贴板")

    monkeypatch.setattr(
        win_input, "restore_foreground", lambda hwnd, wait_ms=120: events.append("focus") or True
    )
    monkeypatch.setattr(win_input, "send_ctrl_v", lambda: events.append("ctrl_v"))
    monkeypatch.setattr(win_input, "send_enter", lambda: events.append("enter"))

    assert win_input.paste_to_window(1234, "Hello world", auto_enter=True) is True

    assert events == ["focus", "ctrl_v", "enter"]
    assert win_input.get_clipboard_text() == "原始剪贴板"


def test_paste_to_window_without_auto_enter(clipboard_guard, monkeypatch):
    events = []
    monkeypatch.setattr(
        win_input, "restore_foreground", lambda hwnd, wait_ms=120: events.append("focus") or True
    )
    monkeypatch.setattr(win_input, "send_ctrl_v", lambda: events.append("ctrl_v"))
    monkeypatch.setattr(win_input, "send_enter", lambda: events.append("enter"))

    assert win_input.paste_to_window(0, "Hello", auto_enter=False) is True
    assert events == ["focus", "ctrl_v"]


# ---------------------------------------------------------------------------
# 模块纯净性：纯 Python 模块不得依赖 PySide6
# ---------------------------------------------------------------------------
def test_pure_modules_do_not_import_pyside6():
    code = (
        "import sys\n"
        "import config, hotkey, win_input, engines, autostart\n"
        "print('PYSIDE6_LOADED=' + str('PySide6' in sys.modules))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(CODE_DIR),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "PYSIDE6_LOADED=False" in proc.stdout


def test_pure_modules_do_not_import_qt_on_import_of_engines_only():
    code = (
        "import sys\n"
        "import engines\n"
        "bad = [m for m in sys.modules if m.startswith(('PySide6', 'PyQt'))]\n"
        "print('QT_MODULES=' + repr(bad))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(CODE_DIR),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "QT_MODULES=[]" in proc.stdout


# ---------------------------------------------------------------------------
# autostart：开机自启动（启动文件夹快捷方式，**不写注册表**；全部指向 tmp 目录）
# ---------------------------------------------------------------------------
@pytest.fixture
def fake_startup(monkeypatch, tmp_path):
    """把启动文件夹指到临时目录，测试绝不碰真实启动文件夹。"""
    startup = tmp_path / "Startup"
    monkeypatch.setattr(autostart, "startup_dir", lambda: str(startup))
    return startup


def test_autostart_paths_and_command():
    script = autostart.main_script_path()
    assert script.endswith("main.py")
    assert pathlib.Path(script).parent == CODE_DIR

    executable = autostart.python_executable()
    assert executable.lower().endswith(".exe")

    command = autostart.build_command()
    assert command == '"%s" "%s"' % (executable, script)
    assert "main.py" in command


def test_autostart_no_registry():
    """绿色化红线：自启动实现不得引用 winreg / Run 键。"""
    assert not hasattr(autostart, "winreg")
    assert not hasattr(autostart, "RUN_KEY")
    source = (CODE_DIR / "autostart.py").read_text(encoding="utf-8")
    assert "winreg" not in source
    assert "CurrentVersion" not in source


def test_autostart_value_name(fake_startup):
    assert autostart.VALUE_NAME == "DeltosInput"
    assert autostart.shortcut_path() == str(fake_startup / "DeltosInput.lnk")


def test_autostart_disabled_by_default(fake_startup):
    assert autostart.is_enabled() is False
    assert autostart.current_value() is None


def test_autostart_enable_then_disable(fake_startup):
    assert autostart.enable() is True
    link = fake_startup / "DeltosInput.lnk"
    assert link.is_file()
    assert link.stat().st_size > 0
    assert autostart.is_enabled() is True
    assert autostart.current_value() == autostart.build_command()

    assert autostart.disable() is True
    assert not link.exists()
    assert autostart.is_enabled() is False
    assert autostart.current_value() is None


def test_autostart_disable_is_idempotent(fake_startup):
    assert autostart.disable() is True
    assert autostart.disable() is True


def test_autostart_set_enabled_switches(fake_startup):
    assert autostart.set_enabled(True) is True
    assert autostart.is_enabled() is True
    assert autostart.set_enabled(False) is True
    assert autostart.is_enabled() is False


def test_autostart_enable_overwrites_existing(fake_startup):
    assert autostart.enable() is True
    assert autostart.enable() is True
    assert (fake_startup / "DeltosInput.lnk").is_file()
    assert autostart.is_enabled() is True


def test_autostart_frozen_targets_exe(monkeypatch, tmp_path):
    """绿色版（frozen）时自启动目标为 exe 自身，无参数、工作目录为 exe 所在目录。"""
    exe = tmp_path / "DeltosInput.exe"
    monkeypatch.setattr(autostart, "_is_frozen", lambda: True)
    monkeypatch.setattr(autostart.sys, "executable", str(exe))
    assert autostart.build_command() == '"%s"' % exe
    assert autostart._arguments() == ""
    assert autostart._work_dir() == str(tmp_path)
    assert autostart._target() == str(exe)


def test_autostart_enable_returns_false_without_pylnk3(fake_startup, monkeypatch):
    monkeypatch.setitem(sys.modules, "pylnk3", None)
    assert autostart.enable() is False
    assert autostart.is_enabled() is False


# ---------------------------------------------------------------------------
# shortcut / create_shortcut.py：快捷方式支持自定义，默认 = 当前快捷方式（绿色版 exe）
# ---------------------------------------------------------------------------
def test_shortcut_sanitize_name():
    import shortcut

    assert shortcut.sanitize_name("CC翻译") == "CC翻译"
    assert shortcut.sanitize_name("CC翻译.lnk") == "CC翻译"
    assert shortcut.sanitize_name("  DeltosInput  ") == "DeltosInput"
    assert shortcut.sanitize_name('a<b>c:d"e/f\\g|h?i*j') == "abcdefghij"
    assert shortcut.sanitize_name("") == shortcut.DEFAULT_NAME
    assert shortcut.sanitize_name(None) == shortcut.DEFAULT_NAME
    assert shortcut.sanitize_name("   ") == shortcut.DEFAULT_NAME
    assert shortcut.sanitize_name("...") == shortcut.DEFAULT_NAME


def test_shortcut_create_lnk_default_and_custom(tmp_path):
    import shortcut

    target = tmp_path / "DeltosInput.exe"
    target.write_bytes(b"MZ")
    lnk = shortcut.create_desktop_lnk(
        name="CC翻译",
        target=str(target),
        work_dir=str(tmp_path),
        directory=str(tmp_path / "out"),
    )
    assert pathlib.Path(lnk).is_file()
    assert pathlib.Path(lnk).name == "CC翻译.lnk"
    assert pathlib.Path(lnk).stat().st_size > 0

    # 默认名称 = DeltosInput.lnk
    default_lnk = shortcut.create_desktop_lnk(target=str(target), directory=str(tmp_path / "out"))
    assert pathlib.Path(default_lnk).name == "DeltosInput.lnk"


def test_shortcut_create_lnk_rejects_missing_target(tmp_path):
    import shortcut

    try:
        shortcut.create_desktop_lnk(target="", directory=str(tmp_path))
    except OSError:
        pass
    else:  # pragma: no cover
        raise AssertionError("缺少目标程序时应抛 OSError")


def test_shortcut_app_spec_source_mode():
    import shortcut

    spec = shortcut.app_shortcut_spec()
    assert spec["target"].lower().endswith(".exe")
    assert "main.py" in spec["arguments"]
    assert pathlib.Path(spec["work_dir"]) == CODE_DIR
    assert spec["icon_file"].endswith("deltos.ico")


def test_shortcut_app_spec_frozen_uses_exe_embedded_icon(tmp_path, monkeypatch):
    """绿色版（frozen）：快捷方式图标留空 = 用 exe 自带内嵌图标，不再指向 _internal/assets/deltos.ico。"""
    import shortcut

    exe_dir = tmp_path / "DeltosInput"
    (exe_dir / "_internal" / "assets").mkdir(parents=True)
    exe = exe_dir / "DeltosInput.exe"
    exe.write_bytes(b"MZ")
    (exe_dir / "_internal" / "assets" / "deltos.ico").write_bytes(b"\x00\x00\x01\x00")

    monkeypatch.setattr(shortcut.sys, "frozen", True, raising=False)
    monkeypatch.setattr(shortcut.sys, "executable", str(exe))
    spec = shortcut.app_shortcut_spec()
    assert pathlib.Path(spec["target"]) == exe
    assert spec["arguments"] == ""
    assert pathlib.Path(spec["work_dir"]) == exe_dir
    assert spec["icon_file"] == ""

    # 生成的 .lnk 不应写入独立图标路径（否则图标被 Windows 缓存在那个 .ico 上，换 logo 后仍是旧图）
    lnk = shortcut.create_desktop_lnk(
        name="DeltosInput",
        target=spec["target"],
        arguments=spec["arguments"],
        work_dir=spec["work_dir"],
        icon_file=spec["icon_file"],
        directory=str(tmp_path / "out"),
    )
    import pylnk3

    parsed = pylnk3.parse(lnk)
    assert (parsed.icon or "") == ""
    assert parsed.work_dir == str(exe_dir)


def test_create_desktop_shortcut_script_defaults_to_green_exe(tmp_path):
    """不带参数（只给 --dir 到临时目录）时，默认就是「当前这个快捷方式」：指向绿色版 exe。"""
    script = CODE_DIR / "create_shortcut.py"
    green = CODE_DIR.parent / "dist" / "DeltosInput" / "DeltosInput.exe"
    if not green.is_file():
        pytest.skip("绿色版 exe 尚未构建（先运行 build_green.py 才会执行本用例）：%s" % green)

    proc = subprocess.run(
        [sys.executable, str(script), "--dir", str(tmp_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(CODE_DIR),
        env={**os.environ, "CC_UI_LANG": "zh"},
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    lnk = tmp_path / "DeltosInput.lnk"
    assert lnk.is_file() and lnk.stat().st_size > 0
    assert "目标程序：%s" % green in proc.stdout
    assert "名称：DeltosInput" in proc.stdout


def test_create_desktop_shortcut_script_custom_name_target_icon(tmp_path):
    script = CODE_DIR / "create_shortcut.py"
    out_dir = tmp_path / "shortcuts"
    icon = CODE_DIR / "assets" / "deltos.ico"
    proc = subprocess.run(
        [
            sys.executable,
            str(script),
            "--name",
            "CC翻译",
            "--target",
            "source",
            "--icon",
            str(icon),
            "--dir",
            str(out_dir),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(CODE_DIR),
        env={**os.environ, "CC_UI_LANG": "zh"},
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    lnk = out_dir / "CC翻译.lnk"
    assert lnk.is_file() and lnk.stat().st_size > 0
    assert "名称：CC翻译" in proc.stdout
    assert "main.py" in proc.stdout
    assert str(icon) in proc.stdout

    # 非法图标路径 / 目标路径要给出明确失败与退出码 1
    bad = subprocess.run(
        [sys.executable, str(script), "--icon", str(tmp_path / "nope.ico"), "--dir", str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(CODE_DIR),
        env={**os.environ, "CC_UI_LANG": "zh"},
        timeout=60,
    )
    assert bad.returncode == 1
    assert "不存在" in (bad.stderr + bad.stdout)


def test_create_shortcut_script_prints_utf8_on_non_utf8_console(tmp_path):
    """非 UTF-8 控制台代码页（如 Windows 英文系统 cp1252）下打印中文不能抛 UnicodeEncodeError。

    模拟方式：子进程设置 ``PYTHONIOENCODING=cp1252``（等价于 GitHub Windows runner 上
    管道 stdout 的默认编码）。入口须把输出流切到 UTF-8，中文提示完整输出且退出码 0。
    """
    script = CODE_DIR / "create_shortcut.py"
    out_dir = tmp_path / "cp1252"
    proc = subprocess.run(
        [sys.executable, str(script), "--name", "CC测试", "--target", "source", "--dir", str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(CODE_DIR),
        env={**os.environ, "CC_UI_LANG": "zh", "PYTHONIOENCODING": "cp1252"},
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert "名称：CC测试" in proc.stdout
    assert (out_dir / "CC测试.lnk").is_file()

    # 失败路径写 stderr 的中文同样不能因编码报错
    bad = subprocess.run(
        [sys.executable, str(script), "--icon", str(tmp_path / "nope.ico"), "--dir", str(out_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(CODE_DIR),
        env={**os.environ, "CC_UI_LANG": "zh", "PYTHONIOENCODING": "cp1252"},
        timeout=60,
    )
    assert bad.returncode == 1
    assert "不存在" in (bad.stderr + bad.stdout)


def test_config_has_shortcut_section():
    assert config.DEFAULT_CONFIG["shortcut"] == {"name": "DeltosInput", "icon": ""}


# ---------------------------------------------------------------------------
# main.py 品牌常量
# ---------------------------------------------------------------------------
def test_brand_constants():
    import main as main_module

    assert main_module.APP_NAME == "DeltosInput"
    assert main_module.APP_VERSION
    assert main_module.APP_TITLE == "DeltosInput · 边写边译"
    assert main_module.MUTEX_NAME == "Global\\DeltosInput_SingleInstance"


def test_engine_and_target_menu_items():
    assert list(engines.ENGINE_LABELS) == ["auto", "caiyun", "hunyuan", "mymemory", "google", "mozhi", "openai"]
    assert list(engines.LANGUAGES) == [
        "zh-CN", "zh-TW", "en", "ja", "ko", "ms", "fil", "th", "id", "vi", "fr", "de", "es", "pt",
        "ar", "hi", "tr", "bn",
    ]


def test_assets_exist_and_loadable():
    import main as main_module

    for filename in ("deltos.ico", "deltos_256.png"):
        path = pathlib.Path(main_module.ICON_DIR) / filename
        assert path.exists(), "缺少产品图标资源 %s" % path
        assert path.stat().st_size > 0
