"""视频显示控件"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPainter, QColor, QKeyEvent, QMouseEvent

from ui.widgets.video_overlay import VideoOverlay


class VideoWidget(QWidget):
    """视频显示控件"""
    
    double_clicked = pyqtSignal()
    key_pressed = pyqtSignal(int, object)  # key, modifiers
    
    # 叠加层信号
    right_clicked = pyqtSignal(object)  # QPoint
    wheel_scrolled = pyqtSignal(int)    # delta
    left_clicked = pyqtSignal()         # 左键点击
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()
        self._setup_overlay()
    
    def _setup_ui(self):
        """初始化界面"""
        self.setStyleSheet("background-color: #000000;")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
    
    def _setup_overlay(self):
        """设置叠加层"""
        self._overlay = VideoOverlay(self)
        self._overlay.right_clicked.connect(self.right_clicked.emit)
        self._overlay.wheel_scrolled.connect(self.wheel_scrolled.emit)
        self._overlay.left_clicked.connect(self.left_clicked.emit)
        # 转发双击（overlay 接管 press，必须显式转发双击）
        self._overlay.double_clicked.connect(self.double_clicked.emit)
    
    def resizeEvent(self, event):
        """窗口大小变化时调整叠加层大小"""
        super().resizeEvent(event)
        self._overlay.resize(self.size())
    
    def paintEvent(self, event):
        """绘制事件"""
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0))
        painter.end()
    
    def mouseDoubleClickEvent(self, event):
        """双击事件"""
        self.double_clicked.emit()
    
    def mouseMoveEvent(self, event: QMouseEvent):
        """鼠标移动事件"""
        super().mouseMoveEvent(event)
    
    def keyPressEvent(self, event: QKeyEvent):
        """按键事件"""
        self.key_pressed.emit(event.key(), event.modifiers())
        event.accept()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
    
    def winId(self):
        """获取窗口句柄，用于 MPV 视频输出"""
        return super().winId()
