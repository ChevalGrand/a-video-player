"""播放列表视图"""

import os

from PyQt6.QtCore import QSize, Qt, pyqtSignal, QPoint, QRect, QTimer
from PyQt6.QtGui import QAction, QColor, QLinearGradient, QPainter, QPen, QPalette
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QFileDialog, QAbstractItemView, QMenu, QLineEdit,
    QStyledItemDelegate, QStyle, QStyleOptionViewItem,
)

from core.config import get_config
from core.playlist import get_playlist_manager
from ui.styles.icons import make_icon
from ui.styles.theme import Theme, get_palette
from ui.widgets import drag_scroll

# 自定义数据角色：当前播放行标记
_CURRENT_ROLE = Qt.ItemDataRole.UserRole + 1
# 自定义数据角色：组名
_GROUP_ROLE = Qt.ItemDataRole.UserRole + 2
_ACCENT_HEX = "#00e5ff"

# 拖拽高亮用主题 accent 蓝，刻意区别于"正在播放"的青色竖条
_DRAG_ACCENT = QColor("#0078d4")

# 组色板：精选高饱和、彼此区分度高的颜色（刻意避开当前播放高亮的青色系），
# 按组名散列取色，保证每个组都能分到一条清晰可见的颜色
_GROUP_PALETTE = [
    "#e53935",  # 红
    "#fb8c00",  # 橙
    "#fdd835",  # 黄
    "#7cb342",  # 黄绿
    "#43a047",  # 绿
    "#00897b",  # 深青绿
    "#1e88e5",  # 蓝
    "#3949ab",  # 靛蓝
    "#8e24aa",  # 紫
    "#d81b60",  # 玫红
    "#6d4c41",  # 棕
    "#f06292",  # 粉
]


