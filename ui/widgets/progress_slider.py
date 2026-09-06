"""进度条控件"""

from PyQt6.QtWidgets import QSlider, QStyle, QStyleOptionSlider
from PyQt6.QtCore import Qt, pyqtSignal, QTimer


class ProgressSlider(QSlider):
    """进度条控件 - 支持点击跳转和拖动调整"""
    
    seek_requested = pyqtSignal(int)      # 毫秒（释放时触发）
    position_preview = pyqtSignal(int)    # 毫秒（拖动时触发，用于预览）
    
    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._is_dragging = False
        self._last_preview_value = 0
        self._last_seeked_value = None  # 最近一次已触发 seek 的值，避免重复 seek
        self.setRange(0, 0)
        
        # 节流定时器
        self._preview_timer = QTimer()
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._emit_preview)
    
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
        # 控件未布局或极窄时避免除零
        if effective_width <= 0:
            return self.value()
        
        # 计算比例（限制在 0-1 范围内）
        ratio = max(0.0, min(1.0, (x - slider_length / 2) / effective_width))
        
        # 计算值
        value = int(self.minimum() + ratio * (self.maximum() - self.minimum()))
        return value
    
    def mousePressEvent(self, event):
        """鼠标点击事件：立即 seek 一次，并进入拖动状态"""
        if event.button() == Qt.MouseButton.LeftButton:
            value = self._value_from_position(int(event.position().x()))
            self.setValue(value)
            self._is_dragging = True
            self._last_seeked_value = value
            self.seek_requested.emit(value)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """鼠标移动事件（拖动）：只更新位置与预览，不触发 seek"""
        if self._is_dragging:
            value = self._value_from_position(int(event.position().x()))
            self.setValue(value)
            # 使用节流机制，限制预览频率
            self._last_preview_value = value
            if not self._preview_timer.isActive():
                self._preview_timer.start(100)  # 100ms 节流
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """鼠标释放事件：位置与已 seek 位置不同时补一次 seek"""
        if event.button() == Qt.MouseButton.LeftButton and self._is_dragging:
            self._is_dragging = False
            self._preview_timer.stop()
            if self.value() != self._last_seeked_value:
                self._last_seeked_value = self.value()
                self.seek_requested.emit(self.value())
            event.accept()
        else:
            super().mouseReleaseEvent(event)
    
    def _emit_preview(self):
        """发出预览信号"""
        self.position_preview.emit(self._last_preview_value)
    
    def update_position(self, position_ms: int):
        """更新位置（不触发信号，拖动时忽略更新）"""
        if not self._is_dragging:
            self.blockSignals(True)
            self.setValue(position_ms)
            self.blockSignals(False)
    
    def update_duration(self, duration_ms: int):
        """更新时长"""
        self.setRange(0, duration_ms)
    
    @property
    def is_dragging(self) -> bool:
        """是否正在拖动（公共属性，替代外部访问 _is_dragging）"""
        return self._is_dragging
