"""系统时间显示插件 - 在视频上方显示系统时间"""

import time
from PyQt6.QtCore import QTimer

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI


class Plugin(PluginBase):
    """系统时间显示插件"""
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="system_time",
            version="1.0.0",
            author = "VideoPlayerPro",
            description="在视频上方显示系统时间",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用"""
        self._api = api
        self._enabled = True
        self._overlay_id = None
        
        # 注册 OSD 覆盖层（设置对话框自动发现）
        self._api.register_osd_overlay("system_time", {
            "x": 100, "y": 30,
            "font_size": 18,
            "text_color": "#FFFFFF",
        })
        
        # 启动定时器，每秒更新一次时间
        self._timer = QTimer()
        self._timer.timeout.connect(self._update_time)
        self._timer.start(1000)
        
        # 立即更新一次
        self._update_time()
        
        print("[SystemTime] 插件已加载")
        return True
    
    def on_unload(self):
        """插件卸载时调用"""
        self._enabled = False
        if hasattr(self, '_timer'):
            self._timer.stop()
        
        # 移除 OSD
        if self._overlay_id is not None:
            self._api.remove_ass_osd(self._overlay_id)
        
        print("[SystemTime] 插件已卸载")
    
    def on_enable(self):
        """插件启用时调用"""
        self._enabled = True
        if hasattr(self, '_timer'):
            self._timer.start(1000)
        self._update_time()
    
    def on_disable(self):
        """插件禁用时调用"""
        self._enabled = False
        if hasattr(self, '_timer'):
            self._timer.stop()
        # 移除 OSD
        if self._overlay_id is not None:
            self._api.remove_ass_osd(self._overlay_id)
            self._overlay_id = None
    
    def _update_time(self):
        """更新时间显示"""
        if not self._enabled:
            return
        
        try:
            current_time = time.strftime("%H:%M:%S")
            text = f"🕒 {current_time}"
            
            # 从配置读取样式（plugin专属 > 全局 osd.style > default）
            x = self._api.get_osd_overlay_config("system_time", "x", 100)
            y = self._api.get_osd_overlay_config("system_time", "y", 30)
            font_size = self._api.get_osd_overlay_config("system_time", "font_size", 18)
            color = self._api.get_osd_overlay_config("system_time", "text_color", "#FFFFFF")
            bold = self._api.get_osd_overlay_config("system_time", "bold", True)
            
            if self._overlay_id is not None:
                self._api.update_ass_osd(self._overlay_id, text)
            else:
                self._overlay_id = self._api.show_ass_osd(
                    text=text,
                    x=x, y=y,
                    font_size=font_size,
                    color=color,
                    bold=bold,
                    duration=0
                )
        except Exception as e:
            print(f"[SystemTime] 更新时间失败: {e}")
