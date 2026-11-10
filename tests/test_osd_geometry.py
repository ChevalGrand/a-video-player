"""P1 · OSD 几何单元测试（纯函数，不加载 PyQt6 / libmpv）

覆盖：
- 锚点 → ASS `\\an` 编号、锚点 + 偏移 → `\\pos` 坐标（含钳制）
- 旧接口 1920x1080 坐标 → 锚点 + 偏移的折算（右下角不再越界）
- 渲染参数换算：CSS px × DPR → 设备像素字号；同一规格在不同视口下字号恒定
- 视口变化后重算位置（持久 OSD 跟随 resize 的前提）

注：渲染器与真实 mpv 的联调由 ``tools/ui_baseline.py`` 的基线对比覆盖
（本机 pytest 进程内加载 PyQt6 会触发 Qt DLL 错误，与本项目代码无关）。
"""

import pytest

from core.player.osd_geometry import (
    OSDAnchor,
    anchor_position,
    ass_alignment_slot,
    collect_placement_keys,
    font_scale_for,
    legacy_xy_to_anchor,
    parse_anchor,
    resolve_placement,
    resolve_render_params,
)


# --------------------------------------------------------------------------- #
# 对齐编号
# --------------------------------------------------------------------------- #

def test_alignment_slots():
    assert ass_alignment_slot(OSDAnchor.TOP_LEFT) == 7
    assert ass_alignment_slot(OSDAnchor.TOP_CENTER) == 8
    assert ass_alignment_slot(OSDAnchor.TOP_RIGHT) == 9
    assert ass_alignment_slot(OSDAnchor.MIDDLE_LEFT) == 4
    assert ass_alignment_slot(OSDAnchor.CENTER) == 5
    assert ass_alignment_slot(OSDAnchor.MIDDLE_RIGHT) == 6
    assert ass_alignment_slot(OSDAnchor.BOTTOM_LEFT) == 1
    assert ass_alignment_slot(OSDAnchor.BOTTOM_CENTER) == 2
    assert ass_alignment_slot(OSDAnchor.BOTTOM_RIGHT) == 3


# --------------------------------------------------------------------------- #
# 位置
# --------------------------------------------------------------------------- #

def test_anchor_position_corners():
    assert anchor_position(OSDAnchor.TOP_LEFT, 16, 12, 1000, 500) == (16, 12)
    assert anchor_position(OSDAnchor.TOP_RIGHT, 16, 12, 1000, 500) == (984, 12)
    assert anchor_position(OSDAnchor.BOTTOM_LEFT, 16, 12, 1000, 500) == (16, 488)
    assert anchor_position(OSDAnchor.BOTTOM_RIGHT, 16, 12, 1000, 500) == (984, 488)
    assert anchor_position(OSDAnchor.CENTER, 0, 0, 1000, 500) == (500, 250)
    assert anchor_position(OSDAnchor.BOTTOM_CENTER, 0, 20, 1000, 500) == (500, 480)


def test_anchor_position_clamps_inside_canvas():
    assert anchor_position(OSDAnchor.TOP_LEFT, -50, -50, 800, 600) == (0, 0)
    assert anchor_position(OSDAnchor.BOTTOM_RIGHT, 5000, 5000, 800, 600) == (0, 0)
    assert anchor_position(OSDAnchor.TOP_RIGHT, 0, 0, 800, 600) == (800, 0)
    assert anchor_position(OSDAnchor.BOTTOM_LEFT, 0, 0, 800, 600) == (0, 600)


# --------------------------------------------------------------------------- #
# 旧坐标折算
# --------------------------------------------------------------------------- #

def test_legacy_xy_mapping():
    assert legacy_xy_to_anchor(100, 56) == (OSDAnchor.TOP_LEFT, (100, 56))
    assert legacy_xy_to_anchor(10, 980) == (OSDAnchor.BOTTOM_LEFT, (10, 100))
    assert legacy_xy_to_anchor(1870, 1050) == (OSDAnchor.BOTTOM_RIGHT, (50, 30))
    assert legacy_xy_to_anchor(960, 540) == (OSDAnchor.CENTER, (0, 0))
    # 中带算居中，但保留横向偏移
    assert legacy_xy_to_anchor(860, 100) == (OSDAnchor.TOP_CENTER, (-100, 100))


def test_legacy_bottom_right_lands_inside_viewport():
    """改造前该角标会贴在画面右下边缘被裁；折算成锚点后应完整落在内部。"""
    anchor, offset = legacy_xy_to_anchor(1870, 1050)
    params = resolve_render_params(anchor, offset, 18, (1280, 720), 1.0)
    assert params.an_slot == 3          # bottom-right 对齐，文字向左上展开
    assert params.pos == (1230, 690)    # 1280-50 / 720-30
    assert params.pos[0] < 1280 and params.pos[1] < 720


