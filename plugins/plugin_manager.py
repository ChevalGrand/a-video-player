"""插件管理器"""

import importlib.util
import threading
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

from plugins.enable_policy import enabled_plugin_names
from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventBus, Event, EventType

_log = logging.getLogger("plugin")


class PluginManager:
    """插件管理器"""
    
    _instance = None
    _instance_lock = threading.Lock()
    
    def __new__(cls, api: PlayerAPI = None):
        with cls._instance_lock:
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
        """加载指定插件
        
        加载前检查 min_player_version（若声明）是否兼容当前播放器版本。
        """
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
        
        # 检查 min_player_version（PM5）
        try:
            info = self._load_plugin_info(plugin_dir / "plugin.toml")
            if not self._check_version_compatible(info.min_player_version):
                _log.warning("Plugin %s requires player version >= %s, skipped",
                             plugin_name, info.min_player_version)
                return False
        except Exception as e:
            _log.warning("Failed to read plugin info for %s: %s", plugin_name, e)
        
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
    
    @staticmethod
    def _check_version_compatible(min_version: str) -> bool:
        """检查当前播放器版本是否 >= 插件要求的最低版本
        
        使用 packaging.version 做语义化版本比较。
        空字符串表示无要求，直接通过。
        """
        if not min_version:
            return True
        try:
            from packaging.version import Version, InvalidVersion
            try:
                current = Version("1.0.0")  # 播放器当前版本
                required = Version(min_version)
                return current >= required
            except InvalidVersion:
                _log.warning("Invalid min_player_version: %s", min_version)
                return True  # 无法解析则放行
        except ImportError:
            # packaging 不可用，回退到元组比较
            try:
                def parse(v):
                    return tuple(int(x) for x in v.split('.')[:3] if x.isdigit())
                return parse("1.0.0") >= parse(min_version)
            except Exception:
                return True
    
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
        """根据配置加载插件（默认启用，显式 false 才跳过）

        按 dependencies 做拓扑排序后加载（PM4）：
        - 被依赖的插件先加载
        - 检测循环依赖，回退到原始顺序
        - 加载时检查依赖是否已加载，未加载则警告

        启用策略见 :mod:`plugins.enable_policy`：不在配置里的插件默认加载，
        这样新装插件开箱可用，用户只有主动关掉才会写 ``false``。
        """
        all_infos = {info.name: info for info in self.discover_plugins()}
        enabled_names = enabled_plugin_names(config, list(all_infos))
        if not enabled_names:
            return

        
        # 拓扑排序（Kahn 算法）
        ordered = self._topological_sort(enabled_names, all_infos)
        
        for name in ordered:
            # 检查依赖是否都已加载
            info = all_infos.get(name)
            if info and info.dependencies:
                missing = [d for d in info.dependencies if d not in self._plugins]
                if missing:
                    _log.warning("Plugin %s skipped: missing dependencies %s",
                                 name, missing)
                    continue
            self.load_plugin(name)
    
    @staticmethod
    def _topological_sort(names: list[str],
                          infos: dict[str, PluginInfo]) -> list[str]:
        """拓扑排序（Kahn 算法）
        
        Args:
            names: 待排序的插件名列表
            infos: 所有已发现插件的 PluginInfo 字典
            
        Returns:
            排序后的列表；检测到循环依赖时回退到原始顺序并警告
        """
        # 仅保留在 names 中的插件，构建邻接表
        name_set = set(names)
        # dep_graph[name] = 该插件依赖的、且在 name_set 中的插件列表
        dep_graph = {}
        in_degree = {n: 0 for n in names}
        dependents = {n: [] for n in names}  # n -> 依赖 n 的插件列表
        
        for n in names:
            info = infos.get(n)
            deps = [d for d in (info.dependencies if info else []) if d in name_set]
            dep_graph[n] = deps
            in_degree[n] = len(deps)
            for d in deps:
                dependents[d].append(n)
        
        # Kahn
        queue = [n for n in names if in_degree[n] == 0]
        result = []
        while queue:
            n = queue.pop(0)
            result.append(n)
            for m in dependents[n]:
                in_degree[m] -= 1
                if in_degree[m] == 0:
                    queue.append(m)
        
        if len(result) != len(names):
            # 循环依赖，回退到原始顺序
            unresolved = [n for n in names if n not in result]
            _log.warning("Circular dependency detected among plugins %s, "
                         "falling back to original order", unresolved)
            # 把未解析的按原序追加
            result.extend(unresolved)
        
        return result
    
    def unload_all(self):
        """卸载所有插件"""
        for name in list(self._plugins.keys()):
            self.unload_plugin(name)


_plugin_manager: PluginManager | None = None
_plugin_manager_lock = threading.Lock()


def get_plugin_manager() -> PluginManager:
    """获取全局插件管理器实例（线程安全）"""
    global _plugin_manager
    with _plugin_manager_lock:
        if _plugin_manager is None:
            _plugin_manager = PluginManager()
        return _plugin_manager

