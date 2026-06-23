"""截图插件"""

import os
from datetime import datetime

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType


class Plugin(PluginBase):
    """截图插件"""
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="screenshot",
            version="1.0.0",
            author="VideoPlayerPro",
            description="视频截图功能",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        
        act = api.add_menu_item("tools", "截图", self._take_screenshot)
        self.register_action(act)
        
        return True
    
    def on_unload(self):
        pass
    
    def _take_screenshot(self):
        """执行截图"""
        config = self._api.get_plugin_config("screenshot")
        save_dir = config.get("save_directory", "./screenshots")
        fmt = config.get("format", "png")
        
        os.makedirs(save_dir, exist_ok=True)
        
        media = self._api.get_current_media()
        title = os.path.splitext(os.path.basename(media))[0] if media else "unknown"
        # 加毫秒避免同秒多次截图互相覆盖
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        filename = f"{title}_{timestamp}.{fmt}"
        
        filepath = os.path.join(save_dir, filename)
        
        if self._api.capture_frame(filepath):
            self._api.show_notification(f"截图已保存: {filename}")
        else:
            self._api.show_notification("截图失败")
