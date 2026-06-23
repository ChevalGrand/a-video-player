"""插件管理器"""

import importlib.util
from pathlib import Path
from typing import Optional
import logging

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventBus, Event, EventType

_log = logging.getLogger("plugin")


class PluginManager:
    """插件管理器"""
    
    _instance = None
    
    def __new__(cls, api: PlayerAPI = None):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, api: PlayerAPI = None):
        if self._initialized:
            return
        self._initialized = True
        
        self._api = api
        self._event_bus = EventBus()
        self._plugins: dict[str, PluginBase] = {}
        self._enabled: dict[str, bool] = {}
        self._plugin_dirs: list[Path] = []
        
        import sys
        if getattr(sys, 'frozen', False):
            base_dir = Path(sys.executable).parent
        else:
            base_dir = Path(__file__).parent.parent
        self._plugin_dirs.append(base_dir / "plugins_available")
        self._plugin_dirs.append(base_dir / "data" / "plugins")
    
    def set_api(self, api: PlayerAPI):
        """设置播放器 API"""
        self._api = api
    
    def add_plugin_dir(self, path: str):
        """添加插件搜索目录"""
        self._plugin_dirs.append(Path(path))
    
    def discover_plugins(self) -> list[PluginInfo]:
        """发现所有可用插件"""
        import sys
        is_frozen = getattr(sys, 'frozen', False)
        discovered = []
        
        for plugin_dir in self._plugin_dirs:
            if not plugin_dir.exists():
                continue
            
            for item in plugin_dir.iterdir():
                if item.is_dir():
                    plugin_toml = item / "plugin.toml"
                    init_py = item / "__init__.py"
                    
                    if plugin_toml.exists() and (is_frozen or init_py.exists()):
                        try:
                            info = self._load_plugin_info(plugin_toml)
                            discovered.append(info)
                        except Exception as e:
                            _log.warning("Failed to load plugin info from %s: %s", plugin_toml, e)
        
        return discovered
    
    def _load_plugin_info(self, toml_path: Path) -> PluginInfo:
        """从 plugin.toml 加载插件信息"""
        if not tomllib:
            _log.warning("tomllib not available, using minimal plugin info")
            return PluginInfo(name=toml_path.parent.name, version="0.0.1")
            
        with open(toml_path, "rb") as f:
            data = tomllib.load(f)
        
        return PluginInfo(
            name=data.get("name", toml_path.parent.name),
            version=data.get("version", "0.0.1"),
            author=data.get("author", ""),
            description=data.get("description", ""),
            website=data.get("website", ""),
            min_player_version=data.get("min_player_version", ""),
            dependencies=data.get("dependencies", []),
            osd_overlay=data.get("osd_overlay", {}),
        )
    
    def load_plugin(self, plugin_name: str) -> bool:
        """加载指定插件"""
        import sys
        
        if plugin_name in self._plugins:
            return True
        
        if not self._api:
            _log.warning("Plugin API not set")
            return False
        
        plugin_dir = self._find_plugin_dir(plugin_name)
        if not plugin_dir:
            _log.warning("Plugin not found: %s", plugin_name)
            return False
        
        try:
            if getattr(sys, 'frozen', False):
                module = importlib.import_module(f"plugins_available.{plugin_name}")
            else:
                init_py = plugin_dir / "__init__.py"
                spec = importlib.util.spec_from_file_location(
                    f"plugins_available.{plugin_name}",
                    init_py
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
            
            plugin_class = getattr(module, "Plugin", None)
            if not plugin_class or not issubclass(plugin_class, PluginBase):
                _log.warning("Invalid plugin: %s", plugin_name)
                return False
            
            plugin = plugin_class()
            # 使用模板方法 load()，统一管理生命周期
            if plugin.load(self._api):
                self._plugins[plugin_name] = plugin
                self._enabled[plugin_name] = True
                
                self._event_bus.emit(Event(
                    type=EventType.PLUGIN_LOADED,
                    data={"name": plugin_name},
                    source="plugin_manager"
                ))
                
                _log.info("Plugin loaded: %s v%s", plugin_name, plugin.info.version)
                return True
            else:
                _log.warning("Plugin load failed: %s", plugin_name)
                return False
                
        except Exception as e:
            _log.exception("Error loading plugin %s: %s", plugin_name, e)
            return False
    
    def unload_plugin(self, plugin_name: str):
        """卸载指定插件"""
        if plugin_name in self._plugins:
            # 使用模板方法 unload()，统一撤销登记资源
            self._plugins[plugin_name].unload()
            
            del self._plugins[plugin_name]
            del self._enabled[plugin_name]
            
            self._event_bus.emit(Event(
                type=EventType.PLUGIN_UNLOADED,
                data={"name": plugin_name},
                source="plugin_manager"
            ))
    
    def enable_plugin(self, plugin_name: str):
        """启用插件"""
        if plugin_name in self._plugins:
            try:
                self._plugins[plugin_name].enable()
            except Exception as e:
                _log.error("Error enabling plugin %s: %s", plugin_name, e)
            self._enabled[plugin_name] = True
    
    def disable_plugin(self, plugin_name: str):
        """禁用插件"""
        if plugin_name in self._plugins:
            try:
                self._plugins[plugin_name].disable()
            except Exception as e:
                _log.error("Error disabling plugin %s: %s", plugin_name, e)
            self._enabled[plugin_name] = False
    
    def _find_plugin_dir(self, plugin_name: str) -> Optional[Path]:
        """查找插件目录"""
        for plugin_dir in self._plugin_dirs:
            target = plugin_dir / plugin_name
            if target.exists() and target.is_dir():
                return target
        return None
    
    def get_loaded_plugins(self) -> dict[str, PluginBase]:
        """获取已加载的插件"""
        return self._plugins.copy()
    
    def is_enabled(self, plugin_name: str) -> bool:
        """检查插件是否启用"""
        return self._enabled.get(plugin_name, False)
    
    def load_enabled_plugins(self, config: dict):
        """根据配置加载启用的插件"""
        for name, enabled in config.items():
            if enabled:
                self.load_plugin(name)
    
    def unload_all(self):
        """卸载所有插件"""
        for name in list(self._plugins.keys()):
            self.unload_plugin(name)


_plugin_manager: PluginManager | None = None


def get_plugin_manager() -> PluginManager:
    """获取全局插件管理器实例"""
    global _plugin_manager
    if _plugin_manager is None:
        _plugin_manager = PluginManager()
    return _plugin_manager

