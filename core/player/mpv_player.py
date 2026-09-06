"""MPV 播放器封装"""

import os
import re
import sys

from core.logger import get_logger

_log = get_logger("player")

# 设置 MPV DLL 路径（必须在 import mpv 之前）
def _setup_mpv_path():
    """设置 MPV DLL 搜索路径，返回找到的目录或 None
    
    搜索顺序：
    - frozen: exe 同目录 libmpv-2.dll → exe/libs/mpv/
    - 开发: 项目根/libs/mpv/
    找到后前置到 PATH（python-mpv 依赖 PATH 找 DLL）。
    """
    candidates = []
    if getattr(sys, 'frozen', False):
        base_dir = os.path.dirname(sys.executable)
        candidates.append(base_dir)                       # exe 同目录（libmpv-2.dll）
        candidates.append(os.path.join(base_dir, 'libs', 'mpv'))
    else:
        project_root = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), '..', '..')
        candidates.append(os.path.join(project_root, 'libs', 'mpv'))
    
    for path in candidates:
        if os.path.exists(path):
            os.environ['PATH'] = path + os.pathsep + os.environ.get('PATH', '')
            _log.debug("MPV path added: %s", path)
            return path
    return None

# 初始化时设置 MPV 路径
_mpv_path = _setup_mpv_path()

import mpv
from PyQt6.QtCore import QObject, pyqtSignal

from eventbus import EventBus, Event, EventType
from core.player.playback_state import PlaybackState, MediaInfo
from core.config import get_config


