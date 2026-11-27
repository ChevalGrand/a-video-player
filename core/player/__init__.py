"""播放器核心模块

导入约定：``from core.player import MPVPlayer, PlaybackState`` 保持可用，
但改用 PEP 562 延迟导入——这样 ``import core.player.osd_geometry`` 这类纯计算
模块不会连带加载 PyQt6 与 libmpv（单元测试、脚本工具都受益）。

打包约定：Nuitka 静态分析看不到这种延迟导入，``build.bat`` 里用
``--include-module=core.player.mpv_player`` / ``playback_state`` 显式声明；
新增延迟导入时要同步加进去（``main.exe --selftest`` 会检测出漏声明的模块）。
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - 仅供类型检查
    from core.player.mpv_player import MPVPlayer, PlaybackState
    from core.player.playback_state import MediaInfo

__all__ = ["MPVPlayer", "PlaybackState", "MediaInfo"]

_LAZY = {
    "MPVPlayer": "core.player.mpv_player",
    "PlaybackState": "core.player.mpv_player",
    "MediaInfo": "core.player.playback_state",
}


def __getattr__(name: str):
    module_name = _LAZY.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from importlib import import_module

    return getattr(import_module(module_name), name)


def __dir__():
    return sorted(list(globals().keys()) + __all__)
