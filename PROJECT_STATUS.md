# Video Player Pro - 项目状态文档

> 最后更新：2026-05-30

---

## 一、项目基本信息

| 项目 | 说明 |
|------|------|
| **项目名称** | Video Player Pro |
| **项目位置** | `F:\Document\python1\video_player_pro` |
| **技术栈** | PyQt6 + python-mpv |
| **架构模式** | MVC + Event-Driven 混合架构 |
| **Python 版本** | 3.11+ |

---

## 二、依赖清单

### Python 依赖

```txt
PyQt6>=6.5.0
python-mpv>=1.0.0
tomli>=2.0.0;python_version<"3.11"
tomli-w>=1.0.0
```

### 系统依赖

| 依赖 | 版本 | 位置 |
|------|------|------|
| libmpv-2.dll | 20260530 | `libs/mpv/libmpv-2.dll` |

---

## 三、已完成的功能模块

### Phase 1：核心功能 ✅

| 模块 | 状态 | 文件 | 说明 |
|------|------|------|------|
| MPV 播放核心 | ✅ | `core/player/mpv_player.py` | 播放/暂停/停止/跳转/音量/速度 |
| 事件总线 | ✅ | `eventbus/` | 发布/订阅模式，支持优先级 |
| 配置管理 | ✅ | `core/config/` | TOML 配置文件，支持点号路径访问 |
| 播放列表 | ✅ | `core/playlist/` | 添加/删除/保存/加载 JSON |
| 插件系统 | ✅ | `plugins/` | 插件基类、API 接口、管理器 |
| 主窗口 | ✅ | `ui/main_window.py` | 菜单栏、快捷键、事件处理 |
| 控制栏 | ✅ | `ui/widgets/control_bar.py` | 播放控制、音量、速度、全屏 |
| 播放列表视图 | ✅ | `ui/widgets/playlist_view.py` | 列表显示、拖放、双击播放 |
| 进度条 | ✅ | `ui/widgets/progress_slider.py` | 点击跳转、拖拽调整 |
| 视频叠加层 | ✅ | `ui/widgets/video_overlay.py` | 鼠标事件捕获、OSD 管理 |
| 设置对话框 | ✅ | `ui/dialogs/settings_dialog.py` | 常规/播放器/快捷键/OSD/插件 |
| 媒体信息对话框 | ✅ | `ui/dialogs/media_info_dialog.py` | 显示视频详细信息 |
| 右键菜单 | ✅ | 事件过滤器 | 媒体信息、截图 |
| 全屏播放 | ✅ | 鼠标检测 | 鼠标悬停显示控制栏 |
| 最近打开文件 | ✅ | 菜单功能 | 记录/清除/文件不存在检查 |

### Phase 2：OSD 显示系统 ✅

| 模块 | 状态 | 文件 | 说明 |
|------|------|------|------|
| OSD 控件 | ✅ | `ui/widgets/osd_widget.py` | OSDType、OSDConfig、OSDItem、OSDWidget |
| OSD 管理器 | ✅ | `ui/widgets/osd_manager.py` | 多 OSD 管理、自动清理、位置计算 |
| 音量 OSD | ✅ | `ui/main_window.py` | 滚轮/按键调整音量时显示 |
| 播放状态 OSD | ✅ | `ui/main_window.py` | 播放/暂停时显示 |
| 跳转进度 OSD | ✅ | `ui/main_window.py` | 跳转时显示进度条 |
| 速度变化 OSD | ✅ | `ui/main_window.py` | 速度变化时显示 |
| OSD 设置页面 | ✅ | `ui/dialogs/settings_dialog.py` | 全局开关、各类型独立配置 |
| 插件 OSD API | ✅ | `plugins/plugin_api.py` | show_osd/update_osd/hide_osd/clear_osd |

### 内置插件

| 插件 | 状态 | 说明 |
|------|------|------|
| screenshot | ✅ | 截图功能 |
| playback_speed | ✅ | 播放速度控制 |
| subtitle_loader | ✅ | 字幕加载（基础功能） |

---

## 四、项目目录结构

