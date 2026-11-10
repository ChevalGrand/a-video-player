"""OSD 模拟预览（设置页用）

在设置对话框里用自绘方块模拟 mpv 画面，按「锚点 + 偏移 + 字号」把示例 OSD 画上去，
不依赖 libmpv，也不需要真实视频。

几何全部走 :mod:`core.player.osd_geometry`（`resolve_render_params` / `font_scale_for` /
`anchor_position`），因此预览里的位置与字号换算规则和真实渲染完全一致：
预览只是把 1280×720 的模拟画布等比缩放到控件里。

用法::

    preview = OSDPreview()
    preview.set_text("00:12:34 计时")
    preview.set_style(anchor="top-left", offset_x=100, offset_y=56,
                      font_size_px=18, color="#FFFFFF", bold=True,
                      background_color="rgba(0, 0, 0, 150)")
"""

from __future__ import annotations

import re

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

from core.player.osd_geometry import (
    ANCHOR_DIRS,
    font_scale_for,
    parse_anchor,
    parse_font_scale_mode,
    resolve_render_params,
)

#: 模拟画布（设备像素）：与真实渲染一样用 16:9 的画布尺寸做换算
CANVAS = (1280, 720)
#: 没有指定示例文案时显示占位
DEFAULT_TEXT = "OSD 预览 00:00:00"

MARGIN = 4.0                    # 画布到控件边缘的留白
MAX_HEIGHT = 360                # 预览最大高度（设置页本身可滚动，不怕高）
MIN_HEIGHT = 160
#: 模拟画面底色取中等亮度：深色文字和浅色文字都能看清
CANVAS_COLOR = QColor(74, 82, 92)
GRID_COLOR = QColor(255, 255, 255, 26)
BORDER_COLOR = QColor(255, 255, 255, 60)
MARKER_COLOR = QColor(122, 178, 255, 170)

_RGBA_RE = re.compile(r"rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)")
_RGB_RE = re.compile(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)")


def parse_color(value, fallback: str = "#FFFFFF") -> QColor:
    """把配置里的颜色写法解析成 QColor。

    支持 `#RRGGBB` / `#AARRGGBB` / 命名色（交给 QColor），以及 mpv 风格的
    `rgb(r, g, b)` 与 `rgba(r, g, b, a)`（a 为 0-255 或 0.0-1.0）。
    """
    text = str(value or "").strip()
    match = _RGBA_RE.match(text)
    if match:
        r, g, b = (int(match.group(i)) for i in (1, 2, 3))
        raw_alpha = float(match.group(4))
        alpha = int(round(raw_alpha)) if raw_alpha > 1 else int(round(raw_alpha * 255))
        return QColor(r, g, b, max(0, min(255, alpha)))
    match = _RGB_RE.match(text)
    if match:
        return QColor(*(int(match.group(i)) for i in (1, 2, 3)))
    color = QColor(text)
    if color.isValid():
        return color
    return QColor(fallback)