class MPVPlayer(QObject):
    """MPV 播放器封装类
    
    继承 QObject 并通过 pyqtSignal 将 MPV 后台线程的回调
    marshalling 到主线程执行，避免跨线程操作 Qt 控件。
    """
    
    # MPV 回调线程 -> 主线程的桥接信号
    _sig_state_changed = pyqtSignal(object)   # PlaybackState
    _sig_position_changed = pyqtSignal(int)   # time_ms
    _sig_duration_changed = pyqtSignal(int)   # duration_ms
    _sig_media_ended = pyqtSignal()
    
    @staticmethod
    def _mpv_log(level: str, prefix: str, text: str):
        """MPV 日志回调，路由到 Python logger"""
        msg = text.strip()
        if not msg:
            return
        if level in ('fatal', 'error'):
            _log.error("[mpv/%s] %s", prefix, msg)
        elif level == 'warn':
            _log.warning("[mpv/%s] %s", prefix, msg)
        elif level == 'info':
            _log.info("[mpv/%s] %s", prefix, msg)
        else:
            _log.debug("[mpv/%s] %s", prefix, msg)
    
    def __init__(self):
        super().__init__()
        self._event_bus = EventBus()
        self._state = PlaybackState.IDLE
        self._media_info = MediaInfo()
        self._volume = 80
        self._muted = False
        self._speed = 1.0
        self._duration = 0
        self._position = 0
        self._content_loaded = False
        self._pending_seek = None  # 延迟到 loadfile 完成后执行的 seek
        self._disposed = False
        
        # 视频滤镜状态（MPV 范围 -100 ~ 100，0 = 默认）
        self._brightness = 0
        self._contrast = 0
        self._saturation = 0
        self._hue = 0
        
        # 连接桥接信号到主线程槽（QueuedConnection 由 Qt 跨线程自动选择）
        self._sig_state_changed.connect(self._on_state_changed_main)
        self._sig_position_changed.connect(self._on_position_changed_main)
        self._sig_duration_changed.connect(self._on_duration_changed_main)
        self._sig_media_ended.connect(self._on_media_ended_main)
        
        self._init_mpv()
    
    @property
    def state(self):
        """获取当前播放状态"""
        return self._state
    
    def _init_mpv(self):
        """初始化 MPV 实例"""
        try:
            config = get_config()
            # 视频输出：auto 映射为 mpv 默认 gpu 输出
            vo = str(config.get("player.video_output", "auto")).lower()
            if vo in ("", "auto"):
                vo = "gpu"
            # 音频输出：auto 使用多驱动自动尝试链
            ao = str(config.get("player.audio_output", "auto")).lower()
            if ao in ("", "auto"):
                ao = "wasapi,winmm,null"  # 多驱动自动尝试
            hwdec = "auto" if config.get("player.hardware_acceleration", True) else "no"
            self._player = mpv.MPV(
                hwdec=hwdec,
                vo=vo,
                ao=ao,
                input_default_bindings=False,
                input_vo_keyboard=False,
                osd_level=1,
                osd_font_size=24,
                osd_color='#FFFFFF',
                osd_border_color='#000000',
                osd_border_size=2,
                osd_margin_x=20,
                osd_margin_y=20,
                osd_align_x='right',
                osd_align_y='top',
                keep_open='no',
                script_opts='osc=no',
                log_handler=self._mpv_log,
                loglevel='error'
            )
            _log.info("MPV initialized, hwdec=%s, vo=%s, ao=%s", hwdec, vo, ao)
            self._register_events()
        except Exception as e:
            raise Exception(f"Failed to initialize MPV: {e}")
    
    def _register_events(self):
        """注册 MPV 事件回调
        
        所有回调运行在 python-mpv 的 MPVEventHandlerThread 线程，
        此处仅通过 pyqtSignal 将事件投递到主线程，不在回调中
        直接操作共享状态或调用 EventBus.emit。
        """
        @self._player.property_observer('pause')
        def pause_observer(name, value):
            _log.debug("pause_observer: value=%s", value)
            if value is None or not self._content_loaded:
                return
            if value:
                self._sig_state_changed.emit(PlaybackState.PAUSED)
            else:
                self._sig_state_changed.emit(PlaybackState.PLAYING)
        
        @self._player.property_observer('time-pos')
        def time_observer(name, value):
            if value is not None:
                time_ms = int(value * 1000)
                # int 赋值在 GIL 下原子，可接受；
                # 业务逻辑通过信号投递到主线程
                self._position = time_ms
                self._sig_position_changed.emit(time_ms)
        
        @self._player.property_observer('duration')
        def duration_observer(name, value):
            if value is not None:
                duration_ms = int(value * 1000)
                # 仅做原子字段赋值，业务（pending_seek 等）移到主线程槽
                self._duration = duration_ms
                self._media_info.duration = duration_ms
                self._sig_duration_changed.emit(duration_ms)
        
        # 监听 end-file 事件（视频播放结束）
        @self._player.event_callback('end-file')
        def on_end_file(event):
            try:
                event_dict = event.as_dict()
                reason = event_dict.get('reason', '')
                _log.debug("end-file event: reason=%s", reason)
                
                # reason=b'eof' 表示正常播放结束
                if reason == b'eof':
                    _log.debug("Normal playback end detected")
                    self._sig_state_changed.emit(PlaybackState.ENDED)
                    self._sig_media_ended.emit()
            except Exception as e:
                _log.debug("end-file callback error: %s", e)
        
        @self._player.property_observer('width')
        def width_observer(name, value):
            if value is not None:
                self._media_info.width = value
        
        @self._player.property_observer('height')
        def height_observer(name, value):
            if value is not None:
                self._media_info.height = value
        
        @self._player.property_observer('video-format')
        def codec_observer(name, value):
            if value is not None:
                self._media_info.codec = str(value)
    
    # === 主线程槽（由 pyqtSignal 投递，保证在主线程执行） ===
    
    def _on_state_changed_main(self, state: PlaybackState):
        """状态变化槽（主线程）"""
        if self._disposed:
            return
        self._apply_state_changed(state)
    
    def _on_position_changed_main(self, time_ms: int):
        """位置变化槽（主线程）"""
        if self._disposed:
            return
        self._event_bus.emit(Event(
            type=EventType.POSITION_CHANGED,
            data={"position": time_ms},
            source="mpv_player"
        ))
    
    def _on_duration_changed_main(self, duration_ms: int):
        """时长变化槽（主线程）
        
        在主线程处理 pending_seek，消除跨线程竞态。
        """
        if self._disposed:
            return
        # ENDED 恢复后执行延迟 seek
        if self._pending_seek is not None and duration_ms > 0:
            try:
                self._player.seek(self._pending_seek / 1000, reference='absolute')
            except Exception as e:
                _log.error("pending seek: %s", e)
            self._pending_seek = None
            self._apply_state_changed(PlaybackState.PLAYING)
        
        self._event_bus.emit(Event(
            type=EventType.DURATION_CHANGED,
            data={"duration": duration_ms},
            source="mpv_player"
        ))
    
    def _on_media_ended_main(self):
        """媒体结束槽（主线程）"""
        if self._disposed:
            return
        _log.debug("Sending MEDIA_ENDED event")
        self._event_bus.emit(Event(
            type=EventType.MEDIA_ENDED,
            source="mpv_player"
        ))
    
    def _apply_state_changed(self, state: PlaybackState):
        """实际的状态变更逻辑（主线程调用）
        
        由主线程方法（play/pause/open/stop）和主线程槽共同复用，
        由于都在主线程，无需锁。
        """
        _log.debug("_apply_state_changed: state=%s, current=%s", state, self._state)
        if self._state == state:
            return
        self._state = state
        
        # 直接发送事件
        self._event_bus.emit(Event(
            type=EventType.STATE_CHANGED,
            data={"state": state},
            source="mpv_player"
        ))
    
    def _on_state_changed(self, state: PlaybackState):
        """状态变化入口（主线程直接调用，向后兼容）
        
        主线程代码（play/pause 等）仍可直接调用此方法，
        等价于 _apply_state_changed。
        """
        if self._disposed:
            return
        self._apply_state_changed(state)
    
    def set_hwnd(self, hwnd) -> bool:
        """设置视频输出窗口句柄
        
        Returns:
            是否设置成功
        """
        try:
            self._player.wid = hwnd
            return True
        except Exception as e:
            _log.error("set_hwnd: %s", e)
            return False
    
    def open(self, file_path: str) -> bool:
        """打开媒体文件"""
        try:
            self._event_bus.emit(Event(
                type=EventType.MEDIA_OPENING,
                data={"path": file_path},
                source="mpv_player"
            ))
            
            self._player.loadfile(file_path)
            self._content_loaded = True
            self._media_info = MediaInfo(file_path=file_path)
            self._state = PlaybackState.OPENING
            
            self._event_bus.emit(Event(
                type=EventType.MEDIA_OPENED,
                data={"path": file_path},
                source="mpv_player"
            ))
            return True
        except Exception as e:
            # 忽略音频相关错误（用词边界匹配，避免把路径含 "ao" 的文件误判）
            error_msg = str(e).lower()
            if (re.search(r'\bao\b', error_msg) or 'audio' in error_msg
                    or 'wasapi' in error_msg):
                _log.warning("Audio error (ignored): %s", e)
                # 仍然返回 True，视频可以播放
                self._content_loaded = True
                self._media_info = MediaInfo(file_path=file_path)
                self._state = PlaybackState.OPENING
                self._event_bus.emit(Event(
                    type=EventType.MEDIA_OPENED,
                    data={"path": file_path},
                    source="mpv_player"
                ))
                # 发送音频警告事件
                self._event_bus.emit(Event(
                    type=EventType.MEDIA_ERROR,
                    data={"error": "无音频设备，视频将静音播放"},
                    source="mpv_player"
                ))
                return True
            
            # 其他错误正常处理
            self._event_bus.emit(Event(
                type=EventType.MEDIA_ERROR,
                data={"error": str(e)},
                source="mpv_player"
            ))
            _log.error("open: %s", e)
            return False
    
    def play(self):
        """播放"""
        try:
            _log.debug("play() called, state=%s", self._state)
            # 视频已结束时，先重新打开再播放
            if self._state == PlaybackState.ENDED:
                if self._media_info.file_path:
                    self._player.loadfile(self._media_info.file_path)
                    self._content_loaded = True
                    self._state = PlaybackState.OPENING
            self._player.pause = False
            self._state = PlaybackState.PLAYING
            self._event_bus.emit(Event(
                type=EventType.STATE_CHANGED,
                data={"state": PlaybackState.PLAYING},
                source="mpv_player"
            ))
            _log.debug("play() completed, state=%s", self._state)
        except Exception as e:
            _log.error("play: %s", e)
    
    def pause(self):
        """暂停"""
        try:
            _log.debug("pause() called, state=%s", self._state)
            self._player.pause = True
            self._state = PlaybackState.PAUSED
            self._event_bus.emit(Event(
                type=EventType.STATE_CHANGED,
                data={"state": PlaybackState.PAUSED},
                source="mpv_player"
            ))
            _log.debug("pause() completed, state=%s", self._state)
        except Exception as e:
            _log.error("pause: %s", e)
    
    def stop(self):
        """停止"""
        try:
            self._player.stop()
            self._state = PlaybackState.STOPPED
            self._event_bus.emit(Event(
                type=EventType.STOP,
                source="mpv_player"
            ))
        except Exception as e:
            _log.error("stop: %s", e)
    
    def toggle_play_pause(self):
        """切换播放/暂停"""
        if self._state == PlaybackState.PLAYING:
            self.pause()
        else:
            self.play()
    
    def seek(self, position_ms: int):
        """跳转到指定位置 (毫秒)"""
        try:
            # 视频已结束时，重新打开文件后延迟 seek
            if self._state == PlaybackState.ENDED:
                if self._media_info.file_path:
                    self._player.loadfile(self._media_info.file_path)
                    self._content_loaded = True
                    self._state = PlaybackState.OPENING
                    self._pending_seek = position_ms
                    return
            
            self._player.seek(position_ms / 1000, reference='absolute')
            self._event_bus.emit(Event(
                type=EventType.SEEK,
                data={"position": position_ms},
                source="mpv_player"
            ))
        except Exception as e:
            _log.error("seek: %s", e)
    
    def seek_relative(self, offset_ms: int):
        """相对跳转 (毫秒)"""
        try:
            self._player.seek(offset_ms / 1000, reference='relative')
        except Exception as e:
            _log.error("seek_relative: %s", e)
    
    def set_volume(self, volume: int):
        """设置音量 (0-100)"""
        volume = max(0, min(100, volume))
        try:
            self._player.volume = volume
            self._volume = volume
            self._event_bus.emit(Event(
                type=EventType.VOLUME_CHANGED,
                data={"volume": volume},
                source="mpv_player"
            ))
        except Exception as e:
            _log.error("set_volume: %s", e)
    
    def get_volume(self) -> int:
        """获取当前音量"""
        return self._volume

    def set_muted(self, muted: bool):
        """设置静音（使用 mpv mute 属性，不改变音量值）"""
        self._muted = bool(muted)
        try:
            self._player.mute = self._muted
        except Exception as e:
            _log.error("set_muted: %s", e)

    def is_muted(self) -> bool:
        """获取静音状态"""
        return self._muted
    
    def set_speed(self, speed: float):
        """设置播放速度"""
        speed = max(0.25, min(4.0, speed))
        try:
            self._player.speed = speed
            self._speed = speed
            self._event_bus.emit(Event(
                type=EventType.SPEED_CHANGED,
                data={"speed": speed},
                source="mpv_player"
            ))
        except Exception as e:
            _log.error("set_speed: %s", e)
    
    def get_speed(self) -> float:
        """获取播放速度"""
        return self._speed
    
    def get_position(self) -> int:
        """获取当前播放位置 (毫秒)"""
        return self._position
    
    def get_duration(self) -> int:
        """获取媒体时长 (毫秒)"""
        return self._duration
    
    def get_state(self) -> PlaybackState:
        """获取播放状态"""
        return self._state
    
    def get_media_info(self) -> MediaInfo:
        """获取媒体信息"""
        return self._media_info
    
    def capture_frame(self, output_path: str = None) -> bool:
        """截取当前帧
        
        Args:
            output_path: 输出文件路径；None 时截图到 MPV 默认位置
            
        Returns:
            是否截图成功
        """
        try:
            if output_path:
                self._player.screenshot_to_file(output_path, includes='video')
                return True
            # 无 output_path 时用 MPV 原生 screenshot 命令（保存到默认位置）
            self._player.screenshot(includes='video')
            return True
        except Exception as e:
            _log.error("capture_frame: %s", e)
            return False
    
    def show_osd(self, text: str, duration: int = 2000, level: int = 0):
        """显示 OSD 信息
        
        Args:
            text: 显示文本
            duration: 显示时长（毫秒）
            level: OSD 级别（不同级别可同时显示）
        """
        try:
            self._player.show_text(text, duration=duration, level=level)
        except Exception as e:
            _log.error("show_osd: %s", e)
    
    # === 音轨/字幕 ===
    
    def get_tracks(self) -> list[dict]:
        """获取所有轨道列表
        
        转换为纯 Python dict 列表，避免返回 MPV 内部对象
        （防止跨线程访问内部状态 + terminate 后对象失效）。
        """
        try:
            tracks = self._player.track_list
            if tracks is None:
                return []
            # 浅拷贝为 dict 列表，隔离 MPV 内部对象
            result = []
            for t in tracks:
                try:
                    result.append(dict(t))
                except Exception:
                    # fallback：取常见字段
                    result.append({
                        'id': t.get('id', 0),
                        'type': t.get('type', ''),
                        'lang': t.get('lang', ''),
                        'title': t.get('title', ''),
                    })
            return result
        except Exception as e:
            _log.error("get_tracks: %s", e)
            return []
    
    def get_audio_tracks(self) -> list[dict]:
        """获取音频轨道列表"""
        tracks = self.get_tracks()
        return [t for t in tracks if t.get('type') == 'audio']
    
    def get_subtitle_tracks(self) -> list[dict]:
        """获取字幕轨道列表"""
        tracks = self.get_tracks()
        return [t for t in tracks if t.get('type') == 'sub']
    
    def set_audio_track(self, track_id: int):
        """设置音频轨道"""
        try:
            self._player.aid = int(track_id)
        except Exception as e:
            _log.error("set_audio_track: %s", e)

    def get_audio_track(self) -> int:
        """获取当前音频轨道 id（无则返回 0）"""
        try:
            return int(self._player.aid or 0)
        except Exception:
            return 0

    def set_subtitle_track(self, track_id: int):
        """设置字幕轨道；track_id < 0 表示关闭字幕"""
        try:
            if track_id < 0:
                self._player.sid = 'no'
                self._player.sub_visibility = 'no'
            else:
                self._player.sid = int(track_id)
                self._player.sub_visibility = 'yes'
        except Exception as e:
            _log.error("set_subtitle_track: %s", e)

    def get_subtitle_track(self) -> int:
        """获取当前字幕轨道 id（关闭或无则返回 -1/0）"""
        try:
            sid = self._player.sid
            return int(sid) if sid else -1
        except Exception:
            return -1

    # === 字幕/音频延迟 ===

    def set_sub_delay(self, delay_ms: int):
        """设置字幕延迟（毫秒，正值字幕延后显示）"""
        try:
            self._player.sub_delay = delay_ms / 1000.0
        except Exception as e:
            _log.error("set_sub_delay: %s", e)

    def get_sub_delay(self) -> int:
        """获取字幕延迟（毫秒）"""
        try:
            return int(round(float(self._player.sub_delay or 0) * 1000))
        except Exception:
            return 0

    def set_audio_delay(self, delay_ms: int):
        """设置音频延迟（毫秒，正值音频延后）"""
        try:
            self._player.audio_delay = delay_ms / 1000.0
        except Exception as e:
            _log.error("set_audio_delay: %s", e)

    def get_audio_delay(self) -> int:
        """获取音频延迟（毫秒）"""
        try:
            return int(round(float(self._player.audio_delay or 0) * 1000))
        except Exception:
            return 0

    # === 逐帧 ===

    def frame_step(self):
        """前进一帧（自动暂停）"""
        try:
            self._player.command('frame-step')
        except Exception as e:
            _log.error("frame_step: %s", e)

    def frame_back_step(self):
        """后退一帧（自动暂停）"""
        try:
            self._player.command('frame-back-step')
        except Exception as e:
            _log.error("frame_back_step: %s", e)
    
    def get_subtitle_visibility(self) -> bool:
        """获取字幕可见性"""
        try:
            return bool(self._player.sub_visibility)
        except Exception as e:
            _log.debug("get_subtitle_visibility: %s", e)
            return True
    
    def set_subtitle_visibility(self, visible: bool):
        """设置字幕可见性"""
        try:
            self._player.sub_visibility = 1 if visible else 0
        except Exception as e:
            _log.error("set_subtitle_visibility: %s", e)
    
    def load_external_subtitle(self, path: str) -> bool:
        """加载外部字幕文件
        
        使用 MPV 的 sub-add 命令加载并自动显示外部字幕。
        
        Args:
            path: 字幕文件路径
            
        Returns:
            是否加载成功
        """
        try:
            import os
            title = os.path.basename(path)
            self._player.command("sub-add", path, "auto", title)
            _log.info("Loaded external subtitle: %s", title)
            return True
        except Exception as e:
            _log.error("load_external_subtitle: %s", e)
            return False
    
    # === 视频滤镜 ===
    
    def set_brightness(self, value: float):
        """设置亮度 (-100 到 100)"""
        self._brightness = max(-100, min(100, float(value)))
        try:
            self._player.brightness = self._brightness
        except Exception as e:
            _log.error("set_brightness: %s", e)
    
    def get_brightness(self) -> float:
        """获取亮度"""
        return self._brightness
    
    def set_contrast(self, value: float):
        """设置对比度 (-100 到 100)"""
        self._contrast = max(-100, min(100, float(value)))
        try:
            self._player.contrast = self._contrast
        except Exception as e:
            _log.error("set_contrast: %s", e)
    
    def get_contrast(self) -> float:
        """获取对比度"""
        return self._contrast
    
    def set_saturation(self, value: float):
        """设置饱和度 (-100 到 100)"""
        self._saturation = max(-100, min(100, float(value)))
        try:
            self._player.saturation = self._saturation
        except Exception as e:
            _log.error("set_saturation: %s", e)
    
    def get_saturation(self) -> float:
        """获取饱和度"""
        return self._saturation
    
    def set_hue(self, value: float):
        """设置色相 (-100 到 100)"""
        self._hue = max(-100, min(100, float(value)))
        try:
            self._player.hue = self._hue
        except Exception as e:
            _log.error("set_hue: %s", e)
    
    def get_hue(self) -> float:
        """获取色相"""
        return self._hue
    
    def reset_filters(self):
        """重置所有滤镜"""
        self._brightness = 0.0
        self._contrast = 0.0
        self._saturation = 0.0
        self._hue = 0.0
        try:
            self._player.brightness = 0
            self._player.contrast = 0
            self._player.saturation = 0
            self._player.hue = 0
        except Exception as e:
            _log.error("reset_filters: %s", e)
    
    # === AB 循环 ===
    
    def set_ab_loop(self, a_pos_ms: int = -1, b_pos_ms: int = -1):
        """设置 AB 循环
        
        Args:
            a_pos_ms: A 点位置（毫秒），-1 表示清除
            b_pos_ms: B 点位置（毫秒），-1 表示清除
        """
        try:
            if a_pos_ms >= 0:
                self._player.ab_loop_a = a_pos_ms / 1000.0
            else:
                self._player.ab_loop_a = -1
            
            if b_pos_ms >= 0:
                self._player.ab_loop_b = b_pos_ms / 1000.0
            else:
                self._player.ab_loop_b = -1
        except Exception as e:
            _log.error("set_ab_loop: %s", e)
    
    def clear_ab_loop(self):
        """清除 AB 循环"""
        self.set_ab_loop(-1, -1)
    
    def release(self):
        """释放资源"""
        self._disposed = True
        try:
            self._player.terminate()
        except Exception as e:
            _log.error("release: %s", e)