```
video_player_pro/
├── main.py                          # 应用入口
├── requirements.txt                 # 依赖清单
├── config.toml                      # 配置文件
├── PROJECT_STATUS.md                # 本文档
│
├── core/                            # 核心层
│   ├── player/
│   │   ├── __init__.py
│   │   ├── mpv_player.py            # MPV 播放器封装
│   │   └── playback_state.py        # 播放状态数据类
│   ├── playlist/
│   │   ├── __init__.py
│   │   ├── playlist_manager.py      # 播放列表管理器
│   │   └── playlist_model.py        # 播放列表数据模型
│   └── config/
│       ├── __init__.py
│       ├── config_manager.py        # 配置管理器
│       └── defaults.py              # 默认配置
│
├── eventbus/                        # 事件总线
│   ├── __init__.py
│   ├── event_bus.py                 # 事件总线实现
│   └── event_types.py               # 事件类型枚举
│
├── plugins/                         # 插件系统
│   ├── __init__.py
│   ├── plugin_base.py               # 插件基类
│   ├── plugin_api.py                # 插件 API 接口
│   └── plugin_manager.py            # 插件管理器
│
├── ui/                              # UI 层
│   ├── main_window.py               # 主窗口
│   ├── widgets/
│   │   ├── video_widget.py          # 视频显示控件
│   │   ├── video_overlay.py         # 叠加层（鼠标事件 + OSD）
│   │   ├── control_bar.py           # 控制栏
│   │   ├── playlist_view.py         # 播放列表视图
│   │   ├── progress_slider.py       # 进度条
│   │   ├── osd_widget.py            # OSD 控件
│   │   └── osd_manager.py           # OSD 管理器
│   ├── dialogs/
│   │   ├── settings_dialog.py       # 设置对话框
│   │   └── media_info_dialog.py     # 媒体信息对话框
│   └── styles/
│       └── theme.py                 # 暗色主题
│
├── plugins_available/               # 内置插件
│   ├── screenshot/
│   │   ├── __init__.py
│   │   └── plugin.toml
│   ├── playback_speed/
│   │   ├── __init__.py
│   │   └── plugin.toml
│   └── subtitle_loader/
│       ├── __init__.py
│       └── plugin.toml
│
├── libs/
│   └── mpv/
│       └── libmpv-2.dll             # MPV 动态链接库
│
└── data/                            # 数据目录
    ├── thumbnails/
    └── plugins/
```

---

## 五、关键设计决策

| 决策 | 选择 | 理由 |
|------|------|------|
| GUI 框架 | PyQt6 | 功能强大、用户选择 |
| 播放核心 | MPV | 不拦截鼠标消息、格式支持广 |
| 架构模式 | MVC + Event-Driven | 核心用 MVC，插件用事件驱动 |
| 配置格式 | TOML | 可读性好、支持注释 |
| 插件系统 | 动态导入 + 事件订阅 | 灵活扩展 |

### 播放核心迁移记录

| 阶段 | 播放核心 | 原因 |
|------|----------|------|
| 初始 | VLC (python-vlc) | 格式支持广 |
| 迁移 | MPV (python-mpv) | VLC 拦截鼠标消息，导致右键菜单失效 |

---

## 六、已知问题和 Bug

### Phase 2 Bug（待修复）

| 编号 | 问题描述 | 优先级 | 状态 |
|------|----------|--------|------|
| 1 | 待用户反馈 | - | 待确认 |
| 2 | 待用户反馈 | - | 待确认 |
| 3 | 待用户反馈 | - | 待确认 |

### 已修复问题

| 编号 | 问题描述 | 修复方案 |
|------|----------|----------|
| 1 | VLC 拦截鼠标消息 | 迁移到 MPV |
| 2 | 进度条不支持点击跳转 | 重写 mousePressEvent |
| 3 | 窗口不能缩小 | 移除 setMinimumSize |
| 4 | 退出时卡死 | 后台线程释放资源 |
| 5 | 最近打开文件不存在报错 | 添加文件存在性检查 |
| 6 | OSD 类型参数错误 | 更新 VideoWidget.show_osd 签名 |
| 7 | _show_volume_osd 中 speed 未定义 | 删除错误代码 |

---

## 七、后续开发计划

### Phase 3：高级播放功能

| 功能 | 优先级 | 预计时间 | 说明 |
|------|--------|----------|------|
| 音轨/字幕轨选择 | P2 | 1 周 | 多音轨/字幕切换 |
| 视频滤镜 | P2 | 1 周 | 亮度、对比度、饱和度 |
| AB 循环播放 | P3 | 3 天 | 学习场景 |
| 书签功能 | P3 | 3 天 | 标记播放位置 |

### Phase 4：用户体验优化

| 功能 | 优先级 | 预计时间 | 说明 |
|------|--------|----------|------|
| 快捷键自定义 | P4 | 3 天 | 图形化配置 |
| 主题切换 | P4 | 2 天 | 亮色/暗色主题 |

### Phase 5：打包发布

