"""书签管理器"""

import os
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime

from core.logger import get_logger
from core.utils import atomic_write_text, safe_path_hash

_log = get_logger("bookmark")

# Bookmark 构造函数接受的字段集合，用于过滤加载时的多余字段
_BOOKMARK_FIELDS = {"position_ms", "name", "category", "created_at"}


@dataclass
class Bookmark:
    """书签数据"""
    position_ms: int        # 位置（毫秒）
    name: str = ""          # 书签名称
    category: str = "default"  # 分类
    created_at: str = ""    # 创建时间
    
    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.now().isoformat()


class BookmarkManager:
    """书签管理器
    
    管理视频书签，支持：
    - 添加/删除/编辑书签
    - 书签分类
    - 持久化存储
    """
    
    def __init__(self, data_dir: str = "data/bookmarks"):
        """初始化
        
        Args:
            data_dir: 数据存储目录
        """
        self._data_dir = data_dir
        self._bookmarks: dict[str, list[Bookmark]] = {}  # file_path -> bookmarks
        self._categories: list[str] = ["default", "学习笔记", "精彩片段", "待回看"]
        
        # 确保目录存在
        os.makedirs(self._data_dir, exist_ok=True)
        
        # 加载数据
        self._load_all()
        self._load_categories()
    
    def add_bookmark(self, file_path: str, position_ms: int,
                     name: str = "", category: str = "default") -> Bookmark:
        """添加书签
        
        Args:
            file_path: 视频文件路径
            position_ms: 位置（毫秒）
            name: 书签名称
            category: 分类
            
        Returns:
            创建的书签对象
        """
        bookmark = Bookmark(
            position_ms=position_ms,
            name=name or self._auto_name(position_ms),
            category=category
        )
        
        if file_path not in self._bookmarks:
            self._bookmarks[file_path] = []
        
        self._bookmarks[file_path].append(bookmark)
        
        # 按位置排序
        self._bookmarks[file_path].sort(key=lambda b: b.position_ms)
        
        # 保存
        self._save_file(file_path)
        
        return bookmark
    
    def remove_bookmark(self, file_path: str, index: int) -> bool:
        """删除书签
        
        Args:
            file_path: 视频文件路径
            index: 书签索引
            
        Returns:
            是否删除成功
        """
        if file_path not in self._bookmarks:
            return False
        
        bookmarks = self._bookmarks[file_path]
        if 0 <= index < len(bookmarks):
            bookmarks.pop(index)
            self._save_file(file_path)
            return True
        
        return False
    
    def get_bookmarks(self, file_path: str, category: str = None) -> list[Bookmark]:
        """获取书签列表
        
        Args:
            file_path: 视频文件路径
            category: 分类过滤（None 表示全部）
            
        Returns:
            书签列表
        """
        bookmarks = self._bookmarks.get(file_path, [])
        
        if category:
            return [b for b in bookmarks if b.category == category]
        
        return bookmarks
    
    def get_categories(self) -> list[str]:
        """获取所有分类"""
        return self._categories.copy()
    
    def add_category(self, name: str):
        """添加分类"""
        if name not in self._categories:
            self._categories.append(name)
            self._save_categories()
    
    def _save_categories(self):
        """持久化分类列表到独立文件（避免分散在每个书签文件中不一致）"""
        try:
            from core.utils import atomic_write_text
            import json
            cat_path = Path(self._data_dir) / "_categories.json"
            atomic_write_text(cat_path, json.dumps(
                self._categories, ensure_ascii=False, indent=2))
        except Exception as e:
            _log.error("保存分类失败: %s", e)
    
    def _load_categories(self):
        """从独立文件加载分类"""
        try:
            import json
            cat_path = Path(self._data_dir) / "_categories.json"
            if cat_path.exists():
                with open(cat_path, 'r', encoding='utf-8') as f:
                    cats = json.load(f)
                    for c in cats:
                        if c not in self._categories:
                            self._categories.append(c)
        except Exception as e:
            _log.debug("加载分类文件失败: %s", e)
    
    def _auto_name(self, position_ms: int) -> str:
        """自动生成书签名称"""
        seconds = position_ms // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        
        if hours > 0:
            return f"书签 {hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"书签 {minutes:02d}:{seconds:02d}"
    
    def _get_file_path(self, video_path: str) -> Path:
        """获取书签文件路径
        
        使用 stem + 路径哈希作为文件名，避免不同目录下
        同名视频的书签文件互相覆盖。
        """
        stem = Path(video_path).stem
        h = safe_path_hash(video_path)
        filename = f"{stem}_{h}.json"
        return Path(self._data_dir) / filename
    
    @staticmethod
    def _parse_bookmark(b: dict) -> Bookmark:
        """从 dict 构造 Bookmark，过滤未知字段并补默认值"""
        clean = {k: v for k, v in b.items() if k in _BOOKMARK_FIELDS}
        return Bookmark(**clean)
    
    def _save_file(self, video_path: str):
        """保存书签到文件（原子写）"""
        file_path = self._get_file_path(video_path)
        bookmarks = self._bookmarks.get(video_path, [])
        
        data = {
            "video_path": video_path,
            "bookmarks": [asdict(b) for b in bookmarks],
            "categories": self._categories
        }
        
        try:
            content = json.dumps(data, ensure_ascii=False, indent=2)
            atomic_write_text(file_path, content)
            # 迁移：删除可能存在的旧格式（仅 stem 命名）文件
            self._cleanup_legacy_file(video_path, file_path)
        except Exception as e:
            _log.error("保存失败: %s", e)
    
    def _cleanup_legacy_file(self, video_path: str, new_path: Path):
        """删除旧格式书签文件（仅按 stem 命名，无哈希后缀）"""
        try:
            legacy = Path(self._data_dir) / f"{Path(video_path).stem}.json"
            if legacy.exists() and legacy.resolve() != new_path.resolve():
                legacy.unlink()
                _log.info("迁移旧格式书签文件: %s", legacy.name)
        except Exception as e:
            _log.debug("清理旧文件失败: %s", e)
    
    def _load_file(self, video_path: str):
        """从文件加载书签"""
        file_path = self._get_file_path(video_path)
        
        if not file_path.exists():
            return
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            bookmarks = []
            for b in data.get("bookmarks", []):
                try:
                    bookmarks.append(self._parse_bookmark(b))
                except Exception as e:
                    _log.warning("跳过损坏的书签项: %s", e)
            
            self._bookmarks[video_path] = bookmarks
            
            # 加载自定义分类
            for cat in data.get("categories", []):
                if cat not in self._categories:
                    self._categories.append(cat)
                    
        except Exception as e:
            _log.error("加载失败: %s", e)
    
    def _load_all(self):
        """加载所有书签文件（跳过 _ 前缀的内部文件如 _categories.json）"""
        try:
            for file_path in Path(self._data_dir).glob("*.json"):
                if file_path.name.startswith("_"):
                    continue
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    video_path = data.get("video_path", "")
                    if video_path:
                        bookmarks = []
                        for b in data.get("bookmarks", []):
                            try:
                                bookmarks.append(self._parse_bookmark(b))
                            except Exception as e:
                                _log.warning("跳过 %s 中损坏的书签项: %s", file_path.name, e)
                        self._bookmarks[video_path] = bookmarks
                except Exception as e:
                    _log.error("加载文件失败 %s: %s", file_path, e)
        except Exception as e:
            _log.error("加载目录失败: %s", e)
