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
    """插件基类 - 所有插件必须继承此类
    
    生命周期由基类统一管理：
    - load(): 调用 on_load()，失败时不进入已加载状态
    - unload(): 模板方法，先调用 on_unload() 让插件做自定义清理，
      再统一撤销通过 register_* 登记的资源（事件订阅/QTimer/OSD/菜单/工具栏/快捷键/设置页/overlay）
    - enable()/disable(): 调用 on_enable()/on_disable()
    
    插件应在 on_load() 中使用 self.register_* 登记所有需清理的资源，
    无需在 on_unload() 中手动撤销（基类兜底）。
    """
    
    def __init__(self):
        # 资源登记表，由基类在 unload() 时统一清理
        self._reg_events: list[tuple[EventType, object]] = []        # (type, handler)
        self._reg_timers: list = []                                  # QTimer
        self._reg_osd: list = []                                     # overlay_id (int)
        self._reg_actions: list = []                                 # QAction (菜单/工具栏)
        self._reg_shortcuts: list[str] = []                          # config_name
        self._reg_settings: list[str] = []                           # title
        self._reg_overlays: list[str] = []                           # overlay name
        self._loaded = False
        self._enabled = False
        self._api: PlayerAPI | None = None
    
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
        """插件卸载时调用，用于自定义清理
        
        基类 unload() 会在调用此方法后统一撤销通过 register_* 登记的资源，
        因此通常无需在此方法中手动撤销（除非有特殊清理）。
        """
        ...
    
    def on_enable(self):
        """插件启用时调用（可选）"""
        pass
    
    def on_disable(self):
        """插件禁用时调用（可选）"""
        pass
    
    # === 资源登记（供插件在 on_load 中调用） ===
    
    def register_event(self, event_type: EventType, handler, priority: int = 0):
        """登记事件订阅，unload 时自动 unsubscribe"""
        self._reg_events.append((event_type, handler))
    
    def register_timer(self, timer):
        """登记 QTimer，unload 时自动 stop + deleteLater"""
        self._reg_timers.append(timer)
    
    def register_osd(self, overlay_id):
        """登记 ASS OSD overlay id，unload 时自动 remove（None 跳过）"""
        self._reg_osd.append(overlay_id)
    
    def register_action(self, action):
        """登记 QAction（菜单项/工具栏按钮），unload 时自动移除"""
        self._reg_actions.append(action)
    
    def register_shortcut(self, config_name: str):
        """登记快捷键 config_name，unload 时自动 remove_shortcut"""
        self._reg_shortcuts.append(config_name)
    
    def register_settings_page(self, title: str):
        """登记设置页标题，unload 时自动 remove_settings_page"""
        self._reg_settings.append(title)
    
    def register_overlay(self, name: str):
        """登记 OSD overlay 配置名，unload 时自动 unregister"""
        self._reg_overlays.append(name)
    
    # === 生命周期模板方法（由 PluginManager 调用） ===
    
    def load(self, api: PlayerAPI) -> bool:
        """加载模板：设置 api，调用 on_load，更新状态"""
        self._api = api
        ok = self.on_load(api)
        if ok:
            self._loaded = True
            self._enabled = True
        return ok
    
    def unload(self):
        """卸载模板：先调用 on_unload 自定义清理，再统一撤销登记资源
        
        由 PluginManager.unload_plugin 调用，插件不应直接调用。
        """
        try:
            self.on_unload()
        except Exception as e:
            # 自定义清理失败不阻塞统一清理
            try:
                import logging
                logging.getLogger("plugin").error(
                    "on_unload error in %s: %s", self.info.name, e)
            except Exception:
                pass
        
        api = self._api
        if api is not None:
            # 撤销事件订阅
            for event_type, handler in self._reg_events:
                try:
                    api.unsubscribe(event_type, handler)
                except Exception:
                    pass
            # 停止 QTimer
            for timer in self._reg_timers:
                try:
                    timer.stop()
                    timer.deleteLater()
                except Exception:
                    pass
            # 移除 OSD overlay
            for oid in self._reg_osd:
                if oid is not None:
                    try:
                        api.remove_ass_osd(oid)
                    except Exception:
                        pass
            # 移除菜单/工具栏 QAction
            for action in self._reg_actions:
                try:
                    api.remove_action(action)
                except Exception:
                    pass
            # 移除快捷键
            for config_name in self._reg_shortcuts:
                try:
                    api.remove_shortcut(config_name)
                except Exception:
                    pass
            # 移除设置页
            for title in self._reg_settings:
                try:
                    api.remove_settings_page(title)
                except Exception:
                    pass
            # 注销 OSD overlay 配置
            for name in self._reg_overlays:
                try:
                    api.unregister_osd_overlay(name)
                except Exception:
                    pass
        
        # 清空登记表
        self._reg_events.clear()
        self._reg_timers.clear()
        self._reg_osd.clear()
        self._reg_actions.clear()
        self._reg_shortcuts.clear()
        self._reg_settings.clear()
        self._reg_overlays.clear()
        
        self._loaded = False
        self._enabled = False
    
    def enable(self):
        """启用模板"""
        self.on_enable()
        self._enabled = True
    
    def disable(self):
        """禁用模板"""
        self.on_disable()
        self._enabled = False
