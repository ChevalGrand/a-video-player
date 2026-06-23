"""视频叠加层 - 捕获鼠标事件"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent, QWheelEvent


class VideoOverlay(QWidget):
    """视频叠加层 - 用于捕获鼠标事件
    
    覆盖在 VideoWidget 之上并接管鼠标 press 事件，因此双击事件
    会派发给本部件。必须显式转发双击，否则父级 VideoWidget 的
    mouseDoubleClickEvent 永不触发，双击全屏失效。
    """
    
    right_clicked = pyqtSignal(object)  # QPoint
    wheel_scrolled = pyqtSignal(int)    # delta (正数向上，负数向下)
    left_clicked = pyqtSignal()         # 左键点击
    double_clicked = pyqtSignal()       # 双击（转发给父级）
    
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
    
    def mouseDoubleClickEvent(self, event: QMouseEvent):
        """鼠标双击事件 - 转发信号给父级 VideoWidget"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.double_clicked.emit()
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