class _PlaylistItemDelegate(QStyledItemDelegate):
    """播放列表行自绘：拖拽手柄 + 序号 + 标题 + 当前播放高亮条"""

    _MUTED = QColor(150, 150, 150)

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        size.setHeight(max(size.height(), 32))
        return size

    def paint(self, painter, option, index):
        # 先绘制基础背景（选中 / 悬停 / 交替行）
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = option.widget or self.parent()
        if widget is not None:
            widget.style().drawControl(
                QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget
            )

        rect = option.rect
        is_current = index.data(_CURRENT_ROLE) is True
        gcolor = index.data(_GROUP_ROLE)  # QColor 或 None
        is_selected = bool(opt.state & QStyle.StateFlag.State_Selected)

        # 当前播放行：左侧青色竖条 + 标题青色加粗（不加整行底色，
        # 避免与组色淡染/选中高亮混色冲突）
        if is_current:
            painter.fillRect(
                QRect(rect.left(), rect.top(), 4, rect.height()), QColor(_ACCENT_HEX)
            )

        # 组视觉（最后绘制，避免被选中高亮/当前播放底色遮盖）：
        # 全状态保留组色淡染——选中行用组色调和高亮色，选中后仍能看出组别；
        # 右缘组色边框条压在最上层，任何状态下都清晰可见
        if isinstance(gcolor, QColor):
            if is_selected:
                tint = QColor(gcolor)
                tint.setAlpha(60)
            elif is_current:
                tint = QColor(gcolor)
                tint.setAlpha(25)
            else:
                tint = QColor(gcolor)
                tint.setAlpha(45)
            painter.fillRect(rect, tint)
            painter.fillRect(
                QRect(rect.right() - 4, rect.top(), 4, rect.height()), gcolor
            )

        # 拖拽手柄
        painter.setPen(QPen(self._MUTED))
        painter.drawText(
            QRect(rect.left() + 6, rect.top(), 20, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter,
            "⠿",
        )

        # 序号
        painter.drawText(
            QRect(rect.left() + 28, rect.top(), 30, rect.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            str(index.row() + 1),
        )

        # 标题（当前行青色加粗，长标题省略号）
        title_rect = QRect(rect.left() + 58, rect.top(), max(rect.width() - 60, 0), rect.height())
        text = index.data(Qt.ItemDataRole.DisplayRole) or ""
        if is_current:
            painter.setPen(QPen(QColor(_ACCENT_HEX)))
            font = opt.font
            font.setBold(True)
            painter.setFont(font)
        else:
            painter.setPen(QPen(opt.palette.color(QPalette.ColorRole.Text)))
            painter.setFont(opt.font)
        elided = painter.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, title_rect.width()
        )
        painter.drawText(
            title_rect,
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            elided,
        )


class _DraggableListWidget(QListWidget):
    """播放列表条目控件——"虚影 + 实时让位"拖拽重排

    弃用 Qt 的 DnD（NoDragDrop），改为鼠标事件驱动，交互参考常见排序列表：

    * 按住某行拖动时，该行被抓成位图，以**半透明虚影**跟着鼠标（带轻微投影）；
    * 列表里它的位置变成**虚线空位**，并随鼠标实时换位 —— 其余行立刻让开/让回，
      所见即所得，松手落点就是最终位置；
    * 松手提交并 emit `rows_moved(from, to)`；Esc / 移出列表 = 还原成拖拽前顺序；
    * 顶部提示条显示"移动中 a → b"。

    滚动：滚动条逐像素模式，`QTimer(16ms)` + 距离平方曲线（`ui.widgets.drag_scroll`），
    贴边 6px/帧、带内边界 1px/帧，鼠标停住也会持续滚。
    """

    rows_moved = pyqtSignal(int, int)  # from_row, to_row

    _EDGE_PX = 48                      # 边缘自动滚动触发距离（像素）
    _MAX_STEP_PX = 6                   # 单帧最大滚动像素（≈375 px/s @16ms）
    _SCROLL_TICK_MS = 16               # 自动滚动刷新间隔（≈60 帧）
    _HINT_HEIGHT = 22                  # 顶部拖拽提示条高度

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(False)
        self.setDragDropMode(QAbstractItemView.DragDropMode.NoDragDrop)
        self.setAcceptDrops(False)     # 外部文件拖入由外层 PlaylistView 处理
        # 逐像素滚动：默认的 ScrollPerItem 会让滚动条单位变成"行"，
        # 自动滚动按像素推进时会被放大成"一次跳十几行"
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)

        self._drag_enabled = True      # 搜索过滤期间禁用重排，避免行号错位
        self._press_row = -1
        self._press_pos = QPoint()
        self._drag_active = False
        self._drag_from_row = -1       # 拖拽起点行（实时换位时它跟着鼠标走）
        self._drag_cur_row = -1        # 当前落点行
        self._drag_ghost_text = ""     # 被拖条目名（调试用）
        self._ghost_pixmap = None      # 被拖行的半透明"虚影"
        self._ghost_offset = QPoint()  # 抓取点相对该行左上角的偏移
        self._ghost_size = QSize()     # 虚影的逻辑尺寸
        self._prev_selection_mode = self.selectionMode()  # 拖拽期间临时改 NoSelection
        self._grab_keyboard = False
        self._last_drag_pos = QPoint()
        self._scroll_dir = 0           # -1 向上 / 0 不滚 / 1 向下（供提示条使用）

        # 边缘自动滚动：定帧驱动（旧实现挂在 mouseMove 上，速度随鼠标事件频率乱跳）
        self._scroll_timer = QTimer(self)
        self._scroll_timer.setInterval(self._SCROLL_TICK_MS)
        self._scroll_timer.timeout.connect(self._on_autoscroll_tick)

    def set_drag_enabled(self, enabled: bool):
        """搜索过滤时禁用内部拖拽重排"""
        self._drag_enabled = bool(enabled)
        if not enabled and self._drag_active:
            self._cancel_drag()

    # ---------- 鼠标拖拽 ----------

    def mousePressEvent(self, event):
        self._press_pos = event.position().toPoint()
        self._last_drag_pos = self._press_pos
        self._press_row = self.indexAt(self._press_pos).row()
        self._drag_active = False
        super().mousePressEvent(event)  # 保留单击选中

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._press_row >= 0:
            if not self._drag_active:
                if (pos - self._press_pos).manhattanLength() >= QApplication.startDragDistance():
                    self._begin_drag()
                else:
                    super().mouseMoveEvent(event)
                    return
            self._last_drag_pos = pos
            self._update_drag(pos)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if not self._drag_active:
            super().mouseReleaseEvent(event)  # 单击选中 / 双击播放
            return
        self._end_drag(event.position().toPoint())
        # 拖拽结束后不再调用 super，避免释放位置改动当前选中

    def keyPressEvent(self, event):
        if self._drag_active and event.key() == Qt.Key.Key_Escape:
            self._cancel_drag()
            return
        super().keyPressEvent(event)

    # ---------- 拖拽状态机 ----------

    def _begin_drag(self):
        if not self._drag_enabled or self.count() <= 1:
            self._press_row = -1
            return
        self._drag_from_row = self._press_row
        self._drag_cur_row = self._press_row
        item = self.item(self._drag_from_row)
        self._drag_ghost_text = item.text() if item is not None else ""
        self._last_drag_pos = self._press_pos
        # 先抓虚影：此时还没开启拖拽覆盖层，抓到的是"干净的整行"
        self._capture_ghost(self._press_pos)
        self._drag_active = True
        self._scroll_dir = 0
        self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self._grab_keyboard = True
        self.grabKeyboard()
        # 拖拽期间取消选中：否则每次换位 setCurrentItem 都会让 view 自动 scrollTo，
        # 边缘滚动时表现为"忽快忽慢地跳一下"
        self._prev_selection_mode = self.selectionMode()
        self.clearSelection()
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self._scroll_timer.start()
        self.viewport().update()

    def _update_drag(self, pos):
        """实时换位：被拖行跟着鼠标在两行之间滑动，其余行立刻让位"""
        new_pos = self._final_row(self._gap_for(pos), self._drag_cur_row)
        if new_pos >= 0 and new_pos != self._drag_cur_row:
            item = self.takeItem(self._drag_cur_row)
            self.insertItem(new_pos, item)
            self._drag_cur_row = new_pos
        # 虚影跟着鼠标走，每帧都要重绘
        self.viewport().update()

    def _capture_ghost(self, pos):
        """把被拖行抓成一张位图，拖拽期间以半透明"虚影"跟着鼠标"""
        index = self.model().index(self._drag_from_row, 0)
        rect = self.visualRect(index) if index.isValid() else QRect()
        if rect.isEmpty():
            self._ghost_pixmap = None
            self._ghost_offset = QPoint()
            self._ghost_size = QSize()
            return
        self._ghost_pixmap = self.viewport().grab(rect)
        self._ghost_size = rect.size()
        self._ghost_offset = QPoint(max(0, pos.x() - rect.left()),
                                    max(0, pos.y() - rect.top()))

    def _end_drag(self, pos):
        """松手：落点变了才提交，否则还原"""
        moved = self._drag_cur_row != self._drag_from_row
        inside = self.viewport().rect().contains(pos)
        if moved and inside:
            self._finish_drag()
            self.rows_moved.emit(self._drag_from_row, self._drag_cur_row)
        else:
            self._cancel_drag()

    def _cancel_drag(self):
        """取消拖拽：把视图还原成拖拽前的顺序（模型未动）"""
        if self._drag_cur_row != self._drag_from_row and self._drag_cur_row >= 0:
            item = self.takeItem(self._drag_cur_row)
            self.insertItem(self._drag_from_row, item)
            self._drag_cur_row = self._drag_from_row
        self._finish_drag()
        if 0 <= self._drag_from_row < self.count():
            self._keep_selection(self.item(self._drag_from_row))

    def _finish_drag(self):
        self._drag_active = False
        self._ghost_pixmap = None
        self._ghost_size = QSize()
        self._scroll_dir = 0
        self._scroll_timer.stop()
        self.setSelectionMode(self._prev_selection_mode)
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if self._grab_keyboard:
            self.releaseKeyboard()
            self._grab_keyboard = False
        self.viewport().update()

    def _keep_selection(self, item):
        """保持当前选中为被拖条目（setCurrentItem 不会触发滚动）"""
        if item is not None:
            self.setCurrentItem(item)

    # ---------- 数学模型 ----------

    def _gap_for(self, pos) -> int:
        """返回光标所在插入缝隙（0..n）：0=首行前，n=末行后（追加）"""
        n = self.count()
        if n <= 0:
            return -1
        if pos.y() <= 0:
            return 0
        target = self.indexAt(pos)
        if not target.isValid():
            return n
        row = target.row()
        rect = self.visualRect(target)
        if pos.y() < rect.top() + rect.height() / 2:
            return row
        return row + 1

    def _final_row(self, gap: int, from_row: int) -> int:
        """缝隙位置转被拖条目应处行号"""
        n = self.count()
        if gap < 0 or n <= 0:
            return -1
        to = gap - 1 if from_row < gap else gap
        return max(0, min(n - 1, to))

    # ---------- 边缘自动滚动 ----------

    def _on_autoscroll_tick(self):
        """定帧驱动边缘滚动：与鼠标事件频率无关，鼠标停住也会持续滚"""
        if not self._drag_active:
            self._scroll_timer.stop()
            return
        delta = self._scroll_delta(self._last_drag_pos.y())
        if delta == 0:
            if self._scroll_dir != 0:
                self._scroll_dir = 0
                self.viewport().update()
            return
        bar = self.verticalScrollBar()
        before = bar.value()
        bar.setValue(before + delta)
        if bar.value() == before:
            return
        direction = 1 if delta > 0 else -1
        if direction != self._scroll_dir:
            self._scroll_dir = direction
            self.viewport().update()
        # 滚动后按同一鼠标位置重算落点
        self._update_drag(self._last_drag_pos)

    def _scroll_delta(self, y: int) -> int:
        """当前光标位置对应的单帧滚动量（正=向下，负=向上，0=不滚）"""
        return drag_scroll.scroll_delta(
            y, self.viewport().height(), self._EDGE_PX, self._MAX_STEP_PX)

    # ---------- 拖拽视觉 ----------

    def paintEvent(self, event):
        """先画列表，再覆盖拖拽效果（半透明虚影 / 落点空位 / 边缘滚动 / 顶部提示）"""
        super().paintEvent(event)
        if not self._drag_active:
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._paint_placeholder(painter)
        self._paint_scroll_hint(painter)
        self._paint_ghost(painter)
        self._paint_drag_hint(painter)
        painter.end()

    def _paint_placeholder(self, painter):
        """落点那一格画成半透明空位（虚线框）——其余行已经实时让位了"""
        if self._drag_cur_row < 0:
            return
        index = self.model().index(self._drag_cur_row, 0)
        if not index.isValid():
            return
        rect = self.visualRect(index)
        if rect.isEmpty():
            return
        base = QColor(self.palette().base().color())
        base.setAlpha(215)
        painter.fillRect(rect, base)          # 盖掉文字，读作"这一格是空的"
        tint = QColor(_DRAG_ACCENT)
        tint.setAlpha(30)
        painter.fillRect(rect, tint)
        painter.setPen(QPen(_DRAG_ACCENT, 2, Qt.PenStyle.DashLine))
        painter.drawRect(rect.adjusted(1, 1, -2, -2))

    def _paint_ghost(self, painter):
        """跟随鼠标的半透明虚影：就是被拎起来的那一行本身

        相对抓取点再抬高一点、并内缩 3px，让下面的虚线空位露出来一角 ——
        这样"手上拎着一条 / 列表里空出一格"两个信息同时可见。
        """
        if self._ghost_pixmap is None or self._ghost_size.isEmpty():
            return
        pos = self._last_drag_pos - self._ghost_offset + QPoint(3, -6)
        ghost_rect = QRect(pos, self._ghost_size).adjusted(3, 2, -3, -2)
        # 轻微投影，让虚影"浮"在列表之上
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 80))
        painter.drawRoundedRect(ghost_rect.adjusted(4, 5, 4, 5), 5, 5)
        painter.setOpacity(0.88)
        painter.drawPixmap(ghost_rect, self._ghost_pixmap)
        painter.setOpacity(1.0)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(_DRAG_ACCENT, 1))
        painter.drawRect(ghost_rect.adjusted(0, 0, -1, -1))

    def _paint_scroll_hint(self, painter):
        """正在自动滚动时，贴边 12px 画一条 accent 渐隐条"""
        if self._scroll_dir == 0:
            return
        width = self.viewport().width()
        height = self.viewport().height()
        band = 12
        solid = QColor(_DRAG_ACCENT)
        solid.setAlpha(110)
        clear = QColor(_DRAG_ACCENT)
        clear.setAlpha(0)
        if self._scroll_dir < 0:
            rect = QRect(0, 0, width, band)
            gradient = QLinearGradient(0, 0, 0, band)
            gradient.setColorAt(0.0, solid)
            gradient.setColorAt(1.0, clear)
        else:
            rect = QRect(0, height - band, width, band)
            gradient = QLinearGradient(0, height - band, 0, height)
            gradient.setColorAt(0.0, clear)
            gradient.setColorAt(1.0, solid)
        painter.fillRect(rect, gradient)

    def _paint_drag_hint(self, painter):
        """顶部提示条：移动中 2 → 34 · Esc 取消"""
        rect = QRect(0, 0, self.viewport().width(), self._HINT_HEIGHT)
        painter.fillRect(rect, QColor(0, 0, 0, 170))
        painter.fillRect(QRect(0, 0, 3, self._HINT_HEIGHT), _DRAG_ACCENT)
        painter.setPen(QPen(QColor("#ffffff")))
        target = self._drag_cur_row if self._drag_cur_row >= 0 else self._drag_from_row
        text = (f"移动中 {self._drag_from_row + 1} → {target + 1}"
                "　·　Esc 取消")
        painter.drawText(rect.adjusted(10, 0, -8, 0),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         text)


