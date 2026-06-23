"""播放列表视图"""

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QFileDialog, QAbstractItemView, QMenu
)
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction

from core.playlist import get_playlist_manager


class _DraggableListWidget(QListWidget):
    """支持内部拖拽排序的 QListWidget
    
    原生 InternalMove 模式仅视觉重排，不会通知父组件同步模型。
    此子类在 dropEvent 中计算 from/to 并发射 rows_moved 信号，
    由 PlaylistView 同步 PlaylistManager。
    """
    
    rows_moved = pyqtSignal(int, int)  # from_row, to_row
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
    
    def dropEvent(self, event):
        if event.source() is not self:
            # 非内部拖放，交由父组件处理（外部文件拖入）
            event.ignore()
            return
        
        from_row = self.currentRow()
        if from_row < 0:
            event.ignore()
            return
        
        # 计算目标行（基于鼠标位置）
        drop_row = self.indexAt(event.position().toPoint()).row()
        if drop_row < 0:
            drop_row = self.count() - 1
        
        # 不允许拖到自己
        if from_row == drop_row:
            event.ignore()
            return
        
        # 让 Qt 完成视觉移动
        super().dropEvent(event)
        
        # 计算移动后的实际新行：
        # Qt InternalMove 把 from 行移到 drop_row 之前。
        # 若 from < drop_row，因 from 已被移除，实际新行 = drop_row - 1
        # 若 from > drop_row，实际新行 = drop_row
        new_row = drop_row - 1 if from_row < drop_row else drop_row
        
        # 同步模型（PlaylistModel.move 的 to 语义为 pop from 后 insert to，
        # 即 to 是目标位置；此处 new_row 即为目标位置，与 model 一致）
        self.rows_moved.emit(from_row, new_row)


class PlaylistView(QWidget):
    """播放列表视图"""
    
    item_selected = pyqtSignal(int)  # 索引
    files_dropped = pyqtSignal(list)  # 文件路径列表
    set_video_shortcut_requested = pyqtSignal(int, str)  # 行索引, 文件路径
    clear_video_shortcut_requested = pyqtSignal(str)  # 文件路径
    
    SUPPORTED_EXTENSIONS = {
        ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm",
        ".m4v", ".ts", ".mts", ".m2ts", ".vob", ".ogv", ".3gp",
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a",
    }
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._playlist_manager = get_playlist_manager()
        self._video_shortcuts_map: dict[str, str] = {}
        self._setup_ui()
        self._connect_signals()
        self._setup_drag_drop()
    
    def _setup_ui(self):
        """初始化界面"""
        self.setMinimumWidth(250)
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        
        # 标题
        title_layout = QHBoxLayout()
        title_label = QLabel("播放列表")
        title_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        title_layout.addWidget(title_label)
        
        self._count_label = QLabel("0 项")
        self._count_label.setStyleSheet("color: #888888;")
        title_layout.addWidget(self._count_label)
        title_layout.addStretch()
        layout.addLayout(title_layout)
        
        # 按钮栏
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)
        
        self._btn_add = QPushButton("添加")
        self._btn_add.setFixedHeight(28)
        
        self._btn_remove = QPushButton("移除")
        self._btn_remove.setFixedHeight(28)
        
        self._btn_clear = QPushButton("清空")
        self._btn_clear.setFixedHeight(28)
        
        self._btn_move_up = QPushButton("↑")
        self._btn_move_up.setFixedSize(28, 28)
        self._btn_move_up.setToolTip("上移")
        
        self._btn_move_down = QPushButton("↓")
        self._btn_move_down.setFixedSize(28, 28)
        self._btn_move_down.setToolTip("下移")
        
        btn_layout.addWidget(self._btn_add)
        btn_layout.addWidget(self._btn_remove)
        btn_layout.addWidget(self._btn_clear)
        btn_layout.addStretch()
        btn_layout.addWidget(self._btn_move_up)
        btn_layout.addWidget(self._btn_move_down)
        layout.addLayout(btn_layout)
        
        # 播放列表（使用支持内部拖拽同步的子类）
        self._list_widget = _DraggableListWidget(self)
        self._list_widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list_widget.setAlternatingRowColors(True)
        self._list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list_widget.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._list_widget)

        # 所有按钮和列表不需要键盘焦点(避免偷走焦点导致快捷键失效)
        for w in (self._btn_add, self._btn_remove, self._btn_clear,
                  self._btn_move_up, self._btn_move_down, self._list_widget):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    
    def _connect_signals(self):
        """连接信号"""
        self._btn_add.clicked.connect(self._on_add_clicked)
        self._btn_remove.clicked.connect(self._on_remove_clicked)
        self._btn_clear.clicked.connect(self._on_clear_clicked)
        self._btn_move_up.clicked.connect(self._on_move_up)
        self._btn_move_down.clicked.connect(self._on_move_down)
        self._list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        # 内部拖拽同步模型
        self._list_widget.rows_moved.connect(self._on_rows_moved)
    
    def _setup_drag_drop(self):
        """设置外部文件拖入支持（父 widget 接收外部拖放）"""
        self.setAcceptDrops(True)
    
    def _on_rows_moved(self, from_row: int, to_row: int):
        """内部拖拽排序后同步模型"""
        self._playlist_manager.move(from_row, to_row)
        self.refresh()
        # 恢复选中行到新位置
        if 0 <= to_row < self._list_widget.count():
            self._list_widget.setCurrentRow(to_row)
    
    def dragEnterEvent(self, event):
        """拖入事件（仅接受外部文件拖入）"""
        if event.mimeData().hasUrls() and event.source() is not self._list_widget:
            event.acceptProposedAction()
    
    def dropEvent(self, event):
        """放下事件（仅处理外部文件拖入）"""
        if event.source() is self._list_widget:
            # 内部拖放由 _DraggableListWidget 处理
            event.ignore()
            return
        
        # 外部文件拖入
        files = []
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if self._is_supported(path):
                files.append(path)
        if files:
            self.files_dropped.emit(files)
    
    def _is_supported(self, file_path: str) -> bool:
        """检查文件是否支持"""
        import os
        ext = os.path.splitext(file_path)[1].lower()
        return ext in self.SUPPORTED_EXTENSIONS
    
    def _on_add_clicked(self):
        """添加按钮点击"""
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "选择媒体文件",
            "",
            "媒体文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm *.m4v *.ts *.mp3 *.wav *.flac *.aac *.ogg);;所有文件 (*)"
        )
        if files:
            self.files_dropped.emit(files)
    
    def _on_remove_clicked(self):
        """移除按钮点击"""
        current_row = self._list_widget.currentRow()
        if current_row >= 0:
            self._playlist_manager.remove(current_row)
            self.refresh()
    
    def _on_clear_clicked(self):
        """清空按钮点击"""
        self._playlist_manager.clear()
        self.refresh()
    
    def _on_move_up(self):
        """上移按钮"""
        row = self._list_widget.currentRow()
        if row > 0:
            self._playlist_manager.move(row, row - 1)
            self.refresh()
            self._list_widget.setCurrentRow(row - 1)
    
    def _on_move_down(self):
        """下移按钮"""
        row = self._list_widget.currentRow()
        if row >= 0 and row < self._list_widget.count() - 1:
            self._playlist_manager.move(row, row + 1)
            self.refresh()
            self._list_widget.setCurrentRow(row + 1)
    
    def _on_item_double_clicked(self, item: QListWidgetItem):
        """项目双击"""
        row = self._list_widget.row(item)
        self.item_selected.emit(row)
    
    def set_video_shortcuts_map(self, shortcuts_map: dict):
        self._video_shortcuts_map = shortcuts_map

    def _on_context_menu(self, pos):
        item = self._list_widget.itemAt(pos)
        if not item:
            return
        row = self._list_widget.row(item)
        playlist_items = self._playlist_manager.get_items()
        if row < 0 or row >= len(playlist_items):
            return
        file_path = playlist_items[row].file_path

        existing_shortcut = None
        for sc, p in self._video_shortcuts_map.items():
            if p == file_path:
                existing_shortcut = sc
                break

        menu = QMenu(self)

        if existing_shortcut:
            action_info = QAction(f"快捷键: {existing_shortcut}", self)
            action_info.setEnabled(False)
            menu.addAction(action_info)

            action_change = QAction("修改快捷键...", self)
            action_change.triggered.connect(lambda: self.set_video_shortcut_requested.emit(row, file_path))
            menu.addAction(action_change)

            action_clear = QAction("清除快捷键", self)
            action_clear.triggered.connect(lambda: self.clear_video_shortcut_requested.emit(file_path))
            menu.addAction(action_clear)
        else:
            action_set = QAction("设置视频快捷键...", self)
            action_set.triggered.connect(lambda: self.set_video_shortcut_requested.emit(row, file_path))
            menu.addAction(action_set)

        menu.exec(self._list_widget.mapToGlobal(pos))

    def refresh(self):
        self._list_widget.clear()
        items = self._playlist_manager.get_items()
        for item in items:
            list_item = QListWidgetItem(item.title)
            if item.is_current:
                list_item.setForeground(Qt.GlobalColor.cyan)
            self._list_widget.addItem(list_item)
        self._count_label.setText(f"{len(items)} 项")
    
    def set_current_index(self, index: int):
        """设置当前选中项"""
        self._list_widget.setCurrentRow(index)
