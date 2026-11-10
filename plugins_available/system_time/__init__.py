"""系统时间显示插件 - 在视频上方显示系统时间"""

import time
import logging
from PyQt6.QtCore import QTimer

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType

_log = logging.getLogger("plugin.system_time")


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
        self._overlay_id = None
        
        # 注册 OSD 覆盖层（设置对话框自动发现）
        self._api.register_osd_overlay("system_time", {
            "anchor": "top-left", "offset_x": 100, "offset_y": 30,
            "font_size_px": 18,
            "text_color": "#FFFFFF",
        })
        self.register_overlay("system_time")
        
        # 启动定时器，每秒更新一次时间
        self._timer = QTimer()
        self._timer.timeout.connect(self._update_time)
        self._timer.start(1000)
        self.register_timer(self._timer)
        
        # 登记 OSD（基类 unload 时自动 remove；_overlay_id 后续会变化，
        # 但卸载时由 on_unload 清空当前值，基类对 None 跳过）
        self.register_osd(self._overlay_id)

        # OSD 样式变化（设置页保存 / 主题切换）：立刻重画，不等 1s 定时刷新
        self._api.subscribe(EventType.OSD_STYLE_CHANGED, self._on_osd_style_changed)
        self.register_event(EventType.OSD_STYLE_CHANGED, self._on_osd_style_changed)
        
        # 立即更新一次
        self._update_time()
        
        _log.info("plugin loaded")
        return True
    
    def on_unload(self):
        """插件卸载时调用"""
        # 移除当前 OSD（基类对已登记的 None 跳过；动态 id 在此清理）
        if self._overlay_id is not None:
            try:
                self._api.remove_ass_osd(self._overlay_id)
            except Exception:
                pass
            self._overlay_id = None
    
    def on_enable(self):
        """插件启用时调用"""
        if hasattr(self, '_timer'):
            self._timer.start(1000)
        self._update_time()
    
    def on_disable(self):
        """插件禁用时调用"""
        if hasattr(self, '_timer'):
            self._timer.stop()
        # 移除 OSD
        if self._overlay_id is not None:
            try:
                self._api.remove_ass_osd(self._overlay_id)
            except Exception:
                pass
            self._overlay_id = None
    
    def _update_time(self):
        """更新时间显示"""
        try:
            current_time = time.strftime("%H:%M:%S")
            text = f"🕒 {current_time}"
            
            # 缓存 OSD 配置，避免每秒重读 5 次 config（C3）
            # 同时检测配置变化，样式改了运行时也能生效（D13）
            place = self._api.get_osd_overlay_placement("system_time")
            cfg = (place["anchor"], place["offset_x"], place["offset_y"],
                   place["font_size_px"], place["color"], place["bold"])
            cached = getattr(self, '_cached_osd_cfg', None)
            if cached != cfg:
                # 配置变化，重建 overlay
                if self._overlay_id is not None:
                    try:
                        self._api.remove_ass_osd(self._overlay_id)
                    except Exception:
                        pass
                    self._overlay_id = None
                self._cached_osd_cfg = cfg

            if self._overlay_id is not None:
                self._api.update_ass_osd(
                    self._overlay_id, text,
                    anchor=place["anchor"],
                    offset=(place["offset_x"], place["offset_y"]),
                    font_size_px=place["font_size_px"],
                    color=place["color"],
                    bold=place["bold"],
                    bg_color=place.get("background_color"),
                )
            else:
                self._overlay_id = self._api.show_ass_osd(
                    text=text,
                    anchor=place["anchor"],
                    offset=(place["offset_x"], place["offset_y"]),
                    font_size_px=place["font_size_px"],
                    color=place["color"],
                    bold=place["bold"],
                    duration=0,
                )
        except Exception as e:
            _log.error("update time failed: %s", e)

    def _on_osd_style_changed(self, event):
        """全局 OSD 样式变化：立即重画（不等 1s 定时刷新）"""
        self._update_time()
