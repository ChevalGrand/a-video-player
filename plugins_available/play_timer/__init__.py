"""播放计时器插件 - 记录视频播放时间"""

import os
import sys
import json
import time
import logging
from pathlib import Path
from datetime import datetime
from PyQt6.QtCore import QTimer

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType

_log = logging.getLogger("plugin.play_timer")


def _get_base_dir() -> Path:
    """获取应用根目录（frozen 与开发模式兼容）"""
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[2]


class Plugin(PluginBase):
    """播放计时器插件
    
    计时使用 time.monotonic() 避免 NTP 校时/系统时间调整影响。
    总时长采用显式结算语义：_settle() 把 _elapsed_ms 并入 _total_duration_ms。
    """
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="play_timer",
            version="1.1.0",
            author="VideoPlayerPro",
            description="播放计时器 - 记录视频播放时间",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用"""
        self._api = api
        
        # 注册 OSD 覆盖层（设置对话框自动发现）
        self._api.register_osd_overlay("play_timer", {
            "anchor": "top-left", "offset_x": 100, "offset_y": 56,
            "font_size_px": 18,
            "text_color": "#FFFFFF",
        })
        self.register_overlay("play_timer")
        
        # 计时器状态
        self._is_timing = False
        self._user_paused = True  # 用户未主动开始或已手动暂停
        self._last_toggle = 0.0   # 防抖：上次切换时间（monotonic）
        self._start_time = 0.0    # 本次计时起点（monotonic）
        self._elapsed_ms = 0      # 当前会话未结算的累计（毫秒）
        
        # ASS OSD overlay ID
        self._overlay_id = None
        
        # 当前会话
        self._session_id = datetime.now().strftime("session_%Y%m%d_%H%M%S_%f")
        self._session_videos = []
        
        # 数据目录（绝对路径，不依赖 CWD）
        self._data_dir = str(_get_base_dir() / "data" / "play_timer")
        os.makedirs(self._data_dir, exist_ok=True)
        
        # 加载历史数据
        self._total_duration_ms = 0
        self._load_history()
        
        # 显示定时器（每秒更新）
        self._display_timer = QTimer()
        self._display_timer.timeout.connect(self._update_display)
        self._display_timer.start(1000)
        self.register_timer(self._display_timer)
        
        # 订阅事件
        self._api.subscribe(EventType.STATE_CHANGED, self._on_state_changed)
        self.register_event(EventType.STATE_CHANGED, self._on_state_changed)
        self._api.subscribe(EventType.MEDIA_OPENED, self._on_media_opened)
        self.register_event(EventType.MEDIA_OPENED, self._on_media_opened)
        self._api.subscribe(EventType.STOP, self._on_stop)
        self.register_event(EventType.STOP, self._on_stop)
        self._api.subscribe(EventType.CUSTOM, self._on_custom_event)
        self.register_event(EventType.CUSTOM, self._on_custom_event)

        # OSD 样式变化（设置页保存 / 主题切换）：立刻重画，不等 1s 定时刷新
        self._api.subscribe(EventType.OSD_STYLE_CHANGED, self._on_osd_style_changed)
        self.register_event(EventType.OSD_STYLE_CHANGED, self._on_osd_style_changed)
        
        _log.info("plugin loaded")
        return True
    
    def on_unload(self):
        """插件卸载时调用"""
        # 停止计时并结算
        if self._is_timing:
            self._pause_timing()
        # 结算并持久化总时长
        self._settle()
        self._save_total()
        
        # 移除 OSD（基类对登记的 None 跳过；动态 id 在此清理）
        if self._overlay_id is not None:
            try:
                self._api.remove_ass_osd(self._overlay_id)
            except Exception:
                pass
            self._overlay_id = None
    
    def on_enable(self):
        """插件启用时调用"""
        if hasattr(self, '_display_timer'):
            self._display_timer.start(1000)
        self._update_display()
    
    def on_disable(self):
        """插件禁用时调用"""
        if self._is_timing:
            self._pause_timing()
        if hasattr(self, '_display_timer'):
            self._display_timer.stop()
        # 移除 OSD
        if self._overlay_id is not None:
            try:
                self._api.remove_ass_osd(self._overlay_id)
            except Exception:
                pass
            self._overlay_id = None
    
    # === 事件处理 ===
    
    def _on_state_changed(self, event):
        """播放状态变化"""
        state = event.data.get("state")
        
        if state is None:
            return
        
        state_name = state.name if hasattr(state, 'name') else str(state)
        
        if state_name == 'PLAYING':
            if not self._user_paused:
                self._start_timing()
        elif state_name == 'PAUSED':
            self._pause_timing()
        elif state_name == 'STOPPED':
            self._reset_timing()
        elif state_name == 'ENDED':
            # 视频结束，检查是否还有下一个
            if not self._has_next_video():
                self._pause_timing()
    
    def _on_media_opened(self, event):
        """媒体打开 — 显示计时器但不自动开始"""
        file_path = event.data.get("path", "")
        if file_path and file_path not in self._session_videos:
            self._session_videos.append(file_path)
        self._update_display()
    
    def _on_stop(self, event):
        """停止事件"""
        self._reset_timing()
    
    # === 计时控制（使用 monotonic 时钟） ===
    
    def _start_timing(self):
        """开始/继续计时"""
        if not self._is_timing:
            self._is_timing = True
            self._start_time = time.monotonic()
            self._update_display()
            _log.debug("开始计时")
    
    def _pause_timing(self):
        """暂停计时"""
        if self._is_timing:
            self._is_timing = False
            elapsed = int((time.monotonic() - self._start_time) * 1000)
            self._elapsed_ms += elapsed
            _log.debug("暂停计时，累计: %s", self._format_time(self._elapsed_ms))
            # 保存进度
            self._save_session()
    
    def _settle(self):
        """结算：把 _elapsed_ms 并入 _total_duration_ms，清零 _elapsed_ms
        
        确保 total.json 永远等于 _total_duration_ms，
        _elapsed_ms 永远是"未结算的当前会话"，无歧义。
        """
        if self._elapsed_ms > 0:
            self._total_duration_ms += self._elapsed_ms
            self._elapsed_ms = 0
    
    def _reset_timing(self):
        """重置计时器"""
        was_timing = self._is_timing
        self._is_timing = False
        
        # 结算当前会话到总时长
        if was_timing:
            elapsed = int((time.monotonic() - self._start_time) * 1000)
            self._elapsed_ms += elapsed
        if self._elapsed_ms > 0:
            self._save_session()
            self._settle()
            self._save_total()
        
        # 重置会话
        self._start_time = 0.0
        self._session_id = datetime.now().strftime("session_%Y%m%d_%H%M%S_%f")
        self._session_videos = []
        
        _log.debug("重置计时器")
        self._update_display()
    
    # === 辅助方法 ===
    
    def _has_next_video(self) -> bool:
        """检查是否有下一个视频"""
        try:
            playlist = self._api.get_playlist()
            current = self._api.get_current_media()
            if current and current in playlist:
                idx = playlist.index(current)
                return idx < len(playlist) - 1
        except Exception as e:
            _log.warning("has_next_video: %s", e)
        return False
    
    def _get_elapsed_ms(self) -> int:
        """获取累计时间（毫秒）"""
        if self._is_timing:
            elapsed = int((time.monotonic() - self._start_time) * 1000)
            return self._elapsed_ms + elapsed
        return self._elapsed_ms
    
    def _format_time(self, ms: int) -> str:
        """格式化时间"""
        if ms < 0:
            ms = 0
        seconds = ms // 1000
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
    
    # === 显示 ===
    
    def _update_display(self):
        """更新显示"""
        # 无媒体时不显示 OSD，避免常驻"⏱ 00:00"
        if not self._api.get_current_media():
            if self._overlay_id is not None:
                try:
                    self._api.remove_ass_osd(self._overlay_id)
                except Exception:
                    pass
                self._overlay_id = None
            return
        
        elapsed = self._get_elapsed_ms()
        text = f"⏱ {self._format_time(elapsed)}"
        
        # 位置/字号/颜色都走锚点语义：缩放窗口时位置不跑偏，改样式能即时生效
        place = self._api.get_osd_overlay_placement("play_timer")
        offset = (place["offset_x"], place["offset_y"])
        if self._overlay_id is not None:
            self._api.update_ass_osd(self._overlay_id, text,
                                     anchor=place["anchor"], offset=offset,
                                     font_size_px=place["font_size_px"],
                                     color=place["color"],
                                     bold=place["bold"],
                                     bg_color=place.get("background_color"))
        else:
            self._overlay_id = self._api.show_ass_osd(
                text=text,
                anchor=place["anchor"], offset=offset,
                font_size_px=place["font_size_px"],
                color=place["color"],
                bold=place["bold"],
                duration=0,
            )
    

    def _on_osd_style_changed(self, event):
        """全局 OSD 样式变化：立即重算位置/字号/颜色并重画"""
        self._update_display()
    def _on_custom_event(self, event):
        """接收快捷键触发的自定义事件"""
        action = event.data.get("action", "")
        if action == "play_timer_toggle":
            self._toggle_timer()
        elif action == "play_timer_reset":
            self._reset_timer()
    
    def _toggle_timer(self):
        """切换计时器暂停/继续"""
        now = time.monotonic()
        if now - self._last_toggle < 0.5:
            return
        self._last_toggle = now
        if self._is_timing:
            self._pause_timing()
            self._user_paused = True
            status = "暂停"
        else:
            self._start_timing()
            self._user_paused = False
            status = "继续"
        self._api.show_osd(f"⏱ 计时{status}", duration=2000)
    
    def _reset_timer(self):
        """快捷键触发的重置（不清零总时长，只重置当前会话）"""
        was_timing = self._is_timing
        if was_timing:
            self._pause_timing()
        self._elapsed_ms = 0
        if was_timing:
            self._start_timing()
        self._update_display()
        self._api.show_osd("⏱ 计时清零", duration=2000)
    
    # === 数据持久化（原子写） ===
    
    def _save_session(self):
        """保存当前会话"""
        try:
            session_data = {
                "id": self._session_id,
                "start_time": datetime.now().isoformat(),
                "duration_ms": self._elapsed_ms,
                "videos": self._session_videos.copy()
            }
            
            filename = f"{self._session_id}.json"
            filepath = os.path.join(self._data_dir, filename)
            
            from core.utils import atomic_write_text
            content = json.dumps(session_data, ensure_ascii=False, indent=2)
            atomic_write_text(filepath, content)
        except Exception as e:
            _log.error("保存会话失败: %s", e)
    
    def _load_history(self):
        """加载历史数据"""
        try:
            total_file = os.path.join(self._data_dir, "total.json")
            if os.path.exists(total_file):
                with open(total_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._total_duration_ms = data.get("total_duration_ms", 0)
        except Exception as e:
            _log.error("加载历史数据失败: %s", e)
        # 清理旧会话文件，只保留最近 20 个（D14）
        self._cleanup_session_files(max_keep=20)
    
    def _cleanup_session_files(self, max_keep: int = 20):
        """清理会话文件，只保留最近 N 个"""
        try:
            from pathlib import Path
            session_files = [
                p for p in Path(self._data_dir).glob("session_*.json")
            ]
            if len(session_files) <= max_keep:
                return
            # 按修改时间排序，删除最旧的
            session_files.sort(key=lambda p: p.stat().st_mtime)
            for p in session_files[:-max_keep]:
                try:
                    p.unlink()
                except Exception:
                    pass
        except Exception as e:
            _log.debug("清理会话文件失败: %s", e)
    
    def _save_total(self):
        """保存总时长（原子写）"""
        try:
            total_file = os.path.join(self._data_dir, "total.json")
            data = {
                "total_duration_ms": self._total_duration_ms,
                "last_update": datetime.now().isoformat()
            }
            from core.utils import atomic_write_text
            content = json.dumps(data, ensure_ascii=False, indent=2)
            atomic_write_text(total_file, content)
        except Exception as e:
            _log.error("保存总时长失败: %s", e)
