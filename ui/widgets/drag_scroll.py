"""播放列表拖拽的边缘自动滚动曲线（纯函数，无 Qt 依赖，便于单测）

旧实现是「每个 mouseMove 事件滚 pageStep//8」——滚动速度 = 步进 × 鼠标事件频率，
既快又抖，而且鼠标停在边缘不动时完全不滚（因为没有 move 事件）。

这里改成与事件频率无关的曲线：由固定帧率的定时器驱动，
离边缘越近步长越大（平方曲线，起步很慢、贴边才快），最大步长由调用方给定。
"""

from __future__ import annotations


def scroll_step(distance: float, edge: float, max_step: float) -> int:
    """按「已进入边缘带多远」计算单帧滚动像素

    Args:
        distance: 光标进入边缘带的深度（0 = 刚好在边界线上，``edge`` = 带的内边界）
        edge: 边缘带宽度（像素）
        max_step: 单帧最大滚动像素

    Returns:
        至少 1、至多 ``max_step`` 的整数像素；参数非法时返回 0
    """
    if distance <= 0 or edge <= 0 or max_step <= 0:
        return 0
    ratio = min(1.0, float(distance) / float(edge))
    return max(1, int(round(float(max_step) * ratio * ratio)))


def scroll_delta(y: float, height: float, edge: float, max_step: float) -> int:
    """鼠标纵坐标 ``y`` → 单帧滚动量（负数向上、正数向下、0 不滚）

    Args:
        y: 光标相对视口顶部的纵坐标
        height: 视口高度
        edge: 上/下边缘带宽度
        max_step: 单帧最大滚动像素
    """
    if edge <= 0 or height <= 0 or max_step <= 0:
        return 0
    if y < edge:
        return -scroll_step(edge - y, edge, max_step)
    if y > height - edge:
        return scroll_step(y - (height - edge), edge, max_step)
    return 0
