"""设置对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QWidget,
    QLabel, QComboBox, QCheckBox, QSpinBox, QPushButton,
    QGroupBox, QFormLayout, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QColorDialog
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeyEvent

from core.config import get_config
from plugins import get_plugin_manager


class SettingsDialog(QDialog):
    """设置对话框"""
    
    settings_changed = pyqtSignal()  # 设置变化信号
    
    def __init__(self, parent=None, plugin_pages: dict = None):
        super().__init__(parent)
        self._config = get_config()
        self._plugin_pages = plugin_pages or {}
        
        # 从插件元数据读取 OSD 覆盖层（不依赖插件是否加载）
        pm = get_plugin_manager()
        self._osd_overlays = {}
        for info in pm.discover_plugins():
            if info.osd_overlay:
                self._osd_overlays[info.name] = info.osd_overlay
        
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
        self._tab_widget.addTab(self._create_plugins_tab(), "插件")
        self._tab_widget.addTab(self._create_osd_tab(), "OSD")
        
        # 添加插件注册的设置页
        for title, factory in self._plugin_pages.items():
            try:
                widget = factory()
                self._tab_widget.addTab(widget, title)
            except Exception as e:
                print(f"Failed to create plugin settings page '{title}': {e}")
        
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
        
        self._combo_loop_mode = QComboBox()
        self._combo_loop_mode.addItems(["关闭循环", "单曲循环", "列表循环", "组内循环"])
        playlist_layout.addRow("循环模式:", self._combo_loop_mode)
        
        self._check_shuffle = QCheckBox("随机播放")
        playlist_layout.addRow(self._check_shuffle)

        self._check_group_autosave = QCheckBox("分组操作自动保存播放列表")
        self._check_group_autosave.setToolTip(
            "开启后添加进组/组间移动/组颜色等操作立即写入列表文件；\n"
            "关闭（默认）则退出程序或手动保存（Ctrl+S）时统一落盘")
        playlist_layout.addRow(self._check_group_autosave)
        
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
        self._check_hw_accel.setToolTip("更改后需重启应用生效")
        video_layout.addRow(self._check_hw_accel)

        self._combo_video_output = QComboBox()
        self._combo_video_output.addItems(["自动", "OpenGL", "Direct3D", "Direct3D11"])
        self._combo_video_output.setToolTip("更改后需重启应用生效")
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
        self._shortcuts_table.setColumnCount(4)
        self._shortcuts_table.setHorizontalHeaderLabels(["功能", "快捷键", "修改", "重置"])
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self._shortcuts_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self._shortcuts_table.setColumnWidth(1, 150)
        self._shortcuts_table.setColumnWidth(2, 60)
        self._shortcuts_table.setColumnWidth(3, 60)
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
    
    def _create_plugins_tab(self) -> QWidget:
        """创建插件管理标签页（只读概览）"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # 插件列表
        self._plugins_table = QTableWidget()
        self._plugins_table.setColumnCount(4)
        self._plugins_table.setHorizontalHeaderLabels(["名称", "版本", "描述", "状态"])
        self._plugins_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self._plugins_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self._plugins_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._plugins_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self._plugins_table.setColumnWidth(0, 120)
        self._plugins_table.setColumnWidth(1, 80)
        self._plugins_table.setColumnWidth(3, 80)
        self._plugins_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._plugins_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        
        layout.addWidget(self._plugins_table)
        
        # 按钮栏
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        self._btn_refresh_plugins = QPushButton("刷新")
        self._btn_refresh_plugins.clicked.connect(self._load_plugins)
        btn_layout.addWidget(self._btn_refresh_plugins)
        
        self._btn_open_manager = QPushButton("打开插件管理")
        self._btn_open_manager.clicked.connect(self._open_plugin_manager)
        btn_layout.addWidget(self._btn_open_manager)
        
        layout.addLayout(btn_layout)
        
        return tab
    
    def _open_plugin_manager(self):
        """打开插件管理对话框"""
        from ui.dialogs.plugin_manager_dialog import PluginManagerDialog
        dialog = PluginManagerDialog(self)
        dialog.exec()
        self._load_plugins()  # 刷新概览
    
    def _create_osd_tab(self) -> QWidget:
        """创建 OSD 设置标签页"""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        # OSD 选择器
        select_layout = QHBoxLayout()
        select_layout.addWidget(QLabel("选择 OSD:"))
        self._combo_osd_select = QComboBox()
        self._combo_osd_select.addItem("全局默认")
        config_osd = self._config.get("plugins.config.osd", {}) or {}
        all_names = set(self._osd_overlays.keys()) | set(config_osd.keys())
        for name in sorted(all_names):
            self._combo_osd_select.addItem(name)
        self._combo_osd_select.currentIndexChanged.connect(self._on_osd_select_changed)
        select_layout.addWidget(self._combo_osd_select)
        select_layout.addStretch()
        layout.addLayout(select_layout)
        
        # 全局样式设置
        self._osd_group = QGroupBox("全局默认")
        form = QFormLayout(self._osd_group)
        
        self._combo_osd_font = QComboBox()
        self._combo_osd_font.setEditable(True)
        self._combo_osd_font.addItems(["Microsoft YaHei", "SimHei", "Arial", "Segoe UI", "Consolas"])
        form.addRow("字体:", self._combo_osd_font)
        
        self._spin_osd_font_size = QSpinBox()
        self._spin_osd_font_size.setRange(6, 200)
        form.addRow("字号:", self._spin_osd_font_size)
        
        cl = QHBoxLayout()
        self._btn_osd_text_color = QPushButton()
        self._btn_osd_text_color.setFixedSize(30, 24)
        self._btn_osd_text_color.clicked.connect(lambda: self._pick_color("text"))
        cl.addWidget(QLabel("文字颜色:"))
        cl.addWidget(self._btn_osd_text_color); cl.addStretch()
        form.addRow(cl)
        
        bl = QHBoxLayout()
        self._btn_osd_bg_color = QPushButton()
        self._btn_osd_bg_color.setFixedSize(30, 24)
        self._btn_osd_bg_color.clicked.connect(lambda: self._pick_color("bg"))
        bl.addWidget(QLabel("背景颜色:"))
        bl.addWidget(self._btn_osd_bg_color); bl.addStretch()
        form.addRow(bl)
        
        self._check_osd_global_bold = QCheckBox("粗体")
        form.addRow(self._check_osd_global_bold)
        
        layout.addWidget(self._osd_group)
        
        # Overlay 专属独立设置
        self._overlay_group = QGroupBox("独立设置")
        oform = QFormLayout(self._overlay_group)
        
        pl = QHBoxLayout()
        pl.addWidget(QLabel("X:"))
        self._spin_osd_x = QSpinBox(); self._spin_osd_x.setRange(0, 1920)
        pl.addWidget(self._spin_osd_x)
        pl.addSpacing(12); pl.addWidget(QLabel("Y:"))
        self._spin_osd_y = QSpinBox(); self._spin_osd_y.setRange(0, 1080)
        pl.addWidget(self._spin_osd_y)
        self._check_osd_inherit_xy = QCheckBox("继承全局")
        pl.addWidget(self._check_osd_inherit_xy)
        oform.addRow("位置:", pl)
        
        sl = QHBoxLayout()
        self._spin_osd_ov_font_size = QSpinBox()
        self._spin_osd_ov_font_size.setRange(6, 200)
        sl.addWidget(self._spin_osd_ov_font_size)
        self._check_osd_inherit_size = QCheckBox("继承全局")
        sl.addWidget(self._check_osd_inherit_size)
        oform.addRow("字号:", sl)
        
        ocl = QHBoxLayout()
        self._btn_osd_ov_color = QPushButton()
        self._btn_osd_ov_color.setFixedSize(30, 24)
        self._btn_osd_ov_color.clicked.connect(lambda: self._pick_color("ov_text"))
        ocl.addWidget(QLabel("文字颜色:"))
        ocl.addWidget(self._btn_osd_ov_color)
        self._check_osd_inherit_color = QCheckBox("继承全局")
        ocl.addWidget(self._check_osd_inherit_color)
        oform.addRow(ocl)
        
        obgl = QHBoxLayout()
        self._btn_osd_ov_bg = QPushButton()
        self._btn_osd_ov_bg.setFixedSize(30, 24)
        self._btn_osd_ov_bg.clicked.connect(lambda: self._pick_color("ov_bg"))
        obgl.addWidget(QLabel("背景颜色:"))
        obgl.addWidget(self._btn_osd_ov_bg)
        self._check_osd_inherit_bg = QCheckBox("继承全局")
        obgl.addWidget(self._check_osd_inherit_bg)
        oform.addRow(obgl)
        
        bold_l = QHBoxLayout()
        self._check_osd_ov_bold = QCheckBox("粗体")
        bold_l.addWidget(self._check_osd_ov_bold)
        self._check_osd_inherit_bold = QCheckBox("继承全局")
        bold_l.addWidget(self._check_osd_inherit_bold)
        oform.addRow(bold_l)
        
        layout.addWidget(self._overlay_group)
        
        # 重置按钮
        reset_layout = QHBoxLayout()
        reset_layout.addStretch()
        self._btn_reset_osd = QPushButton("重置默认值")
        self._btn_reset_osd.clicked.connect(self._on_reset_osd)
        reset_layout.addWidget(self._btn_reset_osd)
        layout.addLayout(reset_layout)
        
        layout.addStretch()
        return tab
    
    def _on_osd_select_changed(self, idx: int):
        """OSD 选择变化"""
        name = self._combo_osd_select.currentText()
        is_global = (name == "全局默认")
        self._overlay_group.setVisible(not is_global)
        
        if is_global:
            return
        
        # 加载 overlay 专属默认值和当前配置
        defaults = self._osd_overlays.get(name, {})
        cfg = f"plugins.config.osd.{name}"
        
        self._spin_osd_x.setValue(self._config.get(f"{cfg}.x", defaults.get("x", 100)))
        self._spin_osd_y.setValue(self._config.get(f"{cfg}.y", defaults.get("y", 30)))
        ov_size = self._config.get(f"{cfg}.font_size")
        self._spin_osd_ov_font_size.setValue(ov_size if ov_size is not None else self._spin_osd_font_size.value())
        ov_color = self._config.get(f"{cfg}.text_color") or "#FFFFFF"
        self._osd_ov_text_color = ov_color
        self._btn_osd_ov_color.setStyleSheet(f"background-color: {ov_color}; min-width: 30px;")
        
        ov_bg = self._config.get(f"{cfg}.background_color") or "rgba(0, 0, 0, 150)"
        self._osd_ov_bg_color = ov_bg
        self._btn_osd_ov_bg.setStyleSheet(f"background-color: {ov_bg}; min-width: 30px;")
        
        ov_bold = self._config.get(f"{cfg}.bold")
        self._check_osd_ov_bold.setChecked(ov_bold if ov_bold is not None else self._check_osd_global_bold.isChecked())
        
        has_xy = self._config.get(f"{cfg}.x") is not None
        has_size = self._config.get(f"{cfg}.font_size") is not None
        has_color = self._config.get(f"{cfg}.text_color") is not None
        has_bg = self._config.get(f"{cfg}.background_color") is not None
        has_bold = self._config.get(f"{cfg}.bold") is not None
        self._check_osd_inherit_xy.setChecked(not has_xy)
        self._check_osd_inherit_size.setChecked(not has_size)
        self._check_osd_inherit_color.setChecked(not has_color)
        self._check_osd_inherit_bg.setChecked(not has_bg)
        self._check_osd_inherit_bold.setChecked(not has_bold)
    
    def _pick_color(self, which: str):
        """打开颜色选择器"""
        attr_map = {"text": ("_osd_text_color", self._btn_osd_text_color),
                    "bg": ("_osd_bg_color", self._btn_osd_bg_color),
                    "ov_text": ("_osd_ov_text_color", self._btn_osd_ov_color),
                    "ov_bg": ("_osd_ov_bg_color", self._btn_osd_ov_bg)}
        attr_name, btn = attr_map.get(which, (None, None))
        if not btn:
            return
        color = QColorDialog.getColor()
        if color.isValid():
            hex_color = color.name()
            setattr(self, attr_name, hex_color)
            btn.setStyleSheet(f"background-color: {hex_color}; min-width: 30px;")
    
    def _on_reset_osd(self):
        """重置 OSD 设置为默认值"""
        for key in ["font_size", "font_family", "text_color", "background_color", "bold"]:
            self._config.set(f"osd.style.{key}", None)
        for name in list(self._osd_overlays.keys()):
            for key in ["x", "y", "font_size", "text_color", "background_color", "bold"]:
                self._config.set(f"plugins.config.osd.{name}.{key}", None)
        self._config.save()
        self._load_osd_settings()
    
    def _load_settings(self):
        """加载设置"""
        # 常规设置
        theme = self._config.get("general.theme", "dark")
        self._combo_theme.setCurrentIndex(0 if theme == "dark" else 1)
        
        self._check_start_fullscreen.setChecked(self._config.get("general.start_fullscreen", False))
        self._check_restore_position.setChecked(self._config.get("general.restore_position", True))
        self._check_auto_play_next.setChecked(self._config.get("playlist.auto_play_next", True))
        
        loop_mode = self._config.get("playlist.loop_mode", "none")
        loop_map = {"none": 0, "single": 1, "all": 2, "group": 3}
        self._combo_loop_mode.setCurrentIndex(loop_map.get(loop_mode, 0))
        self._check_shuffle.setChecked(self._config.get("playlist.shuffle", False))
        self._check_group_autosave.setChecked(
            self._config.get("playlist.group_autosave", False))
        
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
        
        # 插件列表
        self._load_plugins()
        
        # OSD 设置
        self._load_osd_settings()
    
    def _load_osd_settings(self):
        """加载 OSD 设置"""
        # 每次加载时重建下拉框
        self._combo_osd_select.blockSignals(True)
        current = self._combo_osd_select.currentText()
        self._combo_osd_select.clear()
        self._combo_osd_select.addItem("全局默认")
        
        # 合并来源: _osd_overlays 注册表 + config 中已持久化的 OSD 专属配置
        config_osd = self._config.get("plugins.config.osd", {}) or {}
        all_names = set(self._osd_overlays.keys()) | set(config_osd.keys())
        for name in sorted(all_names):
            self._combo_osd_select.addItem(name)
        
        idx = self._combo_osd_select.findText(current)
        self._combo_osd_select.setCurrentIndex(idx if idx >= 0 else 0)
        self._combo_osd_select.blockSignals(False)
        
        self._spin_osd_font_size.setValue(self._config.get("osd.style.font_size", 18))
        
        font = self._config.get("osd.style.font_family", "Microsoft YaHei")
        idx = self._combo_osd_font.findText(font)
        if idx >= 0:
            self._combo_osd_font.setCurrentIndex(idx)
        
        self._osd_text_color = self._config.get("osd.style.text_color", "#FFFFFF")
        self._osd_bg_color = self._config.get("osd.style.background_color", "rgba(0, 0, 0, 150)")
        self._osd_ov_text_color = "#FFFFFF"
        self._osd_ov_bg_color = "rgba(0, 0, 0, 150)"
        self._btn_osd_text_color.setStyleSheet(f"background-color: {self._osd_text_color}; min-width: 30px;")
        self._btn_osd_bg_color.setStyleSheet(f"background-color: {self._osd_bg_color}; min-width: 30px;")
        
        self._check_osd_global_bold.setChecked(self._config.get("osd.style.bold", True))
        
        self._combo_osd_select.setCurrentIndex(0)  # 默认选中"全局默认"
        self._on_osd_select_changed(0)
    
    def _save_osd_settings(self):
        """保存 OSD 设置"""
        self._config.set("osd.style.font_size", self._spin_osd_font_size.value())
        self._config.set("osd.style.font_family", self._combo_osd_font.currentText())
        self._config.set("osd.style.text_color", self._osd_text_color)
        self._config.set("osd.style.background_color", self._osd_bg_color)
        self._config.set("osd.style.bold", self._check_osd_global_bold.isChecked())
        
        # 保存 overlay 专属设置
        selected = self._combo_osd_select.currentText()
        if selected != "全局默认":
            cfg = f"plugins.config.osd.{selected}"
            if not self._check_osd_inherit_xy.isChecked():
                self._config.set(f"{cfg}.x", self._spin_osd_x.value())
                self._config.set(f"{cfg}.y", self._spin_osd_y.value())
            if not self._check_osd_inherit_size.isChecked():
                self._config.set(f"{cfg}.font_size", self._spin_osd_ov_font_size.value())
            if not self._check_osd_inherit_color.isChecked():
                self._config.set(f"{cfg}.text_color", self._osd_ov_text_color)
            if not self._check_osd_inherit_bg.isChecked():
                self._config.set(f"{cfg}.background_color", self._osd_ov_bg_color)
            if not self._check_osd_inherit_bold.isChecked():
                self._config.set(f"{cfg}.bold", self._check_osd_ov_bold.isChecked())
        self._config.save()
    
    def _load_shortcuts(self):
        """加载快捷键设置"""
        shortcuts = self._config.get("shortcuts", {})
        
        # 硬编码的快捷键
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
            "screenshot": "截图",
            "frame_step": "逐帧前进",
            "frame_back_step": "逐帧后退",
            "sub_delay_up": "字幕延迟 +0.5s",
            "sub_delay_down": "字幕延迟 -0.5s",
            "audio_delay_up": "音频延迟 +0.5s",
            "audio_delay_down": "音频延迟 -0.5s",
            "play_timer_toggle": "计时器 暂停/继续",
            "play_timer_reset": "计时器 重置",
            "bookmark_list": "书签列表",
            "bookmark_prev": "上一个书签",
            "bookmark_next": "下一个书签",
        }
        
        # 从主窗口获取插件快捷键
        parent = self.parent()
        if hasattr(parent, '_plugin_shortcuts'):
            for config_name, (action, display_name, callback) in parent._plugin_shortcuts.items():
                shortcut_names[config_name] = display_name
        
        self._shortcuts_table.setRowCount(len(shortcut_names))
        
        for row, (key, name) in enumerate(shortcut_names.items()):
            # 功能名称
            name_item = QTableWidgetItem(name)
            self._shortcuts_table.setItem(row, 0, name_item)
            
            # 快捷键
            shortcut = shortcuts.get(key, "")
            shortcut_item = QTableWidgetItem(shortcut)
            self._shortcuts_table.setItem(row, 1, shortcut_item)
            
            # 修改按钮
            btn_modify = QPushButton("修改")
            btn_modify.setFixedWidth(56)
            btn_modify.clicked.connect(lambda checked, r=row, k=key: self._on_modify_shortcut(r, k))
            self._shortcuts_table.setCellWidget(row, 2, btn_modify)
            
            # 重置按钮
            btn_reset = QPushButton("重置")
            btn_reset.setFixedWidth(56)
            btn_reset.clicked.connect(lambda checked, r=row, k=key: self._reset_shortcut(r, k))
            self._shortcuts_table.setCellWidget(row, 3, btn_reset)
            
            # 存储快捷键键名
            name_item.setData(Qt.ItemDataRole.UserRole, key)
    
    def _load_plugins(self):
        """加载插件列表"""
        plugin_manager = get_plugin_manager()
        discovered = plugin_manager.discover_plugins()
        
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
            
            # 状态（只读文本）
            if info.name in plugin_manager.get_loaded_plugins():
                if plugin_manager.is_enabled(info.name):
                    status = "已启用"
                else:
                    status = "已禁用"
            else:
                status = "未加载"
            status_item = QTableWidgetItem(status)
            self._plugins_table.setItem(row, 3, status_item)
    
    def _on_modify_shortcut(self, row: int, key: str):
        """修改快捷键 - 弹出按键捕获对话框"""
        dlg = QDialog(self)
        dlg.setWindowTitle("按下新快捷键")
        dlg.setFixedSize(300, 100)
        dlg_layout = QVBoxLayout(dlg)
        label = QLabel(f"按下 {key} 的新快捷键...")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dlg_layout.addWidget(label)
        
        def capture_key(event: QKeyEvent):
            # ESC 取消捕获，不写入快捷键
            if event.key() == Qt.Key.Key_Escape:
                dlg.reject()
                return
            # 忽略独立修饰键，等待完整组合键
            if event.key() in (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt,
                                Qt.Key.Key_Meta, Qt.Key.Key_AltGr):
                return
            name = self._key_event_to_name(event)
            if not name:
                return
            # 冲突检测
            for r in range(self._shortcuts_table.rowCount()):
                if r == row:
                    continue
                existing = self._shortcuts_table.item(r, 1)
                if existing and existing.text() == name:
                    func_name = self._shortcuts_table.item(r, 0).text()
                    reply = QMessageBox.warning(
                        dlg, "快捷键冲突",
                        f"'{name}' 已被 '{func_name}' 使用。\n是否覆盖？",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                    if reply != QMessageBox.StandardButton.Yes:
                        return
                    existing.setText("")
                    break
            self._shortcuts_table.item(row, 1).setText(name)
            dlg.accept()
        
        dlg.keyPressEvent = capture_key
        dlg.exec()
        dlg.deleteLater()
    
    @staticmethod
    def _key_event_to_name(event: QKeyEvent) -> str:
        """将 QKeyEvent 转换为快捷键名称"""
        from PyQt6.QtCore import Qt
        key = event.key()
        mods = event.modifiers()
        parts = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        
        # 提取主键名
        key_map = {
            Qt.Key.Key_Space: "Space", Qt.Key.Key_Return: "Return",
            Qt.Key.Key_Escape: "Escape", Qt.Key.Key_Tab: "Tab",
            Qt.Key.Key_Backspace: "Backspace", Qt.Key.Key_Delete: "Delete",
            Qt.Key.Key_Insert: "Insert", Qt.Key.Key_Home: "Home",
            Qt.Key.Key_End: "End", Qt.Key.Key_PageUp: "PageUp",
            Qt.Key.Key_PageDown: "PageDown",
            Qt.Key.Key_Left: "Left", Qt.Key.Key_Right: "Right",
            Qt.Key.Key_Up: "Up", Qt.Key.Key_Down: "Down",
        }
        key_name = key_map.get(key, "")
        if not key_name and Qt.Key.Key_F1 <= key <= Qt.Key.Key_F35:
            key_name = f"F{key - Qt.Key.Key_F1.value + 1}"
        if not key_name and key < 0x1000000:
            try:
                char = chr(int(key))
                if char.isprintable() and not char.isspace():
                    key_name = char.upper()
            except (ValueError, OverflowError):
                pass
        
        if key_name:
            parts.append(key_name)
        return "+".join(parts) if parts else ""
    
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
    
    def _save_settings(self):
        """保存设置"""
        # 常规设置
        theme = "dark" if self._combo_theme.currentIndex() == 0 else "light"
        self._config.set("general.theme", theme)
        self._config.set("general.start_fullscreen", self._check_start_fullscreen.isChecked())
        self._config.set("general.restore_position", self._check_restore_position.isChecked())
        self._config.set("playlist.auto_play_next", self._check_auto_play_next.isChecked())
        loop_map = {0: "none", 1: "single", 2: "all", 3: "group"}
        self._config.set("playlist.loop_mode", loop_map.get(self._combo_loop_mode.currentIndex(), "none"))
        self._config.set("playlist.shuffle", self._check_shuffle.isChecked())
        self._config.set("playlist.group_autosave",
                         self._check_group_autosave.isChecked())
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
        
        # OSD 设置（必须在 config.save() 之前）
        self._save_osd_settings()
        
        # 保存到文件
        self._config.save()
        
        # 发送设置变化信号
        self.settings_changed.emit()
    
    def _on_apply(self):
        """应用设置"""
        self._save_settings()
    
    def _on_ok(self):
        """确定"""
        self._save_settings()
        self.accept()
    
    def _on_reset(self):
        """恢复默认设置（只重置界面控件，点"确定/应用"后才写入配置，
        避免点取消后默认值仍意外落盘）"""
        reply = QMessageBox.question(
            self,
            "恢复默认设置",
            "确定要将界面上的设置恢复为默认值吗？\n（需点击\"确定\"或\"应用\"后才会生效）",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        # 常规
        self._combo_theme.setCurrentIndex(0)
        self._check_start_fullscreen.setChecked(False)
        self._check_restore_position.setChecked(True)
        self._check_auto_play_next.setChecked(True)
        self._combo_loop_mode.setCurrentIndex(0)
        self._check_shuffle.setChecked(False)
        self._check_group_autosave.setChecked(False)
        self._spin_max_recent.setValue(20)

        # 播放器
        self._spin_default_volume.setValue(80)
        self._spin_volume_step.setValue(5)
        self._spin_seek_step.setValue(5000)
        self._spin_long_seek_step.setValue(30000)
        self._check_hw_accel.setChecked(True)
        self._combo_video_output.setCurrentIndex(0)

        # 快捷键
        self._on_reset_shortcuts()
