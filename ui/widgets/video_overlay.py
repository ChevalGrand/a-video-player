"""视频叠加层 - 捕获鼠标事件"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent, QWheelEvent


class VideoOverlay(QWidget):
    """视频叠加层 - 用于捕获鼠标事件"""
    
    right_clicked = pyqtSignal(object)  # QPoint
    wheel_scrolled = pyqtSignal(int)    # delta (正数向上，负数向下)
    left_clicked = pyqtSignal()         # 左键点击
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    
    def mousePressEvent(self, event: QMouseEvent):
        """鼠标点击事件"""
        if event.button() == Qt.MouseButton.RightButton:
            self.right_clicked.emit(event.globalPosition().toPoint())
            event.accept()
        elif event.button() == Qt.MouseButton.LeftButton:
            self.left_clicked.emit()
            event.accept()
        else:
            event.ignore()
    
    def wheelEvent(self, event: QWheelEvent):
        """鼠标滚轮事件"""
        delta = event.angleDelta().y()
        if delta != 0:
            self.wheel_scrolled.emit(delta)
            event.accept()
        else:
            event.ignore()
