"""字幕加载插件"""

import os
import logging
from pathlib import Path

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType

_log = logging.getLogger("plugin.subtitle_loader")


class Plugin(PluginBase):
    """字幕加载插件"""
    
    SUBTITLE_EXTENSIONS = {".srt", ".ass", ".ssa", ".sub", ".vtt"}
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="subtitle_loader",
            version="1.0.0",
            author="VideoPlayerPro",
            description="字幕加载插件",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        
        act = api.add_menu_item("tools", "加载字幕", self._load_subtitle)
        self.register_action(act)
        
        api.subscribe(EventType.MEDIA_OPENED, self._on_media_opened)
        self.register_event(EventType.MEDIA_OPENED, self._on_media_opened)
        
        return True
    
    def on_unload(self):
        pass
    
    def _find_subtitle(self, file_path: str):
        """查找同名字幕
        
        优先精确同名（video.srt），其次语言后缀（video.zh.srt），
        避免 video2.srt / video_comment.srt 的前缀误匹配。
        返回 Path 或 None。
        """
        try:
            video_dir = Path(file_path).parent
            video_stem = Path(file_path).stem
            
            exact = []
            lang_suffix = []
            for sub_file in video_dir.iterdir():
                if not sub_file.is_file():
                    continue
                if sub_file.suffix.lower() not in self.SUBTITLE_EXTENSIONS:
                    continue
                stem = sub_file.stem
                # 精确同名：video.srt（stem == video_stem）
                if stem == video_stem:
                    exact.append(sub_file)
                # 语言后缀：video.zh.srt（stem 以 video_stem + "." 开头）
                elif stem.startswith(video_stem + "."):
                    lang_suffix.append(sub_file)
            
            if exact:
                return exact[0]
            if lang_suffix:
                # 按名称排序，取第一个
                lang_suffix.sort(key=lambda p: p.name)
                return lang_suffix[0]
        except Exception as e:
            _log.warning("find subtitle failed: %s", e)
        return None
    
    def _on_media_opened(self, event):
        """媒体打开时自动查找并加载字幕"""
        file_path = event.data.get("path", "")
        if not file_path:
            return
        
        sub_file = self._find_subtitle(file_path)
        if sub_file:
            if self._api.load_external_subtitle(str(sub_file)):
                self._api.show_notification(f"已加载字幕: {sub_file.name}")
    
    def _load_subtitle(self):
        """手动加载字幕"""
        from PyQt6.QtWidgets import QFileDialog
        
        # 尝试用主窗口作 parent（通过 API 暴露的窗口）
        parent = None
        try:
            parent = self._api._window  # noqa: 兼容现有 API
        except Exception:
            pass
        
        file, _ = QFileDialog.getOpenFileName(
            parent,
            "选择字幕文件",
            "",
            "字幕文件 (*.srt *.ass *.ssa *.sub *.vtt);;所有文件 (*)"
        )
        
        if file:
            if self._api.load_external_subtitle(file):
                self._api.show_notification(f"已加载字幕: {os.path.basename(file)}")
            else:
                self._api.show_notification("字幕加载失败")