def test_parse_anchor_aliases():
    assert parse_anchor("top-left") is OSDAnchor.TOP_LEFT
    assert parse_anchor("TOP_LEFT") is OSDAnchor.TOP_LEFT
    assert parse_anchor(OSDAnchor.BOTTOM_RIGHT) is OSDAnchor.BOTTOM_RIGHT
    assert parse_anchor("bottomright") is OSDAnchor.BOTTOM_RIGHT
    assert parse_anchor("bottom") is OSDAnchor.BOTTOM_CENTER
    assert parse_anchor("") is OSDAnchor.TOP_LEFT
    assert parse_anchor("not-an-anchor") is OSDAnchor.TOP_LEFT


# --------------------------------------------------------------------------- #
# 渲染参数（字号 + 位置）
# --------------------------------------------------------------------------- #

def test_render_params_at_dpr_1():
    params = resolve_render_params(OSDAnchor.TOP_LEFT, (16, 8), 18, (1280, 720), 1.0)
    assert params.pos == (16, 8)
    assert params.font_device_px == 18
    assert params.an_slot == 7
    assert params.canvas == (1280, 720)


def test_render_params_scales_with_dpr():
    params = resolve_render_params(OSDAnchor.TOP_LEFT, (16, 8), 18, (1280, 720), 1.5)
    assert params.pos == (24, 12)
    assert params.font_device_px == 27


def test_font_size_independent_of_viewport():
    """核心契约：同一 CSS 字号在任意视口下渲染出的设备像素字号相同。"""
    sizes = set()
    for canvas in ((851, 408), (1280, 720), (1600, 900), (1920, 1080)):
        params = resolve_render_params(OSDAnchor.TOP_LEFT, (16, 16), 18, canvas, 1.0)
        sizes.add(params.font_device_px)
    assert sizes == {18}

    # 跨 DPR 时按 DPR 线性放大（设备像素），CSS 尺寸保持一致
    for dpr, expected in ((1.0, 18), (1.25, 22), (1.5, 27), (2.0, 36)):
        params = resolve_render_params(OSDAnchor.TOP_LEFT, (0, 0), 18, (1920, 1080), dpr)
        assert params.font_device_px == expected


def test_position_recomputed_after_viewport_change():
    """视口变化后重算位置，是"重发持久 OSD"的正确性前提。"""
    anchor, offset = legacy_xy_to_anchor(1870, 1050)
    small = resolve_render_params(anchor, offset, 18, (800, 450), 1.0)
    large = resolve_render_params(anchor, offset, 18, (1920, 1080), 1.0)
    assert small.pos == (750, 420)
    assert large.pos == (1870, 1050)
    assert small.font_device_px == large.font_device_px == 18


def test_offsets_stay_pixel_constant_across_viewports():
    """角落偏移是"离边距离"，与视口大小无关（不再按比例放大）。"""
    p1 = resolve_render_params(OSDAnchor.BOTTOM_RIGHT, (50, 30), 18, (800, 450), 1.0)
    p2 = resolve_render_params(OSDAnchor.BOTTOM_RIGHT, (50, 30), 18, (1920, 1080), 1.0)
    assert 800 - p1.pos[0] == 1920 - p2.pos[0] == 50
    assert 450 - p1.pos[1] == 1080 - p2.pos[1] == 30


def test_font_size_floor_is_one_pixel():
    params = resolve_render_params(OSDAnchor.TOP_LEFT, (0, 0), 0.2, (100, 100), 1.0)
    assert params.font_device_px == 1


@pytest.mark.parametrize("dpr", [0, -1, None])
def test_invalid_dpr_falls_back_to_one(dpr):
    params = resolve_render_params(OSDAnchor.TOP_LEFT, (10, 10), 18, (640, 360), dpr)
    assert params.dpr == 1.0
    assert params.font_device_px == 18
    assert params.pos == (10, 10)


# --------------------------------------------------------------------------- #
# 字号缩放策略（P2：OSD 设置页可配）
# --------------------------------------------------------------------------- #

def test_font_scale_fixed_mode_is_one():
    for canvas in ((681, 326), (1280, 720), (1920, 1080)):
        assert font_scale_for("fixed", canvas[1]) == 1.0
    sizes = {resolve_render_params(OSDAnchor.TOP_LEFT, (16, 16), 18, canvas, 1.0)
             .font_device_px for canvas in ((681, 326), (1280, 720), (1920, 1080))}
    assert sizes == {18}


def test_font_scale_window_mode_follows_height():
    assert font_scale_for("window", 540, 1080) == 0.5
    assert font_scale_for("window", 1080, 1080) == 1.0
    assert font_scale_for("window", 2160, 1080) == 2.0
    # 参考高度可配：1080 画布 + 参考 720 → 放大 1.5 倍
    assert font_scale_for("window", 1080, 720) == 1.5


