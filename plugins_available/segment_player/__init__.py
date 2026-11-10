"""视频片段管理插件 - 存储和播放视频的特定片段"""

import os
import sys
import logging
from pathlib import Path
from PyQt6.QtCore import QTimer, QMetaObject, Qt, Q_ARG

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType

from .data_models import VideoSegment
from .segment_manager import SegmentManager

_log = logging.getLogger("plugin.segment_player")


def _get_base_dir() -> Path:
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parents[2]


class Plugin(PluginBase):
    """视频片段管理插件"""
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="segment_player",
            version="1.0.0",
            author="VideoPlayerPro",
            description="视频片段管理 - 存储和播放视频的特定片段",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用"""
        self._api = api
        
        # 初始化片段管理器（绝对路径，不依赖 CWD）
        self._segment_manager = SegmentManager(str(_get_base_dir() / "data" / "segments"))
        
        # 当前播放状态
        self._current_video = None
        self._current_segment = None
        self._is_playing_segments = False
        self._segment_index = -1
        
        # 片段标记状态
        self._pending_start_ms = None  # 待确认的起点
        
        # 播放模式
        self._play_mode = "continuous"  # continuous, loop, single
        self._segment_only_mode = False  # 是否仅播放片段模式
        
        # 恢复配置
        config = self._api.get_plugin_config("segment_player")
        self._segment_only_mode = config.get("segment_only_mode", False)
        
        # OSD 显示
        self._overlay_id = None
        self._show_osd = True
        
        # 延迟执行定时器
        self._deferred_timer = QTimer()
        self._deferred_timer.setSingleShot(True)
        self._deferred_timer.timeout.connect(self._deferred_start_segment_playback)
        self.register_timer(self._deferred_timer)
        
        # 注册 OSD 覆盖层
        self._api.register_osd_overlay("segment_player", {
            "anchor": "bottom-left", "offset_x": 10, "offset_y": 100,
            "font_size_px": 16,
            "text_color": "#FFFFFF",
            "bold": False,
        })
        self.register_overlay("segment_player")
        
        # 订阅事件
        self._api.subscribe(EventType.POSITION_CHANGED, self._on_position_changed)
        self.register_event(EventType.POSITION_CHANGED, self._on_position_changed)
        self._api.subscribe(EventType.MEDIA_OPENED, self._on_media_opened)
        self.register_event(EventType.MEDIA_OPENED, self._on_media_opened)
        self._api.subscribe(EventType.MEDIA_ENDED, self._on_media_ended)
        self.register_event(EventType.MEDIA_ENDED, self._on_media_ended)
        self._api.subscribe(EventType.SEEK, self._on_seek)
        self.register_event(EventType.SEEK, self._on_seek)
        self._api.subscribe(EventType.CUSTOM, self._on_custom_event)
        self.register_event(EventType.CUSTOM, self._on_custom_event)

        # OSD 样式变化（设置页保存 / 主题切换）：立即重画，不等下一次事件
        self._api.subscribe(EventType.OSD_STYLE_CHANGED, self._on_osd_style_changed)
        self.register_event(EventType.OSD_STYLE_CHANGED, self._on_osd_style_changed)
        
        # 检查当前是否已有视频打开
        current_media = self._api.get_current_media()
        if current_media:
            self._current_video = current_media
            segments = self._segment_manager.get_segments(current_media)
            if segments:
                _log.info("加载了 %d 个片段", len(segments))
                # 如果是仅播放片段模式，延迟启动
                if self._segment_only_mode:
                    self._deferred_timer.start(500)
        
        # 添加菜单项
        self._setup_menus()
        
        # 添加工具栏按钮
        self._setup_toolbar()
        
        # 添加快捷键
        self._setup_shortcuts()
        
        _log.info("plugin loaded")
        return True
    
    def on_unload(self):
        """插件卸载时调用"""
        # 停止片段播放
        self._is_playing_segments = False
        
        # 停止延迟定时器
        if hasattr(self, '_deferred_timer'):
            self._deferred_timer.stop()
        
        # 移除 OSD（动态 id 在此清理）
        if self._overlay_id is not None:
            try:
                self._api.remove_ass_osd(self._overlay_id)
            except Exception:
                pass
            self._overlay_id = None
        
        # 关闭管理器对话框（若打开）
        if hasattr(self, '_manager_dialog') and self._manager_dialog is not None:
            try:
                self._manager_dialog.close()
                self._manager_dialog.deleteLater()
            except Exception:
                pass
            self._manager_dialog = None
        
        # 菜单/工具栏/快捷键由基类通过 register_action/register_shortcut 清理
    
    def on_enable(self):
        """插件启用时调用"""
        self._update_osd()
    
    def on_disable(self):
        """插件禁用时调用"""
        self._is_playing_segments = False
        
        # 移除 OSD
        if self._overlay_id is not None:
            try:
                self._api.remove_ass_osd(self._overlay_id)
            except Exception:
                pass
            self._overlay_id = None
    
    # === 菜单和工具栏设置 ===
    
    def _setup_menus(self):
        """设置菜单"""
        # 工具菜单 - 片段管理
        act = self._api.add_menu_item("tools/segment", "片段管理器", self._open_manager)
        self.register_action(act)
        act = self._api.add_menu_item("tools/segment", "播放模式", self._toggle_play_mode)
        self.register_action(act)
        
        # 工具菜单 - 快捷操作
        act = self._api.add_menu_item("tools/segment/quick", "跳转到下一个片段", self._jump_to_next)
        self.register_action(act)
        act = self._api.add_menu_item("tools/segment/quick", "跳转到上一个片段", self._jump_to_previous)
        self.register_action(act)
        act = self._api.add_menu_item("tools/segment/quick", "停止片段播放", self._stop_segment_playback)
        self.register_action(act)
        
        # 播放菜单 - 播放模式选项（两个对立的复选框）
        self._segment_only_action = self._api.add_checkable_menu_item(
            "play", "仅播放片段", self._on_segment_only_mode,
            checked=self._segment_only_mode
        )
        self.register_action(self._segment_only_action)
        self._full_video_action = self._api.add_checkable_menu_item(
            "play", "播放完整视频", self._on_full_video_mode,
            checked=not self._segment_only_mode
        )
        self.register_action(self._full_video_action)
        
        # 右键菜单
        self._setup_context_menu()
    
    def _setup_context_menu(self):
        """设置右键菜单"""
        act = self._api.add_context_menu_item("片段", "设置为片段起点", self._set_segment_start)
        self.register_action(act)
        act = self._api.add_context_menu_item("片段", "设置为片段终点", self._set_segment_end)
        self.register_action(act)
        act = self._api.add_context_menu_item("片段", "添加当前片段（10秒）", self._add_current_segment)
        self.register_action(act)
    
    def _setup_toolbar(self):
        """设置工具栏"""
        act = self._api.add_toolbar_button("片段管理", None, self._open_manager)
        self.register_action(act)
        act = self._api.add_toolbar_button("上一个片段", None, self._jump_to_previous)
        self.register_action(act)
        act = self._api.add_toolbar_button("下一个片段", None, self._jump_to_next)
        self.register_action(act)
    
    def _setup_shortcuts(self):
        """设置快捷键"""
        # 切换片段播放模式
        self._api.add_shortcut("segment_toggle", "T", "segment_toggle", 
                              self._toggle_segment_mode, "切换片段播放模式")
        self.register_shortcut("segment_toggle")
        
        # 跳转到下一个片段
        self._api.add_shortcut("segment_next", "]", "segment_next", 
                              self._jump_to_next, "跳转到下一个片段")
        self.register_shortcut("segment_next")
        
        # 跳转到上一个片段
        self._api.add_shortcut("segment_prev", "[", "segment_prev", 
                              self._jump_to_previous, "跳转到上一个片段")
        self.register_shortcut("segment_prev")
        
        # 设置为片段起点
        self._api.add_shortcut("segment_start", "Shift+[", "segment_start", 
                              self._set_segment_start, "设置为片段起点")
        self.register_shortcut("segment_start")
        
        # 设置为片段终点
        self._api.add_shortcut("segment_end", "Shift+]", "segment_end", 
                              self._set_segment_end, "设置为片段终点")
        self.register_shortcut("segment_end")
        
        # 打开管理器
        self._api.add_shortcut("segment_manager", "Ctrl+Shift+M", "segment_manager", 
                              self._open_manager, "打开片段管理器")
        self.register_shortcut("segment_manager")
    
    # === 事件处理 ===
    
    def _on_position_changed(self, event):
        """监听播放位置变化"""
        if not self._current_video:
            return
        
        position_ms = event.data.get("position", 0)
        
        # 检查是否在片段播放模式
        if self._is_playing_segments and self._current_segment:
            # 检查是否到达片段结尾
            if position_ms >= self._current_segment.end_ms:
                self._on_segment_ended()
        
        # 更新 OSD 显示
        self._update_osd()
    
    def _on_media_opened(self, event):
        """媒体打开事件"""
        if not self._enabled:
            return
        
        file_path = event.data.get("path", "")
        if file_path:
            self._current_video = file_path
            self._current_segment = None
            self._is_playing_segments = False
            self._segment_index = -1
            self._pending_start_ms = None  # 清除待确认的起点
            
            # 加载该视频的片段
            segments = self._segment_manager.get_segments(file_path)
            if segments:
                print(f"[SegmentPlayer] 加载了 {len(segments)} 个片段")
            
            # 如果是仅播放片段模式，使用 QMetaObject.invokeMethod 确保在主线程中执行
            if self._segment_only_mode:
                if segments:
                    QMetaObject.invokeMethod(
                        self._deferred_timer, 
                        "start", 
                        Qt.ConnectionType.QueuedConnection,
                        Q_ARG(int, 500)
                    )
                else:
                    self._api.show_osd("当前视频没有片段，播放完整视频", duration=2000)
    
    def _on_media_ended(self, event):
        """媒体播放结束事件"""
        if not self._enabled:
            return
        
        # 如果正在播放片段，停止片段播放
        if self._is_playing_segments:
            self._stop_segment_playback()
    
    def _on_seek(self, event):
        """跳转事件"""
        if not self._enabled or not self._current_video:
            return
        
        position_ms = event.data.get("position", 0)
        
        # 更新当前片段
        segment = self._segment_manager.get_segment_at(self._current_video, position_ms)
        
        if segment:
            # 跳转到了片段中
            self._current_segment = segment
            if self._segment_only_mode and not self._is_playing_segments:
                self._is_playing_segments = True
        else:
            # 跳转到了片段外
            if self._segment_only_mode and self._is_playing_segments:
                # 在仅播放片段模式下，跳转到最近的片段
                nearest_segment = self._find_nearest_segment(position_ms)
                if nearest_segment:
                    self._current_segment = nearest_segment
                    self._api.seek(nearest_segment.start_ms)
                else:
                    # 没有片段，停止片段播放
                    self._stop_segment_playback()
        
        self._update_osd()
    
    def _on_custom_event(self, event):
        """接收自定义事件"""
        action = event.data.get("action", "")
        
        if action == "segment_toggle":
            self._toggle_segment_mode()
        elif action == "segment_next":
            self._jump_to_next()
        elif action == "segment_prev":
            self._jump_to_previous()
        elif action == "segment_add":
            self._add_current_segment()
        elif action == "segment_manager":
            self._open_manager()
    
    # === 片段播放控制 ===
    
    def _on_segment_ended(self):
        """片段播放结束"""
        if self._play_mode == "loop":
            # 循环播放当前片段
            if self._current_segment:
                self._api.seek(self._current_segment.start_ms)
        elif self._play_mode == "continuous":
            # 连续播放下一个片段
            next_segment = self._segment_manager.get_next_segment(
                self._current_video, self._current_segment
            )
            if next_segment:
                self._current_segment = next_segment
                self._api.seek(next_segment.start_ms)
            else:
                # 没有下一个片段，处理所有片段播放结束
                self._on_all_segments_ended()
        elif self._play_mode == "single":
            # 单个片段播放后暂停
            self._api.pause()
            self._stop_segment_playback()
    
    def _on_all_segments_ended(self):
        """所有片段播放结束"""
        # 获取播放列表配置
        auto_play_next = self._api.get_config("playlist.auto_play_next", True)
        loop_mode = self._api.get_config("playlist.loop_mode", "none")
        
        if loop_mode == "single":
            # 单曲循环：循环到第一个片段
            segments = self._segment_manager.get_segments(self._current_video)
            if segments:
                self._current_segment = segments[0]
                self._api.seek(segments[0].start_ms)
                return
        
        # 检查播放列表中是否有下一个视频
        if auto_play_next:
            playlist = self._api.get_playlist()
            current_media = self._api.get_current_media()
            if current_media in playlist:
                current_index = playlist.index(current_media)
                next_index = current_index + 1
                
                if next_index < len(playlist):
                    # 有下一个视频，播放它（使用 QMetaObject.invokeMethod 延迟到主线程执行）
                    self._stop_segment_playback()
                    self._play_at_in_main_thread(next_index)
                    return
                elif loop_mode == "all":
                    # 列表循环：播放第一个视频（使用 QMetaObject.invokeMethod 延迟到主线程执行）
                    self._stop_segment_playback()
                    self._play_at_in_main_thread(0)
                    return
        
        # 没有下一个视频或不自动播放，停止播放
        self._stop_segment_playback()
        self._api.pause()
        self._api.show_osd("片段播放完成", duration=2000)
    
    def _play_at_in_main_thread(self, index: int):
        """在主线程中播放指定索引的视频"""
        # 使用 QTimer.singleShot 在主线程中执行
        # 注意：这里假设调用时已经在主线程中，或者 QTimer.singleShot 会自动调度到主线程
        self._api.play_at(index)
    
    def _deferred_start_segment_playback(self):
        """延迟开始片段播放（等待播放器准备好）"""
        if not self._enabled or not self._current_video:
            return
        
        # 检查是否有片段
        segments = self._segment_manager.get_segments(self._current_video)
        if segments:
            # 获取第一个片段开始播放
            self._start_segment_playback(segments[0])
    
    def _start_segment_playback(self, segment: VideoSegment = None):
        """开始片段播放"""
        if not self._current_video:
            return
        
        if segment is None:
            # 使用当前播放位置的片段
            position_ms = self._api.get_position()
            segment = self._segment_manager.get_segment_at(self._current_video, position_ms)
        
        if segment:
            self._current_segment = segment
            self._is_playing_segments = True
            
            # 跳转到片段起始位置
            self._api.seek(segment.start_ms)
            
            self._api.show_osd(f"开始播放片段: {segment.name}", duration=2000)
        else:
            self._api.show_osd("未找到可播放的片段", duration=2000)
    
    def _stop_segment_playback(self):
        """停止片段播放"""
        self._is_playing_segments = False
        self._current_segment = None
        self._update_osd()
    
    def _find_nearest_segment(self, position_ms: int) -> VideoSegment:
        """查找最近的片段
        
        Args:
            position_ms: 当前播放位置（毫秒）
            
        Returns:
            最近的片段，如果没有则返回 None
        """
        segments = self._segment_manager.get_segments(self._current_video)
        if not segments:
            return None
        
        # 查找距离最近的片段
        nearest = None
        min_distance = float('inf')
        
        for segment in segments:
            # 计算到片段起始位置的距离
            distance = abs(position_ms - segment.start_ms)
            if distance < min_distance:
                min_distance = distance
                nearest = segment
        
        return nearest
    
    def _toggle_segment_mode(self):
        """切换片段播放模式"""
        if self._is_playing_segments:
            self._stop_segment_playback()
            self._api.show_osd("片段播放模式: 关闭", duration=2000)
        else:
            self._start_segment_playback()
    
    def _toggle_play_mode(self):
        """切换播放模式"""
        modes = ["continuous", "loop", "single"]
        mode_names = ["连续播放", "循环播放", "单个播放"]
        
        current_index = modes.index(self._play_mode) if self._play_mode in modes else 0
        next_index = (current_index + 1) % len(modes)
        
        self._play_mode = modes[next_index]
        mode_name = mode_names[next_index]
        
        self._api.show_osd(f"播放模式: {mode_name}", duration=2000)
    
    def _on_segment_only_mode(self, checked: bool):
        """仅播放片段模式
        
        两个复选项互斥：取消勾选当前项时回勾自己（不允许两者都不选），
        勾选时显式更新另一项状态（blockSignals 防止 triggered 反弹）。
        """
        if not checked:
            # 不允许取消勾选当前项，回勾自己
            self._segment_only_action.blockSignals(True)
            self._segment_only_action.setChecked(True)
            self._segment_only_action.blockSignals(False)
            return
        
        self._segment_only_mode = True
        # 取消另一项（blockSignals 避免 triggered 反弹）
        self._full_video_action.blockSignals(True)
        self._full_video_action.setChecked(False)
        self._full_video_action.blockSignals(False)
        
        # 保存配置（读-改-写，避免覆盖其他键）
        cfg = self._api.get_plugin_config("segment_player")
        cfg["segment_only_mode"] = True
        self._api.save_plugin_config("segment_player", cfg)
        
        self._api.show_osd("模式: 仅播放片段", duration=2000)
        
        # 如果当前有视频，立即开始片段播放
        if self._current_video:
            segments = self._segment_manager.get_segments(self._current_video)
            if segments:
                self._start_segment_playback()
            else:
                self._api.show_osd("当前视频没有片段，播放完整视频", duration=2000)
    
    def _on_full_video_mode(self, checked: bool):
        """播放完整视频模式"""
        if not checked:
            # 不允许取消勾选当前项，回勾自己
            self._full_video_action.blockSignals(True)
            self._full_video_action.setChecked(True)
            self._full_video_action.blockSignals(False)
            return
        
        self._segment_only_mode = False
        # 取消另一项
        self._segment_only_action.blockSignals(True)
        self._segment_only_action.setChecked(False)
        self._segment_only_action.blockSignals(False)
        
        # 保存配置（读-改-写）
        cfg = self._api.get_plugin_config("segment_player")
        cfg["segment_only_mode"] = False
        self._api.save_plugin_config("segment_player", cfg)
        
        self._api.show_osd("模式: 播放完整视频", duration=2000)
        
        # 停止片段播放
        if self._is_playing_segments:
            self._stop_segment_playback()
    
    # === 片段管理操作 ===
    
    def _set_segment_start(self):
        """设置当前播放位置为片段起点"""
        if not self._current_video:
            self._api.show_osd("请先打开视频文件", duration=2000)
            return
        
        position_ms = self._api.get_position()
        self._pending_start_ms = position_ms
        
        time_str = self._segment_manager._format_time(position_ms)
        self._api.show_osd(f"已设置片段起点: {time_str}", duration=2000)
    
    def _set_segment_end(self):
        """设置当前播放位置为片段终点并创建片段"""
        if not self._current_video:
            self._api.show_osd("请先打开视频文件", duration=2000)
            return
        
        if self._pending_start_ms is None:
            self._api.show_osd("请先设置片段起点", duration=2000)
            return
        
        position_ms = self._api.get_position()
        start_ms = self._pending_start_ms
        end_ms = position_ms
        
        # 确保 start < end
        if start_ms > end_ms:
            start_ms, end_ms = end_ms, start_ms
        
        # 创建片段
        segment = self._segment_manager.add_segment(
            self._current_video, start_ms, end_ms
        )
        
        # 清除待确认的起点
        self._pending_start_ms = None
        
        self._api.show_osd(f"已添加片段: {segment.name}", duration=2000)
    
    def _add_current_segment(self):
        """添加当前播放位置为片段"""
        if not self._current_video:
            self._api.show_osd("请先打开视频文件", duration=2000)
            return
        
        position_ms = self._api.get_position()
        duration_ms = self._api.get_duration()
        
        # 默认片段长度为 10 秒或视频剩余长度
        segment_length = min(10000, duration_ms - position_ms)
        if segment_length <= 0:
            self._api.show_osd("无法添加片段", duration=2000)
            return
        
        start_ms = position_ms
        end_ms = position_ms + segment_length
        
        segment = self._segment_manager.add_segment(
            self._current_video, start_ms, end_ms,
            name=f"片段 {self._segment_manager._format_time(start_ms)}-{self._segment_manager._format_time(end_ms)}"
        )
        
        self._api.show_osd(f"已添加片段: {segment.name}", duration=2000)
    
    def _jump_to_next(self):
        """跳转到下一个片段"""
        if not self._current_video:
            return
        
        segments = self._segment_manager.get_segments(self._current_video)
        if not segments:
            self._api.show_osd("没有片段", duration=2000)
            return
        
        # 找到当前片段的下一个
        if self._current_segment:
            next_segment = self._segment_manager.get_next_segment(
                self._current_video, self._current_segment
            )
        else:
            # 使用当前播放位置
            position_ms = self._api.get_position()
            current_segment = self._segment_manager.get_segment_at(self._current_video, position_ms)
            if current_segment:
                next_segment = self._segment_manager.get_next_segment(
                    self._current_video, current_segment
                )
            else:
                # 找到第一个片段
                next_segment = segments[0] if segments else None
        
        if next_segment:
            self._current_segment = next_segment
            self._is_playing_segments = True
            self._api.seek(next_segment.start_ms)
            self._api.show_osd(f"跳转到: {next_segment.name}", duration=2000)
        else:
            self._api.show_osd("已经是最后一个片段", duration=2000)
    
    def _jump_to_previous(self):
        """跳转到上一个片段"""
        if not self._current_video:
            return
        
        segments = self._segment_manager.get_segments(self._current_video)
        if not segments:
            self._api.show_osd("没有片段", duration=2000)
            return
        
        # 找到当前片段的上一个
        if self._current_segment:
            prev_segment = self._segment_manager.get_previous_segment(
                self._current_video, self._current_segment
            )
        else:
            # 使用当前播放位置
            position_ms = self._api.get_position()
            current_segment = self._segment_manager.get_segment_at(self._current_video, position_ms)
            if current_segment:
                prev_segment = self._segment_manager.get_previous_segment(
                    self._current_video, current_segment
                )
            else:
                # 找到最后一个片段
                prev_segment = segments[-1] if segments else None
        
        if prev_segment:
            self._current_segment = prev_segment
            self._is_playing_segments = True
            self._api.seek(prev_segment.start_ms)
            self._api.show_osd(f"跳转到: {prev_segment.name}", duration=2000)
        else:
            self._api.show_osd("已经是第一个片段", duration=2000)
    
    def _open_manager(self):
        """打开片段管理器"""
        if not self._current_video:
            self._api.show_osd("请先打开视频文件", duration=2000)
            return
        
        from .segment_dialog import SegmentDialog
        
        def on_segment_selected(start_ms: int):
            """跳转到片段位置"""
            self._api.seek(start_ms)
        
        dialog = SegmentDialog(
            self._segment_manager,
            self._current_video,
            current_position=self._api.get_position(),
            format_time=self._segment_manager._format_time,
            parent=None
        )
        dialog.segment_selected.connect(on_segment_selected)
        dialog.finished.connect(lambda: self._api._window._video_widget.setFocus())
        dialog.show()
        
        # 保存对话框引用，防止被垃圾回收
        self._manager_dialog = dialog
        
        print("[SegmentPlayer] 打开片段管理器")
    
    # === OSD 显示 ===
    
    def _update_osd(self):
        """更新 OSD 显示（节流：≥250ms 才更新一次，避免高频 POSITION_CHANGED 拖慢性能）"""
        if not self._enabled or not self._show_osd:
            return
        
        if not self._current_video:
            return
        
        # 节流：距上次更新不足 250ms 则跳过
        import time
        now = time.monotonic()
        last = getattr(self, '_last_osd_update', 0.0)
        if now - last < 0.25:
            return
        self._last_osd_update = now
        
        # 获取当前片段信息
        segments = self._segment_manager.get_segments(self._current_video)
        if not segments:
            return
        
        position_ms = self._api.get_position()
        current_segment = self._segment_manager.get_segment_at(self._current_video, position_ms)
        
        # 构建显示文本
        if current_segment:
            segment_info = f"当前片段: {current_segment.name}"
        else:
            segment_info = "不在任何片段中"
        
        # 片段统计
        total_segments = len(segments)
        current_index = -1
        if current_segment:
            idx = self._segment_manager.get_segment_index(self._current_video, current_segment)
            if idx >= 0:
                current_index = idx + 1
        
        if current_index >= 0:
            status_text = f"[{current_index}/{total_segments}] {segment_info}"
        else:
            status_text = f"[{total_segments}个片段] {segment_info}"
        
        # 播放模式
        mode_names = {"continuous": "连续", "loop": "循环", "single": "单个"}
        mode_name = mode_names.get(self._play_mode, "连续")
        
        if self._is_playing_segments:
            status_text += f" | 模式: {mode_name}"
        
        # 读取配置（锚点语义：缩放窗口时位置与字号都不跑偏）
        place = self._api.get_osd_overlay_placement("segment_player")
        offset = (place["offset_x"], place["offset_y"])
        if self._overlay_id is not None:
            self._api.update_ass_osd(self._overlay_id, status_text,
                                     anchor=place["anchor"], offset=offset,
                                     font_size_px=place["font_size_px"],
                                     color=place["color"],
                                     bold=place["bold"],
                                     bg_color=place.get("background_color"))
        else:
            self._overlay_id = self._api.show_ass_osd(
                text=status_text,
                anchor=place["anchor"], offset=offset,
                font_size_px=place["font_size_px"],
                color=place["color"],
                bold=place["bold"],
                bg_color=place["background_color"],
                duration=0,  # 永久显示
            )

    def _on_osd_style_changed(self, event):
        """全局 OSD 样式变化：跳过 250ms 节流，立即重画"""
        self._last_osd_update = 0.0
        self._update_osd()
