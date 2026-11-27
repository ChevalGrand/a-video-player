"""滚轮误改守卫：滚动设置页时不要把下拉框/数值框/滑块的值也滚了

Qt 里 `QComboBox` / `QAbstractSpinBox` / `QSlider` 自己实现 `wheelEvent`，
鼠标滑过就会被改值，而且事件被消费后外层 `QScrollArea` 也收不到滚轮。
设置页整页都在滚动区里，于是"想滚页面"变成"顺手改了字号"。

策略是**确定性**的（不看焦点，避免"有时被改有时不被改"）：

* 普通滚轮 → 永远只滚页面：吞掉原事件，把滚轮转发给滚动区 viewport；
* ``Ctrl + 滚轮`` → 才用来改这个控件的值（用户显式表态）。

注意事件目标是"鼠标下最深的子控件"：`QSpinBox` 与可编辑 `QComboBox` 内部都有
`QLineEdit`，所以守卫要装到**全部子控件**，并按"祖先里有没有滚轮敏感控件"判断。

用法::

    install_wheel_guard(scroll_area)      # 覆盖滚动区里的所有控件
    install_wheel_guard(any_root_widget)
"""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QSlider, QWidget,
)

#: 会自己吃掉滚轮的控件类型
WHEEL_SENSITIVE = (QComboBox, QAbstractSpinBox, QSlider)


class WheelGuard(QObject):
    """普通滚轮只滚页面；Ctrl+滚轮 才改值"""

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt 命名)
        if event.type() != QEvent.Type.Wheel:
            return False
        if not isinstance(obj, QWidget):
            return False

        # 事件可能落在控件内部子控件上（QSpinBox/可编辑 QComboBox 里的 QLineEdit），
        # 所以按「祖先里有没有滚轮敏感控件」判断，而不是只看事件目标本身
        if self._sensitive_owner(obj) is None:
            return False

        # Ctrl+滚轮 = 用户明确想改这个值，放行给控件自己处理
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False

        area = self._enclosing_scroll_area(obj)
        if area is not None:
            # 复制一份事件转发给滚动区（同一个 QEvent 不能安全地二次派发）
            forwarded = QWheelEvent(
                event.position(), event.globalPosition(), event.pixelDelta(),
                event.angleDelta(), event.buttons(), event.modifiers(),
                event.phase(), event.inverted())
            QApplication.sendEvent(area.viewport(), forwarded)
        return True

    @staticmethod
    def _sensitive_owner(widget: QWidget) -> QWidget | None:
        """沿父链找到那个自带 wheelEvent 的控件（没有则 None）"""
        node: QWidget | None = widget
        while node is not None:
            if isinstance(node, WHEEL_SENSITIVE):
                return node
            node = node.parentWidget()
        return None

    @staticmethod
    def _enclosing_scroll_area(widget: QWidget) -> QAbstractScrollArea | None:
        parent = widget.parentWidget()
        while parent is not None:
            if isinstance(parent, QAbstractScrollArea):
                return parent
            parent = parent.parentWidget()
        return None


def install_wheel_guard(root: QWidget) -> WheelGuard:
    """给 root 及其所有子控件装守卫（重复调用不会叠加）"""
    guard = getattr(root, "_wheel_guard", None)
    if guard is None:
        guard = WheelGuard(root)
        setattr(root, "_wheel_guard", guard)
    for widget in [root, *root.findChildren(QWidget)]:
        widget.installEventFilter(guard)
    return guard
