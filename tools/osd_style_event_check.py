"""OSD 样式实时刷新检查（阶段 C，offscreen，无需 mpv）

验证「改完设置 → 已显示的 OSD 立刻重画」这条链路，分三段：

1) 渲染器：`update_style()` 把颜色/粗体真的写进 ASS 数据，`repaint_all()` 会重发；
2) 插件：三个 OSD 插件都订阅了 `OSD_STYLE_CHANGED`，且订阅登记进了 unload 清理；
3) 实时性：发出事件后，插件在**同一次 emit 调用内**就刷新（不用等各自的 1s/250ms 定时器），
   并且新颜色/粗体确实传给了 `update_ass_osd`。

插件用桩 API（只记录调用、可改配置）加载，事件走真实 `EventBus`。

用法：
  python tools/osd_style_event_check.py
退出码：0 = 全部通过；1 = 有不符合项
"""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PyQt6.QtWidgets import QApplication  # noqa: E402  (必须在设置 QT_QPA_PLATFORM 之后)

from eventbus import EventBus, Event, EventType  # noqa: E402

#: 事件之后各插件应该立刻调用自己的刷新方法
PLUGINS = (
    ("plugins_available.system_time", "_update_time", True),
    ("plugins_available.play_timer", "_update_display", True),
    ("plugins_available.segment_player", "_update_osd", False),
)

#: 事件之后桩 API 应拿到的新样式
NEW_STYLE = {
    "anchor": "top-right",
    "offset_x": 24,
    "offset_y": 18,
    "font_size_px": 26,
    "color": "#FF0000",
    "bold": False,
    "background_color": "rgba(0, 0, 0, 200)",
}


class _Noop:
    """未知 API 的占位返回值（add_menu_item 之类）"""

    def setEnabled(self, *_args, **_kwargs):
        pass

    def setChecked(self, *_args, **_kwargs):
        pass


class StubAPI:
    """插件用的桩 API：记录 OSD 调用，事件走真实 EventBus"""

    def __init__(self, bus: EventBus):
        self._bus = bus
        self.style = dict(NEW_STYLE)
        self.calls: list[tuple] = []
        self.subscriptions: list[tuple] = []
        self.overlays: dict[int, dict] = {}
        self._next_overlay = 1

    # ---- 事件 ----
    def subscribe(self, event_type, handler, priority: int = 0):
        self.subscriptions.append((event_type, handler))
        self._bus.subscribe(event_type, handler, priority)

    def unsubscribe(self, event_type, handler):
        self.subscriptions = [s for s in self.subscriptions if s[1] is not handler]
        self._bus.unsubscribe(event_type, handler)

    def emit_event(self, event_type, data: dict = None):
        self._bus.emit(Event(type=event_type, data=data or {}, source="plugin"))

    # ---- OSD ----
    def register_osd_overlay(self, name: str, defaults: dict = None):
        self.calls.append(("register_osd_overlay", name, dict(defaults or {})))

    def get_osd_overlay_placement(self, name: str, defaults: dict = None) -> dict:
        return dict(self.style)

    def show_ass_osd(self, text: str, **kwargs) -> int:
        overlay_id = self._next_overlay
        self._next_overlay += 1
        self.overlays[overlay_id] = {"text": text, **kwargs}
        self.calls.append(("show_ass_osd", overlay_id, text, dict(kwargs)))
        return overlay_id

    def update_ass_osd(self, overlay_id: int, text: str, **kwargs):
        self.overlays.setdefault(overlay_id, {})["text"] = text
        self.calls.append(("update_ass_osd", overlay_id, text, dict(kwargs)))

    def remove_ass_osd(self, overlay_id: int):
        self.overlays.pop(overlay_id, None)
        self.calls.append(("remove_ass_osd", overlay_id))

    def show_osd(self, text: str, **kwargs):
        self.calls.append(("show_osd", text, dict(kwargs)))

    # ---- 播放状态（够插件跑通更新路径即可）----
    def get_current_media(self, *_args, **_kwargs):
        return str(ROOT / "tests" / "assets" / "clip_480p43.mp4")

    def get_position(self, *_args, **_kwargs):
        return 2000

    def get_duration(self, *_args, **_kwargs):
        return 60000

    def get_playlist(self, *_args, **_kwargs):
        return []

    def get_plugin_config(self, name: str | None = None):
        return {}

    def get_config(self, key=None, default=None, *_args, **_kwargs):
        return default

    def save_plugin_config(self, *_args, **_kwargs):
        return None

    def __getattr__(self, name):
        # 菜单/工具栏/快捷键等与本次检查无关的 API 一律吞掉
        def _noop(*_args, **_kwargs):
            return _Noop()

        return _noop


def _count_calls(obj, name: str) -> dict:
    """包裹插件自己的刷新方法，统计调用次数"""
    original = getattr(obj, name)
    box = {"n": 0}

    def proxy(*args, **kwargs):
        box["n"] += 1
        return original(*args, **kwargs)

    setattr(obj, name, proxy)
    return box


