"""播放控制栏"""

from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QSizePolicy,
    QToolButton, QMenu
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction

from ui.widgets.progress_slider import ProgressSlider
from core.player.playback_state import PlaybackState


class ControlBar(QWidget):
    """播放控制栏"""
    
    play_clicked = pyqtSignal()
    pause_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    seek_requested = pyqtSignal(int)
    volume_changed = pyqtSignal(int)
    speed_changed = pyqtSignal(float)
    next_clicked = pyqtSignal()
    previous_clicked = pyqtSignal()
    fullscreen_clicked = pyqtSignal()
    loop_changed = pyqtSignal(str)       # "none" / "single" / "all"
    shuffle_toggled = pyqtSignal(bool)

    # 全屏悬浮层样式：半透明背景/按钮/滑块，视频透出
    _FULLSCREEN_STYLE = """
    ControlBar { background: transparent; }
    QPushButton, QToolButton {
        background-color: rgba(50, 50, 50, 170);
        border: 1px solid rgba(255, 255, 255, 45);
        border-radius: 4px;
        color: #ffffff;
    }
    QPushButton:hover, QToolButton:hover { background-color: rgba(0, 120, 212, 210); }
    QPushButton:pressed, QToolButton:pressed { background-color: rgba(0, 120, 212, 235); }
    QLabel { background: transparent; color: #ffffff; }
    QSlider::groove:horizontal {
        border: none; height: 4px;
        background: rgba(255, 255, 255, 70); border-radius: 2px;
    }
    QSlider::sub-page:horizontal {
        background: rgba(0, 120, 212, 225); border-radius: 2px;
    }
    QSlider::handle:horizontal {
        background: #ffffff; width: 14px; height: 14px;
        margin: -5px 0; border-radius: 7px;
    }
    QMenu {
        background-color: rgba(30, 30, 30, 235);
        border: 1px solid rgba(255, 255, 255, 40);
        color: #ffffff;
    }
    QMenu::item:selected { background-color: rgba(0, 120, 212, 220); }
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_playing = False
        self._is_muted = False
        self._last_volume = 80
        self._setup_ui()
        self._connect_signals()
    
    def _setup_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 8)
        layout.setSpacing(4)
        
        # 进度条
        self._progress = ProgressSlider()
        layout.addWidget(self._progress)
        
        # 时间标签
        time_layout = QHBoxLayout()
        self._time_current = QLabel("00:00")
        self._time_current.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self._time_separator = QLabel("/")
        self._time_separator.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._time_total = QLabel("00:00")
        self._time_total.setAlignment(Qt.AlignmentFlag.AlignRight)
        time_layout.addWidget(self._time_current)
        time_layout.addWidget(self._time_separator)
        time_layout.addWidget(self._time_total)
        layout.addLayout(time_layout)
        
        # 控制按钮
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(8)
        
        self._btn_previous = QPushButton("⏮")
        self._btn_previous.setFixedSize(34, 32)
        
        self._btn_stop = QPushButton("⏹")
        self._btn_stop.setFixedSize(34, 32)
        
        self._btn_play = QPushButton("▶")
        self._btn_play.setFixedSize(44, 32)
        self._btn_play.setStyleSheet("""
            QPushButton {
                background-color: #0078d4;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #1a8cff;
            }
        """)
        
        self._btn_next = QPushButton("⏭")
        self._btn_next.setFixedSize(34, 32)
        
        controls_layout.addStretch()
        controls_layout.addWidget(self._btn_previous)
        controls_layout.addWidget(self._btn_stop)
        controls_layout.addWidget(self._btn_play)
        controls_layout.addWidget(self._btn_next)
        
        # 音量控制
        volume_layout = QHBoxLayout()
        volume_layout.setSpacing(4)
        
        self._btn_mute = QPushButton("🔊")
        self._btn_mute.setFixedSize(32, 32)
        
        self._volume_slider = ProgressSlider()
        self._volume_slider.setMaximumWidth(100)
        self._volume_slider.setRange(0, 100)
        self._volume_slider.setValue(80)
        self._volume_slider.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed
        )
        
        self._volume_label = QLabel("80%")
        self._volume_label.setFixedWidth(36)
        self._volume_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        volume_layout.addWidget(self._btn_mute)
        volume_layout.addWidget(self._volume_slider)
        volume_layout.addWidget(self._volume_label)
        
        controls_layout.addLayout(volume_layout)
        controls_layout.addSpacing(8)
        
        # 循环按钮（下拉菜单）
        self._btn_loop = QToolButton()
        self._btn_loop.setText("➡️")
        self._btn_loop.setFixedSize(32, 32)
        self._btn_loop.setToolTip("循环模式: 关闭")
        self._btn_loop.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._loop_menu = QMenu(self._btn_loop)
        self._loop_actions = []
        loop_items = [("none", "关闭循环"), ("single", "单曲循环"), ("all", "列表循环")]
        for mode, label in loop_items:
            act = QAction(label, self._btn_loop)
            act.setData(mode)
            act.triggered.connect(lambda checked, m=mode: self._on_loop_selected(m))
            self._loop_actions.append(act)
            self._loop_menu.addAction(act)
        self._btn_loop.setMenu(self._loop_menu)
        controls_layout.addWidget(self._btn_loop)
        
        # 随机按钮
        self._btn_shuffle = QPushButton("🔀")
        self._btn_shuffle.setFixedSize(32, 32)
        self._btn_shuffle.setToolTip("随机播放")
        self._btn_shuffle.setCheckable(True)
        controls_layout.addWidget(self._btn_shuffle)
        
        controls_layout.addSpacing(4)
        
        # 速度控制（下拉菜单）
        self._btn_speed = QToolButton()
        self._btn_speed.setText("1.0x")
        self._btn_speed.setFixedSize(52, 32)
        self._btn_speed.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self._speed_menu = QMenu(self._btn_speed)
        self._speed_actions = []
        for sp in [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0]:
            label = f"{sp}x" if sp != 1.0 else "1.0x (正常)"
            act = QAction(label, self._btn_speed)
            act.setData(sp)
            act.triggered.connect(lambda checked, s=sp: self._on_speed_selected(s))
            self._speed_actions.append(act)
            self._speed_menu.addAction(act)
        self._btn_speed.setMenu(self._speed_menu)
        controls_layout.addWidget(self._btn_speed)
        
        # 全屏按钮
        self._btn_fullscreen = QPushButton("⛶")
        self._btn_fullscreen.setFixedSize(32, 32)
        controls_layout.addWidget(self._btn_fullscreen)

        # 所有按钮和滑块不需要键盘焦点(避免偷走焦点导致快捷键失效)
        for w in (self._progress, self._volume_slider,
                  self._btn_previous, self._btn_stop, self._btn_play, self._btn_next,
                  self._btn_mute, self._btn_loop, self._btn_shuffle,
                  self._btn_speed, self._btn_fullscreen):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout.addLayout(controls_layout)
    
    def _connect_signals(self):
        """连接信号"""
        self._btn_play.clicked.connect(self._on_play_clicked)
        self._btn_stop.clicked.connect(self.stop_clicked.emit)
        self._btn_next.clicked.connect(self.next_clicked.emit)
        self._btn_previous.clicked.connect(self.previous_clicked.emit)
        self._btn_fullscreen.clicked.connect(self.fullscreen_clicked.emit)
        self._btn_mute.clicked.connect(self._on_mute_clicked)
        self._btn_shuffle.toggled.connect(self.shuffle_toggled.emit)
        
        self._progress.seek_requested.connect(self.seek_requested.emit)
        self._progress.position_preview.connect(self._on_position_preview)
        self._volume_slider.valueChanged.connect(self._on_volume_changed)
    
    def _on_play_clicked(self):
        """播放按钮点击"""
        if self._is_playing:
            self.pause_clicked.emit()
        else:
            self.play_clicked.emit()
    
    def _on_mute_clicked(self):
        """静音按钮点击 - toggle 语义
        
        以当前音量判断状态：volume==0 视为静音，恢复 _last_volume；
        否则记录 _last_volume 并 emit 0。状态由 player volume 驱动，
        不再自己管 _is_muted。
        """
        current = self._volume_slider.value()
        if current > 0:
            # 当前非静音 → 静音
            self._last_volume = current
            self._btn_mute.setText("🔇")
            self.volume_changed.emit(0)
        else:
            # 当前静音 → 恢复
            self._btn_mute.setText("🔊")
            self.volume_changed.emit(self._last_volume if self._last_volume > 0 else 80)
    
    def _on_speed_selected(self, speed: float):
        """速度菜单项选择"""
        label = f"{speed}x" if speed != 1.0 else "1.0x"
        self._btn_speed.setText(label)
        self._speed = speed
        
        # 更新菜单选中标记
        for act in self._speed_actions:
            act.setCheckable(True)
            act.setChecked(abs(act.data() - speed) < 0.01)
        
        self.speed_changed.emit(speed)
    
    def _on_loop_selected(self, mode: str):
        """循环菜单项选择"""
        self._loop_mode = mode
        icons = {"none": "➡️", "single": "🔂", "all": "🔄"}
        tips = {"none": "循环模式: 关闭", "single": "循环模式: 单曲循环", "all": "循环模式: 列表循环"}
        self._btn_loop.setText(icons.get(mode, "➡️"))
        self._btn_loop.setToolTip(tips.get(mode, "循环模式: 关闭"))
        for act in self._loop_actions:
            act.setCheckable(True)
            act.setChecked(act.data() == mode)
        self.loop_changed.emit(mode)
    
    def update_loop(self, mode: str):
        """外部更新循环模式"""
        self._loop_mode = mode
        icons = {"none": "➡️", "single": "🔂", "all": "🔄"}
        tips = {"none": "循环模式: 关闭", "single": "循环模式: 单曲循环", "all": "循环模式: 列表循环"}
        self._btn_loop.setText(icons.get(mode, "➡️"))
        self._btn_loop.setToolTip(tips.get(mode, "循环模式: 关闭"))
        for act in self._loop_actions:
            act.setCheckable(True)
            act.setChecked(act.data() == mode)
    
    def update_speed(self, speed: float):
        """外部更新速度显示"""
        label = f"{speed}x" if speed != 1.0 else "1.0x"
        self._btn_speed.setText(label)
        for act in self._speed_actions:
            act.setCheckable(True)
            act.setChecked(abs(act.data() - speed) < 0.01)
    
    def update_shuffle(self, enabled: bool):
        """外部更新随机状态"""
        self._btn_shuffle.setChecked(enabled)
        if enabled:
            self._btn_shuffle.setStyleSheet("QPushButton { background-color: #0078d4; }")
        else:
            self._btn_shuffle.setStyleSheet("")

    def set_fullscreen_overlay(self, enabled: bool):
        """切换全屏悬浮层样式（True 应用半透明，False 恢复主题）"""
        self.setStyleSheet(self._FULLSCREEN_STYLE if enabled else "")
    
    def _on_volume_changed(self, value: int):
        """音量变化（滑块拖动）"""
        self._volume_label.setText(f"{value}%")
        # 同步静音按钮图标（状态由 volume 驱动）
        self._btn_mute.setText("🔇" if value == 0 else "🔊")
        if value > 0:
            self._last_volume = value
        self.volume_changed.emit(value)
    
    def _on_position_preview(self, position_ms: int):
        """位置预览（拖动进度条时）"""
        self._time_current.setText(self._format_time(position_ms))
        # 发出 seek 请求，实现画面预览
        self.seek_requested.emit(position_ms)
    
    def update_state(self, state: PlaybackState):
        """更新播放状态"""
        self._is_playing = state == PlaybackState.PLAYING
        if self._is_playing:
            self._btn_play.setText("⏸")
        else:
            self._btn_play.setText("▶")
    
    def update_position(self, position_ms: int):
        """更新播放位置"""
        self._progress.update_position(position_ms)
        # 只在非拖动状态更新时间标签
        if not self._progress.is_dragging:
            self._time_current.setText(self._format_time(position_ms))
    
    def update_duration(self, duration_ms: int):
        """更新时长"""
        self._progress.update_duration(duration_ms)
        self._time_total.setText(self._format_time(duration_ms))

    def set_volume(self, value: int):
        """外部设置音量显示（不触发信号循环）
        
        统一入口：同步滑块、标签、静音按钮图标。
        状态由 player volume 单一驱动。
        """
        self._volume_slider.blockSignals(True)
        self._volume_slider.setValue(value)
        self._volume_slider.blockSignals(False)
        self._volume_label.setText(f"{value}%")
        self._btn_mute.setText("🔇" if value == 0 else "🔊")
        if value > 0:
            self._last_volume = value
    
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
