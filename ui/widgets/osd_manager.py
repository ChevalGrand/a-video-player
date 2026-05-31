"""OSD 管理器 - 管理多个 OSD 控件"""

import time
from typing import Optional
from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QTimer

from ui.widgets.osd_widget import OSDWidget, OSDType, OSDConfig, OSDItem


class OSDManager(QWidget):
    """OSD 管理器"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        
        # OSD 控件字典
        self._osd_widgets: dict[str, OSDWidget] = {}
        
        # OSD 配置字典
        self._osd_configs: dict[OSDType, OSDConfig] = {}
        
        # 清理定时器
        self._cleanup_timer = QTimer()
        self._cleanup_timer.timeout.connect(self._cleanup_expired)
        self._cleanup_timer.start(100)  # 每100ms检查一次
        
        # 加载默认配置
        self._load_default_configs()
    
    def _load_default_configs(self):
        """加载默认配置"""
        self._osd_configs = {
            OSDType.VOLUME: OSDConfig(
                enabled=True,
                x=0.95, y=0.05,
                alignment="right",
                duration=2000,
                show_icon=True,
                show_progress_bar=True
            ),
            OSDType.PLAYBACK_STATE: OSDConfig(
                enabled=True,
                x=0.5, y=0.5,
                alignment="center",
                duration=1000,
                show_icon=True,
                show_progress_bar=False
            ),
            OSDType.SEEK_PROGRESS: OSDConfig(
                enabled=True,
                x=0.05, y=0.95,
                alignment="left",
                duration=2000,
                show_icon=True,
                show_progress_bar=True
            ),
            OSDType.FILE_INFO: OSDConfig(
                enabled=False,
                x=0.05, y=0.05,
                alignment="left",
                duration=5000,
                show_icon=True,
                show_progress_bar=False
            ),
            OSDType.SPEED: OSDConfig(
                enabled=True,
                x=0.95, y=0.1,
                alignment="right",
                duration=2000,
                show_icon=True,
                show_progress_bar=False
            ),
            OSDType.SUBTITLE: OSDConfig(
                enabled=True,
                x=0.5, y=0.9,
                alignment="center",
                duration=5000,
                show_icon=False,
                show_progress_bar=False
            ),
            OSDType.CUSTOM: OSDConfig(
                enabled=True,
                x=0.95, y=0.05,
                alignment="right",
                duration=3000,
                show_icon=True,
                show_progress_bar=False
            ),
        }
    
    def update_config(self, osd_type: OSDType, config: OSDConfig):
        """更新 OSD 配置"""
        self._osd_configs[osd_type] = config
    
    def get_config(self, osd_type: OSDType) -> OSDConfig:
        """获取 OSD 配置"""
        return self._osd_configs.get(osd_type, OSDConfig())
    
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
        
        Args:
            text: 显示文本
            osd_type: OSD 类型
            icon: 图标文本
            duration: 显示时长（毫秒），None 使用配置值
            x: x 坐标（0.0-1.0），None 使用配置值
            y: y 坐标（0.0-1.0），None 使用配置值
            alignment: 对齐方式，None 使用配置值
            show_progress: 是否显示进度条，None 使用配置值
            progress_value: 进度值
            progress_max: 进度最大值
            persistent: 是否持久显示
        
        Returns:
            OSD ID，用于后续更新或移除
        """
        # 获取配置
        config = self.get_config(osd_type)
        
        # 检查是否启用
        if not config.enabled:
            return ""
        
        # 覆盖配置
        if duration is not None:
            config.duration = duration
        if x is not None:
            config.x = x
        if y is not None:
            config.y = y
        if alignment is not None:
            config.alignment = alignment
        if show_progress is not None:
            config.show_progress_bar = show_progress
        
        # 生成 OSD ID
        osd_id = f"osd_{osd_type.value}_{len(self._osd_widgets)}_{int(time.time() * 1000)}"
        
        # 创建 OSD 控件
        osd_widget = OSDWidget(osd_id, self)
        osd_widget.expired.connect(self._on_osd_expired)
        
        # 更新内容
        osd_widget.update_content(text=text, icon=icon,
                                  progress_value=progress_value,
                                  progress_max=progress_max)
        
        # 应用配置
        osd_widget.apply_config(config)
        
        # 设置持久显示
        if persistent:
            osd_widget.set_persistent(True)
        elif config.duration > 0:
            osd_widget.start_timer()
        
        # 定位
        self._position_osd(osd_widget, config.x, config.y, config.alignment)
        
        # 显示
        osd_widget.show()
        
        # 保存
        self._osd_widgets[osd_id] = osd_widget
        
        return osd_id
    
    def update_osd(self, osd_id: str, text: str = None,
                   icon: str = None,
                   progress_value: int = None,
                   progress_max: int = None):
        """更新 OSD"""
        if osd_id in self._osd_widgets:
            osd_widget = self._osd_widgets[osd_id]
            osd_widget.update_content(text=text, icon=icon,
                                      progress_value=progress_value,
                                      progress_max=progress_max)
    
    def hide_osd(self, osd_id: str):
        """隐藏 OSD"""
        if osd_id in self._osd_widgets:
            osd_widget = self._osd_widgets[osd_id]
            osd_widget.hide()
            osd_widget.deleteLater()
            del self._osd_widgets[osd_id]
    
    def clear_type(self, osd_type: OSDType):
        """清除指定类型的所有 OSD"""
        to_remove = []
        for osd_id, osd_widget in self._osd_widgets.items():
            if osd_id.startswith(f"osd_{osd_type.value}_"):
                to_remove.append(osd_id)
        
        for osd_id in to_remove:
            self.hide_osd(osd_id)
    
    def clear_all(self):
        """清除所有 OSD"""
        for osd_id in list(self._osd_widgets.keys()):
            self.hide_osd(osd_id)
    
    def _position_osd(self, osd_widget: OSDWidget, 
                      x: float, y: float, alignment: str):
        """定位 OSD"""
        parent_width = self.parent().width() if self.parent() else 800
        parent_height = self.parent().height() if self.parent() else 600
        
        # 计算位置
        pos_x = int(x * parent_width)
        pos_y = int(y * parent_height)
        
        # 根据对齐方式调整
        widget_width = osd_widget.sizeHint().width()
        if alignment == "center":
            pos_x -= widget_width // 2
        elif alignment == "right":
            pos_x -= widget_width
        
        osd_widget.move(pos_x, pos_y)
    
    def _on_osd_expired(self, osd_id: str):
        """OSD 过期处理"""
        self.hide_osd(osd_id)
    
    def _cleanup_expired(self):
        """清理过期的 OSD"""
        to_remove = []
        for osd_id, osd_widget in self._osd_widgets.items():
            if osd_widget.is_expired():
                to_remove.append(osd_id)
        
        for osd_id in to_remove:
            self.hide_osd(osd_id)
    
    def resizeEvent(self, event):
        """窗口大小变化时重新定位所有 OSD"""
        super().resizeEvent(event)
        for osd_widget in self._osd_widgets.values():
            # 获取当前配置
            config = self.get_config(OSDType.CUSTOM)  # 简化处理
            self._position_osd(osd_widget, config.x, config.y, config.alignment)
