"""MPV OSD 渲染器 - 使用 ASS 叠加层实现自定义 OSD（分辨率无关）

设计要点（P1）
-------------
1. **ASS 画布 = 当前视口设备像素**：每次渲染都用 mpv 的 `osd-dimensions` 作为
   `osd_overlay` 的 `res_x/res_y`，使 1 个 ASS 单位 = 1 个设备像素，字号不再被
   mpv 二次缩放（改造前固定 1920x1080，小窗口时字号被缩到 1/3）。
2. **位置用「锚点 + 偏移」表达**：偏移单位为 CSS 像素，渲染时乘 devicePixelRatio
   换算成设备像素；配合 ASS 的 `\\an` 对齐，右下/右上的 OSD 不会被画面边缘裁掉。
3. **视口变化自动重发**：轮询 `osd-dimensions`（150ms），尺寸或 DPR 变化后节流
   （80ms）重发全部叠加层，含 `duration=0` 的持久 OSD。
4. **旧接口兼容**：`show_text(text, x, y, font_size, ...)` 仍可用，x/y 视为
   1920x1080 参考画布上的 CSS 像素，自动换算成"离最近角的锚点 + 该角偏移"，
   语义与改造前的比例定位对齐，但不再随窗口缩放。

坐标系说明
----------
- `offset` / `x` / `y` / `font_size`：CSS 像素（逻辑像素），与窗口缩放无关。
- 设备像素 = CSS 像素 × devicePixelRatio，只在渲染内部出现。
"""

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Callable

from PyQt6.QtCore import QTimer

# 几何计算抽到 core.player.osd_geometry（纯函数、无 Qt/mpv 依赖，便于单元测试）。
# 这里重新导出，保持 "from core.player.mpv_osd_renderer import OSDAnchor" 之类的旧写法可用。
from core.player.osd_geometry import (  # noqa: F401
    REF_CANVAS,
    FontScaleMode,
    OSDAnchor,
    anchor_position,
    ass_alignment_slot,
    font_scale_for,
    legacy_xy_to_anchor,
    parse_anchor,
    parse_font_scale_mode,
    resolve_render_params,
)

_log = logging.getLogger("vpp.osd_renderer")

#: 视口未知时的兜底画布，等 `osd-dimensions` 可用后会立即重发
_FALLBACK_CANVAS = (1920, 1080)

#: 视口变化后合并重发的节流窗口（毫秒）
_REPAINT_THROTTLE_MS = 80

#: 视口轮询间隔（毫秒）
_VIEWPORT_POLL_MS = 150

def default_device_pixel_ratio() -> float:
    """取 Qt 主屏 DPR 作为默认值（渲染器不依赖窗口对象）。"""
    try:
        from PyQt6.QtGui import QGuiApplication
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            ratio = screen.devicePixelRatio()
            if ratio and ratio > 0:
                return float(ratio)
    except Exception:
        pass
    return 1.0


@dataclass
class _Overlay:
    """一个叠加层的与分辨率无关的规格描述"""

    overlay_id: int
    text: str
    anchor: OSDAnchor
    offset: tuple[float, float]        # CSS 像素，相对锚点
    font_size: float                   # CSS 像素
    color: str
    bg_color: str
    bold: bool
    expire_at: float | None = None
    z: int = 0
    legacy: bool = False
    last_geometry: dict = field(default_factory=dict)


