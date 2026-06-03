"""播放状态和媒体信息数据类"""

from enum import Enum, auto
from dataclasses import dataclass


class PlaybackState(Enum):
    """播放状态"""
    IDLE = auto()
    OPENING = auto()
    PLAYING = auto()
    PAUSED = auto()
    STOPPED = auto()
    ENDED = auto()
    ERROR = auto()


@dataclass
class MediaInfo:
    """媒体信息"""
    title: str = ""
    duration: int = 0          # 毫秒
    width: int = 0
    height: int = 0
    fps: float = 0.0
    codec: str = ""
    file_path: str = ""
