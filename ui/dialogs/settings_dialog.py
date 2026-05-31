"""设置对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QWidget,
    QLabel, QComboBox, QCheckBox, QSpinBox, QPushButton,
    QGroupBox, QFormLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal

from core.config import get_config
from plugins import get_plugin_manager


class SettingsDialog(QDialog):
    """设置对话框"""
    
    settings_changed = pyqtSignal()  # 设置变化信号
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._config = get_config()
        self._original_settings = self._config.to_dict()
        
        self.setWindowTitle("设置")
        self.setMinimumSize(600, 500)
        self._init_ui()
        self._load_settings()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        # 标签页
        self._tab_widget = QTabWidget()
        self._tab_widget.addTab(self._create_general_tab(), "常规")
        self._tab_widget.addTab(self._create_player_tab(), "播放器")
        self._tab_widget.addTab(self._create_shortcuts_tab(), "快捷键")
        self._tab_widget.addTab(self._create_osd_tab(), "OSD 显示")
        self._tab_widget.addTab(self._create_plugins_tab(), "插件")
        layout.addWidget(self._tab_widget)
        
        # 按钮栏
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        self._btn_reset = QPushButton("恢复默认")
        self._btn_reset.clicked.connect(self._on_reset)
        button_layout.addWidget(self._btn_reset)
        
        self._btn_cancel = QPushButton("取消")
        self._btn_cancel.clicked.connect(self.reject)
        button_layout.addWidget(self._btn_cancel)
        
        self._btn_apply = QPushButton("应用")
        self._btn_apply.clicked.connect(self._on_apply)
        button_layout.addWidget(self._btn_apply)
        
        self._btn_ok = QPushButton("确定")
        self._btn_ok.clicked.connect(self._on_ok)
        self._btn_ok.setDefault(True)
        button_layout.addWidget(self._btn_ok)
        
        layout.addLayout(button_layout)
    
    def _create_general_tab(self) -> QWidget:
        """创建常规设置标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 外观设置
        appearance_group = QGroupBox("外观")
        appearance_layout = QFormLayout(appearance_group)
        
        self._combo_theme = QComboBox()
        self._combo_theme.addItems(["暗色", "亮色"])
        appearance_layout.addRow("主题:", self._combo_theme)
        
        layout.addWidget(appearance_group)
        
        # 启动设置
        startup_group = QGroupBox("启动")
        startup_layout = QFormLayout(startup_group)
        
        self._check_start_fullscreen = QCheckBox("启动时全屏")
        startup_layout.addRow(self._check_start_fullscreen)
        
        self._check_restore_position = QCheckBox("记住上次播放位置")
        startup_layout.addRow(self._check_restore_position)
        
        layout.addWidget(startup_group)
        
        # 播放列表设置
        playlist_group = QGroupBox("播放列表")
        playlist_layout = QFormLayout(playlist_group)
        
        self._check_auto_play_next = QCheckBox("自动播放下一个")
        playlist_layout.addRow(self._check_auto_play_next)
        
        self._spin_max_recent = QSpinBox()
        self._spin_max_recent.setRange(5, 100)
        self._spin_max_recent.setSuffix(" 个")
        playlist_layout.addRow("最近文件数量:", self._spin_max_recent)
        
        layout.addWidget(playlist_group)
        
        layout.addStretch()
        return tab
    
    def _create_player_tab(self) -> QWidget:
        """创建播放器设置标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 音频设置
        audio_group = QGroupBox("音频")
        audio_layout = QFormLayout(audio_group)
        
        self._spin_default_volume = QSpinBox()
        self._spin_default_volume.setRange(0, 100)
        self._spin_default_volume.setSuffix("%")
        audio_layout.addRow("默认音量:", self._spin_default_volume)
        
        self._spin_volume_step = QSpinBox()
        self._spin_volume_step.setRange(1, 20)
        self._spin_volume_step.setSuffix("%")
        audio_layout.addRow("音量步长:", self._spin_volume_step)
        
        layout.addWidget(audio_group)
        
        # 进度设置
        seek_group = QGroupBox("进度控制")
        seek_layout = QFormLayout(seek_group)
        
        self._spin_seek_step = QSpinBox()
        self._spin_seek_step.setRange(1000, 30000)
        self._spin_seek_step.setSingleStep(1000)
        self._spin_seek_step.setSuffix(" 毫秒")
        seek_layout.addRow("快进步长:", self._spin_seek_step)
        
        self._spin_long_seek_step = QSpinBox()
        self._spin_long_seek_step.setRange(5000, 120000)
        self._spin_long_seek_step.setSingleStep(5000)
        self._spin_long_seek_step.setSuffix(" 毫秒")
        seek_layout.addRow("长快进步长:", self._spin_long_seek_step)
        
        layout.addWidget(seek_group)
        
        # 视频设置
        video_group = QGroupBox("视频")
        video_layout = QFormLayout(video_group)
        
        self._check_hw_accel = QCheckBox("启用硬件加速")
        video_layout.addRow(self._check_hw_accel)
        
        self._combo_video_output = QComboBox()
        self._combo_video_output.addItems(["自动", "OpenGL", "Direct3D", "Direct3D11"])
        video_layout.addRow("视频输出:", self._combo_video_output)
        
        layout.addWidget(video_group)
        
        layout.addStretch()
        return tab
    
    def _create_shortcuts_tab(self) -> QWidget:
        """创建快捷键设置标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 快捷键表格
        self._shortcuts_table = QTableWidget()
        self._shortcuts_table.setColumnCount(3)
        self._shortcuts_table.setHorizontalHeaderLabels(["功能", "快捷键", "操作"])
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self._shortcuts_table.setColumnWidth(1, 150)
        self._shortcuts_table.setColumnWidth(2, 80)
        self._shortcuts_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._shortcuts_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        
        layout.addWidget(self._shortcuts_table)
        
        # 恢复默认按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self._btn_reset_shortcuts = QPushButton("恢复默认快捷键")
        self._btn_reset_shortcuts.clicked.connect(self._on_reset_shortcuts)
        btn_layout.addWidget(self._btn_reset_shortcuts)
        
        layout.addLayout(btn_layout)
        
        return tab
    
    def _create_osd_tab(self) -> QWidget:
        """创建 OSD 显示设置标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 全局设置
        global_group = QGroupBox("全局设置")
        global_layout = QFormLayout(global_group)
        
        self._check_osd_enabled = QCheckBox("启用 OSD 显示")
        global_layout.addRow(self._check_osd_enabled)
        
        layout.addWidget(global_group)
        
        # 音量 OSD
        volume_group = QGroupBox("音量变化")
        volume_layout = QFormLayout(volume_group)
        
        self._check_osd_volume_enabled = QCheckBox("显示音量 OSD")
        volume_layout.addRow(self._check_osd_volume_enabled)
        
        self._spin_osd_volume_x = QSpinBox()
        self._spin_osd_volume_x.setRange(0, 100)
        self._spin_osd_volume_x.setSuffix("%")
        volume_layout.addRow("X 坐标:", self._spin_osd_volume_x)
        
        self._spin_osd_volume_y = QSpinBox()
        self._spin_osd_volume_y.setRange(0, 100)
        self._spin_osd_volume_y.setSuffix("%")
        volume_layout.addRow("Y 坐标:", self._spin_osd_volume_y)
        
        self._combo_osd_volume_align = QComboBox()
        self._combo_osd_volume_align.addItems(["左对齐", "居中", "右对齐"])
        volume_layout.addRow("对齐方式:", self._combo_osd_volume_align)
        
        self._spin_osd_volume_duration = QSpinBox()
        self._spin_osd_volume_duration.setRange(500, 10000)
        self._spin_osd_volume_duration.setSingleStep(500)
        self._spin_osd_volume_duration.setSuffix(" 毫秒")
        volume_layout.addRow("显示时长:", self._spin_osd_volume_duration)
        
        self._check_osd_volume_progress = QCheckBox("显示进度条")
        volume_layout.addRow(self._check_osd_volume_progress)
        
        layout.addWidget(volume_group)
        
        # 播放状态 OSD
        state_group = QGroupBox("播放状态")
        state_layout = QFormLayout(state_group)
        
        self._check_osd_state_enabled = QCheckBox("显示播放状态 OSD")
        state_layout.addRow(self._check_osd_state_enabled)
        
        self._spin_osd_state_x = QSpinBox()
        self._spin_osd_state_x.setRange(0, 100)
        self._spin_osd_state_x.setSuffix("%")
        state_layout.addRow("X 坐标:", self._spin_osd_state_x)
        
        self._spin_osd_state_y = QSpinBox()
        self._spin_osd_state_y.setRange(0, 100)
        self._spin_osd_state_y.setSuffix("%")
        state_layout.addRow("Y 坐标:", self._spin_osd_state_y)
        
        self._combo_osd_state_align = QComboBox()
        self._combo_osd_state_align.addItems(["左对齐", "居中", "右对齐"])
        state_layout.addRow("对齐方式:", self._combo_osd_state_align)
        
        self._spin_osd_state_duration = QSpinBox()
        self._spin_osd_state_duration.setRange(500, 10000)
        self._spin_osd_state_duration.setSingleStep(500)
        self._spin_osd_state_duration.setSuffix(" 毫秒")
        state_layout.addRow("显示时长:", self._spin_osd_state_duration)
        
        layout.addWidget(state_group)
        
        # 跳转进度 OSD
        seek_group = QGroupBox("跳转进度")
        seek_layout = QFormLayout(seek_group)
        
        self._check_osd_seek_enabled = QCheckBox("显示跳转进度 OSD")
        seek_layout.addRow(self._check_osd_seek_enabled)
        
        self._spin_osd_seek_x = QSpinBox()
        self._spin_osd_seek_x.setRange(0, 100)
        self._spin_osd_seek_x.setSuffix("%")
        seek_layout.addRow("X 坐标:", self._spin_osd_seek_x)
        
        self._spin_osd_seek_y = QSpinBox()
        self._spin_osd_seek_y.setRange(0, 100)
        self._spin_osd_seek_y.setSuffix("%")
        seek_layout.addRow("Y 坐标:", self._spin_osd_seek_y)
        
        self._combo_osd_seek_align = QComboBox()
        self._combo_osd_seek_align.addItems(["左对齐", "居中", "右对齐"])
        seek_layout.addRow("对齐方式:", self._combo_osd_seek_align)
        
        self._spin_osd_seek_duration = QSpinBox()
        self._spin_osd_seek_duration.setRange(500, 10000)
        self._spin_osd_seek_duration.setSingleStep(500)
        self._spin_osd_seek_duration.setSuffix(" 毫秒")
        seek_layout.addRow("显示时长:", self._spin_osd_seek_duration)
        
        self._check_osd_seek_progress = QCheckBox("显示进度条")
        seek_layout.addRow(self._check_osd_seek_progress)
        
        layout.addWidget(seek_group)
        
        # 恢复默认按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self._btn_reset_osd = QPushButton("恢复默认 OSD 设置")
        self._btn_reset_osd.clicked.connect(self._on_reset_osd)
        btn_layout.addWidget(self._btn_reset_osd)
        
        layout.addLayout(btn_layout)
        
        return tab
    
    def _create_plugins_tab(self) -> QWidget:
        """创建插件管理标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 插件列表
        self._plugins_table = QTableWidget()
        self._plugins_table.setColumnCount(4)
        self._plugins_table.setHorizontalHeaderLabels(["名称", "版本", "描述", "启用"])
        self._plugins_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._plugins_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._plugins_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._plugins_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self._plugins_table.setColumnWidth(0, 120)
        self._plugins_table.setColumnWidth(1, 80)
        self._plugins_table.setColumnWidth(3, 60)
        self._plugins_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._plugins_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        
        layout.addWidget(self._plugins_table)
        
        # 刷新按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self._btn_refresh_plugins = QPushButton("刷新插件列表")
        self._btn_refresh_plugins.clicked.connect(self._load_plugins)
        btn_layout.addWidget(self._btn_refresh_plugins)
        
        layout.addLayout(btn_layout)
        
        return tab
    
    def _load_settings(self):
        """加载设置"""
        # 常规设置
        theme = self._config.get("general.theme", "dark")
        self._combo_theme.setCurrentIndex(0 if theme == "dark" else 1)
        
        self._check_start_fullscreen.setChecked(self._config.get("general.start_fullscreen", False))
        self._check_restore_position.setChecked(self._config.get("general.restore_position", True))
        self._check_auto_play_next.setChecked(self._config.get("playlist.auto_play_next", True))
        self._spin_max_recent.setValue(self._config.get("recent.max_count", 20))
        
        # 播放器设置
        self._spin_default_volume.setValue(self._config.get("player.default_volume", 80))
        self._spin_volume_step.setValue(self._config.get("player.volume_step", 5))
        self._spin_seek_step.setValue(self._config.get("player.seek_step_ms", 5000))
        self._spin_long_seek_step.setValue(self._config.get("player.long_seek_step_ms", 30000))
        self._check_hw_accel.setChecked(self._config.get("player.hardware_acceleration", True))
        
        video_output = self._config.get("player.video_output", "auto")
        output_map = {"auto": 0, "opengl": 1, "direct3d": 2, "direct3d11": 3}
        self._combo_video_output.setCurrentIndex(output_map.get(video_output, 0))
        
        # 快捷键设置
        self._load_shortcuts()
        
        # OSD 设置
        self._load_osd_settings()
        
        # 插件列表
        self._load_plugins()
    
    def _load_osd_settings(self):
        """加载 OSD 设置"""
        # 全局设置
        self._check_osd_enabled.setChecked(self._config.get("osd.enabled", True))
        
        # 音量 OSD
        self._check_osd_volume_enabled.setChecked(self._config.get("osd.types.volume.enabled", True))
        self._spin_osd_volume_x.setValue(int(self._config.get("osd.types.volume.x", 0.95) * 100))
        self._spin_osd_volume_y.setValue(int(self._config.get("osd.types.volume.y", 0.05) * 100))
        
        align = self._config.get("osd.types.volume.alignment", "right")
        align_map = {"left": 0, "center": 1, "right": 2}
        self._combo_osd_volume_align.setCurrentIndex(align_map.get(align, 2))
        
        self._spin_osd_volume_duration.setValue(self._config.get("osd.types.volume.duration", 2000))
        self._check_osd_volume_progress.setChecked(self._config.get("osd.types.volume.show_progress_bar", True))
        
        # 播放状态 OSD
        self._check_osd_state_enabled.setChecked(self._config.get("osd.types.playback_state.enabled", True))
        self._spin_osd_state_x.setValue(int(self._config.get("osd.types.playback_state.x", 0.5) * 100))
        self._spin_osd_state_y.setValue(int(self._config.get("osd.types.playback_state.y", 0.5) * 100))
        
        align = self._config.get("osd.types.playback_state.alignment", "center")
        self._combo_osd_state_align.setCurrentIndex(align_map.get(align, 1))
        
        self._spin_osd_state_duration.setValue(self._config.get("osd.types.playback_state.duration", 1000))
        
        # 跳转进度 OSD
        self._check_osd_seek_enabled.setChecked(self._config.get("osd.types.seek_progress.enabled", True))
        self._spin_osd_seek_x.setValue(int(self._config.get("osd.types.seek_progress.x", 0.05) * 100))
        self._spin_osd_seek_y.setValue(int(self._config.get("osd.types.seek_progress.y", 0.95) * 100))
        
        align = self._config.get("osd.types.seek_progress.alignment", "left")
        self._combo_osd_seek_align.setCurrentIndex(align_map.get(align, 0))
        
        self._spin_osd_seek_duration.setValue(self._config.get("osd.types.seek_progress.duration", 2000))
        self._check_osd_seek_progress.setChecked(self._config.get("osd.types.seek_progress.show_progress_bar", True))
    
    def _load_shortcuts(self):
        """加载快捷键设置"""
        shortcuts = self._config.get("shortcuts", {})
        
        shortcut_names = {
            "play_pause": "播放/暂停",
            "stop": "停止",
            "seek_forward": "快进",
            "seek_backward": "快退",
            "long_seek_forward": "长快进",
            "long_seek_backward": "长快退",
            "volume_up": "音量增加",
            "volume_down": "音量减少",
            "mute": "静音",
            "fullscreen": "全屏",
            "fullscreen_exit": "退出全屏",
            "next": "下一个",
            "previous": "上一个",
            "screenshot": "截图"
        }
        
        self._shortcuts_table.setRowCount(len(shortcut_names))
        
        for row, (key, name) in enumerate(shortcut_names.items()):
            # 功能名称
            name_item = QTableWidgetItem(name)
            self._shortcuts_table.setItem(row, 0, name_item)
            
            # 快捷键
            shortcut = shortcuts.get(key, "")
            shortcut_item = QTableWidgetItem(shortcut)
            self._shortcuts_table.setItem(row, 1, shortcut_item)
            
            # 操作按钮
            btn_reset = QPushButton("重置")
            btn_reset.setFixedWidth(60)
            btn_reset.clicked.connect(lambda checked, r=row, k=key: self._reset_shortcut(r, k))
            self._shortcuts_table.setCellWidget(row, 2, btn_reset)
            
            # 存储快捷键键名
            name_item.setData(Qt.ItemDataRole.UserRole, key)
    
    def _load_plugins(self):
        """加载插件列表"""
        plugin_manager = get_plugin_manager()
        discovered = plugin_manager.discover_plugins()
        enabled_plugins = self._config.get("plugins.enabled", {})
        
        self._plugins_table.setRowCount(len(discovered))
        
        for row, info in enumerate(discovered):
            # 名称
            name_item = QTableWidgetItem(info.name)
            self._plugins_table.setItem(row, 0, name_item)
            
            # 版本
            version_item = QTableWidgetItem(info.version)
            self._plugins_table.setItem(row, 1, version_item)
            
            # 描述
            desc_item = QTableWidgetItem(info.description)
            self._plugins_table.setItem(row, 2, desc_item)
            
            # 启用复选框
            checkbox = QCheckBox()
            checkbox.setChecked(enabled_plugins.get(info.name, False))
            checkbox.stateChanged.connect(lambda state, n=info.name: self._on_plugin_toggled(n, state))
            
            # 居中复选框
            container = QWidget()
            checkbox_layout = QHBoxLayout(container)
            checkbox_layout.addWidget(checkbox)
            checkbox_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            checkbox_layout.setContentsMargins(0, 0, 0, 0)
            self._plugins_table.setCellWidget(row, 3, container)
    
    def _reset_shortcut(self, row: int, key: str):
        """重置单个快捷键"""
        from core.config.defaults import DEFAULTS
        default_shortcuts = DEFAULTS.get("shortcuts", {})
        default_value = default_shortcuts.get(key, "")
        
        self._shortcuts_table.item(row, 1).setText(default_value)
    
    def _on_reset_shortcuts(self):
        """重置所有快捷键"""
        from core.config.defaults import DEFAULTS
        default_shortcuts = DEFAULTS.get("shortcuts", {})
        
        for row in range(self._shortcuts_table.rowCount()):
            key = self._shortcuts_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            if key in default_shortcuts:
                self._shortcuts_table.item(row, 1).setText(default_shortcuts[key])
    
    def _on_reset_osd(self):
        """重置 OSD 设置"""
        from core.config.defaults import DEFAULTS
        default_osd = DEFAULTS.get("osd", {})
        
        # 全局设置
        self._check_osd_enabled.setChecked(default_osd.get("enabled", True))
        
        # 音量 OSD
        volume_defaults = default_osd.get("types", {}).get("volume", {})
        self._check_osd_volume_enabled.setChecked(volume_defaults.get("enabled", True))
        self._spin_osd_volume_x.setValue(int(volume_defaults.get("x", 0.95) * 100))
        self._spin_osd_volume_y.setValue(int(volume_defaults.get("y", 0.05) * 100))
        
        align = volume_defaults.get("alignment", "right")
        align_map = {"left": 0, "center": 1, "right": 2}
        self._combo_osd_volume_align.setCurrentIndex(align_map.get(align, 2))
        
        self._spin_osd_volume_duration.setValue(volume_defaults.get("duration", 2000))
        self._check_osd_volume_progress.setChecked(volume_defaults.get("show_progress_bar", True))
        
        # 播放状态 OSD
        state_defaults = default_osd.get("types", {}).get("playback_state", {})
        self._check_osd_state_enabled.setChecked(state_defaults.get("enabled", True))
        self._spin_osd_state_x.setValue(int(state_defaults.get("x", 0.5) * 100))
        self._spin_osd_state_y.setValue(int(state_defaults.get("y", 0.5) * 100))
        
        align = state_defaults.get("alignment", "center")
        self._combo_osd_state_align.setCurrentIndex(align_map.get(align, 1))
        
        self._spin_osd_state_duration.setValue(state_defaults.get("duration", 1000))
        
        # 跳转进度 OSD
        seek_defaults = default_osd.get("types", {}).get("seek_progress", {})
        self._check_osd_seek_enabled.setChecked(seek_defaults.get("enabled", True))
        self._spin_osd_seek_x.setValue(int(seek_defaults.get("x", 0.05) * 100))
        self._spin_osd_seek_y.setValue(int(seek_defaults.get("y", 0.95) * 100))
        
        align = seek_defaults.get("alignment", "left")
        self._combo_osd_seek_align.setCurrentIndex(align_map.get(align, 0))
        
        self._spin_osd_seek_duration.setValue(seek_defaults.get("duration", 2000))
        self._check_osd_seek_progress.setChecked(seek_defaults.get("show_progress_bar", True))
    
    def _on_plugin_toggled(self, plugin_name: str, state: int):
        """插件启用状态变化"""
        enabled = state == Qt.CheckState.Checked.value
        self._config.set(f"plugins.enabled.{plugin_name}", enabled)
    
    def _save_settings(self):
        """保存设置"""
        # 常规设置
        theme = "dark" if self._combo_theme.currentIndex() == 0 else "light"
        self._config.set("general.theme", theme)
        self._config.set("general.start_fullscreen", self._check_start_fullscreen.isChecked())
        self._config.set("general.restore_position", self._check_restore_position.isChecked())
        self._config.set("playlist.auto_play_next", self._check_auto_play_next.isChecked())
        self._config.set("recent.max_count", self._spin_max_recent.value())
        
        # 播放器设置
        self._config.set("player.default_volume", self._spin_default_volume.value())
        self._config.set("player.volume_step", self._spin_volume_step.value())
        self._config.set("player.seek_step_ms", self._spin_seek_step.value())
        self._config.set("player.long_seek_step_ms", self._spin_long_seek_step.value())
        self._config.set("player.hardware_acceleration", self._check_hw_accel.isChecked())
        
        output_map = {0: "auto", 1: "opengl", 2: "direct3d", 3: "direct3d11"}
        self._config.set("player.video_output", output_map.get(self._combo_video_output.currentIndex(), "auto"))
        
        # 快捷键设置
        shortcuts = {}
        for row in range(self._shortcuts_table.rowCount()):
            key = self._shortcuts_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            shortcut = self._shortcuts_table.item(row, 1).text()
            shortcuts[key] = shortcut
        self._config.set("shortcuts", shortcuts)
        
        # OSD 设置
        self._save_osd_settings()
        
        # 保存到文件
        self._config.save()
        
        # 发送设置变化信号
        self.settings_changed.emit()
    
    def _save_osd_settings(self):
        """保存 OSD 设置"""
        # 全局设置
        self._config.set("osd.enabled", self._check_osd_enabled.isChecked())
        
        # 音量 OSD
        self._config.set("osd.types.volume.enabled", self._check_osd_volume_enabled.isChecked())
        self._config.set("osd.types.volume.x", self._spin_osd_volume_x.value() / 100)
        self._config.set("osd.types.volume.y", self._spin_osd_volume_y.value() / 100)
        
        align_map = {0: "left", 1: "center", 2: "right"}
        self._config.set("osd.types.volume.alignment", align_map.get(self._combo_osd_volume_align.currentIndex(), "right"))
        
        self._config.set("osd.types.volume.duration", self._spin_osd_volume_duration.value())
        self._config.set("osd.types.volume.show_progress_bar", self._check_osd_volume_progress.isChecked())
        
        # 播放状态 OSD
        self._config.set("osd.types.playback_state.enabled", self._check_osd_state_enabled.isChecked())
        self._config.set("osd.types.playback_state.x", self._spin_osd_state_x.value() / 100)
        self._config.set("osd.types.playback_state.y", self._spin_osd_state_y.value() / 100)
        self._config.set("osd.types.playback_state.alignment", align_map.get(self._combo_osd_state_align.currentIndex(), "center"))
        self._config.set("osd.types.playback_state.duration", self._spin_osd_state_duration.value())
        
        # 跳转进度 OSD
        self._config.set("osd.types.seek_progress.enabled", self._check_osd_seek_enabled.isChecked())
        self._config.set("osd.types.seek_progress.x", self._spin_osd_seek_x.value() / 100)
        self._config.set("osd.types.seek_progress.y", self._spin_osd_seek_y.value() / 100)
        self._config.set("osd.types.seek_progress.alignment", align_map.get(self._combo_osd_seek_align.currentIndex(), "left"))
        self._config.set("osd.types.seek_progress.duration", self._spin_osd_seek_duration.value())
        self._config.set("osd.types.seek_progress.show_progress_bar", self._check_osd_seek_progress.isChecked())
    
    def _on_apply(self):
        """应用设置"""
        self._save_settings()
    
    def _on_ok(self):
        """确定"""
        self._save_settings()
        self.accept()
    
    def _on_reset(self):
        """恢复默认设置"""
        reply = QMessageBox.question(
            self,
            "恢复默认设置",
            "确定要恢复所有默认设置吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self._config.reset()
            self._load_settings()
