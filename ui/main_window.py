"""主窗口"""

import logging
import os
from typing import Callable

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QMenuBar, QMenu, QStatusBar, QLabel, QMessageBox, QFileDialog,
    QToolBar, QApplication
)
from PyQt6.QtCore import Qt, QTimer, QEvent, QPoint
from PyQt6.QtGui import QAction, QKeyEvent, QCloseEvent, QCursor, QIcon

from eventbus import EventBus, Event, EventType
from core.player import MPVPlayer, PlaybackState
from core.player.mpv_osd_renderer import MPVOSDRenderer
from core.config import get_config
from core.playlist import get_playlist_manager
from core.bookmark_manager import get_bookmark_manager
from core.media_probe import durations_match, probe_duration, shutdown_probe
from core.bookmark_manager import get_bookmark_manager
from plugins import PluginManager, PlayerAPI

from ui.widgets.video_widget import VideoWidget
from ui.widgets.control_bar import ControlBar
from ui.widgets.playlist_view import PlaylistView
from ui.styles.theme import Theme, get_theme_style
from ui.dialogs import SettingsDialog
from ui.dialogs.video_shortcut_dialog import VideoShortcutDialog

_log = logging.getLogger("vpp.ui")


class PlayerAPIImpl(PlayerAPI):
    """PlayerAPI 实现"""
    
    def __init__(self, player: MPVPlayer, window: 'MainWindow'):
        self._player = player
        self._window = window
        self._event_bus = EventBus()
        self._config = get_config()
        self._playlist_manager = get_playlist_manager()
        self._osd_counter = 0
        self._osd_tracker: dict[str, dict] = {}  # osd_id -> {text, duration, level, osd_type}
    
    def play(self) -> None:
        self._player.play()
    
    def pause(self) -> None:
        self._player.pause()
    
    def stop(self) -> None:
        self._player.stop()
    
    def toggle_play_pause(self) -> None:
        self._player.toggle_play_pause()
    
    def seek(self, position_ms: int) -> None:
        self._player.seek(position_ms)
    
    def seek_relative(self, offset_ms: int) -> None:
        self._player.seek_relative(offset_ms)
    
    def get_position(self) -> int:
        return self._player.get_position()
    
    def get_duration(self) -> int:
        return self._player.get_duration()
    
    def set_volume(self, volume: int) -> None:
        self._player.set_volume(volume)
    
    def get_volume(self) -> int:
        return self._player.get_volume()
    
    def set_speed(self, speed: float) -> None:
        self._player.set_speed(speed)
    
    def get_speed(self) -> float:
        return self._player.get_speed()
    
    def get_current_media(self) -> str | None:
        item = self._playlist_manager.current_item
        return item.file_path if item else None
    
    def get_media_info(self) -> dict:
        info = self._player.get_media_info()
        return {
            "title": info.title,
            "duration": info.duration,
            "width": info.width,
            "height": info.height,
            "fps": info.fps,
            "codec": info.codec,
            "file_path": info.file_path,
        }
    
    def capture_frame(self, output_path: str = None) -> bool:
        return self._player.capture_frame(output_path)
    
    # === 音轨/字幕 ===
    
    def get_audio_tracks(self) -> list[dict]:
        return self._player.get_audio_tracks()
    
    def get_subtitle_tracks(self) -> list[dict]:
        return self._player.get_subtitle_tracks()
    
    def set_audio_track(self, track_id: int) -> None:
        self._player.set_audio_track(track_id)
        self._window._remember_track_pref(audio=track_id)

    def set_subtitle_track(self, track_id: int) -> None:
        self._player.set_subtitle_track(track_id)
        self._window._remember_track_pref(subtitle=track_id)

    def get_audio_track(self) -> int:
        return self._player.get_audio_track()

    def get_subtitle_track(self) -> int:
        return self._player.get_subtitle_track()
    
    def get_subtitle_visibility(self) -> bool:
        return self._player.get_subtitle_visibility()
    
    def set_subtitle_visibility(self, visible: bool) -> None:
        self._player.set_subtitle_visibility(visible)
    
    # === 视频滤镜 ===
    
    def set_brightness(self, value: float) -> None:
        self._player.set_brightness(value)
    
    def get_brightness(self) -> float:
        return self._player.get_brightness()
    
    def set_contrast(self, value: float) -> None:
        self._player.set_contrast(value)
    
    def get_contrast(self) -> float:
        return self._player.get_contrast()
    
    def set_saturation(self, value: float) -> None:
        self._player.set_saturation(value)
    
    def get_saturation(self) -> float:
        return self._player.get_saturation()
    
    def set_hue(self, value: float) -> None:
        self._player.set_hue(value)
    
    def get_hue(self) -> float:
        return self._player.get_hue()
    
    def reset_filters(self) -> None:
        self._player.reset_filters()
    
    # === AB 循环 ===
    
    def set_ab_loop(self, a_pos_ms: int = -1, b_pos_ms: int = -1) -> None:
        self._player.set_ab_loop(a_pos_ms, b_pos_ms)
    
    def clear_ab_loop(self) -> None:
        self._player.clear_ab_loop()
    
    def get_playlist(self) -> list[str]:
        return self._playlist_manager.get_playlist()
    
    def add_to_playlist(self, file_path: str) -> None:
        self._playlist_manager.add(file_path)
    
    def remove_from_playlist(self, index: int) -> None:
        self._playlist_manager.remove(index)
    
    def play_at(self, index: int) -> None:
        self._window._play_at_index(index)

    def get_playlist_items(self) -> list[dict]:
        """获取播放列表条目快照（含 index/title/group/is_current）"""
        return self._playlist_manager.get_items_view()

    def set_playback_order_provider(self, direction: str, callback=None) -> None:
        """注册/撤销自定义播放顺序提供者（callback=None 表示撤销该方向）"""
        self._playlist_manager.set_playback_order_provider(direction, callback)
    
    def subscribe(self, event_type: EventType, handler, priority: int = 0) -> None:
        self._event_bus.subscribe(event_type, handler, priority)
    
    def unsubscribe(self, event_type: EventType, handler) -> None:
        self._event_bus.unsubscribe(event_type, handler)
    
    def emit_event(self, event_type: EventType, data: dict = None) -> None:
        self._event_bus.emit(Event(type=event_type, data=data if data is not None else {}, source="plugin"))
    
    def add_menu_item(self, menu_path: str, text: str, callback) -> object:
        return self._window.add_plugin_menu_item(menu_path, text, callback)
    
    def add_checkable_menu_item(self, menu_path: str, text: str, callback, checked: bool = False) -> object:
        return self._window.add_plugin_checkable_menu_item(menu_path, text, callback, checked)
    
    def add_context_menu_item(self, menu_path: str, text: str, callback) -> object:
        return self._window.add_plugin_context_menu_item(menu_path, text, callback)
    
    def add_toolbar_button(self, text: str, icon: str = None, callback = None) -> object:
        act = QAction(text, self._window._toolbar)
        if icon:
            act.setIcon(QIcon(icon))
        if callback:
            act.triggered.connect(callback)
        self._window._toolbar.addAction(act)
        return act
    
    def remove_action(self, action) -> None:
        """移除菜单项/工具栏按钮
        
        对普通 QAction 从父 widget 移除并 deleteLater；
        对右键菜单占位 action 调用 remove_plugin_context_menu_item。
        """
        try:
            idx = action.property("_ctx_menu_idx")
            if idx is not None:
                self._window.remove_plugin_context_menu_item(action)
                action.deleteLater()
                return
            parent = action.parentWidget() if hasattr(action, 'parentWidget') else None
            if parent is not None:
                parent.removeAction(action)
            else:
                self._window._toolbar.removeAction(action)
            action.deleteLater()
        except Exception:
            pass
    
    def add_shortcut(self, config_name: str, default_key: str, action: str, 
                     callback: Callable, display_name: str = None) -> None:
        self._window.add_plugin_shortcut(config_name, default_key, action, callback, display_name)
    
    def remove_shortcut(self, config_name: str) -> None:
        """移除插件快捷键"""
        self._window.remove_plugin_shortcut(config_name)
    
    def add_settings_page(self, title: str, widget_factory) -> None:
        self._window._plugin_settings_pages[title] = widget_factory
    
    def remove_settings_page(self, title: str) -> None:
        """移除设置页"""
        self._window._plugin_settings_pages.pop(title, None)
    
    def register_osd_overlay(self, name: str, defaults: dict) -> None:
        self._window._osd_overlays[name] = defaults
    
    def unregister_osd_overlay(self, name: str) -> None:
        """注销 OSD 覆盖层配置"""
        self._window._osd_overlays.pop(name, None)
    
    def load_external_subtitle(self, path: str) -> bool:
        """加载外部字幕文件"""
        return self._player.load_external_subtitle(path)
    
    def get_osd_overlay_config(self, name: str, key: str, default=None):
        # 优先级: plugin 专属 > 全局 osd.style > default
        val = self._config.get(f"plugins.config.osd.{name}.{key}")
        if val is not None:
            return val
        val = self._config.get(f"osd.style.{key}")
        if val is not None:
            return val
        return default

    def get_osd_overlay_placement(self, name: str, defaults: dict | None = None) -> dict:
        """获取某个 OSD 覆盖层最终生效的位置/字号（锚点语义）

        优先级（高 → 低）：
            plugin 专属新键 > plugin 专属旧键（x/y/font_size，自动折算）
            > ``defaults`` / 已注册的 plugin.toml ``[osd_overlay]``
            > 全局 ``osd.style.*`` > 内置默认

        ``defaults`` 省略时自动取插件在 ``register_osd_overlay()`` 里注册的默认值
        （即 plugin.toml 的 ``[osd_overlay]`` 段），插件因此不需要重复传参。

        Returns:
            dict: ``anchor`` / ``offset_x`` / ``offset_y`` / ``font_size_px``
                  / ``color`` / ``bold`` / ``background_color``
        """
        from core.player.osd_geometry import collect_placement_keys, resolve_placement

        if defaults is None:
            registry = getattr(self._window, "_osd_overlays", {}) or {}
            defaults = registry.get(name) or {}

        per_plugin = collect_placement_keys(
            f"plugins.config.osd.{name}", self._config.get)
        global_style = collect_placement_keys("osd.style", self._config.get)

        return resolve_placement(per_plugin=per_plugin, defaults=defaults,
                                 global_style=global_style)
    
    def show_notification(self, message: str, timeout: int = 3000) -> None:
        self._window.statusBar().showMessage(message, timeout)
    
    def get_config(self, key: str, default=None):
        return self._config.get(key, default)
    
    def set_config(self, key: str, value) -> None:
        self._config.set(key, value)
    
    def get_plugin_config(self, plugin_name: str) -> dict:
        return self._config.get(f"plugins.config.{plugin_name}", {})
    
    def save_plugin_config(self, plugin_name: str, config: dict) -> None:
        self._config.set(f"plugins.config.{plugin_name}", config)
    
    # === OSD 显示 ===
    
    def show_osd(self, text: str,
                 x: float = 0.95, y: float = 0.05,
                 alignment: str = "right",
                 osd_type: str = "custom",
                 duration: int = 3000,
                 show_progress: bool = False,
                 progress_value: int = 0,
                 progress_max: int = 100,
                 persistent: bool = False,
                 level: int = 0) -> str:
        """显示 OSD 信息，返回 osd_id 用于更新/隐藏"""
        self._player.show_osd(text, duration=duration, level=level)
        self._osd_counter += 1
        osd_id = f"osd_{self._osd_counter}"
        self._osd_tracker[osd_id] = {
            'text': text, 'duration': duration, 'level': level, 'osd_type': osd_type
        }
        return osd_id
    
    def show_ass_osd(self, text: str,
                     x: float | None = None, y: float | None = None,
                     font_size: float | None = None,
                     color: str = "#FFFFFF",
                     bold: bool = True,
                     duration: int = 2000,
                     anchor: str | None = None,
                     offset: tuple[float, float] | None = None,
                     font_size_px: float | None = None,
                     bg_color: str | None = None) -> int:
        """显示 ASS OSD

        推荐用锚点参数（``anchor`` + ``offset`` + ``font_size_px``）：
        位置与字号都不随窗口缩放变化。旧参数 ``x/y/font_size`` 仍然可用，
        会被折算为最近锚点 + 偏移。
        """
        kwargs = dict(text=text, x=x, y=y, font_size=font_size, color=color,
                      bold=bold, duration=duration, anchor=anchor,
                      offset=offset, font_size_px=font_size_px)
        if bg_color is not None:
            kwargs["bg_color"] = bg_color
        return self._window._osd_renderer.show_text(**kwargs)

    def update_ass_osd(self, overlay_id: int, text: str,
                       anchor: str | None = None,
                       offset: tuple[float, float] | None = None,
                       font_size_px: float | None = None,
                       color: str | None = None,
                       bg_color: str | None = None,
                       bold: bool | None = None) -> None:
        """更新 ASS OSD 文本，可选同步更新位置/字号/样式"""
        renderer = self._window._osd_renderer
        if anchor is not None or offset is not None or font_size_px is not None:
            renderer.update_geometry(overlay_id, anchor=anchor, offset=offset,
                                     font_size_px=font_size_px)
        if color is not None or bg_color is not None or bold is not None:
            renderer.update_style(overlay_id, color=color, bg_color=bg_color,
                                  bold=bold)
        if text is not None:
            renderer.update_text(overlay_id, text)
    
    def remove_ass_osd(self, overlay_id: int) -> None:
        """移除 ASS OSD"""
        self._window._osd_renderer.remove_overlay(overlay_id)
    
    def update_osd(self, osd_id: str,
                   text: str = None,
                   progress_value: int = None,
                   progress_max: int = None) -> None:
        """更新 OSD（重新显示相同参数+新文本）"""
        if osd_id not in self._osd_tracker:
            return
        entry = self._osd_tracker[osd_id]
        if text is not None:
            entry['text'] = text
        self._player.show_osd(entry['text'], duration=entry['duration'], level=entry['level'])

    def hide_osd(self, osd_id: str) -> None:
        """隐藏 OSD（显示空文本清除）"""
        if osd_id in self._osd_tracker:
            self._player.show_osd("", duration=1, level=self._osd_tracker[osd_id]['level'])
            del self._osd_tracker[osd_id]

    def clear_osd(self, osd_type: str = None) -> None:
        """清除 OSD（按类型过滤，None=全部）"""
        to_clear = [oid for oid, e in self._osd_tracker.items()
                    if osd_type is None or e.get('osd_type') == osd_type]
        for oid in to_clear:
            self.hide_osd(oid)


