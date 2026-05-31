"""视频叠加层 - 捕获鼠标事件和显示 OSD 信息"""

from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QMouseEvent, QWheelEvent

from ui.widgets.osd_manager import OSDManager, OSDType


class VideoOverlay(QWidget):
    """视频叠加层 - 用于捕获鼠标事件和显示 OSD 信息"""
    
    right_clicked = pyqtSignal(object)  # QPoint
    wheel_scrolled = pyqtSignal(int)    # delta (正数向上，负数向下)
    left_clicked = pyqtSignal()         # 左键点击
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        # OSD 管理器
        self._osd_manager = OSDManager(self)
    
    @property
    def osd_manager(self) -> OSDManager:
        """获取 OSD 管理器"""
        return self._osd_manager
    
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
    
    def show_osd(self, text: str, 
                 osd_type: OSDType = OSDType.CUSTOM,
                 icon: str = "",
                 duration: int = None,
                 x: float = None, y: float = None,
                 alignment: str = None,
                 show_progress: bool = None,
                 progress_value: int = 0,
                 progress_max: int = 100,
                 persistent: bool = False) -> str:
        """显示 OSD
        
        Returns:
            OSD ID，用于后续更新或移除
        """
        return self._osd_manager.show_osd(
            text=text, osd_type=osd_type, icon=icon,
            duration=duration, x=x, y=y, alignment=alignment,
            show_progress=show_progress, progress_value=progress_value,
            progress_max=progress_max, persistent=persistent
        )
    
    def update_osd(self, osd_id: str, text: str = None,
                   icon: str = None,
                   progress_value: int = None,
                   progress_max: int = None):
        """更新 OSD"""
        self._osd_manager.update_osd(osd_id, text=text, icon=icon,
                                     progress_value=progress_value,
                                     progress_max=progress_max)
    
    def hide_osd(self, osd_id: str):
        """隐藏 OSD"""
        self._osd_manager.hide_osd(osd_id)
    
    def clear_osd(self, osd_type: OSDType = None):
        """清除 OSD"""
        if osd_type:
            self._osd_manager.clear_type(osd_type)
        else:
            self._osd_manager.clear_all()
    
    def resizeEvent(self, event):
        """窗口大小变化时调整 OSD 管理器大小"""
        super().resizeEvent(event)
        self._osd_manager.resize(self.size())
