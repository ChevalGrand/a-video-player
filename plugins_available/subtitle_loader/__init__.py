"""字幕加载插件"""

import os
from pathlib import Path

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType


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
        
        api.add_menu_item("tools", "加载字幕", self._load_subtitle)
        
        api.subscribe(EventType.MEDIA_OPENED, self._on_media_opened)
        
        return True
    
    def on_unload(self):
        pass
    
    def _on_media_opened(self, event):
        """媒体打开时自动查找字幕"""
        file_path = event.data.get("path", "")
        if not file_path:
            return
        
        video_dir = Path(file_path).parent
        video_stem = Path(file_path).stem
        
        # 查找同名字幕
        for sub_file in video_dir.iterdir():
            if sub_file.suffix.lower() in self.SUBTITLE_EXTENSIONS:
                if sub_file.stem.startswith(video_stem):
                    self._api.show_notification(f"找到字幕: {sub_file.name}")
                    break
    
    def _load_subtitle(self):
        """手动加载字幕"""
        from PyQt6.QtWidgets import QFileDialog
        
        file, _ = QFileDialog.getOpenFileName(
            None,
            "选择字幕文件",
            "",
            "字幕文件 (*.srt *.ass *.ssa *.sub *.vtt);;所有文件 (*)"
        )
        
        if file:
            self._api.show_notification(f"字幕已加载: {os.path.basename(file)}")
