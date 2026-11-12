"""配置管理器"""

import os
import io
import shutil
import threading
from pathlib import Path
from typing import Any, Callable
from copy import deepcopy

from core.logger import get_logger
from core.utils import atomic_write_bytes

_log = get_logger("config")

try:
    import tomllib
except ImportError:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

try:
    import tomli_w
except ImportError:
    tomli_w = None

from core.config.defaults import DEFAULTS


class _Missing:
    """DEFAULTS 里没有这个键的哨兵（None 有别的含义，不能拿来当哨兵）"""

    def __repr__(self) -> str:
        return "<missing>"


_MISSING = _Missing()


class ConfigManager:
    """配置管理器"""
    
    _instance = None
    _instance_lock = threading.Lock()
    
    def __new__(cls, config_path: str = "config.toml"):
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance
    
    def __init__(self, config_path: str = "config.toml"):
        if self._initialized:
            return
        self._initialized = True
        
        self._lock = threading.RLock()
        self._config_path = Path(config_path)
        self._data = deepcopy(DEFAULTS)
        self._callbacks: list[Callable] = []
        
        self._load()
    
    def _load(self):
        """加载配置文件"""
        if not tomllib:
            _log.warning("tomllib not available, using defaults")
            return
            
        if self._config_path.exists():
            try:
                with open(self._config_path, "rb") as f:
                    user_config = tomllib.load(f)
                self._data = self._deep_merge(self._data, user_config)
            except Exception as e:
                _log.error("Config load error: %s", e)
                # 备份损坏的配置文件，避免下次 save 用 DEFAULTS 覆盖原始数据
                self._backup_corrupted_config()
    
    def _backup_corrupted_config(self):
        """备份损坏的配置文件"""
        try:
            bak = self._config_path.with_suffix(self._config_path.suffix + ".bak")
            shutil.copy2(self._config_path, bak)
            _log.warning("损坏的配置已备份为: %s", bak.name)
        except Exception as e:
            _log.error("备份损坏配置失败: %s", e)
    
    def save(self):
        """保存配置文件（原子写）

        TOML 没有 null：写盘前剔除 None 并记录，避免一个脏值让整份配置保存失败。

        Returns:
            bool: 是否写成功（调用方据此提示用户，不要静默丢设置）
        """
        if not tomli_w:
            _log.warning("tomli_w not available, cannot save config")
            return False

        try:
            with self._lock:
                dropped: list[str] = []
                data = _strip_none(self._data, dropped)
                if dropped:
                    _log.warning("配置里有 %d 个 None 值，已跳过这些键后保存: %s",
                                 len(dropped), ", ".join(dropped[:5]))
                buf = io.BytesIO()
                tomli_w.dump(data, buf)
            atomic_write_bytes(self._config_path, buf.getvalue())
            return True
        except Exception as e:
            _log.error("Config save error: %s", e)
            return False
    
    def get(self, key: str, default: Any = None) -> Any:
        """获取配置值，支持点号分隔的路径
        
        Example:
            config.get("player.volume_step")
        """
        with self._lock:
            keys = key.split(".")
            val = self._data
            for k in keys:
                if isinstance(val, dict) and k in val:
                    val = val[k]
                else:
                    return default
            return val
    
    def set(self, key: str, value: Any):
        """设置配置值

        Example:
            config.set("player.volume_step", 10)
            config.set("plugins.config.osd.foo.x", None)   # None = 恢复默认/清除覆盖

        ``None`` 的语义是"恢复默认"：DEFAULTS 里有这个键就写回默认值，
        没有就把它删掉（``_data`` 是"默认值 + 用户值"合并后的单一视图，
        所以删键并不等于回落默认）。绝不能让 None 留在配置树里——TOML 没有 null，
        ``tomli_w`` 会拒绝序列化整份配置。
        非 None 值做基本类型校验，拒绝不可序列化的对象；覆盖非 dict 现有值时发警告。
        """
        delete_key = False
        if value is None:
            default = self._default_for(key)
            if default is _MISSING:
                delete_key = True
            else:
                value = deepcopy(default)

        # 类型校验（5.2）：拒绝 callable 等不可序列化对象
        if not delete_key and (callable(value) or not _is_serializable(value)):
            _log.warning("拒绝设置不可序列化的配置值: %s = %r", key, value)
            return

        with self._lock:
            if delete_key:
                self._delete_locked(key)
            else:
                keys = key.split(".")
                d = self._data
                for k in keys[:-1]:
                    # 覆盖非 dict 现有值时警告（5.2 的静默覆盖）
                    if k in d and not isinstance(d[k], dict):
                        _log.warning("配置键 '%s' 现有值非 dict，将被覆盖为 {}", k)
                        d[k] = {}
                    elif k not in d:
                        d[k] = {}
                    d = d[k]
                d[keys[-1]] = value

        for callback in self._callbacks:
            try:
                callback(key, value)
            except Exception as e:
                _log.error("Config callback error: %s", e)
    
    @staticmethod
    def _default_for(key: str):
        """取 DEFAULTS 里该路径的默认值；没有则返回 _MISSING"""
        node = DEFAULTS
        for k in key.split("."):
            if not isinstance(node, dict) or k not in node:
                return _MISSING
            node = node[k]
        return node
    
    def on_change(self, callback: Callable):
        """注册配置变化回调"""
        self._callbacks.append(callback)
    
    def _deep_merge(self, base: dict, override: dict) -> dict:
        """深度合并字典"""
        result = deepcopy(base)
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = deepcopy(value)
        return result
    
    def to_dict(self) -> dict:
        """导出为字典"""
        with self._lock:
            return deepcopy(self._data)
    
    def reset(self):
        """重置为默认配置"""
        with self._lock:
            self._data = deepcopy(DEFAULTS)
        for callback in self._callbacks:
            try:
                callback("reset", None)
            except Exception as e:
                _log.error("Config callback error: %s", e)

    def _delete_locked(self, key: str) -> bool:
        """删除一个键，顺手清掉被删空的父级表（调用方需持有锁）"""
        keys = key.split(".")
        parents: list[tuple[dict, str]] = []
        d = self._data
        for k in keys[:-1]:
            child = d.get(k)
            if not isinstance(child, dict):
                return False
            parents.append((d, k))
            d = child
        if keys[-1] not in d:
            return False
        del d[keys[-1]]
        # 空 section 没有意义，一并清掉（避免写出一堆空表）
        for parent, k in reversed(parents):
            if isinstance(parent.get(k), dict) and not parent[k]:
                del parent[k]
            else:
                break
        return True