| 功能 | 优先级 | 预计时间 | 说明 |
|------|--------|----------|------|
| Nuitka 打包 | P5 | 1 周 | 生成独立可执行文件 |

---

## 八、快捷键参考

| 快捷键 | 功能 |
|--------|------|
| `Space` | 播放/暂停 |
| `S` | 停止 |
| `N` | 下一个 |
| `P` | 上一个 |
| `F` | 全屏 |
| `Escape` | 退出全屏 |
| `Right` | 快进 5 秒 |
| `Left` | 快退 5 秒 |
| `Ctrl+Right` | 长快进 30 秒 |
| `Ctrl+Left` | 长快退 30 秒 |
| `Up` | 音量增加 |
| `Down` | 音量减少 |
| `M` | 静音 |
| `F12` | 截图 |
| `Ctrl+O` | 打开文件 |
| `Ctrl+S` | 保存播放列表 |
| `Ctrl+L` | 显示/隐藏播放列表 |
| `Ctrl+,` | 设置 |

---

## 九、插件开发参考

### 插件目录结构

```
plugins_available/
└── my_plugin/
    ├── __init__.py      # 插件入口
    └── plugin.toml      # 插件元数据
```

### plugin.toml 示例

```toml
name = "my_plugin"
version = "1.0.0"
author = "Author"
description = "插件描述"
```

### 插件代码模板

```python
"""我的插件"""

from plugins.plugin_base import PluginBase, PluginInfo
from plugins.plugin_api import PlayerAPI
from eventbus import EventType


class Plugin(PluginBase):
    
    @property
    def info(self) -> PluginInfo:
        return PluginInfo(
            name="my_plugin",
            version="1.0.0",
            author="Author",
            description="插件描述",
        )
    
    def on_load(self, api: PlayerAPI) -> bool:
        self._api = api
        
        # 订阅事件
        api.subscribe(EventType.PLAY, self._on_play)
        
        # 添加菜单项
        api.add_menu_item("tools", "我的功能", self._my_function)
        
        return True
    
    def on_unload(self):
        pass
    
    def _on_play(self, event):
        """播放事件处理"""
        pass
    
    def _my_function(self):
        """自定义功能"""
        # 显示 OSD
        self._api.show_osd("Hello from plugin!")
```

### 可用 API 方法

#### 播放控制

```python
api.play()
api.pause()
api.stop()
api.toggle_play_pause()
api.seek(position_ms)
api.seek_relative(offset_ms)
api.set_volume(volume)  # 0-100
api.get_volume()
api.set_speed(speed)    # 0.25-4.0
api.get_speed()
```

#### 媒体信息

```python
api.get_current_media()  # 返回文件路径
api.get_media_info()     # 返回字典
api.get_position()       # 毫秒
api.get_duration()       # 毫秒
api.capture_frame(output_path)
```

#### 播放列表

```python
api.get_playlist()
api.add_to_playlist(file_path)
api.remove_from_playlist(index)
api.play_at(index)
```

#### 事件订阅

```python
api.subscribe(event_type, handler, priority=0)
api.unsubscribe(event_type, handler)
api.emit_event(event_type, data={})
```

#### OSD 显示

```python
osd_id = api.show_osd(
    text="显示文本",
    x=0.95, y=0.05,           # 位置（0.0-1.0）
    alignment="right",        # left/center/right
    osd_type="custom",        # volume/playback_state/seek_progress/speed/custom
    duration=3000,            # 毫秒
    show_progress=True,       # 显示进度条
    progress_value=50,        # 进度值
    progress_max=100,         # 进度最大值
    persistent=False          # 是否持久显示
)

api.update_osd(osd_id, text="新文本", progress_value=75)
api.hide_osd(osd_id)
api.clear_osd()               # 清除所有
api.clear_osd("custom")       # 清除指定类型
```

#### 配置访问

```python
api.get_config("player.volume_step")
api.set_config("player.volume_step", 10)
api.get_plugin_config("my_plugin")
api.save_plugin_config("my_plugin", {"key": "value"})
```

---

## 十、运行和测试

### 启动程序

```bash
cd F:\Document\python1\video_player_pro
python main.py
```

### 打开指定文件

```bash
python main.py "path/to/video.mp4"
```

---

## 十一、版本历史

| 版本 | 日期 | 说明 |
|------|------|------|
| 0.1.0 | 2026-05-29 | 初始版本，使用 VLC |
| 0.2.0 | 2026-05-30 | 迁移到 MPV，修复右键菜单 |
| 0.3.0 | 2026-05-30 | 添加 OSD 显示系统 |
