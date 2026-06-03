# Video Player Pro - 项目状态文档

> 最后更新：2026-06-02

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
Pillow>=10.0.0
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
| 进度条 | ✅ | `ui/widgets/progress_slider.py` | 点击跳转、拖拽预览 |
| 视频叠加层 | ✅ | `ui/widgets/video_overlay.py` | 鼠标事件捕获 |
| 设置对话框 | ✅ | `ui/dialogs/settings_dialog.py` | 常规/播放器/快捷键/插件 |
| 媒体信息对话框 | ✅ | `ui/dialogs/media_info_dialog.py` | 显示视频详细信息 |
| 右键菜单 | ✅ | 事件过滤器 | 媒体信息、截图 |
| 全屏播放 | ✅ | 鼠标检测 | 鼠标悬停显示控制栏 |
| 最近打开文件 | ✅ | 菜单功能 | 记录/清除/文件不存在检查 |

### Phase 2：OSD 显示系统 ✅

| 模块 | 状态 | 文件 | 说明 |
|------|------|------|------|
| MPV 原生 OSD | ✅ | `core/player/mpv_player.py` | 使用 `show_text` 显示 |
| ASS OSD 渲染器 | ✅ | `core/player/mpv_osd_renderer.py` | 使用 ASS 叠加层 |
| 音量 OSD | ✅ | `ui/main_window.py` | 滚轮/按键调整音量时显示 |
| 播放状态 OSD | ✅ | `ui/main_window.py` | 播放/暂停时显示 |
| 跳转进度 OSD | ✅ | `ui/main_window.py` | 跳转时显示 |
| 速度变化 OSD | ✅ | `ui/main_window.py` | 速度变化时显示 |
| 插件 OSD API | ✅ | `plugins/plugin_api.py` | show_osd / show_ass_osd |

**OSD 技术方案**：
- 简单文本使用 MPV 原生 `show_text` 方法
- 自定义样式使用 ASS 叠加层（`mpv_osd_renderer.py`）
- 支持自定义位置、字体、颜色

### Phase 3：高级播放功能 ✅

| 模块 | 状态 | 文件 | 说明 |
|------|------|------|------|
| 音轨选择 | ✅ | `ui/dialogs/audio_subtitle_dialog.py` | 多音轨切换 |
| 字幕轨选择 | ✅ | `ui/dialogs/audio_subtitle_dialog.py` | 多字幕切换、显示/隐藏 |
| 视频滤镜 | ✅ | `ui/dialogs/video_filter_dialog.py` | 亮度/对比度/饱和度/色相 |
| AB 循环播放 | ✅ | `ui/main_window.py` | Ctrl+Shift+A/B/C |
| 书签功能 | ✅ | `core/bookmark_manager.py` | 添加/删除/跳转/分类 |
| 配置持久化 | ✅ | `ui/main_window.py` | 视频滤镜、播放器状态自动保存 |

**视频滤镜范围**（MPV 官方规范）：

| 滤镜 | 范围 | 默认值 |
|------|------|--------|
| 亮度 (brightness) | -100 到 100 | 0 |
| 对比度 (contrast) | -100 到 100 | 0 |
| 饱和度 (saturation) | -100 到 100 | 0 |
| 色相 (hue) | -100 到 100 | 0 |

### 内置插件

