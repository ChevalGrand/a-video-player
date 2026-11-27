"""播放列表拖拽交互检查（offscreen，无需真实窗口）

对应「拖拽体验」这次改动，验五件事：

1) 实时重排：拖拽中被拖行实时换位，松手 emit `rows_moved(from, to)`，顺序正确
2) Esc 取消：顺序还原、不 emit
3) 边缘自动滚动：不需要鼠标事件，定帧持续滚；单帧步长 ≤ `_MAX_STEP_PX`，累计量符合曲线
4) 视觉：抓图保存「拖拽中 / 边缘滚动中」，被拖行高亮 + 顶部提示条 + 边缘渐显条
5) 搜索过滤时（`set_drag_enabled(False)`）不能拖动

用法：
  python tools/playlist_drag_check.py
退出码：0 = 全部通过；1 = 有不符合项
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent, QMouseEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui.widgets import drag_scroll  # noqa: E402
from ui.widgets.playlist_view import (  # noqa: E402
    _DraggableListWidget, _PlaylistItemDelegate,
)

OUT_DIR = ROOT / "debug" / "baseline" / "playlist"


def make_widget(count: int = 60) -> _DraggableListWidget:
    widget = _DraggableListWidget()
    widget.resize(320, 420)
    widget.setItemDelegate(_PlaylistItemDelegate(widget))
    widget.addItems([f"item {i:02d}" for i in range(count)])
    widget.show()
    QApplication.instance().processEvents()
    return widget


def row_height(widget: _DraggableListWidget) -> int:
    return widget.visualRect(widget.model().index(0, 0)).height()


def send_mouse(widget: _DraggableListWidget, kind, y: int, x: int = 60) -> None:
    pos = QPoint(x, y)
    viewport = widget.viewport()
    event = QMouseEvent(kind, QPointF(pos), QPointF(viewport.mapToGlobal(pos)),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(viewport, event)


def texts(widget: _DraggableListWidget) -> list[str]:
    return [widget.item(i).text() for i in range(widget.count())]


def check_reorder(app) -> list:
    """拖动第 2 行到第 5 行：实时重排 + 松手信号"""
    problems = []
    widget = make_widget()
    emitted: list[tuple[int, int]] = []
    widget.rows_moved.connect(lambda a, b: emitted.append((a, b)))
    height = row_height(widget)

    before = texts(widget)
    send_mouse(widget, QEvent.Type.MouseButtonPress, int(height * 1.5))
    send_mouse(widget, QEvent.Type.MouseMove, int(height * 4.5))
    app.processEvents()
    if not widget._drag_active:
        problems.append("按下并移动后没有进入拖拽态")
    if (widget._drag_from_row, widget._drag_cur_row) != (1, 4):
        problems.append(f"落点行号不对：{widget._drag_from_row} -> {widget._drag_cur_row}")
    if getattr(widget, "_ghost_pixmap", None) is None or widget._ghost_pixmap.isNull():
        problems.append("拖拽开始没有抓到虚影位图")
    # 实时让位：拖拽过程中列表顺序应该已经变了
    if texts(widget) == before:
        problems.append("拖拽过程中列表没有实时让位（虚影+空位的核心效果）")

    # 拖拽态截图（被拖行高亮 + 顶部提示条）
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    widget.grab().save(str(OUT_DIR / "drag_active.png"))

    send_mouse(widget, QEvent.Type.MouseButtonRelease, int(height * 4.5))
    app.processEvents()
    order = texts(widget)
    if order[4] != "item 01":
        problems.append(f"松手后 item 01 不在第 5 行：{order[:6]}")
    if order[1] != "item 02":
        problems.append(f"松手后 item 02 没有顶上来：{order[:6]}")
    if emitted != [(1, 4)]:
        problems.append(f"rows_moved 信号不对：{emitted}")
    if widget._drag_active:
        problems.append("松手后仍处于拖拽态")
    widget.close()
    return problems


def check_cancel(app) -> list:
    """Esc 取消：顺序还原、不发信号"""
    problems = []
    widget = make_widget()
    emitted: list[tuple[int, int]] = []
    widget.rows_moved.connect(lambda a, b: emitted.append((a, b)))
    height = row_height(widget)
    before = texts(widget)

    send_mouse(widget, QEvent.Type.MouseButtonPress, int(height * 2.5))
    send_mouse(widget, QEvent.Type.MouseMove, int(height * 7.5))
    app.processEvents()
    if widget._drag_cur_row == widget._drag_from_row:
        problems.append("移动后行号没变化，取消测试前提不成立")

    escape = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape,
                       Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(widget, escape)
    app.processEvents()
    if texts(widget) != before:
        problems.append("Esc 后顺序没有还原")
    if emitted:
        problems.append(f"Esc 后不该发 rows_moved：{emitted}")
    if widget._drag_active:
        problems.append("Esc 后仍处于拖拽态")
    widget.close()
    return problems


def check_autoscroll(app) -> list:
    """鼠标停在边缘不动，只跑定时器也应该持续滚动，且单帧步长受限"""
    problems = []
    widget = make_widget()
    height = row_height(widget)
    bar = widget.verticalScrollBar()
    viewport_h = widget.viewport().height()

    send_mouse(widget, QEvent.Type.MouseButtonPress, int(height * 1.5))
    send_mouse(widget, QEvent.Type.MouseMove, int(height * 3.5))
    app.processEvents()

    # 之后不再发送任何鼠标事件，只手动推进定时器（等价于鼠标静止）
    widget._scroll_timer.stop()
    if widget.verticalScrollMode() != widget.ScrollMode.ScrollPerPixel:
        problems.append("滚动条不是逐像素模式（ScrollPerItem 会让一帧跳好几行）")
    widget._last_drag_pos = QPoint(60, viewport_h - 4)
    bar.setValue(0)

    def content_top() -> int:
        return widget.visualRect(widget.model().index(0, 0)).top()

    steps = []
    moved_px = []
    for _ in range(30):
        top_before = content_top()
        before = bar.value()
        widget._on_autoscroll_tick()
        steps.append(bar.value() - before)
        moved_px.append(top_before - content_top())

    expected = drag_scroll.scroll_delta(viewport_h - 4, viewport_h,
                                        widget._EDGE_PX, widget._MAX_STEP_PX)
    if not steps or max(steps) <= 0:
        problems.append("鼠标停在边缘时没有自动滚动")
    if any(step > widget._MAX_STEP_PX for step in steps):
        problems.append(f"单帧步长超过上限 {widget._MAX_STEP_PX}：{max(steps)}")
    if any(moved > widget._MAX_STEP_PX for moved in moved_px):
        problems.append(f"一帧内内容位移超过上限：{max(moved_px)}px")
    if steps and moved_px and max(abs(m - s) for m, s in zip(moved_px, steps)) > 1:
        problems.append(
            f"滚动条单位不是像素：step={steps[:3]} 实际内容位移={moved_px[:3]}")
    if any(step < 0 for step in steps):
        problems.append(f"滚动方向反了：{steps}")
    if steps and steps[0] != expected:
        problems.append(f"首帧步长 {steps[0]} 与曲线 {expected} 不一致")
    if widget._scroll_dir != 1:
        problems.append(f"边缘提示状态不对：_scroll_dir={widget._scroll_dir}")

    # 边缘滚动中的截图
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    widget.grab().save(str(OUT_DIR / "drag_autoscroll.png"))

    # 移回视口中部 → 停止滚动
    widget._last_drag_pos = QPoint(60, viewport_h // 2)
    before = bar.value()
    for _ in range(5):
        widget._on_autoscroll_tick()
    if bar.value() != before:
        problems.append("鼠标回到中部后仍在滚动")
    if widget._scroll_dir != 0:
        problems.append("鼠标回到中部后边缘提示没消失")

    send_mouse(widget, QEvent.Type.MouseButtonRelease, viewport_h // 2)
    app.processEvents()
    if widget._scroll_timer.isActive():
        problems.append("拖拽结束后定时器没停")
    widget.close()
    return problems


def check_drag_disabled(app) -> list:
    """搜索过滤期间不允许拖动"""
    problems = []
    widget = make_widget(10)
    widget.set_drag_enabled(False)
    height = row_height(widget)
    before = texts(widget)

    send_mouse(widget, QEvent.Type.MouseButtonPress, int(height * 1.5))
    send_mouse(widget, QEvent.Type.MouseMove, int(height * 3.5))
    app.processEvents()
    if widget._drag_active:
        problems.append("禁用拖拽后仍然进入了拖拽态")
    send_mouse(widget, QEvent.Type.MouseButtonRelease, int(height * 3.5))
    app.processEvents()
    if texts(widget) != before:
        problems.append("禁用拖拽后顺序仍被改动")
    widget.close()
    return problems


def main() -> int:
    app = QApplication.instance() or QApplication([])  # 保持引用，避免被 GC
    _ = app
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    groups = (
        ("实时重排", check_reorder),
        ("Esc 取消", check_cancel),
        ("边缘自动滚动", check_autoscroll),
        ("过滤时禁用拖拽", check_drag_disabled),
    )
    failures = 0
    print(f"{'检查项':<16}{'结果':<6}")
    for label, func in groups:
        problems = func(app)
        failures += len(problems)
        print(f"{label:<16}{'PASS' if not problems else 'FAIL':<6}")
        for problem in problems:
            print(f"  ! {problem}")

    print(f"\n截图：{OUT_DIR}")
    if failures:
        print(f"结果：{failures} 项不通过（FAIL）")
        return 1
    print("结果：全部通过（PASS）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
