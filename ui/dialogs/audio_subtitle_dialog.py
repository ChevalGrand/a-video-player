"""音轨/字幕选择对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QComboBox, QCheckBox, QPushButton, QListWidget,
    QListWidgetItem, QMessageBox
)
from PyQt6.QtCore import Qt

from plugins.plugin_api import PlayerAPI


class AudioSubtitleDialog(QDialog):
    """音轨/字幕选择对话框"""
    
    def __init__(self, api: PlayerAPI, parent=None):
        super().__init__(parent)
        self._api = api
        self.setWindowTitle("音轨/字幕设置")
        self.setMinimumSize(400, 500)
        self._init_ui()
        self._load_tracks()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        # 音轨设置
        audio_group = QGroupBox("音频轨道")
        audio_layout = QVBoxLayout(audio_group)
        
        self._audio_combo = QComboBox()
        self._audio_combo.currentIndexChanged.connect(self._on_audio_changed)
        audio_layout.addWidget(self._audio_combo)
        
        layout.addWidget(audio_group)
        
        # 字幕设置
        subtitle_group = QGroupBox("字幕轨道")
        subtitle_layout = QVBoxLayout(subtitle_group)
        
        self._subtitle_combo = QComboBox()
        self._subtitle_combo.currentIndexChanged.connect(self._on_subtitle_changed)
        subtitle_layout.addWidget(self._subtitle_combo)
        
        self._subtitle_visible = QCheckBox("显示字幕")
        self._subtitle_visible.setChecked(True)
        self._subtitle_visible.toggled.connect(self._on_subtitle_visibility_changed)
        subtitle_layout.addWidget(self._subtitle_visible)
        
        layout.addWidget(subtitle_group)
        
        # 轨道信息
        info_group = QGroupBox("轨道信息")
        info_layout = QVBoxLayout(info_group)

        self._info_label = QLabel("选择轨道查看详细信息\n轨道选择会按文件记忆，下次播放自动恢复")
        self._info_label.setWordWrap(True)
        info_layout.addWidget(self._info_label)
        
        layout.addWidget(info_group)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self._load_tracks)
        btn_layout.addWidget(refresh_btn)
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)
        
        layout.addLayout(btn_layout)
    
    def _load_tracks(self):
        """加载轨道列表"""
        # 加载音频轨道
        self._audio_combo.blockSignals(True)
        self._audio_combo.clear()
        audio_tracks = self._api.get_audio_tracks()
        for track in audio_tracks:
            track_id = track.get('id', 0)
            lang = track.get('lang', '未知')
            title = track.get('title', '')
            label = f"音轨 {track_id}: {lang}"
            if title:
                label += f" - {title}"
            self._audio_combo.addItem(label, track_id)
        self._audio_combo.blockSignals(False)
        
        # 加载字幕轨道
        self._subtitle_combo.blockSignals(True)
        self._subtitle_combo.clear()
        self._subtitle_combo.addItem("无字幕", -1)
        subtitle_tracks = self._api.get_subtitle_tracks()
        for track in subtitle_tracks:
            track_id = track.get('id', 0)
            lang = track.get('lang', '未知')
            title = track.get('title', '')
            label = f"字幕 {track_id}: {lang}"
            if title:
                label += f" - {title}"
            self._subtitle_combo.addItem(label, track_id)
        self._subtitle_combo.blockSignals(False)
        
        # 更新字幕可见性
        self._subtitle_visible.blockSignals(True)
        self._subtitle_visible.setChecked(self._api.get_subtitle_visibility())
        self._subtitle_visible.blockSignals(False)
    
    def _on_audio_changed(self, index: int):
        """音频轨道变化"""
        if index >= 0:
            track_id = self._audio_combo.currentData()
            if track_id is not None:
                self._api.set_audio_track(track_id)
                self._update_info()
    
    def _on_subtitle_changed(self, index: int):
        """字幕轨道变化

        "无字幕"项 data=-1：通过 set_subtitle_track(-1) 关闭字幕（并记忆该偏好）；
        其他项：设置字幕轨道并确保可见。
        轨道选择会按文件记忆，下次播放同一文件自动恢复。
        """
        if index < 0:
            return
        track_id = self._subtitle_combo.currentData()
        if track_id is None:
            return

        if track_id < 0:
            # "无字幕"：关闭字幕（并记录偏好）
            self._api.set_subtitle_track(-1)
            self._subtitle_visible.blockSignals(True)
            self._subtitle_visible.setChecked(False)
            self._subtitle_visible.blockSignals(False)
        else:
            # 选择具体字幕轨：设置轨道并确保可见
            self._api.set_subtitle_track(track_id)
            self._api.set_subtitle_visibility(True)
            self._subtitle_visible.blockSignals(True)
            self._subtitle_visible.setChecked(True)
            self._subtitle_visible.blockSignals(False)

        self._update_info()
    
    def _on_subtitle_visibility_changed(self, checked: bool):
        """字幕可见性变化"""
        self._api.set_subtitle_visibility(checked)
    
    def _update_info(self):
        """更新轨道信息"""
        audio_tracks = self._api.get_audio_tracks()
        subtitle_tracks = self._api.get_subtitle_tracks()
        
        info = f"音频轨道: {len(audio_tracks)}\n"
        info += f"字幕轨道: {len(subtitle_tracks)}\n"
        
        # 显示当前选中的轨道信息
        audio_idx = self._audio_combo.currentIndex()
        if audio_idx >= 0 and audio_idx < len(audio_tracks):
            track = audio_tracks[audio_idx]
            info += f"\n当前音频: {track.get('lang', '未知')}"
            if track.get('codec'):
                info += f" ({track['codec']})"
        
        subtitle_idx = self._subtitle_combo.currentIndex()
        if subtitle_idx > 0:
            track_idx = subtitle_idx - 1
            if track_idx < len(subtitle_tracks):
                track = subtitle_tracks[track_idx]
                info += f"\n当前字幕: {track.get('lang', '未知')}"
        
        self._info_label.setText(info)
