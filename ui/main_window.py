"""主窗口"""

import os
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QSplitter,
    QMenuBar, QMenu, QStatusBar, QLabel, QMessageBox, QFileDialog,
    QGraphicsOpacityEffect
)
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve
from PyQt6.QtGui import QAction, QKeyEvent, QCloseEvent, QCursor

from eventbus import EventBus, Event, EventType
from core.player import MPVPlayer, PlaybackState
from core.config import get_config
from core.playlist import get_playlist_manager
from plugins import PluginManager, PlayerAPI

from ui.widgets.video_widget import VideoWidget
from ui.widgets.control_bar import ControlBar
from ui.widgets.playlist_view import PlaylistView
from ui.styles.theme import Theme, get_theme_style
from ui.dialogs import SettingsDialog


class PlayerAPIImpl(PlayerAPI):
    """PlayerAPI 实现"""
    
    def __init__(self, player: MPVPlayer, window: 'MainWindow'):
        self._player = player
        self._window = window
        self._event_bus = EventBus()
        self._config = get_config()
        self._playlist_manager = get_playlist_manager()
    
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
    
    def get_playlist(self) -> list[str]:
        return self._playlist_manager.get_playlist()
    
    def add_to_playlist(self, file_path: str) -> None:
        self._playlist_manager.add(file_path)
    
    def remove_from_playlist(self, index: int) -> None:
        self._playlist_manager.remove(index)
    
    def play_at(self, index: int) -> None:
        self._window._play_at_index(index)
    
    def subscribe(self, event_type: EventType, handler, priority: int = 0) -> None:
        self._event_bus.subscribe(event_type, handler, priority)
    
    def unsubscribe(self, event_type: EventType, handler) -> None:
        self._event_bus.unsubscribe(event_type, handler)
    
    def emit_event(self, event_type: EventType, data: dict = None) -> None:
        self._event_bus.emit(Event(type=event_type, data=data or {}, source="plugin"))
    
    def add_menu_item(self, menu_path: str, text: str, callback) -> None:
        self._window.add_plugin_menu_item(menu_path, text, callback)
    
    def add_toolbar_button(self, text: str, icon: str = None, callback = None) -> None:
        pass  # TODO
    
    def add_settings_page(self, title: str, widget_factory) -> None:
        pass  # TODO
    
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
                 persistent: bool = False) -> str:
        """显示 OSD 信息"""
        from ui.widgets.osd_widget import OSDType
        osd_type_enum = OSDType(osd_type) if osd_type in [t.value for t in OSDType] else OSDType.CUSTOM
        return self._window._video_widget.show_osd(
            text=text, osd_type=osd_type_enum,
            x=x, y=y, alignment=alignment,
            duration=duration, show_progress=show_progress,
            progress_value=progress_value, progress_max=progress_max,
            persistent=persistent
        )
    
    def update_osd(self, osd_id: str,
                   text: str = None,
                   progress_value: int = None,
                   progress_max: int = None) -> None:
        """更新 OSD"""
        self._window._video_widget.update_osd(
            osd_id, text=text,
            progress_value=progress_value,
            progress_max=progress_max
        )
    
    def hide_osd(self, osd_id: str) -> None:
        """隐藏 OSD"""
        self._window._video_widget.hide_osd(osd_id)
    
    def clear_osd(self, osd_type: str = None) -> None:
        """清除 OSD"""
        from ui.widgets.osd_widget import OSDType
        if osd_type:
            osd_type_enum = OSDType(osd_type) if osd_type in [t.value for t in OSDType] else None
            self._window._video_widget.clear_osd(osd_type_enum)
        else:
            self._window._video_widget.clear_osd()


