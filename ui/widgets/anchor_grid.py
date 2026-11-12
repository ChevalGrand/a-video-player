"""3×3 锚点九宫格（设置页用，替代锚点下拉框）

为什么不用 QComboBox：下拉框在滚动页面时会被鼠标滚轮误改（`wheelEvent` 默认切选项），
而锚点是"点一下就能选"的 9 选 1，九宫格更直观、也不会误触。
"""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QGridLayout, QPushButton, QWidget

#: (值, 标签)，按九宫格顺序：上排 / 中排 / 下排
ANCHOR_CHOICES = (
    ("top-left", "左上"), ("top-center", "上中"), ("top-right", "右上"),
    ("middle-left", "左中"), ("center", "居中"), ("middle-right", "右中"),
    ("bottom-left", "左下"), ("bottom-center", "下中"), ("bottom-right", "右下"),
)

#: 锚点值 → 中文标签（预览信息行等处复用）
ANCHOR_LABELS = dict(ANCHOR_CHOICES)

DEFAULT_ANCHOR = "top-left"


class AnchorGrid(QWidget):
    """九宫格锚点选择器

    9 个互斥的 QPushButton 直接点选角/边，比下拉框少一次展开操作。
    对外接口刻意保持和原来的下拉框用法接近：

        grid.anchor()            # 当前锚点值，如 "top-left"
        grid.set_anchor(value)   # 设置当前锚点（不触发 valueChanged）
        grid.valueChanged        # 用户点击改变时发出锚点值
    """

    valueChanged = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self._buttons: dict[str, QPushButton] = {}
        for index, (value, label) in enumerate(ANCHOR_CHOICES):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setAutoExclusive(True)   # 同一父控件的 checkable 按钮天然互斥
            button.setMinimumHeight(28)
            button.setToolTip(f"锚点：{label}（{value}）")
            button.clicked.connect(
                lambda _checked=False, anchor=value: self._on_clicked(anchor))
            layout.addWidget(button, index // 3, index % 3)
            self._buttons[value] = button

        self.setToolTip("OSD 贴在画面的哪个角/边，缩放窗口时保持该边距离不变")
        self.set_anchor(DEFAULT_ANCHOR)

    # ---------- 对外接口 ----------

    def anchor(self) -> str:
        """当前选中的锚点值"""
        for value, button in self._buttons.items():
            if button.isChecked():
                return value
        return DEFAULT_ANCHOR

    def set_anchor(self, value) -> None:
        """设置当前锚点（非法值回退左上；值有变化时发出 valueChanged）"""
        target = value if value in self._buttons else DEFAULT_ANCHOR
        changed = self.anchor() != target
        self._buttons[target].setChecked(True)
        if changed:
            self.valueChanged.emit(target)

    def buttons(self) -> dict[str, QPushButton]:
        """九个按钮（自检脚本用来核对文案/尺寸）"""
        return dict(self._buttons)

    # ---------- 内部 ----------

    def _on_clicked(self, anchor: str) -> None:
        self.valueChanged.emit(anchor)
