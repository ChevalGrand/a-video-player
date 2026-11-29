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
    # 所属组名（"" = 不属于任何组）；成员按组名识别，允许在列表中不连续
    group: str = ""
    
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
        # 组自定义颜色（组名 -> "#rrggbb"），None/缺省用默认色板
        self._group_colors: dict[str, str] = {}
    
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
    
    def replace_item(self, index: int, new_file_path: str,
                     keep_bookmarks: bool = False) -> bool:
        """把条目指向的文件换成 new_file_path

        保留：组、视频快捷键、当前播放标记（条目本身不动，只换指向）；
        重置：标题（改为新文件名）、时长、轨道偏好（新文件的轨道 id 没有意义）；
        书签：keep_bookmarks=True 才保留，由调用方按「新旧时长是否相同」决定。
        """
        if not (0 <= index < len(self._items)):
            return False
        item = self._items[index]
        item.file_path = new_file_path
        item.title = os.path.basename(new_file_path) or new_file_path
        item.duration = 0
        item.audio_track = 0
        item.subtitle_track = 0
        if not keep_bookmarks:
            item.bookmarks = []
        return True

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
    
    def get_next_index(self, loop_mode: str = "none", shuffle: bool = False,
                       group_name: str = "") -> int:
        """获取下一个播放索引

        shuffle 模式使用 Fisher-Yates 洗牌队列，保证一轮内每项播放一次
        再重新洗牌，避免随机.choice 重复播放同一项。

        loop_mode="group" 时在 group_name 指定的组内循环；
        当前项不属于任何组或组内只有自己时返回 -1。
        """
        if not self._items:
            return -1

        if shuffle:
            return self._get_next_shuffle_index()

        if loop_mode == "single":
            return self._current_index

        if loop_mode == "group":
            return self._get_next_in_group(group_name)

        next_index = self._current_index + 1
        if next_index >= len(self._items):
            if loop_mode == "all":
                return 0
            return -1

        return next_index

    def _get_next_in_group(self, group_name: str) -> int:
        """获取组内下一个播放索引（组尾循环回组首）

        成员按组名识别（允许不连续）。无组/组内只有当前项时返回 -1。
        """
        if not group_name:
            return -1
        members = [i for i, it in enumerate(self._items)
                   if it.group == group_name]
        if len(members) <= 1:
            return -1
        if self._current_index not in members:
            return -1
        pos = members.index(self._current_index)
        return members[(pos + 1) % len(members)]

    def get_group_names(self) -> list[str]:
        """获取所有非空组名（按首次出现顺序去重，含无成员但有自定义色的组）"""
        names: list[str] = []
        for it in self._items:
            if it.group and it.group not in names:
                names.append(it.group)
        for name in self._group_colors:
            if name not in names:
                names.append(name)
        return names

    # === 组颜色 ===

    @property
    def group_colors(self) -> dict[str, str]:
        """组自定义颜色（只读拷贝，组名 -> "#rrggbb"）"""
        return dict(self._group_colors)

    def set_group_color(self, group_name: str, color_hex: str | None):
        """设置/清除组自定义颜色（color_hex=None 表示恢复默认色板）"""
        if color_hex:
            self._group_colors[group_name] = color_hex
        else:
            self._group_colors.pop(group_name, None)

    def rename_group(self, old_name: str, new_name: str) -> bool:
        """重命名组（成员组名更新，自定义颜色跟随）

        - new_name 已存在时为合并：成员并入目标组，保留目标组颜色；
        - 正常重命名时旧组的自定义颜色一并迁移到新名；
        - 组不存在或新名为空/同名时返回 False。
        """
        if not old_name or not new_name or old_name == new_name:
            return False
        exists = old_name in self.get_group_names()
        if not exists:
            return False

        count = 0
        for it in self._items:
            if it.group == old_name:
                it.group = new_name
                count += 1

        # 颜色跟随：目标组已有颜色则保留（合并场景），否则继承旧组颜色
        old_color = self._group_colors.pop(old_name, None)
        if old_color and new_name not in self._group_colors:
            self._group_colors[new_name] = old_color
        return True

    def dissolve_group(self, group_name: str) -> int:
        """解散组：所有成员移出组并清除自定义颜色，返回移出的成员数"""
        count = 0
        for it in self._items:
            if it.group == group_name:
                it.group = ""
                count += 1
        self._group_colors.pop(group_name, None)
        return count

    def move_to_group(self, index: int, group_name: str) -> bool:
        """把条目设置/移动到指定组

        位置语义：
        - group_name 为空：仅移出原组，条目留在原地；
        - 目标组除自己外没有其他成员（新建组/独苗组）：只标记组名，
          不移动位置；
        - 与目标组相邻（前一条目或后一条目属于目标组）：仅更新组名，
          不移动；
        - 其余情况（与目标组不相邻）：物理移动到目标组末尾。
        """
        if not (0 <= index < len(self._items)):
            return False

        item = self._items[index]
        item.group = group_name

        if not group_name:
            return True

        n = len(self._items)
        # 目标组其他成员（不含被设置条目自身）
        others = [i for i, it in enumerate(self._items)
                  if i != index and it.group == group_name]

        # 新建组/独苗组：不改变位置
        if not others:
            return True

        # 与目标组相邻：不移动
        prev_in = index > 0 and self._items[index - 1].group == group_name
        next_in = index < n - 1 and self._items[index + 1].group == group_name
        if prev_in or next_in:
            return True

        # 不相邻：物理移动到目标组末尾
        last = others[-1]
        # move() 先 pop(from) 再 insert(to)，insert(pos) 插在原 pos 元素之前；
        # 目标是插到原 last 之后：
        #   from < last：pop 后 last 前移一位，插在 last 位置即其后
        #   from > last：last 位置不变，插在 last+1 即其后
        to_index = last if index < last else last + 1
        if to_index != index:
            self.move(index, to_index)
        return True
    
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
