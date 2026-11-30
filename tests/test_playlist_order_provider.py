"""播放顺序插件钩子（``PlaylistManager`` 层）的测试

核心契约：插件注册的 provider 决定「下一集/上一集」；返回 None / 越界 / 抛异常时
一律回落内置的循环与随机逻辑，绝不让播放卡住。另外校验插件拿到的列表快照字段。
"""

from __future__ import annotations

import pytest

from core.playlist import get_playlist_manager
from core.playlist.playlist_model import PlaylistModel
from plugins.plugin_api import PlayerAPI


class FakeConfig:
    """只提供 get/set，避免测试写真实 config.toml"""

    def __init__(self, values: dict | None = None):
        self.values = dict(values or {})

    def get(self, key, default=None):
        return self.values.get(key, default)

    def set(self, key, value):
        self.values[key] = value


@pytest.fixture()
def manager(monkeypatch):
    mgr = get_playlist_manager()
    monkeypatch.setattr(mgr, "_model", PlaylistModel())
    monkeypatch.setattr(mgr, "save", lambda *args, **kwargs: True)
    monkeypatch.setattr(mgr, "_config", FakeConfig({
        "playlist.loop_mode": "none",
        "playlist.shuffle": False,
    }))
    mgr._model.add_multiple([r"C:\v\a.mp4", r"C:\v\b.mp4", r"C:\v\c.mp4"])
    mgr._model.current_index = 0
    mgr.clear_playback_order_provider()
    yield mgr
    mgr.clear_playback_order_provider()


# --------------------------------------------------------------------------- #
# 内置行为（作为回落基准）
# --------------------------------------------------------------------------- #

def test_builtin_next_without_provider(manager):
    assert manager.get_next_index() == 1


def test_builtin_previous_without_provider(manager):
    manager._model.current_index = 1
    assert manager.get_previous_index() == 0


# --------------------------------------------------------------------------- #
# provider 生效
# --------------------------------------------------------------------------- #

def test_provider_takes_precedence(manager):
    manager.set_playback_order_provider("next", lambda current, items: 2)
    assert manager.has_playback_order_provider("next")
    assert manager.get_next_index() == 2


def test_provider_wins_over_single_loop_mode(manager):
    """激活预设时，内置单曲循环不应再把播放钉在当前条目"""
    manager._config.set("playlist.loop_mode", "single")
    manager.set_playback_order_provider("next", lambda current, items: 2)
    assert manager.get_next_index() == 2


def test_previous_provider_is_independent(manager):
    manager._model.current_index = 2
    manager.set_playback_order_provider("previous", lambda current, items: 0)
    assert manager.get_previous_index() == 0
    assert manager.get_next_index() == -1      # next 没被影响：末项 + loop_mode=none


def test_provider_receives_items_snapshot(manager):
    seen = {}

    def provider(current_index, items):
        seen["current"] = current_index
        seen["items"] = items
        return None

    manager.set_playback_order_provider("next", provider)
    manager.get_next_index()

    assert seen["current"] == 0
    assert [item["index"] for item in seen["items"]] == [0, 1, 2]
    assert seen["items"][0]["path"] == r"C:\v\a.mp4"


# --------------------------------------------------------------------------- #
# 回落：None / 越界 / 异常 / 撤销
# --------------------------------------------------------------------------- #

def test_none_falls_back_to_builtin(manager):
    manager.set_playback_order_provider("next", lambda current, items: None)
    assert manager.get_next_index() == 1


@pytest.mark.parametrize("bad_value", [-1, 3, 99, "1", None, True])
def test_invalid_return_falls_back(manager, bad_value):
    manager.set_playback_order_provider("next", lambda current, items: bad_value)
    assert manager.get_next_index() == 1


def test_provider_exception_falls_back(manager):
    def boom(current_index, items):
        raise RuntimeError("plugin bug")

    manager.set_playback_order_provider("next", boom)
    assert manager.get_next_index() == 1


def test_clear_specific_direction(manager):
    manager.set_playback_order_provider("next", lambda current, items: 2)
    manager.set_playback_order_provider("previous", lambda current, items: 2)
    manager.clear_playback_order_provider("next")

    assert not manager.has_playback_order_provider("next")
    assert manager.has_playback_order_provider("previous")
    assert manager.get_next_index() == 1


def test_clear_all_directions(manager):
    manager.set_playback_order_provider("next", lambda current, items: 2)
    manager.set_playback_order_provider("previous", lambda current, items: 2)
    manager.clear_playback_order_provider()
    assert not manager.has_playback_order_provider("next")
    assert not manager.has_playback_order_provider("previous")


def test_unknown_direction_rejected(manager):
    with pytest.raises(ValueError):
        manager.set_playback_order_provider("sideways", lambda current, items: 0)


# --------------------------------------------------------------------------- #
# 列表快照
# --------------------------------------------------------------------------- #

def test_items_view_has_group_and_current_flag(manager):
    items = manager._model.items
    items[1].group = "专辑A"
    items[1].shortcut = "F1"
    items[1].bookmarks = [{"name": "x", "position_ms": 1000}]

    view = manager.get_items_view()

    assert len(view) == 3
    assert view[1]["index"] == 1
    assert view[1]["group"] == "专辑A"
    assert view[1]["shortcut"] == "F1"
    assert view[0]["is_current"] is True
    assert view[1]["is_current"] is False
    # 书签是拷贝：插件改它不会污染播放列表
    view[1]["bookmarks"].append({"name": "y", "position_ms": 2000})
    assert len(items[1].bookmarks) == 1


# --------------------------------------------------------------------------- #
# API 契约
# --------------------------------------------------------------------------- #

def test_player_api_declares_new_methods():
    assert "get_playlist_items" in PlayerAPI.__abstractmethods__
    assert "set_playback_order_provider" in PlayerAPI.__abstractmethods__
