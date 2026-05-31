"""媒体信息对话框"""

import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QWidget,
    QLabel, QPushButton, QGroupBox, QFormLayout, QScrollArea
)
from PyQt6.QtCore import Qt

from core.player import MPVPlayer
from core.player.playback_state import MediaInfo


class MediaInfoDialog(QDialog):
    """媒体信息对话框"""
    
    def __init__(self, player: MPVPlayer, parent=None):
        super().__init__(parent)
        self._player = player
        self._media_info = player.get_media_info()
        
        self.setWindowTitle("媒体信息")
        self.setMinimumSize(450, 400)
        self._init_ui()
        self._load_info()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        # 标签页
        self._tab_widget = QTabWidget()
        self._tab_widget.addTab(self._create_file_tab(), "文件信息")
        self._tab_widget.addTab(self._create_video_tab(), "视频信息")
        self._tab_widget.addTab(self._create_audio_tab(), "音频信息")
        layout.addWidget(self._tab_widget)
        
        # 关闭按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self._btn_close = QPushButton("关闭")
        self._btn_close.clicked.connect(self.accept)
        btn_layout.addWidget(self._btn_close)
        
        layout.addLayout(btn_layout)
    
    def _create_file_tab(self) -> QWidget:
        """创建文件信息标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 文件信息组
        file_group = QGroupBox("文件信息")
        file_layout = QFormLayout(file_group)
        
        self._label_path = QLabel()
        self._label_path.setWordWrap(True)
        file_layout.addRow("文件路径:", self._label_path)
        
        self._label_filename = QLabel()
        file_layout.addRow("文件名:", self._label_filename)
        
        self._label_extension = QLabel()
        file_layout.addRow("文件格式:", self._label_extension)
        
        self._label_size = QLabel()
        file_layout.addRow("文件大小:", self._label_size)
        
        layout.addWidget(file_group)
        layout.addStretch()
        
        return tab
    
    def _create_video_tab(self) -> QWidget:
        """创建视频信息标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 视频信息组
        video_group = QGroupBox("视频信息")
        video_layout = QFormLayout(video_group)
        
        self._label_resolution = QLabel()
        video_layout.addRow("分辨率:", self._label_resolution)
        
        self._label_fps = QLabel()
        video_layout.addRow("帧率:", self._label_fps)
        
        self._label_codec = QLabel()
        video_layout.addRow("编码格式:", self._label_codec)
        
        self._label_duration = QLabel()
        video_layout.addRow("时长:", self._label_duration)
        
        layout.addWidget(video_group)
        layout.addStretch()
        
        return tab
    
    def _create_audio_tab(self) -> QWidget:
        """创建音频信息标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 音频信息组
        audio_group = QGroupBox("音频信息")
        audio_layout = QFormLayout(audio_group)
        
        self._label_audio_codec = QLabel()
        audio_layout.addRow("编码格式:", self._label_audio_codec)
        
        self._label_sample_rate = QLabel()
        audio_layout.addRow("采样率:", self._label_sample_rate)
        
        self._label_channels = QLabel()
        audio_layout.addRow("声道数:", self._label_channels)
        
        layout.addWidget(audio_group)
        layout.addStretch()
        
        return tab
    
    def _load_info(self):
        """加载媒体信息"""
        file_path = self._media_info.file_path
        
        # 文件信息
        if file_path and os.path.exists(file_path):
            self._label_path.setText(file_path)
            self._label_filename.setText(os.path.basename(file_path))
            self._label_extension.setText(os.path.splitext(file_path)[1].upper())
            
            # 文件大小
            try:
                size = os.path.getsize(file_path)
                self._label_size.setText(self._format_size(size))
            except:
                self._label_size.setText("未知")
        else:
            self._label_path.setText("未知")
            self._label_filename.setText("未知")
            self._label_extension.setText("未知")
            self._label_size.setText("未知")
        
        # 视频信息
        if self._media_info.width and self._media_info.height:
            self._label_resolution.setText(f"{self._media_info.width} x {self._media_info.height}")
        else:
            self._label_resolution.setText("未知")
        
        if self._media_info.fps:
            self._label_fps.setText(f"{self._media_info.fps:.2f} fps")
        else:
            self._label_fps.setText("未知")
        
        if self._media_info.codec:
            self._label_codec.setText(self._media_info.codec)
        else:
            self._label_codec.setText("未知")
        
        if self._media_info.duration > 0:
            self._label_duration.setText(self._format_duration(self._media_info.duration))
        else:
            self._label_duration.setText("未知")
        
        # 音频信息（暂时显示未知，需要 MPV 提供更多信息）
        self._label_audio_codec.setText("未知")
        self._label_sample_rate.setText("未知")
        self._label_channels.setText("未知")
    
    def _format_size(self, size_bytes: int) -> str:
        """格式化文件大小"""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024:
                return f"{size_bytes:.2f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.2f} PB"
    
    def _format_duration(self, duration_ms: int) -> str:
        """格式化时长"""
        seconds = duration_ms // 1000
        minutes, seconds = divmod(seconds, 60)
        hours, minutes = divmod(minutes, 60)
        
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