class MPVOSDRenderer:
    """MPV OSD 渲染器

    使用 MPV 的 ASS 叠加层功能在视频上显示自定义 OSD，支持多个独立 OSD、
    锚点定位、自定义字体/颜色。位置默认与窗口大小无关；字号缩放策略可配置
    （``fixed`` 恒定 / ``window`` 随窗口高度缩放）。
    """

    def __init__(self, mpv_player, font_family: str = "Microsoft YaHei",
                 dpr: float | None = None,
                 viewport_provider: Callable[[], tuple[int, int]] | None = None,
                 font_scale_mode="fixed",
                 font_scale_reference_height: float = 1080.0):
        """初始化

        Args:
            mpv_player: mpv.MPV 实例（注意不是 MPVPlayer 包装类）
            font_family: ASS 字体族名称
            dpr: 设备像素比；None 时取 Qt 主屏 DPR
            viewport_provider: 可选的视口来源回调，返回 (设备像素宽, 高)；
                默认读取 mpv 的 `osd-dimensions`
            font_scale_mode: 字号缩放策略；``fixed``（默认，字号恒定）或
                ``window``（按 canvas_h / reference_height 缩放）
            font_scale_reference_height: ``window`` 模式的参考高度（默认 1080）
        """
        self._player = mpv_player
        self._font_family = font_family
        self._dpr = float(dpr) if dpr else default_device_pixel_ratio()
        self._viewport_provider = viewport_provider
        self._font_scale_mode = parse_font_scale_mode(font_scale_mode)
        self._font_scale_ref = (float(font_scale_reference_height)
                                if font_scale_reference_height else 1080.0)

        self._overlays: dict[int, _Overlay] = {}
        self._next_id = 1

        self._canvas: tuple[int, int] = _FALLBACK_CANVAS
        self._canvas_known = False

        # 过期清理
        self._cleanup_timer = QTimer()
        self._cleanup_timer.timeout.connect(self._cleanup_expired)
        self._cleanup_timer.start(100)

        # 视口变化后合并重发
        self._repaint_timer = QTimer()
        self._repaint_timer.setSingleShot(True)
        self._repaint_timer.timeout.connect(self._repaint_all)

        # 视口轮询（window resize / 全屏切换 / DPI 变更都会体现在 osd-dimensions）
        self._poll_timer = QTimer()
        self._poll_timer.timeout.connect(self._poll_viewport)
        self._poll_timer.start(_VIEWPORT_POLL_MS)

        self.refresh_viewport()

    # ================= 视口 =================

    @property
    def device_pixel_ratio(self) -> float:
        return self._dpr

    @property
    def canvas(self) -> tuple[int, int]:
        """当前 ASS 画布尺寸（设备像素）"""
        return self._canvas

    def current_viewport(self) -> tuple[int, int, float, bool]:
        """返回 (宽, 高, DPR, 是否来自真实视口)"""
        return self._canvas[0], self._canvas[1], self._dpr, self._canvas_known

    def set_device_pixel_ratio(self, dpr: float) -> None:
        """外部（窗口所在屏幕）更新 DPR，变化时重发所有叠加层。"""
        dpr = float(dpr)
        if dpr <= 0 or abs(dpr - self._dpr) < 1e-6:
            return
        self._dpr = dpr
        self._schedule_repaint()

    def set_font_family(self, font_family: str) -> None:
        """更新 OSD 字体族（设置页修改字体后调用）。"""
        if font_family and font_family != self._font_family:
            self._font_family = font_family
            self._schedule_repaint()

    def set_font_scale_mode(self, mode, reference_height: float | None = None) -> None:
        """设置字号缩放策略：``fixed`` 恒定 / ``window`` 随窗口高度缩放。"""
        new_mode = parse_font_scale_mode(mode)
        new_ref = (float(reference_height) if reference_height
                   else self._font_scale_ref)
        changed = (new_mode is not self._font_scale_mode
                   or abs(new_ref - self._font_scale_ref) > 1e-6)
        self._font_scale_mode = new_mode
        self._font_scale_ref = new_ref
        if changed:
            self._repaint_all()

    @property
    def font_scale_mode(self) -> str:
        return self._font_scale_mode.value

    def font_scale(self) -> float:
        """当前视口下的字号缩放系数（fixed 恒为 1）。"""
        return font_scale_for(self._font_scale_mode, self._canvas[1], self._font_scale_ref)

    def set_viewport(self, width: int, height: int) -> None:
        """外部显式设置视口（设备像素），变化时重发所有叠加层。"""
        width, height = int(width), int(height)
        if width <= 0 or height <= 0:
            return
        if (width, height) == self._canvas:
            return
        self._canvas = (width, height)
        self._canvas_known = True
        self._schedule_repaint()

    def _poll_viewport(self) -> None:
        if self.refresh_viewport():
            self._schedule_repaint()

    def refresh_viewport(self) -> bool:
        """读取 mpv `osd-dimensions`，尺寸变化返回 True。"""
        size: tuple[int, int] | None = None

        if self._viewport_provider is not None:
            try:
                w, h = self._viewport_provider()
                if w and h:
                    size = (int(w), int(h))
            except Exception as exc:
                _log.debug("viewport_provider 调用失败: %s", exc)

        if size is None:
            try:
                dims = self._player.osd_dimensions
            except Exception:
                dims = None
            if isinstance(dims, dict):
                w = int(dims.get("w") or 0)
                h = int(dims.get("h") or 0)
                if w > 0 and h > 0:
                    size = (w, h)

        if size is None:
            return False
        if size == self._canvas and self._canvas_known:
            return False

        self._canvas = size
        self._canvas_known = True
        _log.debug("OSD 视口更新为 %dx%d（dpr=%.2f）", size[0], size[1], self._dpr)
        return True

    def _schedule_repaint(self) -> None:
        if self._overlays:
            self._repaint_timer.start(_REPAINT_THROTTLE_MS)

    def _repaint_all(self) -> None:
        """按当前视口重发全部叠加层（含持久 OSD）。"""
        for overlay in list(self._overlays.values()):
            self._apply(overlay)

    # ================= 对外 API =================

    def show_text(self, text: str,
                  x: float | None = None, y: float | None = None,
                  font_size: float | None = None,
                  color: str = "#FFFFFF",
                  bg_color: str = "rgba(0, 0, 0, 150)",
                  bold: bool = True,
                  duration: int = 2000,
                  anchor: OSDAnchor | str | None = None,
                  offset: tuple[float, float] | None = None,
                  font_size_px: float | None = None,
                  z: int = 0) -> int:
        """显示文本 OSD

        两种用法：

        * 锚点模式（推荐）::

              show_text("00:12", anchor="top-left", offset=(16, 16), font_size_px=16)

        * 兼容模式（旧插件）::

              show_text("00:12", x=100, y=56, font_size=18)

          x/y 视为 1920x1080 参考画布坐标，自动折算为最近角的锚点 + 偏移。

        Args:
            text: 显示文本
            x, y: 兼容模式的参考画布坐标
            font_size: 字号（CSS 像素）；兼容模式同样按 CSS 像素解释
            color: 文字颜色（#RRGGBB / #AARRGGBB / rgba() / 命名色）
            bg_color: 背景色（配合描边模拟底板），空串表示不加底板
            bold: 是否粗体
            duration: 显示时长（毫秒），0 表示持久显示
            anchor: 锚点（9 宫格），与 offset 配合使用
            offset: 相对锚点的偏移（CSS 像素），默认 (0, 0)
            font_size_px: 锚点模式的字号（CSS 像素），优先于 font_size
            z: ASS 层级

        Returns:
            overlay ID
        """
        if anchor is not None:
            resolved_anchor = parse_anchor(anchor)
            resolved_offset = (float(offset[0]), float(offset[1])) if offset else (0.0, 0.0)
            size_css = font_size_px if font_size_px is not None else (font_size or 24)
            legacy = False
        else:
            resolved_anchor, resolved_offset = legacy_xy_to_anchor(
                10 if x is None else x, 10 if y is None else y)
            size_css = font_size_px if font_size_px is not None else (font_size or 24)
            legacy = True

        overlay_id = self._next_id
        self._next_id += 1

        overlay = _Overlay(
            overlay_id=overlay_id,
            text=text,
            anchor=resolved_anchor,
            offset=resolved_offset,
            font_size=float(size_css),
            color=color,
            bg_color=bg_color,
            bold=bold,
            expire_at=(time.time() + duration / 1000.0) if duration > 0 else None,
            z=z,
            legacy=legacy,
        )
        self._overlays[overlay_id] = overlay
        self.refresh_viewport()
        self._apply(overlay)
        return overlay_id

    def update_text(self, overlay_id: int, text: str) -> None:
        """更新 OSD 文本（位置/字号不变）"""
        overlay = self._overlays.get(overlay_id)
        if overlay is None:
            return
        overlay.text = text
        self._apply(overlay)

    def update_geometry(self, overlay_id: int,
                        anchor: OSDAnchor | str | None = None,
                        offset: tuple[float, float] | None = None,
                        font_size_px: float | None = None) -> None:
        """更新 OSD 锚点/偏移/字号并重绘（P2 的插件迁移与设置页会用到）"""
        overlay = self._overlays.get(overlay_id)
        if overlay is None:
            return
        if anchor is not None:
            overlay.anchor = parse_anchor(anchor)
            overlay.legacy = False
        if offset is not None:
            overlay.offset = (float(offset[0]), float(offset[1]))
        if font_size_px is not None:
            overlay.font_size = float(font_size_px)
        self._apply(overlay)

    def update_style(self, overlay_id: int,
                     color: str | None = None,
                     bg_color: str | None = None,
                     bold: bool | None = None) -> None:
        """更新叠加层颜色/粗体并重绘（样式变更时用，None 表示不变）。"""
        overlay = self._overlays.get(overlay_id)
        if overlay is None:
            return
        if color is not None:
            overlay.color = color
        if bg_color is not None:
            overlay.bg_color = bg_color
        if bold is not None:
            overlay.bold = bool(bold)
        self._apply(overlay)

    def repaint_all(self) -> None:
        """立即按当前视口/样式重发全部叠加层（设置变更后的公开入口）。"""
        self._repaint_all()

    def remove_overlay(self, overlay_id: int) -> None:
        """移除叠加层"""
        if overlay_id in self._overlays:
            try:
                self._player.command('osd_overlay',
                                     id=overlay_id,
                                     data='',
                                     format='ass-events')
            except Exception as e:
                _log.error("MPV osd_overlay remove error: %s", e)

            del self._overlays[overlay_id]

    def clear_all(self) -> None:
        """清除所有叠加层"""
        for overlay_id in list(self._overlays.keys()):
            self.remove_overlay(overlay_id)

    def overlay_geometry(self, overlay_id: int) -> dict | None:
        """调试用：返回某个叠加层最近一次渲染的几何信息"""
        overlay = self._overlays.get(overlay_id)
        return dict(overlay.last_geometry) if overlay else None

    # ================= 渲染 =================

    def _apply(self, overlay: _Overlay) -> None:
        """按当前视口渲染并发送一个叠加层。"""
        scale = font_scale_for(self._font_scale_mode, self._canvas[1], self._font_scale_ref)
        params = resolve_render_params(overlay.anchor, overlay.offset,
                                       overlay.font_size, self._canvas, self._dpr,
                                       font_scale=scale)
        x, y = params.pos
        ass_data = self._build_ass_data(
            overlay.text, x, y, params.font_device_px, overlay.color,
            overlay.bg_color, overlay.bold, params.an_slot)

        overlay.last_geometry = {
            "canvas": list(params.canvas),
            "dpr": params.dpr,
            "anchor": overlay.anchor.value,
            "offset_css": list(overlay.offset),
            "font_size_css": overlay.font_size,
            "font_scale": round(params.font_scale, 4),
            "font_scale_mode": self._font_scale_mode.value,
            "font_size_device_px": params.font_device_px,
            "pos": [x, y],
            "an_slot": params.an_slot,
            "legacy": overlay.legacy,
        }
        self._show_overlay(overlay.overlay_id, ass_data,
                           params.canvas[0], params.canvas[1], overlay.z)

    def _show_overlay(self, overlay_id: int, ass_data: str,
                      res_x: int, res_y: int, z: int = 0) -> None:
        """显示叠加层（res_x/res_y 必须等于当前视口的设备像素尺寸）"""
        try:
            self._player.command('osd_overlay',
                                 id=overlay_id,
                                 data=ass_data,
                                 res_x=res_x,
                                 res_y=res_y,
                                 z=z,
                                 format='ass-events')
        except Exception as e:
            _log.error("MPV osd_overlay error: %s", e)

    def _build_ass_data(self, text: str, x: int, y: int,
                        font_size: int, color: str, bg_color: str = "",
                        bold: bool = True, an_slot: int = 7) -> str:
        """构建 ASS 事件内容

        MPV osd_overlay 命令使用 format='ass-events' 时，
        期望的是纯 ASS 事件内容（样式+文本），不需要 Dialogue 前缀。

        对 ASS 控制序列（\\N \\n \\h）做白名单保护，避免被转义破坏。
        """
        ass_color = self._convert_color(color)

        # 保护 ASS 控制序列（\N 硬换行、\n 软换行、\h 硬空格）
        ass_seqs = ['\\N', '\\n', '\\h']
        placeholders = {}
        for i, seq in enumerate(ass_seqs):
            ph = f'\x00A{i}\x00'
            placeholders[ph] = seq
            text = text.replace(seq, ph)

        # 转义文本内容中的特殊字符
        escaped_text = text.replace('\\', '\\\\')
        escaped_text = escaped_text.replace('{', '\\{')
        escaped_text = escaped_text.replace('}', '\\}')

        # 还原 ASS 控制序列（占位符不含反斜杠，不会被上面的转义影响）
        for ph, seq in placeholders.items():
            escaped_text = escaped_text.replace(ph, seq)

        # 粗体控制
        bold_tag = "\\b1" if bold else "\\b0"

        # 背景控制（border 模拟描边背景）
        bg_tag = ""
        if bg_color:
            ass_bg = self._convert_color(bg_color)
            bg_tag = f"\\bord2\\shad0\\3c{ass_bg}"

        # 构建 ASS 事件内容：显式 \an 对齐，保证锚点语义与位置钳制一致
        return (f"{{\\an{an_slot}\\pos({x},{y})\\fn{self._font_family}"
                f"\\fs{font_size}\\c{ass_color}{bold_tag}{bg_tag}}}{escaped_text}")

    def _convert_color(self, hex_color: str) -> str:
        """转换颜色格式为 ASS 格式

        ASS 颜色格式: &HAABBGGRR (Alpha, Blue, Green, Red)

        支持:
        - 6 位十六进制 #RRGGBB
        - 8 位十六进制 #AARRGGBB
        - rgba(r, g, b, a) 其中 a 为 0-255 或 0.0-1.0
        - 常见命名颜色（white/black 等）
        """
        if not hex_color:
            return "&H00FFFFFF"

        s = hex_color.strip()

        # rgba(r, g, b, a) 格式
        m = re.match(r'rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)', s)
        if m:
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            a_f = float(m.group(4))
            # a 可能是 0-255 或 0.0-1.0，归一化到 0-255
            a = int(a_f) if a_f > 1 else int(a_f * 255)
            return f"&H{a:02X}{b:02X}{g:02X}{r:02X}"

        # rgb(r, g, b) 格式（不透明）
        m = re.match(r'rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)', s)
        if m:
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return f"&H00{b:02X}{g:02X}{r:02X}"

        # 命名颜色 fallback
        named = {
            "white": "&H00FFFFFF",
            "black": "&H00000000",
            "red": "&H000000FF",
            "green": "&H0000FF00",
            "blue": "&H00FF0000",
            "yellow": "&H0000FFFF",
            "cyan": "&H00FFFF00",
            "magenta": "&H00FF00FF",
        }
        if s.lower() in named:
            return named[s.lower()]

        # 十六进制格式
        s = s.lstrip('#')
        if len(s) == 6:
            r = s[0:2]
            g = s[2:4]
            b = s[4:6]
            return f"&H00{b}{g}{r}"
        elif len(s) == 8:
            a = s[0:2]
            r = s[2:4]
            g = s[4:6]
            b = s[6:8]
            return f"&H{a}{b}{g}{r}"
        return "&H00FFFFFF"

    def _cleanup_expired(self) -> None:
        """清理过期的叠加层"""
        current_time = time.time()
        expired = [
            oid for oid, overlay in self._overlays.items()
            if overlay.expire_at is not None and current_time >= overlay.expire_at
        ]
        for oid in expired:
            self.remove_overlay(oid)