class OSDPreview(QWidget):
    """把当前 OSD 样式画在一块模拟画布上"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._text = DEFAULT_TEXT
        self._style = {
            "anchor": "top-left",
            "offset_x": 0.0,
            "offset_y": 0.0,
            "font_size_px": 18.0,
            "color": "#FFFFFF",
            "bold": True,
            "background_color": "rgba(0, 0, 0, 150)",
            "font_family": "Microsoft YaHei",
            "font_scale_mode": "fixed",
            "font_scale_reference_height": 1080,
        }
        self.setMinimumHeight(MIN_HEIGHT)
        self.setToolTip("模拟画面 1280×720；位置与字号走与真实 OSD 相同的几何换算")
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    # ---------- 外部接口 ----------

    def set_style(self, **style) -> None:
        """更新预览样式（只覆盖传入的键）"""
        changed = False
        for key, value in style.items():
            if value is None:
                continue
            if self._style.get(key) != value:
                self._style[key] = value
                changed = True
        if changed:
            self.updateGeometry()
            self.update()

    def style(self) -> dict:
        """当前预览样式（副本）"""
        return dict(self._style)

    def set_text(self, text: str) -> None:
        """设置示例文案"""
        text = str(text or "")
        if text != self._text:
            self._text = text
            self.update()

    def text(self) -> str:
        return self._text

    def resolved(self) -> dict:
        """解析结果（供自检 / 单测：字号、锚点坐标、文字框是否落在画面内）"""
        layout = self._compute_layout()
        return {
            "anchor": layout["anchor"].value,
            "anchor_pos": layout["anchor_pos"],
            "font_px": layout["font"].pixelSize(),
            "font_scale": layout["font_scale"],
            "canvas_rect": layout["canvas_rect"],
            "text_rect": layout["text_rect"],
            "inside": layout["canvas_rect"].contains(layout["text_rect"]),
        }

    # ---------- 尺寸 ----------

    def sizeHint(self) -> QSize:
        return QSize(640, 360)

    def minimumSizeHint(self) -> QSize:
        return QSize(360, MIN_HEIGHT)

    def heightForWidth(self, width: int) -> int:
        height = int(round(max(0, width - 2 * MARGIN) * CANVAS[1] / CANVAS[0]))
        return max(MIN_HEIGHT, min(MAX_HEIGHT, height + int(2 * MARGIN)))

    def hasHeightForWidth(self) -> bool:
        return True

    # ---------- 绘制 ----------

    def _canvas_rect(self) -> QRectF:
        """控件内按 16:9 居中排版的模拟画布区域"""
        rect = QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        if rect.width() <= 1 or rect.height() <= 1:
            return QRectF()
        ratio = CANVAS[0] / CANVAS[1]
        width = min(rect.width(), rect.height() * ratio)
        height = width / ratio
        left = rect.left() + (rect.width() - width) / 2
        top = rect.top() + (rect.height() - height) / 2
        return QRectF(left, top, width, height)

    def _compute_layout(self) -> dict:
        canvas_rect = self._canvas_rect()
        style = self._style
        anchor = parse_anchor(style.get("anchor"))
        scale = canvas_rect.width() / CANVAS[0] if canvas_rect.width() > 0 else 0.0

        factor = font_scale_for(
            parse_font_scale_mode(style.get("font_scale_mode")), CANVAS[1],
            style.get("font_scale_reference_height", 1080))
        params = resolve_render_params(
            anchor,
            (style.get("offset_x", 0.0), style.get("offset_y", 0.0)),
            style.get("font_size_px", 18.0),
            CANVAS, 1.0, factor)

        font = QFont(str(style.get("font_family") or "Microsoft YaHei"))
        font.setPixelSize(max(1, int(round(params.font_device_px * scale))))
        font.setBold(bool(style.get("bold")))
        metrics = QFontMetricsF(font)

        text = self._text
        width = metrics.horizontalAdvance(text) if text else 0.0
        height = metrics.height()

        anchor_pos = QPointF(canvas_rect.left() + params.pos[0] * scale,
                             canvas_rect.top() + params.pos[1] * scale)
        horizontal, vertical = ANCHOR_DIRS[anchor]
        if horizontal == "left":
            left = anchor_pos.x()
            h_flag = Qt.AlignmentFlag.AlignLeft
        elif horizontal == "center":
            left = anchor_pos.x() - width / 2
            h_flag = Qt.AlignmentFlag.AlignHCenter
        else:
            left = anchor_pos.x() - width
            h_flag = Qt.AlignmentFlag.AlignRight
        if vertical == "top":
            top = anchor_pos.y()
            v_flag = Qt.AlignmentFlag.AlignTop
        elif vertical == "middle":
            top = anchor_pos.y() - height / 2
            v_flag = Qt.AlignmentFlag.AlignVCenter
        else:
            top = anchor_pos.y() - height
            v_flag = Qt.AlignmentFlag.AlignBottom

        text_rect = QRectF(left, top, max(width, 1.0), height)
        # 钳在画面内（真实 mpv 也在画布边缘裁切，这里改成贴边而不是溢出）
        if width < canvas_rect.width() and height < canvas_rect.height():
            if text_rect.left() < canvas_rect.left():
                text_rect.moveLeft(canvas_rect.left())
            if text_rect.top() < canvas_rect.top():
                text_rect.moveTop(canvas_rect.top())
            if text_rect.right() > canvas_rect.right():
                text_rect.moveRight(canvas_rect.right())
            if text_rect.bottom() > canvas_rect.bottom():
                text_rect.moveBottom(canvas_rect.bottom())
        pad_x = max(2.0, font.pixelSize() * 0.30)
        pad_y = max(2.0, font.pixelSize() * 0.22)

        return {
            "canvas_rect": canvas_rect,
            "anchor": anchor,
            "anchor_pos": anchor_pos,
            "font": font,
            "font_scale": factor,
            "text": text,
            "text_rect": text_rect,
            "bg_rect": text_rect.adjusted(-pad_x, -pad_y, pad_x, pad_y),
            "bg_color": parse_color(style.get("background_color"), "rgba(0, 0, 0, 0)"),
            "color": parse_color(style.get("color"), "#FFFFFF"),
            "flags": h_flag | v_flag,
        }

    def paintEvent(self, _event) -> None:
        layout = self._compute_layout()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        canvas_rect = layout["canvas_rect"]
        if canvas_rect.isEmpty():
            painter.end()
            return

        # 模拟画面：底色 + 网格（便于判断位置）
        painter.fillRect(canvas_rect, CANVAS_COLOR)
        painter.setPen(QPen(GRID_COLOR, 1))
        for i in range(1, 8):
            x = canvas_rect.left() + canvas_rect.width() * i / 8
            painter.drawLine(QPointF(x, canvas_rect.top()), QPointF(x, canvas_rect.bottom()))
        for j in range(1, 4):
            y = canvas_rect.top() + canvas_rect.height() * j / 4
            painter.drawLine(QPointF(canvas_rect.left(), y), QPointF(canvas_rect.right(), y))
        painter.setPen(QPen(BORDER_COLOR, 1))
        painter.drawRect(canvas_rect.adjusted(0.5, 0.5, -0.5, -0.5))

        # 锚点标记
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(MARKER_COLOR)
        painter.drawEllipse(layout["anchor_pos"], 2.5, 2.5)

        # OSD 背景盒 + 文字
        if layout["text"]:
            bg_color = layout["bg_color"]
            if bg_color.alpha() > 0:
                painter.setBrush(bg_color)
                painter.drawRoundedRect(layout["bg_rect"], 3.0, 3.0)
            painter.setFont(layout["font"])
            painter.setPen(QPen(layout["color"]))
            painter.drawText(layout["text_rect"], layout["flags"], layout["text"])

        painter.end()
