"""视频滤镜对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QSlider, QPushButton
)
from PyQt6.QtCore import Qt

from plugins.plugin_api import PlayerAPI


class VideoFilterDialog(QDialog):
    """视频滤镜对话框"""
    
    def __init__(self, api: PlayerAPI, parent=None):
        super().__init__(parent)
        self._api = api
        self.setWindowTitle("视频滤镜")
        self.setMinimumSize(400, 400)
        self._init_ui()
        self._load_values()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        # 亮度
        brightness_group = QGroupBox("亮度")
        brightness_layout = QHBoxLayout(brightness_group)
        
        self._brightness_slider = QSlider(Qt.Orientation.Horizontal)
        self._brightness_slider.setRange(-100, 100)
        self._brightness_slider.valueChanged.connect(self._on_brightness_changed)
        brightness_layout.addWidget(self._brightness_slider)
        
        self._brightness_label = QLabel("0")
        self._brightness_label.setFixedWidth(40)
        brightness_layout.addWidget(self._brightness_label)
        
        layout.addWidget(brightness_group)
        
        # 对比度
        contrast_group = QGroupBox("对比度")
        contrast_layout = QHBoxLayout(contrast_group)
        
        self._contrast_slider = QSlider(Qt.Orientation.Horizontal)
        self._contrast_slider.setRange(0, 200)  # 0-2.0 映射到 0-200
        self._contrast_slider.valueChanged.connect(self._on_contrast_changed)
        contrast_layout.addWidget(self._contrast_slider)
        
        self._contrast_label = QLabel("1.0")
        self._contrast_label.setFixedWidth(40)
        contrast_layout.addWidget(self._contrast_label)
        
        layout.addWidget(contrast_group)
        
        # 饱和度
        saturation_group = QGroupBox("饱和度")
        saturation_layout = QHBoxLayout(saturation_group)
        
        self._saturation_slider = QSlider(Qt.Orientation.Horizontal)
        self._saturation_slider.setRange(0, 300)  # 0-3.0 映射到 0-300
        self._saturation_slider.valueChanged.connect(self._on_saturation_changed)
        saturation_layout.addWidget(self._saturation_slider)
        
        self._saturation_label = QLabel("1.0")
        self._saturation_label.setFixedWidth(40)
        saturation_layout.addWidget(self._saturation_label)
        
        layout.addWidget(saturation_group)
        
        # 色相
        hue_group = QGroupBox("色相")
        hue_layout = QHBoxLayout(hue_group)
        
        self._hue_slider = QSlider(Qt.Orientation.Horizontal)
        self._hue_slider.setRange(-180, 180)
        self._hue_slider.valueChanged.connect(self._on_hue_changed)
        hue_layout.addWidget(self._hue_slider)
        
        self._hue_label = QLabel("0")
        self._hue_label.setFixedWidth(40)
        hue_layout.addWidget(self._hue_label)
        
        layout.addWidget(hue_group)
        
        # 按钮
        btn_layout = QHBoxLayout()
        
        reset_btn = QPushButton("重置")
        reset_btn.clicked.connect(self._on_reset)
        btn_layout.addWidget(reset_btn)
        
        btn_layout.addStretch()
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        btn_layout.addWidget(close_btn)
        
        layout.addLayout(btn_layout)
    
    def _load_values(self):
        """加载当前值"""
        brightness = self._api.get_brightness()
        contrast = self._api.get_contrast()
        saturation = self._api.get_saturation()
        hue = self._api.get_hue()
        
        self._brightness_slider.setValue(brightness)
        self._brightness_label.setText(str(brightness))
        
        self._contrast_slider.setValue(int(contrast * 100))
        self._contrast_label.setText(f"{contrast:.1f}")
        
        self._saturation_slider.setValue(int(saturation * 100))
        self._saturation_label.setText(f"{saturation:.1f}")
        
        self._hue_slider.setValue(hue)
        self._hue_label.setText(str(hue))
    
    def _on_brightness_changed(self, value: int):
        """亮度变化"""
        self._api.set_brightness(value)
        self._brightness_label.setText(str(value))
    
    def _on_contrast_changed(self, value: int):
        """对比度变化"""
        actual = value / 100.0
        self._api.set_contrast(actual)
        self._contrast_label.setText(f"{actual:.1f}")
    
    def _on_saturation_changed(self, value: int):
        """饱和度变化"""
        actual = value / 100.0
        self._api.set_saturation(actual)
        self._saturation_label.setText(f"{actual:.1f}")
    
    def _on_hue_changed(self, value: int):
        """色相变化"""
        self._api.set_hue(value)
        self._hue_label.setText(str(value))
    
    def _on_reset(self):
        """重置所有滤镜"""
        self._api.reset_filters()
        self._load_values()
