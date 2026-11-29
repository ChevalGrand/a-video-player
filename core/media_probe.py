"""媒体时长探测（独立 libmpv 实例，不影响正在播放的播放器）

用途：替换播放列表条目时判断新旧视频时长是否一致，以决定是否继承书签。

开销（本机实测，本地 mp4/2160p）：
- 探测实例创建：~5 ms（进程内只建一次，之后复用）
- 单文件探测：6–20 ms（`vo=null`、`ao=null`、`pause=True`：只解析容器头，不解码）

因此完全可以在 UI 线程同步调用；仍然只在「确实需要比较」时才调用。
"""

from __future__ import annotations

import logging
import os
import threading

_log = logging.getLogger("vpp.media_probe")

#: 判定「时长相同」的容差（秒）。同一素材重新封装/不同来源会有毫秒级差异，
#: 太小会误判为不同，太大则可能把相邻的两段视频当成同一素材。
DURATION_TOLERANCE = 1.0

_lock = threading.Lock()
_probe = None          # 复用的 mpv.MPV 探针实例
_probe_failed = False  # 创建失败后不再反复尝试


def _create_probe():
    """延迟导入 python-mpv 并创建探针实例"""
    from core.player.mpv_dll import setup_mpv_path

    setup_mpv_path()
    import mpv

    # 注意：不能同时 vid="no" + aid="no" —— mpv 会认为没有可播流，压根不打开文件，
    # duration 永远拿不到。pause=True 才是"只解析头部、不解码"的正确姿势。
    return mpv.MPV(
        vo="null", ao="null", pause=True,
        keep_open="no", ytdl="no", osc="no", terminal="no",
        input_default_bindings=False, input_vo_keyboard=False,
    )


def _get_probe():
    global _probe, _probe_failed
    if _probe is not None or _probe_failed:
        return _probe
    try:
        _probe = _create_probe()
    except Exception as exc:  # noqa: BLE001 - libmpv 缺失/版本不符都在这里兜住
        _probe_failed = True
        _probe = None
        _log.warning("创建时长探测实例失败: %s", exc)
    return _probe


def probe_duration(file_path: str, timeout: float = 5.0) -> float | None:
    """探测媒体时长，返回秒（float）；文件不存在/无法解析时返回 None

    调用是串行的（内部加锁），可安全地从 UI 线程调用。
    """
    if not file_path or not os.path.exists(file_path):
        return None

    with _lock:
        player = _get_probe()
        if player is None:
            return None
        try:
            player.play(file_path)
            value = player.wait_for_property("duration", timeout=timeout)
        except Exception as exc:  # noqa: BLE001 - 超时/解码错误都当作未知时长
            _log.warning("探测时长失败 %s: %s", file_path, exc)
            return None

    try:
        duration = float(value)
    except (TypeError, ValueError):
        return None
    return duration if duration > 0 else None


def durations_match(first: float | None, second: float | None,
                    tolerance: float = DURATION_TOLERANCE) -> bool:
    """两个时长是否视为「相同」；任一未知一律判为不同（宁可不继承书签）"""
    if first is None or second is None:
        return False
    return abs(first - second) <= tolerance


def shutdown_probe() -> None:
    """销毁探针实例（退出程序时调用）"""
    global _probe
    with _lock:
        if _probe is not None:
            try:
                _probe.terminate()
            except Exception:  # noqa: BLE001 - 退出阶段尽力而为
                pass
        _probe = None
