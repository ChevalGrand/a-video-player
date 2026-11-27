"""打包自检清单的回归测试 —— 防止「exe 双击闪退」再复发

`core/player/__init__.py` 用 PEP 562 延迟导入 `MPVPlayer`，Nuitka 静态分析看不见，
必须在 `build.bat` 里用 `--include-module` 显式声明，否则打出的 exe 启动即
`ModuleNotFoundError` 闪退（无窗口、任务管理器也看不到进程）。

这里锁住两件事：
1. `build.bat` 里声明的模块，一定也在 `main.py` 的 `SELFTEST_MODULES` 里
   （否则 `main.exe --selftest` 这个门禁验不到它）；
2. `SELFTEST_MODULES` 里的每个名字都真实存在（防止改名后自检变成空转）。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_BAT = ROOT / "build.bat"
MAIN_PY = ROOT / "main.py"

#: 运行时才被导入的项目内模块（Nuitka 必须显式 include）
LAZY_MODULES = ("core.player.mpv_player", "core.player.playback_state")


def _selftest_modules() -> list[str]:
    tree = ast.parse(MAIN_PY.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            getattr(target, "id", None) == "SELFTEST_MODULES" for target in node.targets
        ):
            return [element.value for element in node.value.elts]
    raise AssertionError("main.py 里找不到 SELFTEST_MODULES")


def _build_include_modules() -> list[str]:
    text = BUILD_BAT.read_text(encoding="utf-8", errors="replace")
    return re.findall(r"--include-module=([\w.]+)", text)


def test_lazy_modules_are_compiled_in():
    """延迟导入的模块必须在 build.bat 里 include，否则 exe 启动闪退"""
    included = set(_build_include_modules())
    missing = [name for name in LAZY_MODULES if name not in included]
    assert not missing, f"build.bat 缺少 --include-module：{missing}"


def test_every_included_module_is_covered_by_selftest():
    """include 了但自检不测 = 门禁形同虚设"""
    selftest = set(_selftest_modules())
    uncovered = [name for name in _build_include_modules() if name not in selftest]
    assert not uncovered, f"--include-module 未纳入 SELFTEST_MODULES：{uncovered}"


def test_selftest_modules_exist():
    """自检里的每个模块都能在仓库里找到（改名后别让自检空转）"""
    for name in _selftest_modules():
        relative = name.replace(".", "/")
        assert (ROOT / f"{relative}.py").is_file() or \
               (ROOT / relative / "__init__.py").is_file(), name
