"""配置管理器"""

import os
import io
import shutil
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
    
    def __new__(cls, config_path: str = "config.toml"):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self, config_path: str = "config.toml"):
        if self._initialized:
            return
        self._initialized = True
        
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
        """
        keys = key.split(".")
        d = self._data
        for k in keys[:-1]:
            if k not in d or not isinstance(d[k], dict):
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
        return deepcopy(self._data)
    
    def reset(self):
        """重置为默认配置"""
        self._data = deepcopy(DEFAULTS)
        for callback in self._callbacks:
            try:
                callback("reset", None)
            except Exception as e:
                _log.error("Config callback error: %s", e)


_config_manager: ConfigManager | None = None


def get_config() -> ConfigManager:
    """获取全局配置管理器实例"""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager
