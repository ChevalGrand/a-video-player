"""进度条控件"""

from PyQt6.QtWidgets import QSlider, QStyle, QStyleOptionSlider
from PyQt6.QtCore import Qt, pyqtSignal


class ProgressSlider(QSlider):
    """进度条控件 - 支持点击跳转和拖动调整"""
    
    seek_requested = pyqtSignal(int)  # 毫秒
    
    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._is_dragging = False
        self.setRange(0, 0)
    
    def _value_from_position(self, x: int) -> int:
        """根据鼠标 x 坐标计算对应的值"""
        opt = QStyleOptionSlider()
        self.initStyleOption(opt)
        
        # 获取滑块可移动区域
        groove = self.style().subControlRect(
            QStyle.ComplexControl.CC_Slider,
            opt,
            QStyle.SubControl.SC_SliderGroove,
            self
        )
        
        # 获取滑块长度
        slider_length = self.style().pixelMetric(
            QStyle.PixelMetric.PM_SliderLength,
            opt,
            self
        )
        
        # 计算有效区域
        effective_width = self.width() - slider_length
        
        # 计算比例（限制在 0-1 范围内）
        ratio = max(0.0, min(1.0, (x - slider_length / 2) / effective_width))
        
        # 计算值
        value = int(self.minimum() + ratio * (self.maximum() - self.minimum()))
        return value
    
    def mousePressEvent(self, event):
        """鼠标点击事件"""
        if event.button() == Qt.MouseButton.LeftButton:
            value = self._value_from_position(int(event.position().x()))
            self.setValue(value)
            self._is_dragging = True
            self.seek_requested.emit(value)
            event.accept()
        else:
            super().mousePressEvent(event)
    
    def mouseMoveEvent(self, event):
        """鼠标移动事件（拖动）"""
        if self._is_dragging:
            value = self._value_from_position(int(event.position().x()))
            self.setValue(value)
            self.seek_requested.emit(value)
            event.accept()
        else:
            super().mouseMoveEvent(event)
    
    def mouseReleaseEvent(self, event):
        """鼠标释放事件"""
        if event.button() == Qt.MouseButton.LeftButton and self._is_dragging:
            self._is_dragging = False
            event.accept()
        else:
            super().mouseReleaseEvent(event)
    
    def update_position(self, position_ms: int):
        """更新位置（不触发信号，拖动时忽略更新）"""
        if not self._is_dragging:
            self.blockSignals(True)
            self.setValue(position_ms)
            self.blockSignals(False)
    
    def update_duration(self, duration_ms: int):
        """更新时长"""
        self.setRange(0, duration_ms)
