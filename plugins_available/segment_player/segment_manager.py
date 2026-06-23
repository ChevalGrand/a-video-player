"""视频片段管理器"""

import os
import json
from pathlib import Path
from typing import Optional
from dataclasses import asdict

from core.logger import get_logger
from core.utils import atomic_write_text, safe_path_hash
from .data_models import VideoSegment, Tag

_log = get_logger("segment")


class SegmentManager:
    """视频片段管理器
    
    管理视频片段，支持：
    - 添加/删除/编辑片段
    - 片段标签管理
    - 持久化存储
    """
    
    def __init__(self, data_dir: str = "data/segments"):
        """初始化
        
        Args:
            data_dir: 数据存储目录
        """
        self._data_dir = data_dir
        self._segments: dict[str, list[VideoSegment]] = {}  # file_path -> segments
        self._tags: dict[str, Tag] = {}  # tag_name -> Tag
        
        # 确保目录存在
        os.makedirs(self._data_dir, exist_ok=True)
        
        # 加载数据
        self._load_all()
    
    def add_segment(self, video_path: str, start_ms: int, end_ms: int,
                    name: str = "", tags: list[str] = None, color: str = "#FFFFFF") -> VideoSegment:
        """添加片段
        
        Args:
            video_path: 视频文件路径
            start_ms: 起始时间（毫秒）
            end_ms: 结束时间（毫秒）
            name: 片段名称
            tags: 标签列表
            color: 颜色
            
        Returns:
            创建的片段对象
        """
        # 确保 start_ms < end_ms
        if start_ms > end_ms:
            start_ms, end_ms = end_ms, start_ms
        
        segment = VideoSegment(
            start_ms=start_ms,
            end_ms=end_ms,
            name=name or self._auto_name(start_ms, end_ms),
            tags=tags or [],
            color=color
        )
        
        if video_path not in self._segments:
            self._segments[video_path] = []
        
        self._segments[video_path].append(segment)
        
        # 按起始时间排序
        self._segments[video_path].sort(key=lambda s: s.start_ms)
        
        # 保存
        self._save_file(video_path)
        
        return segment
    
    def remove_segment(self, video_path: str, index: int) -> bool:
        """删除片段
        
        Args:
            video_path: 视频文件路径
            index: 片段索引
            
        Returns:
            是否删除成功
        """
        if video_path not in self._segments:
            return False
        
        segments = self._segments[video_path]
        if 0 <= index < len(segments):
            segments.pop(index)
            self._save_file(video_path)
            return True
        
        return False
    
    def update_segment(self, video_path: str, index: int, **kwargs) -> bool:
        """更新片段
        
        Args:
            video_path: 视频文件路径
            index: 片段索引
            **kwargs: 要更新的字段（start_ms, end_ms, name, tags, color）
            
        Returns:
            是否更新成功
        """
        if video_path not in self._segments:
            return False
        
        segments = self._segments[video_path]
        if not (0 <= index < len(segments)):
            return False
        
        segment = segments[index]
        
        if "start_ms" in kwargs:
            segment.start_ms = kwargs["start_ms"]
        if "end_ms" in kwargs:
            segment.end_ms = kwargs["end_ms"]
        if "name" in kwargs:
            segment.name = kwargs["name"]
        if "tags" in kwargs:
            segment.tags = kwargs["tags"]
        if "color" in kwargs:
            segment.color = kwargs["color"]
        
        # 确保 start_ms < end_ms
        if segment.start_ms > segment.end_ms:
            segment.start_ms, segment.end_ms = segment.end_ms, segment.start_ms
        
        # 重新排序
        self._segments[video_path].sort(key=lambda s: s.start_ms)
        
        # 保存
        self._save_file(video_path)
        
        return True
    
    def get_segments(self, video_path: str, tag: str = None) -> list[VideoSegment]:
        """获取片段列表
        
        Args:
            video_path: 视频文件路径
            tag: 标签过滤（None 表示全部）
            
        Returns:
            片段列表
        """
        segments = self._segments.get(video_path, [])
        
        if tag:
            return [s for s in segments if tag in s.tags]
        
        return segments
    
    def get_segment_at(self, video_path: str, position_ms: int) -> Optional[VideoSegment]:
        """获取指定位置的片段
        
        Args:
            video_path: 视频文件路径
            position_ms: 播放位置（毫秒）
            
        Returns:
            包含该位置的片段，如果没有则返回 None
        """
        segments = self._segments.get(video_path, [])
        
        for segment in segments:
            if segment.contains(position_ms):
                return segment
        
        return None
    
    def get_segment_index(self, video_path: str, segment: VideoSegment) -> int:
        """获取片段在列表中的索引（按 id 查找，避免值相等匹配重复片段错位）
        
        Args:
            video_path: 视频文件路径
            segment: 目标片段
            
        Returns:
            索引，未找到返回 -1
        """
        segments = self._segments.get(video_path, [])
        for i, s in enumerate(segments):
            if s.id == segment.id:
                return i
        return -1
    
    def get_next_segment(self, video_path: str, current_segment: VideoSegment) -> Optional[VideoSegment]:
        """获取下一个片段（按 id 查找当前索引）"""
        segments = self._segments.get(video_path, [])
        index = self.get_segment_index(video_path, current_segment)
        if index >= 0 and index + 1 < len(segments):
            return segments[index + 1]
        return None
    
    def get_previous_segment(self, video_path: str, current_segment: VideoSegment) -> Optional[VideoSegment]:
        """获取上一个片段（按 id 查找当前索引）"""
        segments = self._segments.get(video_path, [])
        index = self.get_segment_index(video_path, current_segment)
        if index >= 0 and index - 1 >= 0:
            return segments[index - 1]
        return None
    
    def get_segments_by_tag(self, video_path: str, tag: str) -> list[VideoSegment]:
        """按标签获取片段
        
        Args:
            video_path: 视频文件路径
            tag: 标签名称
            
        Returns:
            包含该标签的片段列表
        """
        segments = self._segments.get(video_path, [])
        return [s for s in segments if tag in s.tags]
    
    def clear_segments(self, video_path: str) -> bool:
        """清空片段
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            是否清空成功
        """
        if video_path in self._segments:
            self._segments[video_path] = []
            self._save_file(video_path)
            return True
        return False
    
    # === 标签管理 ===
    
    def add_tag(self, name: str, color: str = "#FFFFFF", description: str = "") -> Tag:
        """添加标签
        
        Args:
            name: 标签名称
            color: 标签颜色
            description: 标签描述
            
        Returns:
            创建的标签对象
        """
        tag = Tag(name=name, color=color, description=description)
        self._tags[name] = tag
        self._save_tags()
        return tag
    
    def remove_tag(self, name: str) -> bool:
        """删除标签
        
        Args:
            name: 标签名称
            
        Returns:
            是否删除成功
        """
        if name in self._tags:
            del self._tags[name]
            self._save_tags()
            return True
        return False
    
    def rename_tag(self, old_name: str, new_name: str,
                   color: str = None, description: str = None) -> bool:
        """重命名标签，并同步更新所有引用该标签的片段
        
        Args:
            old_name: 旧标签名
            new_name: 新标签名
            color: 新颜色（None 表示沿用旧颜色）
            description: 新描述（None 表示沿用旧描述）
            
        Returns:
            是否重命名成功
        """
        if old_name not in self._tags:
            return False
        if old_name == new_name:
            # 同名只更新 color/description
            tag = self._tags[old_name]
            if color is not None:
                tag.color = color
            if description is not None:
                tag.description = description
            self._save_tags()
            return True
        # 若新名已存在，合并（覆盖）
        old_tag = self._tags[old_name]
        new_color = color if color is not None else old_tag.color
        new_desc = description if description is not None else old_tag.description
        del self._tags[old_name]
        self._tags[new_name] = Tag(name=new_name, color=new_color, description=new_desc)
        
        # 遍历所有片段，替换 tags 列表中的 old_name
        affected = []
        for video_path, segments in self._segments.items():
            changed = False
            for seg in segments:
                if old_name in seg.tags:
                    seg.tags = [new_name if t == old_name else t for t in seg.tags]
                    changed = True
            if changed:
                affected.append(video_path)
        
        # 保存受影响的文件 + tags
        for vp in affected:
            self._save_file(vp)
        self._save_tags()
        return True
    
    def get_tags(self) -> list[Tag]:
        """获取所有标签
        
        Returns:
            标签列表
        """
        return list(self._tags.values())
    
    def get_tag(self, name: str) -> Optional[Tag]:
        """获取标签
        
        Args:
            name: 标签名称
            
        Returns:
            标签对象，如果不存在则返回 None
        """
        return self._tags.get(name)
    
    # === 导入导出 ===
    
    def export_segments(self, video_path: str) -> dict:
        """导出片段数据
        
        Args:
            video_path: 视频文件路径
            
        Returns:
            片段数据字典
        """
        segments = self._segments.get(video_path, [])
        return {
            "video_path": video_path,
            "segments": [s.to_dict() for s in segments],
            "tags": [t.to_dict() for t in self._tags.values()]
        }
    
    def import_segments(self, data: dict) -> bool:
        """导入片段数据
        
        Args:
            data: 片段数据字典
            
        Returns:
            是否导入成功
        """
        try:
            video_path = data.get("video_path", "")
            if not video_path:
                return False
            
            segments = []
            for s in data.get("segments", []):
                segments.append(VideoSegment.from_dict(s))
            
            # 导入标签
            for t in data.get("tags", []):
                tag = Tag.from_dict(t)
                self._tags[tag.name] = tag
            
            self._segments[video_path] = segments
            self._save_file(video_path)
            self._save_tags()
            
            return True
        except Exception as e:
            print(f"[SegmentManager] 导入失败: {e}")
            return False
    
    # === 辅助方法 ===
    
    def _auto_name(self, start_ms: int, end_ms: int) -> str:
        """自动生成片段名称"""
        start_str = self._format_time(start_ms)
        end_str = self._format_time(end_ms)
        return f"片段 {start_str}-{end_str}"
    
    def _format_time(self, ms: int) -> str:
        """格式化时间"""
        if ms < 0:
            ms = 0
        seconds = ms // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
    
    def _get_file_path(self, video_path: str) -> Path:
        """获取片段文件路径
        
        使用 stem + 路径哈希作为文件名，避免不同目录下
        同名视频的片段文件互相覆盖。
        """
        stem = Path(video_path).stem
        h = safe_path_hash(video_path)
        filename = f"{stem}_{h}.json"
        return Path(self._data_dir) / filename
    
    def _save_file(self, video_path: str):
        """保存片段到文件（原子写）"""
        file_path = self._get_file_path(video_path)
        segments = self._segments.get(video_path, [])
        
        data = {
            "video_path": video_path,
            "segments": [s.to_dict() for s in segments],
            "tags": [t.to_dict() for t in self._tags.values()]
        }
        
        try:
            content = json.dumps(data, ensure_ascii=False, indent=2)
            atomic_write_text(file_path, content)
            # 迁移：删除可能存在的旧格式（仅 stem 命名）文件
            self._cleanup_legacy_file(video_path, file_path)
        except Exception as e:
            _log.error("保存失败: %s", e)
    
    def _cleanup_legacy_file(self, video_path: str, new_path: Path):
        """删除旧格式片段文件（仅按 stem 命名，无哈希后缀）"""
        try:
            legacy = Path(self._data_dir) / f"{Path(video_path).stem}.json"
            if legacy.exists() and legacy.resolve() != new_path.resolve():
                legacy.unlink()
                _log.info("迁移旧格式片段文件: %s", legacy.name)
        except Exception as e:
            _log.debug("清理旧文件失败: %s", e)
    
    def _load_file(self, video_path: str):
        """从文件加载片段"""
        file_path = self._get_file_path(video_path)
        
        if not file_path.exists():
            return
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            segments = []
            for s in data.get("segments", []):
                try:
                    segments.append(VideoSegment.from_dict(s))
                except Exception as e:
                    _log.warning("跳过损坏的片段项: %s", e)
            
            self._segments[video_path] = segments
            
            # 加载标签
            for t in data.get("tags", []):
                try:
                    tag = Tag.from_dict(t)
                    self._tags[tag.name] = tag
                except Exception as e:
                    _log.warning("跳过损坏的标签项: %s", e)
                    
        except Exception as e:
            _log.error("加载失败: %s", e)
    
    def _load_all(self):
        """加载所有片段文件"""
        try:
            for file_path in Path(self._data_dir).glob("*.json"):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    video_path = data.get("video_path", "")
                    if video_path:
                        segments = []
                        for s in data.get("segments", []):
                            try:
                                segments.append(VideoSegment.from_dict(s))
                            except Exception as e:
                                _log.warning("跳过 %s 中损坏的片段项: %s", file_path.name, e)
                        self._segments[video_path] = segments
                        
                        # 加载标签
                        for t in data.get("tags", []):
                            try:
                                tag = Tag.from_dict(t)
                                self._tags[tag.name] = tag
                            except Exception as e:
                                _log.warning("跳过 %s 中损坏的标签项: %s", file_path.name, e)
                except Exception as e:
                    _log.error("加载文件失败 %s: %s", file_path, e)
        except Exception as e:
            _log.error("加载目录失败: %s", e)
    
    def _save_tags(self):
        """保存标签到所有文件"""
        # 标签是全局的，保存到所有片段文件中
        for video_path in self._segments:
            self._save_file(video_path)
