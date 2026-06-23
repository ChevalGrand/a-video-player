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
        """保存配置文件（原子写）"""
        if not tomli_w:
            _log.warning("tomli_w not available, cannot save config")
            return
            
        try:
            with self._lock:
                buf = io.BytesIO()
                tomli_w.dump(self._data, buf)
            atomic_write_bytes(self._config_path, buf.getvalue())
        except Exception as e:
            _log.error("Config save error: %s", e)
    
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
        
        对 value 做基本类型校验，拒绝不可序列化的对象；
        覆盖非 dict 现有值时发出警告。
        """
        # 类型校验（5.2）：拒绝 callable 等不可序列化对象
        if callable(value) or not _is_serializable(value):
            _log.warning("拒绝设置不可序列化的配置值: %s = %r", key, value)
            return
        
        with self._lock:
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


def _is_serializable(value) -> bool:
    """检查值是否可被 tomli_w 序列化"""
    import types
    # 拒绝函数、方法、模块、类等
    if isinstance(value, (types.FunctionType, types.MethodType,
                          types.ModuleType, type)):
        return False
    # 允许基本类型
    if value is None or isinstance(value, (bool, int, float, str)):
        return True
    # 允许 list/dict（递归检查元素）
    if isinstance(value, list):
        return all(_is_serializable(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, str) and _is_serializable(v)
                   for k, v in value.items())
    return False


_config_manager: ConfigManager | None = None
_config_manager_lock = threading.Lock()


def get_config() -> ConfigManager:
    """获取全局配置管理器实例（线程安全）"""
    global _config_manager
    with _config_manager_lock:
        if _config_manager is None:
            _config_manager = ConfigManager()
        return _config_manager