def check_renderer() -> list:
    """渲染器：update_style 是否真的改 ASS 数据，repaint_all 是否重发"""
    from core.player.mpv_osd_renderer import MPVOSDRenderer

    class FakePlayer:
        def __init__(self):
            self.calls: list[dict] = []
            self.osd_dimensions = {"w": 1280, "h": 720}

        def command(self, *_args, **kwargs):
            self.calls.append(kwargs)

    problems = []
    player = FakePlayer()
    renderer = MPVOSDRenderer(player, dpr=1.0)
    overlay_id = renderer.show_text("样式测试", anchor="top-left", offset=(10, 10),
                                    font_size_px=18, color="#FFFFFF", bold=True,
                                    duration=0)
    if not player.calls:
        return ["show_text 没有发出 osd_overlay 命令"]
    if "&H000000FF" in player.calls[-1].get("data", ""):
        problems.append("初始颜色就已变成红色，测试前提不成立")

    renderer.update_style(overlay_id, color="#FF0000", bold=False)
    data = player.calls[-1].get("data", "")
    if "&H000000FF" not in data:
        problems.append("update_style 没有把红色写进 ASS 数据")
    if "\\b0" not in data:
        problems.append("update_style 没有应用 bold=False")

    before = len(player.calls)
    renderer.repaint_all()
    if len(player.calls) != before + 1:
        problems.append(f"repaint_all 没有重发叠加层（新增 {len(player.calls) - before} 条命令）")
    return problems


def check_plugins(bus: EventBus) -> list:
    """插件：订阅 + 事件后同步刷新 + 新样式传下去"""
    problems = []
    app = QApplication.instance()
    stub = StubAPI(bus)

    print(f"{'插件':<16}{'订阅':<6}{'事件后刷新':<10}{'新颜色':<8}{'判定':<6}")
    for module_name, refresh_name, expects_style in PLUGINS:
        module = importlib.import_module(module_name)
        plugin = module.Plugin()
        if not plugin.load(stub):
            problems.append(f"{module_name} 加载失败")
            continue

        # 停掉插件自带定时器，排除后台 tick 干扰即时性判定
        for attr in ("_display_timer", "_timer"):
            timer = getattr(plugin, attr, None)
            if timer is not None:
                timer.stop()
        app.processEvents()

        handlers = [h for t, h in stub.subscriptions if t is EventType.OSD_STYLE_CHANGED]
        subscribed = any(getattr(h, "__self__", None) is plugin for h in handlers)
        registered = any(t is EventType.OSD_STYLE_CHANGED for t, _ in plugin._reg_events)

        counter = _count_calls(plugin, refresh_name)
        calls_before = len(stub.calls)

        bus.emit(Event(type=EventType.OSD_STYLE_CHANGED,
                       data={"reason": "check"}, source="tool"))
        app.processEvents()

        refreshed = counter["n"]
        style_calls = [c for c in stub.calls[calls_before:]
                       if c[0] in ("update_ass_osd", "show_ass_osd")]
        got_style = False
        if style_calls:
            kwargs = style_calls[-1][3]
            got_style = (kwargs.get("color") == NEW_STYLE["color"]
                         and kwargs.get("bold") == NEW_STYLE["bold"])

        ok = subscribed and registered and refreshed >= 1 and (got_style or not expects_style)
        print(f"{module_name.split('.')[-1]:<16}{'是' if subscribed else '否':<6}"
              f"{refreshed:<10}{'是' if got_style else '—':<8}{'PASS' if ok else 'FAIL':<6}")
        if not subscribed:
            problems.append(f"{module_name} 没有订阅 OSD_STYLE_CHANGED")
        if not registered:
            problems.append(f"{module_name} 没有 register_event（unload 不会退订）")
        if refreshed < 1:
            problems.append(f"{module_name} 收到事件后没有调用 {refresh_name}()")
        if expects_style and not got_style:
            problems.append(f"{module_name} 刷新时没有传新颜色/粗体")

        plugin.unload()

    print(f"\n事件类型总数：{len(list(EventType))}")
    return problems


def main() -> int:
    app = QApplication.instance() or QApplication([])  # 保持引用，避免被 GC
    _ = app
    bus = EventBus()

    renderer_problems = check_renderer()
    print("== 渲染层 ==")
    if renderer_problems:
        for problem in renderer_problems:
            print(f"  ! {problem}")
    else:
        print("  update_style / repaint_all 正常")

    print("\n== 插件 ==")
    plugin_problems = check_plugins(bus)
    for problem in plugin_problems:
        print(f"  ! {problem}")

    total = len(renderer_problems) + len(plugin_problems)
    print()
    if total:
        print(f"结果：{total} 项不通过（FAIL）")
        return 1
    print("结果：全部通过（PASS）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
