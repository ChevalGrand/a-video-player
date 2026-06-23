"""片段管理对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QPushButton, QTableWidget, QTableWidgetItem,
    QLineEdit, QComboBox, QMessageBox, QFileDialog,
    QHeaderView, QTimeEdit, QStyledItemDelegate,
    QFormLayout, QWidget
)
from PyQt6.QtCore import Qt, pyqtSignal, QTime
from PyQt6.QtGui import QColor

from .segment_manager import SegmentManager
from .data_models import VideoSegment, Tag


class SegmentDialog(QDialog):
    """片段管理对话框"""
    
    segment_selected = pyqtSignal(int)  # 片段起始位置（毫秒）
    
    def __init__(self, segment_manager: SegmentManager,
                 file_path: str, current_position: int = 0,
                 format_time: callable = None,
                 parent=None):
        super().__init__(parent)
        self._segment_manager = segment_manager
        self._file_path = file_path
        self._current_position = current_position
        self._format_time = format_time or (lambda ms: f"{ms}ms")
        
        self.setWindowTitle("片段管理器")
        self.setMinimumSize(750, 650)
        self._init_ui()
        self._load_segments()
        self._load_tags()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        # 添加片段区域
        add_group = QGroupBox("添加片段")
        add_layout = QFormLayout(add_group)
        
        # 起点
        start_layout = QHBoxLayout()
        self._start_time = QTimeEdit()
        self._start_time.setDisplayFormat("HH:mm:ss")
        self._start_time.setTime(QTime(0, 0, 0))
        start_layout.addWidget(self._start_time)
        
        start_current_btn = QPushButton("当前")
        start_current_btn.setToolTip("使用当前播放位置")
        start_current_btn.clicked.connect(self._on_set_start_current)
        start_layout.addWidget(start_current_btn)
        
        add_layout.addRow("起点:", start_layout)
        
        # 终点
        end_layout = QHBoxLayout()
        self._end_time = QTimeEdit()
        self._end_time.setDisplayFormat("HH:mm:ss")
        self._end_time.setTime(QTime(0, 0, 10))
        end_layout.addWidget(self._end_time)
        
        end_current_btn = QPushButton("当前")
        end_current_btn.setToolTip("使用当前播放位置")
        end_current_btn.clicked.connect(self._on_set_end_current)
        end_layout.addWidget(end_current_btn)
        
        add_layout.addRow("终点:", end_layout)
        
        # 名称
        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("片段名称（可选）")
        add_layout.addRow("名称:", self._name_input)
        
        # 标签
        tag_layout = QHBoxLayout()
        self._tag_combo = QComboBox()
        self._tag_combo.setEditable(True)
        self._tag_combo.setPlaceholderText("选择或输入标签")
        tag_layout.addWidget(self._tag_combo)
        
        add_btn = QPushButton("添加片段")
        add_btn.clicked.connect(self._on_add_segment)
        tag_layout.addWidget(add_btn)
        
        add_layout.addRow("标签:", tag_layout)
        
        layout.addWidget(add_group)
        
        # 片段列表区域
        list_group = QGroupBox("片段列表")
        list_layout = QVBoxLayout(list_group)
        
        # 筛选和排序
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("筛选:"))
        
        self._filter_combo = QComboBox()
        self._filter_combo.addItem("全部标签")
        self._filter_combo.currentTextChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self._filter_combo)
        
        filter_layout.addWidget(QLabel("排序:"))
        
        self._sort_combo = QComboBox()
        self._sort_combo.addItems(["按时间", "按名称", "按标签"])
        self._sort_combo.currentTextChanged.connect(self._on_sort_changed)
        filter_layout.addWidget(self._sort_combo)
        
        filter_layout.addStretch()
        list_layout.addLayout(filter_layout)
        
        # 片段表格
        self._table = QTableWidget()
        self._table.setColumnCount(5)
        self._table.setHorizontalHeaderLabels(["#", "名称", "起点", "终点", "标签"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.doubleClicked.connect(self._on_table_double_clicked)
        list_layout.addWidget(self._table)
        
        # 操作按钮
        btn_layout = QHBoxLayout()
        
        goto_btn = QPushButton("跳转")
        goto_btn.setToolTip("跳转到选中片段的起点")
        goto_btn.clicked.connect(self._on_goto_segment)
        btn_layout.addWidget(goto_btn)
        
        edit_btn = QPushButton("编辑")
        edit_btn.clicked.connect(self._on_edit_segment)
        btn_layout.addWidget(edit_btn)
        
        delete_btn = QPushButton("删除")
        delete_btn.clicked.connect(self._on_delete_segment)
        btn_layout.addWidget(delete_btn)
        
        btn_layout.addStretch()
        
        import_btn = QPushButton("导入")
        import_btn.clicked.connect(self._on_import)
        btn_layout.addWidget(import_btn)
        
        export_btn = QPushButton("导出")
        export_btn.clicked.connect(self._on_export)
        btn_layout.addWidget(export_btn)
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self._load_segments)
        btn_layout.addWidget(refresh_btn)
        
        list_layout.addLayout(btn_layout)
        
        layout.addWidget(list_group)
        
        # 标签管理区域
        tag_group = QGroupBox("标签管理")
        tag_manage_layout = QHBoxLayout(tag_group)
        
        self._tag_list = QComboBox()
        self._tag_list.setMinimumWidth(150)
        tag_manage_layout.addWidget(self._tag_list)
        
        add_tag_btn = QPushButton("添加标签")
        add_tag_btn.clicked.connect(self._on_add_tag)
        tag_manage_layout.addWidget(add_tag_btn)
        
        edit_tag_btn = QPushButton("编辑标签")
        edit_tag_btn.clicked.connect(self._on_edit_tag)
        tag_manage_layout.addWidget(edit_tag_btn)
        
        delete_tag_btn = QPushButton("删除标签")
        delete_tag_btn.clicked.connect(self._on_delete_tag)
        tag_manage_layout.addWidget(delete_tag_btn)
        
        tag_manage_layout.addStretch()
        
        layout.addWidget(tag_group)
        
        # 关闭按钮
        close_layout = QHBoxLayout()
        close_layout.addStretch()
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        close_layout.addWidget(close_btn)
        
        layout.addLayout(close_layout)
    
    def _time_to_ms(self, time: QTime) -> int:
        """将 QTime 转换为毫秒"""
        return time.hour() * 3600000 + time.minute() * 60000 + time.second() * 1000
    
    def _ms_to_time(self, ms: int) -> QTime:
        """将毫秒转换为 QTime"""
        seconds = ms // 1000
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        return QTime(hours, minutes, seconds)
    
    def _load_segments(self):
        """加载片段列表"""
        self._table.setRowCount(0)
        
        segments = self._segment_manager.get_segments(self._file_path)
        
        # 获取当前筛选条件
        filter_text = self._filter_combo.currentText()
        if filter_text != "全部标签":
            segments = [s for s in segments if filter_text in s.tags]
        
        # 获取当前排序方式
        sort_text = self._sort_combo.currentText()
        if sort_text == "按时间":
            segments.sort(key=lambda s: s.start_ms)
        elif sort_text == "按名称":
            segments.sort(key=lambda s: s.name)
        elif sort_text == "按标签":
            segments.sort(key=lambda s: s.tags[0] if s.tags else "")
        
        for i, segment in enumerate(segments):
            self._table.insertRow(i)
            
            # 序号
            self._table.setItem(i, 0, QTableWidgetItem(str(i + 1)))
            
            # 名称
            self._table.setItem(i, 1, QTableWidgetItem(segment.name))
            
            # 起点
            start_str = self._format_time(segment.start_ms)
            self._table.setItem(i, 2, QTableWidgetItem(start_str))
            
            # 终点
            end_str = self._format_time(segment.end_ms)
            self._table.setItem(i, 3, QTableWidgetItem(end_str))
            
            # 标签
            tags_str = ", ".join(segment.tags) if segment.tags else ""
            self._table.setItem(i, 4, QTableWidgetItem(tags_str))
            
            # 存储片段数据
            for col in range(5):
                self._table.item(i, col).setData(Qt.ItemDataRole.UserRole, segment)
    
    def _load_tags(self):
        """加载标签列表"""
        self._tag_combo.blockSignals(True)
        self._filter_combo.blockSignals(True)
        self._tag_combo.clear()
        self._tag_list.clear()
        
        tags = self._segment_manager.get_tags()
        
        self._tag_combo.addItem("")
        for tag in tags:
            self._tag_combo.addItem(tag.name)
            self._tag_list.addItem(tag.name)
        
        # 筛选下拉框（修复：原代码误写入 _tag_combo，此处应为 _filter_combo）
        self._filter_combo.clear()
        self._filter_combo.addItem("全部标签")
        for tag in tags:
            self._filter_combo.addItem(tag.name)
        
        self._tag_combo.blockSignals(False)
        self._filter_combo.blockSignals(False)
    
    def _on_set_start_current(self):
        """设置起点为当前播放位置"""
        time = self._ms_to_time(self._current_position)
        self._start_time.setTime(time)
    
    def _on_set_end_current(self):
        """设置终点为当前播放位置"""
        time = self._ms_to_time(self._current_position)
        self._end_time.setTime(time)
    
    def _on_add_segment(self):
        """添加片段"""
        start_ms = self._time_to_ms(self._start_time.time())
        end_ms = self._time_to_ms(self._end_time.time())
        
        # 确保 start < end
        if start_ms > end_ms:
            start_ms, end_ms = end_ms, start_ms
        
        name = self._name_input.text().strip()
        tag = self._tag_combo.currentText().strip()
        tags = [tag] if tag else []
        
        segment = self._segment_manager.add_segment(
            self._file_path, start_ms, end_ms,
            name=name, tags=tags
        )
        
        # 清空输入
        self._name_input.clear()
        
        # 刷新列表
        self._load_segments()
        
        print(f"[SegmentDialog] 添加片段: {segment.name}")
    
    def _on_edit_segment(self):
        """编辑选中的片段"""
        current_row = self._table.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "提示", "请先选择要编辑的片段")
            return
        
        # 获取当前片段
        item = self._table.item(current_row, 0)
        segment = item.data(Qt.ItemDataRole.UserRole)
        
        # 找到片段在列表中的索引
        segments = self._segment_manager.get_segments(self._file_path)
        try:
            index = segments.index(segment)
        except ValueError:
            return
        
        # 创建编辑对话框
        dialog = SegmentEditDialog(segment, self._format_time, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            # 更新片段
            new_data = dialog.get_data()
            self._segment_manager.update_segment(
                self._file_path, index, **new_data
            )
            self._load_segments()
            print(f"[SegmentDialog] 更新片段: {segment.name}")
    
    def _on_delete_segment(self):
        """删除选中的片段"""
        current_row = self._table.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "提示", "请先选择要删除的片段")
            return
        
        # 获取当前片段
        item = self._table.item(current_row, 0)
        segment = item.data(Qt.ItemDataRole.UserRole)
        
        # 找到片段在列表中的索引
        segments = self._segment_manager.get_segments(self._file_path)
        try:
            index = segments.index(segment)
        except ValueError:
            return
        
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除片段 \"{segment.name}\" 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self._segment_manager.remove_segment(self._file_path, index)
            self._load_segments()
            print(f"[SegmentDialog] 删除片段: {segment.name}")
    
    def _on_goto_segment(self):
        """跳转到选中片段的起点"""
        current_row = self._table.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "提示", "请先选择要跳转的片段")
            return
        
        # 获取当前片段
        item = self._table.item(current_row, 0)
        segment = item.data(Qt.ItemDataRole.UserRole)
        
        self.segment_selected.emit(segment.start_ms)
    
    def _on_table_double_clicked(self, index):
        """双击表格行"""
        segment = self._table.item(index.row(), 0).data(Qt.ItemDataRole.UserRole)
        self.segment_selected.emit(segment.start_ms)
    
    def _on_filter_changed(self, text: str):
        """筛选条件变化"""
        self._load_segments()
    
    def _on_sort_changed(self, text: str):
        """排序方式变化"""
        self._load_segments()
    
    def _on_import(self):
        """导入片段"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "导入片段数据", "",
            "JSON 文件 (*.json);;所有文件 (*)"
        )
        
        if not file_path:
            return
        
        try:
            import json
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            success = self._segment_manager.import_segments(data)
            if success:
                self._load_segments()
                self._load_tags()
                QMessageBox.information(self, "成功", "片段数据导入成功")
            else:
                QMessageBox.warning(self, "失败", "片段数据导入失败")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"导入失败: {e}")
    
    def _on_export(self):
        """导出片段"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出片段数据", "",
            "JSON 文件 (*.json);;所有文件 (*)"
        )
        
        if not file_path:
            return
        
        try:
            import json
            data = self._segment_manager.export_segments(self._file_path)
            
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            
            QMessageBox.information(self, "成功", f"片段数据已导出到:\n{file_path}")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"导出失败: {e}")
    
    def _on_add_tag(self):
        """添加标签"""
        dialog = TagEditDialog(parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            name, color = dialog.get_data()
            if name:
                self._segment_manager.add_tag(name, color)
                self._load_tags()
                print(f"[SegmentDialog] 添加标签: {name}")
    
    def _on_edit_tag(self):
        """编辑标签"""
        tag_name = self._tag_list.currentText()
        if not tag_name:
            QMessageBox.information(self, "提示", "请先选择要编辑的标签")
            return
        
        tag = self._segment_manager.get_tag(tag_name)
        if not tag:
            return
        
        dialog = TagEditDialog(tag, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_name, new_color = dialog.get_data()
            if new_name:
                # 删除旧标签，添加新标签
                self._segment_manager.remove_tag(tag_name)
                self._segment_manager.add_tag(new_name, new_color)
                self._load_tags()
                print(f"[SegmentDialog] 更新标签: {tag_name} -> {new_name}")
    
    def _on_delete_tag(self):
        """删除标签"""
        tag_name = self._tag_list.currentText()
        if not tag_name:
            QMessageBox.information(self, "提示", "请先选择要删除的标签")
            return
        
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"确定要删除标签 \"{tag_name}\" 吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self._segment_manager.remove_tag(tag_name)
            self._load_tags()
            print(f"[SegmentDialog] 删除标签: {tag_name}")


class SegmentEditDialog(QDialog):
    """片段编辑对话框"""
    
    def __init__(self, segment: VideoSegment, format_time: callable = None, parent=None):
        super().__init__(parent)
        self._segment = segment
        self._format_time = format_time or (lambda ms: f"{ms}ms")
        
        self.setWindowTitle("编辑片段")
        self.setMinimumSize(400, 300)
        self._init_ui()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        form_layout = QFormLayout()
        
        # 名称
        self._name_input = QLineEdit(self._segment.name)
        form_layout.addRow("名称:", self._name_input)
        
        # 起点
        start_layout = QHBoxLayout()
        self._start_time = QTimeEdit()
        self._start_time.setDisplayFormat("HH:mm:ss")
        self._start_time.setTime(self._ms_to_time(self._segment.start_ms))
        start_layout.addWidget(self._start_time)
        form_layout.addRow("起点:", start_layout)
        
        # 终点
        end_layout = QHBoxLayout()
        self._end_time = QTimeEdit()
        self._end_time.setDisplayFormat("HH:mm:ss")
        self._end_time.setTime(self._ms_to_time(self._segment.end_ms))
        end_layout.addWidget(self._end_time)
        form_layout.addRow("终点:", end_layout)
        
        # 标签
        self._tags_input = QLineEdit(", ".join(self._segment.tags))
        self._tags_input.setPlaceholderText("多个标签用逗号分隔")
        form_layout.addRow("标签:", self._tags_input)
        
        layout.addLayout(form_layout)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self.accept)
        btn_layout.addWidget(ok_btn)
        
        layout.addLayout(btn_layout)
    
    def _time_to_ms(self, time: QTime) -> int:
        """将 QTime 转换为毫秒"""
        return time.hour() * 3600000 + time.minute() * 60000 + time.second() * 1000
    
    def _ms_to_time(self, ms: int) -> QTime:
        """将毫秒转换为 QTime"""
        seconds = ms // 1000
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        return QTime(hours, minutes, seconds)
    
    def get_data(self) -> dict:
        """获取编辑后的数据"""
        start_ms = self._time_to_ms(self._start_time.time())
        end_ms = self._time_to_ms(self._end_time.time())
        
        tags_text = self._tags_input.text().strip()
        tags = [t.strip() for t in tags_text.split(",") if t.strip()]
        
        return {
            "name": self._name_input.text().strip(),
            "start_ms": start_ms,
            "end_ms": end_ms,
            "tags": tags
        }


class TagEditDialog(QDialog):
    """标签编辑对话框"""
    
    def __init__(self, tag: Tag = None, parent=None):
        super().__init__(parent)
        self._tag = tag
        
        self.setWindowTitle("编辑标签" if tag else "添加标签")
        self.setMinimumSize(300, 150)
        self._init_ui()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        form_layout = QFormLayout()
        
        # 名称
        self._name_input = QLineEdit(self._tag.name if self._tag else "")
        self._name_input.setPlaceholderText("标签名称")
        form_layout.addRow("名称:", self._name_input)
        
        # 颜色
        color_layout = QHBoxLayout()
        self._color_input = QLineEdit(self._tag.color if self._tag else "#FFFFFF")
        self._color_input.setPlaceholderText("#FFFFFF")
        color_layout.addWidget(self._color_input)
        
        color_preview = QLabel()
        color_preview.setFixedSize(24, 24)
        color_preview.setStyleSheet(f"background-color: {self._tag.color if self._tag else '#FFFFFF'};")
        color_layout.addWidget(color_preview)
        
        form_layout.addRow("颜色:", color_layout)
        
        layout.addLayout(form_layout)
        
        # 按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        ok_btn = QPushButton("确定")
        ok_btn.clicked.connect(self.accept)
        btn_layout.addWidget(ok_btn)
        
        layout.addLayout(btn_layout)
    
    def get_data(self) -> tuple[str, str]:
        """获取编辑后的数据"""
        return self._name_input.text().strip(), self._color_input.text().strip()
