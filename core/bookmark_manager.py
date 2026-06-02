"""书签管理器"""

import os
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional
from datetime import datetime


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
    
    def _auto_name(self, position_ms: int) -> str:
        """自动生成书签名称"""
        seconds = position_ms // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        
        if hours > 0:
            return f"书签 {hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"书签 {minutes:02d}:{seconds:02d}"
    
    def _get_file_path(self, video_path: str) -> Path:
        """获取书签文件路径"""
        # 使用视频文件名作为书签文件名
        filename = Path(video_path).stem + ".json"
        return Path(self._data_dir) / filename
    
    def _save_file(self, video_path: str):
        """保存书签到文件"""
        file_path = self._get_file_path(video_path)
        bookmarks = self._bookmarks.get(video_path, [])
        
        data = {
            "video_path": video_path,
            "bookmarks": [asdict(b) for b in bookmarks],
            "categories": self._categories
        }
        
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[BookmarkManager] 保存失败: {e}")
    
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
                bookmarks.append(Bookmark(**b))
            
            self._bookmarks[video_path] = bookmarks
            
            # 加载自定义分类
            for cat in data.get("categories", []):
                if cat not in self._categories:
                    self._categories.append(cat)
                    
        except Exception as e:
            print(f"[BookmarkManager] 加载失败: {e}")
    
    def _load_all(self):
        """加载所有书签文件"""
        try:
            for file_path in Path(self._data_dir).glob("*.json"):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    video_path = data.get("video_path", "")
                    if video_path:
                        bookmarks = [Bookmark(**b) for b in data.get("bookmarks", [])]
                        self._bookmarks[video_path] = bookmarks
                except Exception as e:
                    print(f"[BookmarkManager] 加载文件失败 {file_path}: {e}")
        except Exception as e:
            print(f"[BookmarkManager] 加载目录失败: {e}")
