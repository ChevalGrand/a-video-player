"""插件基类"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from eventbus import EventType
from plugins.plugin_api import PlayerAPI


@dataclass
class PluginInfo:
    """插件元数据"""
    name: str                    # 插件名称
    version: str                 # 版本号
    author: str = ""             # 作者
    description: str = ""        # 描述
    website: str = ""            # 网站
    min_player_version: str = "" # 最低播放器版本
    dependencies: list[str] = field(default_factory=list)
    osd_overlay: dict = field(default_factory=dict)  # OSD 覆盖层默认配置
    
    def __post_init__(self):
        if self.dependencies is None:
            self.dependencies = []


class PluginBase(ABC):
    """插件基类 - 所有插件必须继承此类"""
    
    @property
    @abstractmethod
    def info(self) -> PluginInfo:
        """返回插件元数据"""
        ...
    
    @abstractmethod
    def on_load(self, api: PlayerAPI) -> bool:
        """插件加载时调用
        
        Args:
            api: 播放器 API 接口
            
        Returns:
            bool: 加载是否成功
        """
        ...
    
    @abstractmethod
    def on_unload(self):
        """插件卸载时调用，用于清理资源"""
        ...
    
    def on_enable(self):
        """插件启用时调用（可选）"""
        pass
    
    def on_disable(self):
        """插件禁用时调用（可选）"""
        pass
