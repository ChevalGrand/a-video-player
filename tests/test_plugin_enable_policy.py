"""插件启用策略（opt-out）的单元测试 —— 纯函数，不加载 Qt / libmpv

历史行为是 opt-in：`plugins.enabled` 里没写 true 的插件都不加载，
于是全新配置下（`{}`）一个插件都没有，用户还得逐个去点"启用"。
现在改为默认启用，只有显式 `false` 才跳过。
"""

from plugins.enable_policy import enabled_plugin_names


def test_missing_keys_default_enabled():
    """配置里没提到的插件默认加载（新装插件开箱可用）"""
    assert enabled_plugin_names({}, ["a", "b"]) == ["a", "b"]


def test_explicit_false_is_skipped():
    """显式关掉的插件不加载"""
    assert enabled_plugin_names({"a": True, "b": False}, ["a", "b", "c"]) == ["a", "c"]


def test_none_config_defaults_enabled():
    """配置段缺失（None）时同样默认加载"""
    assert enabled_plugin_names(None, ["a"]) == ["a"]


def test_preserves_discovery_order():
    """顺序沿用调用方给的发现顺序，不受配置书写顺序影响"""
    assert enabled_plugin_names({"b": True, "a": True}, ["b", "a", "c"]) == ["b", "a", "c"]


def test_unknown_config_keys_ignored():
    """配置里有已卸载插件的残留键，不该凭空出现在结果里"""
    assert enabled_plugin_names({"ghost": True}, ["a"]) == ["a"]
