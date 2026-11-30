"""插件 API 接口 - 提供给插件调用的方法"""

from typing import Callable, Any, Optional
from abc import ABC, abstractmethod

from eventbus import EventType


class PlayerAPI(ABC):
    """播放器 API 接口"""
    
    # === 播放控制 ===
    
    @abstractmethod
    def play(self) -> None:
        """播放"""
        ...
    
    @abstractmethod
    def pause(self) -> None:
        """暂停"""
        ...
    
    @abstractmethod
    def stop(self) -> None:
        """停止"""
        ...
    
    @abstractmethod
    def toggle_play_pause(self) -> None:
        """切换播放/暂停"""
        ...
    
    @abstractmethod
    def seek(self, position_ms: int) -> None:
        """跳转到指定位置"""
        ...
    
    @abstractmethod
    def seek_relative(self, offset_ms: int) -> None:
        """相对跳转"""
        ...
    
    @abstractmethod
    def get_position(self) -> int:
        """获取当前播放位置 (毫秒)"""
        ...
    
    @abstractmethod
    def get_duration(self) -> int:
        """获取媒体时长 (毫秒)"""
        ...
    
    @abstractmethod
    def set_volume(self, volume: int) -> None:
        """设置音量 (0-100)"""
        ...
    
    @abstractmethod
    def get_volume(self) -> int:
        """获取当前音量"""
        ...
    
    @abstractmethod
    def set_speed(self, speed: float) -> None:
        """设置播放速度"""
        ...
    
    @abstractmethod
    def get_speed(self) -> float:
        """获取播放速度"""
        ...
    
    # === 媒体信息 ===
    
    @abstractmethod
    def get_current_media(self) -> Optional[str]:
        """获取当前播放的媒体文件路径"""
        ...
    
    @abstractmethod
    def get_media_info(self) -> dict:
        """获取媒体信息"""
        ...
    
    @abstractmethod
    def capture_frame(self, output_path: str = None) -> bool:
        """截取当前帧"""
        ...
    
    # === 音轨/字幕 ===
    
    @abstractmethod
    def get_audio_tracks(self) -> list[dict]:
        """获取音频轨道列表
        
        Returns:
            list[dict]: 轨道列表，每个元素包含 id, type, lang, title 等
        """
        ...
    
    @abstractmethod
    def get_subtitle_tracks(self) -> list[dict]:
        """获取字幕轨道列表
        
        Returns:
            list[dict]: 轨道列表，每个元素包含 id, type, lang, title 等
        """
        ...
    
    @abstractmethod
    def set_audio_track(self, track_id: int) -> None:
        """设置音频轨道"""
        ...
    
    @abstractmethod
    def set_subtitle_track(self, track_id: int) -> None:
        """设置字幕轨道；track_id < 0 表示关闭字幕"""
        ...

    @abstractmethod
    def get_audio_track(self) -> int:
        """获取当前音频轨道 id（无则返回 0）"""
        ...

    @abstractmethod
    def get_subtitle_track(self) -> int:
        """获取当前字幕轨道 id（关闭或无则返回 -1）"""
        ...
    
    @abstractmethod
    def get_subtitle_visibility(self) -> bool:
        """获取字幕可见性"""
        ...
    
    @abstractmethod
    def set_subtitle_visibility(self, visible: bool) -> None:
        """设置字幕可见性"""
        ...
    
    # === 视频滤镜 ===
    
    @abstractmethod
    def set_brightness(self, value: float) -> None:
        """设置亮度 (-100 到 100)"""
        ...
    
    @abstractmethod
    def get_brightness(self) -> float:
        """获取亮度"""
        ...
    
    @abstractmethod
    def set_contrast(self, value: float) -> None:
        """设置对比度 (-100 到 100)"""
        ...
    
    @abstractmethod
    def get_contrast(self) -> float:
        """获取对比度"""
        ...
    
    @abstractmethod
    def set_saturation(self, value: float) -> None:
        """设置饱和度 (-100 到 100)"""
        ...
    
    @abstractmethod
    def get_saturation(self) -> float:
        """获取饱和度"""
        ...
    
    @abstractmethod
    def set_hue(self, value: float) -> None:
        """设置色相 (-100 到 100)"""
        ...
    
    @abstractmethod
    def get_hue(self) -> float:
        """获取色相"""
        ...
    
    @abstractmethod
    def reset_filters(self) -> None:
        """重置所有滤镜"""
        ...
    
    # === AB 循环 ===
    
    @abstractmethod
    def set_ab_loop(self, a_pos_ms: int = -1, b_pos_ms: int = -1) -> None:
        """设置 AB 循环
        
        Args:
            a_pos_ms: A 点位置（毫秒），-1 表示清除
            b_pos_ms: B 点位置（毫秒），-1 表示清除
        """
        ...
    
    @abstractmethod
    def clear_ab_loop(self) -> None:
        """清除 AB 循环"""
        ...
    
    # === 播放列表 ===
    
    @abstractmethod
    def get_playlist(self) -> list[str]:
        """获取播放列表"""
        ...
    
    @abstractmethod
    def add_to_playlist(self, file_path: str) -> None:
        """添加到播放列表"""
        ...
    
    @abstractmethod
    def remove_from_playlist(self, index: int) -> None:
        """从播放列表移除"""
        ...
    
    @abstractmethod
    def play_at(self, index: int) -> None:
        """播放指定索引的媒体"""
        ...
    
    @abstractmethod
    def get_playlist_items(self) -> list[dict]:
        """获取播放列表条目快照

        Returns:
            list[dict]: 每条包含 ``index`` / ``path`` / ``title`` / ``group``（可能为空串）
                / ``duration`` / ``is_current`` 等字段
        """
        ...

    @abstractmethod
    def set_playback_order_provider(self, direction: str, callback=None) -> None:
        """注册自定义播放顺序提供者（决定「下一集/上一集」播哪个）

        核心在 ``PlaylistManager.get_next_index()`` / ``get_previous_index()`` 里
        优先询问提供者，因此自动续播与手动「下一集/上一集」都走同一套顺序。

        Args:
            direction: ``"next"`` 或 ``"previous"``
            callback: ``(current_index: int, items: list[dict]) -> int | None``；
                ``items`` 来自 :meth:`get_playlist_items`；返回 ``None`` 表示
                「这次交回内置的循环/随机逻辑」。传 ``None`` 表示撤销该方向。

        约定：插件必须在 ``on_unload()`` 里撤销，避免卸载后钩子悬空。
        """
        ...

    # === 事件订阅 ===
    
    @abstractmethod
    def subscribe(self, event_type: EventType, handler: Callable, priority: int = 0) -> None:
        """订阅事件"""
        ...
    
    @abstractmethod
    def unsubscribe(self, event_type: EventType, handler: Callable) -> None:
        """取消订阅"""
        ...
    
    @abstractmethod
    def emit_event(self, event_type: EventType, data: dict = None) -> None:
        """发布自定义事件"""
        ...
    
    # === UI 扩展 ===
    
    @abstractmethod
    def add_menu_item(self, menu_path: str, text: str, callback: Callable) -> object:
        """添加菜单项
        
        Returns:
            QAction 对象，用于后续 remove_action
        """
        ...
    
    @abstractmethod
    def add_checkable_menu_item(self, menu_path: str, text: str, callback: Callable, checked: bool = False) -> object:
        """添加可勾选菜单项
        
        Args:
            menu_path: 菜单路径
            text: 菜单项文本
            callback: 点击回调，接收 checked: bool 参数
            checked: 初始勾选状态
            
        Returns:
            QAction 对象
        """
        ...
    
    @abstractmethod
    def add_context_menu_item(self, menu_path: str, text: str, callback: Callable) -> object:
        """添加右键菜单项
        
        Returns:
            QAction 对象
        """
        ...
    
    @abstractmethod
    def add_toolbar_button(self, text: str, icon: str = None, callback: Callable = None) -> object:
        """添加工具栏按钮
        
        Returns:
            QAction 对象
        """
        ...
    
    @abstractmethod
    def remove_action(self, action) -> None:
        """移除菜单项/工具栏按钮（QAction）"""
        ...
    
    @abstractmethod
    def add_shortcut(self, config_name: str, default_key: str, action: str, 
                     callback: Callable, display_name: str = None) -> None:
        """添加插件快捷键
        
        Args:
            config_name: 配置名称（用于 config.toml 中的 shortcuts 部分）
            default_key: 默认快捷键（如 "T", "Ctrl+Shift+M"）
            action: 动作名称（用于 CUSTOM 事件）
            callback: 快捷键触发时的回调函数
            display_name: 显示名称（用于设置对话框，如果为 None 则使用 action）
        """
        ...
    
    @abstractmethod
    def remove_shortcut(self, config_name: str) -> None:
        """移除插件快捷键"""
        ...
    
    @abstractmethod
    def add_settings_page(self, title: str, widget_factory: Callable) -> None:
        """添加设置页面"""
        ...
    
    @abstractmethod
    def remove_settings_page(self, title: str) -> None:
        """移除设置页面"""
        ...
    
    @abstractmethod
    def show_notification(self, message: str, timeout: int = 3000) -> None:
        """显示通知"""
        ...
    
    # === 配置 ===
    
    @abstractmethod
    def get_config(self, key: str, default: Any = None) -> Any:
        """获取配置值"""
        ...
    
    @abstractmethod
    def set_config(self, key: str, value: Any) -> None:
        """设置配置值"""
        ...
    
    @abstractmethod
    def get_plugin_config(self, plugin_name: str) -> dict:
        """获取插件专属配置"""
        ...
    
    @abstractmethod
    def save_plugin_config(self, plugin_name: str, config: dict) -> None:
        """保存插件专属配置"""
        ...
    
    # === OSD 显示 ===
    
    @abstractmethod
    def show_osd(self, text: str,
                 x: float = 0.95, y: float = 0.05,
                 alignment: str = "right",
                 osd_type: str = "custom",
                 duration: int = 3000,
                 show_progress: bool = False,
                 progress_value: int = 0,
                 progress_max: int = 100,
                 persistent: bool = False,
                 level: int = 0) -> str:
        """显示 OSD 信息（使用 MPV show_text）
        
        Args:
            text: 显示文本
            x: x 坐标（0.0-1.0，相对于视频宽度）
            y: y 坐标（0.0-1.0，相对于视频高度）
            alignment: 对齐方式（left, center, right）
            osd_type: OSD 类型（volume, playback_state, seek_progress, speed, file_info, subtitle, custom）
            duration: 显示时长（毫秒），仅对临时类型有效
            show_progress: 是否显示进度条
            progress_value: 进度值
            progress_max: 进度最大值
            persistent: 是否持久显示
            level: OSD 级别（不同级别可同时显示）
        
        Returns:
            OSD ID，用于后续更新或移除
        """
        ...
    
    @abstractmethod
    def show_ass_osd(self, text: str,
                     x: float | None = None, y: float | None = None,
                     font_size: float | None = None,
                     color: str = "#FFFFFF",
                     bold: bool = True,
                     duration: int = 2000,
                     anchor: str | None = None,
                     offset: tuple[float, float] | None = None,
                     font_size_px: float | None = None,
                     bg_color: str | None = None) -> int:
        """显示 ASS OSD

        推荐用锚点参数（位置与字号都不随窗口缩放变化）：

        * ``anchor``: 9 宫格锚点，如 ``"top-left"`` / ``"bottom-right"``
        * ``offset``: 相对锚点的偏移（CSS 像素），始终是"从该边指向画面内部"
        * ``font_size_px``: 字号（CSS 像素）

        旧参数 ``x/y``（1920×1080 参考画布坐标）+ ``font_size`` 仍然可用，
        会被折算成最近锚点 + 偏移。

        Args:
            text: 显示文本
            x, y: 兼容模式的参考画布坐标
            font_size: 兼容模式的字号（CSS 像素）
            color: 文字颜色
            bold: 是否粗体
            duration: 显示时长（毫秒），0 表示永久显示
            anchor: 锚点（推荐）
            offset: 相对锚点的偏移，单位 CSS 像素（推荐）
            font_size_px: 锚点模式字号，单位 CSS 像素（推荐）
            bg_color: 背景色，None 表示用默认半透明黑

        Returns:
            overlay ID，用于后续更新或移除
        """
        ...

    @abstractmethod
    def update_ass_osd(self, overlay_id: int, text: str,
                       anchor: str | None = None,
                       offset: tuple[float, float] | None = None,
                       font_size_px: float | None = None,
                       color: str | None = None,
                       bg_color: str | None = None,
                       bold: bool | None = None) -> None:
        """更新 ASS OSD 文本，可选同步更新位置/字号/样式

        Args:
            overlay_id: overlay ID
            text: 新的显示文本
            anchor: 新锚点（None 表示不变）
            offset: 新偏移（None 表示不变）
            font_size_px: 新字号（None 表示不变）
            color: 新文字颜色（None 表示不变）
            bg_color: 新背景色（None 表示不变）
            bold: 新粗体设置（None 表示不变）
        """
        ...
    
    @abstractmethod
    def remove_ass_osd(self, overlay_id: int) -> None:
        """移除 ASS OSD
        
        Args:
            overlay_id: overlay ID
        """
        ...
    
    @abstractmethod
    def update_osd(self, osd_id: str,
                   text: str = None,
                   progress_value: int = None,
                   progress_max: int = None) -> None:
        """更新 OSD 信息
        
        Args:
            osd_id: OSD ID
            text: 新的显示文本
            progress_value: 新的进度值
            progress_max: 新的进度最大值
        """
        ...
    
    @abstractmethod
    def hide_osd(self, osd_id: str) -> None:
        """隐藏 OSD
        
        Args:
            osd_id: OSD ID
        """
        ...
    
    @abstractmethod
    def clear_osd(self, osd_type: str = None) -> None:
        """清除 OSD
        
        Args:
            osd_type: 指定类型，None 表示清除所有
        """
        ...
    
    @abstractmethod
    def register_osd_overlay(self, name: str, defaults: dict) -> None:
        """注册 OSD 覆盖层配置，使设置对话框可自动发现
        
        Args:
            name: 覆盖层名称（如 "system_time"）
            defaults: 默认配置字典
        """
        ...
    
    @abstractmethod
    def unregister_osd_overlay(self, name: str) -> None:
        """注销 OSD 覆盖层配置"""
        ...
    
    @abstractmethod
    def load_external_subtitle(self, path: str) -> bool:
        """加载外部字幕文件
        
        Args:
            path: 字幕文件路径
            
        Returns:
            是否加载成功
        """
        ...
    
    @abstractmethod
    def get_osd_overlay_config(self, name: str, key: str, default=None):
        """获取 OSD 覆盖层配置值
        
        优先级: plugins.config.osd.<name>.<key> > osd.style.<key> > default
        
        Args:
            name: 覆盖层名称
            key: 配置键
            default: 默认值
        """
        ...

    @abstractmethod
    def get_osd_overlay_placement(self, name: str, defaults: dict | None = None) -> dict:
        """获取 OSD 覆盖层最终生效的位置/字号（锚点语义，P2 起推荐用这个）

        优先级：plugins.config.osd.<name>.* > osd.style.* > defaults > 内置默认。
        兼容旧配置：只有 x/y（1920×1080 参考画布）时自动折算成锚点 + 偏移。

        Args:
            name: 覆盖层名称
            defaults: plugin.toml 里的 [osd_overlay] 默认值

        Returns:
            dict: anchor / offset_x / offset_y / font_size_px / color / bold
                  / background_color
        """
        ...