def test_font_scale_window_mode_reproduces_old_behavior():
    """window 模式下小窗口字号确实变小（复现改造前的"随窗口缩放"）。"""
    small = resolve_render_params(OSDAnchor.TOP_LEFT, (100, 56), 18, (851, 408), 1.0,
                                  font_scale=font_scale_for("window", 408))
    large = resolve_render_params(OSDAnchor.TOP_LEFT, (100, 56), 18, (1920, 1080), 1.0,
                                  font_scale=font_scale_for("window", 1080))
    assert small.font_device_px == 7      # 18 × 408/1080 ≈ 6.8 → 7
    assert large.font_device_px == 18
    assert small.font_device_px < large.font_device_px


def test_font_scale_has_floor_and_rejects_garbage():
    assert font_scale_for("window", 10) == 0.2           # 极小窗口下限保护
    assert font_scale_for("随便写的", 1080) == 1.0        # 非法值回退 fixed
    params = resolve_render_params(OSDAnchor.TOP_LEFT, (0, 0), 18, (800, 600), 1.0,
                                   font_scale=0)
    assert params.font_scale == 1.0
    assert params.font_device_px == 18


# --------------------------------------------------------------------------- #
# 覆盖层位置合成（修复：插件不传 defaults 时也要吃到 plugin.toml 默认值）
# --------------------------------------------------------------------------- #

PLAY_TIMER_TOML = {"anchor": "top-left", "offset_x": 100, "offset_y": 56,
                   "font_size_px": 18, "text_color": "#FFFFFF", "bold": True}
SYSTEM_TIME_TOML = {"anchor": "top-left", "offset_x": 100, "offset_y": 30,
                    "font_size_px": 18, "text_color": "#FFFFFF", "bold": True}


def test_placement_uses_plugin_defaults_when_no_user_config():
    """回归：两个插件只传 name 时必须各自拿到 plugin.toml 的偏移，不能都退到 (0,0)。"""
    pt = resolve_placement({}, PLAY_TIMER_TOML, {})
    st = resolve_placement({}, SYSTEM_TIME_TOML, {})
    assert (pt["anchor"], pt["offset_x"], pt["offset_y"]) == ("top-left", 100.0, 56.0)
    assert (st["anchor"], st["offset_x"], st["offset_y"]) == ("top-left", 100.0, 30.0)
    assert pt["offset_y"] != st["offset_y"], "两个 OSD 的纵向偏移必须不同，否则会重叠"


def test_placement_user_legacy_font_size_beats_toml_new_key():
    """用户旧配置 font_size=28 必须压过 plugin.toml 的 font_size_px=18。"""
    place = resolve_placement({"font_size": 28, "text_color": "#5555ff", "bold": False},
                              PLAY_TIMER_TOML, {})
    assert place["font_size_px"] == 28.0
    assert place["color"] == "#5555ff"
    assert place["bold"] is False
    assert (place["offset_x"], place["offset_y"]) == (100.0, 56.0)


def test_placement_user_legacy_xy_beats_toml_position():
    place = resolve_placement({"x": 1870, "y": 1050}, PLAY_TIMER_TOML, {})
    assert place["anchor"] == "bottom-right"
    assert (place["offset_x"], place["offset_y"]) == (50.0, 30.0)


def test_placement_new_keys_beat_legacy_keys():
    place = resolve_placement({"anchor": "bottom-right", "offset_x": 24, "offset_y": 12,
                               "x": 100, "y": 30, "font_size_px": 22, "font_size": 40},
                              PLAY_TIMER_TOML, {})
    assert (place["anchor"], place["offset_x"], place["offset_y"]) == ("bottom-right", 24.0, 12.0)
    assert place["font_size_px"] == 22.0


def test_placement_global_style_fallback():
    place = resolve_placement({}, {}, {"font_size": 26, "text_color": "#000000", "bold": True})
    assert place["font_size_px"] == 26.0
    assert place["color"] == "#000000"
    assert place["anchor"] == "top-left"
    assert (place["offset_x"], place["offset_y"]) == (0.0, 0.0)


def test_placement_builtin_defaults():
    assert resolve_placement(None, None, None) == {
        "anchor": "top-left", "offset_x": 0.0, "offset_y": 0.0,
        "font_size_px": 18.0, "color": "#FFFFFF", "bold": True,
        "background_color": "rgba(0, 0, 0, 150)",
    }


def test_collect_placement_keys_skips_none():
    cfg = {"plugins.config.osd.p.offset_x": 0, "plugins.config.osd.p.font_size": 28,
           "plugins.config.osd.p.anchor": None}
    assert collect_placement_keys("plugins.config.osd.p", lambda k: cfg.get(k)) == {
        "offset_x": 0, "font_size": 28,
    }
