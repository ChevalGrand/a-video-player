"""播放列表拖拽的边缘滚动曲线测试（纯函数，不加载 Qt）

回归目标：旧实现按「每个 mouseMove 事件滚 pageStep//8」，
速度取决于鼠标事件频率，跨度长时一抖就飞出去；现在改为定帧 + 距离平方曲线。
"""

from ui.widgets.drag_scroll import scroll_delta, scroll_step


def test_no_scroll_in_middle():
    """视口中部不滚"""
    assert scroll_delta(200, 400, 48, 12) == 0


def test_negative_near_top_positive_near_bottom():
    """上边缘向上滚、下边缘向下滚"""
    assert scroll_delta(0, 400, 48, 12) < 0
    assert scroll_delta(399, 400, 48, 12) > 0


def test_step_grows_closer_to_edge():
    """越贴边越快（平方曲线，带内边界几乎不动）"""
    at_edge = abs(scroll_delta(0, 400, 48, 12))
    middle = abs(scroll_delta(24, 400, 48, 12))
    inner = abs(scroll_delta(44, 400, 48, 12))
    assert at_edge > middle > inner > 0


def test_step_is_capped():
    """超过边缘带也不会超过最大步长"""
    assert abs(scroll_delta(-30, 400, 48, 12)) == 12
    assert abs(scroll_delta(500, 400, 48, 12)) == 12


def test_linear_helper_bounds():
    """scroll_step 的边界行为：距离 0 返回 0，贴边返回上限"""
    assert scroll_step(0, 48, 12) == 0
    assert scroll_step(48, 48, 12) == 12
    assert scroll_step(1000, 48, 12) == 12


def test_invalid_params_disable_scrolling():
    """参数非法时一律不滚，避免除零/无意义滚动"""
    assert scroll_delta(0, 400, 0, 12) == 0
    assert scroll_delta(0, 0, 48, 12) == 0
    assert scroll_delta(0, 400, 48, 0) == 0
