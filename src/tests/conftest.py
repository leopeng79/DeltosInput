"""pytest 公共配置：路径注入、离屏 Qt 平台、live 标记。

本文件仅服务于 ``代码/tests/`` 下的测试，不会修改任何产品代码。
"""

from __future__ import annotations

import os
import pathlib
import sys

import pytest

#: 产品代码所在目录（测试文件位于 代码/tests/）
CODE_DIR = pathlib.Path(__file__).resolve().parent.parent

if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

# GUI 测试一律使用离屏平台，避免在无人值守环境下弹出窗口
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

#: 设置该环境变量后才会执行 ``@pytest.mark.live`` 的真实网络用例
LIVE_ENV = "QA_LIVE"


def pytest_configure(config) -> None:
    """注册自定义标记。"""
    config.addinivalue_line("markers", "live: 需要真实网络的用例（默认跳过）")


@pytest.fixture(autouse=True)
def _force_chinese_ui():
    """所有用例默认固定为简体中文界面，避免测试结果依赖运行机器的系统语言。

    需要验证 English 界面的用例在用例内部自行 ``i18n.set_language("en")`` 即可
    （本 fixture 在用例结束后恢复为中文）。
    """
    import i18n

    i18n.set_language("zh")
    try:
        import engines

        engines.reset_engine_health()
    except Exception:  # noqa: BLE001 - 个别用例可能替换了 engines 模块
        pass
    yield
    i18n.set_language("zh")
    try:
        import engines

        engines.reset_engine_health()
    except Exception:  # noqa: BLE001
        pass


def pytest_collection_modifyitems(config, items) -> None:
    """未开启 QA_LIVE 时自动跳过 live 用例。"""
    if os.environ.get(LIVE_ENV) == "1":
        return
    import pytest

    skip_live = pytest.mark.skip(reason="真实网络用例，设置 QA_LIVE=1 后运行")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)
