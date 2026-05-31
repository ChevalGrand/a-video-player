"""OSD 控件 - 用于在视频上显示信息"""

import time
from enum import Enum
from dataclasses import dataclass, field
from PyQt6.QtWidgets import QWidget, QLabel, QHBoxLayout, QProgressBar
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QFont


class OSDType(Enum):
    """OSD 类型"""
    VOLUME = "volume"                    # 音量变化
    PLAYBACK_STATE = "playback_state"    # 播放状态
    SEEK_PROGRESS = "seek_progress"      # 跳转进度
    FILE_INFO = "file_info"              # 文件信息
    SPEED = "speed"                      # 播放速度
    SUBTITLE = "subtitle"                # 字幕
    CUSTOM = "custom"                    # 自定义（插件使用）


@dataclass
class OSDConfig:
    """OSD 配置"""
    enabled: bool = True
    x: float = 0.95                    # x 坐标（0.0-1.0）
    y: float = 0.05                    # y 坐标（0.0-1.0）
    alignment: str = "right"           # 对齐方式：left, center, right
    duration: int = 2000               # 显示时长（毫秒）
    show_icon: bool = True             # 是否显示图标
    show_progress_bar: bool = False    # 是否显示进度条
    font_size: int = 14                # 字体大小
    background_color: str = "rgba(0, 0, 0, 150)"  # 背景色
    text_color: str = "white"          # 文字颜色
    border_radius: int = 5             # 圆角半径
    padding: str = "8px 12px"          # 内边距


@dataclass
class OSDItem:
    """OSD 项目"""
    id: str                              # 唯一标识
    text: str                            # 显示文本
    osd_type: OSDType                    # OSD 类型
    config: OSDConfig                    # 配置
    icon: str = ""                       # 图标文本
    progress_value: int = 0              # 进度值
    progress_max: int = 100              # 进度最大值
    created_at: float = 0               # 创建时间
    persistent: bool = False             # 是否持久显示


class OSDWidget(QWidget):
    """OSD 控件"""
    
    expired = pyqtSignal(str)  # OSD ID
    
    def __init__(self, osd_id: str, parent=None):
        super().__init__(parent)
        self._osd_id = osd_id
        self._config = OSDConfig()
        self._created_at = time.time()
        self._persistent = False
        
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        
        self._setup_ui()
    
    def _setup_ui(self):
        """初始化界面"""
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(12, 8, 12, 8)
        self._layout.setSpacing(8)
        
        # 图标
        self._icon_label = QLabel()
        self._icon_label.setStyleSheet("font-size: 16px;")
        self._icon_label.hide()
        self._layout.addWidget(self._icon_label)
        
        # 文本
        self._text_label = QLabel()
        self._text_label.setStyleSheet("font-size: 14px;")
        self._layout.addWidget(self._text_label)
        
        # 进度条
        self._progress_bar = QProgressBar()
        self._progress_bar.setFixedWidth(100)
        self._progress_bar.setFixedHeight(8)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.hide()
        self._layout.addWidget(self._progress_bar)
        
        # 清理定时器
        self._cleanup_timer = QTimer()
        self._cleanup_timer.setSingleShot(True)
        self._cleanup_timer.timeout.connect(self._on_timeout)
    
    @property
    def osd_id(self) -> str:
        """获取 OSD ID"""
        return self._osd_id
    
    def update_content(self, text: str = None, icon: str = None,
                       progress_value: int = None, progress_max: int = None):
        """更新内容"""
        if text is not None:
            self._text_label.setText(text)
        
        if icon is not None:
            self._icon_label.setText(icon)
            self._icon_label.show()
        
        if progress_value is not None:
            self._progress_bar.setValue(progress_value)
            if progress_max is not None:
                self._progress_bar.setMaximum(progress_max)
            self._progress_bar.show()
        
        # 重置定时器
        if not self._persistent:
            self._created_at = time.time()
            if self._config.duration > 0:
                self._cleanup_timer.start(self._config.duration)
    
    def apply_config(self, config: OSDConfig):
        """应用配置"""
        self._config = config
        
        # 构建样式表
        style = f"""
            QWidget {{
                background-color: {config.background_color};
                border-radius: {config.border_radius}px;
            }}
            QLabel {{
                color: {config.text_color};
                font-size: {config.font_size}px;
            }}
        """
        self.setStyleSheet(style)
        
        # 设置对齐
        if config.alignment == "left":
            self._text_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        elif config.alignment == "center":
            self._text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        elif config.alignment == "right":
            self._text_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        
        # 显示/隐藏图标
        if config.show_icon:
            self._icon_label.show()
        else:
            self._icon_label.hide()
        
        # 显示/隐藏进度条
        if config.show_progress_bar:
            self._progress_bar.show()
        else:
            self._progress_bar.hide()
    
    def set_persistent(self, persistent: bool):
        """设置是否持久显示"""
        self._persistent = persistent
        if persistent:
            self._cleanup_timer.stop()
    
    def start_timer(self, duration: int = None):
        """启动清理定时器"""
        if duration is not None:
            self._cleanup_timer.start(duration)
        elif self._config.duration > 0:
            self._cleanup_timer.start(self._config.duration)
    
    def _on_timeout(self):
        """定时器超时"""
        self.expired.emit(self._osd_id)
    
    def is_expired(self) -> bool:
        """检查是否过期"""
        if self._persistent:
            return False
        elapsed = (time.time() - self._created_at) * 1000
        return elapsed > self._config.duration
