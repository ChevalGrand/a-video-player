"""播放速度控制插件"""

import logging
from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI


_log = logging.getLogger("plugin.playback_speed")


class Plugin(PluginBase):
    """播放速度控制插件
    
    使用 add_shortcut 统一注册快捷键，避免与 segment_player 的 [ ] 冲突。
    默认键：, (减速) / . (加速) / / (重置)
    """
    
    SPEEDS = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="playback_speed",
            version="1.1.0",
            author="VideoPlayerPro",
            description="播放速度控制插件",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        
        # 菜单（覆盖 SPEEDS 全部档位）
        for speed in self.SPEEDS:
            label = f"{speed}x" + (" (正常)" if speed == 1.0 else "")
            act = api.add_menu_item("tools/speed", label, lambda s=speed: self._set_speed(s))
            self.register_action(act)
        
        # 快捷键：统一通过 add_shortcut 注册，由 main_window 集中分发去重
        api.add_shortcut("speed_down", ",", "speed_down",
                         lambda: self._speed_down(), "减速")
        self.register_shortcut("speed_down")
        
        api.add_shortcut("speed_up", ".", "speed_up",
                         lambda: self._speed_up(), "加速")
        self.register_shortcut("speed_up")
        
        api.add_shortcut("speed_reset", "/", "speed_reset",
                         lambda: self._set_speed(1.0), "恢复正常速度")
        self.register_shortcut("speed_reset")
        
        _log.info("plugin loaded")
        return True
    
    def on_unload(self):
        pass
    
    def _set_speed(self, speed: float):
        """设置播放速度"""
        self._api.set_speed(speed)
        self._api.show_notification(f"播放速度: {speed}x")
    
    def _speed_up(self):
        """加速到下一档"""
        current = self._api.get_speed()
        for speed in self.SPEEDS:
            if speed > current:
                self._set_speed(speed)
                return
        self._api.show_notification("已是最快速度")
    
    def _speed_down(self):
        """减速到下一档"""
        current = self._api.get_speed()
        for speed in reversed(self.SPEEDS):
            if speed < current:
                self._set_speed(speed)
                return
        self._api.show_notification("已是最慢速度")
