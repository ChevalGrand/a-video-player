"""ConfigManager · None 值语义的回归测试（纯 Python，不加载 Qt / libmpv）

背景：TOML 没有 null。曾经 ``config.set(key, None)`` 会把 None 真的存进配置树，
``tomli_w`` 于是在保存时抛 ``Object of type 'NoneType' is not TOML serializable``，
**整份配置都写不进去**——设置页点「应用」时 OSD 改动静默丢失。

现在的契约：
* ``set(key, None)`` = 删除该键，``get()`` 回落到 DEFAULTS；
* 容器里混进 None（``[1, None]``）在 ``set()`` 阶段就被拒绝；
* 即便配置树里已有脏 None，``save()`` 也只剔除这些键，不放弃整份配置。
"""

import tomllib

import pytest

from core.config import config_manager as cm
from core.config.defaults import DEFAULTS


@pytest.fixture()
def cfg(tmp_path):
    """临时配置文件上的 ConfigManager（单例需要先清掉，别碰仓库里的 config.toml）"""
    cm.ConfigManager._instance = None
    previous = getattr(cm, "_config_manager", None)
    manager = cm.ConfigManager(str(tmp_path / "config.toml"))
    yield manager, tmp_path / "config.toml"
    cm.ConfigManager._instance = None
    cm._config_manager = previous


def _load(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


def test_set_none_removes_override(cfg):
    """set(None) 删除覆盖，get 回落到 DEFAULTS"""
    manager, _ = cfg
    default_size = DEFAULTS["osd"]["style"]["font_size"]

    manager.set("osd.style.font_size", 42)
    assert manager.get("osd.style.font_size") == 42

    manager.set("osd.style.font_size", None)
    assert manager.get("osd.style.font_size") == default_size


def test_set_none_clears_nested_overlay(cfg):
    """删除嵌套覆盖时不会留下空 section"""
    manager, _ = cfg
    manager.set("plugins.config.osd.play_timer.anchor", "top-left")
    manager.set("plugins.config.osd.play_timer.offset_x", 100)

    manager.set("plugins.config.osd.play_timer.offset_x", None)
    manager.set("plugins.config.osd.play_timer.anchor", None)

    assert manager.get("plugins.config.osd.play_timer.anchor") is None
    assert "play_timer" not in (manager.get("plugins.config.osd") or {})


def test_save_after_none_writes_is_clean(cfg, caplog):
    """复现用户场景：清旧字段（x/y/font_size）+ 保存，配置能正常落盘"""
    manager, path = cfg
    manager.set("plugins.config.osd.play_timer.anchor", "bottom-right")
    manager.set("plugins.config.osd.play_timer.x", None)
    manager.set("plugins.config.osd.play_timer.y", None)
    manager.set("plugins.config.osd.play_timer.font_size", None)

    with caplog.at_level("ERROR", logger="vpp.config"):
        manager.save()

    assert not [r for r in caplog.records if "Config save error" in r.getMessage()]
    data = _load(path)
    overlay = data["plugins"]["config"]["osd"]["play_timer"]
    assert overlay["anchor"] == "bottom-right"
    assert "x" not in overlay and "y" not in overlay and "font_size" not in overlay


def test_save_strips_stray_none(cfg, caplog):
    """配置树里已有脏 None：只丢那个键，其余照常保存"""
    manager, path = cfg
    manager.set("general.theme", "light")
    with manager._lock:
        manager._data["osd"]["style"]["text_color"] = None
        manager._data["plugins"].setdefault("config", {}).setdefault("osd", {})["demo"] = {
            "anchor": "top-left", "offset_x": None}

    with caplog.at_level("WARNING", logger="vpp.config"):
        manager.save()

    assert any("None" in r.getMessage() for r in caplog.records)
    data = _load(path)
    assert data["general"]["theme"] == "light"
    assert "text_color" not in data["osd"]["style"]
    assert data["plugins"]["config"]["osd"]["demo"] == {"anchor": "top-left"}


def test_set_rejects_none_inside_container(cfg, caplog):
    """容器里的 None 在 set() 阶段就被拒绝，不会污染配置树"""
    manager, path = cfg
    with caplog.at_level("WARNING", logger="vpp.config"):
        manager.set("recent.test_list", [1, None, 2])

    assert manager.get("recent.test_list") is None
    manager.save()
    assert "test_list" not in _load(path)["recent"]


def test_save_returns_true_on_success(cfg):
    """save() 返回是否写成功（调用方据此提示用户）"""
    manager, path = cfg
    manager.set("general.theme", "light")
    assert manager.save() is True
    assert path.exists()
    assert _load(path)["general"]["theme"] == "light"


def test_save_returns_false_when_unwritable(cfg, caplog):
    """写盘失败时返回 False，而不是静默丢设置"""
    manager, path = cfg
    blocker = path.parent / "blocker"
    blocker.write_text("占位文件，让 mkdir 失败", encoding="utf-8")
    manager._config_path = blocker / "config.toml"

    with caplog.at_level("ERROR", logger="vpp.config"):
        assert manager.save() is False
    assert any("Config save error" in r.getMessage() for r in caplog.records)