class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        
        self._event_bus = EventBus()
        self._config = get_config()
        self._player = MPVPlayer()
        self._playlist_manager = get_playlist_manager()
        
        self._plugin_api = PlayerAPIImpl(self._player, self)
        self._plugin_manager = PluginManager(self._plugin_api)
        
        self._is_fullscreen = False
        self._plugin_menu_items: dict[str, QMenu] = {}
        self._fullscreen_hint = None  # 全屏提示标签
        self._hide_control_timer = QTimer()  # 隐藏控制栏定时器
        self._hide_control_timer.setSingleShot(True)
        self._hide_control_timer.timeout.connect(self._hide_fullscreen_controls)
        
        # 全屏鼠标检测定时器
        self._mouse_check_timer = QTimer()
        self._mouse_check_timer.timeout.connect(self._check_mouse_position)
        
        self._init_ui()
        self._connect_signals()
        self._apply_theme()
        self._load_plugins()
    
    def _init_ui(self):
        """初始化界面"""
        self.setWindowTitle("Video Player Pro")
        self.setMinimumSize(600, 400)
        
        # 菜单栏
        self._create_menu_bar()
        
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
        
        # 播放列表
        self._playlist_view.item_selected.connect(self._play_at_index)
        self._playlist_view.files_dropped.connect(self._on_files_dropped)
        
        # 视频控件
        self._video_widget.double_clicked.connect(self._toggle_fullscreen)
        self._video_widget.key_pressed.connect(self._on_key_pressed)
        self._video_widget.right_clicked.connect(self._show_video_context_menu)
        self._video_widget.wheel_scrolled.connect(self._on_wheel_scrolled)
        self._video_widget.left_clicked.connect(self._on_video_clicked)
        
        # 事件总线
        self._event_bus.subscribe(EventType.STATE_CHANGED, self._on_state_changed)
        self._event_bus.subscribe(EventType.POSITION_CHANGED, self._on_position_changed)
        self._event_bus.subscribe(EventType.DURATION_CHANGED, self._on_duration_changed)
        self._event_bus.subscribe(EventType.MEDIA_ENDED, self._on_media_ended)
        self._event_bus.subscribe(EventType.MEDIA_ERROR, self._on_media_error)
    
    def _apply_theme(self):
        """应用主题"""
        theme = self._config.get("general.theme", "dark")
        if theme == "dark":
            self.setStyleSheet(get_theme_style(Theme.DARK))
    
    def _load_plugins(self):
        """加载插件"""
        self._plugin_manager.set_api(self._plugin_api)
        self._plugin_manager.discover_plugins()
        
        enabled_plugins = self._config.get("plugins.enabled", {})
        self._plugin_manager.load_enabled_plugins(enabled_plugins)
    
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
        
        menu.exec(pos)
    
    def add_plugin_menu_item(self, menu_path: str, text: str, callback):
        """添加插件菜单项"""
        parts = menu_path.split("/")
        current_menu = self._tools_menu
        
        for part in parts:
            if part not in self._plugin_menu_items:
                new_menu = current_menu.addMenu(part)
                self._plugin_menu_items[part] = new_menu
            current_menu = self._plugin_menu_items[part]
        
        action = QAction(text, self)
        action.triggered.connect(callback)
        current_menu.addAction(action)
    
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
            self._on_files_dropped(files)
            if files:
                self._play_at_index(0)
    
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
    
    def _on_files_dropped(self, files: list[str]):
        """文件拖放"""
        self._playlist_manager.add_multiple(files)
        self._playlist_view.refresh()
    
    def _open_and_play(self, file_path: str):
        """打开并播放文件"""
        # 检查文件是否存在
        if not os.path.exists(file_path):
            QMessageBox.warning(
                self,
                "文件不存在",
                f"无法找到文件：\n{file_path}\n\n文件可能已被移动或删除。"
            )
            # 从最近打开列表中移除
            self._remove_from_recent(file_path)
            return
        
        # 添加到最近打开列表
        self._add_to_recent(file_path)
        
        index = self._playlist_manager.find_by_path(file_path)
        if index == -1:
            index = self._playlist_manager.add(file_path)
            self._playlist_view.refresh()
        self._play_at_index(index)
    
    def _play_at_index(self, index: int):
        """播放指定索引的媒体"""
        items = self._playlist_manager.get_items()
        if 0 <= index < len(items):
            file_path = items[index].file_path
            if self._player.open(file_path):
                self._playlist_manager.set_current(index)
                self._playlist_view.refresh()
                self._playlist_view.set_current_index(index)
                self._player.play()
                
                self._status_label.setText(f"正在播放: {os.path.basename(file_path)}")
                
                # 更新窗口标题
                self.setWindowTitle(f"Video Player Pro - {os.path.basename(file_path)}")
    
    def _on_play(self):
        """播放"""
        if self._playlist_manager.current_item:
            self._player.play()
        elif self._playlist_manager.length > 0:
            self._play_at_index(0)
    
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
        self._player.seek(position_ms)
        
        # 显示跳转进度 OSD
        duration = self._player.get_duration()
        if duration > 0:
            progress = int(position_ms / duration * 100)
            text = f"⏭ {self._format_time(position_ms)} / {self._format_time(duration)}"
            self._video_widget.show_osd(
                text=text,
                osd_type="seek_progress",
                show_progress=True,
                progress_value=progress,
                progress_max=100
            )
    
    def _on_volume_changed(self, volume: int):
        """音量变化"""
        self._player.set_volume(volume)
        
        # 显示音量 OSD
        self._show_volume_osd(volume)
    
    def _on_speed_changed(self, speed: float):
        """速度变化"""
        self._player.set_speed(speed)
        
        # 显示速度 OSD
        self._video_widget.show_osd(
            text=f"⏩ {speed}x",
            osd_type="speed"
        )
    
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
        
        self._video_widget.show_osd(
            text=text,
            osd_type="volume",
            show_progress=True,
            progress_value=volume,
            progress_max=100
        )
    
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
        os.makedirs(save_dir, exist_ok=True)
        
        from datetime import datetime
        item = self._playlist_manager.current_item
        title = os.path.splitext(os.path.basename(item.file_path))[0] if item else "unknown"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{title}_{timestamp}.png"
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
    
    def _on_settings(self):
        """设置"""
        dialog = SettingsDialog(self)
        dialog.settings_changed.connect(self._on_settings_changed)
        dialog.exec()
    
    def _on_settings_changed(self):
        """设置变化处理"""
        # 应用主题
        self._apply_theme()
        
        # 更新播放器设置
        volume = self._config.get("player.default_volume", 80)
        self._player.set_volume(volume)
        
        self.statusBar().showMessage("设置已更新", 3000)
    
    def _on_plugin_manager(self):
        """插件管理"""
        # TODO: 实现插件管理对话框
        QMessageBox.information(self, "插件管理", "插件管理对话框尚未实现")
    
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
        self._control_bar.hide()
        self._playlist_view.hide()
        self.statusBar().hide()
        
        # 进入全屏
        self.showFullScreen()
        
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
        self._control_bar.show()
        self._playlist_view.show()
        self.statusBar().show()
        
        # 隐藏提示
        if self._fullscreen_hint:
            self._fullscreen_hint.hide()
        
        self._event_bus.emit(Event(
            type=EventType.FULLSCREEN_EXIT,
            source="main_window"
        ))
    
    def _show_fullscreen_hint(self):
        """显示全屏提示"""
        if self._fullscreen_hint:
            # 居中显示
            x = (self.width() - self._fullscreen_hint.width()) // 2
            y = self.height() - 100
            self._fullscreen_hint.move(x, y)
            self._fullscreen_hint.show()
            
            # 3秒后自动隐藏
            QTimer.singleShot(3000, self._fullscreen_hint.hide)
    
    def _show_fullscreen_controls(self):
        """显示全屏控制栏"""
        if not self._is_fullscreen:
            return
        
        self._control_bar.show()
    
    def _hide_fullscreen_controls(self):
        """隐藏全屏控制栏"""
        if self._is_fullscreen:
            self._control_bar.hide()
    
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
            if not self._control_bar.isVisible():
                self._control_bar.show()
            self._hide_control_timer.stop()
        else:
            # 鼠标离开底部，启动隐藏定时器
            if self._control_bar.isVisible() and not self._hide_control_timer.isActive():
                self._hide_control_timer.start(1000)
    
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
                self._video_widget.show_osd("▶ 播放", osd_type="playback_state")
        elif state == PlaybackState.PAUSED:
            self._status_label.setText("已暂停")
            if osd_enabled and playback_state_enabled:
                self._video_widget.show_osd("⏸ 暂停", osd_type="playback_state")
        elif state == PlaybackState.STOPPED:
            self._status_label.setText("已停止")
        elif state == PlaybackState.ENDED:
            self._status_label.setText("播放结束")
            if self._config.get("playlist.auto_play_next", True):
                self._on_next()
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
    
    def _on_media_ended(self, event: Event):
        """媒体播放结束"""
        if self._config.get("playlist.auto_play_next", True):
            self._on_next()
    
    def _on_media_error(self, event: Event):
        """媒体错误"""
        error = event.data.get("error", "未知错误")
        self._status_label.setText(f"错误: {error}")
    
    def _on_key_pressed(self, key: int):
        """按键按下"""
        from PyQt6.QtCore import Qt
        
        seek_step = self._config.get("player.seek_step_ms", 5000)
        volume_step = self._config.get("player.volume_step", 5)
        
        if key == Qt.Key.Key_Space:
            self._on_play_pause()
        elif key == Qt.Key.Key_Right:
            self._player.seek_relative(seek_step)
        elif key == Qt.Key.Key_Left:
            self._player.seek_relative(-seek_step)
        elif key == Qt.Key.Key_Up:
            volume = self._player.get_volume() + volume_step
            self._player.set_volume(volume)
            self._show_volume_osd(volume)
        elif key == Qt.Key.Key_Down:
            volume = self._player.get_volume() - volume_step
            self._player.set_volume(volume)
            self._show_volume_osd(volume)
        elif key == Qt.Key.Key_Escape:
            if self._is_fullscreen:
                self._toggle_fullscreen()
    
    def keyPressEvent(self, event: QKeyEvent):
        """按键事件"""
        self._on_key_pressed(event.key())
        super().keyPressEvent(event)
    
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
        # 先卸载插件
        self._plugin_manager.unload_all()
        
        # 释放播放器（非阻塞，后台线程处理）
        self._player.release()
        
        # 保存配置
        self._config.save()
        
        event.accept()
