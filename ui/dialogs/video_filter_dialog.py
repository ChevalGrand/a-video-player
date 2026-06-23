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
        self._contrast_slider.setRange(-100, 100)
        self._contrast_slider.valueChanged.connect(self._on_contrast_changed)
        contrast_layout.addWidget(self._contrast_slider)
        
        self._contrast_label = QLabel("0")
        self._contrast_label.setFixedWidth(40)
        contrast_layout.addWidget(self._contrast_label)
        
        layout.addWidget(contrast_group)
        
        # 饱和度
        saturation_group = QGroupBox("饱和度")
        saturation_layout = QHBoxLayout(saturation_group)
        
        self._saturation_slider = QSlider(Qt.Orientation.Horizontal)
        self._saturation_slider.setRange(-100, 100)
        self._saturation_slider.valueChanged.connect(self._on_saturation_changed)
        saturation_layout.addWidget(self._saturation_slider)
        
        self._saturation_label = QLabel("0")
        self._saturation_label.setFixedWidth(40)
        saturation_layout.addWidget(self._saturation_label)
        
        layout.addWidget(saturation_group)
        
        # 色相
        hue_group = QGroupBox("色相")
        hue_layout = QHBoxLayout(hue_group)
        
        self._hue_slider = QSlider(Qt.Orientation.Horizontal)
        self._hue_slider.setRange(-100, 100)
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
        """加载当前值
        
        blockSignals 包裹 setValue，避免加载时触发 valueChanged
        重复下发滤镜（F2）；用 round 保留浮点值显示，避免 int() 截断
        反复叠加（F1）。
        """
        brightness = self._api.get_brightness()
        contrast = self._api.get_contrast()
        saturation = self._api.get_saturation()
        hue = self._api.get_hue()
        
        # blockSignals 防止加载时触发 set_* 重复下发
        for slider in (self._brightness_slider, self._contrast_slider,
                       self._saturation_slider, self._hue_slider):
            slider.blockSignals(True)
        
        # round 保留一位小数显示，避免 int() 截断丢失小数
        self._brightness_slider.setValue(round(brightness))
        self._brightness_label.setText(f"{round(brightness)}")
        
        self._contrast_slider.setValue(round(contrast))
        self._contrast_label.setText(f"{round(contrast)}")
        
        self._saturation_slider.setValue(round(saturation))
        self._saturation_label.setText(f"{round(saturation)}")
        
        self._hue_slider.setValue(round(hue))
        self._hue_label.setText(f"{round(hue)}")
        
        for slider in (self._brightness_slider, self._contrast_slider,
                       self._saturation_slider, self._hue_slider):
            slider.blockSignals(False)
    
    def _on_brightness_changed(self, value: int):
        """亮度变化"""
        self._api.set_brightness(value)
        self._brightness_label.setText(str(value))
    
    def _on_contrast_changed(self, value: int):
        """对比度变化"""
        self._api.set_contrast(value)
        self._contrast_label.setText(str(value))
    
    def _on_saturation_changed(self, value: int):
        """饱和度变化"""
        self._api.set_saturation(value)
        self._saturation_label.setText(str(value))
    
    def _on_hue_changed(self, value: int):
        """色相变化"""
        self._api.set_hue(value)
        self._hue_label.setText(str(value))
    
    def _on_reset(self):
        """重置所有滤镜"""
        self._api.reset_filters()
        self._load_values()