| 插件 | 状态 | 文件 | 说明 |
|------|------|------|------|
| screenshot | ✅ | `plugins_available/screenshot/` | 截图功能 |
| playback_speed | ✅ | `plugins_available/playback_speed/` | 播放速度控制 |
| subtitle_loader | ✅ | `plugins_available/subtitle_loader/` | 字幕加载 |
| system_time | ✅ | `plugins_available/system_time/` | 系统时间显示（ASS OSD） |
| play_timer | ✅ | `plugins_available/play_timer/` | 播放计时器（ASS OSD） |
| osd_test | ✅ | `plugins_available/osd_test/` | OSD 样式测试 |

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
│   │   ├── mpv_osd_renderer.py      # ASS OSD 渲染器
│   │   └── playback_state.py        # 播放状态数据类
│   ├── playlist/
│   │   ├── __init__.py
│   │   ├── playlist_manager.py      # 播放列表管理器
│   │   └── playlist_model.py        # 播放列表数据模型
│   ├── bookmark_manager.py          # 书签管理器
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
│   │   ├── video_overlay.py         # 叠加层（鼠标事件）
│   │   ├── control_bar.py           # 控制栏
│   │   ├── playlist_view.py         # 播放列表视图
│   │   └── progress_slider.py       # 进度条
│   ├── dialogs/
│   │   ├── settings_dialog.py       # 设置对话框
│   │   ├── media_info_dialog.py     # 媒体信息对话框
│   │   ├── audio_subtitle_dialog.py # 音轨/字幕选择对话框
│   │   ├── video_filter_dialog.py   # 视频滤镜对话框
│   │   └── bookmark_dialog.py       # 书签对话框
│   └── styles/
│       └── theme.py                 # 暗色主题
│
├── plugins_available/               # 内置插件
│   ├── screenshot/
│   ├── playback_speed/
│   ├── subtitle_loader/
│   ├── system_time/
│   ├── play_timer/
│   └── osd_test/
│
├── libs/
│   └── mpv/
│       └── libmpv-2.dll             # MPV 动态链接库
│
└── data/                            # 数据目录
    ├── thumbnails/
    ├── plugins/
    ├── bookmarks/                   # 书签数据
    └── play_timer/                  # 计时器数据