def _is_serializable(value) -> bool:
    """检查值是否可被 tomli_w 序列化"""
    import types
    # 拒绝函数、方法、模块、类等
    if isinstance(value, (types.FunctionType, types.MethodType,
                          types.ModuleType, type)):
        return False
    # None 由 set() 单独处理（语义是删除键），出现在容器里则视为不可序列化
    if value is None:
        return False
    # 允许基本类型
    if isinstance(value, (bool, int, float, str)):
        return True
    # 允许 list/dict（递归检查元素）
    if isinstance(value, list):
        return all(_is_serializable(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _is_serializable(v)
                   for k, v in value.items())
    return False


def _strip_none(value, dropped: list[str] | None = None, prefix: str = "") -> Any:
    """递归剔除 None（TOML 没有 null），把被剔除的键记进 ``dropped``

    兜底用：即便有脏值混进配置树，也只是丢这一个键，不会让整份配置写不进去。
    """
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if item is None:
                if dropped is not None:
                    dropped.append(path)
                continue
            out[key] = _strip_none(item, dropped, path)
        return out
    if isinstance(value, list):
        items = []
        for index, item in enumerate(value):
            if item is None:
                if dropped is not None:
                    dropped.append(f"{prefix}[{index}]")
                continue
            items.append(_strip_none(item, dropped, prefix))
        return items
    return value


_config_manager: ConfigManager | None = None
_config_manager_lock = threading.Lock()


def get_config() -> ConfigManager:
    """获取全局配置管理器实例（线程安全）"""
    global _config_manager
    with _config_manager_lock:
        if _config_manager is None:
            _config_manager = ConfigManager()
        return _config_manager
