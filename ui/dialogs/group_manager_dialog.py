"""组管理器对话框

管理播放列表分组：查看/调整组内成员与顺序、设置组颜色、解散组。
所有操作直接作用于播放列表模型并即时保存。
"""

import os

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QColor, QPixmap, QIcon
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QColorDialog, QMessageBox, QAbstractItemView,
    QGroupBox,
)

from core.config import get_config
from core.playlist import get_playlist_manager
from ui.styles.icons import make_icon
from ui.styles.theme import Theme, get_palette
from ui.widgets.playlist_view import _GROUP_PALETTE

_NO_COLOR = "（默认色板）"


def _default_color(index: int) -> QColor:
    """第 index 个组的默认色板颜色（与播放列表视图的顺序分配一致）"""
    return QColor(_GROUP_PALETTE[index % len(_GROUP_PALETTE)])


class GroupManagerDialog(QDialog):
    """组管理器窗口"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._manager = get_playlist_manager()
        self.setWindowTitle("组管理器")
        self.setMinimumSize(640, 460)
        self._init_ui()
        self._refresh_groups()

    def _apply_button_icons(self) -> None:
        """按钮用矢量图标，跟随当前主题配色"""
        theme_name = get_config().get("general.theme", "dark")
        palette = get_palette(Theme.DARK if theme_name == "dark" else Theme.LIGHT)
        dpr = float(self.devicePixelRatioF()) or 1.0
        for btn, icon_name, size in ((self._btn_rename, "edit", 16),
                                     (self._btn_color, "palette", 16),
                                     (self._btn_up, "arrow_up", 14),
                                     (self._btn_down, "arrow_down", 14)):
            btn.setIcon(make_icon(icon_name, palette.icon, size, dpr))
            btn.setIconSize(QSize(size, size))
    # ---------- UI 构建 ----------

    def _init_ui(self):
        layout = QVBoxLayout(self)

        splitter_h = QHBoxLayout()

        # 左侧：组列表
        group_group = QGroupBox("组")
        group_layout = QVBoxLayout(group_group)

        self._group_list = QListWidget()
        self._group_list.currentRowChanged.connect(self._on_group_selected)
        self._group_list.itemDoubleClicked.connect(
            lambda item: self._on_rename_group())
        group_layout.addWidget(self._group_list)

        btns = QHBoxLayout()
        self._btn_rename = QPushButton("重命名…")
        self._btn_rename.setToolTip("双击组名也可重命名；新组名已存在时为合并")
        self._btn_rename.clicked.connect(self._on_rename_group)
        self._btn_color = QPushButton("设置颜色…")
        self._btn_color.clicked.connect(self._on_set_color)

        self._btn_reset_color = QPushButton("恢复默认色")
        self._btn_reset_color.clicked.connect(self._on_reset_color)
        self._btn_dissolve = QPushButton("解散组")
        self._btn_dissolve.clicked.connect(self._on_dissolve)
        btns.addWidget(self._btn_rename)
        btns.addWidget(self._btn_color)
        btns.addWidget(self._btn_reset_color)
        btns.addWidget(self._btn_dissolve)
        group_layout.addLayout(btns)

        splitter_h.addWidget(group_group, stretch=2)

        # 右侧：选中组的成员
        member_group = QGroupBox("组内成员（按播放顺序）")
        member_layout = QVBoxLayout(member_group)

        self._member_list = QListWidget()
        # ExtendedSelection：Ctrl 单选加选、Shift 范围选、Ctrl+A 全选
        self._member_list.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection)
        self._member_list.itemDoubleClicked.connect(self._on_member_play)
        self._member_list.itemSelectionChanged.connect(
            self._update_member_actions)
        member_layout.addWidget(self._member_list)

        mbtns = QHBoxLayout()
        self._btn_up = QPushButton()
        self._btn_up.setFixedWidth(36)
        self._btn_up.setToolTip("组内上移")
        self._btn_up.clicked.connect(lambda: self._on_move_member(-1))
        self._btn_down = QPushButton()
        self._btn_down.setFixedWidth(36)
        self._btn_down.setToolTip("组内下移")
        self._btn_down.clicked.connect(lambda: self._on_move_member(1))
        self._btn_add = QPushButton("添加未分组视频…")
        self._btn_add.clicked.connect(self._on_add_ungrouped)
        self._btn_remove = QPushButton("移出组")
        self._btn_remove.clicked.connect(self._on_remove_member)
        mbtns.addWidget(self._btn_up)
        mbtns.addWidget(self._btn_down)
        mbtns.addStretch()
        mbtns.addWidget(self._btn_add)
        mbtns.addWidget(self._btn_remove)
        member_layout.addLayout(mbtns)

        splitter_h.addWidget(member_group, stretch=3)
        layout.addLayout(splitter_h)

        # 关闭
        close_layout = QHBoxLayout()
        close_layout.addStretch()
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.accept)
        close_layout.addWidget(close_btn)
        layout.addLayout(close_layout)

        self._update_member_actions()
        self._apply_button_icons()

    # ---------- 刷新 ----------

    def _refresh_groups(self):
        """重建组列表（保持选中）"""
        current = self.current_group()
        colors = self._manager.get_group_colors()
        names = self._manager.get_group_names()

        self._group_list.blockSignals(True)
        self._group_list.clear()
        for i, name in enumerate(names):
            count = len(self._group_member_indices(name))
            hex_color = colors.get(name) or _default_color(i).name()
            item = QListWidgetItem(self._swatch_icon(hex_color),
                                   f"{name}（{count} 项）")
            item.setData(Qt.ItemDataRole.UserRole, name)
            self._group_list.addItem(item)
            if name == current:
                self._group_list.setCurrentRow(self._group_list.count() - 1)
        if self._group_list.currentRow() < 0 and self._group_list.count() > 0:
            self._group_list.setCurrentRow(0)
        self._group_list.blockSignals(False)

        # 重建期间 currentRowChanged 信号被屏蔽，手动刷新成员面板，
        # 否则移出/移动成员后右侧显示不更新（表现为"操作不生效"）
        self._on_group_selected(self._group_list.currentRow())

    @staticmethod
    def _swatch_icon(hex_color: str) -> QIcon:
        pix = QPixmap(14, 14)
        pix.fill(QColor(hex_color))
        return QIcon(pix)

    @staticmethod
    def _group_member_indices(group_name: str) -> list[int]:
        """组内成员在播放列表中的索引（按播放顺序）"""
        items = get_playlist_manager().get_items()
        return [i for i, it in enumerate(items) if it.group == group_name]

    def current_group(self) -> str | None:
        item = self._group_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_group_selected(self, row: int):
        """选中组变化 → 刷新成员列表"""
        self._member_list.clear()
        name = self.current_group()
        if not name:
            self._update_member_actions()
            return
        items = self._manager.get_items()
        for idx in self._group_member_indices(name):
            it = items[idx]
            list_item = QListWidgetItem(
                f"{idx + 1}. {it.title}"
                + ("" if os.path.exists(it.file_path) else "  （文件缺失）"))
            list_item.setData(Qt.ItemDataRole.UserRole, idx)
            if not os.path.exists(it.file_path):
                list_item.setForeground(QColor(200, 80, 80))
            self._member_list.addItem(list_item)
        self._update_member_actions()

    def _selected_rows(self) -> list[int]:
        """成员列表当前选中的行号（升序）"""
        return sorted(row.row() for row in self._member_list.selectedIndexes())

    def _update_member_actions(self):
        """按选中状态更新按钮可用性"""
        rows = self._selected_rows()
        n = self._member_list.count()
        has_group = self.current_group() is not None
        single = has_group and len(rows) == 1
        # ↑↓ 调整顺序仅支持单选（多选语义不明确）
        self._btn_up.setEnabled(single and rows[0] > 0)
        self._btn_down.setEnabled(single and rows[0] < n - 1)
        # 移出组支持批量
        self._btn_remove.setEnabled(has_group and len(rows) > 0)
        self._btn_add.setEnabled(has_group)
        has_members = has_group and n > 0
        self._btn_rename.setEnabled(has_group)
        self._btn_color.setEnabled(has_group)
        self._btn_reset_color.setEnabled(has_group)
        self._btn_dissolve.setEnabled(has_group and has_members)

    # ---------- 成员操作 ----------

    def _on_move_member(self, direction: int):
        """组内上移/下移成员（物理移动，与相邻组内成员交换位置，仅单选）"""
        name = self.current_group()
        rows = self._selected_rows()
        if not name or len(rows) != 1:
            return
        pos = rows[0]  # 成员列表顺序 == 播放顺序
        target_pos = pos + direction
        members = self._group_member_indices(name)
        if not (0 <= target_pos < len(members)):
            return
        cur_idx, neighbor_idx = members[pos], members[target_pos]
        # move() 语义：pop 后 insert，相邻两项即交换位置
        if not self._manager.move(cur_idx, neighbor_idx):
            return
        self._refresh_groups()
        # 选中跟随被移动的成员
        self._member_list.setCurrentRow(target_pos)

    def _on_remove_member(self):
        """移出组（支持批量，条目保留在播放列表原位置）"""
        name = self.current_group()
        rows = self._selected_rows()
        if not name or not rows:
            return
        # 移出组不改变列表顺序，索引始终有效
        indices = [self._member_list.item(r).data(Qt.ItemDataRole.UserRole)
                   for r in rows]
        for idx in indices:
            self._manager.move_to_group(idx, "")
        self._refresh_groups()

    def _on_add_ungrouped(self):
        """把未分组视频加入当前组"""
        name = self.current_group()
        if not name:
            return
        items = self._manager.get_items()
        ungrouped = [(i, it) for i, it in enumerate(items) if not it.group]
        if not ungrouped:
            QMessageBox.information(self, "添加未分组视频", "没有未分组的视频。")
            return

        from PyQt6.QtWidgets import QDialog as _QD, QVBoxLayout as _VL, \
            QListWidget as _QLW, QDialogButtonBox as _QBB, QLabel as _QL
        sel = _QD(self)
        sel.setWindowTitle("添加未分组视频")
        v = _VL(sel)
        v.addWidget(_QL(f"选择要加入组“{name}”的视频（可多选）:"))
        lw = _QLW()
        # ExtendedSelection：Ctrl 加选、Shift 连续选择、Ctrl+A 全选
        lw.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for i, it in ungrouped:
            lw.addItem(it.title)
            lw.item(lw.count() - 1).setData(Qt.ItemDataRole.UserRole, i)
        v.addWidget(lw)
        bb = _QBB(_QBB.StandardButton.Ok | _QBB.StandardButton.Cancel)
        bb.accepted.connect(sel.accept)
        bb.rejected.connect(sel.reject)
        v.addWidget(bb)

        if sel.exec() != _QD.DialogCode.Accepted:
            sel.deleteLater()
            return
        chosen = [lw.item(r).data(Qt.ItemDataRole.UserRole)
                  for r in range(lw.count()) if lw.item(r).isSelected()]
        sel.deleteLater()
        if not chosen:
            return
        for idx in chosen:
            self._manager.move_to_group(idx, name)
        self._refresh_groups()

    def _on_member_play(self, item: QListWidgetItem):
        """双击成员：跳转播放该视频"""
        idx = item.data(Qt.ItemDataRole.UserRole)
        parent = self.parent()
        if parent is not None and hasattr(parent, "_play_at_index"):
            self.accept()
            parent._play_at_index(idx)

    # ---------- 组操作 ----------

    def _on_rename_group(self):
        """重命名当前组（新组名已存在时为合并，需确认）"""
        from PyQt6.QtWidgets import QInputDialog
        name = self.current_group()
        if not name:
            return
        new_name, ok = QInputDialog.getText(
            self, "重命名组", "新的组名:", text=name)
        if not ok:
            return
        new_name = new_name.strip()
        if not new_name or new_name == name:
            return

        if new_name in self._manager.get_group_names():
            reply = QMessageBox.question(
                self, "合并组",
                f"组“{new_name}”已存在。\n"
                f"确定把“{name}”的成员并入该组吗？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if reply != QMessageBox.StandardButton.Yes:
                return

        if not self._manager.rename_group(name, new_name):
            return
        self._refresh_groups()
        # 重命名后定位到新组名
        for row in range(self._group_list.count()):
            if self._group_list.item(row).data(Qt.ItemDataRole.UserRole) == new_name:
                self._group_list.setCurrentRow(row)
                break

    def _on_set_color(self):
        """设置当前组自定义颜色"""
        name = self.current_group()
        if not name:
            return
        names = self._manager.get_group_names()
        i = names.index(name) if name in names else 0
        current = self._manager.get_group_colors().get(name) \
            or _default_color(i).name()
        color = QColorDialog.getColor(QColor(current), self, "选择组颜色")
        if not color.isValid():
            return
        self._manager.set_group_color(name, color.name())
        self._refresh_groups()

    def _on_reset_color(self):
        """恢复当前组为默认色板颜色"""
        name = self.current_group()
        if not name:
            return
        self._manager.set_group_color(name, None)
        self._refresh_groups()

    def _on_dissolve(self):
        """解散当前组"""
        name = self.current_group()
        if not name:
            return
        reply = QMessageBox.question(
            self, "解散组",
            f"确定解散组“{name}”吗？\n组内视频将保留在播放列表中，仅移出分组。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._manager.dissolve_group(name)
        self._refresh_groups()