class PlaylistView(QWidget):
    """播放列表视图"""

    item_selected = pyqtSignal(int)  # 索引
    files_dropped = pyqtSignal(list)  # 文件路径列表
    set_video_shortcut_requested = pyqtSignal(int, str)  # 行索引, 文件路径
    clear_video_shortcut_requested = pyqtSignal(str)  # 文件路径
    group_move_requested = pyqtSignal(int, str)  # 行索引, 目标组名（""=移出组）
    replace_requested = pyqtSignal(int)  # 行索引（替换为另一个视频文件）

    SUPPORTED_EXTENSIONS = {
        ".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm",
        ".m4v", ".ts", ".mts", ".m2ts", ".vob", ".ogv", ".3gp",
        ".mp3", ".wav", ".flac", ".aac", ".ogg", ".wma", ".m4a",
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._playlist_manager = get_playlist_manager()
        self._video_shortcuts_map: dict[str, str] = {}
        self._group_colors: dict[str, QColor] = {}  # 组名 -> 组色（按首次出现顺序分配）
        self._setup_ui()
        self._connect_signals()
        self._setup_drag_drop()

    def _apply_button_icons(self, theme: Theme | None = None) -> None:
        """排序按钮用矢量图标（替代原来的 ↑ / ↓ 文本）"""
        if theme is None:
            theme_name = get_config().get("general.theme", "dark")
            theme = Theme.DARK if theme_name == "dark" else Theme.LIGHT
        palette = get_palette(theme)
        dpr = float(self.devicePixelRatioF()) or 1.0
        for btn, icon_name in ((self._btn_move_up, "arrow_up"),
                               (self._btn_move_down, "arrow_down")):
            btn.setIcon(make_icon(icon_name, palette.icon, 14, dpr))
            btn.setIconSize(QSize(14, 14))

    def apply_theme(self, theme: Theme) -> None:
        """主题切换时重刷图标配色"""
        self._apply_button_icons(theme)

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

        self._btn_move_up = QPushButton()
        self._btn_move_up.setFixedSize(28, 28)
        self._btn_move_up.setToolTip("上移")

        self._btn_move_down = QPushButton()
        self._btn_move_down.setFixedSize(28, 28)
        self._btn_move_down.setToolTip("下移")
        self._apply_button_icons()

        btn_layout.addWidget(self._btn_add)
        btn_layout.addWidget(self._btn_remove)
        btn_layout.addWidget(self._btn_clear)
        btn_layout.addStretch()
        btn_layout.addWidget(self._btn_move_up)
        btn_layout.addWidget(self._btn_move_down)
        layout.addLayout(btn_layout)

        # 搜索过滤框
        self._search_box = QLineEdit()
        self._search_box.setPlaceholderText("搜索播放列表…")
        self._search_box.setClearButtonEnabled(True)
        self._search_box.setFixedHeight(28)
        layout.addWidget(self._search_box)

        # 播放列表（支持实时滑动重排拖拽的子类 + 自绘行）
        self._list_widget = _DraggableListWidget(self)
        self._list_widget.setItemDelegate(_PlaylistItemDelegate(self._list_widget))
        self._list_widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list_widget.setAlternatingRowColors(True)
        self._list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list_widget.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self._list_widget)

        # 所有按钮和列表不需要键盘焦点(避免偷走焦点导致快捷键失效)
        for w in (self._btn_add, self._btn_remove, self._btn_clear,
                  self._btn_move_up, self._btn_move_down, self._list_widget):
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        self._update_action_states()

    def _connect_signals(self):
        """连接信号"""
        self._btn_add.clicked.connect(self._on_add_clicked)
        self._btn_remove.clicked.connect(self._on_remove_clicked)
        self._btn_clear.clicked.connect(self._on_clear_clicked)
        self._btn_move_up.clicked.connect(self._on_move_up)
        self._btn_move_down.clicked.connect(self._on_move_down)
        self._list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        self._list_widget.itemSelectionChanged.connect(self._update_action_states)
        self._list_widget.currentRowChanged.connect(self._update_action_states)
        # 内部拖拽同步模型
        self._list_widget.rows_moved.connect(self._on_rows_moved)
        # 搜索过滤
        self._search_box.textChanged.connect(self._on_filter_changed)

    def _on_filter_changed(self, text: str):
        """按关键字过滤列表（隐藏不匹配行；过滤期间禁用拖拽重排）"""
        keyword = text.strip().lower()
        self._list_widget.set_drag_enabled(not keyword)
        for row in range(self._list_widget.count()):
            item = self._list_widget.item(row)
            match = not keyword or keyword in item.text().lower()
            item.setHidden(not match)
        self._update_action_states()

    def _setup_drag_drop(self):
        """设置外部文件拖入支持（父 widget 接收外部拖放）"""
        self.setAcceptDrops(True)

    def _move_item(self, from_row: int, to_row: int) -> bool:
        """就地移动列表项并同步模型（用于 ↑/↓ 按钮，保留选中与滚动条位置）"""
        if from_row < 0 or to_row < 0 or from_row == to_row:
            return False
        if not self._playlist_manager.move(from_row, to_row):
            return False
        item = self._list_widget.takeItem(from_row)
        self._list_widget.insertItem(to_row, item)
        self._list_widget.setCurrentRow(to_row)
        self._list_widget.viewport().update()
        self._update_action_states()
        return True

    def _on_rows_moved(self, from_row: int, to_row: int):
        """内部拖拽排序后同步模型（视图在拖拽期间已实时重排，无需再改视图）"""
        if not self._playlist_manager.move(from_row, to_row):
            return
        self._list_widget.setCurrentRow(to_row)
        self._list_widget.viewport().update()
        self._update_action_states()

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
        row = self._list_widget.currentRow()
        if row >= 0:
            self._playlist_manager.remove(row)
            self.refresh()
            n = self._list_widget.count()
            if n > 0:
                self._list_widget.setCurrentRow(min(row, n - 1))

    def _on_clear_clicked(self):
        """清空按钮点击"""
        self._playlist_manager.clear()
        self.refresh()

    def _target_move_row(self) -> int:
        """箭头操作目标行：优先用户选中行，其次当前播放行"""
        row = self._list_widget.currentRow()
        if row < 0:
            row = self._playlist_manager.current_index
        return row

    def _on_move_up(self):
        """上移按钮"""
        row = self._target_move_row()
        if row > 0:
            self._move_item(row, row - 1)

    def _on_move_down(self):
        """下移按钮"""
        row = self._target_move_row()
        if row >= 0 and row < self._list_widget.count() - 1:
            self._move_item(row, row + 1)

    def _update_action_states(self):
        """根据选中/播放状态更新按钮可用性，避免静默无效操作"""
        n = self._list_widget.count()
        row = self._list_widget.currentRow()
        target = row if row >= 0 else self._playlist_manager.current_index

        self._btn_remove.setEnabled(row >= 0)
        self._btn_clear.setEnabled(n > 0)
        if target >= 0:
            self._btn_move_up.setEnabled(target > 0)
            self._btn_move_down.setEnabled(target < n - 1)
        else:
            self._btn_move_up.setEnabled(False)
            self._btn_move_down.setEnabled(False)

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

        # === 分组操作 ===
        menu.addSeparator()
        if playlist_items[row].group:
            action_group_info = QAction(f"组: {playlist_items[row].group}", self)
            action_group_info.setEnabled(False)
            menu.addAction(action_group_info)

            action_move_group = QAction("移动到其他组…", self)
            action_move_group.triggered.connect(
                lambda: self._prompt_group_move(row))
            menu.addAction(action_move_group)

            action_leave_group = QAction("移出组", self)
            action_leave_group.triggered.connect(
                lambda: self.group_move_requested.emit(row, ""))
            menu.addAction(action_leave_group)
        else:
            action_add_group = QAction("添加进组…", self)
            action_add_group.triggered.connect(
                lambda: self._prompt_group_move(row))
            menu.addAction(action_add_group)

        # 快捷键操作
        menu.addSeparator()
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


        # 替换视频（保留组与快捷键；新旧时长相同则继承书签）
        menu.addSeparator()
        action_replace = QAction("替换视频…", self)
        action_replace.triggered.connect(
            lambda: self.replace_requested.emit(row))
        menu.addAction(action_replace)
        menu.exec(self._list_widget.mapToGlobal(pos))

    def _prompt_group_move(self, row: int):
        """弹窗选择目标组（可选已有组或输入新组名）"""
        from PyQt6.QtWidgets import QInputDialog
        names = self._playlist_manager.get_group_names()
        group, ok = QInputDialog.getItem(
            self, "添加进组",
            "选择已有组，或直接输入新组名:",
            names, 0, True)
        if ok:
            group = group.strip()
            if group:
                self.group_move_requested.emit(row, group)

    def refresh(self):
        """从模型重建整个列表（保留选中与滚动位置，并重新应用搜索过滤）"""
        scroll = self._list_widget.verticalScrollBar().value()
        current_row = self._list_widget.currentRow()
        keyword = self._search_box.text().strip().lower()
        custom_colors = self._playlist_manager.get_group_colors()
        self._list_widget.clear()
        items = self._playlist_manager.get_items()
        for item in items:
            list_item = QListWidgetItem(item.title)
            list_item.setData(_CURRENT_ROLE, item.is_current)
            if item.group:
                # 颜色优先级：组管理器自定义色 > 按首次出现顺序的默认色板
                override = custom_colors.get(item.group)
                if override:
                    color = QColor(override)
                else:
                    if item.group not in self._group_colors:
                        self._group_colors[item.group] = QColor(
                            _GROUP_PALETTE[
                                len(self._group_colors) % len(_GROUP_PALETTE)]
                        )
                    color = self._group_colors[item.group]
                list_item.setData(_GROUP_ROLE, color)
                list_item.setToolTip(f"组: {item.group}")
            if keyword and keyword not in item.title.lower():
                list_item.setHidden(True)
            self._list_widget.addItem(list_item)
        visible = sum(
            1 for row in range(self._list_widget.count())
            if not self._list_widget.item(row).isHidden()
        )
        if keyword:
            self._count_label.setText(f"{visible}/{len(items)} 项")
        else:
            self._count_label.setText(f"{len(items)} 项")
        if 0 <= current_row < self._list_widget.count():
            self._list_widget.setCurrentRow(current_row)
        self._list_widget.verticalScrollBar().setValue(scroll)
        self._update_action_states()

    def scroll_to_current(self):
        """将当前播放行滚动到可见区域（不改变用户选中）"""
        idx = self._playlist_manager.current_index
        if 0 <= idx < self._list_widget.count():
            self._list_widget.scrollToItem(
                self._list_widget.item(idx),
                QAbstractItemView.ScrollHint.PositionAtCenter,
            )
