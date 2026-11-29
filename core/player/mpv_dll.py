"""libmpv DLL 路径设置

python-mpv 通过 PATH 找 `libmpv-2.dll`，必须在 `import mpv` **之前**调用
`setup_mpv_path()`。单独成模块是为了：探针、脚本工具要设置路径但不需要连带
导入 PyQt6（`mpv_player` 会导入 Qt，单元测试/CLI 里代价很大）。
"""

from __future__ import annotations

import logging
import os
import sys

_log = logging.getLogger("vpp.player")


def setup_mpv_path() -> str | None:
    """把找到的 libmpv 目录前置到 PATH，返回该目录（找不到返回 None）

    搜索顺序：
    - frozen: exe 同目录 libmpv-2.dll → exe/libs/mpv/
    - 开发: 项目根/libs/mpv/
    """
    candidates = []
    if getattr(sys, "frozen", False):
        base_dir = os.path.dirname(sys.executable)
        candidates.append(base_dir)                        # exe 同目录（libmpv-2.dll）
        candidates.append(os.path.join(base_dir, "libs", "mpv"))
    else:
        project_root = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "..")
        candidates.append(os.path.join(project_root, "libs", "mpv"))

    for path in candidates:
        if os.path.exists(path):
            os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")
            _log.debug("MPV path added: %s", path)
            return path
    return None
