"""事件类型定义"""

from enum import Enum, auto


class EventType(Enum):
    """事件类型枚举"""
    # 播放器事件
    PLAY = auto()              # 开始播放
    PAUSE = auto()             # 暂停
    STOP = auto()              # 停止
    SEEK = auto()              # 跳转
    POSITION_CHANGED = auto()  # 位置变化
    DURATION_CHANGED = auto()  # 时长变化
    STATE_CHANGED = auto()     # 状态变化
    VOLUME_CHANGED = auto()    # 音量变化
    SPEED_CHANGED = auto()     # 速度变化
    
    # 媒体事件
    MEDIA_OPENING = auto()     # 媒体打开中
    MEDIA_OPENED = auto()      # 媒体已打开
    MEDIA_ENDED = auto()       # 媒体播放结束
    MEDIA_ERROR = auto()       # 媒体错误
    
    # 帧事件
    FRAME_READY = auto()       # 帧数据就绪
    
    # 播放列表事件
    PLAYLIST_ADDED = auto()    # 添加到播放列表
    PLAYLIST_REMOVED = auto()  # 从播放列表移除
    PLAYLIST_CLEARED = auto()  # 清空播放列表
    PLAYLIST_CHANGED = auto()  # 播放列表变化
    
    # UI 事件
    FULLSCREEN_ENTER = auto()  # 进入全屏
    FULLSCREEN_EXIT = auto()   # 退出全屏
    KEY_PRESSED = auto()       # 按键按下
    
    # 插件事件
    PLUGIN_LOADED = auto()     # 插件已加载
    PLUGIN_UNLOADED = auto()   # 插件已卸载

    # OSD 事件
    # 全局 OSD 样式（字体/字号缩放/颜色/粗体）或某个覆盖层的样式配置已变化；
    # 持久 OSD 的插件应据此立即重画（不要等下一次定时刷新）
    OSD_STYLE_CHANGED = auto()
    
    # 自定义事件 (留给插件)
    CUSTOM = auto()            # 自定义事件
