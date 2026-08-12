"""书签管理器

书签采用"内嵌 + 全局兜底"双层存储：
- 内嵌：当前播放列表条目中的 bookmarks 字段（随播放列表文件迁移），为权威存储，
  拷走列表文件即带走书签，解决换电脑/拷数据丢失。
- 全局兜底：data/bookmarks/*.json 每视频一文件，作为镜像备份，
  保证清空/移除列表或视频不在列表中时书签不丢失。

一致性约定：当视频在当前播放列表中时，其内嵌书签与全局镜像始终保持一致
（每次增删都从内嵌同步全局）；视频不在列表中时，全局存储为唯一来源。
"""

import os
import json
import threading
from pathlib import Path
from dataclasses import dataclass, asdict
from datetime import datetime

from core.logger import get_logger
from core.utils import atomic_write_text, safe_path_hash
from core.playlist.playlist_model import normalize_path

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
    - 持久化存储（内嵌播放列表 + 全局兜底文件）
    """
    
    def __init__(self, data_dir: str = "data/bookmarks"):
        """初始化
        
        Args:
            data_dir: 全局兜底数据存储目录
        """
        self._data_dir = data_dir
        self._bookmarks: dict[str, list[Bookmark]] = {}  # file_path -> bookmarks（全局兜底）
        self._sigs: dict[str, tuple] = {}                # file_path -> (size, mtime)（文件签名）
        self._categories: list[str] = ["default", "学习笔记", "精彩片段", "待回看"]
        
        # 归一化/签名/文件名索引（惰性重建）
        self._norm_index: dict[str, str] = {}
        self._sig_index: dict[tuple, list[str]] = {}
        self._base_index: dict[str, list[str]] = {}
        self._index_dirty = True
        
        # 确保目录存在
        os.makedirs(self._data_dir, exist_ok=True)
        
        # 加载数据
        self._load_all()
        self._load_categories()
    
    # ---------- 路径/签名索引 ----------
    
    @staticmethod
    def _norm(path: str) -> str:
        return normalize_path(path)
    
    @staticmethod
    def _file_signature(path: str):
        """文件签名 (size, mtime)，文件不存在返回 None"""
        try:
            st = os.stat(path)
            return (st.st_size, st.st_mtime)
        except (OSError, TypeError):
            return None
    
    def _sig_of(self, path: str):
        """获取路径的文件签名：实时计算优先，否则用已存储签名"""
        sig = self._file_signature(path)
        if sig:
            self._sigs[path] = sig
        return sig if sig else self._sigs.get(path)
    
    def _ensure_indexes(self):
        """需要时重建归一化/签名/文件名索引"""
        if not self._index_dirty:
            return
        self._index_dirty = False
        self._norm_index = {}
        self._sig_index = {}
        self._base_index = {}
        for path in self._bookmarks:
            self._norm_index[self._norm(path)] = path
            sig = self._sig_of(path)
            if sig:
                self._sig_index.setdefault(sig, []).append(path)
            self._base_index.setdefault(Path(path).name.lower(), []).append(path)
    
    def _find_global_key(self, file_path: str):
        """在全局兜底中定位匹配该路径的 key

        级联：精确路径 → 归一化路径（大小写/分隔符）→ 文件签名 → 文件名唯一。
        签名/文件名匹配要求唯一候选，避免误配。
        """
        if file_path in self._bookmarks:
            return file_path
        
        self._ensure_indexes()
        norm = self._norm(file_path)
        hit = self._norm_index.get(norm)
        if hit is not None:
            return hit
        
        sig = self._file_signature(file_path)
        if sig:
            candidates = self._sig_index.get(sig)
            if candidates and len(candidates) == 1:
                return candidates[0]
        
        base = Path(file_path).name.lower()
        candidates = self._base_index.get(base)
        if candidates:
            if len(candidates) > 1 and sig:
                # 同文件名多候选：用签名消歧
                matched = [p for p in candidates if self._file_signature(p) == sig]
                if len(matched) == 1:
                    return matched[0]
            if len(candidates) == 1:
                return candidates[0]
        return None
    
    # ---------- 播放列表关联 ----------
    
    @staticmethod
    def _playlist_manager():
        """延迟获取播放列表管理器（避免模块级循环依赖）"""
        from core.playlist import get_playlist_manager
        return get_playlist_manager()
    
    def _embedded_bookmarks(self, file_path: str):
        """当前播放列表中该视频的内嵌书签；不在列表中返回 None"""
        item = self._playlist_manager().find_item(file_path)
        if item is None:
            return None
        bookmarks = [self._parse_bookmark(d) for d in (item.bookmarks or [])]
        bookmarks.sort(key=lambda b: b.position_ms)
        return bookmarks
    
    def _ensure_embedded_synced(self, file_path: str):
        """内嵌为空时，把全局兜底书签迁入内嵌（写前迁移，避免覆盖丢失）"""
        item = self._playlist_manager().find_item(file_path)
        if item is None:
            return
        if not item.bookmarks:
            key = self._find_global_key(file_path)
            if key is not None and self._bookmarks.get(key):
                item.bookmarks = [asdict(b) for b in self._bookmarks[key]]
                try:
                    self._playlist_manager().save()
                except Exception as e:
                    _log.error("保存播放列表失败: %s", e)
    
    def _mirror_global_from_embedded(self, file_path: str):
        """把内嵌书签全量镜像到全局兜底并持久化"""
        item = self._playlist_manager().find_item(file_path)
        if item is None:
            return
        self._bookmarks[file_path] = [self._parse_bookmark(d) for d in item.bookmarks]
        self._bookmarks[file_path].sort(key=lambda b: b.position_ms)
        sig = self._file_signature(file_path)
        if sig:
            self._sigs[file_path] = sig
        self._index_dirty = True
        self._save_file(file_path)
    
    def on_playlist_loaded(self, items) -> int:
        """播放列表加载后调用：迁移兜底书签进内嵌并合并分类
        
        Args:
            items: 播放列表条目列表（PlaylistItem）
            
        Returns:
            发生迁移的条目数
        """
        migrated = 0
        new_categories = False
        
        for item in items:
            if not item.bookmarks:
                key = self._find_global_key(item.file_path)
                if key is not None:
                    global_bms = self._bookmarks.get(key)
                    if global_bms:
                        item.bookmarks = [asdict(b) for b in global_bms]
                        migrated += 1
                        _log.info("书签重链接: %s <- %s (%d 条)", item.file_path, key, len(global_bms))
            for d in (item.bookmarks or []):
                cat = d.get("category")
                if cat and cat not in self._categories:
                    self._categories.append(cat)
                    new_categories = True
        
        if new_categories:
            self._save_categories()
        return migrated
    
    # ---------- 书签 CRUD ----------
    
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
        
        item = self._playlist_manager().find_item(file_path)
        if item is not None:
            # 内嵌增量追加（先迁移兜底书签，避免覆盖）
            if not item.bookmarks:
                key = self._find_global_key(file_path)
                if key is not None and self._bookmarks.get(key):
                    item.bookmarks = [asdict(b) for b in self._bookmarks[key]]
            item.bookmarks.append(asdict(bookmark))
            item.bookmarks.sort(key=lambda d: d.get("position_ms", 0))
            try:
                self._playlist_manager().save()
            except Exception as e:
                _log.error("保存播放列表失败: %s", e)
            # 全局镜像保持与内嵌一致
            self._mirror_global_from_embedded(file_path)
        else:
            # 不在列表：只写全局兜底
            if file_path not in self._bookmarks:
                self._bookmarks[file_path] = []
            self._bookmarks[file_path].append(bookmark)
            self._bookmarks[file_path].sort(key=lambda b: b.position_ms)
            sig = self._file_signature(file_path)
            if sig:
                self._sigs[file_path] = sig
            self._index_dirty = True
            self._save_file(file_path)
        
        return bookmark
    
    def remove_bookmark(self, file_path: str, index: int) -> bool:
        """删除书签
        
        Args:
            file_path: 视频文件路径
            index: 书签索引（相对 get_bookmarks 返回的列表）
            
        Returns:
            是否删除成功
        """
        item = self._playlist_manager().find_item(file_path)
        
        if item is not None and item.bookmarks:
            # 内嵌为准：从内嵌删除并镜像全局
            if 0 <= index < len(item.bookmarks):
                item.bookmarks.pop(index)
                try:
                    self._playlist_manager().save()
                except Exception as e:
                    _log.error("保存播放列表失败: %s", e)
                self._mirror_global_from_embedded(file_path)
                return True
            return False
        else:
            # 不在列表 / 内嵌为空：走全局兜底
            key = self._find_global_key(file_path)
            bookmarks = self._bookmarks.get(key, []) if key else []
            if 0 <= index < len(bookmarks):
                bookmarks.pop(index)
                self._index_dirty = True
                self._save_file(key)
                return True
            return False
    
    def get_bookmarks(self, file_path: str, category: str = None) -> list[Bookmark]:
        """获取书签列表（内嵌优先，空则回退全局兜底）
        
        Args:
            file_path: 视频文件路径
            category: 分类过滤（None 表示全部）
            
        Returns:
            书签列表
        """
        embedded = self._embedded_bookmarks(file_path)
        if embedded:
            bookmarks = embedded
        else:
            key = self._find_global_key(file_path)
            bookmarks = self._bookmarks.get(key, []) if key else []
        
        if category:
            return [b for b in bookmarks if b.category == category]
        
        return bookmarks
    
    # ---------- 分类 ----------
    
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
            cat_path = Path(self._data_dir) / "_categories.json"
            atomic_write_text(cat_path, json.dumps(
                self._categories, ensure_ascii=False, indent=2))
        except Exception as e:
            _log.error("保存分类失败: %s", e)
    
    def _load_categories(self):
        """从独立文件加载分类"""
        try:
            cat_path = Path(self._data_dir) / "_categories.json"
            if cat_path.exists():
                with open(cat_path, 'r', encoding='utf-8') as f:
                    cats = json.load(f)
                    for c in cats:
                        if c not in self._categories:
                            self._categories.append(c)
        except Exception as e:
            _log.debug("加载分类文件失败: %s", e)
    
    # ---------- 工具 ----------
    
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
        if isinstance(b, Bookmark):
            return b
        clean = {k: v for k, v in b.items() if k in _BOOKMARK_FIELDS}
        return Bookmark(**clean)
    
    def _save_file(self, video_path: str):
        """保存书签到文件（原子写）"""
        file_path = self._get_file_path(video_path)
        bookmarks = self._bookmarks.get(video_path, [])
        
        sig = self._sigs.get(video_path)
        data = {
            "video_path": video_path,
            "file_sig": list(sig) if sig else None,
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
            
            sig = data.get("file_sig")
            if sig and len(sig) == 2:
                self._sigs[video_path] = tuple(sig)
            else:
                # 旧文件无签名：若文件仍在则实时补算
                cur = self._file_signature(video_path)
                if cur:
                    self._sigs[video_path] = cur
            self._index_dirty = True
            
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
                        
                        sig = data.get("file_sig")
                        if sig and len(sig) == 2:
                            self._sigs[video_path] = tuple(sig)
                        else:
                            cur = self._file_signature(video_path)
                            if cur:
                                self._sigs[video_path] = cur
                        self._index_dirty = True
                except Exception as e:
                    _log.error("加载文件失败 %s: %s", file_path, e)
        except Exception as e:
            _log.error("加载目录失败: %s", e)


_bookmark_manager: BookmarkManager | None = None
_bookmark_manager_lock = threading.Lock()


def get_bookmark_manager() -> BookmarkManager:
    """获取全局书签管理器实例（线程安全）"""
    global _bookmark_manager
    with _bookmark_manager_lock:
        if _bookmark_manager is None:
            _bookmark_manager = BookmarkManager()
        return _bookmark_manager