class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        
        self._event_bus = EventBus()
        self._config = get_config()
        self._player = MPVPlayer()
        self._playlist_manager = get_playlist_manager()
        self._bookmark_manager = get_bookmark_manager()
        
        # 初始化 ASS OSD 渲染器
        # 字号缩放策略来自配置：fixed=字号恒定（默认）/ window=随窗口高度缩放
        font_family = self._config.get("osd.style.font_family", "Microsoft YaHei")
        self._osd_renderer = MPVOSDRenderer(
            self._player._player, font_family,
            font_scale_mode=self._config.get("osd.style.font_scale_mode", "fixed"),
            font_scale_reference_height=self._config.get(
                "osd.style.font_scale_reference_height", 1080),
        )
        
        self._plugin_api = PlayerAPIImpl(self._player, self)
        self._plugin_manager = PluginManager(self._plugin_api)
        
        self._is_fullscreen = False
        self._plugin_menu_items: dict[str, QMenu] = {}
        self._context_menu_items: list[tuple[str, str, Callable]] = []  # (menu_path, text, callback)
        self._plugin_shortcuts: dict[str, tuple[str, str, Callable]] = {}  # config_name -> (action, display_name, callback)
        self._fullscreen_hint = None  # 全屏提示标签
        self._hide_control_timer = QTimer(self)  # 隐藏控制栏定时器
        self._hide_control_timer.setSingleShot(True)
        self._hide_control_timer.timeout.connect(self._hide_fullscreen_controls)
        
        self._pending_seek = None  # 启动时待恢复的播放位置
        self._track_prefs_pending = False  # 新媒体打开后待恢复轨道偏好
        
        # 播放位置恢复（延迟到窗口显示后执行）
        self._restore_file = None
        self._restore_position = 0
        self._restore_playlist_path = None
        self._current_playlist_path = None
        self._state_restored = False
        self._plugin_settings_pages: dict = {}  # 插件注册的设置页
        self._osd_overlays: dict = {}  # OSD 覆盖层注册表
        self._load_player_state_config()
        # 视频快捷键
        self._video_shortcuts: dict[str, str] = self._config.get("video_shortcuts", {})
        # 全屏鼠标检测定时器
        self._mouse_check_timer = QTimer(self)
        self._mouse_check_timer.timeout.connect(self._check_mouse_position)
        
        self._init_ui()
        self._connect_signals()
        self._sync_video_shortcuts_to_playlist()
        self._apply_theme()
        self._load_plugins()
        self._load_video_filters()
        
        # 恢复控制栏 UI 状态
        self._control_bar.update_speed(self._player.get_speed())
        self._control_bar.set_volume(self._player.get_volume())
        self._control_bar.set_muted_state(self._player.is_muted())
        loop_mode = self._config.get("playlist.loop_mode", "none")
        shuffle = self._config.get("playlist.shuffle", False)
        self._control_bar.update_loop(loop_mode)
        self._control_bar.update_shuffle(shuffle)
    
    def _init_ui(self):
        """初始化界面"""
        self.setWindowTitle("Video Player Pro")
        self.setMinimumSize(600, 400)
        
        # 菜单栏
        self._create_menu_bar()
        
        # 工具栏
        self._toolbar = QToolBar("工具栏")
        self._toolbar.setMovable(False)
        self.addToolBar(self._toolbar)
        
        # 中央部件
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # 分割器：视频 + 播放列表
        self._splitter = QSplitter(Qt.Orientation.Horizontal)
        
        # 左侧：视频区域 + 控制栏
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        
        self._video_widget = VideoWidget()
        self._control_bar = ControlBar()
        self._left_widget = left_widget
        self._left_layout = left_layout
        
        left_layout.addWidget(self._video_widget, stretch=1)
        left_layout.addWidget(self._control_bar)
        
        # 右侧：播放列表
        self._playlist_view = PlaylistView()
        
        self._splitter.addWidget(left_widget)
        self._splitter.addWidget(self._playlist_view)
        self._splitter.setSizes([800, 300])
        self._splitter.setStretchFactor(0, 1)
        self._splitter.setStretchFactor(1, 0)
        
        layout.addWidget(self._splitter)
        
        # 状态栏
        self._status_label = QLabel("就绪")
        self.statusBar().addWidget(self._status_label)
        
        # 创建全屏提示标签（初始隐藏）
        self._create_fullscreen_hint()

        # 全屏控制栏悬浮覆盖层（半透明顶层置顶窗口，叠加于视频/mpv 之上）
        self._fs_overlay = QWidget(self, (
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
        ))
        self._fs_overlay.setObjectName("fsControlsOverlay")
        self._fs_overlay.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._fs_overlay.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._fs_overlay.setStyleSheet(
            "QWidget#fsControlsOverlay { background-color: rgba(20, 20, 20, 150);"
            " border-top: 1px solid rgba(255, 255, 255, 40); }"
        )
        self._fs_overlay_layout = QVBoxLayout(self._fs_overlay)
        self._fs_overlay_layout.setContentsMargins(0, 0, 0, 0)
        self._fs_overlay_layout.setSpacing(0)
        self._fs_overlay.hide()
        # 视频尺寸变化时跟随定位（覆盖层非布局管理）
        self._video_widget.installEventFilter(self)

        # 加载最近打开文件列表
        self._load_recent_files()
        
        # 设置 MPV 视频输出
        self._setup_video_output()
    
    def _create_fullscreen_hint(self):
        """创建全屏提示标签"""
        self._fullscreen_hint = QLabel("按 ESC 退出全屏", self)
        self._fullscreen_hint.setStyleSheet("""
            QLabel {
                background-color: rgba(0, 0, 0, 150);
                color: white;
                padding: 10px 20px;
                border-radius: 5px;
                font-size: 14px;
            }
        """)
        self._fullscreen_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._fullscreen_hint.hide()
    
    def _create_menu_bar(self):
        """创建菜单栏"""
        menubar = self.menuBar()
        
        # 文件菜单
        file_menu = menubar.addMenu("文件(&F)")
        
        open_action = QAction("打开文件(&O)", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self._on_open_file)
        file_menu.addAction(open_action)
        
        open_multiple_action = QAction("打开多个文件(&M)", self)
        open_multiple_action.triggered.connect(self._on_open_multiple)
        file_menu.addAction(open_multiple_action)
        
        file_menu.addSeparator()
        
        save_playlist_action = QAction("保存播放列表(&S)", self)
        save_playlist_action.setShortcut("Ctrl+S")
        save_playlist_action.triggered.connect(self._on_save_playlist)
        file_menu.addAction(save_playlist_action)
        
        load_playlist_action = QAction("加载播放列表(&L)", self)
        load_playlist_action.setShortcut("Ctrl+Shift+O")
        load_playlist_action.triggered.connect(self._on_load_playlist)
        file_menu.addAction(load_playlist_action)
        
        file_menu.addSeparator()
        
        recent_menu = file_menu.addMenu("最近打开(&R)")
        self._recent_menu = recent_menu
        
        file_menu.addSeparator()
        
        exit_action = QAction("退出(&X)", self)
        exit_action.setShortcut("Alt+F4")
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # 播放菜单
        play_menu = menubar.addMenu("播放(&P)")
        self._play_menu = play_menu
        
        play_action = QAction("播放/暂停(&P)", self)
        play_action.setShortcut("Space")
        play_action.triggered.connect(self._on_play_pause)
        play_menu.addAction(play_action)
        
        stop_action = QAction("停止(&S)", self)
        stop_action.setShortcut("S")
        stop_action.triggered.connect(self._on_stop)
        play_menu.addAction(stop_action)
        
        play_menu.addSeparator()
        
        next_action = QAction("下一个(&N)", self)
        next_action.setShortcut("N")
        next_action.triggered.connect(self._on_next)
        play_menu.addAction(next_action)
        
        prev_action = QAction("上一个(&V)", self)
        prev_action.setShortcut("P")
        prev_action.triggered.connect(self._on_previous)
        play_menu.addAction(prev_action)
        
        play_menu.addSeparator()
        
        fullscreen_action = QAction("全屏(&F)", self)
        fullscreen_action.setShortcut("F")
        fullscreen_action.triggered.connect(self._toggle_fullscreen)
        play_menu.addAction(fullscreen_action)
        
        play_menu.addSeparator()
        
        # 音轨/字幕
        audio_sub_action = QAction("音轨/字幕(&A)", self)
        audio_sub_action.triggered.connect(self._on_audio_subtitle)
        play_menu.addAction(audio_sub_action)
        
        # 视频滤镜
        video_filter_action = QAction("视频滤镜(&V)", self)
        video_filter_action.triggered.connect(self._on_video_filter)
        play_menu.addAction(video_filter_action)
        
        play_menu.addSeparator()
        
        # AB 循环
        ab_loop_a_action = QAction("设置 A 点(&A)", self)
        ab_loop_a_action.setShortcut("Ctrl+Shift+A")
        ab_loop_a_action.triggered.connect(self._on_set_ab_loop_a)
        play_menu.addAction(ab_loop_a_action)
        
        ab_loop_b_action = QAction("设置 B 点(&B)", self)
        ab_loop_b_action.setShortcut("Ctrl+Shift+B")
        ab_loop_b_action.triggered.connect(self._on_set_ab_loop_b)
        play_menu.addAction(ab_loop_b_action)
        
        ab_loop_clear_action = QAction("清除循环(&C)", self)
        ab_loop_clear_action.setShortcut("Ctrl+Shift+C")
        ab_loop_clear_action.triggered.connect(self._on_clear_ab_loop)
        play_menu.addAction(ab_loop_clear_action)

        play_menu.addSeparator()

        # 逐帧
        frame_step_action = QAction("逐帧前进(&.)", self)
        frame_step_action.setToolTip("快捷键默认 E")
        frame_step_action.triggered.connect(self._on_frame_step)
        play_menu.addAction(frame_step_action)

        frame_back_step_action = QAction("逐帧后退", self)
        frame_back_step_action.setToolTip("快捷键默认 R")
        frame_back_step_action.triggered.connect(self._on_frame_back_step)
        play_menu.addAction(frame_back_step_action)

        # 字幕/音频延迟
        sub_delay_up_action = QAction("字幕延迟 +0.5s", self)
        sub_delay_up_action.triggered.connect(lambda: self._on_sub_delay(500))
        play_menu.addAction(sub_delay_up_action)

        sub_delay_down_action = QAction("字幕延迟 -0.5s", self)
        sub_delay_down_action.triggered.connect(lambda: self._on_sub_delay(-500))
        play_menu.addAction(sub_delay_down_action)

        audio_delay_up_action = QAction("音频延迟 +0.5s", self)
        audio_delay_up_action.triggered.connect(lambda: self._on_audio_delay(500))
        play_menu.addAction(audio_delay_up_action)

        audio_delay_down_action = QAction("音频延迟 -0.5s", self)
        audio_delay_down_action.triggered.connect(lambda: self._on_audio_delay(-500))
        play_menu.addAction(audio_delay_down_action)

        play_menu.addSeparator()

        # 组管理器
        group_manager_action = QAction("组管理器(&G)", self)
        group_manager_action.triggered.connect(self._on_group_manager)
        play_menu.addAction(group_manager_action)
        
        play_menu.addSeparator()
        
        # 书签
        bookmark_add_action = QAction("添加书签(&B)", self)
        bookmark_add_action.setShortcut("Ctrl+B")
        bookmark_add_action.triggered.connect(self._on_add_bookmark)
        play_menu.addAction(bookmark_add_action)
        
        bookmark_list_action = QAction("书签列表(&K)", self)
        bookmark_list_action.setShortcut("Ctrl+K")
        bookmark_list_action.triggered.connect(self._on_show_bookmarks)
        play_menu.addAction(bookmark_list_action)
        
        # 视图菜单
        view_menu = menubar.addMenu("视图(&V)")
        
        playlist_action = QAction("显示/隐藏播放列表(&P)", self)
        playlist_action.setShortcut("Ctrl+L")
        playlist_action.triggered.connect(self._toggle_playlist)
        view_menu.addAction(playlist_action)
        
        # 工具菜单
        tools_menu = menubar.addMenu("工具(&T)")
        self._tools_menu = tools_menu
        
        screenshot_action = QAction("截图(&S)", self)
        screenshot_action.setShortcut("F12")
        screenshot_action.triggered.connect(self._on_screenshot)
        tools_menu.addAction(screenshot_action)
        
        tools_menu.addSeparator()
        
        settings_action = QAction("设置(&S)", self)
        settings_action.setShortcut("Ctrl+,")
        settings_action.triggered.connect(self._on_settings)
        tools_menu.addAction(settings_action)
        
        # 插件菜单
        plugins_menu = menubar.addMenu("插件(&L)")
        self._plugins_menu = plugins_menu
        
        manage_action = QAction("插件管理(&M)", self)
        manage_action.triggered.connect(self._on_plugin_manager)
        plugins_menu.addAction(manage_action)
        
        plugins_menu.addSeparator()
        self._plugins_separator = plugins_menu.addSeparator()
        
        # 帮助菜单
        help_menu = menubar.addMenu("帮助(&H)")
        
        about_action = QAction("关于(&A)", self)
        about_action.triggered.connect(self._on_about)
        help_menu.addAction(about_action)
    
    def _setup_video_output(self):
        """设置视频输出"""
        # 延迟设置，确保窗口已创建
        QTimer.singleShot(100, self._apply_video_output)
    
    def _apply_video_output(self):
        """应用视频输出设置"""
        try:
            hwnd = int(self._video_widget.winId())
            self._player.set_hwnd(hwnd)
        except Exception as e:
            print(f"Failed to set video output: {e}")
    
    def _connect_signals(self):
        """连接信号"""
        # 控制栏
        self._control_bar.play_clicked.connect(self._on_play)
        self._control_bar.pause_clicked.connect(self._on_pause)
        self._control_bar.stop_clicked.connect(self._on_stop)
        self._control_bar.seek_requested.connect(self._on_seek)
        self._control_bar.volume_changed.connect(self._on_volume_changed)
        self._control_bar.speed_changed.connect(self._on_speed_changed)
        self._control_bar.next_clicked.connect(self._on_next)
        self._control_bar.previous_clicked.connect(self._on_previous)
        self._control_bar.fullscreen_clicked.connect(self._toggle_fullscreen)
        self._control_bar.loop_changed.connect(self._on_loop_changed)
        self._control_bar.shuffle_toggled.connect(self._on_shuffle_toggled)
        self._control_bar.mute_toggled.connect(self._toggle_mute)
        
        # 播放列表
        self._playlist_view.item_selected.connect(self._play_at_index)
        self._playlist_view.files_dropped.connect(self._on_files_dropped)
        self._playlist_view.set_video_shortcut_requested.connect(self._on_set_video_shortcut)
        self._playlist_view.clear_video_shortcut_requested.connect(self._on_clear_video_shortcut)
        self._playlist_view.group_move_requested.connect(self._on_move_to_group)
        self._playlist_view.replace_requested.connect(self._on_replace_video)
        self._playlist_view.group_move_requested.connect(self._on_move_to_group)
        
        # 视频控件
        self._video_widget.double_clicked.connect(self._toggle_fullscreen)
        self._video_widget.key_pressed.connect(self._on_key_pressed)
        self._video_widget.right_clicked.connect(self._show_video_context_menu)
        self._video_widget.wheel_scrolled.connect(self._on_wheel_scrolled)
        self._video_widget.left_clicked.connect(self._on_video_clicked)
        
        # 事件总线（记录 handler 以便 closeEvent 退订）
        self._event_handlers = [
            (EventType.STATE_CHANGED, self._on_state_changed),
            (EventType.POSITION_CHANGED, self._on_position_changed),
            (EventType.DURATION_CHANGED, self._on_duration_changed),
            (EventType.MEDIA_ENDED, self._on_media_ended),
            (EventType.MEDIA_ERROR, self._on_media_error),
        ]
        for et, handler in self._event_handlers:
            self._event_bus.subscribe(et, handler)
    
    def _apply_theme(self):
        """应用主题（QSS + 控件图标配色）"""
        theme_name = self._config.get("general.theme", "dark")
        theme = Theme.DARK if theme_name == "dark" else Theme.LIGHT
        self.setStyleSheet(get_theme_style(theme))
        # 图标是按主题色渲染的位图，换主题必须重新着色
        try:
            self._control_bar.apply_theme(theme)
        except Exception as e:
            _log.warning("control bar theme apply failed: %s", e)
        try:
            self._playlist_view.apply_theme(theme)
        except Exception as e:
            _log.warning("playlist view theme apply failed: %s", e)
    
    @staticmethod
    def _set_dark_titlebar(hwnd: int, dark: bool):
        """设置 Windows 标题栏暗色/亮色"""
        import sys
        if sys.platform != "win32" or hwnd == 0:
            return
        try:
            import ctypes
            value = 1 if dark else 0
            # Win10 2004+ = 20, Win10 1809-1909 = 19
            for attr in (20, 19):
                try:
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attr,
                        ctypes.byref(ctypes.c_int(value)),
                        ctypes.sizeof(ctypes.c_int))
                    return
                except Exception:
                    continue
        except Exception:
            pass
    
    def _load_plugins(self):
        """加载插件"""
        self._plugin_manager.set_api(self._plugin_api)
        self._plugin_manager.discover_plugins()
        
        enabled_plugins = self._config.get("plugins.enabled", {})
        self._plugin_manager.load_enabled_plugins(enabled_plugins)
    
    def _load_video_filters(self):
        """加载视频滤镜配置"""
        brightness = self._config.get("player.video_filters.brightness", 0)
        contrast = self._config.get("player.video_filters.contrast", 0)
        saturation = self._config.get("player.video_filters.saturation", 0)
        hue = self._config.get("player.video_filters.hue", 0)
        
        self._player.set_brightness(brightness)
        self._player.set_contrast(contrast)
        self._player.set_saturation(saturation)
        self._player.set_hue(hue)
    
    def _save_video_filters(self):
        """保存视频滤镜配置"""
        self._config.set("player.video_filters.brightness", self._player.get_brightness())
        self._config.set("player.video_filters.contrast", self._player.get_contrast())
        self._config.set("player.video_filters.saturation", self._player.get_saturation())
        self._config.set("player.video_filters.hue", self._player.get_hue())
        self._config.save()
    
    def _load_player_state_config(self):
        """加载播放器状态配置（不触发播放，仅保存到恢复变量）"""
        volume = self._config.get("player.last_state.volume", 80)
        speed = self._config.get("player.last_state.speed", 1.0)

        self._player.set_volume(volume)
        self._player.set_speed(speed)
        self._player.set_muted(bool(self._config.get("player.last_state.muted", False)))
        
        # 保存恢复信息，延迟到 showEvent 后执行
        if self._config.get("general.restore_position", True):
            self._restore_file = self._config.get("player.last_state.file_path", "") or None
            self._restore_position = self._config.get("player.last_state.position", 0)
            self._restore_playlist_path = self._config.get("player.last_state.playlist_path", "") or None
    
    def _save_player_state(self):
        """保存播放器状态"""
        self._config.set("player.last_state.volume", self._player.get_volume())
        self._config.set("player.last_state.speed", self._player.get_speed())
        self._config.set("player.last_state.muted", self._player.is_muted())
        
        # 记住播放位置
        if self._config.get("general.restore_position", True):
            current_item = self._playlist_manager.current_item
            if current_item:
                self._config.set("player.last_state.file_path", current_item.file_path)
                self._config.set("player.last_state.position", self._player.get_position())
                if self._current_playlist_path:
                    self._config.set("player.last_state.playlist_path", self._current_playlist_path)
        self._config.save()
    
    def _show_video_context_menu(self, pos):
        """显示视频右键菜单"""
        menu = QMenu(self)
        
        action_info = QAction("媒体信息", self)
        action_info.triggered.connect(self._on_show_media_info)
        menu.addAction(action_info)
        
        menu.addSeparator()
        
        action_screenshot = QAction("截图", self)
        action_screenshot.setShortcut("F12")
        action_screenshot.triggered.connect(self._on_screenshot)
        menu.addAction(action_screenshot)
        
        menu.addSeparator()
        
        action_add_bookmark = QAction("添加书签", self)
        action_add_bookmark.triggered.connect(self._on_add_bookmark)
        menu.addAction(action_add_bookmark)
        
        action_bookmark_list = QAction("书签列表", self)
        action_bookmark_list.triggered.connect(self._on_show_bookmarks)
        menu.addAction(action_bookmark_list)
        
        # 动态添加插件右键菜单项
        if self._context_menu_items:
            menu.addSeparator()
            
            # 按 menu_path 分组
            grouped_items: dict[str, list[tuple[str, Callable]]] = {}
            for entry in self._context_menu_items:
                if entry is None:
                    continue  # 已被插件卸载移除的条目
                menu_path, text, callback = entry
                if menu_path not in grouped_items:
                    grouped_items[menu_path] = []
                grouped_items[menu_path].append((text, callback))
            
            # 添加菜单
            for menu_path, items in grouped_items.items():
                if menu_path:
                    sub_menu = menu.addMenu(menu_path)
                    for text, callback in items:
                        action = QAction(text, self)
                        action.triggered.connect(callback)
                        sub_menu.addAction(action)
                else:
                    for text, callback in items:
                        action = QAction(text, self)
                        action.triggered.connect(callback)
                        menu.addAction(action)
        
        menu.exec(pos)
    
    def add_plugin_menu_item(self, menu_path: str, text: str, callback):
        """添加插件菜单项
        
        Args:
            menu_path: 菜单路径，支持以下格式：
                - "segment" -> 添加到工具菜单下的 segment 子菜单
                - "play" -> 添加到播放菜单
                - "play/segment" -> 添加到播放菜单下的 segment 子菜单
                - "tools/segment" -> 添加到工具菜单下的 segment 子菜单
            text: 菜单项文本
            callback: 点击回调
        """
        parts = menu_path.split("/")
        
        # 判断顶级菜单
        if parts[0] == "play":
            current_menu = self._play_menu
            parts = parts[1:]  # 移除 "play" 前缀
        elif parts[0] == "tools":
            current_menu = self._tools_menu
            parts = parts[1:]  # 移除 "tools" 前缀
        else:
            # 默认添加到工具菜单
            current_menu = self._tools_menu
        
        # 创建子菜单
        for part in parts:
            if part not in self._plugin_menu_items:
                new_menu = current_menu.addMenu(part)
                self._plugin_menu_items[part] = new_menu
            current_menu = self._plugin_menu_items[part]
        
        action = QAction(text, self)
        action.triggered.connect(callback)
        current_menu.addAction(action)
        return action
    
    def add_plugin_checkable_menu_item(self, menu_path: str, text: str, callback, checked: bool = False):
        """添加插件可勾选菜单项
        
        Args:
            menu_path: 菜单路径
            text: 菜单项文本
            callback: 点击回调，接收 checked: bool 参数
            checked: 初始勾选状态
        """
        parts = menu_path.split("/")
        
        # 判断顶级菜单
        if parts[0] == "play":
            current_menu = self._play_menu
            parts = parts[1:]
        elif parts[0] == "tools":
            current_menu = self._tools_menu
            parts = parts[1:]
        else:
            current_menu = self._tools_menu
        
        # 创建子菜单
        for part in parts:
            if part not in self._plugin_menu_items:
                new_menu = current_menu.addMenu(part)
                self._plugin_menu_items[part] = new_menu
            current_menu = self._plugin_menu_items[part]
        
        action = QAction(text, self)
        action.setCheckable(True)
        action.setChecked(checked)
        action.triggered.connect(callback)
        current_menu.addAction(action)
        
        return action
    
    def add_plugin_context_menu_item(self, menu_path: str, text: str, callback):
        """添加插件右键菜单项
        
        返回一个占位 QAction（用于 remove_action 识别），实际右键菜单
        在弹出时根据 _context_menu_items 动态构建。
        """
        self._context_menu_items.append((menu_path, text, callback))
        # 返回占位 action 用于登记/移除
        action = QAction(text, self)
        action.setProperty("_ctx_menu_idx", len(self._context_menu_items) - 1)
        return action
    
    def add_plugin_shortcut(self, config_name: str, default_key: str, action: str, 
                            callback: Callable, display_name: str = None) -> None:
        """添加插件快捷键
        
        Args:
            config_name: 配置名称（用于 config.toml 中的 shortcuts 部分）
            default_key: 默认快捷键（如 "T", "Ctrl+Shift+M"）
            action: 动作名称（用于 CUSTOM 事件）
            callback: 快捷键触发时的回调函数
            display_name: 显示名称（用于设置对话框，如果为 None 则使用 action）
        """
        self._plugin_shortcuts[config_name] = (action, display_name or action, callback)
        # 设置默认值（如果 config 中没有配置）
        if self._config.get(f"shortcuts.{config_name}") is None:
            self._config.set(f"shortcuts.{config_name}", default_key)
    
    def remove_plugin_shortcut(self, config_name: str) -> None:
        """移除插件快捷键"""
        self._plugin_shortcuts.pop(config_name, None)
    
    def remove_plugin_context_menu_item(self, action) -> None:
        """根据占位 action 移除右键菜单项"""
        try:
            idx = action.property("_ctx_menu_idx")
            if idx is not None and 0 <= idx < len(self._context_menu_items):
                self._context_menu_items[idx] = None  # 置空，避免索引错位
        except Exception:
            pass

    # === 视频快捷键 ===

    def _on_set_video_shortcut(self, row_index: int, file_path: str):
        file_name = os.path.basename(file_path)
        reserved = self._get_all_reserved_shortcuts()
        dlg = VideoShortcutDialog(file_name, reserved, self)
        if dlg.exec() != VideoShortcutDialog.DialogCode.Accepted:
            dlg.deleteLater()
            return
        shortcut_name = dlg.shortcut_name()
        dlg.deleteLater()
        old_sc = None
        for sc, p in list(self._video_shortcuts.items()):
            if p == file_path:
                old_sc = sc
                break
        if old_sc:
            del self._video_shortcuts[old_sc]
        self._video_shortcuts[shortcut_name] = file_path
        self._config.set("video_shortcuts", self._video_shortcuts)
        self._config.save()
        # 同步内嵌到播放列表条目
        self._write_embedded_shortcut(file_path, shortcut_name)
        self._sync_video_shortcuts_to_playlist()

    def _on_clear_video_shortcut(self, file_path: str):
        to_remove = None
        for sc, p in self._video_shortcuts.items():
            if p == file_path:
                to_remove = sc
                break
        if to_remove:
            del self._video_shortcuts[to_remove]
            self._config.set("video_shortcuts", self._video_shortcuts)
            self._config.save()
        # 同步清除内嵌
        self._write_embedded_shortcut(file_path, "")
        self._sync_video_shortcuts_to_playlist()

    def _on_replace_video(self, row_index: int):
        """把选中条目的文件替换为另一个视频

        继承：组、视频快捷键（config 里的映射同步改指新文件）；
        书签：新旧视频时长相同（容差 1s）才继承，否则清空并二次确认。
        """
        items = self._playlist_manager.get_items()
        if not (0 <= row_index < len(items)):
            return
        old_item = items[row_index]
        old_path = old_item.file_path

        new_path, _ = QFileDialog.getOpenFileName(
            self, "替换视频", os.path.dirname(old_path) or "",
            "媒体文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm *.m4v *.ts "
            "*.mts *.m2ts *.vob *.ogv *.3gp *.mp3 *.wav *.flac *.aac *.ogg "
            "*.wma *.m4a);;所有文件 (*)"
        )
        if not new_path:
            return
        if os.path.normcase(os.path.normpath(new_path)) == \
                os.path.normcase(os.path.normpath(old_path)):
            self.statusBar().showMessage("新旧文件相同，未做替换", 3000)
            return
        duplicate = self._playlist_manager.find_by_path(new_path)
        if duplicate >= 0 and duplicate != row_index:
            QMessageBox.warning(self, "替换视频",
                                "该文件已在播放列表中，请先移除原有条目。")
            return

        old_bookmarks = list(old_item.bookmarks or [])
        keep_bookmarks = False
        note = ""
        if old_bookmarks:
            old_duration = probe_duration(old_path)
            new_duration = probe_duration(new_path)
            if durations_match(old_duration, new_duration):
                keep_bookmarks = True
                note = f"，{len(old_bookmarks)} 个书签已继承"
            else:
                answer = QMessageBox.question(
                    self, "替换视频",
                    f"时长不同（原 {self._format_duration_text(old_duration)} → "
                    f"新 {self._format_duration_text(new_duration)}），"
                    f"该条目的 {len(old_bookmarks)} 个书签不会继承。\n\n仍要替换吗？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return

        if not self._playlist_manager.replace_item(
                row_index, new_path, keep_bookmarks=keep_bookmarks):
            QMessageBox.warning(self, "替换视频", "替换失败，详见日志。")
            return

        self._remap_video_shortcut(old_path, new_path)
        self._playlist_view.refresh()
        self.statusBar().showMessage(
            f"已替换为: {os.path.basename(new_path)}{note}", 4000)

        # 替换的就是正在播放的条目：切到新文件，避免「列表指向 A 却在放 B」
        if row_index == self._playlist_manager.current_index and \
                self._player.get_duration() > 0:
            self._play_at_index(row_index)

    def _remap_video_shortcut(self, old_path: str, new_path: str):
        """条目路径变化后，把指向旧路径的视频快捷键改指新路径并落盘"""
        old_norm = os.path.normcase(os.path.normpath(old_path))
        changed = False
        for name, path in list(self._video_shortcuts.items()):
            if os.path.normcase(os.path.normpath(path)) == old_norm:
                self._video_shortcuts[name] = new_path
                changed = True
        if changed:
            self._config.set("video_shortcuts", self._video_shortcuts)
            self._config.save()
        self._sync_video_shortcuts_to_playlist()

    def _format_duration_text(self, seconds) -> str:
        """秒 → mm:ss / HH:MM:SS（未知时长显示「未知」）"""
        if not seconds:
            return "未知"
        return self._format_time(int(round(seconds * 1000)))

    def _write_embedded_shortcut(self, file_path: str, shortcut: str):
        """把视频快捷键写入播放列表条目内嵌并保存（条目不存在或未变化则跳过）"""
        item = self._playlist_manager.find_item(file_path)
        if item is None or item.shortcut == shortcut:
            return
        item.shortcut = shortcut
        try:
            self._playlist_manager.save()
        except Exception:
            pass

    def _sync_shortcuts_from_playlist(self):
        """加载播放列表后双向同步视频快捷键（内嵌 <-> config 全局）

        - embedded -> config：config 丢失（如版本更新重置）后从列表恢复；
        - config -> embedded：让列表文件自包含，可整体迁移。
        冲突时 config 现有值优先（保留 config，清除条目内嵌）。
        """
        items = self._playlist_manager.get_items()
        config_changed = False
        playlist_changed = False

        # embedded -> config
        for item in items:
            if not item.shortcut:
                continue
            existing = self._video_shortcuts.get(item.shortcut)
            if existing is None:
                self._video_shortcuts[item.shortcut] = item.file_path
                config_changed = True
            elif os.path.normcase(existing) != os.path.normcase(item.file_path):
                # key 已指向其它视频：config 优先，释放条目内嵌
                item.shortcut = ""
                playlist_changed = True

        # config -> embedded
        for item in items:
            if item.shortcut:
                continue
            for sc, p in self._video_shortcuts.items():
                if os.path.normcase(p) == os.path.normcase(item.file_path):
                    item.shortcut = sc
                    playlist_changed = True
                    break

        if config_changed:
            self._config.set("video_shortcuts", self._video_shortcuts)
            self._config.save()
        if playlist_changed:
            try:
                self._playlist_manager.save()
            except Exception:
                pass
        self._sync_video_shortcuts_to_playlist()

    def _get_all_reserved_shortcuts(self) -> set[str]:
        reserved: set[str] = set()
        for key_name in ("play_pause", "stop", "seek_forward", "seek_backward",
                          "long_seek_forward", "long_seek_backward",
                          "volume_up", "volume_down", "mute", "fullscreen",
                          "fullscreen_exit", "next", "previous", "screenshot",
                          "frame_step", "frame_back_step",
                          "sub_delay_up", "sub_delay_down",
                          "audio_delay_up", "audio_delay_down",
                          "play_timer_toggle", "play_timer_reset"):
            val = self._config.get(f"shortcuts.{key_name}", "")
            if val:
                reserved.add(val)
        for config_name in self._plugin_shortcuts:
            val = self._config.get(f"shortcuts.{config_name}", "")
            if val:
                reserved.add(val)
        reserved.update(self._video_shortcuts.keys())
        return reserved

    def _sync_video_shortcuts_to_playlist(self):
        self._playlist_view.set_video_shortcuts_map(self._video_shortcuts)

    # === 播放控制 ===
    
    def _on_open_file(self):
        """打开文件"""
        file, _ = QFileDialog.getOpenFileName(
            self,
            "选择媒体文件",
            "",
            "媒体文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm *.m4v *.ts *.mp3 *.wav *.flac *.aac *.ogg);;所有文件 (*)"
        )
        if file:
            self._open_and_play(file)
    
    def _on_open_multiple(self):
        """打开多个文件"""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择媒体文件",
            "",
            "媒体文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm *.m4v *.ts *.mp3 *.wav *.flac *.aac *.ogg);;所有文件 (*)"
        )
        if files:
            new_files = self._on_files_dropped(files)
            # 播放本次新添加的第一个文件（找不到时退回当前项）
            if new_files:
                index = self._playlist_manager.find_by_path(new_files[0])
                if index >= 0:
                    self._play_at_index(index)
    
    def _on_move_to_group(self, row: int, group_name: str):
        """把播放列表条目加入/移动到指定组（"" = 移出组）"""
        if self._playlist_manager.move_to_group(row, group_name):
            if group_name:
                self.statusBar().showMessage(f"已加入组: {group_name}", 3000)
            else:
                self.statusBar().showMessage("已移出组", 3000)
            # 行号可能因物理移动而变化，刷新视图
            self._playlist_view.refresh()

    def _on_save_playlist(self):
        """保存播放列表"""
        file, _ = QFileDialog.getSaveFileName(
            self,
            "保存播放列表",
            "",
            "JSON 文件 (*.json);;所有文件 (*)"
        )
        if file:
            self._playlist_manager.save(file)
            self.statusBar().showMessage(f"播放列表已保存: {file}", 3000)
    
    def _on_load_playlist(self):
        """加载播放列表"""
        file, _ = QFileDialog.getOpenFileName(
            self,
            "加载播放列表",
            "",
            "JSON 文件 (*.json);;所有文件 (*)"
        )
        if file:
            if self._playlist_manager.load(file):
                self._current_playlist_path = file
                self._sync_shortcuts_from_playlist()
                self._playlist_view.refresh()
                self.statusBar().showMessage(f"播放列表已加载: {file}", 3000)
            else:
                QMessageBox.warning(self, "错误", "无法加载播放列表文件")
    
    def _load_recent_files(self):
        """加载最近打开文件列表"""
        recent_files = self._config.get("recent.files", [])
        self._recent_menu.clear()
        
        if not recent_files:
            action = QAction("无最近文件", self)
            action.setEnabled(False)
            self._recent_menu.addAction(action)
        else:
            for file in recent_files:
                action = QAction(file, self)
                action.triggered.connect(lambda checked, f=file: self._open_and_play(f))
                self._recent_menu.addAction(action)
            
            self._recent_menu.addSeparator()
            clear_action = QAction("清除列表", self)
            clear_action.triggered.connect(self._on_clear_recent)
            self._recent_menu.addAction(clear_action)
    
    def _add_to_recent(self, file_path: str):
        """添加到最近打开列表"""
        recent_files = self._config.get("recent.files", [])
        
        # 如果已存在，先移除
        if file_path in recent_files:
            recent_files.remove(file_path)
        
        # 添加到开头
        recent_files.insert(0, file_path)
        
        # 限制数量
        max_count = self._config.get("recent.max_count", 20)
        recent_files = recent_files[:max_count]
        
        # 保存配置
        self._config.set("recent.files", recent_files)
        
        # 刷新菜单
        self._load_recent_files()
    
    def _remove_from_recent(self, file_path: str):
        """从最近打开列表中移除"""
        recent_files = self._config.get("recent.files", [])
        if file_path in recent_files:
            recent_files.remove(file_path)
            self._config.set("recent.files", recent_files)
            self._load_recent_files()
    
    def _on_clear_recent(self):
        """清除最近打开列表"""
        self._config.set("recent.files", [])
        self._load_recent_files()
        self.statusBar().showMessage("最近文件列表已清除", 3000)
    
    def _on_files_dropped(self, files: list[str]) -> list[str]:
        """文件拖放（按绝对路径去重），返回本次实际新增的文件路径列表"""
        existing = {os.path.normcase(p) for p in self._playlist_manager.get_playlist()}
        seen = set()
        new_files = []
        for p in files:
            key = os.path.normcase(p)
            if key not in existing and key not in seen:
                seen.add(key)
                new_files.append(p)
        if new_files:
            self._playlist_manager.add_multiple(new_files)
            self._playlist_view.refresh()
        return new_files
    
    def _open_and_play(self, file_path: str):
        """打开并播放文件"""
        # 检查文件是否存在
        if not os.path.exists(file_path):
            QMessageBox.warning(
                self,
                "文件不存在",
                f"无法找到文件：\n{file_path}\n\n文件可能已被移动或删除。"
            )
            self._remove_from_recent(file_path)
            return

        # 添加到最近打开列表
        self._add_to_recent(file_path)

        # 切换前保存当前播放状态，避免异常退出丢失位置
        self._save_player_state()

        # 确保文件在播放列表中
        index = self._playlist_manager.find_by_path(file_path)
        if index == -1:
            index = self._playlist_manager.add(file_path)

        # 直接播放，避开 _play_at_index 的 refresh() 链触发 itemDoubleClicked
        if self._player.open(file_path):
            self._playlist_manager.set_current(index)
            self._track_prefs_pending = True
            # 延迟 refresh 到事件循环下一轮，避免在事件栈内 clear 列表
            # 导致 use-after-free，同时保证播放列表立即更新显示
            QTimer.singleShot(0, self._playlist_view.refresh)
            self._player.play()
            self._status_label.setText(f"正在播放: {os.path.basename(file_path)}")
            self.setWindowTitle(f"Video Player Pro - {os.path.basename(file_path)}")
            self._video_widget.setFocus()
    
    def _play_at_index(self, index: int):
        """播放指定索引的媒体"""
        items = self._playlist_manager.get_items()
        if 0 <= index < len(items):
            # 切换前保存当前播放状态，避免异常退出丢失位置
            self._save_player_state()
            file_path = items[index].file_path
            if self._player.open(file_path):
                self._playlist_manager.set_current(index)
                self._track_prefs_pending = True
                # 延迟 refresh 到事件循环下一轮，避免在 itemDoubleClicked
                # 事件栈内 clear 列表导致 use-after-free
                QTimer.singleShot(0, self._playlist_view.refresh)
                self._player.play()
                
                self._status_label.setText(f"正在播放: {os.path.basename(file_path)}")
                
                # 更新窗口标题
                self.setWindowTitle(f"Video Player Pro - {os.path.basename(file_path)}")
                self._video_widget.setFocus()
    
    def _on_play(self):
        """播放"""
        state = self._player.state
        
        if state in (PlaybackState.IDLE, PlaybackState.ENDED, PlaybackState.OPENING):
            # 无文件或已结束 → 打开并播放第一个 / 当前
            if self._playlist_manager.length > 0:
                idx = self._playlist_manager.current_index
                self._play_at_index(idx if idx >= 0 else 0)
        elif state == PlaybackState.PAUSED:
            self._player.play()
    
    def _on_pause(self):
        """暂停"""
        self._player.pause()
    
    def _on_play_pause(self):
        """播放/暂停切换"""
        self._player.toggle_play_pause()
    
    def _on_stop(self):
        """停止"""
        self._player.stop()
    
    def _on_seek(self, position_ms: int):
        """跳转"""
        # 检查是否有视频在播放
        if self._player.get_duration() <= 0:
            return
        
        self._player.seek(position_ms)
    
    def _on_volume_changed(self, volume: int):
        """音量变化"""
        self._player.set_volume(volume)

        # 显示音量 OSD
        self._show_volume_osd(volume)

    def _toggle_mute(self):
        """静音切换（控制栏按钮与键盘 M 共用，使用 mpv mute，不改变音量值）"""
        muted = not self._player.is_muted()
        self._player.set_muted(muted)
        self._control_bar.set_muted_state(muted)
        if muted:
            self._player.show_osd("🔇 静音", duration=1500)
        else:
            self._show_volume_osd(self._player.get_volume())

    def _show_seek_osd(self, offset_ms: int):
        """显示快进/快退 OSD"""
        sign = "+" if offset_ms >= 0 else "-"
        seconds = abs(offset_ms) // 1000
        icon = "⏩" if offset_ms >= 0 else "⏪"
        self._player.show_osd(f"{icon} {sign}{seconds}s", duration=1000)
    
    def _on_speed_changed(self, speed: float):
        """速度变化"""
        self._player.set_speed(speed)
        self._player.show_osd(f"⏩ {speed}x", duration=2000)
    
    def _on_loop_changed(self, mode: str):
        """循环模式变化"""
        tips = {"none": "▶ 关闭循环", "single": "🔂 单曲循环",
                "all": "🔄 列表循环", "group": "👥 组内循环"}

        if mode == "group":
            item = self._playlist_manager.current_item
            if not item or not item.group:
                # 当前视频不属于任何组：警告并回退，不修改配置
                self.statusBar().showMessage(
                    "当前视频不属于任何组，组内循环无效", 4000)
                self._player.show_osd("⚠ 当前视频不属于任何组", duration=2500)
                prev_mode = self._config.get("playlist.loop_mode", "none")
                self._control_bar.update_loop(prev_mode)
                return
            self._player.show_osd(
                f"👥 组内循环: {item.group}", duration=2000)

        self._config.set("playlist.loop_mode", mode)
        if mode != "group":
            self._player.show_osd(tips.get(mode, ""), duration=2000)
    
    def _on_shuffle_toggled(self, enabled: bool):
        """随机播放切换"""
        self._config.set("playlist.shuffle", enabled)
        tip = "🔀 随机播放已开启" if enabled else "➡️ 随机播放已关闭"
        self._player.show_osd(tip, duration=2000)
    
    def _show_volume_osd(self, volume: int):
        """显示音量 OSD"""
        # 构建音量条
        bar_length = 20
        filled = int(volume / 100 * bar_length)
        bar = "█" * filled + "░" * (bar_length - filled)
        
        # 音量图标
        if volume == 0:
            icon = "🔇"
        elif volume < 30:
            icon = "🔈"
        elif volume < 70:
            icon = "🔉"
        else:
            icon = "🔊"
        
        text = f"{icon} {bar} {volume}%"
        
        # 使用 MPV OSD 显示
        self._player.show_osd(text, duration=2000)
    
    # === 音轨/字幕/滤镜/循环 ===
    
    def _on_audio_subtitle(self):
        """音轨/字幕设置"""
        from ui.dialogs import AudioSubtitleDialog
        dialog = AudioSubtitleDialog(self._plugin_api, self)
        dialog.exec()
        dialog.deleteLater()

    def _on_group_manager(self):
        """组管理器"""
        from ui.dialogs.group_manager_dialog import GroupManagerDialog
        dialog = GroupManagerDialog(self)
        dialog.exec()
        dialog.deleteLater()
        # 组颜色/成员可能在管理器中被调整，刷新列表视图
        self._playlist_view.refresh()
    
    def _on_video_filter(self):
        """视频滤镜设置"""
        from ui.dialogs import VideoFilterDialog
        dialog = VideoFilterDialog(self._plugin_api, self)
        dialog.exec()
        dialog.deleteLater()
        # 保存视频滤镜配置
        self._save_video_filters()
    
    def _on_set_ab_loop_a(self):
        """设置 AB 循环 A 点"""
        position = self._player.get_position()
        self._player.set_ab_loop(a_pos_ms=position)
        self._player.show_osd(f"🔄 A 点: {self._format_time(position)}", duration=2000)
    
    def _on_set_ab_loop_b(self):
        """设置 AB 循环 B 点"""
        position = self._player.get_position()
        self._player.set_ab_loop(b_pos_ms=position)
        self._player.show_osd(f"🔄 B 点: {self._format_time(position)}", duration=2000)
    
    def _on_clear_ab_loop(self):
        """清除 AB 循环"""
        self._player.clear_ab_loop()
        self._player.show_osd("🔄 循环已清除", duration=2000)

    def _on_frame_step(self):
        """逐帧前进"""
        if self._player.get_duration() <= 0:
            return
        self._player.frame_step()

    def _on_frame_back_step(self):
        """逐帧后退"""
        if self._player.get_duration() <= 0:
            return
        self._player.frame_back_step()

    def _on_sub_delay(self, delta_ms: int):
        """字幕延迟调整（步进 0.5s），OSD 显示累计延迟"""
        if self._player.get_duration() <= 0:
            return
        delay = max(-60000, min(60000, self._player.get_sub_delay() + delta_ms))
        self._player.set_sub_delay(delay)
        self._player.show_osd(f"字幕延迟: {delay / 1000:+.1f}s", duration=1500)

    def _on_audio_delay(self, delta_ms: int):
        """音频延迟调整（步进 0.5s），OSD 显示累计延迟"""
        if self._player.get_duration() <= 0:
            return
        delay = max(-60000, min(60000, self._player.get_audio_delay() + delta_ms))
        self._player.set_audio_delay(delay)
        self._player.show_osd(f"音频延迟: {delay / 1000:+.1f}s", duration=1500)
    
    # === 书签 ===
    
    def _on_add_bookmark(self):
        """添加书签"""
        current_media = self._plugin_api.get_current_media()
        if not current_media:
            self.statusBar().showMessage("请先播放视频", 3000)
            return
        
        position = self._player.get_position()
        
        # 弹出输入框
        from PyQt6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(
            self,
            "添加书签",
            "书签名称（可选）：",
            text=f"书签 {self._format_time(position)}"
        )
        
        if ok:
            bookmark = self._bookmark_manager.add_bookmark(
                current_media, position, name=name
            )
            self.statusBar().showMessage(
                f"书签已添加: {bookmark.name} @ {self._format_time(position)}", 
                3000
            )
    
    def _on_show_bookmarks(self):
        """显示书签列表"""
        current_media = self._plugin_api.get_current_media()
        if not current_media:
            self.statusBar().showMessage("请先播放视频", 3000)
            return
        
        from ui.dialogs import BookmarkDialog
        
        def on_bookmark_selected(position_ms: int):
            """跳转到书签位置"""
            self._player.seek(position_ms)
        
        dialog = BookmarkDialog(
            self._bookmark_manager,
            current_media,
            current_position=self._player.get_position(),
            format_time=self._format_time,
            parent=self
        )
        dialog.bookmark_selected.connect(on_bookmark_selected)
        dialog.exec()
        dialog.deleteLater()
    
    def _on_bookmark_prev(self):
        """跳转到上一个书签（按 position 倒序查找）"""
        current_media = self._plugin_api.get_current_media()
        if not current_media:
            self.statusBar().showMessage("请先播放视频", 2000)
            return
        bookmarks = self._bookmark_manager.get_bookmarks(current_media)
        if not bookmarks:
            self.statusBar().showMessage("当前视频无书签", 2000)
            return
        pos = self._player.get_position()
        # 倒序找第一个 position < pos
        for b in reversed(bookmarks):
            if b.position_ms < pos:
                self._player.seek(b.position_ms)
                self._player.show_osd(
                    f"🔖 {b.name} @ {self._format_time(b.position_ms)}", duration=2000)
                return
        self.statusBar().showMessage("已是最早的书签", 2000)
    
    def _on_bookmark_next(self):
        """跳转到下一个书签（按 position 正序查找）"""
        current_media = self._plugin_api.get_current_media()
        if not current_media:
            self.statusBar().showMessage("请先播放视频", 2000)
            return
        bookmarks = self._bookmark_manager.get_bookmarks(current_media)
        if not bookmarks:
            self.statusBar().showMessage("当前视频无书签", 2000)
            return
        pos = self._player.get_position()
        # 正序找第一个 position > pos
        for b in bookmarks:
            if b.position_ms > pos:
                self._player.seek(b.position_ms)
                self._player.show_osd(
                    f"🔖 {b.name} @ {self._format_time(b.position_ms)}", duration=2000)
                return
        self.statusBar().showMessage("已是最后的书签", 2000)
    
    def _on_next(self):
        """下一个"""
        index = self._playlist_manager.get_next_index()
        if index >= 0:
            self._play_at_index(index)
    
    def _on_previous(self):
        """上一个"""
        index = self._playlist_manager.get_previous_index()
        if index >= 0:
            self._play_at_index(index)
    
    def _on_screenshot(self):
        """截图"""
        save_dir = self._config.get("plugins.config.screenshot.save_directory", "./screenshots")
        fmt = self._config.get("plugins.config.screenshot.format", "png").lstrip(".")
        os.makedirs(save_dir, exist_ok=True)

        from datetime import datetime
        item = self._playlist_manager.current_item
        title = os.path.splitext(os.path.basename(item.file_path))[0] if item else "unknown"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{title}_{timestamp}.{fmt}"
        filepath = os.path.join(save_dir, filename)
        
        if self._player.capture_frame(filepath):
            self.statusBar().showMessage(f"截图已保存: {filename}", 3000)
        else:
            self.statusBar().showMessage("截图失败", 3000)
    
    def _on_show_media_info(self):
        """显示媒体信息"""
        from ui.dialogs import MediaInfoDialog
        dialog = MediaInfoDialog(self._player, self)
        dialog.exec()
        dialog.deleteLater()
    
    def _on_settings(self):
        """设置"""
        dialog = SettingsDialog(self, plugin_pages=self._plugin_settings_pages)
        dialog.settings_changed.connect(self._on_settings_changed)
        dialog.exec()
        dialog.deleteLater()
    
    def _on_settings_changed(self):
        """设置变化处理"""
        self._apply_theme()
        self._apply_osd_style_settings()

        # 通知插件/渲染器：OSD 样式已变，持久 OSD 需要立刻重画
        # （插件的定时刷新最长要等 1s，这里给到即时反馈）
        self._event_bus.emit(Event(
            type=EventType.OSD_STYLE_CHANGED,
            data={"reason": "settings"},
            source="main_window",
        ))
        theme = self._config.get("general.theme", "dark")
        QTimer.singleShot(200, lambda: self._set_dark_titlebar(int(self.winId()), theme == "dark"))

        # 注意：default_volume 仅作为启动音量，不在此处应用，
        # 避免打开设置点确定后把当前音量重置为默认值

        self.statusBar().showMessage("设置已更新", 3000)

    def _apply_osd_style_settings(self):
        """把 OSD 样式配置同步到渲染器（字体、字号缩放策略、当前屏幕 DPR）

        设置页改了字号缩放模式后立即生效：fixed 时字号恒定，window 时按
        窗口高度与参考高度之比缩放。
        """
        renderer = getattr(self, "_osd_renderer", None)
        if renderer is None:
            return
        renderer.set_font_family(self._config.get("osd.style.font_family", "Microsoft YaHei"))
        renderer.set_font_scale_mode(
            self._config.get("osd.style.font_scale_mode", "fixed"),
            self._config.get("osd.style.font_scale_reference_height", 1080),
        )
        try:
            screen = self._video_widget.screen()
            if screen is not None:
                renderer.set_device_pixel_ratio(screen.devicePixelRatio())
        except Exception:
            pass
    
    def _on_plugin_manager(self):
        """插件管理"""
        from ui.dialogs.plugin_manager_dialog import PluginManagerDialog
        dialog = PluginManagerDialog(self)
        dialog.exec()
        dialog.deleteLater()
    
    def _on_about(self):
        """关于"""
        QMessageBox.about(
            self,
            "关于 Video Player Pro",
            "Video Player Pro v1.0.0\n\n"
            "一个高度可定制的本地视频播放器\n\n"
            "技术栈:\n"
            "- PyQt6\n"
            "- python-mpv\n\n"
            "支持插件扩展，欢迎开发自定义插件！"
        )
    
    def _toggle_fullscreen(self):
        """切换全屏"""
        if self._is_fullscreen:
            # 退出全屏
            self._exit_fullscreen()
        else:
            # 进入全屏
            self._enter_fullscreen()
    
    def _enter_fullscreen(self):
        """进入全屏模式"""
        self._is_fullscreen = True
        
        # 隐藏 UI 元素
        self.menuBar().hide()
        self._toolbar.hide()
        self._playlist_view.hide()
        self.statusBar().hide()
        # 控制栏移入悬浮覆盖层，不占布局
        self._move_control_to_overlay()
        
        # 进入全屏
        self.showFullScreen()
        self._video_widget.setFocus()
        
        # 显示提示（3秒后自动隐藏）
        self._show_fullscreen_hint()
        
        # 启动鼠标位置检测定时器
        self._mouse_check_timer.start(100)
        
        self._event_bus.emit(Event(
            type=EventType.FULLSCREEN_ENTER,
            source="main_window"
        ))
    
    def _exit_fullscreen(self):
        """退出全屏模式"""
        self._is_fullscreen = False
        
        # 停止所有定时器
        self._hide_control_timer.stop()
        self._mouse_check_timer.stop()
        
        # 恢复显示 UI 元素
        self.showNormal()
        self.menuBar().show()
        self._toolbar.show()
        self._playlist_view.show()
        self.statusBar().show()
        self._restore_control_from_overlay()
        
        # 隐藏提示
        if self._fullscreen_hint:
            self._fullscreen_hint.hide()
        
        self._event_bus.emit(Event(
            type=EventType.FULLSCREEN_EXIT,
            source="main_window"
        ))
        self._video_widget.setFocus()
    
    def _move_control_to_overlay(self):
        """把控制栏移入全屏悬浮覆盖层（不占布局，视频不压缩）"""
        self._left_layout.removeWidget(self._control_bar)
        # 清空覆盖层布局，避免重复添加
        while self._fs_overlay_layout.count():
            item = self._fs_overlay_layout.takeAt(0)
        self._fs_overlay_layout.addStretch(1)
        self._fs_overlay_layout.addWidget(self._control_bar)
        self._control_bar.set_fullscreen_overlay(True)
        self._position_fullscreen_overlay()
        self._fs_overlay.raise_()
    
    def _restore_control_from_overlay(self):
        """把控制栏移回原布局并恢复主题样式"""
        self._fs_overlay_layout.removeWidget(self._control_bar)
        self._control_bar.setParent(self._left_widget)
        self._control_bar.set_fullscreen_overlay(False)
        self._left_layout.addWidget(self._control_bar)
        self._fs_overlay.hide()
        self._control_bar.show()
    
    def _position_fullscreen_overlay(self):
        """将全屏覆盖层定位到视频底部（全局坐标，跟随视频位置/尺寸）"""
        bar_h = max(90, self._control_bar.sizeHint().height())
        p = self._video_widget.mapToGlobal(QPoint(0, self._video_widget.height()))
        self._fs_overlay.setGeometry(
            p.x(), p.y() - bar_h,
            self._video_widget.width(), bar_h
        )
    
    def _show_fullscreen_hint(self):
        """显示全屏提示"""
        if self._fullscreen_hint:
            # 居中显示
            x = (self.width() - self._fullscreen_hint.width()) // 2
            y = self.height() - 100
            self._fullscreen_hint.move(x, y)
            self._fullscreen_hint.show()
            self._fullscreen_hint.raise_()  # 置于控制栏覆盖层之上
            
            # 3秒后自动隐藏
            QTimer.singleShot(3000, self._fullscreen_hint.hide)
    
    def _show_fullscreen_controls(self):
        """显示全屏控制栏（悬浮覆盖层）"""
        if not self._is_fullscreen:
            return
        
        self._position_fullscreen_overlay()
        self._fs_overlay.show()
        self._fs_overlay.raise_()
    
    def _hide_fullscreen_controls(self):
        """隐藏全屏控制栏"""
        if self._is_fullscreen:
            self._fs_overlay.hide()
    
    def _check_mouse_position(self):
        """检测鼠标位置（全屏模式下）"""
        if not self._is_fullscreen:
            return
        
        # 获取鼠标全局位置并转换为窗口坐标
        cursor_pos = QCursor.pos()
        local_pos = self.mapFromGlobal(cursor_pos)
        
        # 检测鼠标是否在窗口底部
        if local_pos.y() > self.height() - 100:
            # 鼠标在底部，显示控制栏并停止隐藏定时器
            if not self._fs_overlay.isVisible():
                self._show_fullscreen_controls()
            self._hide_control_timer.stop()
        else:
            # 鼠标离开底部，启动隐藏定时器
            if self._fs_overlay.isVisible() and not self._hide_control_timer.isActive():
                self._hide_control_timer.start(1000)
    
    def eventFilter(self, watched, event):
        """视频尺寸变化时跟随定位全屏覆盖层"""
        if (watched is self._video_widget and event.type() == QEvent.Type.Resize
                and self._is_fullscreen and self._fs_overlay.isVisible()):
            self._position_fullscreen_overlay()
        return super().eventFilter(watched, event)
    
    def _toggle_playlist(self):
        """切换播放列表显示"""
        self._playlist_view.setVisible(not self._playlist_view.isVisible())
    
    def _on_wheel_scrolled(self, delta: int):
        """鼠标滚轮事件 - 调整音量"""
        volume_step = self._config.get("player.volume_step", 5)
        current_volume = self._player.get_volume()
        
        if delta > 0:  # 向上滚动 - 增加音量
            new_volume = min(100, current_volume + volume_step)
        else:  # 向下滚动 - 减少音量
            new_volume = max(0, current_volume - volume_step)
        
        self._player.set_volume(new_volume)
        
        # 显示音量 OSD
        self._show_volume_osd(new_volume)
        # 同步控制栏（静音图标/滑块）
        self._control_bar.set_volume(new_volume)
    
    def _on_video_clicked(self):
        """视频区域左键点击 - 暂停/播放"""
        self._on_play_pause()
    
    # === 事件处理 ===
    
    def _on_state_changed(self, event: Event):
        """播放状态变化"""
        state = event.data["state"]
        self._control_bar.update_state(state)
        
        # 检查 OSD 是否启用
        osd_enabled = self._config.get("osd.enabled", True)
        playback_state_enabled = self._config.get("osd.types.playback_state.enabled", True)
        
        if state == PlaybackState.PLAYING:
            self._status_label.setText("正在播放")
            if osd_enabled and playback_state_enabled:
                self._player.show_osd("▶ 播放", duration=1000)
        elif state == PlaybackState.PAUSED:
            self._status_label.setText("已暂停")
            if osd_enabled and playback_state_enabled:
                self._player.show_osd("⏸ 暂停", duration=1000)
        elif state == PlaybackState.STOPPED:
            self._status_label.setText("已停止")
        elif state == PlaybackState.ENDED:
            self._status_label.setText("播放结束")
        elif state == PlaybackState.ERROR:
            self._status_label.setText("播放错误")
    
    def _on_position_changed(self, event: Event):
        """播放位置变化"""
        position = event.data["position"]
        self._control_bar.update_position(position)
    
    def _on_duration_changed(self, event: Event):
        """时长变化"""
        duration = event.data["duration"]
        self._control_bar.update_duration(duration)

        # 启动时恢复上次播放位置
        if self._pending_seek is not None and duration > 0:
            self._player.seek(self._pending_seek)
            self._pending_seek = None

        # 新媒体加载完成后恢复按文件记忆的轨道偏好
        if self._track_prefs_pending and duration > 0:
            self._track_prefs_pending = False
            self._apply_track_prefs()

    def _remember_track_pref(self, audio: int = None, subtitle: int = None):
        """把轨道选择写入当前播放条目（随播放列表持久化）"""
        item = self._playlist_manager.current_item
        if item is None:
            return
        changed = False
        if audio is not None and audio != item.audio_track:
            item.audio_track = int(audio)
            changed = True
        if subtitle is not None and subtitle != item.subtitle_track:
            item.subtitle_track = int(subtitle)
            changed = True
        if changed:
            try:
                self._playlist_manager.save()
            except Exception:
                pass

    def _apply_track_prefs(self):
        """新媒体加载后恢复该文件的轨道偏好"""
        item = self._playlist_manager.current_item
        if item is None:
            return
        if item.audio_track > 0:
            self._player.set_audio_track(item.audio_track)
        if item.subtitle_track != 0:
            # -1 = 上次关闭了字幕；>0 = 上次选择的字幕轨
            self._player.set_subtitle_track(item.subtitle_track)
    
    def _on_media_ended(self, event: Event):
        """媒体播放结束"""
        if self._config.get("playlist.auto_play_next", True):
            self._on_next()
            # 自动切到下一集后滚动到当前播放行（不影响用户对列表的选中）
            self._playlist_view.scroll_to_current()
    
    def _on_media_error(self, event: Event):
        """媒体错误"""
        error = event.data.get("error", "未知错误")
        
        # 状态栏统一提示（音频类警告额外弹状态栏消息，保持原行为）
        self._status_label.setText(f"错误: {error}")
        if "无音频设备" in error or "音频" in error:
            self.statusBar().showMessage(error, 5000)
    
    def _on_key_pressed(self, key: int, modifiers=None):
        """按键按下（从 config 读取快捷键映射）"""
        from PyQt6.QtCore import Qt

        if modifiers is None:
            modifiers = Qt.KeyboardModifier.NoModifier
        
        # 先发送 KEY_PRESSED 事件，插件可以拦截
        event = Event(
            type=EventType.KEY_PRESSED,
            data={"key": key, "modifiers": int(modifiers.value)},
            source="main_window"
        )
        self._event_bus.emit(event)
        if event.cancelled:
            return
        
        seek_step = self._config.get("player.seek_step_ms", 5000)
        long_seek_step = self._config.get("player.long_seek_step_ms", 30000)
        volume_step = self._config.get("player.volume_step", 5)

        # 从 config 读取快捷键绑定，fallback 到硬编码默认值
        def get_key(config_name, default):
            val = self._config.get(f"shortcuts.{config_name}", default)
            return self._key_name_to_code(val)
        
        key_play_pause = get_key("play_pause", "Space")
        key_stop = get_key("stop", "S")
        key_seek_forward = get_key("seek_forward", "Right")
        key_seek_backward = get_key("seek_backward", "Left")
        key_volume_up = get_key("volume_up", "Up")
        key_volume_down = get_key("volume_down", "Down")
        key_mute = get_key("mute", "M")
        key_fullscreen = get_key("fullscreen", "F")
        key_escape = get_key("fullscreen_exit", "Escape")
        key_next = get_key("next", "N")
        key_previous = get_key("previous", "P")
        key_screenshot = get_key("screenshot", "F12")
        key_frame_step = get_key("frame_step", "E")
        key_frame_back_step = get_key("frame_back_step", "R")
        
        # Play timer 快捷键（支持组合键 Ctrl+Shift+T）
        if self._check_compound_shortcut("play_timer_toggle", "Ctrl+Shift+T", key, modifiers):
            self._event_bus.emit(Event(
                type=EventType.CUSTOM,
                data={"action": "play_timer_toggle"},
                source="shortcut"
            ))
            return
        if self._check_compound_shortcut("play_timer_reset", "Ctrl+Alt+T", key, modifiers):
            self._event_bus.emit(Event(
                type=EventType.CUSTOM,
                data={"action": "play_timer_reset"},
                source="shortcut"
            ))
            return
        
        # 书签快捷键
        if self._check_compound_shortcut("bookmark_list", "Ctrl+K", key, modifiers):
            self._on_show_bookmarks()
            return
        if self._check_compound_shortcut("bookmark_prev", "Ctrl+[", key, modifiers):
            self._on_bookmark_prev()
            return
        if self._check_compound_shortcut("bookmark_next", "Ctrl+]", key, modifiers):
            self._on_bookmark_next()
            return

        # 长快进/快退（可自定义，默认 Ctrl+Right / Ctrl+Left，步长 long_seek_step_ms）
        if self._check_compound_shortcut("long_seek_forward", "Ctrl+Right", key, modifiers):
            self._player.seek_relative(long_seek_step)
            self._show_seek_osd(long_seek_step)
            return
        if self._check_compound_shortcut("long_seek_backward", "Ctrl+Left", key, modifiers):
            self._player.seek_relative(-long_seek_step)
            self._show_seek_osd(-long_seek_step)
            return

        # 字幕/音频延迟调整（步进 0.5s）
        if self._check_compound_shortcut("sub_delay_up", "Ctrl+Shift+]", key, modifiers):
            self._on_sub_delay(500)
            return
        if self._check_compound_shortcut("sub_delay_down", "Ctrl+Shift+[", key, modifiers):
            self._on_sub_delay(-500)
            return
        if self._check_compound_shortcut("audio_delay_up", "Ctrl+Alt+]", key, modifiers):
            self._on_audio_delay(500)
            return
        if self._check_compound_shortcut("audio_delay_down", "Ctrl+Alt+[", key, modifiers):
            self._on_audio_delay(-500)
            return
        
        # 插件快捷键
        for config_name, (action, display_name, callback) in self._plugin_shortcuts.items():
            default_key = self._config.get(f"shortcuts.{config_name}", "")
            if default_key and self._check_compound_shortcut(config_name, default_key, key, modifiers):
                self._event_bus.emit(Event(
                    type=EventType.CUSTOM,
                    data={"action": action},
                    source="shortcut"
                ))
                return

        # 视频快捷键
        mods_val = int(modifiers.value) if hasattr(modifiers, 'value') else 0
        for sc_name, file_path in self._video_shortcuts.items():
            exp_mods, exp_key = self._parse_shortcut(sc_name)
            if exp_key and key == exp_key and (exp_mods == 0 or (mods_val & exp_mods) == exp_mods):
                if os.path.exists(file_path):
                    self._open_and_play(file_path)
                    return

        if key == key_play_pause:
            self._on_play_pause()
        elif key == key_seek_forward:
            self._player.seek_relative(seek_step)
            self._show_seek_osd(seek_step)
        elif key == key_seek_backward:
            self._player.seek_relative(-seek_step)
            self._show_seek_osd(-seek_step)
        elif key == key_volume_up:
            volume = max(0, min(100, self._player.get_volume() + volume_step))
            self._player.set_volume(volume)
            self._show_volume_osd(volume)
            self._control_bar.set_volume(volume)
        elif key == key_volume_down:
            volume = max(0, min(100, self._player.get_volume() - volume_step))
            self._player.set_volume(volume)
            self._show_volume_osd(volume)
            self._control_bar.set_volume(volume)
        elif key == key_mute:
            self._toggle_mute()
        elif key == key_fullscreen:
            self._toggle_fullscreen()
        elif key == key_escape:
            if self._is_fullscreen:
                self._toggle_fullscreen()
        elif key == key_next:
            self._on_next()
        elif key == key_previous:
            self._on_previous()
        elif key == key_screenshot:
            self._on_screenshot()
        elif key == key_frame_step:
            self._on_frame_step()
        elif key == key_frame_back_step:
            self._on_frame_back_step()
    
    @staticmethod
    def _key_name_to_code(name: str) -> int:
        """将键名转换为 Qt.Key 码"""
        from PyQt6.QtCore import Qt
        key_map = {
            "Space": Qt.Key.Key_Space,
            "Return": Qt.Key.Key_Return, "Enter": Qt.Key.Key_Return,
            "Escape": Qt.Key.Key_Escape, "Esc": Qt.Key.Key_Escape,
            "Tab": Qt.Key.Key_Tab,
            "Backspace": Qt.Key.Key_Backspace,
            "Delete": Qt.Key.Key_Delete, "Del": Qt.Key.Key_Delete,
            "Insert": Qt.Key.Key_Insert, "Ins": Qt.Key.Key_Insert,
            "Home": Qt.Key.Key_Home, "End": Qt.Key.Key_End,
            "PageUp": Qt.Key.Key_PageUp, "PageDown": Qt.Key.Key_PageDown,
            "Left": Qt.Key.Key_Left, "Right": Qt.Key.Key_Right,
            "Up": Qt.Key.Key_Up, "Down": Qt.Key.Key_Down,
        }
        # 单字符键（字母、数字、符号）
        if len(name) == 1 and not name.isspace():
            return ord(name.upper())
        # F1-F12
        if name.upper().startswith("F") and name[1:].isdigit():
            fn = int(name[1:])
            if 1 <= fn <= 35:
                return getattr(Qt.Key, f"Key_F{fn}", 0)
        return key_map.get(name, 0)
    
    @staticmethod
    def _parse_shortcut(name: str):
        """解析组合键 "Ctrl+Shift+T" -> (modifiers_mask, key_code)"""
        from PyQt6.QtCore import Qt
        parts = name.split("+")
        key_name = parts[-1]
        mods = 0
        for p in parts[:-1]:
            if p == "Ctrl":  mods |= Qt.KeyboardModifier.ControlModifier.value
            elif p == "Shift": mods |= Qt.KeyboardModifier.ShiftModifier.value
            elif p == "Alt":  mods |= Qt.KeyboardModifier.AltModifier.value
        return mods, MainWindow._key_name_to_code(key_name)
    
    def _check_compound_shortcut(self, config_name: str, default: str, key: int, modifiers) -> bool:
        """检查组合键是否匹配配置中的快捷键"""
        raw = self._config.get(f"shortcuts.{config_name}", default)
        exp_mods, exp_key = self._parse_shortcut(raw)
        if exp_key == 0:
            return False
        actual_mods = int(modifiers.value)
        return key == exp_key and (exp_mods == 0 or (actual_mods & exp_mods) == exp_mods)
    
    def keyPressEvent(self, event: QKeyEvent):
        """按键事件"""
        self._on_key_pressed(event.key(), event.modifiers())
        super().keyPressEvent(event)
    
    def showEvent(self, event):
        """窗口首次显示后恢复播放位置"""
        super().showEvent(event)
        if not self._state_restored:
            self._state_restored = True
            QTimer.singleShot(200, self._restore_playback)
        # 延迟设置标题栏主题（需窗口完全显示后生效）
        theme = self._config.get("general.theme", "dark")
        QTimer.singleShot(300, lambda: self._set_dark_titlebar(int(self.winId()), theme == "dark"))
    
    def _restore_playback(self):
        """延迟恢复上次播放位置（窗口已就绪）"""
        if not self._restore_file:
            return
        
        # 如果保存了播放列表路径，先恢复整个播放列表
        if self._restore_playlist_path and os.path.exists(self._restore_playlist_path):
            self._playlist_manager.load(self._restore_playlist_path)
            self._current_playlist_path = self._restore_playlist_path
            self._sync_shortcuts_from_playlist()
            self._playlist_view.refresh()
            # 在播放列表中定位到保存的文件
            index = self._playlist_manager.find_by_path(self._restore_file)
            if index >= 0:
                self._play_at_index(index)
                self._pending_seek = self._restore_position
                self._arm_pending_seek_timeout()
                return
        
        # 没有播放列表或文件不在列表中，单独恢复文件
        if os.path.exists(self._restore_file):
            self._playlist_manager.add(self._restore_file)
            self._play_at_index(0)
            self._pending_seek = self._restore_position
            self._arm_pending_seek_timeout()
    
    def _arm_pending_seek_timeout(self):
        """为 _pending_seek 设置超时清理，避免恢复失败时永久残留
        
        若 5 秒内未消费（duration 事件未到或文件打开失败），
        清空 _pending_seek，防止下次任意媒体误跳到过期位置。
        """
        QTimer.singleShot(5000, self._clear_pending_seek)
    
    def _clear_pending_seek(self):
        """超时清理 _pending_seek"""
        if self._pending_seek is not None:
            self._pending_seek = None
    
    def _format_time(self, ms: int) -> str:
        """格式化时间"""
        if ms < 0:
            ms = 0
        seconds = ms // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
    
    def closeEvent(self, event: QCloseEvent):
        """关闭事件"""
        # 停止定时器，避免关闭后访问已销毁的子部件
        self._hide_control_timer.stop()

        # 释放时长探测实例（独立 mpv 句柄）
        try:
            shutdown_probe()
        except Exception:
            pass
        self._mouse_check_timer.stop()
        
        # 退订事件总线，避免单例 EventBus 持有已销毁对象的引用
        for et, handler in getattr(self, '_event_handlers', []):
            try:
                self._event_bus.unsubscribe(et, handler)
            except Exception:
                pass
        
        # 保存播放器状态和滤镜配置
        self._save_player_state()
        self._save_video_filters()

        # 保存播放列表（分组等操作可能未即时保存，退出时统一落盘）
        try:
            if self._playlist_manager.length > 0 or self._current_playlist_path:
                self._playlist_manager.save(self._current_playlist_path)
        except Exception as e:
            from core.logger import get_logger
            get_logger("main_window").error("保存播放列表失败: %s", e)
        
        # 先卸载插件
        self._plugin_manager.unload_all()
        
        # 释放播放器（非阻塞，后台线程处理）
        self._player.release()
        
        # 保存配置
        self._config.save()
        
        # 保存播放列表（如果有加载路径）
        if self._current_playlist_path:
            self._playlist_manager.save(self._current_playlist_path)
        
        event.accept()
