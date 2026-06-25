"""播放列表管理器"""

import json
import os
import threading
import logging
from pathlib import Path
from typing import Optional

from eventbus import EventBus, Event, EventType
from core.playlist.playlist_model import PlaylistModel, PlaylistItem
from core.config import get_config

_log = logging.getLogger("vpp.playlist")


class PlaylistManager:
    """播放列表管理器"""
    
    _instance = None
    _instance_lock = threading.Lock()
    
    def __new__(cls):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        
        self._event_bus = EventBus()
        self._model = PlaylistModel()
        self._config = get_config()
    
    @property
    def model(self) -> PlaylistModel:
        """获取播放列表模型"""
        return self._model
    
    @property
    def current_index(self) -> int:
        """获取当前播放索引"""
        return self._model.current_index
    
    @property
    def current_item(self) -> Optional[PlaylistItem]:
        """获取当前播放项"""
        return self._model.current_item
    
    @property
    def length(self) -> int:
        """获取播放列表长度"""
        return self._model.length
    
    def add(self, file_path: str) -> int:
        """添加项目"""
        index = self._model.add(file_path)
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_ADDED,
            data={"index": index, "path": file_path},
            source="playlist_manager"
        ))
        return index
    
    def add_multiple(self, file_paths: list[str]) -> list[int]:
        """添加多个项目"""
        indices = self._model.add_multiple(file_paths)
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CHANGED,
            data={"action": "add_multiple", "count": len(file_paths)},
            source="playlist_manager"
        ))
        return indices
    
    def remove(self, index: int) -> bool:
        """移除项目"""
        result = self._model.remove(index)
        if result:
            self._event_bus.emit(Event(
                type=EventType.PLAYLIST_REMOVED,
                data={"index": index},
                source="playlist_manager"
            ))
        return result
    
    def clear(self):
        """清空播放列表"""
        self._model.clear()
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CLEARED,
            source="playlist_manager"
        ))
    
    def move(self, from_index: int, to_index: int) -> bool:
        """移动项目"""
        result = self._model.move(from_index, to_index)
        if result:
            self._event_bus.emit(Event(
                type=EventType.PLAYLIST_CHANGED,
                data={"action": "move", "from": from_index, "to": to_index},
                source="playlist_manager"
            ))
            self.save()
        return result
    
    def get_next_index(self) -> int:
        """获取下一个播放索引"""
        loop_mode = self._config.get("playlist.loop_mode", "none")
        shuffle = self._config.get("playlist.shuffle", False)
        return self._model.get_next_index(loop_mode, shuffle)
    
    def get_previous_index(self) -> int:
        """获取上一个播放索引"""
        loop_mode = self._config.get("playlist.loop_mode", "none")
        return self._model.get_previous_index(loop_mode)
    
    def set_current(self, index: int):
        """设置当前播放索引"""
        self._model.current_index = index
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CHANGED,
            data={"action": "set_current", "index": index},
            source="playlist_manager"
        ))
    
    def get_playlist(self) -> list[str]:
        """获取播放列表（文件路径列表）"""
        return self._model.to_list()
    
    def get_items(self) -> list[PlaylistItem]:
        """获取播放列表项"""
        return self._model.items
    
    def find_by_path(self, file_path: str) -> int:
        """根据文件路径查找索引"""
        return self._model.find_by_path(file_path)
    
    def save(self, file_path: str = None):
        """保存播放列表到文件"""
        if file_path is None:
            file_path = self._get_default_path()
        
        data = {
            "items": self._model.to_list(),
            "current_index": self._model.current_index
        }
        
        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    
    def load(self, file_path: str = None) -> bool:
        """从文件加载播放列表"""
        if file_path is None:
            file_path = self._get_default_path()
        
        if not os.path.exists(file_path):
            return False
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            self._model.from_list(data.get("items", []))
            current_index = data.get("current_index", -1)
            if 0 <= current_index < self._model.length:
                self._model.current_index = current_index
            
            self._event_bus.emit(Event(
                type=EventType.PLAYLIST_CHANGED,
                data={"action": "load"},
                source="playlist_manager"
            ))
            
            return True
        except Exception as e:
            _log.error("Failed to load playlist: %s", e)
            return False
    
    def _get_default_path(self) -> str:
        """获取默认保存路径"""
        return str(Path(__file__).parent.parent.parent / "data" / "playlist.json")


_playlist_manager: PlaylistManager | None = None
_playlist_manager_lock = threading.Lock()


def get_playlist_manager() -> PlaylistManager:
    """获取全局播放列表管理器实例（线程安全）"""
    global _playlist_manager
    with _playlist_manager_lock:
        if _playlist_manager is None:
            _playlist_manager = PlaylistManager()
        return _playlist_manager
