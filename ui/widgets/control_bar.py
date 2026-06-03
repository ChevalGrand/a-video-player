"""播放控制栏"""

from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QSizePolicy
)
from PyQt6.QtCore import Qt, pyqtSignal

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
        
        # 速度控制
        self._btn_speed = QPushButton("1.0x")
        self._btn_speed.setFixedSize(46, 32)
        controls_layout.addWidget(self._btn_speed)
        
        # 全屏按钮
        self._btn_fullscreen = QPushButton("⛶")
        self._btn_fullscreen.setFixedSize(32, 32)
        controls_layout.addWidget(self._btn_fullscreen)
        
        layout.addLayout(controls_layout)
    
    def _connect_signals(self):
        """连接信号"""
        self._btn_play.clicked.connect(self._on_play_clicked)
        self._btn_stop.clicked.connect(self.stop_clicked.emit)
        self._btn_next.clicked.connect(self.next_clicked.emit)
        self._btn_previous.clicked.connect(self.previous_clicked.emit)
        self._btn_fullscreen.clicked.connect(self.fullscreen_clicked.emit)
        self._btn_mute.clicked.connect(self._on_mute_clicked)
        self._btn_speed.clicked.connect(self._on_speed_clicked)
        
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
        """静音按钮点击"""
        if self._is_muted:
            self._is_muted = False
            self._btn_mute.setText("🔊")
            self._volume_slider.setValue(self._last_volume)
        else:
            self._is_muted = True
            self._last_volume = self._volume_slider.value()
            self._btn_mute.setText("🔇")
            self._volume_slider.setValue(0)
    
    def _on_speed_clicked(self):
        """速度按钮点击"""
        speeds = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0]
        current = float(self._btn_speed.text().replace("x", ""))
        try:
            idx = speeds.index(current)
            next_idx = (idx + 1) % len(speeds)
        except ValueError:
            next_idx = 2  # 1.0x
        speed = speeds[next_idx]
        self._btn_speed.setText(f"{speed}x")
        self.speed_changed.emit(speed)
    
    def _on_volume_changed(self, value: int):
        """音量变化"""
        self._volume_label.setText(f"{value}%")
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
        if not self._progress._is_dragging:
            self._time_current.setText(self._format_time(position_ms))
    
    def update_duration(self, duration_ms: int):
        """更新时长"""
        self._progress.update_duration(duration_ms)
        self._time_total.setText(self._format_time(duration_ms))
    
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
