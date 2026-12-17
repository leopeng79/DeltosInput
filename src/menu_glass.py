"""菜单毛玻璃效果（Qt 侧）：给 QMenu 及其全部子菜单套上半透明底色 + Windows 亚克力模糊。

用法::

    import menu_glass
    menu_glass.install(menu, lambda: self._theme)   # 字符串或返回风格名的可调用对象

行为：
- ``install`` 递归遍历 ``addMenu`` 创建的所有子菜单，为每个菜单设置
  ``WA_TranslucentBackground``，并立即套上当前风格的 :func:`themes.menu_qss`；
- 每个菜单每次弹出前（``aboutToShow``）按当时的风格刷新 QSS，并调用
  :func:`win_blur.enable_acrylic` 给菜单原生窗口开启系统级背景模糊；
- 非 Windows / 离屏平台下 ``enable_acrylic`` 返回 False，菜单仍保留半透明底色与圆角
  样式，不会抛异常；
- 重复调用 ``install`` 是安全的（不会重复连接信号）；``refresh_style`` 只刷新样式表
  不碰原生句柄（切换主题时调用）。
"""

from __future__ import annotations

from typing import Callable, Optional, Union

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenu

import themes
import win_blur

#: 主题来源：风格名字符串、返回风格名的可调用对象，或 None（读取默认风格）
ThemeGetter = Union[str, Callable[[], str], None]


def _theme_name(theme: ThemeGetter) -> str:
    """把 ``theme`` 参数解析为风格名。"""
    if callable(theme):
        try:
            return str(theme() or themes.DEFAULT_THEME)
        except Exception:  # noqa: BLE001 - 取不到主题时退回默认风格
            return themes.DEFAULT_THEME
    if theme is None:
        return themes.DEFAULT_THEME
    return str(theme)


def refresh_style(menu: Optional[QMenu], theme: ThemeGetter = None) -> None:
    """递归刷新菜单及其全部子菜单的毛玻璃样式表（不开启模糊，不创建原生窗口）。

    Args:
        menu: 目标菜单；None 时直接返回。
        theme: 风格名或返回风格名的可调用对象。
    """
    if menu is None:
        return
    try:
        menu.setStyleSheet(themes.menu_qss(_theme_name(theme)))
    except RuntimeError:
        # 底层 C++ 对象已被销毁（例如菜单重建后的旧菜单）
        return
    for action in menu.actions():
        sub = action.menu()
        if sub is not None:
            refresh_style(sub, theme)


def apply(menu: QMenu, theme: ThemeGetter = None) -> bool:
    """对单个菜单立即应用样式并开启亚克力模糊（菜单弹出前调用）。

    Args:
        menu: 目标菜单。
        theme: 风格名或返回风格名的可调用对象。

    Returns:
        True 表示已成功开启系统模糊；离屏/非 Windows/失败返回 False。
    """
    name = _theme_name(theme)
    refresh_style(menu, name)
    try:
        hwnd = int(menu.winId())
    except Exception:  # noqa: BLE001 - 拿不到原生句柄时只保留半透明样式
        return False
    return win_blur.enable_acrylic(hwnd, themes.glass_tint(name))


def install(menu: Optional[QMenu], theme: ThemeGetter = None) -> None:
    """给菜单及其全部子菜单安装毛玻璃效果（幂等，可重复调用）。

    Args:
        menu: 根菜单；None 时直接返回。
        theme: 风格名或返回风格名的可调用对象（每次弹出时重新求值，支持切换主题）。
    """
    if menu is None:
        return
    _hook_one(menu, theme)
    for action in menu.actions():
        sub = action.menu()
        if sub is not None:
            install(sub, theme)


def _hook_one(menu: QMenu, theme: ThemeGetter) -> None:
    """给单个菜单挂上透明背景属性、初始样式表与 aboutToShow 钩子。"""
    if getattr(menu, "_cc_glass_hooked", False):
        return
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    try:
        menu.setStyleSheet(themes.menu_qss(_theme_name(theme)))
    except RuntimeError:
        return

    def _on_about_to_show(_menu: QMenu = menu, _theme: ThemeGetter = theme) -> None:
        apply(_menu, _theme)

    menu.aboutToShow.connect(_on_about_to_show)
    menu._cc_glass_hooked = True  # type: ignore[attr-defined]