```

---

## 五、关键设计决策

| 决策 | 选择 | 理由 |
|------|------|------|
| GUI 框架 | PyQt6 | 功能强大、用户选择 |
| 播放核心 | MPV | 格式支持广、性能好、OSD 支持完善 |
| 架构模式 | MVC + Event-Driven | 核心用 MVC，插件用事件驱动 |
| 配置格式 | TOML | 可读性好、支持注释 |
| 插件系统 | 动态导入 + 事件订阅 | 灵活扩展 |
| OSD 方案 | MPV 原生 + ASS 叠加层 | 简单文本用原生，自定义样式用 ASS |
| 视频滤镜 | MPV 属性直接设置 | 范围 -100 到 100 |

### 播放核心迁移记录

| 阶段 | 播放核心 | 原因 |
|------|----------|------|
| 初始 | VLC (python-vlc) | 格式支持广 |
| 迁移 | MPV (python-mpv) | VLC 拦截鼠标消息，MPV OSD 支持更好 |

---

## 六、已知问题

| 问题 | 状态 | 说明 |
|------|------|------|
| 音频初始化警告 | ⚠️ 可忽略 | 当无音频输出设备时（如耳机断开+系统静音），wasapi 驱动初始化失败，但视频仍可播放 |

---

## 七、已修复问题

### Phase 3 Bug 修复

| 编号 | 问题描述 | 原因分析 | 修复方案 |
|------|----------|----------|----------|
| 1 | 视频播放结束后无法自动播放下一个 | `eof_observer` 不会返回 `True`，导致状态无法更新为 `ENDED` | 使用 `end-file` 事件回调，正确检测播放结束 |
| 2 | end-file 回调中 reason 类型错误 | `MpvEvent` 对象不是字典，不能使用 `event.get('reason')` | 使用 `event.as_dict()` 方法获取事件数据 |
| 3 | end-file reason 返回字节字符串 | `reason` 返回 `b'eof'` 而不是整数 `0` | 修改比较逻辑：`reason == b'eof'` |
| 4 | QTimer.singleShot 无法正确执行 | MPV 回调在非主线程中，QTimer 无法正确执行 | 直接发送事件，不使用 QTimer |
| 5 | seek 命令执行失败 | 视频播放结束后，MPV 状态异常 | 添加 ENDED 状态检查，重新加载视频 |
| 6 | 进度条拖动后无法预览 | 拖动时频繁触发 seek 命令 | 只在释放鼠标时发送 seek 请求 |
| 7 | 视频滤镜范围错误 | 使用了错误的值范围（0-2.0） | 修改为 MPV 官方规范（-100 到 100） |
| 8 | 暂停功能失效 | 暂停后状态未正确更新 | 在 pause() 方法中强制更新状态 |
| 9 | 自动播放跳过视频 | `_on_state_changed` 和 `_on_media_ended` 都调用了 `_on_next()` | 只在 `_on_media_ended` 中调用 `_on_next()` |
| 10 | 音频驱动初始化失败 | 无音频输出设备时 wasapi 驱动失败 | 多驱动自动尝试 + 忽略音频错误 |
| 11 | 播放结束后 seek 失败 + 自动切换失效 | `keep_open` 语义冲突 + ENDED 状态不处理 | `keep_open='no'` + seek() ENDED 容错 + play() ENDED 处理 |
| 12 | 虚假 PLAYING 状态 + 程序无响应 | MPV 初始化时 `pause_observer` 触发 + pause 属性不变时 observer 不触发 | `_content_loaded` 守卫 + 恢复 play/pause 手动 emit + `_on_state_changed` 去重 |
| 13 | 加载播放列表后播放无效 | `_on_play()` 仅靠 `current_item` 判断 | `_on_play()` 改用 `state` 判断 |
| 14 | "记住上次播放位置"不生效 + 窗口闪烁 + 播放列表未恢复 + seek 级联 | `_load_player_state()` 过早执行、未保存播放列表路径、seek() 立即执行 | 延迟恢复到 showEvent + 保存 playlist_path + seek ENDED 改用延迟 seek |

### 音频驱动问题

| 问题 | 原因 | 解决方案 |
|------|------|----------|
| wasapi 驱动初始化失败 | 无音频输出设备（耳机断开+系统静音） | 多驱动自动尝试：`ao='wasapi,winmm,null'` |
| 视频播放后 end-file reason=b'error' | 音频错误导致 MPV 认为播放异常 | 忽略音频错误，继续播放视频 |

---

## 八、后续开发计划

### Phase 4：用户体验优化

| 功能 | 优先级 | 预计时间 | 说明 |
|------|--------|----------|------|
| 快捷键自定义 | P3 | 3 天 | 图形化配置界面 |
| 主题切换 | P3 | 2 天 | 亮色/暗色主题切换 |

### Phase 5：打包发布

| 功能 | 优先级 | 预计时间 | 说明 |
|------|--------|----------|------|
| Nuitka 打包 | P4 | 1 周 | 生成独立可执行文件 |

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
| `Ctrl+B` | 添加书签 |
| `Ctrl+Shift+A` | 设置 AB 循环 A 点 |
| `Ctrl+Shift+B` | 设置 AB 循环 B 点 |
| `Ctrl+Shift+C` | 清除 AB 循环 |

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

#### 音轨/字幕

```python
api.get_audio_tracks()
api.get_subtitle_tracks()
api.set_audio_track(track_id)
api.set_subtitle_track(track_id)
api.get_subtitle_visibility()
api.set_subtitle_visibility(visible)
```

#### 视频滤镜

```python
api.set_brightness(value)   # -100 到 100
api.set_contrast(value)     # -100 到 100
api.set_saturation(value)   # -100 到 100
api.set_hue(value)          # -100 到 100
api.reset_filters()
```

#### AB 循环

```python
api.set_ab_loop(a_pos_ms, b_pos_ms)
api.clear_ab_loop()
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
# MPV 原生 OSD（简单文本）
api.show_osd(text="显示文本", duration=3000)

# ASS OSD（自定义样式）
api.show_ass_osd(
    text="显示文本",
    x=50, y=30,           # 像素坐标
    font_size=24,         # 字体大小
    color="#FFFFFF",      # 颜色
    duration=2000         # 毫秒，0 表示永久
)

# 更新 ASS OSD
api.update_ass_osd(overlay_id, text="新文本")

# 移除 ASS OSD
api.remove_ass_osd(overlay_id)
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
| 0.3.0 | 2026-05-30 | 简化 OSD 系统，使用 MPV 原生 OSD |
| 0.4.0 | 2026-05-31 | 进度条优化，添加预览功能 |
| 0.5.0 | 2026-06-01 | ASS OSD 系统，系统时间/计时器插件 |
| 0.6.0 | 2026-06-02 | 高级播放功能：音轨/字幕/滤镜/AB循环/书签 |
| 0.7.0 | 2026-06-03 | 修复视频滤镜范围，修复自动播放下一个视频 |
| 0.8.0 | 2026-06-03 | 修复自动播放跳过问题，音频驱动优化 |
| 0.8.1 | 2026-06-03 | 修复播放结束后无法 seek + 虚假状态问题 |
| 0.8.2 | 2026-06-03 | 实现"记住上次播放位置"功能 |
