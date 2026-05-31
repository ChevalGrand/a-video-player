"""插件系统模块"""

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from plugins.plugin_manager import PluginManager, get_plugin_manager

__all__ = ["PluginBase", "PluginInfo", "PlayerAPI", "PluginManager", "get_plugin_manager"]
