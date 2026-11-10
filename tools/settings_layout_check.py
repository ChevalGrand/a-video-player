"""设置对话框布局检查（offscreen，无需真实窗口）

阶段 B 的验收脚本，检查四件事：

1) 挤压：每个标签页里的输入控件高度是否低于 `max(minimumSizeHint, 下限)`
   （下限：下拉框/数值框/输入框/按钮 24px，复选框 18px，表格 120px）
2) 滚动：内容最小高度超过视口时，滚动区是否给出可滚动范围（而不是压扁控件）
3) 语义：色值标签非空、「继承全局」置灰联动、OSD 模拟预览（画布比例 / 锚点位置 /
   字号缩放 / 「随窗口缩放」/ 切换 OSD 的示例文案）
4) 截图：逐页抓图到 `debug/baseline/settings/`，便于人工复核排版

用法：
  python tools/settings_layout_check.py                     # 默认尺寸 + 最小尺寸各查一遍
  python tools/settings_layout_check.py --size 640,520      # 只在指定尺寸下检查
  python tools/settings_layout_check.py --out debug/baseline/settings/manual
退出码：0 = 全部通过；1 = 存在被压扁的控件
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import (  # noqa: E402  (必须在设置 QT_QPA_PLATFORM 之后导入)
    QApplication, QCheckBox, QComboBox, QLineEdit, QPushButton, QScrollArea,
    QSpinBox, QTableWidget, QWidget,
)

DEFAULT_OUT = ROOT / "debug" / "baseline" / "settings"
DEFAULT_SIZES = [(720, 660), (640, 520)]  # 默认尺寸 / setMinimumSize 的最小尺寸

# 控件类型 -> 可接受的最小高度
FLOORS = {
    QComboBox: 24,
    QSpinBox: 24,
    QLineEdit: 24,
    QPushButton: 24,
    QTableWidget: 120,
    QCheckBox: 18,
}
CHECKED_TYPES = tuple(FLOORS)


def _widget_label(widget: QWidget) -> str:
    """取控件上可读的文本，便于定位问题控件"""
    for getter in ("currentText", "text", "value"):
        attr = getattr(widget, getter, None)
        if not callable(attr):
            continue
        try:
            value = attr()
        except TypeError:
            continue
        text = str(value).strip() if value is not None else ""
        if text:
            return text[:24]
    return ""


def check_tab(app: QApplication, tab_widget, index: int, out_dir: Path) -> dict:
    """检查单个标签页，返回结果字典"""
    tab_widget.setCurrentIndex(index)
    app.processEvents()
    name = tab_widget.tabText(index)
    page = tab_widget.widget(index)
    scroll = page if isinstance(page, QScrollArea) else None
    content = scroll.widget() if scroll is not None else page
    if content.layout() is not None:
        content.layout().activate()
    app.processEvents()

    problems = []
    visible = [w for w in content.findChildren(QWidget)
               if isinstance(w, CHECKED_TYPES) and w.isVisible()]
    for widget in visible:
        need = max(FLOORS.get(type(widget), 18), widget.minimumSizeHint().height())
        if widget.height() < need:
            problems.append({
                "type": type(widget).__name__,
                "label": _widget_label(widget),
                "height": widget.height(),
                "need": need,
            })

    if scroll is not None:
        bar = scroll.verticalScrollBar()
        scroll_max = bar.maximum() - bar.minimum()
        viewport_height = scroll.viewport().height()
        shot_source = scroll
    else:
        scroll_max = 0
        viewport_height = page.height()
        shot_source = page

    shot = out_dir / f"tab{index}_{name.replace('/', '_') or 'tab'}.png"
    shot_source.grab().save(str(shot))

    return {
        "index": index,
        "name": name,
        "widgets": len(visible),
        "content_min_height": content.minimumSizeHint().height(),
        "content_height": content.height(),
        "viewport_height": viewport_height,
        "scroll_max": scroll_max,
        "scrollable": scroll_max > 0,
        "problems": problems,
        "shot": str(shot),
    }


def run(size: tuple, out_dir: Path) -> list:
    """在指定对话框尺寸下构建并检查所有标签页"""
    from ui.dialogs.settings_dialog import SettingsDialog

    out_dir.mkdir(parents=True, exist_ok=True)
    dialog = SettingsDialog()
    dialog.resize(*size)
    dialog.show()
    app = QApplication.instance()
    app.processEvents()

    results = [check_tab(app, dialog._tab_widget, index, out_dir)
               for index in range(dialog._tab_widget.count())]
    dialog.grab().save(str(out_dir / "dialog.png"))
    dialog.close()
    dialog.deleteLater()
    app.processEvents()
    return results


def _print_report(title: str, size: tuple, results: list) -> int:
    """打印表格，返回问题控件总数"""
    total = 0
    print(f"\n== {title}（对话框 {size[0]}x{size[1]}）==")
    print(f"{'tab':<4}{'名称':<8}{'控件':>4}{'内容高':>7}{'实际高':>7}"
          f"{'视口高':>7}{'可滚动':>6}{'滚动范围':>8}{'挤压':>5}")
    for r in results:
        total += len(r["problems"])
        print(f"{r['index']:<4}{r['name']:<8}{r['widgets']:>4}"
              f"{r['content_min_height']:>7}{r['content_height']:>7}"
              f"{r['viewport_height']:>7}{'是' if r['scrollable'] else '否':>6}"
              f"{r['scroll_max']:>8}{len(r['problems']):>5}")
        for p in r["problems"]:
            print(f"       ! {p['type']} '{p['label']}' "
                  f"高 {p['height']} < 需 {p['need']}")
    return total


def check_osd_semantics() -> list:
    """OSD 页语义检查：色值标签非空 + 「继承全局」联动是否正确"""
    from ui.dialogs.settings_dialog import SettingsDialog

    app = QApplication.instance()
    dialog = SettingsDialog()
    app.processEvents()
    problems = []

    for attr in ("_label_osd_text_color", "_label_osd_bg_color",
                 "_label_osd_ov_color", "_label_osd_ov_bg"):
        label = getattr(dialog, attr, None)
        if label is None or not label.text().strip():
            problems.append(f"{attr} 色值标签为空")

    dialog._combo_osd_select.setCurrentIndex(0)
    app.processEvents()
    if dialog._overlay_group.isEnabled():
        problems.append("选中「全局默认」时「独立设置」未禁用")

    if dialog._combo_osd_select.count() > 1:
        dialog._combo_osd_select.setCurrentIndex(1)
        app.processEvents()
        if not dialog._overlay_group.isEnabled():
            problems.append("选中具体 OSD 时「独立设置」被禁用")

        dialog._check_osd_inherit_size.setChecked(False)
        app.processEvents()
        if not dialog._spin_osd_ov_font_size.isEnabled():
            problems.append("取消「继承全局」后字号仍置灰")

        dialog._check_osd_inherit_size.setChecked(True)
        app.processEvents()
        if dialog._spin_osd_ov_font_size.isEnabled():
            problems.append("勾选「继承全局」后字号未置灰")

    dialog.close()
    return problems


def check_osd_preview(out_dir: Path) -> list:
    """预览语义检查：画布比例、锚点位置、字号缩放、「随窗口缩放」与示例文案"""
    from ui.dialogs.settings_dialog import SettingsDialog
    from ui.widgets.osd_preview import CANVAS

    app = QApplication.instance()
    dialog = SettingsDialog()
    dialog.resize(760, 760)
    dialog.show()
    dialog._tab_widget.setCurrentIndex(4)
    app.processEvents()
    preview = dialog._osd_preview
    problems = []

    canvas = preview.resolved()["canvas_rect"]
    if canvas.isEmpty():
        problems.append("预览画布为空")
    elif abs(canvas.width() / canvas.height() - CANVAS[0] / CANVAS[1]) > 0.02:
        problems.append(f"画布不是 16:9：{canvas.width():.0f}x{canvas.height():.0f}")

    anchor_combo = dialog._combo_osd_anchor
    dialog._combo_osd_select.setCurrentIndex(0)
    anchor_combo.setCurrentIndex(anchor_combo.findData("top-left"))
    dialog._spin_osd_offset_x.setValue(100)
    dialog._spin_osd_offset_y.setValue(56)
    app.processEvents()
    resolved = preview.resolved()
    if not resolved["inside"]:
        problems.append("左上锚点：文字框超出画布")
    left_ratio = ((resolved["text_rect"].x() - resolved["canvas_rect"].x())
                  / max(resolved["canvas_rect"].width(), 1))
    if not 0.0 <= left_ratio <= 0.15:
        problems.append(f"左上锚点位置异常（相对 x={left_ratio:.2f}）")

    anchor_combo.setCurrentIndex(anchor_combo.findData("bottom-right"))
    app.processEvents()
    resolved = preview.resolved()
    right_gap = ((resolved["canvas_rect"].right() - resolved["text_rect"].right())
                 / max(resolved["canvas_rect"].width(), 1))
    if not resolved["inside"] or not -0.02 <= right_gap <= 0.15:
        problems.append(f"右下锚点位置异常（右侧留白 {right_gap:.2f}）")

    anchor_combo.setCurrentIndex(anchor_combo.findData("top-left"))
    dialog._spin_osd_font_size.setValue(18)
    app.processEvents()
    small_px = preview.resolved()["font_px"]
    dialog._spin_osd_font_size.setValue(36)
    app.processEvents()
    large_px = preview.resolved()["font_px"]
    if small_px < 1 or abs(large_px / small_px - 2.0) > 0.35:
        problems.append(f"字号翻倍未反映到预览：{small_px}px -> {large_px}px")

    dialog._spin_osd_font_size.setValue(18)
    scale_combo = dialog._combo_osd_scale_mode
    scale_combo.setCurrentIndex(scale_combo.findData("window"))
    app.processEvents()
    window_px = preview.resolved()["font_px"]
    scale_combo.setCurrentIndex(scale_combo.findData("fixed"))
    app.processEvents()
    if not window_px < small_px:
        problems.append(f"「随窗口缩放」未缩小预览字号：{small_px}px -> {window_px}px")

    if dialog._combo_osd_select.count() > 1:
        dialog._combo_osd_select.setCurrentIndex(1)
        app.processEvents()
        name = dialog._combo_osd_select.currentText()
        sample = dialog._osd_overlays.get(name, {}).get("preview_text")
        if sample and preview.text() != sample:
            problems.append(f"切换 OSD 后示例文案未同步：{preview.text()!r}")

    if not dialog._label_preview_info.text().strip():
        problems.append("预览信息行为空")

    out_dir.mkdir(parents=True, exist_ok=True)
    preview.grab().save(str(out_dir / "preview.png"))
    dialog.grab().save(str(out_dir / "dialog_osd.png"))
    dialog.close()
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="设置对话框布局检查（offscreen）")
    parser.add_argument("--size", help="只检查指定尺寸，例如 640,520")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="截图输出目录")
    args = parser.parse_args()

    app = QApplication.instance() or QApplication([])  # 保持引用，避免被 GC 后崩溃
    out_root = Path(args.out)

    if args.size:
        sizes = [tuple(int(v) for v in args.size.replace("x", ",").split(","))]
    else:
        sizes = DEFAULT_SIZES

    failures = 0
    for size in sizes:
        label = "默认尺寸" if size == DEFAULT_SIZES[0] else "最小尺寸"
        results = run(size, out_root / f"{size[0]}x{size[1]}")
        failures += _print_report(label, size, results)

    semantic_problems = check_osd_semantics()
    semantic_problems += check_osd_preview(out_root)
    print("\n== OSD 页语义 / 预览 ==")
    if semantic_problems:
        for problem in semantic_problems:
            print(f"  ! {problem}")
    else:
        print("  色值标签 / 「继承全局」联动正常")

    print(f"\n截图目录：{out_root}")
    failures += len(semantic_problems)
    if failures:
        print(f"结果：{failures} 个控件被压扁（FAIL）")
        return 1
    print("结果：全部通过（PASS）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
