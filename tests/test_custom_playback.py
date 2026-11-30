"""自定义播放控制插件（M1）的测试

被测对象是一个"插件模块"（``plugins_available/custom_playback/__init__.py``），
按文件路径加载 —— 与 ``PluginManager`` 的加载方式一致，也不需要把它做成可导入包。

覆盖：
- 规则引擎：段内顺序 / 段遍数 / 段间推进 / 预设收敛 / 随机顺序确定性 / 缺失组回落
- 预设存储：读写、非法预设跳过、原子写
- 插件：接管 provider、按预设顺序出索引、上一集、关闭后回落、卸载撤销钩子
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_INIT = ROOT / "plugins_available" / "custom_playback" / "__init__.py"


def _load_plugin_module():
    spec = importlib.util.spec_from_file_location("custom_playback_plugin", PLUGIN_INIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cb = _load_plugin_module()


# --------------------------------------------------------------------------- #
# 测试夹具
# --------------------------------------------------------------------------- #

def _items(*pairs: tuple[str, str]) -> list[dict]:
    """构造播放列表快照：[(path, group), ...]"""
    return [
        {"index": index, "path": path, "title": Path(path).name,
         "group": group, "duration": 0, "is_current": False}
        for index, (path, group) in enumerate(pairs)
    ]


ITEMS = _items(
    (r"C:\m\a1.mp3", "专辑A"), (r"C:\m\a2.mp3", "专辑A"), (r"C:\m\a3.mp3", "专辑A"),
    (r"C:\m\b1.mp3", "专辑B"), (r"C:\m\b2.mp3", "专辑B"),
)

PRESET = {
    "name": "A×2 → B×1",
    "wrap": "loop_preset",
    "steps": [
        {"id": "s1", "source": {"type": "group", "name": "专辑A"},
         "order": "as_listed", "repeat": 2, "advance": "next_step"},
        {"id": "s2", "source": {"type": "group", "name": "专辑B"},
         "order": "as_listed", "repeat": 1, "advance": "next_step"},
    ],
}


class FakeAction:
    def __init__(self, text: str, checked: bool = False):
        self.text = text
        self.checked = checked

    def setChecked(self, value: bool):  # noqa: N802 - 模拟 QAction API
        self.checked = bool(value)


class FakeAPI:
    """只实现插件用到的 PlayerAPI 方法"""

    def __init__(self):
        self.providers: dict[str, object] = {}
        self.config: dict[str, object] = {}
        self.notifications: list[str] = []
        self.actions: list[FakeAction] = []
        self.removed: list[FakeAction] = []

    # 播放顺序钩子
    def set_playback_order_provider(self, direction, callback):
        if callback is None:
            self.providers.pop(direction, None)
        else:
            self.providers[direction] = callback

    # 配置
    def get_config(self, key, default=None):
        return self.config.get(key, default)

    def set_config(self, key, value):
        self.config[key] = value

    # 菜单
    def add_checkable_menu_item(self, menu_path, text, callback, checked=False):
        action = FakeAction(text, checked)
        action.callback = callback
        self.actions.append(action)
        return action

    def add_menu_item(self, menu_path, text, callback):
        action = FakeAction(text)
        action.callback = callback
        self.actions.append(action)
        return action

    def remove_action(self, action):
        self.removed.append(action)

    def show_notification(self, message, timeout=3000):
        self.notifications.append(message)


@pytest.fixture()
def plugin_env(tmp_path, monkeypatch):
    """把插件数据目录指到 tmp，返回 (plugin, api)"""
    monkeypatch.setattr(cb, "data_dir", lambda: tmp_path)
    (tmp_path / cb.PRESETS_FILE).write_text(
        json.dumps({"version": 1, "active": "", "presets": {"album": PRESET}},
                   ensure_ascii=False),
        encoding="utf-8")

    api = FakeAPI()
    plugin = cb.Plugin()
    assert plugin.load(api) is True
    return plugin, api


# --------------------------------------------------------------------------- #
# 规则引擎
# --------------------------------------------------------------------------- #

def test_flatten_expands_repeat_and_wrap():
    """A 组 3 首 ×2 遍，再 B 组 2 首 ×1 遍 → 展开 8 个条目"""
    flat = cb.flatten(PRESET, ITEMS, "album")
    assert [cb.index_at(PRESET, ITEMS, entry, "album") for entry in flat] == \
        [0, 1, 2, 0, 1, 2, 3, 4]


def test_next_index_walks_preset_then_wraps():
    cursor = cb.CURSOR_START
    played = []
    for _ in range(10):
        index, cursor = cb.next_index(PRESET, ITEMS, cursor, "album")
        played.append(index)
    assert played == [0, 1, 2, 0, 1, 2, 3, 4, 0, 1]


def test_next_index_stops_when_wrap_is_stop():
    preset = dict(PRESET, wrap="stop")
    cursor = cb.CURSOR_START
    played = []
    for _ in range(8):
        index, cursor = cb.next_index(preset, ITEMS, cursor, "album")
        played.append(index)
    assert played == [0, 1, 2, 0, 1, 2, 3, 4]
    assert cb.next_index(preset, ITEMS, cursor, "album")[0] is None


def test_advance_stop_cuts_preset_short():
    preset = {
        "wrap": "loop_preset",
        "steps": [
            {"id": "s1", "source": {"type": "group", "name": "专辑B"},
             "repeat": 1, "advance": "stop"},
            {"id": "s2", "source": {"type": "group", "name": "专辑A"},
             "repeat": 1, "advance": "next_step"},
        ],
    }
    flat = cb.flatten(preset, ITEMS, "cut")
    assert [cb.index_at(preset, ITEMS, entry, "cut") for entry in flat] == [3, 4]


def test_previous_index_is_inverse_of_next():
    index, cursor = cb.next_index(PRESET, ITEMS, cb.CURSOR_START, "album")   # 0
    index, cursor = cb.next_index(PRESET, ITEMS, cursor, "album")            # 1
    back, _ = cb.previous_index(PRESET, ITEMS, cursor, "album")
    assert back == 0


def test_previous_wraps_to_last_when_loop_preset():
    cursor = cb.align_to_item(PRESET, ITEMS, 0, "album")
    back, _ = cb.previous_index(PRESET, ITEMS, cursor, "album")
    assert back == 4


def test_shuffle_is_deterministic_per_pass():
    preset = {
        "wrap": "loop_preset",
        "steps": [{"id": "s1", "source": {"type": "group", "name": "专辑A"},
                   "order": "shuffle", "repeat": 2}],
    }
    first = cb.step_items_in_order(preset["steps"][0], ITEMS, 0, "sh")
    again = cb.step_items_in_order(preset["steps"][0], ITEMS, 0, "sh")
    second_pass = cb.step_items_in_order(preset["steps"][0], ITEMS, 1, "sh")
    assert first == again
    assert sorted(first) == [0, 1, 2]
    assert sorted(second_pass) == [0, 1, 2]


def test_missing_group_is_skipped():
    preset = {
        "wrap": "stop",
        "steps": [
            {"id": "s1", "source": {"type": "group", "name": "不存在"}, "repeat": 1},
            {"id": "s2", "source": {"type": "group", "name": "专辑B"}, "repeat": 1},
        ],
    }
    flat = cb.flatten(preset, ITEMS, "miss")
    assert [cb.index_at(preset, ITEMS, entry, "miss") for entry in flat] == [3, 4]
    # 全都不存在 → 引擎交回 None（回落到内置逻辑）
    empty = {"steps": [{"source": {"type": "group", "name": "空"}}]}
    assert cb.next_index(empty, ITEMS, cb.CURSOR_START, "empty")[0] is None


def test_paths_source_keeps_given_order():
    preset = {"wrap": "stop", "steps": [{
        "id": "s1", "source": {"type": "paths",
                               "paths": [r"C:\m\b2.mp3", r"C:\m\a1.mp3"]},
        "repeat": 1}]}
    flat = cb.flatten(preset, ITEMS, "paths")
    assert [cb.index_at(preset, ITEMS, entry, "paths") for entry in flat] == [4, 0]


# --------------------------------------------------------------------------- #
# 预设存储
# --------------------------------------------------------------------------- #

def test_store_roundtrip(tmp_path):
    store = cb.PresetStore(tmp_path / "presets.json")
    assert store.load()["presets"] == {}
    assert store.save({"active": "album", "presets": {"album": PRESET}})
    loaded = store.load()
    assert loaded["active"] == "album"
    assert "album" in loaded["presets"]


def test_store_skips_invalid_presets(tmp_path):
    path = tmp_path / "presets.json"
    path.write_text(json.dumps({"presets": {
        "ok": PRESET,
        "no_steps": {"name": "x"},
        "bad_repeat": {"steps": [{"source": {"type": "playlist"}, "repeat": 0}]},
    }}), encoding="utf-8")
    loaded = cb.PresetStore(path).load()
    assert list(loaded["presets"]) == ["ok"]


def test_validate_preset_reports_problems():
    assert cb.validate_preset(PRESET) == []
    problems = cb.validate_preset({"steps": [{"source": {"type": "group"}}]})
    assert any("name" in problem for problem in problems)


# --------------------------------------------------------------------------- #
# 插件行为
# --------------------------------------------------------------------------- #

def test_plugin_registers_provider_on_load(plugin_env):
    plugin, api = plugin_env
    assert "next" in api.providers and "previous" in api.providers


def test_provider_follows_preset_when_activated(plugin_env):
    plugin, api = plugin_env
    plugin._activate("album", silent=True)

    played = []
    current = 0
    for _ in range(9):
        current = api.providers["next"](current, ITEMS)
        assert current is not None
        played.append(current)

    # A 组 3 首 ×2 遍 → B 组 2 首，然后回到开头
    assert played == [1, 2, 0, 1, 2, 3, 4, 0, 1]


def test_provider_returns_none_when_no_preset(plugin_env):
    plugin, api = plugin_env
    assert api.providers["next"](0, ITEMS) is None


def test_provider_returns_none_for_item_outside_preset(plugin_env):
    plugin, api = plugin_env
    plugin._activate("album", silent=True)
    preset = dict(PRESET, steps=[{"id": "s1", "source": {"type": "group", "name": "专辑A"}}])
    plugin._presets["onlyA"] = preset
    plugin._activate("onlyA", silent=True)
    # 当前条目在 B 组，不被预设覆盖 → 交回内置逻辑
    assert api.providers["next"](3, ITEMS) is None


def test_plugin_notifies_on_step_change(plugin_env):
    plugin, api = plugin_env
    plugin._activate("album", silent=True)
    current = 0
    for _ in range(4):
        current = api.providers["next"](current, ITEMS)
    assert any("album" in message for message in api.notifications)


def test_unload_clears_providers(plugin_env):
    plugin, api = plugin_env
    plugin._activate("album", silent=True)
    plugin.unload()
    assert api.providers == {}


def test_activation_persists_to_config(plugin_env):
    plugin, api = plugin_env
    plugin._activate("album", silent=True)
    assert api.config[cb.CONFIG_KEY] == "album"
    plugin._activate("", silent=True)
    assert api.config[cb.CONFIG_KEY] == ""
