"""播放列表管理器"""

import json
import os
import threading
import logging
from pathlib import Path
from typing import Callable, Optional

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
        self._current_path: Optional[str] = None  # 最近一次 load/save 的列表路径
        # 自定义播放顺序提供者：direction -> callback（插件钩子）
        self._order_providers: dict[str, Callable] = {}
    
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
    
    def replace_item(self, index: int, new_file_path: str,
                     keep_bookmarks: bool = False) -> bool:
        """替换条目指向的文件（保留组与快捷键，立即保存播放列表）

        书签是否保留由调用方判断（新旧视频时长相同才继承）。
        """
        result = self._model.replace_item(index, new_file_path,
                                          keep_bookmarks=keep_bookmarks)
        if not result:
            return False
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CHANGED,
            data={"action": "replace", "index": index, "path": new_file_path},
            source="playlist_manager"
        ))
        self.save()
        return True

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
        """获取下一个播放索引

        若插件注册了自定义播放顺序提供者
        （``set_playback_order_provider("next", cb)``），优先采用它的返回值；
        返回 None / 越界 / 抛异常时回落到内置的循环模式与随机逻辑。
        """
        provided = self._provided_index("next")
        if provided is not None:
            return provided
        loop_mode = self._config.get("playlist.loop_mode", "none")
        shuffle = self._config.get("playlist.shuffle", False)
        group_name = ""
        if loop_mode == "group":
            current = self._model.current_item
            group_name = current.group if current else ""
        return self._model.get_next_index(loop_mode, shuffle, group_name)

    def get_previous_index(self) -> int:
        """获取上一个播放索引（同样优先走自定义播放顺序提供者）"""
        provided = self._provided_index("previous")
        if provided is not None:
            return provided
        loop_mode = self._config.get("playlist.loop_mode", "none")
        return self._model.get_previous_index(loop_mode)

    # === 自定义播放顺序（插件钩子，见 PLUGIN_DEV.md） ===

    def set_playback_order_provider(self, direction: str, callback) -> None:
        """注册自定义播放顺序提供者（插件用）

        Args:
            direction: ``"next"`` 或 ``"previous"``
            callback: ``(current_index: int, items: list[dict]) -> int | None``
                ``items`` 是 :meth:`get_items_view` 的快照；返回 ``None`` 表示
                「这次交回内置顺序」，返回越界索引同样回落。

        插件应在 ``on_load`` 里注册、``on_unload`` 里
        ``clear_playback_order_provider()``，避免卸载后钩子悬空。
        """
        if direction not in ("next", "previous"):
            raise ValueError(f"unknown direction: {direction!r}")
        if callback is None:
            self._order_providers.pop(direction, None)
        else:
            self._order_providers[direction] = callback

    def clear_playback_order_provider(self, direction: str | None = None) -> None:
        """撤销自定义播放顺序提供者（``direction=None`` 表示全部撤销）"""
        if direction is None:
            self._order_providers.clear()
        else:
            self._order_providers.pop(direction, None)

    def has_playback_order_provider(self, direction: str = "next") -> bool:
        """该方向是否已被插件接管"""
        return direction in self._order_providers

    def _provided_index(self, direction: str) -> int | None:
        """询问提供者该播哪个索引；异常/无效返回值一律当作「没接管」"""
        provider = self._order_providers.get(direction)
        if provider is None:
            return None
        try:
            index = provider(self._model.current_index, self.get_items_view())
        except Exception as e:
            _log.exception("playback order provider failed (%s): %s", direction, e)
            return None
        if isinstance(index, int) and not isinstance(index, bool) \
                and 0 <= index < self._model.length:
            return index
        return None

    def get_items_view(self) -> list[dict]:
        """播放列表只读快照（含 index/group/is_current），供插件使用"""
        view = []
        for index, item in enumerate(self._model.items):
            entry = self._serialize_item(item)
            entry["bookmarks"] = [dict(b) for b in (item.bookmarks or [])]
            entry["index"] = index
            entry["is_current"] = item.is_current
            view.append(entry)
        return view
    
    def set_current(self, index: int):
        """设置当前播放索引"""
        self._model.current_index = index
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CHANGED,
            data={"action": "set_current", "index": index},
            source="playlist_manager"
        ))

    # === 分组 ===

    def _group_op_autosave(self) -> bool:
        """分组类操作是否立即保存播放列表（可配置，默认关闭，
        关闭时依赖手动 Ctrl+S 或退出程序时统一保存）"""
        return bool(self._config.get("playlist.group_autosave", False))

    def move_to_group(self, index: int, group_name: str) -> bool:
        """把条目设置/移动到指定组（位置语义见模型 move_to_group）"""
        result = self._model.move_to_group(index, group_name)
        if result:
            self._event_bus.emit(Event(
                type=EventType.PLAYLIST_CHANGED,
                data={"action": "move_to_group", "index": index,
                      "group": group_name},
                source="playlist_manager"
            ))
            if self._group_op_autosave():
                self.save()
        return result

    def get_group_names(self) -> list[str]:
        """获取所有非空组名（按首次出现顺序）"""
        return self._model.get_group_names()

    def get_group_colors(self) -> dict[str, str]:
        """获取组自定义颜色映射（组名 -> "#rrggbb"）"""
        return self._model.group_colors

    def set_group_color(self, group_name: str, color_hex: str | None):
        """设置/清除组自定义颜色（是否立即保存跟随 group_autosave 配置）"""
        self._model.set_group_color(group_name, color_hex)
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CHANGED,
            data={"action": "set_group_color", "group": group_name},
            source="playlist_manager"
        ))
        if self._group_op_autosave():
            self.save()

    def rename_group(self, old_name: str, new_name: str) -> bool:
        """重命名组（成员与自定义颜色跟随；new_name 已存在则为合并）
        （是否立即保存跟随 group_autosave 配置）"""
        result = self._model.rename_group(old_name, new_name)
        if result:
            self._event_bus.emit(Event(
                type=EventType.PLAYLIST_CHANGED,
                data={"action": "rename_group", "old": old_name,
                      "new": new_name},
                source="playlist_manager"
            ))
            if self._group_op_autosave():
                self.save()
        return result

    def dissolve_group(self, group_name: str) -> int:
        """解散组（成员全部移出并清除自定义颜色），返回移出的成员数
        （是否立即保存跟随 group_autosave 配置）"""
        count = self._model.dissolve_group(group_name)
        self._event_bus.emit(Event(
            type=EventType.PLAYLIST_CHANGED,
            data={"action": "dissolve_group", "group": group_name,
                  "count": count},
            source="playlist_manager"
        ))
        if self._group_op_autosave():
            self.save()
        return count
    
    def get_playlist(self) -> list[str]:
        """获取播放列表（文件路径列表）"""
        return self._model.to_list()
    
    def get_items(self) -> list[PlaylistItem]:
        """获取播放列表项"""
        return self._model.items
    
    def find_by_path(self, file_path: str) -> int:
        """根据文件路径查找索引"""
        return self._model.find_by_path(file_path)

    def find_item(self, file_path: str) -> Optional[PlaylistItem]:
        """根据文件路径查找条目（含内嵌书签），未找到返回 None"""
        index = self._model.find_by_path(file_path)
        if 0 <= index < self._model.length:
            return self._model.items[index]
        return None
    
    def save(self, file_path: str = None):
        """保存播放列表到文件

        v2 格式：items 为对象数组，每条目内嵌书签（随列表文件迁移）。
        旧格式（items 为字符串数组）仍可被 load 读取。
        """
        if file_path is None:
            file_path = self._current_path or self._get_default_path()

        self._current_path = file_path
        data = {
            "version": 2,
            "current_index": self._model.current_index,
            "items": [self._serialize_item(item) for item in self._model.items],
            "group_colors": dict(self._model._group_colors),
        }

        os.makedirs(os.path.dirname(file_path), exist_ok=True)
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _serialize_item(item) -> dict:
        """条目序列化为 dict（含内嵌书签与快捷键）"""
        return {
            "path": item.file_path,
            "title": item.title,
            "duration": item.duration,
            "bookmarks": item.bookmarks,
            "shortcut": item.shortcut,
            "audio_track": item.audio_track,
            "subtitle_track": item.subtitle_track,
            "group": item.group,
        }

    @staticmethod
    def _deserialize_item(raw):
        """从 dict 或旧格式字符串构造条目"""
        from core.playlist.playlist_model import PlaylistItem
        if isinstance(raw, str):
            return PlaylistItem(file_path=raw)
        path = raw.get("path") or raw.get("file_path") or ""
        return PlaylistItem(
            file_path=path,
            title=raw.get("title", ""),
            duration=raw.get("duration", 0),
            bookmarks=raw.get("bookmarks", []) or [],
            shortcut=raw.get("shortcut", "") or "",
            audio_track=int(raw.get("audio_track", 0) or 0),
            subtitle_track=int(raw.get("subtitle_track", 0) or 0),
            group=raw.get("group", "") or "",
        )

    @staticmethod
    def _is_item_entry(raw) -> bool:
        """判断是否为合法的条目项（过滤空路径）"""
        if isinstance(raw, str):
            return bool(raw.strip())
        if isinstance(raw, dict):
            return bool(raw.get("path") or raw.get("file_path"))
        return False

    def load(self, file_path: str = None) -> bool:
        """从文件加载播放列表（兼容 v1 字符串数组与 v2 对象数组）

        加载后把全局兜底书签合并进对应条目内嵌，使列表文件自包含。
        """
        if file_path is None:
            file_path = self._get_default_path()

        if not os.path.exists(file_path):
            return False

        self._current_path = file_path

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self._model.clear()
            for raw in data.get("items", []):
                if self._is_item_entry(raw):
                    self._model.add_item(self._deserialize_item(raw))

            current_index = data.get("current_index", -1)
            if 0 <= current_index < self._model.length:
                self._model.current_index = current_index

            # 组自定义颜色（容错：非法值丢弃）
            colors = data.get("group_colors", {}) or {}
            self._model._group_colors = {
                str(k): str(v) for k, v in colors.items()
                if isinstance(v, str) and v.startswith("#")
            }

            # 迁移全局兜底书签到内嵌（延迟导入避免循环依赖）
            try:
                from core.bookmark_manager import get_bookmark_manager
                migrated = get_bookmark_manager().on_playlist_loaded(self._model.items)
                if migrated:
                    self.save(file_path)
            except Exception as e:
                _log.warning("同步全局书签到播放列表失败: %s", e)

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
