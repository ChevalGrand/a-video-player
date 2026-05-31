"""配置管理模块"""

from core.config.config_manager import ConfigManager, get_config
from core.config.defaults import DEFAULTS

__all__ = ["ConfigManager", "get_config", "DEFAULTS"]
