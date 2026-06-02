"""书签对话框"""

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QPushButton, QListWidget, QListWidgetItem,
    QLineEdit, QComboBox, QMessageBox, QInputDialog
)
from PyQt6.QtCore import Qt, pyqtSignal

from core.bookmark_manager import BookmarkManager, Bookmark


class BookmarkDialog(QDialog):
    """书签对话框"""
    
    bookmark_selected = pyqtSignal(int)  # 书签位置（毫秒）
    
    def __init__(self, bookmark_manager: BookmarkManager,
                 file_path: str, current_position: int = 0,
                 format_time: callable = None,
                 parent=None):
        super().__init__(parent)
        self._bookmark_manager = bookmark_manager
        self._file_path = file_path
        self._current_position = current_position
        self._format_time = format_time or (lambda ms: f"{ms}ms")
        
        self.setWindowTitle("书签管理")
        self.setMinimumSize(500, 400)
        self._init_ui()
        self._load_bookmarks()
    
    def _init_ui(self):
        """初始化界面"""
        layout = QVBoxLayout(self)
        
        # 添加书签区域
        add_group = QGroupBox("添加书签")
        add_layout = QHBoxLayout(add_group)
        
        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("书签名称（可选）")
        add_layout.addWidget(self._name_input)
        
        self._category_combo = QComboBox()
        self._category_combo.addItems(self._bookmark_manager.get_categories())
        add_layout.addWidget(self._category_combo)
        
        add_btn = QPushButton("添加")
        add_btn.clicked.connect(self._on_add)
        add_layout.addWidget(add_btn)
        
        layout.addWidget(add_group)
        
        # 书签列表
        list_group = QGroupBox("书签列表")
        list_layout = QVBoxLayout(list_group)
        
        # 分类过滤
        filter_layout = QHBoxLayout()
        filter_layout.addWidget(QLabel("分类:"))
        
        self._filter_combo = QComboBox()
        self._filter_combo.addItem("全部")
        self._filter_combo.addItems(self._bookmark_manager.get_categories())
        self._filter_combo.currentTextChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(self._filter_combo)
        
        filter_layout.addStretch()
        list_layout.addLayout(filter_layout)
        
        # 书签列表
        self._bookmark_list = QListWidget()
        self._bookmark_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        list_layout.addWidget(self._bookmark_list)
        
        # 列表操作按钮
        btn_layout = QHBoxLayout()
        
        goto_btn = QPushButton("跳转")
        goto_btn.clicked.connect(self._on_goto)
        btn_layout.addWidget(goto_btn)
        
        delete_btn = QPushButton("删除")
        delete_btn.clicked.connect(self._on_delete)
        btn_layout.addWidget(delete_btn)
        
        btn_layout.addStretch()
        
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self._load_bookmarks)
        btn_layout.addWidget(refresh_btn)
        
        list_layout.addLayout(btn_layout)
        
        layout.addWidget(list_group)
        
        # 关闭按钮
        close_layout = QHBoxLayout()
        close_layout.addStretch()
        
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        close_layout.addWidget(close_btn)
        
        layout.addLayout(close_layout)
    
    def _load_bookmarks(self, category: str = None):
        """加载书签列表"""
        self._bookmark_list.clear()
        
        bookmarks = self._bookmark_manager.get_bookmarks(self._file_path, category)
        
        for i, bookmark in enumerate(bookmarks):
            time_str = self._format_time(bookmark.position_ms)
            name = bookmark.name or time_str
            category = bookmark.category
            
            item_text = f"[{category}] {name} - {time_str}"
            item = QListWidgetItem(item_text)
            item.setData(Qt.ItemDataRole.UserRole, i)
            
            self._bookmark_list.addItem(item)
    
    def _on_filter_changed(self, text: str):
        """分类过滤变化"""
        category = None if text == "全部" else text
        self._load_bookmarks(category)
    
    def _on_add(self):
        """添加书签"""
        name = self._name_input.text().strip()
        category = self._category_combo.currentText()
        
        bookmark = self._bookmark_manager.add_bookmark(
            self._file_path,
            self._current_position,
            name=name,
            category=category
        )
        
        self._name_input.clear()
        self._load_bookmarks()
        
        print(f"[Bookmark] 添加书签: {bookmark.name} @ {bookmark.position_ms}ms")
    
    def _on_goto(self):
        """跳转到选中的书签"""
        current_item = self._bookmark_list.currentItem()
        if current_item is None:
            return
        
        index = current_item.data(Qt.ItemDataRole.UserRole)
        bookmarks = self._bookmark_manager.get_bookmarks(self._file_path)
        
        if 0 <= index < len(bookmarks):
            bookmark = bookmarks[index]
            self.bookmark_selected.emit(bookmark.position_ms)
    
    def _on_delete(self):
        """删除选中的书签"""
        current_item = self._bookmark_list.currentItem()
        if current_item is None:
            return
        
        index = current_item.data(Qt.ItemDataRole.UserRole)
        
        reply = QMessageBox.question(
            self,
            "确认删除",
            "确定要删除这个书签吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            self._bookmark_manager.remove_bookmark(self._file_path, index)
            self._load_bookmarks()
    
    def _on_item_double_clicked(self, item: QListWidgetItem):
        """双击书签"""
        index = item.data(Qt.ItemDataRole.UserRole)
        bookmarks = self._bookmark_manager.get_bookmarks(self._file_path)
        
        if 0 <= index < len(bookmarks):
            bookmark = bookmarks[index]
            self.bookmark_selected.emit(bookmark.position_ms)
