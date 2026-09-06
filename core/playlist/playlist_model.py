"""播放列表数据模型"""

import os
from dataclasses import dataclass, field
from typing import Optional


def normalize_path(path: str) -> str:
    """归一化路径（大小写/分隔符不敏感），用于路径匹配"""
    return os.path.normcase(os.path.normpath(path))


@dataclass
class PlaylistItem:
    """播放列表项"""
    file_path: str
    title: str = ""
    duration: int = 0  # 毫秒
    is_current: bool = False
    # 内嵌书签（Bookmark.asdict 形式），随播放列表文件持久化
    bookmarks: list[dict] = field(default_factory=list)
    # 内嵌视频快捷键（如 "F1"），随播放列表文件持久化
    shortcut: str = ""
    # 按文件记忆的轨道偏好（0 = 未设置/默认；轨道 id 从 1 开始）
    audio_track: int = 0      # 上次选择的音频轨道 id
    subtitle_track: int = 0   # 上次选择的字幕轨道 id；-1 = 关闭字幕
    
    def __post_init__(self):
        if not self.title:
            import os
            self.title = os.path.basename(self.file_path)


class PlaylistModel:
    """播放列表模型"""
    
    def __init__(self):
        self._items: list[PlaylistItem] = []
        self._current_index: int = -1
        # shuffle 队列：Fisher-Yates 洗牌后的播放顺序，保证一轮内不重复
        self._shuffle_queue: list[int] = []
        self._shuffle_pos: int = 0
    
    @property
    def items(self) -> list[PlaylistItem]:
        """获取所有项目"""
        return self._items.copy()
    
    @property
    def current_index(self) -> int:
        """获取当前播放索引"""
        return self._current_index
    
    @current_index.setter
    def current_index(self, index: int):
        """设置当前播放索引"""
        if -1 <= index < len(self._items):
            for item in self._items:
                item.is_current = False
            if 0 <= index < len(self._items):
                self._items[index].is_current = True
            self._current_index = index
    
    @property
    def current_item(self) -> Optional[PlaylistItem]:
        """获取当前播放项"""
        if 0 <= self._current_index < len(self._items):
            return self._items[self._current_index]
        return None
    
    @property
    def length(self) -> int:
        """获取播放列表长度"""
        return len(self._items)
    
    def add(self, file_path: str) -> int:
        """添加项目，返回新项目的索引"""
        item = PlaylistItem(file_path=file_path)
        self._items.append(item)
        return len(self._items) - 1

    def add_item(self, item: PlaylistItem) -> int:
        """添加已构造的条目（保留其字段与内嵌书签），返回索引"""
        self._items.append(item)
        return len(self._items) - 1
    
    def add_multiple(self, file_paths: list[str]) -> list[int]:
        """添加多个项目"""
        indices = []
        for path in file_paths:
            indices.append(self.add(path))
        return indices
    
    def remove(self, index: int) -> bool:
        """移除指定索引的项目"""
        if 0 <= index < len(self._items):
            self._items.pop(index)
            if index < self._current_index:
                self._current_index -= 1
            elif index == self._current_index:
                if self._current_index >= len(self._items):
                    self._current_index = len(self._items) - 1
            self._invalidate_shuffle()
            return True
        return False
    
    def clear(self):
        """清空播放列表"""
        self._items.clear()
        self._current_index = -1
        self._invalidate_shuffle()
    
    def move(self, from_index: int, to_index: int) -> bool:
        """移动项目位置"""
        if (0 <= from_index < len(self._items) and 
            0 <= to_index < len(self._items)):
            item = self._items.pop(from_index)
            self._items.insert(to_index, item)
            
            if self._current_index == from_index:
                self._current_index = to_index
            elif from_index < self._current_index <= to_index:
                self._current_index -= 1
            elif to_index <= self._current_index < from_index:
                self._current_index += 1
            return True
        return False
    
    def get_next_index(self, loop_mode: str = "none", shuffle: bool = False) -> int:
        """获取下一个播放索引
        
        shuffle 模式使用 Fisher-Yates 洗牌队列，保证一轮内每项播放一次
        再重新洗牌，避免随机.choice 重复播放同一项。
        """
        if not self._items:
            return -1
        
        if shuffle:
            return self._get_next_shuffle_index()
        
        if loop_mode == "single":
            return self._current_index
        
        next_index = self._current_index + 1
        if next_index >= len(self._items):
            if loop_mode == "all":
                return 0
            return -1
        
        return next_index
    
    def _get_next_shuffle_index(self) -> int:
        """获取 shuffle 模式的下一个索引
        
        维护洗牌队列：队列用完（一轮播完）后重新洗牌。
        排除当前正在播放的项。
        """
        import random
        n = len(self._items)
        if n <= 1:
            return self._current_index if n == 1 else -1
        
        # 队列为空或已用完，重新洗牌
        if not self._shuffle_queue or self._shuffle_pos >= len(self._shuffle_queue):
            self._shuffle_queue = list(range(n))
            random.shuffle(self._shuffle_queue)
            self._shuffle_pos = 0
            # 把当前项移到队尾，避免立即重复
            if self._current_index in self._shuffle_queue:
                self._shuffle_queue.remove(self._current_index)
                self._shuffle_queue.append(self._current_index)
        
        idx = self._shuffle_queue[self._shuffle_pos]
        self._shuffle_pos += 1
        return idx
    
    def _invalidate_shuffle(self):
        """使 shuffle 队列失效（列表变动时调用）"""
        self._shuffle_queue = []
        self._shuffle_pos = 0
    
    def get_previous_index(self, loop_mode: str = "none") -> int:
        """获取上一个播放索引"""
        if not self._items:
            return -1
        
        prev_index = self._current_index - 1
        if prev_index < 0:
            if loop_mode == "all":
                return len(self._items) - 1
            return -1
        
        return prev_index
    
    def find_by_path(self, file_path: str) -> int:
        """根据文件路径查找索引（大小写/分隔符不敏感）"""
        norm = normalize_path(file_path)
        for i, item in enumerate(self._items):
            if normalize_path(item.file_path) == norm:
                return i
        return -1
    
    def to_list(self) -> list[str]:
        """导出为文件路径列表"""
        return [item.file_path for item in self._items]
    
    def from_list(self, file_paths: list[str]):
        """从文件路径列表导入"""
        self.clear()
        for path in file_paths:
            self.add(path)
