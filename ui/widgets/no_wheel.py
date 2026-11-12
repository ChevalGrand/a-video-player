"""滚轮误改守卫：滚动设置页时不要把下拉框/数值框/滑块的值也滚了

Qt 里 `QComboBox` / `QAbstractSpinBox` / `QSlider` 自己实现 `wheelEvent`，
鼠标滑过就会被改值，而且事件被消费后外层 `QScrollArea` 也收不到滚轮。
设置页整页都在滚动区里，于是"想滚页面"变成"顺手改了字号"。

这里的策略是折中而非禁用：

* 控件**没有焦点**（只是鼠标滑过）→ 吞掉原事件，把滚轮转发给外层滚动区，页面照常滚；
* 控件**有焦点**（用户点进去了）→ 放行，滚轮照常改值。

用法::

    install_wheel_guard(scroll_area)      # 覆盖滚动区里的全部敏感控件
    install_wheel_guard(any_root_widget)
"""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QApplication, QComboBox, QSlider, QWidget,
)

#: 会自己吃掉滚轮的控件类型
WHEEL_SENSITIVE = (QComboBox, QAbstractSpinBox, QSlider)


class WheelGuard(QObject):
    """未获得焦点时把滚轮让给外层滚动区"""

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 (Qt 命名)
        if event.type() != QEvent.Type.Wheel:
            return False
        if not isinstance(obj, WHEEL_SENSITIVE) or obj.hasFocus():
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
    def _enclosing_scroll_area(widget: QWidget) -> QAbstractScrollArea | None:
        parent = widget.parentWidget()
        while parent is not None:
            if isinstance(parent, QAbstractScrollArea):
                return parent
            parent = parent.parentWidget()
        return None


def install_wheel_guard(root: QWidget) -> WheelGuard:
    """给 root 及其中所有滚轮敏感控件装守卫（重复调用不会叠加）"""
    guard = getattr(root, "_wheel_guard", None)
    if guard is None:
        guard = WheelGuard(root)
        setattr(root, "_wheel_guard", guard)
        root.installEventFilter(guard)
    for widget_type in WHEEL_SENSITIVE:
        for widget in root.findChildren(widget_type):
            widget.installEventFilter(guard)
    return guard
