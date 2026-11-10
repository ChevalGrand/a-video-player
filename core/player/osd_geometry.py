"""OSD 几何计算（纯函数，无 Qt / 无 mpv 依赖）

从 `mpv_osd_renderer` 拆出，便于单元测试：导入本模块不会触发 PyQt6 或 libmpv。

坐标系约定
----------
* ``offset`` / ``font_size`` 一律是 **CSS 像素**（逻辑像素），与窗口大小无关；
* 渲染时按 ``devicePixelRatio`` 换算成设备像素，ASS 画布的 ``res_x/res_y``
  就是视口设备像素尺寸，因此 1 ASS 单位 = 1 设备像素；
* ``legacy_xy_to_anchor`` 负责把旧的 1920x1080 参考画布坐标折算成"锚点 + 偏移"。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

#: 旧接口的参考画布（插件 plugin.toml 里的 x/y 均按此坐标系给出）
REF_CANVAS = (1920, 1080)


class OSDAnchor(str, Enum):
    """OSD 锚点（9 宫格，与 ASS `\\an` 对齐编号一一对应）"""

    TOP_LEFT = "top-left"
    TOP_CENTER = "top-center"
    TOP_RIGHT = "top-right"
    MIDDLE_LEFT = "middle-left"
    CENTER = "center"
    MIDDLE_RIGHT = "middle-right"
    BOTTOM_LEFT = "bottom-left"
    BOTTOM_CENTER = "bottom-center"
    BOTTOM_RIGHT = "bottom-right"


#: 锚点 → (水平方向, 垂直方向)
ANCHOR_DIRS: dict[OSDAnchor, tuple[str, str]] = {
    OSDAnchor.TOP_LEFT: ("left", "top"),
    OSDAnchor.TOP_CENTER: ("center", "top"),
    OSDAnchor.TOP_RIGHT: ("right", "top"),
    OSDAnchor.MIDDLE_LEFT: ("left", "middle"),
    OSDAnchor.CENTER: ("center", "middle"),
    OSDAnchor.MIDDLE_RIGHT: ("right", "middle"),
    OSDAnchor.BOTTOM_LEFT: ("left", "bottom"),
    OSDAnchor.BOTTOM_CENTER: ("center", "bottom"),
    OSDAnchor.BOTTOM_RIGHT: ("right", "bottom"),
}

#: 锚点 → ASS `\an` 编号
AN_SLOT: dict[OSDAnchor, int] = {
    OSDAnchor.TOP_LEFT: 7, OSDAnchor.TOP_CENTER: 8, OSDAnchor.TOP_RIGHT: 9,
    OSDAnchor.MIDDLE_LEFT: 4, OSDAnchor.CENTER: 5, OSDAnchor.MIDDLE_RIGHT: 6,
    OSDAnchor.BOTTOM_LEFT: 1, OSDAnchor.BOTTOM_CENTER: 2, OSDAnchor.BOTTOM_RIGHT: 3,
}

_DIRS_TO_ANCHOR: dict[tuple[str, str], OSDAnchor] = {
    dirs: anchor for anchor, dirs in ANCHOR_DIRS.items()
}

#: 解析别名（兼容 "top"/"bottomleft" 之类的写法）
_ANCHOR_ALIASES: dict[str, OSDAnchor] = {
    "topleft": OSDAnchor.TOP_LEFT, "top": OSDAnchor.TOP_CENTER,
    "topright": OSDAnchor.TOP_RIGHT, "left": OSDAnchor.MIDDLE_LEFT,
    "right": OSDAnchor.MIDDLE_RIGHT, "bottomleft": OSDAnchor.BOTTOM_LEFT,
    "bottom": OSDAnchor.BOTTOM_CENTER, "bottomright": OSDAnchor.BOTTOM_RIGHT,
}


def parse_anchor(value) -> OSDAnchor:
    """把字符串/枚举宽松地解析成 OSDAnchor，非法值回退到左上角。"""
    if isinstance(value, OSDAnchor):
        return value
    text = str(value or "").strip().lower().replace("_", "-")
    try:
        return OSDAnchor(text)
    except ValueError:
        pass
    if text in _ANCHOR_ALIASES:
        return _ANCHOR_ALIASES[text]
    return OSDAnchor.TOP_LEFT


def ass_alignment_slot(anchor: OSDAnchor) -> int:
    """锚点对应的 ASS `\\an` 编号（1-9）。"""
    return AN_SLOT[anchor]


def anchor_position(anchor: OSDAnchor, offset_x: float = 0.0, offset_y: float = 0.0,
                    canvas_w: int = REF_CANVAS[0], canvas_h: int = REF_CANVAS[1],
                    margin: float = 0.0) -> tuple[int, int]:
    """锚点 + 偏移 → ASS `\\pos` 坐标（设备像素，整型，钳制在画布内）。

    偏移方向语义：left 类锚点向右偏、right 类向左偏、top 类向下偏、bottom 类向上偏，
    即偏移始终是"从该边指向画面内部"的距离。
    """
    horizontal, vertical = ANCHOR_DIRS[anchor]

    if horizontal == "left":
        x = margin + offset_x
    elif horizontal == "right":
        x = canvas_w - margin - offset_x
    else:
        x = canvas_w / 2 + offset_x

    if vertical == "top":
        y = margin + offset_y
    elif vertical == "bottom":
        y = canvas_h - margin - offset_y
    else:
        y = canvas_h / 2 + offset_y

    x = min(max(x, 0.0), float(canvas_w))
    y = min(max(y, 0.0), float(canvas_h))
    return int(round(x)), int(round(y))


def legacy_xy_to_anchor(x: float, y: float) -> tuple[OSDAnchor, tuple[float, float]]:
    """旧接口绝对坐标（1920x1080 参考画布）→ 锚点 + 相对该锚点的偏移（CSS 像素）。

    按三分带判定锚点，让"角落贴边"和"画面居中"两类老用法都得到正确语义：

    * (100, 56)    → TOP_LEFT, (100, 56)
    * (1870, 1050) → BOTTOM_RIGHT, (50, 30)   # 右下角不再越界
    * (960, 540)   → CENTER, (0, 0)
    """
    ref_w, ref_h = REF_CANVAS
    x = 0.0 if x is None else float(x)
    y = 0.0 if y is None else float(y)

    if x < ref_w / 3:
        horizontal, offset_x = "left", x
    elif x > ref_w * 2 / 3:
        horizontal, offset_x = "right", ref_w - x
    else:
        horizontal, offset_x = "center", x - ref_w / 2

    if y < ref_h / 3:
        vertical, offset_y = "top", y
    elif y > ref_h * 2 / 3:
        vertical, offset_y = "bottom", ref_h - y
    else:
        vertical, offset_y = "middle", y - ref_h / 2

    return _DIRS_TO_ANCHOR[(horizontal, vertical)], (offset_x, offset_y)


class FontScaleMode(str, Enum):
    """字号缩放策略

    * ``FIXED``：字号恒定（默认）。窗口缩放时字号不变，只有位置跟随锚点。
    * ``WINDOW``：字号随窗口高度线性缩放（改造前的行为），系数为
      ``canvas_h / reference_height``。
    """

    FIXED = "fixed"
    WINDOW = "window"


_FONT_SCALE_ALIASES = {
    "缩放": "window", "随窗口": "window", "随窗口缩放": "window",
    "固定": "fixed", "固定像素": "fixed", "fixed_px": "fixed",
}


def parse_font_scale_mode(value) -> FontScaleMode:
    """宽松解析字号缩放模式，非法值回退 fixed。"""
    if isinstance(value, FontScaleMode):
        return value
    text = str(value or "").strip().lower()
    text = _FONT_SCALE_ALIASES.get(text, text)
    try:
        return FontScaleMode(text)
    except ValueError:
        return FontScaleMode.FIXED


def font_scale_for(mode, canvas_h: int, reference_height: float = 1080.0) -> float:
    """按缩放模式计算字号缩放系数（FIXED=1.0，WINDOW=画布高/参考高）。"""
    if parse_font_scale_mode(mode) is FontScaleMode.FIXED:
        return 1.0
    ref = float(reference_height) if reference_height and reference_height > 0 else 1080.0
    return max(0.2, float(canvas_h) / ref)


_PLACEMENT_KEYS = ("anchor", "offset_x", "offset_y", "x", "y",
                   "font_size_px", "font_size", "text_color", "background_color", "bold")


def resolve_placement(per_plugin: dict | None = None,
                      defaults: dict | None = None,
                      global_style: dict | None = None) -> dict:
    """合成 OSD 覆盖层最终生效的位置/字号（纯函数，可供单测）。

    优先级（高 → 低）：

    1. ``per_plugin`` 新键（anchor / offset_x / offset_y / font_size_px）
    2. ``per_plugin`` 旧键（x / y / font_size，1920×1080 参考画布）→ 自动折算
    3. ``defaults``（plugin.toml ``[osd_overlay]`` 或 register_osd_overlay 的默认值）
    4. ``global_style``（``osd.style.*`` 全局默认）
    5. 内置默认（top-left / 0,0 / 18px / #FFFFFF / 粗体）

    注意：per-plugin 的旧键必须压过 ``defaults`` 的新键，否则用户以前保存的
    ``font_size`` / ``x`` / ``y`` 会被 plugin.toml 的新默认值覆盖。
    """
    pp = {k: v for k, v in (per_plugin or {}).items() if v is not None}
    d = defaults or {}
    g = global_style or {}

    # —— 位置 ——
    anchor_raw = pp.get("anchor")
    ox = pp.get("offset_x")
    oy = pp.get("offset_y")
    if anchor_raw is None and ox is None and oy is None:
        legacy_x, legacy_y = pp.get("x"), pp.get("y")
        if legacy_x is not None or legacy_y is not None:
            legacy_anchor, (ox, oy) = legacy_xy_to_anchor(
                legacy_x if legacy_x is not None else 0,
                legacy_y if legacy_y is not None else 0)
            anchor_raw = legacy_anchor.value
    if anchor_raw is None:
        anchor_raw = d.get("anchor") or "top-left"
    if ox is None:
        ox = d.get("offset_x", 0.0)
    if oy is None:
        oy = d.get("offset_y", 0.0)

    # —— 字号（CSS 像素）——
    font_size = pp.get("font_size_px")
    if font_size is None:
        font_size = pp.get("font_size")
    if font_size is None:
        font_size = d.get("font_size_px")
    if font_size is None:
        font_size = d.get("font_size")
    if font_size is None:
        font_size = g.get("font_size", 18)

    color = (pp.get("text_color") or d.get("text_color")
             or g.get("text_color") or "#FFFFFF")

    bold = pp.get("bold")
    if bold is None:
        bold = d.get("bold")
    if bold is None:
        bold = g.get("bold", True)

    bg = (pp.get("background_color") or d.get("background_color")
          or g.get("background_color") or "rgba(0, 0, 0, 150)")

    return {
        "anchor": parse_anchor(anchor_raw).value,
        "offset_x": float(ox or 0.0),
        "offset_y": float(oy or 0.0),
        "font_size_px": float(font_size),
        "color": color,
        "bold": bool(bold),
        "background_color": bg,
    }


def collect_placement_keys(prefix: str, getter) -> dict:
    """从配置读取器里抓取与 OSD 位置/样式相关的键（供 :func:`resolve_placement` 用）。"""
    out = {}
    for key in _PLACEMENT_KEYS:
        value = getter(f"{prefix}.{key}")
        if value is not None:
            out[key] = value
    return out


@dataclass(frozen=True)
class RenderParams:
    """一次渲染所需的全部几何参数（设备像素）"""

    pos: tuple[int, int]
    font_device_px: int
    an_slot: int
    canvas: tuple[int, int]
    dpr: float
    font_scale: float = 1.0


def resolve_render_params(anchor: OSDAnchor, offset_css: tuple[float, float],
                          font_size_css: float, canvas: tuple[int, int],
                          dpr: float, font_scale: float = 1.0) -> RenderParams:
    """把与分辨率无关的规格换算成 ASS 渲染参数。

    * 字号：``font_size_css × dpr × font_scale``（四舍五入，至少 1px）
    * 位置：``offset_css × dpr`` 后按锚点求 ``\\pos``，并钳制在画布内
    * 对齐：锚点对应的 ``\\an``

    ``font_scale`` 由 :func:`font_scale_for` 决定：FIXED 恒为 1，WINDOW 随窗口高度缩放。
    """
    canvas_w = max(1, int(canvas[0]))
    canvas_h = max(1, int(canvas[1]))
    dpr = float(dpr) if dpr and dpr > 0 else 1.0
    font_scale = float(font_scale) if font_scale and font_scale > 0 else 1.0

    offset_px = (float(offset_css[0]) * dpr, float(offset_css[1]) * dpr)
    pos = anchor_position(anchor, offset_px[0], offset_px[1], canvas_w, canvas_h)
    font_device = max(1, int(round(float(font_size_css) * dpr * font_scale)))

    return RenderParams(
        pos=pos,
        font_device_px=font_device,
        an_slot=ass_alignment_slot(anchor),
        canvas=(canvas_w, canvas_h),
        dpr=dpr,
        font_scale=font_scale,
    )
