"""插件管理对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QLabel, QPushButton, QGroupBox, QFormLayout, QMessageBox,
    QSplitter, QWidget
)
from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont

from plugins import get_plugin_manager
from plugins.plugin_base import PluginInfo
from core.config import get_config
from ui.styles.icons import make_icon


class PluginManagerDialog(QDialog):
    """插件管理对话框"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pm = get_plugin_manager()
        self._config = get_config()
        self._cached_discovery = None  # 缓存 discover_plugins 结果

        self.setWindowTitle("插件管理")
        self.setMinimumSize(700, 480)
        self._init_ui()
        self._refresh_list()

    def _init_ui(self):
        layout = QVBoxLayout(self)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # 左侧：插件列表
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)

        self._list_widget = QListWidget()
        self._list_widget.setIconSize(QSize(10, 10))
        self._list_widget.currentRowChanged.connect(self._on_selection_changed)
        left_layout.addWidget(self._list_widget)

        # 左侧底部操作按钮
        btn_layout = QHBoxLayout()
        self._btn_refresh = QPushButton("重新扫描")
        self._btn_refresh.clicked.connect(self._on_refresh)
        btn_layout.addWidget(self._btn_refresh)
        btn_layout.addStretch()
        self._btn_enable_all = QPushButton("全部启用")
        self._btn_enable_all.clicked.connect(self._on_enable_all)
        btn_layout.addWidget(self._btn_enable_all)
        self._btn_disable_all = QPushButton("全部禁用")
        self._btn_disable_all.clicked.connect(self._on_disable_all)
        btn_layout.addWidget(self._btn_disable_all)
        left_layout.addLayout(btn_layout)

        splitter.addWidget(left)

        # 右侧：详情 + 操作
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(5, 5, 5, 5)

        # 详情分组
        detail_group = QGroupBox("插件详情")
        detail_layout = QFormLayout(detail_group)

        self._label_name = QLabel("—")
        title_font = QFont()
        title_font.setPointSize(12)
        title_font.setBold(True)
        self._label_name.setFont(title_font)
        detail_layout.addRow("名称:", self._label_name)

        self._label_version = QLabel("—")
        detail_layout.addRow("版本:", self._label_version)

        self._label_author = QLabel("—")
        detail_layout.addRow("作者:", self._label_author)

        self._label_status = QLabel("—")
        detail_layout.addRow("状态:", self._label_status)

        self._label_description = QLabel("—")
        self._label_description.setWordWrap(True)
        detail_layout.addRow("描述:", self._label_description)

        self._label_dependencies = QLabel("无")
        self._label_dependencies.setWordWrap(True)
        detail_layout.addRow("依赖:", self._label_dependencies)

        self._label_directory = QLabel("—")
        self._label_directory.setWordWrap(True)
        detail_layout.addRow("目录:", self._label_directory)

        right_layout.addWidget(detail_group)

        # 操作按钮
        action_group = QGroupBox("操作")
        action_layout = QHBoxLayout(action_group)

        self._btn_load = QPushButton("加载")
        self._btn_load.clicked.connect(self._on_load)
        action_layout.addWidget(self._btn_load)

        self._btn_unload = QPushButton("卸载")
        self._btn_unload.clicked.connect(self._on_unload)
        action_layout.addWidget(self._btn_unload)

        self._btn_enable = QPushButton("启用")
        self._btn_enable.clicked.connect(self._on_enable)
        action_layout.addWidget(self._btn_enable)

        self._btn_disable = QPushButton("禁用")
        self._btn_disable.clicked.connect(self._on_disable)
        action_layout.addWidget(self._btn_disable)

        self._btn_reload = QPushButton("重新加载")
        self._btn_reload.clicked.connect(self._on_reload)
        action_layout.addWidget(self._btn_reload)

        right_layout.addWidget(action_group)
        right_layout.addStretch()

        splitter.addWidget(right)
        splitter.setSizes([250, 450])

        layout.addWidget(splitter)

        # 底部关闭按钮
        bottom_layout = QHBoxLayout()
        bottom_layout.addStretch()
        btn_close = QPushButton("关闭")
        btn_close.clicked.connect(self.accept)
        bottom_layout.addWidget(btn_close)
        layout.addLayout(bottom_layout)

        self._update_buttons()

    def _refresh_list(self):
        """刷新插件列表（用缓存避免反复扫描磁盘，并尽量保持原选中项）

        以前每次刷新都强制选中第 0 行，于是"点启用 → 列表刷新 → 再点禁用"
        会作用到第一个插件上，看起来像"禁用错了插件"。
        """
        selected = self._selected_name()
        self._list_widget.blockSignals(True)
        try:
            self._list_widget.clear()
            if self._cached_discovery is None:
                self._cached_discovery = self._pm.discover_plugins()
            self._plugin_list = self._cached_discovery
            loaded = self._pm.get_loaded_plugins()

            for info in self._plugin_list:
                is_loaded = info.name in loaded
                is_enabled = self._pm.is_enabled(info.name)
                item = QListWidgetItem(f"{info.name}  v{info.version}")
                item.setIcon(self._status_icon(is_loaded, is_enabled))
                item.setData(Qt.ItemDataRole.UserRole, info)
                self._list_widget.addItem(item)

            target = 0
            if selected:
                for row in range(self._list_widget.count()):
                    item = self._list_widget.item(row)
                    info = item.data(Qt.ItemDataRole.UserRole) if item else None
                    if info and info.name == selected:
                        target = row
                        break
            if self._list_widget.count() > 0:
                self._list_widget.setCurrentRow(target)
        finally:
            self._list_widget.blockSignals(False)
        self._on_selection_changed(self._list_widget.currentRow())

    def _selected_name(self) -> str | None:
        """当前选中插件的名字（没有选中则 None）"""
        info = self._get_selected()
        return info.name if info else None

    def _status_icon(self, is_loaded: bool, is_enabled: bool):
        """插件状态圆点：绿色实心=已加载且启用，橙色空心=已加载未启用，灰色空心=未加载"""
        if is_loaded and is_enabled:
            name, color = "dot", "#43a047"
        elif is_loaded:
            name, color = "dot_hollow", "#fb8c00"
        else:
            name, color = "dot_hollow", "#9a9a9a"
        dpr = float(self.devicePixelRatioF()) or 1.0
        return make_icon(name, color, 10, dpr)
    def _on_selection_changed(self, row: int):
        """选择变化，更新详情"""
        self._update_buttons()
        if row < 0:
            self._clear_detail()
            return

        item = self._list_widget.item(row)
        info = item.data(Qt.ItemDataRole.UserRole)
        if not info:
            return

        self._label_name.setText(info.name)
        self._label_version.setText(info.version)
        self._label_author.setText(info.author or "未知")
        self._label_description.setText(info.description or "无描述")
        self._label_dependencies.setText(", ".join(info.dependencies) if info.dependencies else "无")
        self._label_directory.setText(str(self._pm._find_plugin_dir(info.name) or "—"))

        loaded = self._pm.get_loaded_plugins()
        if info.name in loaded:
            if self._pm.is_enabled(info.name):
                self._label_status.setText("已加载 · 已启用")
            else:
                self._label_status.setText("已加载 · 已禁用")
        else:
            self._label_status.setText("未加载")

    def _clear_detail(self):
        """清空详情"""
        for label in [self._label_name, self._label_version, self._label_author,
                      self._label_status, self._label_description, self._label_dependencies,
                      self._label_directory]:
            label.setText("—")

    def _update_buttons(self):
        """更新按钮状态"""
        row = self._list_widget.currentRow()
        if row < 0:
            self._btn_load.setEnabled(False)
            self._btn_unload.setEnabled(False)
            self._btn_enable.setEnabled(False)
            self._btn_disable.setEnabled(False)
            self._btn_reload.setEnabled(False)
            return

        item = self._list_widget.item(row)
        info = item.data(Qt.ItemDataRole.UserRole)
        if not info:
            return

        is_loaded = info.name in self._pm.get_loaded_plugins()
        is_enabled = self._pm.is_enabled(info.name)

        self._btn_load.setEnabled(not is_loaded)
        self._btn_unload.setEnabled(is_loaded)
        # 启用/禁用只看当前启用状态：未加载（= 上次被禁用）也要能直接启用
        self._btn_enable.setEnabled(not is_enabled)
        self._btn_disable.setEnabled(is_enabled)
        self._btn_reload.setEnabled(is_loaded)

    def _on_refresh(self):
        """重新扫描（清除缓存后刷新）"""
        self._cached_discovery = None
        self._refresh_list()

    def _persist_save(self) -> bool:
        """把配置写盘；失败就提示用户（别再静默丢设置）"""
        if self._config.save():
            return True
        QMessageBox.warning(
            self, "保存失败",
            "配置没能写入 config.toml，插件启用状态可能在重启后丢失。\n"
            "请检查该文件是否可写。")
        return False

    def _persist_enabled(self, name: str, enabled: bool) -> bool:
        """记录单个插件的启用状态并落盘"""
        self._config.set(f"plugins.enabled.{name}", enabled)
        return self._persist_save()

    def _enable_plugin(self, name: str) -> None:
        """启用插件（未加载时先加载，避免"启用按钮灰着没反应"）"""
        if name not in self._pm.get_loaded_plugins():
            self._pm.load_plugin(name)
        self._pm.enable_plugin(name)
        self._persist_enabled(name, True)

    def _disable_plugin(self, name: str) -> None:
        self._pm.disable_plugin(name)
        self._persist_enabled(name, False)

    def _on_enable_all(self):
        changed = False
        for i in range(self._list_widget.count()):
            info = self._list_widget.item(i).data(Qt.ItemDataRole.UserRole)
            if info and not self._pm.is_enabled(info.name):
                if info.name not in self._pm.get_loaded_plugins():
                    self._pm.load_plugin(info.name)
                self._pm.enable_plugin(info.name)
                self._config.set(f"plugins.enabled.{info.name}", True)
                changed = True
        if changed:
            self._persist_save()
        self._refresh_list()

    def _on_disable_all(self):
        changed = False
        for i in range(self._list_widget.count()):
            info = self._list_widget.item(i).data(Qt.ItemDataRole.UserRole)
            if info and self._pm.is_enabled(info.name):
                self._pm.disable_plugin(info.name)
                self._config.set(f"plugins.enabled.{info.name}", False)
                changed = True
        if changed:
            self._persist_save()
        self._refresh_list()

    def _on_load(self):
        info = self._get_selected()
        if info:
            self._pm.load_plugin(info.name)
            self._persist_enabled(info.name, True)
            self._refresh_list()

    def _on_unload(self):
        info = self._get_selected()
        if info:
            reply = QMessageBox.question(
                self, "确认卸载",
                f"确定要卸载插件 '{info.name}' 吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply == QMessageBox.StandardButton.Yes:
                self._pm.unload_plugin(info.name)
                self._persist_enabled(info.name, False)
                self._refresh_list()

    def _on_enable(self):
        info = self._get_selected()
        if info:
            self._enable_plugin(info.name)
            self._refresh_list()

    def _on_disable(self):
        info = self._get_selected()
        if info:
            self._disable_plugin(info.name)
            self._refresh_list()

    def _on_reload(self):
        info = self._get_selected()
        if info:
            if info.name in self._pm.get_loaded_plugins():
                self._pm.unload_plugin(info.name)
            self._pm.load_plugin(info.name)
            self._refresh_list()

    def _get_selected(self):
        row = self._list_widget.currentRow()
        if row < 0:
            return None
        item = self._list_widget.item(row)
        return item.data(Qt.ItemDataRole.UserRole) if item else None
