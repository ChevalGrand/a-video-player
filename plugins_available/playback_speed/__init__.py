"""播放速度控制插件"""

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType


class Plugin(PluginBase):
    """播放速度控制插件"""
    
    SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="playback_speed",
            version="1.0.0",
            author="VideoPlayerPro",
            description="播放速度控制插件",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        
        api.add_menu_item("tools/speed", "0.5x", lambda: self._set_speed(0.5))
        api.add_menu_item("tools/speed", "0.75x", lambda: self._set_speed(0.75))
        api.add_menu_item("tools/speed", "1.0x (正常)", lambda: self._set_speed(1.0))
        api.add_menu_item("tools/speed", "1.25x", lambda: self._set_speed(1.25))
        api.add_menu_item("tools/speed", "1.5x", lambda: self._set_speed(1.5))
        api.add_menu_item("tools/speed", "2.0x", lambda: self._set_speed(2.0))
        api.add_menu_item("tools/speed", "3.0x", lambda: self._set_speed(3.0))
        
        api.subscribe(EventType.KEY_PRESSED, self._on_key)
        
        return True
    
    def on_unload(self):
        pass
    
    def _set_speed(self, speed: float):
        """设置播放速度"""
        self._api.set_speed(speed)
        self._api.show_notification(f"播放速度: {speed}x")
    
    def _on_key(self, event):
        """处理按键事件"""
        from PyQt6.QtCore import Qt
        key = event.data.get("key")
        
        if key == Qt.Key.Key_BracketRight:
            current = self._api.get_speed()
            for speed in self.SPEEDS:
                if speed > current:
                    self._set_speed(speed)
                    break
        elif key == Qt.Key.Key_BracketLeft:
            current = self._api.get_speed()
            for speed in reversed(self.SPEEDS):
                if speed < current:
                    self._set_speed(speed)
                    break
        elif key == Qt.Key.Key_Backslash:
            self._set_speed(1.0)
