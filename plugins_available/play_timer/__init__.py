"""播放计时器插件 - 记录视频播放时间"""

import os
import json
import time
from datetime import datetime
from PyQt6.QtCore import QTimer

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType


class Plugin(PluginBase):
    """播放计时器插件"""
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="play_timer",
            version="1.0.0",
            author="VideoPlayerPro",
            description="播放计时器 - 记录视频播放时间",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用"""
        self._api = api
        self._enabled = True
        
        # 注册 OSD 覆盖层（设置对话框自动发现）
        self._api.register_osd_overlay("play_timer", {
            "x": 100, "y": 56,
            "font_size": 18,
            "text_color": "#FFFFFF",
        })
        
        # 计时器状态
        self._is_timing = False
        self._user_paused = True  # 用户未主动开始或已手动暂停
        self._start_time = 0
        self._elapsed_ms = 0
        
        # ASS OSD overlay ID
        self._overlay_id = None
        
        # 当前会话
        self._session_id = datetime.now().strftime("session_%Y%m%d_%H%M%S")
        self._session_videos = []
        
        # 数据目录
        self._data_dir = "data/play_timer"
        os.makedirs(self._data_dir, exist_ok=True)
        
        # 加载历史数据
        self._total_duration_ms = 0
        self._load_history()
        
        # 显示定时器（每秒更新）
        self._display_timer = QTimer()
        self._display_timer.timeout.connect(self._update_display)
        
        # 订阅事件
        self._api.subscribe(EventType.STATE_CHANGED, self._on_state_changed)
        self._api.subscribe(EventType.MEDIA_OPENED, self._on_media_opened)
        self._api.subscribe(EventType.STOP, self._on_stop)
        self._api.subscribe(EventType.KEY_PRESSED, self._on_key_pressed)
        
        print("[PlayTimer] 插件已加载")
        return True
    
    def on_unload(self):
        """插件卸载时调用"""
        self._enabled = False
        
        # 停止计时
        if self._is_timing:
            self._pause_timing()
        
        # 保存数据
        self._save_session()
        
        # 停止显示
        if hasattr(self, '_display_timer'):
            self._display_timer.stop()
        
        # 移除 OSD
        if self._overlay_id is not None:
            self._api.remove_ass_osd(self._overlay_id)
        
        print("[PlayTimer] 插件已卸载")
    
    def on_enable(self):
        """插件启用时调用"""
        self._enabled = True
    
    def on_disable(self):
        """插件禁用时调用"""
        self._enabled = False
        if self._is_timing:
            self._pause_timing()
        self._display_timer.stop()
    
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
    
    # === 计时控制 ===
    
    def _start_timing(self):
        """开始/继续计时"""
        if not self._enabled:
            return
        
        if not self._is_timing:
            self._is_timing = True
            self._start_time = time.time()
            self._display_timer.start(1000)
            self._update_display()
            print(f"[PlayTimer] 开始计时")
    
    def _pause_timing(self):
        """暂停计时"""
        if self._is_timing:
            self._is_timing = False
            elapsed = int((time.time() - self._start_time) * 1000)
            self._elapsed_ms += elapsed
            self._display_timer.stop()
            print(f"[PlayTimer] 暂停计时，累计: {self._format_time(self._elapsed_ms)}")
            
            # 保存进度
            self._save_session()
    
    def _reset_timing(self):
        """重置计时器"""
        was_timing = self._is_timing
        self._is_timing = False
        self._display_timer.stop()
        
        # 保存当前会话
        if self._elapsed_ms > 0 or was_timing:
            if was_timing:
                elapsed = int((time.time() - self._start_time) * 1000)
                self._elapsed_ms += elapsed
            self._save_session()
            self._total_duration_ms += self._elapsed_ms
        
        # 重置
        self._elapsed_ms = 0
        self._start_time = 0
        self._session_id = datetime.now().strftime("session_%Y%m%d_%H%M%S")
        self._session_videos = []
        
        print(f"[PlayTimer] 重置计时器")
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
        except:
            pass
        return False
    
    def _get_elapsed_ms(self) -> int:
        """获取累计时间（毫秒）"""
        if self._is_timing:
            elapsed = int((time.time() - self._start_time) * 1000)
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
        if not self._enabled:
            return
        
        elapsed = self._get_elapsed_ms()
        text = f"⏱ {self._format_time(elapsed)}"
        
        x = self._api.get_osd_overlay_config("play_timer", "x", 100)
        y = self._api.get_osd_overlay_config("play_timer", "y", 56)
        font_size = self._api.get_osd_overlay_config("play_timer", "font_size", 18)
        color = self._api.get_osd_overlay_config("play_timer", "text_color", "#FFFFFF")
        bold = self._api.get_osd_overlay_config("play_timer", "bold", True)
        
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
    
    def _on_key_pressed(self, event):
        """手动控制快捷键"""
        from PyQt6.QtCore import Qt
        key = event.data.get("key", 0)
        mods = event.data.get("modifiers", 0)
        ctrl_shift = (Qt.KeyboardModifier.ControlModifier.value | Qt.KeyboardModifier.ShiftModifier.value)
        ctrl_alt = (Qt.KeyboardModifier.ControlModifier.value | Qt.KeyboardModifier.AltModifier.value)
        
        if key == ord('T') or key == ord('t'):
            if (mods & ctrl_shift) == ctrl_shift:
                self._toggle_timer()
            elif (mods & ctrl_alt) == ctrl_alt:
                self._reset_timer()
    
    def _toggle_timer(self):
        """切换计时器暂停/继续"""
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
        """重置计时器"""
        was_timing = self._is_timing
        if was_timing:
            self._pause_timing()
        self._elapsed_ms = 0
        if was_timing:
            self._start_timing()
        self._update_display()
        self._api.show_osd("⏱ 计时清零", duration=2000)
    
    # === 数据持久化 ===
    
    def _save_session(self):
        """保存当前会话"""
        try:
            session_data = {
                "id": self._session_id,
                "start_time": datetime.now().isoformat(),
                "duration_ms": self._elapsed_ms,
                "videos": self._session_videos.copy()
            }
            
            # 保存到文件
            filename = f"{self._session_id}.json"
            filepath = os.path.join(self._data_dir, filename)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                json.dump(session_data, f, ensure_ascii=False, indent=2)
            
            # 更新总时长
            self._update_total_duration()
            
        except Exception as e:
            print(f"[PlayTimer] 保存会话失败: {e}")
    
    def _load_history(self):
        """加载历史数据"""
        try:
            total_file = os.path.join(self._data_dir, "total.json")
            if os.path.exists(total_file):
                with open(total_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self._total_duration_ms = data.get("total_duration_ms", 0)
        except Exception as e:
            print(f"[PlayTimer] 加载历史数据失败: {e}")
    
    def _update_total_duration(self):
        """更新总时长"""
        try:
            total_file = os.path.join(self._data_dir, "total.json")
            data = {
                "total_duration_ms": self._total_duration_ms + self._elapsed_ms,
                "last_update": datetime.now().isoformat()
            }
            with open(total_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[PlayTimer] 更新总时长失败: {e}")
