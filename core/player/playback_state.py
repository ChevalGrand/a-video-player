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
    bitrate: int = 0
    file_path: str = ""
    
    @property
    def resolution(self) -> str:
        """获取分辨率字符串"""
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return "Unknown"
    
    @property
    def duration_str(self) -> str:
        """获取时长字符串 (HH:MM:SS)"""
        if self.duration <= 0:
            return "00:00"
        seconds = self.duration // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
